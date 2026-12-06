//
//  Carry.swift
//  Implace
//
//  A further question about the same person ("Und die Grippe?") states less than the first one
//  (apps/web/src/components/counter/carry.ts). What an earlier question said and the new one
//  leaves open is carried into it: the sex and the canton of residence (CTX-1), doses it named
//  (CTX-2). What the new question says always wins. In memory only, until "Neue Person".
//

import Foundation

struct Known: Equatable {
    var sex: String?
    var canton: String?
    static let nobody = Known(sex: nil, canton: nil)
}

enum Carry {
    /// "Darf eine Apotheke in Genf RSV impfen?": the canton of a rule, not where someone lives.
    static func aboutACantonRule(_ p: ParsedQuestion) -> Bool { p.askList == ["pharmacy_permission"] }

    /// What is known about the person after this question.
    static func remember(_ known: Known, _ p: ParsedQuestion) -> Known {
        Known(sex: p.sex ?? known.sex, canton: aboutACantonRule(p) ? known.canton : (p.canton ?? known.canton))
    }

    /// The question as the engine gets it: its own words first, the earlier ones for the gaps.
    static func carry(_ p: ParsedQuestion, _ known: Known) -> ParsedQuestion {
        var out = p
        out.sex = p.sex ?? known.sex
        out.canton = p.canton ?? (aboutACantonRule(p) ? nil : known.canton)
        return out
    }

    /// The booklet address's canton counts below what the questions say (it may be old).
    static func withBooklet(_ known: Known, _ canton: String?) -> Known {
        Known(sex: known.sex, canton: known.canton ?? canton)
    }

    /// Doses a question named, kept for the next questions about the same person, with ids of their own.
    static func keepTold(_ stored: [VaccinationRecord], _ told: [VaccinationRecord]) -> [VaccinationRecord] {
        stored + told.enumerated().map { i, r in
            var r = r
            r.id = "told-\(stored.count + i + 1)"
            return r
        }
    }

    static func asSex(_ v: String?) -> String? { v == "f" || v == "m" ? v : nil }

    /// ±1 year is no conflict (a birthday in between, an age rounded either way).
    static func agesDiffer(_ fromBooklet: Int, _ asked: Int?) -> Bool {
        guard let asked else { return false }
        return abs(fromBooklet - asked) > 1
    }

    /// The sex the engine gets (bug 18): agreed or only one stated → that one; they disagree →
    /// the pharmacist's choice, or `ask` until there is one.
    static func sexNow(booklet: String?, asked: String?, chosen: String?) -> (sex: String?, ask: Bool) {
        guard let booklet, let asked, booklet != asked else { return (asked ?? booklet, false) }
        return chosen.map { ($0, false) } ?? (nil, true)
    }

    struct DoseConflict {
        var told: VaccinationRecord
        var record: VaccinationRecord
    }

    /// Doses the server marked as differing from the records, each with the latest record of the
    /// same vaccine: the screen shows both and asks which is right, or both (task 4).
    static func doseConflicts(_ told: [VaccinationRecord], _ records: [VaccinationRecord]) -> [DoseConflict] {
        told.compactMap { d in
            guard d.flagList.contains("differs_from_records") else { return nil }
            let same = records.filter { r in r.date != nil && r.id != d.id && r.antigens.contains { d.antigens.contains($0) } }
            guard let latest = same.max(by: { ($0.date ?? "") < ($1.date ?? "") }) else { return nil }
            return DoseConflict(told: d, record: latest)
        }
    }
}
