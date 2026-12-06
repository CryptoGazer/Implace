//
//  Strings.swift
//  Implace
//
//  The screen's words, from the same files as the web app: Resources/Strings/messages-<lang>.json
//  are apps/web/src/messages/<lang>.json (next-intl, ICU format), design.json is the design
//  system's own strings (implace.js STRINGS). scripts/sync-from-web.sh copies them again.
//  A missing key falls back to German, then shows the key, as next-intl does.
//

import Foundation

@MainActor
final class Strings {
    static let shared = Strings()

    private var messages: [Lang: [String: Any]] = [:]
    private var design: [Lang: [String: Any]] = [:]

    private init() {
        for lang in Lang.allCases {
            messages[lang] = Self.load("messages-\(lang.rawValue)")
            if let all = Self.load("design") {
                design[lang] = all[lang.rawValue] as? [String: Any]
            }
        }
    }

    private static func load(_ name: String) -> [String: Any]? {
        guard let url = Bundle.main.url(forResource: name, withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any]
        else { return nil }
        return json
    }

    private static func lookup(_ tree: [String: Any]?, _ key: String) -> Any? {
        var node: Any? = tree
        for part in key.split(separator: ".") {
            guard let dict = node as? [String: Any] else { return nil }
            node = dict[String(part)]
        }
        return node
    }

    /// A message of the app (messages-<lang>.json), formatted like next-intl's t(key, values).
    func t(_ key: String, _ lang: Lang, _ values: [String: Any] = [:]) -> String {
        let raw = (Self.lookup(messages[lang], key) ?? Self.lookup(messages[.de], key)) as? String
        guard let raw else { return key }
        return ICU.format(raw, values, lang)
    }

    func has(_ key: String, _ lang: Lang) -> Bool {
        Self.lookup(messages[lang], key) is String || Self.lookup(messages[.de], key) is String
    }

    /// A list in the messages (e.g. assistant.suggestions).
    func list(_ key: String, _ lang: Lang) -> [String] {
        (Self.lookup(messages[lang], key) as? [String]) ?? []
    }

    /// A string of the design system (design.json), with {n}-style values.
    func d(_ key: String, _ lang: Lang, _ values: [String: Any] = [:]) -> String {
        let raw = (Self.lookup(design[lang], key) ?? Self.lookup(design[.de], key)) as? String
        guard var text = raw else { return key }
        for (k, v) in values { text = text.replacingOccurrences(of: "{\(k)}", with: "\(v)") }
        return text
    }

    func dHas(_ key: String, _ lang: Lang) -> Bool { Self.lookup(design[lang], key) is String }

    /// The quotation marks of a language („…“ in German, « … » in French).
    func quotes(_ lang: Lang) -> (String, String) {
        let q = (Self.lookup(design[lang], "quote") as? [String]) ?? ["„", "“"]
        return (q.first ?? "„", q.last ?? "“")
    }

    /// Month names for the date wheel, as the design system takes them from Intl.
    func monthNames(_ lang: Lang) -> [String] {
        let f = DateFormatter()
        f.locale = lang.locale
        return f.standaloneMonthSymbols.map { $0.prefix(1).uppercased() + $0.dropFirst() }
    }
}

/// The part of ICU MessageFormat the messages use: {name}, {n, plural, one {...} other {...}},
/// {n, selectordinal, ...}, {x, select, ...}, with # for the number inside a plural.
enum ICU {
    static func format(_ pattern: String, _ values: [String: Any], _ lang: Lang) -> String {
        let chars = Array(pattern)
        var i = 0
        return render(chars, &i, values, lang, hash: nil, stopAtBrace: false)
    }

    private static func render(
        _ c: [Character], _ i: inout Int, _ values: [String: Any], _ lang: Lang, hash: String?, stopAtBrace: Bool
    ) -> String {
        var out = ""
        while i < c.count {
            let ch = c[i]
            if ch == "}" && stopAtBrace { return out }
            if ch == "#", let hash {
                out += hash
                i += 1
                continue
            }
            if ch == "{" {
                i += 1
                out += argument(c, &i, values, lang)
                continue
            }
            out.append(ch)
            i += 1
        }
        return out
    }

