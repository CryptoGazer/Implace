//
//  Motion.swift
//  Implace
//
//  The web's motion, reproduced exactly: CSS cubic-bezier timing (also the overshooting ones the
//  design uses for "jump up a little and settle", e.g. cubic-bezier(0.3, 1.6, 0.5, 1)), CSS keyframe
//  intervals (the timing function applies per interval, as in CSS), and SVG paths parsed from the
//  design system's own strings so shapes and morphs are the same numbers as on the web.
//

import SwiftUI

/// CSS `cubic-bezier(x1, y1, x2, y2)`: y for a given time fraction (x), solved like browsers do.
struct CubicBezier {
    let x1, y1, x2, y2: Double

    init(_ x1: Double, _ y1: Double, _ x2: Double, _ y2: Double) {
        self.x1 = x1; self.y1 = y1; self.x2 = x2; self.y2 = y2
    }

    private func bx(_ s: Double) -> Double { 3 * (1 - s) * (1 - s) * s * x1 + 3 * (1 - s) * s * s * x2 + s * s * s }
    private func by(_ s: Double) -> Double { 3 * (1 - s) * (1 - s) * s * y1 + 3 * (1 - s) * s * s * y2 + s * s * s }
    private func dbx(_ s: Double) -> Double { 3 * (1 - s) * (1 - s) * x1 + 6 * (1 - s) * s * (x2 - x1) + 3 * s * s * (1 - x2) }

    func callAsFunction(_ t: Double) -> Double {
        if t <= 0 { return 0 }
        if t >= 1 { return 1 }
        var s = t
        for _ in 0..<8 {
            let d = dbx(s)
            if abs(d) < 1e-6 { break }
            let next = s - (bx(s) - t) / d
            if next < 0 || next > 1 { break }
            s = next
        }
        if abs(bx(s) - t) > 1e-4 {  // bisection fallback
            var lo = 0.0, hi = 1.0
            s = t
            for _ in 0..<30 {
                if bx(s) < t { lo = s } else { hi = s }
                s = (lo + hi) / 2
            }
        }
        return by(s)
    }

    static let ease = CubicBezier(0.25, 0.1, 0.25, 1)
    static let easeIn = CubicBezier(0.42, 0, 1, 1)
    static let easeOut = CubicBezier(0, 0, 0.58, 1)
    static let easeInOut = CubicBezier(0.42, 0, 0.58, 1)
    static let linear = CubicBezier(0, 0, 1, 1)

    /// As a SwiftUI animation of the given length (for state-driven transitions).
    func animation(_ duration: Double, delay: Double = 0) -> Animation {
        .timingCurve(x1, y1, x2, y2, duration: duration).delay(delay)
    }
}

enum Motion {
    static func clamp01(_ x: Double) -> Double { min(max(x, 0), 1) }
    static func lerp(_ a: Double, _ b: Double, _ t: Double) -> Double { a + (b - a) * t }
    static func smoothstep(_ a: Double, _ b: Double, _ x: Double) -> Double {
        let t = clamp01((x - a) / (b - a))
        return t * t * (3 - 2 * t)
    }
    static func easeInOutCubic(_ t: Double) -> Double { t < 0.5 ? 4 * t * t * t : 1 - pow(-2 * t + 2, 3) / 2 }
    static func easeOutCubic(_ t: Double) -> Double { 1 - pow(1 - t, 3) }

    /// Progress of a CSS animation `duration delay` at `t` seconds (fill both), through its curve.
    static func progress(_ t: Double, delay: Double, duration: Double, _ curve: CubicBezier = .ease) -> Double {
        curve(clamp01((t - delay) / duration))
    }

    /// A value from CSS-like keyframes: [(offset 0...1, value)], the curve applied per interval.
    static func keyframes(_ p: Double, _ frames: [(Double, Double)], _ curve: CubicBezier) -> Double {
        guard let first = frames.first, let last = frames.last else { return 0 }
        if p <= first.0 { return first.1 }
        if p >= last.0 { return last.1 }
        for i in 1..<frames.count where p <= frames[i].0 {
            let (o0, v0) = frames[i - 1], (o1, v1) = frames[i]
            let local = o1 > o0 ? (p - o0) / (o1 - o0) : 1
            return lerp(v0, v1, curve(local))
        }
        return last.1
    }
}

