//
//  CounterModel.swift
//  Implace
//
//  The counter, step by step, as the web app runs it (apps/web/src/components/counter/counter.tsx):
//  splash · sign-in · 1 question · 1.5 booklet · 2 birth date · 3 thinking · c choice ·
//  4 follow-up questions · 5 thinking · 6 answer. Each request starts with its step, so the
//  transitions cover the waiting: the question is parsed while the pharmacist photographs the
//  booklet. Nothing about the person is stored: no files, no defaults; "Neue Person", the
//  10-minute timeout or quitting the app forgets everything.
//

import Foundation
import Observation

enum Step: String {
    case splash = "0", signIn = "in", question = "1", booklet = "1.5", birth = "2", thinking = "3"
    case choice = "c", clarify = "4", finishing = "5", answer = "6"
}

enum SignInError { case failed, tooMany, expired }

struct Problem {
    enum Kind: String { case model, offline, readerOff, tooLarge, failed }
    var kind: Kind
    var status: Int?
    var retry: () -> Void
}

struct Turn: Equatable, Identifiable {
    let id = UUID()
    var question: String
    var answer: String
    static func == (a: Turn, b: Turn) -> Bool { a.id == b.id }
}

struct Choice {
    struct Option: Identifiable {
        let id = UUID()
        var label: String
        var pick: () -> Void
    }
    var text: String
    var options: [Option]
}

struct BirthDate: Equatable {
    var year: Int
    var month: Int
    var day: Int
    var iso: String { String(format: "%04d-%02d-%02d", year, month, day) }
}

enum WheelPhase { case year, month, day }

@Observable
final class CounterModel {
    // MARK: Screen state
    var step: Step
    var lang: Lang = Config.defaultLang
    var canton: String = Config.defaultCanton
    /// Step 6: the further question opens in its own window over the answer (Timur, 06.12).
    var askOpen = false
    var text = ""
    var question = ""
    var parsed: ParseResult?
    var booklet: ExtractResult?
    var reading = false
    var birth: String?
    var target: BirthDate?
    var facts: [String: Bool?] = [:]
    var skipped: [String] = []
    var history: [Turn] = []
    var decision: AskResult?
    var docs: AskResult?
    var problem: Problem?
    /// A new value lets the fog flow into the syringes (step 6).
    var absorb = 0
    var showRecords = false
    var notice: [String]?
    var typingOpen = false
    var confirming = false
    var checkHistory: [Turn] = []
    var checkTotal = 0
    var signBusy = false
    var signError: SignInError?
    var retryAfter: Int?
    var introHint = false
    var signedIn = false
    var typing = false
    var typeError: String?
    var pendingBirth: BirthDate?
    var wheelPhase: WheelPhase = .year
    var wheelBack: (to: WheelPhase, key: Int)?
    var photoCount = 0
    var idleCleared = false
    var choice: Choice?
    /// Where the splash caret stood: the first field (sign-in or question) grows out of it.
    var caret: CaretRect?
    /// The booklet zone enters from the question field («Импульс по плашке») after the send pulse.
    var dropEnter = false
    @ObservationIgnored private var leaving = false
    /// The send syringe's press pulse (Implace_05 "Нажатие"), before the booklet zone enters.
    static let pulseSeconds = 0.95
    /// The booklet's photos, kept for "Neu aufnehmen" of one of them (memory only).
    var photos: [Data] = []

    // MARK: The same person (memory only)
    @ObservationIgnored private var bookletDone = false
    @ObservationIgnored private var knownAge: Int?
    @ObservationIgnored private var known = Known.nobody
    @ObservationIgnored private var told: [VaccinationRecord] = []
    @ObservationIgnored private var settled: Set<String> = []
    @ObservationIgnored private var sexChosen: String?
    @ObservationIgnored private var setAside: Set<String> = []
    @ObservationIgnored private var dosesRead: Set<String> = []
    @ObservationIgnored private var bookletNow: ExtractResult?
    @ObservationIgnored private var resume: Step = .question
    @ObservationIgnored private var needSignIn: Bool?

