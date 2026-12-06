//
//  Config.swift
//  Implace
//
//  Where the app talks to and how it starts. The deployed server by default; tests and local
//  development pass another one as a launch argument:
//      -apiBase http://127.0.0.1:8000      (the simulator against `make api` on this Mac)
//      -uiTesting YES                      (no splash, short animations, nothing remembered)
//      -lang fr  -canton NE                (the screen's language and the pharmacy's canton)
//

import Foundation

enum Config {
    /// The FastAPI backend: the same server the web app uses (https://implace.xyz/api/...).
    static var apiBase: URL {
        if let raw = UserDefaults.standard.string(forKey: "apiBase"), let url = URL(string: raw) {
            return url
        }
        return URL(string: "https://implace.xyz")!
    }

    /// The patient memo is a page of the web app; its data ride after "#" and never reach a server.
    static var memoBase: URL { URL(string: "https://implace.xyz/merkblatt")! }

    /// UI tests: no splash, short animations; the person is never kept between launches anyway.
    static var uiTesting: Bool { UserDefaults.standard.bool(forKey: "uiTesting") }

    /// The pharmacy's canton (the web app's NEXT_PUBLIC_PHARMACY_CANTON, default ZH).
    static var defaultCanton: String { UserDefaults.standard.string(forKey: "canton") ?? "ZH" }

    /// The language the counter opens in; the pharmacist switches it at the top right.
    static var defaultLang: Lang {
        if let raw = UserDefaults.standard.string(forKey: "lang"), let lang = Lang(rawValue: raw) {
            return lang
        }
        return .de
    }

    /// No input for this long while a person is on screen: as "Neue Person" (PLAN.md auto-timeout).
    static var idleSeconds: TimeInterval {
        let custom = UserDefaults.standard.double(forKey: "idleSeconds")
        return custom > 0 ? custom : 10 * 60
    }
}

/// The four languages of the counter (DE, FR, IT, EN at the same accuracy since 06.12).
enum Lang: String, CaseIterable, Codable, Identifiable {
    case de, fr, it, en
    var id: String { rawValue }
    /// Swiss formats for dates and numbers; English as in the UK, like the web app.
    var locale: Locale {
        switch self {
        case .de: Locale(identifier: "de-CH")
        case .fr: Locale(identifier: "fr-CH")
        case .it: Locale(identifier: "it-CH")
        case .en: Locale(identifier: "en-GB")
        }
    }
}

/// The 26 cantons, for the pharmacy's canton at the top right.
let CANTONS = [
    "AG", "AI", "AR", "BE", "BL", "BS", "FR", "GE", "GL", "GR", "JU", "LU", "NE",
    "NW", "OW", "SG", "SH", "SO", "SZ", "TG", "TI", "UR", "VD", "VS", "ZG", "ZH",
]
