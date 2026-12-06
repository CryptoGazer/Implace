//
//  APIClient.swift
//  Implace
//
//  The same endpoints the web counter calls (apps/web/src/lib/api.ts), from Swift. The session is
//  the server's cookie `implace_session` (HttpOnly, 12 h), kept by URLSession's cookie store like a
//  browser keeps it; nothing about the person is stored on the iPad.
//

import Foundation

/// An answer with an HTTP error status (the web's ApiError): 401 not signed in, 429 too many
/// sign-in attempts (retryAfter seconds), 503 a service is off, 413 a photo too large.
struct APIError: Error, Sendable {
    let status: Int
    let message: String
    let retryAfter: Int?
}

/// No answer at all (no network, the server down, a timeout): the web's "offline".
struct OfflineError: Error, Sendable {
    let underlying: String
}

@MainActor
final class APIClient {
    let base: URL
    private let session: URLSession
    private let encoder = JSONEncoder()
    private let decoder = JSONDecoder()

    init(base: URL = Config.apiBase) {
        self.base = base
        let config = URLSessionConfiguration.default
        config.httpCookieStorage = .shared
        config.httpShouldSetCookies = true
        config.httpCookieAcceptPolicy = .always
        // Reading a booklet's photos takes the longest (a vision model per page).
        config.timeoutIntervalForRequest = 120
        config.waitsForConnectivity = false
        config.requestCachePolicy = .reloadIgnoringLocalCacheData
        session = URLSession(configuration: config)
    }

    // MARK: - Endpoints

    func authMe() async throws -> SessionInfo { try await get("/api/auth/me") }

    func authLogin(login: String, password: String) async throws -> SessionInfo {
        try await post("/api/auth/login", ["login": login, "password": password])
    }

    func authLogout() async {
        _ = try? await send("/api/auth/logout", method: "POST", body: nil, contentType: nil)
        // The cookie goes from this device too, whatever the server answered.
        for cookie in HTTPCookieStorage.shared.cookies(for: base) ?? [] {
            HTTPCookieStorage.shared.deleteCookie(cookie)
        }
    }

    /// Step one of the assistant: what the question says and which steps follow (`plan`).
    func parse(_ body: AskRequest) async throws -> ParseResult { try await post("/api/parse", body) }

    /// The rules engine for the parsed question; called again after every follow-up answer.
    func decide(_ body: AskRequest) async throws -> AskResult { try await post("/api/decide", body) }

    /// The documents' answer (RAG), asked once per question (again after the follow-up answers).
    func reference(_ body: AskRequest) async throws -> AskResult { try await post("/api/reference", body) }

    /// The vaccinations typed from the booklet, one per line.
    func bookletText(_ text: String, lang: Lang) async throws -> ExtractResult {
        try await post("/api/booklet/text", ["text": text, "lang": lang.rawValue])
    }

    /// The booklet's photos (JPEG), read by the vision model; up to 12 pages.
    func extractBooklet(_ images: [Data]) async throws -> ExtractResult {
        let boundary = "implace-\(UUID().uuidString)"
        var body = Data()
        for (i, image) in images.enumerated() {
            body.append("--\(boundary)\r\n".data(using: .utf8)!)
            body.append("Content-Disposition: form-data; name=\"images\"; filename=\"page-\(i + 1).jpg\"\r\n".data(using: .utf8)!)
            body.append("Content-Type: image/jpeg\r\n\r\n".data(using: .utf8)!)
            body.append(image)
            body.append("\r\n".data(using: .utf8)!)
        }
        body.append("--\(boundary)--\r\n".data(using: .utf8)!)
        let data = try await send(
            "/api/booklet/extract", method: "POST", body: body,
            contentType: "multipart/form-data; boundary=\(boundary)")
        return try decode(data)
    }

    // MARK: - Plumbing

    private func get<T: Decodable>(_ path: String) async throws -> T {
        try decode(try await send(path, method: "GET", body: nil, contentType: nil))
    }

    private func post<T: Decodable, B: Encodable>(_ path: String, _ body: B) async throws -> T {
        let data = try encoder.encode(body)
        return try decode(try await send(path, method: "POST", body: data, contentType: "application/json"))
    }

    private func decode<T: Decodable>(_ data: Data) throws -> T {
        do {
            return try decoder.decode(T.self, from: data)
        } catch {
            // A body the screen cannot read counts as a failed answer, never as a blank screen.
            throw APIError(status: 502, message: "Unreadable answer: \(error)", retryAfter: nil)
        }
    }

    private func send(_ path: String, method: String, body: Data?, contentType: String?) async throws -> Data {
        var request = URLRequest(url: base.appendingPathComponent(String(path.dropFirst())))
        request.httpMethod = method
        request.httpBody = body
        if let contentType { request.setValue(contentType, forHTTPHeaderField: "Content-Type") }
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch {
            if (error as? URLError)?.code == .cancelled { throw CancellationError() }
            throw OfflineError(underlying: error.localizedDescription)
        }
        guard let http = response as? HTTPURLResponse else { throw OfflineError(underlying: "no HTTP response") }
        guard (200..<300).contains(http.statusCode) else {
            let wait = Int(http.value(forHTTPHeaderField: "Retry-After") ?? "")
            throw APIError(
                status: http.statusCode, message: String(data: data, encoding: .utf8) ?? "",
                retryAfter: (wait ?? 0) > 0 ? wait : nil)
        }
        // 204 (sign-out) has no body.
        return http.statusCode == 204 ? Data("{}".utf8) : data
    }
}

/// Today in Zurich as YYYY-MM-DD: every assessment is as of the day it runs.
func todayInZurich() -> String {
    let f = DateFormatter()
    f.calendar = Calendar(identifier: .gregorian)
    f.locale = Locale(identifier: "en_US_POSIX")
    f.timeZone = TimeZone(identifier: "Europe/Zurich")
    f.dateFormat = "yyyy-MM-dd"
    return f.string(from: Date())
}