    // Late answers of an earlier person or question are dropped: every reset starts a new session.
    @ObservationIgnored private var session = 0
    @ObservationIgnored private var parsing: Task<ParseResult, Error>?
    @ObservationIgnored private var documents: Task<AskResult, Error>?
    @ObservationIgnored private var documentsRequest: AskRequest?
    @ObservationIgnored private var birthTask: Task<Void, Never>?

    @ObservationIgnored let api: APIClient
    @ObservationIgnored let asOf = todayInZurich()
    @ObservationIgnored private static var splashShown = false

    var tr: Tr { Tr(lang: lang) }

    init(api: APIClient? = nil) {
        self.api = api ?? APIClient()
        step = (Config.uiTesting || Self.splashShown) ? .question : .splash
        Task { await checkSession() }
    }

    // MARK: - Derived

    var records: [VaccinationRecord] { booklet?.entries ?? [] }
    var result: AssessResult? { decision?.assessment }

    func openQuestions(_ r: AskResult?, _ skip: [String]) -> [FollowUpQuestion] {
        (r?.assessment?.questions ?? []).filter { !skip.contains($0.fact) }
    }

    var currentQuestion: FollowUpQuestion? { step == .clarify ? openQuestions(decision, skipped).first : nil }

    func questionText(_ fact: String) -> String { tr.has("question.\(fact)") ? tr("question.\(fact)") : fact }

    var currentCheck: VaccinationRecord? { confirming ? booklet?.entries.first(where: Present.needsConfirm) : nil }
    var openChecks: Int { booklet?.entries.filter(Present.needsConfirm).count ?? 0 }

    /// The age the question gave ("Patientin 55"), checked against the booklet's birth date.
    var askedAge: Int? { parsed?.parsed.age }

    /// The patient explainer's link for the QR (Part A).
    var memoURL: URL? {
        guard let result, !result.vaccines.isEmpty else { return nil }
        let age = birth.map { Present.ageOn($0, asOf) } ?? parsed?.parsed.age
        return Present.memoData(result, asOf, lang, age: age).url
    }

    var plan: [Visit]? { result.flatMap { Present.visitPlan($0, asOf, tr) } }

    /// An answer from the cantonal table alone (no person, no cards).
    var cantonAnswer: AskResult? {
        if result == nil, let d = decision, !d.answer.isEmpty { return d }
        return nil
    }

    var nothingToShow: Bool {
        result == nil && cantonAnswer == nil && (docs?.answer ?? "").isEmpty
            && parsed?.parsed.intent != "out_of_scope" && (parsed?.parsed.others ?? []).isEmpty
            && parsed?.plan != "unknown" && parsed?.plan != "rag"
    }

