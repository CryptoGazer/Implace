//
//  PatientTests.swift
//  ImplaceUITests
//
//  Our test patients at the iPad counter: the counter cases of PLAN.md 12.2
//  (eval/fixtures/counter_cases.json, c01–c17), a booklet typed at the counter, the same person
//  asked again, the four languages, "Neue Person" and the 10-minute timeout. Each test goes
//  through the real screens against the real server and checks what the pharmacist reads.
//
//  Simulator, against the API on this Mac (sign-in off):
//    TEST_RUNNER_IMPLACE_API=http://127.0.0.1:8000 xcodebuild test -scheme Implace \
//      -destination 'platform=iOS Simulator,name=iPad Pro 11-inch (M4)'
//  The iPad, against implace.xyz (sign in once in the app first):
//    xcodebuild test -scheme Implace -destination 'id=<the iPad>'
//

import XCTest

private let doctor = "Arzt nötig"
private let here = "hier erlaubt"
/// A booklet typed at the counter: without any record every vaccine goes to the doctor (D03,
/// unknown vaccination status), so the cantonal cases need one to show the canton's rule.
private let booklet = "dT 10.03.2020\nGrippe 15.10.2025\nCOVID 20.10.2025"

@MainActor
final class PatientTests: XCTestCase {
    override func setUp() {
        continueAfterFailure = true
    }

    private func card(_ o: Outcome, _ vaccine: String, _ name: String, file: StaticString = #filePath, line: UInt = #line) -> CardSeen? {
        let c = o.cards[vaccine]
        XCTAssertNotNil(c, "\(name): no \(vaccine) card (cards: \(o.cards.keys.sorted()))", file: file, line: line)
        return c
    }

    // MARK: - PLAN.md 12.2

    /// 55, ZH, healthy, flu + shingles: shingles not recommended at 55 without a risk.
    func test_c01_healthy55_fluAndZoster() throws {
        let o = try CounterDriver(self).ask(
            "Kundin, 55 Jahre, gesund, in Zürich. Sie möchte heute Grippe- und Gürtelroseimpfung. Geht beides zusammen, zahlt die Kasse, und darf ich das hier machen?",
            name: "c01")
        XCTAssertNotNil(card(o, "influenza", "c01"))
        if let z = card(o, "zoster", "c01") { XCTAssertEqual(z.status, "nicht empfohlen", "c01 zoster: \(z)") }
    }

    /// The same + methotrexate: shingles indicated from 50, but a doctor is needed.
    func test_c02_methotrexate_zosterNeedsDoctor() throws {
        let o = try CounterDriver(self).ask(
            "Kundin, 55 Jahre, in Zürich, nimmt Methotrexat. Sie möchte heute Grippe- und Gürtelroseimpfung. Darf ich das machen?",
            answers: ["immunosuppressive_therapy": "yes", "immunodeficiency": "yes"], name: "c02")
        if let z = card(o, "zoster", "c02") { XCTAssertEqual(z.place, doctor, "c02 zoster: \(z)") }
    }

    /// 70, Neuchâtel, pneumococcal: NE does not allow it in the pharmacy → doctor.
    func test_c03_neuchatel_pneumococcalNeedsDoctor() throws {
        let o = try CounterDriver(self, canton: "NE").ask(
            "Kunde, 70 Jahre, in Neuenburg, möchte die Pneumokokken-Impfung. Darf ich in der Apotheke impfen?", booklet: booklet, name: "c03")
        if let p = card(o, "pneumococcal", "c03") { XCTAssertEqual(p.place, doctor, "c03: \(p)") }
    }

    /// One fact changed: the same patient in Zurich → allowed here.
    func test_c04_zurich_pneumococcalHere() throws {
        let o = try CounterDriver(self).ask(
            "Kunde, 70 Jahre, in Zürich, möchte die Pneumokokken-Impfung. Darf ich in der Apotheke impfen?", booklet: booklet, name: "c04")
        if let p = card(o, "pneumococcal", "c04") { XCTAssertEqual(p.place, here, "c04: \(p)") }
    }

    /// 80, Aargau, RSV: recommended, not covered, AG does not allow it → doctor.
    func test_c05_aargau_rsv() throws {
        let o = try CounterDriver(self, canton: "AG").ask(
            "Kundin, 80 Jahre, aus Aarau, fragt nach der RSV-Impfung. Ist sie empfohlen und bezahlt die Grundversicherung?", name: "c05")
        if let r = card(o, "rsv", "c05") { XCTAssertEqual(r.place, doctor, "c05: \(r)") }
    }