/// An SVG path of the commands the design's icons use (M, L, H, V, Q, C, Z; absolute and relative),
/// kept as numbers so two paths with the same structure can be morphed like CSS `d` animations.
struct SVGPath {
    enum Seg { case move(CGPoint), line(CGPoint), quad(CGPoint, CGPoint), cubic(CGPoint, CGPoint, CGPoint), close }
    var segs: [Seg]

    init(_ d: String) {
        var segs: [Seg] = []
        var tokens: [String] = []
        var cur = ""
        for ch in d {
            if ch.isLetter {
                if !cur.isEmpty { tokens.append(cur); cur = "" }
                tokens.append(String(ch))
            } else if ch == " " || ch == "," {
                if !cur.isEmpty { tokens.append(cur); cur = "" }
            } else if ch == "-" && !cur.isEmpty && !cur.hasSuffix("e") {
                tokens.append(cur); cur = "-"
            } else {
                cur.append(ch)
            }
        }
        if !cur.isEmpty { tokens.append(cur) }
        var i = 0
        var cmd = "M"
        var p = CGPoint.zero
        var start = CGPoint.zero
        func num() -> Double { defer { i += 1 }; return Double(tokens[i]) ?? 0 }
        while i < tokens.count {
            if let c = tokens[i].first, c.isLetter { cmd = tokens[i]; i += 1; if cmd == "Z" || cmd == "z" { segs.append(.close); p = start; continue } }
            guard i < tokens.count else { break }
            let rel = cmd == cmd.lowercased()
            let o = rel ? p : .zero
            switch cmd.uppercased() {
            case "M":
                p = CGPoint(x: o.x + num(), y: o.y + num()); start = p; segs.append(.move(p)); cmd = rel ? "l" : "L"
            case "L":
                p = CGPoint(x: o.x + num(), y: o.y + num()); segs.append(.line(p))
            case "H":
                p = CGPoint(x: (rel ? p.x : 0) + num(), y: p.y); segs.append(.line(p))
            case "V":
                p = CGPoint(x: p.x, y: (rel ? p.y : 0) + num()); segs.append(.line(p))
            case "Q":
                let c = CGPoint(x: o.x + num(), y: o.y + num())
                p = CGPoint(x: o.x + num(), y: o.y + num()); segs.append(.quad(c, p))
            case "C":
                let c1 = CGPoint(x: o.x + num(), y: o.y + num())
                let c2 = CGPoint(x: o.x + num(), y: o.y + num())
                p = CGPoint(x: o.x + num(), y: o.y + num()); segs.append(.cubic(c1, c2, p))
            default:
                i += 1
            }
        }
        self.segs = segs
    }

    init(segs: [Seg]) { self.segs = segs }

    /// The path drawn in a box: the design's viewBox units scaled by `s`, shifted by `offset`.
    func path(scale s: CGFloat = 1, offset: CGPoint = .zero) -> Path {
        let f = { (q: CGPoint) in CGPoint(x: offset.x + q.x * s, y: offset.y + q.y * s) }
        var path = Path()
        for seg in segs {
            switch seg {
            case .move(let q): path.move(to: f(q))
            case .line(let q): path.addLine(to: f(q))
            case .quad(let c, let q): path.addQuadCurve(to: f(q), control: f(c))
            case .cubic(let c1, let c2, let q): path.addCurve(to: f(q), control1: f(c1), control2: f(c2))
            case .close: path.closeSubpath()
            }
        }
        return path
    }

    /// Point by point between two paths of the same structure (as a CSS `d` keyframe does).
    static func mix(_ a: SVGPath, _ b: SVGPath, _ t: Double) -> SVGPath {
        guard a.segs.count == b.segs.count else { return t < 0.5 ? a : b }
        let m = { (p: CGPoint, q: CGPoint) in CGPoint(x: p.x + (q.x - p.x) * t, y: p.y + (q.y - p.y) * t) }
        return SVGPath(segs: zip(a.segs, b.segs).map { x, y in
            switch (x, y) {
            case (.move(let p), .move(let q)): return .move(m(p, q))
            case (.line(let p), .line(let q)): return .line(m(p, q))
            case (.quad(let c, let p), .quad(let d, let q)): return .quad(m(c, d), m(p, q))
            case (.cubic(let c1, let c2, let p), .cubic(let d1, let d2, let q)): return .cubic(m(c1, d1), m(c2, d2), m(p, q))
            default: return x
            }
        })
    }
}