    /// A person is on screen: the 10-minute timeout applies (not on the splash, the sign-in or an
    /// empty question field).
    var personOnScreen: Bool {
        step != .splash && step != .signIn && (step != .question || !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
    }

    // MARK: - Failures

    func fail(_ e: Error, retry: @escaping () -> Void) {
        if e is CancellationError { return }
        if let e = e as? APIError, e.status == 401 {
            // The session lapsed (12 h) or was revoked: sign in again, then retry from here.
            resume = step == .signIn ? .question : step
            signError = .expired
            step = .signIn
            problem = Problem(kind: .failed, status: 401, retry: retry)
            return
        }
        guard let e = e as? APIError else {
            problem = Problem(kind: .offline, retry: retry)
            return
        }
        if e.status == 503 {
            problem = Problem(kind: e.message.contains("Language model") ? .model : .readerOff, retry: retry)
            return
        }
        if e.status == 413 {
            problem = Problem(kind: .tooLarge, retry: retry)
            return
        }
        problem = Problem(kind: .failed, status: e.status, retry: retry)
    }

    // MARK: - Requests

    private func keepBooklet(_ b: ExtractResult?) {
        bookletNow = b
        booklet = b
    }

    private func request(_ p: ParseResult, _ q: String, _ born: String?, _ given: [String: Bool?]) -> AskRequest {
        // The canton of residence: the question's, an earlier question's, else the booklet address's.
        let context = Carry.withBooklet(known, bookletNow?.residenceCanton)
        var withAge = p.parsed
        withAge.age = p.parsed.age ?? knownAge
        var carried = Carry.carry(withAge, context)
        // The booklet's sex and the questions': agreed, or as the pharmacist chose (bug 18).
        let sex = Carry.sexNow(booklet: Carry.asSex(bookletNow?.sex), asked: Carry.asSex(carried.sex), chosen: sexChosen).sex
        carried.sex = sex
        let entries = (bookletNow?.entries ?? []).filter { !setAside.contains($0.id) }
        return AskRequest(
            question: q, lang: lang.rawValue, parsed: carried,
            profile: born.map { Profile(birthDate: $0, sex: sex, conditions: []) },
            records: entries + told, pharmacyCanton: canton, asOf: asOf, facts: given,
            questionDosesGiven: dosesRead.contains(q))
    }

    /// The documents' answer reads the question's text: when the pharmacist chose the booklet's
    /// birth date over an age in the question, the text says so.
    private func withConfirmedAge(_ req: AskRequest, _ p: ParseResult, _ born: String?) -> AskRequest {
        guard let born, let asked = p.parsed.age else { return req }
        let age = Present.ageOn(born, asOf)
        if abs(age - asked) <= 1 { return req }
        var out = req
        out.question = req.question + " (\(tr("counter.ageContext", ["age": age])))"
        var parsedOut = req.parsed ?? p.parsed
        parsedOut.age = age
        parsedOut.qDe = "\(p.parsed.qDe) (Alter laut Impfausweis: \(age) Jahre)"
        out.parsed = parsedOut
        return out
    }

    /// The parse needs only the question; the context comes with /api/decide.
    private func question0(_ q: String) -> AskRequest {
        AskRequest(question: q, lang: lang.rawValue, records: [], facts: [:], questionDosesGiven: false)
    }

    private func startParse(_ q: String) -> Task<ParseResult, Error> {
        let req = question0(q)
        let api = api
        return Task { try await api.parse(req) }
    }

    /// Asks the documents; the request is kept, so a retry repeats the latest.
    private func askDocuments(_ req: AskRequest) {
        documentsRequest = req
        let api = api
        documents = Task { try await api.reference(req) }
    }

    /// The documents' answer of the latest request; an earlier one, even if it settles later, is dropped.
    private func latestAnswer() async throws -> AskResult? {
        while true {
            guard let pending = documents else { return nil }
            do {
                let found = try await pending.value
                if documents == pending { return found }
            } catch {
                if documents == pending { throw error }
            }
        }
    }

    /// Step 5 → 6: wait for the documents' answer if one was asked for, then let the fog in.
    private func finish(_ s: Int) async {
        step = .finishing
        do {
            let found = try await latestAnswer()
            guard s == session else { return }
            docs = found
            step = .answer
            absorb += 1
        } catch {
            guard s == session else { return }
            fail(error) { [weak self] in
                guard let self else { return }
                problem = nil
                if let again = documentsRequest { askDocuments(again) } else { documents = nil }
                Task { await self.finish(s) }
            }
        }
    }

    // MARK: - Disagreements between the booklet and the question

    /// The booklet and this question disagree on something not decided yet: the choice to show.
    private func disagreement(_ p: ParseResult, _ q: String, _ born: String?, _ given: [String: Bool?], _ skip: [String], _ s: Int) -> Choice? {
        if let born, target != nil, let asked = p.parsed.age {
            let age = Present.ageOn(born, asOf)
            let key = "age:\(born):\(asked)"
            if Carry.agesDiffer(age, asked) && !settled.contains(key) {
                return Choice(
                    text: tr("counter.ageConflict", ["date": Present.swissDate(born), "age": age, "asked": asked]),
                    options: [
                        .init(label: tr("counter.useBooklet", ["date": Present.swissDate(born)])) { [weak self] in
                            self?.settled.insert(key)
                            Task { await self?.run(q, born, given, skip, s) }
                        },
                        .init(label: tr("counter.useQuestion", ["asked": asked])) { [weak self] in
                            // As on the wheel: no birth date, the engine uses the question's age from now on.
                            self?.settled.insert(key)
                            self?.knownAge = asked
                            self?.birth = nil
                            Task { await self?.run(q, nil, given, skip, s) }
                        },
                    ])
            }
        }
        let fromBooklet = Carry.asSex(bookletNow?.sex)
        let fromQuestion = Carry.asSex(Carry.carry(p.parsed, known).sex)
        if let fromBooklet, let fromQuestion, Carry.sexNow(booklet: fromBooklet, asked: fromQuestion, chosen: sexChosen).ask {
            let word = { (x: String) in self.tr("counter.sex.\(x)") }
            let pick = { (x: String) -> () -> Void in
                { [weak self] in
                    self?.sexChosen = x
                    Task { await self?.run(q, born, given, skip, s) }
                }
            }
            return Choice(
                text: tr("counter.sexConflict", ["booklet": word(fromBooklet), "asked": word(fromQuestion)]),
                options: [
                    .init(label: tr("counter.useBookletSex", ["sex": word(fromBooklet)]), pick: pick(fromBooklet)),
                    .init(label: tr("counter.useQuestionSex", ["sex": word(fromQuestion)]), pick: pick(fromQuestion)),
                ])
        }
        return nil
    }

    /// Task 4: a dose the question named against the booklet's dose of the same vaccine on another date.
    private func doseChoice(_ list: [Carry.DoseConflict], _ i: Int, done: @escaping () -> Void) -> Choice {
        let dose = list[i].told
        let record = list[i].record
        let next: () -> Void = { [weak self] in
            guard let self else { return }
            if i + 1 < list.count { choice = doseChoice(list, i + 1, done: done) } else { done() }
        }
        let earlier = record.id.hasPrefix("told-")
        let values: [String: Any] = [
            "vaccine": Present.recordLabel(dose, tr), "booklet": Present.recordDate(record), "asked": Present.recordDate(dose),
        ]
        return Choice(
            text: tr(earlier ? "counter.doseConflictEarlier" : "counter.doseConflict", values),
            options: [
                .init(label: tr(earlier ? "counter.useEarlierDose" : "counter.useBookletDose", ["date": Present.recordDate(record)])) { [weak self] in
                    self?.told.removeAll { $0.id == dose.id }
                    next()
                },
                .init(label: tr("counter.useQuestionDose", ["date": Present.recordDate(dose)])) { [weak self] in
                    if earlier { self?.told.removeAll { $0.id == record.id } } else { self?.setAside.insert(record.id) }
                    next()
                },
                .init(label: tr("counter.useBothDoses"), pick: next),
            ])
    }

    // MARK: - Steps 3 → 4/5

    /// The plan from the parse decides what runs; the engine answers at once.
    func run(_ q: String, _ born: String?, _ given: [String: Bool?], _ skip: [String], _ sIn: Int? = nil) async {
        let s = sIn ?? session
        guard s == session else { return }  // started for a person who has been reset since
        step = .thinking
        problem = nil
        do {
            let task = parsing ?? startParse(q)
            parsing = task
            let p: ParseResult
            do { p = try await task.value } catch {
                if parsing == task { parsing = nil }  // the retry parses again
                throw error
            }
            guard s == session else { return }
            parsed = p
            if let a = p.parsed.age { knownAge = a }
            known = Carry.remember(known, p.parsed)
            if p.plan == "unknown" { return await finish(s) }
            if let read = bookletNow, let born {
                let entries = read.entries.map { entry -> VaccinationRecord in
                    guard let date = entry.date else { return entry }
                    let length = entry.precision == "year" ? 4 : entry.precision == "month" ? 7 : 10
                    if date.prefix(length) >= born.prefix(length) { return entry }
                    var e = entry
                    var flags = entry.flagList
                    if !flags.contains("before_birth") { flags.append("before_birth") }
                    e.flags = flags
                    return e
                }
                if entries.contains(where: Present.needsConfirm) {
                    step = .booklet
                    confirming = true
                    checkTotal = entries.filter(Present.needsConfirm).count
                    var updated = read
                    updated.entries = entries
                    keepBooklet(updated)
                    return
                }
            }
            if p.plan != "rag", let ask = disagreement(p, q, born, given, skip, s) {
                choice = ask
                step = .choice
                return
            }
            var current = given
            for (k, v) in p.parsed.factUpdates ?? [:] { current.updateValue(v, forKey: k) }
            facts = current
            let req = request(p, q, born, current)
            if p.plan != "rules" && documents == nil { askDocuments(withConfirmedAge(req, p, born)) }
            if p.plan == "rag" { return await finish(s) }
            let data = try await api.decide(req)
            guard s == session else { return }
            let before = told.count
            told = Carry.keepTold(told, data.told ?? [])
            dosesRead.insert(q)
            // A dose the question named on another date than the booklet's: shown with it, asked.
            let differing = Carry.doseConflicts(Array(told[before...]), req.records)
            if !differing.isEmpty {
                choice = doseChoice(differing, 0) { [weak self] in Task { await self?.run(q, born, given, skip, s) } }
                step = .choice
                return
            }
            if data.assessment == nil && !data.answer.isEmpty {
                // The cantonal table answered on its own: no documents' answer to wait for.
                documents = nil
                decision = data
                return await finish(s)
            }
            if (data.missing ?? []).contains("age") {
                step = .birth
                return
            }
            decision = data
            if !openQuestions(data, skip).isEmpty { step = .clarify } else { await finish(s) }
        } catch {
            guard s == session else { return }
            fail(error) { [weak self] in
                guard let self else { return }
                parsing = parsing ?? startParse(q)
                Task { await self.run(q, born, given, skip) }
            }
        }
    }

    // MARK: - Reset ("Neue Person", timeout, sign-out)

    func reset() {
        askOpen = false
        idleCleared = false
        session += 1
        introHint = false
        bookletDone = false
        knownAge = nil
        known = .nobody
        told = []
        settled = []
        sexChosen = nil
        setAside = []
        dosesRead = []
        choice = nil
        birthTask?.cancel()
        parsing = nil
        documents = nil
        documentsRequest = nil
        photos = []
        photoCount = 0
        notice = nil
        typingOpen = false
        typing = false
        typeError = nil
        confirming = false
        checkHistory = []
        checkTotal = 0
        pendingBirth = nil
        question = ""
        text = ""
        parsed = nil
        keepBooklet(nil)
        reading = false
        birth = nil
        target = nil
        facts = [:]
        skipped = []
        history = []
        decision = nil
        docs = nil
        problem = nil
        showRecords = false
        wheelPhase = .year
        step = .question
    }

    /// No input for 10 minutes while a person is on screen: as "Neue Person".
    func idleReset() {
        reset()
        idleCleared = true
    }

    // MARK: - Step 1

    /// The parse starts now and runs while the pharmacist photographs the booklet.
    func submit(_ raw: String) {
        let q = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !q.isEmpty, !leaving else { return }
        caret = nil
        idleCleared = false
        introHint = false
        session += 1
        birthTask?.cancel()
        let s = session
        question = q
        parsed = nil
        decision = nil
        docs = nil
        history = []
        skipped = []
        problem = nil
        documents = nil
        documentsRequest = nil
        parsing = startParse(q)
        // The same person, a further question: booklet (or its skip) and age are already known.
        if birth != nil || bookletDone {
            text = ""
            notice = nil
            typingOpen = false
            let born = birth
            let given = facts
            Task { await run(q, born, given, []) }
            return
        }
        // The pulse plays out in the field first; then the field turns into the booklet zone.
        let wait = Config.uiTesting ? 0 : Self.pulseSeconds
        leaving = true
        dropEnter = !Config.uiTesting
        DispatchQueue.main.asyncAfter(deadline: .now() + wait) { [weak self] in
            guard let self else { return }
            leaving = false
            guard s == session else { return }
            text = ""
            step = .booklet
            DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in self?.dropEnter = false }
        }
    }

