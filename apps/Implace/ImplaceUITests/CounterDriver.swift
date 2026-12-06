//
//  CounterDriver.swift
//  ImplaceUITests
//
//  Drives the counter like a pharmacist: types the question, handles the booklet step (typed
//  entries or "Ohne Impfausweis weiter"), the birth date, a choice, every follow-up question,
//  and reads the answer screen. Runs against the server in IMPLACE_API (the simulator against
//  the API on this Mac: TEST_RUNNER_IMPLACE_API=http://127.0.0.1:8000), else https://implace.xyz
//  with the session the iPad already has (sign in once in the app; the tests never sign in).
//

import XCTest

struct CardSeen: CustomStringConvertible {
    var status: String
    var place: String?
    var payment: String?
    var due: String?
    var description: String { [status, due, place, payment].compactMap { $0 }.joined(separator: " | ") }
}

struct Outcome {
    var cards: [String: CardSeen] = [:]
    var summary: String?
    var docs: String?
    var cantonAnswer: String?
    var leads: [String] = []
    var asked: [String] = []
    var seconds: Double = 0
    var memo: String?

    var line: String {
        let cardText = cards.keys.sorted().map { "\($0): \(cards[$0]!)" }.joined(separator: "; ")
        return "cards {\(cardText)} asked \(asked) summary \(summary ?? "-") lead \(leads.first ?? "-") docs \(docs.map { String($0.prefix(90)) } ?? "-")"
    }
}

@MainActor
final class CounterDriver {
    let app = XCUIApplication()
    let test: XCTestCase

    init(_ test: XCTestCase, lang: String = "de", canton: String = "ZH", extra: [String] = []) {
        self.test = test
        var args = ["-uiTesting", "YES", "-lang", lang, "-canton", canton]
        if let base = ProcessInfo.processInfo.environment["IMPLACE_API"], !base.isEmpty { args += ["-apiBase", base] }
        app.launchArguments = args + extra
        app.launch()
    }

    var step: String {
        let e = app.staticTexts["step"]
        return e.exists ? e.label : "?"
    }

    func element(_ id: String) -> XCUIElement { app.descendants(matching: .any)[id] }

    @discardableResult
    func wait(_ seconds: Double, until condition: () -> Bool) -> Bool {
        let end = Date().addingTimeInterval(seconds)
        while Date() < end {
            if condition() { return true }
            RunLoop.current.run(until: Date().addingTimeInterval(0.25))
        }
        return condition()
    }

    func attach(_ name: String) {
        let a = XCTAttachment(screenshot: app.screenshot())
        a.name = name
        a.lifetime = .keepAlways
        test.add(a)
    }

    /// Waits for the question field; a server with sign-in on and no session ends the test early.
    func ready() throws {
        guard wait(25, until: { ["1", "in"].contains(step) }) else {
            attach("not-ready")
            XCTFail("The counter did not open (step \(step))")
            return
        }
        if step == "in" {
            attach("sign-in")
            throw XCTSkip("Sign in on this iPad once (the tests use the app's own session and never sign in).")
        }
    }

    func type(question q: String, field: String = "queryField") {
        let f = element(field)
        XCTAssertTrue(f.waitForExistence(timeout: 10), "no \(field)")
        f.tap()
        f.typeText(q + "\n")
        // Return sends; if a keyboard kept the line break instead, the syringe sends.
        let start = step
        if !wait(2.5, until: { step != start }), element("send").exists, element("send").isEnabled {
            element("send").tap()
        }
    }

    /// One person, one question: through every step to the answer.
    func ask(
        _ question: String, booklet: String? = nil, birth: String? = nil, answers: [String: String] = [:],
        fallback: String = "no", name: String, timeout: Double = 180
    ) throws -> Outcome {
        try ready()
        let started = Date()
        type(question: question)
        return try untilAnswer(booklet: booklet, birth: birth, answers: answers, fallback: fallback, name: name, timeout: timeout, started: started)
    }

