//
//  Models.swift
//  Implace
//
//  The backend's JSON, as in services/api/contracts and apps/web/src/lib/api-types.ts (OpenAPI).
//  Codes stay strings (vaccines, statuses, flags): the server owns them and may add new ones, and
//  the screen only words them. Fields with a server default are optional here and are left out
//  when they are sent back, so the server fills in its own default.
//

import Foundation

/// A booklet entry, or a dose a question named ("letzte dT am 18.10.2021"). Sent back unchanged
/// with every decision, so every field the server gave is kept.
struct VaccinationRecord: Codable, Equatable, Identifiable, Sendable {
    var id: String
    var antigens: [String]
    var productRaw: String?
    var lot: String?
    var dateRaw: String?
    var date: String?
    var datePrecision: String?
    var source: String?
    var evidence: String?
    var confidence: Double?
    var sectionRaw: String?
    var noteRaw: String?
    var page: Int?
    var bbox: [Double]?
    var flags: [String]?
    var confirmedByUser: Bool?

    enum CodingKeys: String, CodingKey {
        case id, antigens, lot, date, source, evidence, confidence, page, bbox, flags
        case productRaw = "product_raw"
        case dateRaw = "date_raw"
        case datePrecision = "date_precision"
        case sectionRaw = "section_raw"
        case noteRaw = "note_raw"
        case confirmedByUser = "confirmed_by_user"
    }

    var precision: String { datePrecision ?? "day" }
    var conf: Double { confidence ?? 1 }
    var flagList: [String] { flags ?? [] }
}

/// What the question says (step one of the assistant), sent back with every decision.
struct ParsedQuestion: Codable, Equatable, Sendable {
    var intent: String
    var vaccines: [String]?
    var otherVaccines: [String]?
    var age: Int?
    var canton: String?
    var conds: [String]?
    var factUpdates: [String: Bool]?
    var asks: [String]?
    var qDe: String
    var sex: String?

    enum CodingKeys: String, CodingKey {
        case intent, vaccines, age, canton, conds, asks, sex
        case otherVaccines = "other_vaccines"
        case factUpdates = "fact_updates"
        case qDe = "q_de"
    }

    var vaccineList: [String] { vaccines ?? [] }
    var others: [String] { otherVaccines ?? [] }
    var askList: [String] { asks ?? [] }
}

struct ParseResult: Codable, Sendable {
    var parsed: ParsedQuestion
    /// unknown | rules | rag | rules+rag: which steps follow.
    var plan: String
    var snapshotId: String

    enum CodingKeys: String, CodingKey {
        case parsed, plan
        case snapshotId = "snapshot_id"
    }
}

struct Profile: Codable, Sendable {
    var birthDate: String
    var sex: String?
    var conditions: [String] = []

    enum CodingKeys: String, CodingKey {
        case sex, conditions
        case birthDate = "birth_date"
    }
}

/// One request for /api/parse, /api/decide and /api/reference.
struct AskRequest: Codable, Sendable {
    var question: String
    var lang: String
    var parsed: ParsedQuestion?
    var profile: Profile?
    var records: [VaccinationRecord] = []
    var pharmacyCanton: String?
    var asOf: String?
    /// Answers to the follow-up questions; nil = "Weiss nicht" (sent as JSON null).
    var facts: [String: Bool?] = [:]
    var questionDosesGiven: Bool = false

    enum CodingKeys: String, CodingKey {
        case question, lang, parsed, profile, records, facts
        case pharmacyCanton = "pharmacy_canton"
        case asOf = "as_of"
        case questionDosesGiven = "question_doses_given"
    }

    func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode(question, forKey: .question)
        try c.encode(lang, forKey: .lang)
        try c.encodeIfPresent(parsed, forKey: .parsed)
        try c.encodeIfPresent(profile, forKey: .profile)
        try c.encode(records, forKey: .records)
        try c.encodeIfPresent(pharmacyCanton, forKey: .pharmacyCanton)
        try c.encodeIfPresent(asOf, forKey: .asOf)
        // A dictionary of optionals: nil must reach the server as null ("Weiss nicht").
        var f = c.nestedContainer(keyedBy: AnyKey.self, forKey: .facts)
        for (key, value) in facts {
            if let value { try f.encode(value, forKey: AnyKey(key)) } else { try f.encodeNil(forKey: AnyKey(key)) }
        }
        try c.encode(questionDosesGiven, forKey: .questionDosesGiven)
    }
}