    // MARK: - Step 1.5, the booklet

    /// After the booklet (or its skip): the birth date from the booklet, the question or the wheel.
    func afterBooklet(_ read: ExtractResult?) async {
        let s = session
        bookletDone = true
        problem = nil
        if let bd = read?.birthDate {
            let parts = bd.split(separator: "-").compactMap { Int($0) }
            if parts.count == 3 { target = BirthDate(year: parts[0], month: parts[1], day: parts[2]) }
            // The parse runs alongside; its age is compared with the booklet's date at the wheel.
            if let task = parsing {
                Task { if let p = try? await task.value, s == self.session { self.parsed = p } }
            }
            pendingBirth = nil
            wheelPhase = .year
            step = .birth
            return
        }
        step = .thinking
        do {
            let task = parsing ?? startParse(question)
            parsing = task
            let p = try await task.value
            guard s == session else { return }
            parsed = p
            // An age in the question is enough; a reference question needs none; nor does a
            // question only about the canton ("may a pharmacy in GE give RSV?").
            let cantonOnly = !p.parsed.vaccineList.isEmpty && p.parsed.askList == ["pharmacy_permission"]
            let needsAge = (p.plan == "rules" || p.plan == "rules+rag") && p.parsed.age == nil && knownAge == nil && !cantonOnly
            if needsAge {
                pendingBirth = nil
                wheelPhase = .year
                step = .birth
            } else {
                await run(question, nil, facts, [])
            }
        } catch {
            guard s == session else { return }
            fail(error) { [weak self] in
                guard let self else { return }
                parsing = startParse(question)
                Task { await self.afterBooklet(read) }
            }
        }
    }

