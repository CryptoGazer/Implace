//
//  Present.swift
//  Implace
//
//  Engine results in the design's terms (apps/web/src/components/counter/present.ts, line by
//  line). Everything decided here is wording: statuses, dates, permission and coverage come from
//  the server, the screen never computes them.
//

import Foundation

/// The screen's words in one language: tr("key", ["n": 2]) as next-intl's t, tr.d for the
/// design system's own strings.
struct Tr {
    let lang: Lang
    func callAsFunction(_ key: String, _ values: [String: Any] = [:]) -> String {
        Strings.shared.t(key, lang, values)
    }
    func has(_ key: String) -> Bool { Strings.shared.has(key, lang) }
    func d(_ key: String, _ values: [String: Any] = [:]) -> String { Strings.shared.d(key, lang, values) }
}

/// The design's seven statuses (VaccineCard `status`).
enum CardStatus: String, CaseIterable {
    case current, series, booster, catchup, missing, illegible, notRecommended

    /// Cards to act on come first after a scan (design: STATUS_ORDER).
    static let order: [CardStatus] = [.catchup, .booster, .missing, .illegible, .series, .current, .notRecommended]
    static let action: Set<CardStatus> = [.catchup, .booster, .missing, .illegible]
}

private let STATUS: [String: CardStatus] = [
    "UP_TO_DATE": .current,
    "SERIES_IN_PROGRESS": .series,
    "BOOSTER_DUE": .booster,
    "CATCH_UP_NEEDED": .catchup,
    "INFO_MISSING": .missing,
    "UNREADABLE_ENTRY": .illegible,
    "NOT_INDICATED": .notRecommended,
]

/// The syringe shows the shot, not the protection (Timur, 06.12), in three looks only:
/// green = give it here now; grey = a shot is needed, but not here or not now; empty = nothing.
struct SyringeLook: Equatable {
    var level: Double
    var storm: Double
    var grey: Bool
    var density: Double

    static let empty = SyringeLook(level: 0, storm: 0, grey: false, density: 1)
}

struct SourceItem: Hashable {
    /// Verbatim, in the language of the document; never translated or shortened.
    var quote: String
    var document: String
    var version: String?
    var page: Int?
    var url: String?
    var lang: Lang
}

struct CalcLine: Hashable {
    var label: String
    var value: String?
}

struct VaccineCardModel: Identifiable, Equatable {
    var id: String
    var urgent: Bool
    var syringe: SyringeLook
    var name: String
    var status: CardStatus
    var due: String?
    /// "hier erlaubt", "Arzt nötig" or the permission in words; `placeStrong` for the doctor.
    var place: String?
    var placeStrong: Bool
    var payment: String?
    var why: String?
    var calculation: [CalcLine]
    var sources: [SourceItem]
}

struct Visit: Identifiable, Equatable {
    var id: String
    var label: String
    var now: Bool
    var items: [(vaccine: String, label: String)]

    static func == (a: Visit, b: Visit) -> Bool {
        a.id == b.id && a.label == b.label && a.now == b.now && a.items.map(\.label) == b.items.map(\.label)
    }
}

enum Present {
    /// 14.06.1958 in every language (design: one date format for DE, FR, IT and EN).
    static func swissDate(_ iso: String) -> String {
        let parts = iso.prefix(10).split(separator: "-").map(String.init)
        if parts.count == 3 { return "\(parts[2]).\(parts[1]).\(parts[0])" }
        if parts.count == 2 { return "\(parts[1]).\(parts[0])" }  // a month-only date ("2026-02")
        return iso
    }

    /// Full years on a day, both as YYYY-MM-DD.
    static func ageOn(_ birth: String, _ on: String) -> Int {
        let b = birth.split(separator: "-").compactMap { Int($0) }
        let d = on.split(separator: "-").compactMap { Int($0) }
        guard b.count == 3, d.count == 3 else { return 0 }
        return d[0] - b[0] - ((d[1] < b[1] || (d[1] == b[1] && d[2] < b[2])) ? 1 : 0)
    }