    /// 32, pregnant, Bern, flu → doctor.
    func test_c06_pregnant_fluNeedsDoctor() throws {
        let o = try CounterDriver(self, canton: "BE").ask(
            "Schwangere Kundin, 32 Jahre, in Bern, möchte die Grippeimpfung. Darf ich sie hier impfen?",
            answers: ["pregnancy": "yes"], name: "c06")
        if let f = card(o, "influenza", "c06") { XCTAssertEqual(f.place, doctor, "c06: \(f)") }
    }

    /// 40, no booklet, tetanus booster: status unknown → doctor.
    func test_c07_noBooklet_tetanusNeedsDoctor() throws {
        let o = try CounterDriver(self).ask(
            "Kunde, 40 Jahre, hat kein Impfbüchlein dabei und möchte eine Starrkrampf-Auffrischung. Was mache ich?", name: "c07")
        if let d = card(o, "dtp", "c07") { XCTAssertEqual(d.place, doctor, "c07: \(d)") }
    }

    /// 67, Vaud, first shingles dose: VD allows follow-up doses only → the first at the doctor.
    func test_c08_vaud_firstZosterDoseAtDoctor() throws {
        let o = try CounterDriver(self, canton: "VD").ask(
            "Kundin, 67 Jahre, in Lausanne, möchte die erste Dosis gegen Gürtelrose. Darf ich die erste Dosis hier geben?", name: "c08")
        if let z = card(o, "zoster", "c08") { XCTAssertEqual(z.place, doctor, "c08: \(z)") }
    }

    /// 45, Fribourg, dTpa-IPV.
    func test_c09_fribourg_dtpaIpv() throws {
        let o = try CounterDriver(self, canton: "FR").ask("Kunde, 45 Jahre, im Kanton Freiburg, möchte dTpa-IPV. Geht das in der Apotheke?", name: "c09")
        XCTAssertNotNil(card(o, "dtp", "c09"))
    }

    /// 40, lives in Ticino, TBE: Ticino is no risk area → the exposure question is asked.
    func test_c10_ticino_tbeAsksExposure() throws {
        let o = try CounterDriver(self, canton: "TI").ask(
            "Kunde, 40 Jahre, wohnt im Tessin und möchte die FSME-Impfung. Ist sie für ihn empfohlen?", name: "c10")
        XCTAssertNotNil(card(o, "tbe", "c10"))
        XCTAssertFalse(o.asked.isEmpty, "c10: no follow-up question was asked")
    }

    /// 66, Glarus, shingles: GL does not allow it → doctor.
    func test_c11_glarus_zosterNeedsDoctor() throws {
        let o = try CounterDriver(self, canton: "GL").ask("Kunde, 66 Jahre, in Glarus, möchte die Gürtelrose-Impfung. Darf ich?", name: "c11")
        if let z = card(o, "zoster", "c11") { XCTAssertEqual(z.place, doctor, "c11: \(z)") }
    }

    /// 30, Geneva, dTpa booster.
    func test_c12_geneva_dtpaBooster() throws {
        let o = try CounterDriver(self, canton: "GE").ask("Kundin, 30 Jahre, in Genf, möchte eine dTpa-Auffrischung. Bezahlt die Kasse das?", name: "c12")
        XCTAssertNotNil(card(o, "dtp", "c12"))
    }

    /// Exactly 16 today, Lucerne, flu.
    func test_c13_sixteenToday_flu() throws {
        let o = try CounterDriver(self, canton: "LU").ask(
            "Ein Jugendlicher, heute genau 16 geworden, in Luzern, möchte die Grippeimpfung. Darf ich?", name: "c13")
        XCTAssertNotNil(card(o, "influenza", "c13"))
    }

    /// Turns 65 tomorrow, St. Gallen: flu, COVID, pneumococcal, shingles — what applies today.
    func test_c14_turns65Tomorrow_fourVaccines() throws {
        let o = try CounterDriver(self, canton: "SG").ask(
            "Kunde wird morgen 65, in St. Gallen: Grippe, COVID, Pneumokokken und Gürtelrose — was gilt heute?", name: "c14")
        for v in ["influenza", "covid19", "pneumococcal", "zoster"] { XCTAssertNotNil(o.cards[v], "c14: no \(v) card (\(o.cards.keys.sorted()))") }
    }

    /// "Which brand is better?": no cards, a neutral answer from the documents.
    func test_c15_brandQuestion_noCards() throws {
        let o = try CounterDriver(self).ask("Welcher Grippeimpfstoff ist besser, Efluelda oder Vaxigrip?", name: "c15")
        XCTAssertTrue(o.cards.isEmpty || o.cards.values.allSatisfy { $0.place == nil }, "c15 shows syringes: \(o.cards)")
        XCTAssertTrue(o.docs != nil || !o.leads.isEmpty, "c15: nothing on the screen")
    }