    /// A birth date the reader was unsure of is not taken: the pharmacist enters it.
    private func withoutUnclearDate(_ read: ExtractResult) -> ExtractResult {
        guard read.warningList.contains(where: { $0.hasPrefix("birth_date_") }) else { return read }
        var r = read
        r.birthDate = nil
        return r
    }

    /// Anything the reader could not do stops at BookletNotice; a clean reading goes straight on.
    private func takeBooklet(_ read: ExtractResult, count: Int) {
        keepBooklet(read)
        let codes = Present.noticeCodes(read, photos: count)
        let r = ReadWarnings(codes, photos: count)
        if r.failed || !r.lines.isEmpty || r.date != nil {
            notice = codes
            return
        }
        confirmThen(read)
    }

    /// Uncertain entries first (one question each), then on as after any booklet.
    private func confirmThen(_ read: ExtractResult) {
        keepBooklet(read)
        if read.entries.contains(where: Present.needsConfirm) {
            if !confirming {
                checkHistory = []
                checkTotal = read.entries.filter(Present.needsConfirm).count
            }
            confirming = true
            return
        }
        confirming = false
        Task { await afterBooklet(read) }
    }

    /// A checked entry no longer needs a check: confirmed, or without its date (unreadable).
    private func settle(_ r: VaccinationRecord, keepDate: Bool) -> VaccinationRecord {
        var out = r
        out.confidence = 1
        out.flags = r.flagList.filter { Present.informative.contains($0) }
        if !keepDate {
            out.date = nil
            out.datePrecision = "day"
        }
        return out
    }

