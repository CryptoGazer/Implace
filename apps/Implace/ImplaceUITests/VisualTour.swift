//
//  VisualTour.swift
//  ImplaceUITests
//
//  Screens with their animations on, for comparing with the web app frame by frame: the date
//  wheel (ball, month ring, days) and the vapour on the steps. Not a pass/fail test: it attaches
//  screenshots. Runs against IMPLACE_API (the simulator: the API on this Mac).
//

import XCTest

@MainActor
final class VisualTour: XCTestCase {
    private func shot(_ app: XCUIApplication, _ name: String) {
        let a = XCTAttachment(screenshot: app.screenshot())
        a.name = name
        a.lifetime = .keepAlways
        add(a)
    }

    func test_wheel_and_vapour() throws {
        let app = XCUIApplication()
        var args = ["-lang", "de", "-canton", "ZH"]
        if let base = ProcessInfo.processInfo.environment["IMPLACE_API"], !base.isEmpty { args += ["-apiBase", base] }
        app.launchArguments = args
        app.launch()
        let field = app.descendants(matching: .any)["queryField"]
        XCTAssertTrue(field.waitForExistence(timeout: 20))
        sleep(3)
        shot(app, "tour-1-field")
        field.tap()
        field.typeText("Kundin in Zürich möchte heute die Grippeimpfung. Ist sie fällig?\n")
        let skip = app.buttons["skipBooklet"]
        XCTAssertTrue(skip.waitForExistence(timeout: 10))
        sleep(1)
        shot(app, "tour-2-booklet")
        skip.tap()
        let years = app.descendants(matching: .any)["wheelYears"]
        XCTAssertTrue(years.waitForExistence(timeout: 30))
        sleep(2)
        shot(app, "tour-3-wheel")
        // a fling up the ball, then let it settle
        let start = years.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.7))
        let end = years.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.3))
        start.press(forDuration: 0.05, thenDragTo: end, withVelocity: .fast, thenHoldForDuration: 0)
        usleep(250_000)
        shot(app, "tour-4-wheel-spinning")
        sleep(2)
        shot(app, "tour-5-wheel-settled")
        // tap the centre year: the months open round it
        years.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        usleep(400_000)
        shot(app, "tour-6-months-opening")
        sleep(1)
        shot(app, "tour-7-months")
        let june = app.descendants(matching: .any)["month.6"]
        if june.waitForExistence(timeout: 3) { june.tap() }
        usleep(400_000)
        shot(app, "tour-8-days-flying")
        sleep(1)
        shot(app, "tour-9-days")
        let d14 = app.descendants(matching: .any)["day.14"]
        if d14.waitForExistence(timeout: 3) { d14.tap() }
        sleep(1)
        shot(app, "tour-10-day-picked")
        let confirm = app.buttons["confirmBirth"]
        if confirm.waitForExistence(timeout: 5) { confirm.tap() }
        let q = app.descendants(matching: .any)["clarifyQuestion"]
        if q.waitForExistence(timeout: 40) {
            sleep(2)
            shot(app, "tour-11-clarify")
        }
        // through the follow-up questions to the answer, then the first card's sources hint
        for _ in 0..<8 {
            let no = app.buttons["answer.no"]
            if no.waitForExistence(timeout: 8) { no.tap(); sleep(2) } else { break }
        }
        if app.descendants(matching: .any)["newPerson"].waitForExistence(timeout: 40) {
            sleep(1)
            shot(app, "tour-12-answer")
            sleep(1)
            shot(app, "tour-13-answer-dot")
            sleep(2)
            shot(app, "tour-14-answer-later")
        }
    }
}
