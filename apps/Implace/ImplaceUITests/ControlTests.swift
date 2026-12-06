import XCTest

final class ControlTests: XCTestCase {
    @MainActor
    func testSendButtonOpensBookletStep() {
        let app = XCUIApplication()
        app.launchArguments = ["-uiTesting", "YES", "-lang", "de", "-apiBase", "http://127.0.0.1:9"]
        app.launch()

        let query = app.descendants(matching: .any)["queryField"]
        let send = app.buttons["send"]
        XCTAssertTrue(query.waitForExistence(timeout: 10))
        XCTAssertTrue(send.exists)
        XCTAssertFalse(send.isEnabled)

        query.tap()
        query.typeText("Grippe?")
        XCTAssertTrue(send.isEnabled)
        send.tap()

        let booklet = XCTNSPredicateExpectation(predicate: NSPredicate(format: "label == %@", "1.5"), object: app.staticTexts["step"])
        XCTAssertEqual(XCTWaiter.wait(for: [booklet], timeout: 5), .completed)
    }
}
