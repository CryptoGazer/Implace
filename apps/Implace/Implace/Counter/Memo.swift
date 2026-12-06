//
//  Memo.swift
//  Implace
//
//  The patient explainer (brief, Part A) travels in its own link: the QR holds
//  https://implace.xyz/merkblatt#<data>. The part after "#" never leaves the phone that scans it,
//  so nothing about the person is stored or logged anywhere. Same format as
//  apps/web/src/components/memo/memo.ts (version 1):
//      1 . lang . YYYYMMDD . age . now . doctor . later . ok
//

import CoreImage.CIFilterBuiltins
import UIKit

enum MemoVaccine: String {
    case dtp, influenza, covid19, pneumococcal, zoster, tbe, rsv
    case menAcwy = "men_acwy"
    case menB = "men_b"

    var code: String {
        switch self {
        case .dtp: "d"
        case .influenza: "i"
        case .covid19: "c"
        case .pneumococcal: "p"
        case .zoster: "z"
        case .tbe: "t"
        case .rsv: "r"
        case .menAcwy: "a"
        case .menB: "b"
        }
    }
}

struct MemoData {
    var lang: Lang
    var today: String
    var age: Int?
    var now: [MemoVaccine] = []
    var doctor: [MemoVaccine] = []
    var later: [(date: String, vaccine: MemoVaccine, dose: Int?)] = []
    var ok: [MemoVaccine] = []

    func encoded() -> String {
        let compact = { (iso: String) in iso.replacingOccurrences(of: "-", with: "") }
        let codes = { (vs: [MemoVaccine]) in vs.map(\.code).joined() }
        let laterText = later.map { compact($0.date) + $0.vaccine.code + ($0.dose.map(String.init) ?? "") }.joined(separator: "_")
        return ["1", lang.rawValue, compact(today), age.map(String.init) ?? "", codes(now), codes(doctor), laterText, codes(ok)]
            .joined(separator: ".")
    }

    var url: URL {
        var c = URLComponents(url: Config.memoBase, resolvingAgainstBaseURL: false)!
        c.fragment = encoded()
        return c.url!
    }
}

enum QR {
    /// A crisp QR image for the memo link (medium error correction, like the web's).
    static func image(_ text: String, size: CGFloat) -> UIImage? {
        let filter = CIFilter.qrCodeGenerator()
        filter.message = Data(text.utf8)
        filter.correctionLevel = "M"
        guard let output = filter.outputImage else { return nil }
        let scale = max(1, floor(size * UIScreen.main.scale / output.extent.width))
        let scaled = output.transformed(by: CGAffineTransform(scaleX: scale, y: scale))
        guard let cg = CIContext().createCGImage(scaled, from: scaled.extent) else { return nil }
        return UIImage(cgImage: cg, scale: UIScreen.main.scale, orientation: .up)
    }
}