    func untilAnswer(
        booklet: String?, birth: String?, answers: [String: String], fallback: String, name: String, timeout: Double, started: Date
    ) throws -> Outcome {
        var out = Outcome()
        var bookletSent = false
        var retries = 0
        var seen: Set<String> = []
        let end = Date().addingTimeInterval(timeout)
        while Date() < end {
            if element("problem").exists {
                attach("\(name)-problem")
                let text = element("problem").label
                guard retries < 3 else {
                    XCTFail("\(name): the server failed three times: \(text)")
                    return out
                }
                retries += 1
                print("PATIENT \(name) retry \(retries) after: \(text)")
                element("retry").tap()
                wait(3) { !element("problem").exists }
                continue
            }
            let now = step
            if !seen.contains(now) && ["1.5", "2", "c", "4"].contains(now) {
                seen.insert(now)
                wait(0.8) { false }
                attach("\(name)-step-\(now)")
            }
            switch now {
            case "6":
                wait(2) { false }  // the cards settle (the fog's flow is off in tests)
                out.seconds = Date().timeIntervalSince(started)
                read(&out)
                attach("\(name)-answer")
                print("PATIENT \(name) \(String(format: "%.1f", out.seconds)) s · \(out.line)")
                return out
            case "1.5":
                if element("checkConfirm").exists {
                    element("checkConfirm").tap()
                } else if element("noticeContinue").exists {
                    element("noticeContinue").tap()
                } else if element("noticeToDate").exists {
                    element("noticeToDate").tap()
                } else if let booklet, !bookletSent {
                    if !element("bookletText").exists { element("typeBooklet").tap() }
                    let field = element("bookletText")
                    XCTAssertTrue(field.waitForExistence(timeout: 5))
                    field.tap()
                    field.typeText(booklet)
                    element("bookletSend").tap()
                    bookletSent = true
                } else if booklet == nil, element("skipBooklet").exists, element("skipBooklet").isEnabled {
                    element("skipBooklet").tap()
                }
                wait(1.5) { false }
            case "2":
                if element("useBooklet").exists {
                    element("useBooklet").tap()
                } else if element("confirmBirth").exists {
                    element("confirmBirth").tap()
                } else if let birth {
                    if element("typeDate").exists { element("typeDate").tap() }
                    let field = element("birthTyped")
                    if field.waitForExistence(timeout: 5) {
                        field.tap()
                        field.typeText(birth)
                        element("birthTypedOk").tap()
                    }
                } else {
                    attach("\(name)-birth")
                    XCTFail("\(name): the counter asks for a birth date the case does not give")
                    return out
                }
                wait(1) { false }
            case "c":
                attach("\(name)-choice")
                print("PATIENT \(name) choice: \(element("choiceText").label)")
                element("choice.0").tap()
                wait(1) { false }
            case "4":
                let q = element("clarifyQuestion")
                guard q.waitForExistence(timeout: 5) else { continue }
                let fact = (q.value as? String) ?? q.label
                out.asked.append(fact)
                let answer = answers[fact] ?? fallback
                element("answer.\(answer)").tap()
                wait(30) { step != "4" || ((element("clarifyQuestion").value as? String) ?? "") != fact }
            default:
                wait(0.5) { false }
            }
        }
        attach("\(name)-timeout")
        XCTFail("\(name): no answer within \(Int(timeout)) s (step \(step))")
        return out
    }

    /// Everything on the answer screen the tests check: per card its status, place, payment and due line.
    func read(_ out: inout Outcome) {
        for pass in 0..<3 {
            let statuses = app.staticTexts.matching(NSPredicate(format: "identifier BEGINSWITH 'card.' AND identifier ENDSWITH '.status'"))
            for i in 0..<statuses.count {
                let e = statuses.element(boundBy: i)
                let id = e.identifier
                let vaccine = String(id.dropFirst(5).dropLast(7))
                let text = { (suffix: String) -> String? in
                    let el = self.app.staticTexts["card.\(vaccine).\(suffix)"]
                    return el.exists ? el.label : nil
                }
                out.cards[vaccine] = CardSeen(status: e.label, place: text("place"), payment: text("payment"), due: text("due"))
            }
            if pass < 2 { app.swipeUp(velocity: .slow) } else { break }
        }
        let summary = app.staticTexts["summary"]
        out.summary = summary.exists ? summary.label : nil
        let docs = app.staticTexts["docsAnswer"]
        out.docs = docs.exists ? docs.label : nil
        let canton = app.staticTexts["cantonAnswer"]
        out.cantonAnswer = canton.exists ? canton.label : nil
        let leads = app.staticTexts.matching(identifier: "lead")
        out.leads = (0..<leads.count).map { leads.element(boundBy: $0).label }
        let memo = element("memoQR")
        out.memo = memo.exists ? memo.value as? String : nil
    }
}