    /// After "{": reads up to the matching "}" and returns its text.
    private static func argument(_ c: [Character], _ i: inout Int, _ values: [String: Any], _ lang: Lang) -> String {
        var name = ""
        while i < c.count, c[i] != ",", c[i] != "}" { name.append(c[i]); i += 1 }
        name = name.trimmingCharacters(in: .whitespaces)
        if i < c.count, c[i] == "}" {
            i += 1
            return values[name].map(text) ?? "{\(name)}"
        }
        i += 1  // ","
        var kind = ""
        while i < c.count, c[i] != ",", c[i] != "}" { kind.append(c[i]); i += 1 }
        kind = kind.trimmingCharacters(in: .whitespaces)
        if i < c.count, c[i] == "}" {  // {n, number}
            i += 1
            return values[name].map(text) ?? ""
        }
        i += 1  // ","
        // Branches: selector {text} selector {text} ... }
        var branches: [(String, Int)] = []  // selector, start index of its text
        var branchEnds: [Int] = []
        while i < c.count {
            while i < c.count, c[i].isWhitespace { i += 1 }
            if i < c.count, c[i] == "}" { i += 1; break }
            var selector = ""
            while i < c.count, c[i] != "{", !c[i].isWhitespace { selector.append(c[i]); i += 1 }
            while i < c.count, c[i].isWhitespace { i += 1 }
            guard i < c.count, c[i] == "{" else { break }
            let start = i + 1
            var depth = 0
            while i < c.count {
                if c[i] == "{" { depth += 1 } else if c[i] == "}" { depth -= 1; if depth == 0 { break } }
                i += 1
            }
            branches.append((selector, start))
            branchEnds.append(i)
            i += 1
        }
        let value = values[name]
        let chosen: Int?
        var hash: String? = nil
        switch kind {
        case "plural", "selectordinal":
            let n = number(value)
            hash = value.map(text)
            let category = kind == "plural" ? plural(n, lang) : ordinal(n, lang)
            chosen = branches.firstIndex { $0.0 == "=\(Int(n))" }
                ?? branches.firstIndex { $0.0 == category }
                ?? branches.firstIndex { $0.0 == "other" }
        default:  // select
            let key = value.map(text) ?? ""
            chosen = branches.firstIndex { $0.0 == key } ?? branches.firstIndex { $0.0 == "other" }
        }
        guard let k = chosen else { return "" }
        var j = branches[k].1
        let sub = Array(c[j..<branchEnds[k]])
        j = 0
        return render(sub, &j, values, lang, hash: hash, stopAtBrace: false)
    }

    private static func text(_ v: Any) -> String {
        if let d = v as? Double, d == d.rounded() { return String(Int(d)) }
        return "\(v)"
    }

    private static func number(_ v: Any?) -> Double {
        if let n = v as? Int { return Double(n) }
        if let n = v as? Double { return n }
        if let s = v as? String, let n = Double(s) { return n }
        return 0
    }

    /// CLDR cardinal categories for the four languages (integers).
    private static func plural(_ n: Double, _ lang: Lang) -> String {
        switch lang {
        case .fr: return (n == 0 || n == 1) ? "one" : "other"
        default: return n == 1 ? "one" : "other"
        }
    }

    /// CLDR ordinal categories (French "1re", English "1st 2nd 3rd").
    private static func ordinal(_ n: Double, _ lang: Lang) -> String {
        let i = Int(n)
        switch lang {
        case .fr: return i == 1 ? "one" : "other"
        case .en:
            if (11...13).contains(i % 100) { return "other" }
            switch i % 10 { case 1: return "one"; case 2: return "two"; case 3: return "few"; default: return "other" }
        case .it: return [8, 11, 80, 800].contains(i) ? "many" : "other"
        case .de: return "other"
        }
    }
}