    private func replaceEntry(_ old: VaccinationRecord, with by: [VaccinationRecord]) {
        guard let b = booklet, let i = b.entries.firstIndex(of: old) else { return }
        var updated = b
        updated.entries.replaceSubrange(i...i, with: by)
        confirmThen(updated)
    }

    private func checkQuestion(_ r: VaccinationRecord) -> String { "\(Present.recordLabel(r, tr)) · \(Present.recordDate(r))" }

    /// EntryCheck "Stimmt" / "Unleserlich".
    func checkEntry(keep: Bool) {
        guard let r = currentCheck else { return }
        if keep && r.flagList.contains(where: { $0 == "before_birth" || $0 == "future_date" }) {
            typeError = tr("counter.invalidDoseDate")
            return
        }
        typeError = nil
        let answer = keep ? tr("counter.check.ok") : tr("counter.check.illegible")
        checkHistory.append(Turn(question: checkQuestion(r), answer: answer))
        replaceEntry(r, with: [settle(r, keepDate: keep)])
    }

    /// EntryCheck "Korrigieren": the typed line is read like BookletText and replaces the entry.
    func correctEntry(_ typed: String) async {
        guard let r = currentCheck else { return }
        let s = session
        typing = true
        typeError = nil
        defer { if s == session { typing = false } }
        do {
            let data = try await api.bookletText(typed, lang: lang)
            guard s == session else { return }
            if data.entries.isEmpty {
                typeError = tr("counter.text.nothing")
                return
            }
            // The pharmacist typed the entry anew: that is its confirmation.
            checkHistory.append(Turn(question: checkQuestion(r), answer: typed))
            replaceEntry(r, with: data.entries.map { Present.needsConfirm($0) ? $0 : settle($0, keepDate: true) })
        } catch {
            guard s == session else { return }
            typeError = typedError(error)
        }
    }