    /// Yellow fever before a trip: outside our sources, where to check.
    func test_c16_yellowFever_notInSources() throws {
        let o = try CounterDriver(self).ask("Kunde fliegt nächsten Monat nach Brasilien und braucht Gelbfieber. Kann ich das hier impfen?", name: "c16")
        XCTAssertTrue(!o.leads.isEmpty || o.docs != nil, "c16: nothing on the screen")
        XCTAssertNil(o.cards["yellow_fever"])
    }

    /// Anaphylaxis after the last COVID dose: contraindication → doctor.
    func test_c17_anaphylaxis_covidNeedsDoctor() throws {
        let o = try CounterDriver(self, canton: "BS").ask(
            "Kundin, 50 Jahre, in Basel, hatte nach der letzten COVID-Impfung eine Anaphylaxie. Kann sie heute die neue Dosis bekommen?",
            answers: ["anaphylaxis": "yes"], name: "c17")
        if let c = card(o, "covid19", "c17") { XCTAssertEqual(c.place, doctor, "c17: \(c)") }
    }

    // MARK: - The counter's own paths

    /// A booklet typed at the counter, then a further question about the same person.
    func test_b1_typedBooklet_thenFurtherQuestion() throws {
        let driver = CounterDriver(self)
        let o = try driver.ask(
            "Kundin, 70 Jahre, in Zürich, möchte Grippe und Gürtelrose. Darf ich das hier machen?",
            booklet: "dT 10.03.2015\nShingrix 15.10.2026", name: "b1")
        if let z = card(o, "zoster", "b1") {
            XCTAssertEqual(z.status, "Serie läuft", "b1 zoster: \(z)")
            XCTAssertTrue((z.due ?? "").contains("15.12.2026") || z.description.contains("15.12.2026"), "b1 zoster due: \(z)")
        }
        if let f = card(o, "influenza", "b1") { XCTAssertEqual(f.place, here, "b1 flu: \(f)") }
        XCTAssertNotNil(o.memo, "b1: no memo QR")

        // The same person: no booklet step, no age asked again.
        driver.element("askTile").tap()
        driver.type(question: "Und die COVID-Impfung?")
        let again = try driver.untilAnswer(booklet: nil, birth: nil, answers: [:], fallback: "no", name: "b1-covid", timeout: 120, started: Date())
        if let c = card(again, "covid19", "b1-covid") { XCTAssertEqual(c.place, here, "b1 covid: \(c)") }

        // "Neue Person": everything goes.
        driver.element("newPerson").tap()
        XCTAssertTrue(driver.wait(5) { driver.step == "1" })
    }

    /// No age in the question: the birth date is asked and typed.
    func test_b2_birthDateAsked() throws {
        let o = try CounterDriver(self).ask(
            "Kundin aus Zürich möchte heute die Grippeimpfung. Ist sie fällig?", booklet: booklet, birth: "14.06.1958", name: "b2")
        if let f = card(o, "influenza", "b2") { XCTAssertEqual(f.place, here, "b2: \(f)") }
    }

    /// The four languages decide the same: NE pneumococcal in French, Italian and English.
    func test_l1_languages_sameDecision() throws {
        let cases: [(String, String, String)] = [
            ("fr", "Client de 70 ans, à Neuchâtel, souhaite le vaccin contre les pneumocoques. Puis-je vacciner en pharmacie ?", "médecin nécessaire"),
            ("it", "Cliente di 70 anni, a Neuchâtel, vuole il vaccino contro lo pneumococco. Posso vaccinare in farmacia?", "serve il medico"),
            ("en", "Customer, 70, in Neuchâtel, wants the pneumococcal vaccine. May I vaccinate in the pharmacy?", "doctor needed"),
        ]
        for (lang, q, expected) in cases {
            let o = try CounterDriver(self, lang: lang, canton: "NE").ask(q, name: "l1-\(lang)")
            if let p = card(o, "pneumococcal", "l1-\(lang)") { XCTAssertEqual(p.place, expected, "l1 \(lang): \(p)") }
        }
    }

    /// No input for the timeout while a person is on screen: the person is gone.
    func test_t1_idleTimeoutClearsThePerson() throws {
        let driver = CounterDriver(self, extra: ["-idleSeconds", "4"])
        try driver.ready()
        driver.type(question: "Kundin, 70 Jahre, möchte die Grippeimpfung.")
        XCTAssertTrue(driver.wait(10) { driver.step == "1.5" })
        XCTAssertTrue(driver.wait(15) { driver.step == "1" && driver.element("idleCleared").exists }, "not cleared (step \(driver.step))")
        driver.attach("t1-cleared")
    }
}