struct AnyKey: CodingKey {
    var stringValue: String
    var intValue: Int? { nil }
    init(_ s: String) { stringValue = s }
    init?(stringValue: String) { self.stringValue = stringValue }
    init?(intValue: Int) { nil }
}

struct Citation: Codable, Equatable, Sendable {
    var id: String
    var doc: String
    var title: String?
    var version: String?
    var date: String?
    var page: Int?
    var section: String?
    var quote: String
    var url: String?
}

/// One step of how a date was found ("Letzte Dosis 18.10.2021", "+10 Jahre").
struct CalcStep: Codable, Equatable, Sendable {
    var step: String
    var value: String

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: AnyKey.self)
        step = try c.decode(String.self, forKey: AnyKey("step"))
        // The schema says string; a number is taken too (ages), as the web screen does.
        if let s = try? c.decode(String.self, forKey: AnyKey("value")) {
            value = s
        } else if let n = try? c.decode(Double.self, forKey: AnyKey("value")) {
            value = n == n.rounded() ? String(Int(n)) : String(n)
        } else {
            value = ""
        }
    }

    func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: AnyKey.self)
        try c.encode(step, forKey: AnyKey("step"))
        try c.encode(value, forKey: AnyKey("value"))
    }
}

struct CoverageChange: Codable, Equatable, Sendable {
    var coverage: String
    var validFrom: String

    enum CodingKeys: String, CodingKey {
        case coverage
        case validFrom = "valid_from"
    }
}

/// The engine's decision for one vaccine: status, date, permission and coverage come from the
/// server; the screen never computes them.
struct VaccineAssessment: Codable, Equatable, Sendable {
    var vaccine: String
    var status: String
    var dueDate: String?
    var permission: String
    var coverage: String
    var coverageChange: CoverageChange?
    var doctorRequired: Bool
    var doctorReasons: [String]?
    var reasons: [String]?
    var ruleIds: [String]?
    var calculation: [CalcStep]?
    var citations: [String]?

    enum CodingKeys: String, CodingKey {
        case vaccine, status, permission, coverage, reasons, calculation, citations
        case dueDate = "due_date"
        case coverageChange = "coverage_change"
        case doctorRequired = "doctor_required"
        case doctorReasons = "doctor_reasons"
        case ruleIds = "rule_ids"
    }
}

/// A follow-up question of the engine (its `fact` is the key of the screen's text).
struct FollowUpQuestion: Codable, Equatable, Sendable {
    var id: String
    var fact: String
    var priority: Int
    var vaccines: [String]?
    var conditions: [String]?
    var citation: String?
}

struct AssessResult: Codable, Equatable, Sendable {
    var vaccines: [VaccineAssessment]
    var questions: [FollowUpQuestion]
    var citations: [String: Citation]
    var snapshotId: String

    enum CodingKeys: String, CodingKey {
        case vaccines, questions, citations
        case snapshotId = "snapshot_id"
    }
}

struct AskResult: Codable, Sendable {
    /// rules | rag | unknown
    var kind: String
    var answer: String
    var citations: [Citation]?
    var parsed: ParsedQuestion?
    var assessment: AssessResult?
    var missing: [String]?
    var told: [VaccinationRecord]?
    var snapshotId: String

    enum CodingKeys: String, CodingKey {
        case kind, answer, citations, parsed, assessment, missing, told
        case snapshotId = "snapshot_id"
    }
}

/// What the booklet reader found on the photos (or in the typed lines).
struct ExtractResult: Codable, Sendable {
    var entries: [VaccinationRecord]
    var birthDate: String?
    var birthDateRaw: String?
    var sex: String?
    var residenceCanton: String?
    var warnings: [String]?
    var snapshotId: String

    enum CodingKeys: String, CodingKey {
        case entries, sex, warnings
        case birthDate = "birth_date"
        case birthDateRaw = "birth_date_raw"
        case residenceCanton = "residence_canton"
        case snapshotId = "snapshot_id"
    }

    var warningList: [String] { warnings ?? [] }
}

struct SessionInfo: Codable, Sendable {
    var enabled: Bool
    var login: String?
    var expiresAt: Int?

    enum CodingKeys: String, CodingKey {
        case enabled, login
        case expiresAt = "expires_at"
    }
}