    private func typedError(_ e: Error) -> String {
        guard let e = e as? APIError else { return tr("counter.problem.offline") }
        if e.status == 503 { return tr("counter.text.off") }
        if e.status == 422 { return tr("counter.text.tooLong") }
        return tr("counter.text.failed", ["status": e.status])
    }

    /// The booklet's photos (JPEG), read by the server's vision model.
    func readPhotos(_ files: [Data]) async {
        guard !files.isEmpty else { return }
        let s = session
        photos = files
        photoCount = files.count
        notice = nil
        reading = true
        problem = nil
        defer { if s == session { reading = false } }
        do {
            let data = try await api.extractBooklet(files)
            if s == session { takeBooklet(data, count: files.count) }
        } catch {
            guard s == session else { return }
            // The reader is off: the notice offers typing the vaccinations instead.
            if let e = error as? APIError, e.status == 503 {
                notice = ["service_unavailable"]
            } else {
                fail(error) { [weak self] in Task { await self?.readPhotos(files) } }
            }
        }
    }

    /// "Neu aufnehmen": photo n (1-based) is replaced, the others stay, all are read again.
    func retake(_ n: Int, with photo: Data) {
        var list = photos
        guard n >= 1, n <= list.count else { return }
        list[n - 1] = photo
        Task { await readPhotos(list) }
    }

    /// Go on with what was read ("Mit dem Gelesenen weiter", "Weiter zum Geburtsdatum").
    func continueRead() {
        notice = nil
        typingOpen = false
        if let b = booklet, !b.entries.isEmpty { confirmThen(withoutUnclearDate(b)) } else { Task { await afterBooklet(nil) } }
    }

    func skipBooklet() {
        notice = nil
        typingOpen = false
        keepBooklet(nil)
        Task { await afterBooklet(nil) }
    }

    func otherPhoto() {
        notice = nil
        keepBooklet(nil)
        photos = []
        photoCount = 0
    }

    func openTyping() {
        typeError = nil
        typingOpen = true
    }

    /// BookletText: the typed entries join what the photos gave, then on as after a scan.
    func submitTyped(_ typed: String) async {
        let s = session
        typing = true
        typeError = nil
        defer { if s == session { typing = false } }
        do {
            let data = try await api.bookletText(typed, lang: lang)
            guard s == session else { return }
            if data.entries.isEmpty {
                typeError = tr("counter.text.nothing")
                return
            }
            let before = booklet.map(withoutUnclearDate)
            let merged = ExtractResult(
                entries: (before?.entries ?? []) + data.entries,
                birthDate: before?.birthDate ?? data.birthDate,
                birthDateRaw: before?.birthDateRaw ?? data.birthDateRaw,
                sex: before?.sex ?? data.sex,
                residenceCanton: before?.residenceCanton ?? data.residenceCanton,
                warnings: (before?.warningList ?? []) + data.warningList,
                snapshotId: data.snapshotId)
            typingOpen = false
            confirmThen(merged)
        } catch {
            guard s == session else { return }
            typeError = typedError(error)
        }
    }

    // MARK: - Step 2, the birth date

    /// Read from the booklet or picked by hand: nothing moves on until "Bestätigen".
    func onBirth(_ date: BirthDate) {
        guard step == .birth else { return }
        pendingBirth = date
    }

    func stepBack(_ to: WheelPhase) {
        pendingBirth = nil
        wheelBack = (to, (wheelBack?.key ?? 0) + 1)
    }