    /// A booklet entry's date as precisely as it was read: 1977, 06.2013 or 14.05.2019.
    static func recordDate(_ r: VaccinationRecord) -> String {
        guard let date = r.date else { return r.dateRaw ?? "—" }
        switch r.precision {
        case "year": return String(date.prefix(4))
        case "month": return swissDate(String(date.prefix(7)))
        default: return swissDate(date)
        }
    }

    private static func isIsoDate(_ s: String) -> Bool {
        s.range(of: #"^\d{4}-\d{2}-\d{2}$"#, options: .regularExpression) != nil
    }

    private static func calcSteps(_ v: VaccineAssessment) -> [CalcStep] {
        (v.calculation ?? []).filter { $0.step != "due" }
    }

    /// The calculation on the card, without its "due" step (the due line says the result).
    private static func steps(_ v: VaccineAssessment, _ t: Tr) -> [CalcLine] {
        calcSteps(v).map { s in
            CalcLine(
                label: t.has("step.\(s.step)") ? t("step.\(s.step)") : s.step,
                value: s.step == "age_at_last_dose" ? t("step.years", ["n": Int(s.value) ?? 0]) : stepValue(s.value, t))
        }
    }

    private static func stepValue(_ raw: String, _ t: Tr) -> String? {
        if let m = raw.firstMatch(of: #/^\+(\d+)([ym])$/#) {
            return t(m.2 == "y" ? "step.plusYears" : "step.plusMonths", ["n": Int(m.1) ?? 0])
        }
        if let m = raw.firstMatch(of: #/^(\d{4}-\d{2}-\d{2}) (.+)$/#) {
            return "\(swissDate(String(m.1))) \(m.2)"
        }
        if raw.isEmpty { return nil }
        return isIsoDate(raw) ? swissDate(raw) : raw
    }

    /// The due line goes when the calculation's last step already names that date.
    private static func dueLine(_ v: VaccineAssessment, _ today: String, _ t: Tr) -> String? {
        if let last = calcSteps(v).last, let d = v.dueDate, last.value == d { return nil }
        return due(v, today, t)
    }

    private static func due(_ v: VaccineAssessment, _ today: String, _ t: Tr) -> String? {
        guard let d = v.dueDate else { return nil }
        let date = swissDate(d)
        return d <= today ? t("counter.dueSince", ["date": date]) : t("counter.dueFrom", ["date": date])
    }

    /// "hier erlaubt" / "Arzt nötig" are the design's own words; the other permissions get ours.
    private static func place(_ v: VaccineAssessment, _ t: Tr) -> (String?, Bool) {
        if v.status == "NOT_INDICATED" { return (nil, false) }
        if v.doctorRequired || v.permission == "NOT_ALLOWED" { return (t.d("place.doctor"), true) }
        if v.permission == "ALLOWED" { return (t.d("place.here"), false) }
        return (t("counter.place.\(v.permission)"), false)
    }

    private static func payment(_ v: VaccineAssessment, _ t: Tr) -> String? {
        if v.status == "NOT_INDICATED" { return nil }
        let now: String
        switch v.coverage {
        case "COVERED": now = t.d("pay.insurance")
        case "NOT_COVERED": now = t.d("pay.self")
        default: now = t("counter.pay.\(v.coverage)")
        }
        guard let change = v.coverageChange else { return now }
        // The coverage changes on a date (D03: pharmacy without medical order from 1 Jan 2027).
        let head = v.coverage == "COVERED" ? t("counter.pay.COVERED") : v.coverage == "NOT_COVERED" ? t("counter.pay.NOT_COVERED") : now
        return "\(head) · \(t("counter.pay.from", ["date": swissDate(change.validFrom)]))"
    }

    private static func why(_ v: VaccineAssessment, _ t: Tr) -> String? {
        let reasons = (v.reasons ?? []).map { t.has("reason.\($0)") ? t("reason.\($0)") : $0 }
        let doctor = (v.doctorReasons ?? []).map { t("doctor.\($0)") }
        let all = reasons + doctor
        return all.isEmpty ? nil : all.joined(separator: ". ") + "."
    }

    /// A title that ends in its own date ("… (Stand 11.11.2026)") loses it: the version shows it.
    private static func withoutOwnDate(_ title: String, _ date: String?) -> String {
        guard let date else { return title }
        let tail = " (Stand \(swissDate(date)))"
        return title.hasSuffix(tail) ? String(title.dropLast(tail.count)) : title
    }

    static func source(_ c: Citation) -> SourceItem {
        SourceItem(
            quote: c.quote,
            document: c.title.map { "\(c.doc) · \(withoutOwnDate($0, c.date))" } ?? c.doc,
            version: c.date.map(swissDate),
            page: c.page,
            url: c.url,
            lang: quoteLang(c.doc))
    }

    /// The language a quote is in: D01-FR / D01-IT are the official French and Italian editions.
    static func quoteLang(_ doc: String) -> Lang {
        if let m = doc.firstMatch(of: #/-(FR|IT)$/#.ignoresCase()) { return Lang(rawValue: m.1.lowercased()) ?? .de }
        return .de
    }

    static func vaccineCard(_ v: VaccineAssessment, _ citations: [String: Citation], _ today: String, _ t: Tr) -> VaccineCardModel {
        let (placeText, strong) = place(v, t)
        return VaccineCardModel(
            id: v.vaccine,
            urgent: dueNow(v, today),
            syringe: syringeLook(v, today),
            name: t("vaccine.\(v.vaccine)"),
            status: STATUS[v.status] ?? .missing,
            due: dueLine(v, today, t),
            place: placeText,
            placeStrong: strong,
            payment: payment(v, t),
            why: why(v, t),
            calculation: steps(v, t),
            sources: (v.citations ?? []).compactMap { citations[$0].map(source) })
    }

    /// Due today: a booster or catch-up, or the next dose of a series whose date has come.
    static func dueNow(_ v: VaccineAssessment, _ today: String) -> Bool {
        if v.status == "BOOSTER_DUE" || v.status == "CATCH_UP_NEEDED" { return v.dueDate == nil || v.dueDate! <= today }
        return v.status == "SERIES_IN_PROGRESS" && v.dueDate != nil && v.dueDate! <= today
    }

    private static let incomplete: Set<String> = ["INFO_MISSING", "UNREADABLE_ENTRY"]

    /// The one-line summary above the syringes. "Nothing due" only when nothing is missing and no
    /// question was skipped: an incomplete answer never reassures.
    static func summary(_ result: AssessResult, _ today: String, open: Int, _ t: Tr, withPlan: Bool) -> String {
        let names = { (vs: [VaccineAssessment]) in vs.map { t("vaccine.\($0.vaccine)") }.joined(separator: ", ") }
        let dueList = result.vaccines.filter { dueNow($0, today) }
        let missing = result.vaccines.filter { incomplete.contains($0.status) }
        let doctor = result.vaccines.filter(\.doctorRequired)
        var parts: [String] = []
        if !withPlan && !dueList.isEmpty { parts.append(t("assistant.summaryDue", ["list": names(dueList)])) }
        if !withPlan && dueList.isEmpty && missing.isEmpty && open == 0 { parts.append(t("assistant.summaryNothing")) }
        if !missing.isEmpty { parts.append(t("assistant.summaryIncomplete", ["list": names(missing)])) }
        if !withPlan && !doctor.isEmpty { parts.append(t("assistant.summaryDoctor", ["count": doctor.count])) }
        if open > 0 { parts.append(t("assistant.summaryQuestions", ["count": open])) }
        return parts.joined(separator: " ")
    }

    private static let planned: Set<String> = ["BOOSTER_DUE", "CATCH_UP_NEEDED", "SERIES_IN_PROGRESS"]

    /// The visit plan above the cards: "Heute hier", "Beim Arzt", "Ab <date>". Under two: none.
    static func visitPlan(_ result: AssessResult, _ today: String, _ t: Tr) -> [Visit]? {
        let name = { (v: VaccineAssessment) in t("vaccine.\(v.vaccine)").replacingOccurrences(of: "-", with: "\u{2011}") }
        var here: [(String, String)] = []
        var doctor: [(String, String)] = []
        var later: [String: [(String, String)]] = [:]
        for v in result.vaccines {
            switch visitOf(v, today) {
            case "now": here.append((v.vaccine, name(v)))
            case "doctor": doctor.append((v.vaccine, name(v)))
            case "later":
                guard let d = v.dueDate else { continue }
                let n = nextDose(v)
                let label = n.map { "\(name(v)), \(t("plan.dose", ["n": $0]))" } ?? name(v)
                later[d, default: []].append((v.vaccine, label))
            default: break
            }
        }
        var visits: [Visit] = []
        if !here.isEmpty { visits.append(Visit(id: "now", label: t("plan.now"), now: true, items: here.map { ($0.0, $0.1) })) }
        if !doctor.isEmpty { visits.append(Visit(id: "doctor", label: t("plan.doctor"), now: false, items: doctor.map { ($0.0, $0.1) })) }
        for date in later.keys.sorted() {
            visits.append(Visit(id: date, label: t("plan.from", ["date": swissDate(date)]), now: false, items: later[date]!.map { ($0.0, $0.1) }))
        }
        return visits.reduce(0) { $0 + $1.items.count } >= 2 ? visits : nil
    }

    /// Which visit a vaccine belongs to: now here, now at the doctor, a later date, or none.
    static func visitOf(_ v: VaccineAssessment, _ today: String) -> String? {
        guard planned.contains(v.status) else { return nil }
        if dueNow(v, today) {
            let allowed = !v.doctorRequired && (v.permission == "ALLOWED" || v.permission == "FOLLOW_UP_ONLY")
            return allowed ? "now" : "doctor"
        }
        if let d = v.dueDate, d > today { return "later" }
        return nil
    }

    private static let green = 2.5
    static func syringeLook(_ v: VaccineAssessment, _ today: String) -> SyringeLook {
        let visit = incomplete.contains(v.status) ? "doctor" : visitOf(v, today)
        if visit == "now" { return SyringeLook(level: 0.9, storm: 1, grey: false, density: green) }
        if visit != nil { return SyringeLook(level: 0.9, storm: 0.1, grey: true, density: 1) }
        return .empty
    }

    /// The number of a series' next dose: one after the last dose its calculation names.
    static func nextDose(_ v: VaccineAssessment) -> Int? {
        guard v.status == "SERIES_IN_PROGRESS" else { return nil }
        let last = (v.calculation ?? []).compactMap { s -> Int? in
            guard let m = s.step.firstMatch(of: #/^dose_(\d+)$/#) else { return nil }
            return Int(m.1)
        }.max() ?? 0
        return last > 0 ? last + 1 : nil
    }

    /// The patient explainer's data (Part A): the same visits as the plan, and what is up to date.
    static func memoData(_ result: AssessResult, _ today: String, _ lang: Lang, age: Int?) -> MemoData {
        var data = MemoData(lang: lang, today: today, age: age)
        for v in result.vaccines {
            guard let id = MemoVaccine(rawValue: v.vaccine) else { continue }
            switch visitOf(v, today) {
            case "now": data.now.append(id)
            case "doctor": data.doctor.append(id)
            case "later": if let d = v.dueDate { data.later.append((d, id, nextDose(v))) }
            default: if v.status == "UP_TO_DATE" { data.ok.append(id) }
            }
        }
        return data
    }

    /// A booklet entry as the pharmacist reads it: vaccines outside our list show what was printed.
    static func recordLabel(_ r: VaccinationRecord, _ t: Tr) -> String {
        if !r.antigens.isEmpty { return r.antigens.map { t("vaccine.\($0)") }.joined(separator: " + ") }
        return r.productRaw ?? r.sectionRaw ?? "?"
    }

    private static let checkBelow = 0.85
    /// Flags that describe an entry but cast no doubt on it ('lt. Pat.', 'recopié', not our vaccine).
    static let informative: Set<String> = ["self_reported", "transcribed", "not_tracked"]
    private static let dateFlags: Set<String> = [
        "illegible_date", "low_confidence_date", "future_date", "before_birth", "exp_as_date", "year_only", "month_only",
    ]
    private static let productFlags: Set<String> = ["unknown_product", "fuzzy_product"]

    /// What made the reader unsure of an entry (EntryCheck `doubt`): date, product or other.
    static func doubt(_ r: VaccinationRecord) -> String {
        if r.flagList.contains(where: productFlags.contains) { return "product" }
        if r.flagList.contains(where: dateFlags.contains) || r.conf < checkBelow { return "date" }
        return "other"
    }

    /// Flagged or uncertain entries are marked "prüfen" (any flag or confidence < 0.85).
    static func needsCheck(_ r: VaccinationRecord) -> Bool {
        r.conf < checkBelow || r.flagList.contains { !informative.contains($0) }
    }

    /// An entry to confirm before the engine sees it; what the pharmacist typed is not asked back.
    static func needsConfirm(_ r: VaccinationRecord) -> Bool {
        r.flagList.contains { $0 == "future_date" || $0 == "before_birth" } || (r.source != "manual" && needsCheck(r))
    }

    private static let whole: Set<String> = ["no_entries", "too_many_photos", "service_unavailable"]

    /// The reader's warnings for BookletNotice; merged duplicate pages are no problem.
    static func noticeCodes(_ read: ExtractResult, photos: Int) -> [String] {
        var codes = read.warningList.filter { !$0.hasPrefix("duplicates_merged") }
        let hard = Set(codes.filter { $0.range(of: #"^(page_unreadable|timeout_page|not_an_image):"#, options: .regularExpression) != nil }
            .map { String($0.split(separator: ":").last ?? "") })
        let allUnreadable = photos > 0 && hard.count >= photos
        if read.entries.isEmpty && !allUnreadable && !codes.contains(where: whole.contains) { codes.append("no_entries") }
        return codes
    }

    /// Booklet warning codes ("photo_blurry:2") as sentences; unknown codes are shown as they are.
    static func warningText(_ code: String, _ t: Tr) -> String {
        let parts = code.split(separator: ":", maxSplits: 1).map(String.init)
        let key = "counter.warning.\(parts[0])"
        return t.has(key) ? t(key, ["n": parts.count > 1 ? parts[1] : ""]) : code
    }
}

/// The design system's readWarnings: what BookletNotice shows for the reader's codes.
struct ReadWarnings {
    var failed: Bool
    var whole: [String]
    var allUnreadable: Bool
    var lines: [(n: Int, code: String, hard: Bool)]
    var date: String?

    static let photoSoft = ["photo_small", "photo_blurry", "photo_dark"]
    static let photoHard = ["page_unreadable", "timeout_page", "not_an_image"]
    static let wholeCodes = ["no_entries", "too_many_photos", "service_unavailable"]
    static let dateCodes = ["birth_date_conflict", "birth_date_unclear"]

    init(_ warnings: [String], photos: Int?) {
        var perPhoto: [Int: [String]] = [:]
        var flags: [String] = []
        for w in warnings {
            let parts = w.split(separator: ":").map(String.init)
            if parts.count > 1, let n = Int(parts[1]) { perPhoto[n, default: []].append(parts[0]) } else { flags.append(parts[0]) }
        }
        let numbers = perPhoto.keys.sorted()
        let hardPhotos = numbers.filter { perPhoto[$0]!.contains(where: Self.photoHard.contains) }
        allUnreadable = (photos ?? 0) > 0 && hardPhotos.count >= photos!
        whole = flags.filter(Self.wholeCodes.contains)
        failed = !whole.isEmpty || allUnreadable
        date = flags.first(where: Self.dateCodes.contains)
        lines = numbers.map { n in
            let codes = perPhoto[n]!
            let code = codes.first(where: Self.photoHard.contains) ?? codes.first(where: Self.photoSoft.contains) ?? codes[0]
            return (n, code, Self.photoHard.contains(code))
        }
    }
}