    /// The birth date is set: on to the engine, in the session it was chosen in.
    func confirmBirth(_ date: BirthDate, decided: Bool = false) async {
        let s = session
        if target != nil && !decided {
            // "Bestätigen" may come before the question is parsed: compare with its age once it is.
            let p = try? await parsing?.value
            guard s == session else { return }
            if let p { parsed = p }
            if let asked = p?.parsed.age, abs(Present.ageOn(date.iso, asOf) - asked) > 1 {
                pendingBirth = date
                return
            }
        }
        // Decided on the wheel: the same disagreement is not asked again for this question.
        if decided, let asked = askedAge { settled.insert("age:\(date.iso):\(asked)") }
        pendingBirth = nil
        birth = date.iso
        birthTask?.cancel()
        let q = question
        let given = facts
        let skip = skipped
        birthTask = Task { await run(q, date.iso, given, skip, s) }
    }

    /// The question's age wins over the booklet's date: no birth date, the engine uses the age.
    func chooseAskedAge() {
        let s = session
        pendingBirth = nil
        birth = nil
        birthTask?.cancel()
        let q = question
        let given = facts
        let skip = skipped
        birthTask = Task { await run(q, nil, given, skip, s) }
    }

    /// The wheel ends 16 years ago by default; a booklet date outside that must not be moved silently.
    var wheelMax: Int {
        let thisYear = Int(asOf.prefix(4)) ?? 2026
        return min(thisYear, max(thisYear - 16, target?.year ?? 0))
    }

    var wheelMin: Int {
        let thisYear = Int(asOf.prefix(4)) ?? 2026
        return min(thisYear - 110, target?.year ?? thisYear)
    }

    // MARK: - Step 4, follow-up questions

    func onAnswer(_ id: String, again: Bool = false) async {
        guard let current = currentQuestion, let parsed else { return }
        let s = session
        let label = id == "yes" ? tr("answer.yes") : id == "no" ? tr("answer.no") : tr("counter.dontKnow")
        var given = facts
        given.updateValue(id == "skip" ? nil : (id == "yes"), forKey: current.fact)
        let skip = id == "skip" ? skipped + [current.fact] : skipped
        problem = nil
        if !again { history.append(Turn(question: questionText(current.fact), answer: label)) }
        facts = given
        skipped = skip
        do {
            let data = try await api.decide(request(parsed, question, birth, given))
            guard s == session else { return }
            told = Carry.keepTold(told, data.told ?? [])
            decision = data
            if !openQuestions(data, skip).isEmpty { return }
            // The last answer: the documents are asked again with the answers, else the text under
            // the cards contradicts them. Not when nothing was asked: no second call.
            if documents != nil { askDocuments(withConfirmedAge(request(parsed, question, birth, given), parsed, birth)) }
            await finish(s)
        } catch {
            guard s == session else { return }
            fail(error) { [weak self] in Task { await self?.onAnswer(id, again: true) } }
        }
    }

    // MARK: - Splash and sign-in

    /// Is sign-in on? Asked once; without an answer (API down) the counter opens as before.
    private func checkSession() async {
        do {
            let info = try await api.authMe()
            needSignIn = info.enabled && info.login == nil
            signedIn = info.enabled && info.login != nil
            if needSignIn == true && step == .question { step = .signIn }
        } catch {
            needSignIn = false
        }
    }

    /// After the splash: sign in first when the server asks for it, else straight to the question.
    func afterSplash(caret: CaretRect? = nil) {
        Self.splashShown = true
        self.caret = caret
        resume = .question
        if needSignIn != true { introHint = true }
        step = needSignIn == true ? .signIn : .question
    }

    func signIn(login: String, password: String) async {
        signBusy = true
        defer { signBusy = false }
        do {
            _ = try await api.authLogin(login: login, password: password)
            needSignIn = false
            signedIn = true
            signError = nil
        } catch {
            let tooMany = (error as? APIError)?.status == 429
            retryAfter = tooMany ? (error as? APIError)?.retryAfter : nil
            signError = tooMany ? .tooMany : .failed
        }
    }

    /// After sign-in, return to the step the pharmacist was on.
    func unlocked() {
        caret = nil
        introHint = true
        step = resume
    }

    /// "Abmelden": the session ends and the person's data goes, as with "Neue Person".
    func signOut() async {
        reset()
        signedIn = false
        signError = nil
        needSignIn = true
        resume = .question
        step = .signIn
        await api.authLogout()
    }
}
