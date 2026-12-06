//
//  Syringe.swift
//  Implace
//
//  The vertical syringe of each vaccine card (design: Syringe), filled with the texture's own
//  substance. It shows the shot, not the protection (Timur, 06.12): green and lively = give it
//  here now; grey and calm = a shot is needed, but not here or not now; empty = nothing to give.
//  On the answer it fills from the fog that flows in through its needle.
//

import SwiftUI

struct SyringeView: View {
    var look: SyringeLook
    var id: String
    /// When the vapour starts flowing in (the answer's absorb); nil: filled as it comes in.
    var fillFrom: Date?
    var delay: Double = 0
    var width: CGFloat = 44
    var height: CGFloat = 168
    var reduceMotion = false

    @State private var appeared = Date()

    // The card syringe of Implace_05 in a W × H box, as implace.js computes it.
    private var needleH: Double { (Double(height) * 0.12).rounded() }
    private var bw: Double { (Double(width) * 0.62).rounded() }
    private var cx: Double { Double(width) / 2 }
    private var bx: Double { cx - bw / 2 }
    private var bt: Double { needleH + 6 }
    private var bb: Double { (Double(height) * 0.8).rounded() }
    private var innerTop: Double { bt + 3 }
    private var innerH: Double { bb - innerTop - 2 }
    private var xL: Double { bx + 1.5 }
    private var yB: Double { bb - 2 }

    private var grey: Bool { look.grey }
    // As the web's drawVapor: the grey shot clearly fuller than an empty barrel, the green one
    // denser and livelier the more there is to give now.
    private var amount: Double { grey ? 0.75 : min(1, 0.3 + 0.28 * look.density) }

    var body: some View {
        TimelineView(.animation(minimumInterval: 1.0 / 30, paused: reduceMotion || look.level == 0)) { timeline in
            Canvas { ctx, _ in draw(&ctx, timeline.date) }
        }
        .frame(width: width, height: height)
        .background(GeometryReader { proxy in
            // The needle's tip, where the vapour flows in.
            let frame = proxy.frame(in: .global)
            Color.clear.preference(key: SinkKey.self, value: look.level > 0 ? [id: CGPoint(x: frame.midX, y: frame.minY)] : [:])
        })
        .onAppear { appeared = Date() }
        .accessibilityHidden(true)
    }

    /// How full it is: with the vapour's flow (4.2 s after the answer comes), else in 0.9 s.
    private func shown(_ now: Date) -> (level: Double, flowing: Double?) {
        guard look.level > 0 else { return (0, nil) }
        if reduceMotion { return (look.level, nil) }
        if let start = fillFrom {
            let u = Motion.clamp01((now.timeIntervalSince(start) - 0.35 - delay * 0.3) / VapourClock.suckSeconds)
            let f = u * u * (3 - 2 * u)
            return (look.level * f, f < 0.995 ? f : nil)
        }
        let el = (now.timeIntervalSince(appeared) - delay) / 0.9
        return (look.level * Motion.easeOutCubic(Motion.clamp01(el)), nil)
    }

    private func draw(_ ctx: inout GraphicsContext, _ now: Date) {
        let deep = Ink.glassDeep
        // hardware in the deep glass green: needle, hub
        var needle = Path()
        needle.move(to: CGPoint(x: cx - 0.8, y: needleH + 3))
        needle.addLine(to: CGPoint(x: cx - 0.8, y: 6.2))
        needle.addLine(to: CGPoint(x: cx + 0.8, y: 0.4))
        needle.addLine(to: CGPoint(x: cx + 0.8, y: needleH + 3))
        needle.closeSubpath()
        ctx.fill(needle, with: .color(deep))
        var hub = Path()
        hub.move(to: CGPoint(x: cx - 3, y: needleH))
        hub.addLine(to: CGPoint(x: cx + 3, y: needleH))
        hub.addLine(to: CGPoint(x: cx + bw * 0.24, y: bt))
        hub.addLine(to: CGPoint(x: cx - bw * 0.24, y: bt))
        hub.closeSubpath()
        ctx.fill(hub, with: .color(deep))
        // the barrel clear glass: a faint fog tint, a deeper band on the right, a lit strip on the left
        let barrel = CGRect(x: bx, y: bt, width: bw, height: bb - bt)
        ctx.fill(Path(barrel), with: .color(Ink.glassFog.opacity(0.16)))
        ctx.fill(Path(CGRect(x: bx + bw * 0.68, y: bt, width: bw * 0.32, height: bb - bt)), with: .color(deep.opacity(0.07)))
        ctx.fill(Path(CGRect(x: bx + 3, y: bt + 4, width: 2, height: bb - bt - 8)), with: .color(Color.white.opacity(0.55)))
        let s = shown(now)
        let fillH = innerH * s.level
        if fillH > 0.5 {
            var inner = ctx
            inner.clip(to: Path(barrel))
            let top = bb - 2 - fillH
            inner.fill(Path(CGRect(x: bx, y: top, width: bw, height: bb - top)), with: .color((grey ? Ink.murky : Ink.glass).opacity(0.1)))
            let t = reduceMotion ? 0 : now.timeIntervalSinceReferenceDate.truncatingRemainder(dividingBy: 10_000) * (0.06 + 0.22 * look.storm)
            let vw = Int((bx + bw - 1.5 - xL).rounded(.up)), vh = Int(innerH.rounded(.up))
            let wisp = s.flowing.map { (sin(Double.pi * min(1, $0 * 1.15)), now.timeIntervalSinceReferenceDate.truncatingRemainder(dividingBy: 10_000)) }
            if let shot = SyringeShot.image(width: vw, height: vh, rows: fillH, time: t, amount: amount, grey: grey,
                                            seed: UInt32(id.count * 131 + 7), wisp: wisp, wispX: cx - xL, barrelW: bw) {
                inner.draw(Image(decorative: shot, scale: 1).interpolation(.none),
                           in: CGRect(x: xL, y: yB - Double(vh), width: Double(vw), height: Double(vh)))
            }
        }
        // flange, rod, thumb
        let w = Double(width), h = Double(height)
        ctx.fill(Path(CGRect(x: cx - w * 0.4773, y: bb, width: w * 0.9545, height: 6)), with: .color(deep))
        ctx.fill(Path(CGRect(x: cx - 3, y: bb + 6, width: 6, height: h - 6.5 - bb - 6)), with: .color(deep))
        ctx.fill(Path(CGRect(x: cx - bw * 0.5, y: h - 6.5, width: bw, height: 6)), with: .color(deep))
    }
}

/// The design's status icons (16 × 16): filled circle with a mark.
struct StatusIcon: View {
    var status: CardStatus
    var size: CGFloat = 16

    var body: some View {
        Canvas { ctx, sz in
            let s = sz.width / 16
            let circle = Path(ellipseIn: CGRect(x: 0, y: 0, width: 16 * s, height: 16 * s))
            switch status {
            case .current:
                ctx.fill(circle, with: .color(Ink.glass))
                var p = Path()
                p.move(to: CGPoint(x: 4.4 * s, y: 8.3 * s)); p.addLine(to: CGPoint(x: 6.8 * s, y: 10.7 * s)); p.addLine(to: CGPoint(x: 11.6 * s, y: 5.7 * s))
                ctx.stroke(p, with: .color(Ink.paper), lineWidth: 1.6 * s)
            case .series:
                ctx.fill(circle, with: .color(Ink.mistStrong))
                var half = Path()
                half.move(to: CGPoint(x: 8 * s, y: 0))
                half.addArc(center: CGPoint(x: 8 * s, y: 8 * s), radius: 8 * s, startAngle: .degrees(-90), endAngle: .degrees(90), clockwise: false)
                half.closeSubpath()
                ctx.fill(half, with: .color(Ink.glass))
            case .booster, .catchup:
                ctx.fill(circle, with: .color(Ink.ink))
                ctx.fill(Path(CGRect(x: 7.05 * s, y: 3.6 * s, width: 1.9 * s, height: 8.8 * s)), with: .color(Ink.paper))
                if status == .catchup { ctx.fill(Path(CGRect(x: 3.6 * s, y: 7.05 * s, width: 8.8 * s, height: 1.9 * s)), with: .color(Ink.paper)) }
            case .missing, .illegible:
                ctx.fill(circle, with: .color(Ink.murky))
                ctx.fill(Path(ellipseIn: CGRect(x: 6.95 * s, y: 10.95 * s, width: 2.1 * s, height: 2.1 * s)), with: .color(Ink.paper))
                ctx.fill(Path(CGRect(x: 7.1 * s, y: 3.6 * s, width: 1.8 * s, height: 6 * s)), with: .color(Ink.paper))
            case .notRecommended:
                ctx.fill(circle, with: .color(Ink.mistStrong))
                ctx.fill(Path(CGRect(x: 4 * s, y: 7.05 * s, width: 8 * s, height: 1.9 * s)), with: .color(Ink.muted))
            }
        }
        .frame(width: size, height: size)
        .accessibilityHidden(true)
    }
}

/// The syringe's shot as the web draws it (implace.js Syringe drawVapor), on the CPU into a small
/// image, one pixel per point: clouds larger than the barrel computed per 2 × 2 points, the
/// density shown through a fixed grain, denser at the plunger; they only flow into each other.
enum SyringeShot {
    private static func hash(_ x: Int32, _ y: Int32, _ seed: UInt32) -> Double {
        var h = UInt32(bitPattern: x &* 374_761_393) &+ UInt32(bitPattern: y &* 668_265_263) &+ seed &* 2_246_822_519
        h = (h ^ (h >> 13)) &* 1_274_126_177
        return Double(h ^ (h >> 16)) / 4_294_967_296
    }

    private static func noise(_ x: Double, _ y: Double, _ seed: UInt32) -> Double {
        let ix = floor(x), iy = floor(y)
        let fx = x - ix, fy = y - iy
        let ux = fx * fx * (3 - 2 * fx), uy = fy * fy * (3 - 2 * fy)
        let i = Int32(ix), j = Int32(iy)
        let a = hash(i, j, seed), b = hash(i + 1, j, seed), c = hash(i, j + 1, seed), d = hash(i + 1, j + 1, seed)
        return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy
    }

    private static func fbm(_ x: Double, _ y: Double, _ seed: UInt32) -> Double {
        0.5 * noise(x, y, seed) + 0.25 * noise(x * 2.1 + 3.1, y * 2.1 + 1.7, seed) + 0.125 * noise(x * 4.3 + 7.2, y * 4.3 + 5.3, seed)
    }

    private static func smooth(_ a: Double, _ b: Double, _ x: Double) -> Double {
        let t = min(max((x - a) / (b - a), 0), 1)
        return t * t * (3 - 2 * t)
    }

    private static func rgb(_ hex: UInt32) -> (Double, Double, Double) {
        (Double((hex >> 16) & 0xFF) / 255, Double((hex >> 8) & 0xFF) / 255, Double(hex & 0xFF) / 255)
    }

    static func image(width w: Int, height h: Int, rows: Double, time t: Double, amount amt: Double, grey: Bool, seed: UInt32,
                      wisp: (strength: Double, t: Double)? = nil, wispX: Double = 0, barrelW: Double = 0) -> CGImage? {
        guard w > 0, h > 0 else { return nil }
        // Colours as the web: haze/mid/hi from the tokens; the grey shot darker in its folds.
        let haze = rgb(grey ? 0x9EAAA7 : 0xC8E2DA)
        let mid = rgb(grey ? 0x9EAAA7 : 0x156757)
        let hi = rgb(grey ? 0x5C6462 : 0x083D32)
        var px = [UInt8](repeating: 0, count: w * h * 4)
        let shown = min(h, Int(rows.rounded()))
        for by in stride(from: 0, to: h, by: 2) {
            for bx in stride(from: 0, to: w, by: 2) {
                let fb = Double(h - 1 - by)
                let x = Double(bx) / 30, y = fb / 30
                let q = fbm(x + 0.13 * t, y + 0.07 * t, seed)
                let f = fbm(x + 1.4 * q + 0.05 * t, y + 1.4 * q - 0.06 * t, seed)
                let rise = 1 - 0.3 * (fb / Double(h))
                let base = min(max((f - 0.24) / 0.3, 0), 1) * amt * rise
                let e = smooth(0.5, 0.85, f) * (grey ? 0.7 : 1)
                let cr = mid.0 + (hi.0 - mid.0) * e, cg = mid.1 + (hi.1 - mid.1) * e, cb = mid.2 + (hi.2 - mid.2) * e
                for yy in by..<min(by + 2, h) {
                    let fromBottom = h - 1 - yy
                    guard fromBottom < shown else { continue }
                    for xx in bx..<min(bx + 2, w) {
                        let dens = base * smooth(0, 10, Double(shown - fromBottom))
                        let on = hash(Int32(xx), Int32(yy), seed &+ 97) < dens * 1.15
                        let a = on ? (grey ? 0.8 : 0.92) * (0.65 + 0.35 * dens) : dens * (grey ? 0.4 : 0.3)
                        let (r, g, b) = on ? (cr, cg, cb) : haze
                        let o = (yy * w + xx) * 4
                        // premultiplied RGBA
                        px[o] = UInt8(min(255, r * a * 255))
                        px[o + 1] = UInt8(min(255, g * a * 255))
                        px[o + 2] = UInt8(min(255, b * a * 255))
                        px[o + 3] = UInt8(min(255, a * 255))
                    }
                }
            }
        }
        // While it draws in (Implace_05 "Aufsaugen"): a wisp runs down from the hub to the surface,
        // swaying, in grains (y counted from the barrel's inner top, as the image is).
        if let wisp, wisp.strength > 0 {
            let surf = Double(h) - rows
            let span = max(1, surf)
            let t3 = wisp.t
            let glass = rgb(0x156757), deep = rgb(0x083D32), murky = rgb(0x9EAAA7)
            var y = 0.0
            while y < surf {
                let kk = y / span
                let sway = (noise(y / 14 - t3 * 2.2, t3 * 0.7, seed) - 0.5) * barrelW * (0.25 + 0.45 * kk)
                let wide = 1.5 + 5 * kk
                let tick = Int32(Int(floor(t3 * 20)) % 100_000) * 131
                for j in 0..<3 {
                    let gx = wispX + sway + (hash(Int32(y) * 7 + Int32(j), tick, seed) - 0.5) * wide * 2
                    if hash(Int32(gx), Int32(y) + 977, seed) <= 0.35 { continue }
                    let a = (0.55 - 0.3 * kk) * wisp.strength
                    guard a > 0 else { continue }
                    let xi = Int(gx.rounded()), yi = Int(y)
                    guard xi >= 0, xi < w, yi >= 0, yi < h else { continue }
                    let c = grey ? murky : (j > 0 ? glass : deep)
                    let o = (yi * w + xi) * 4
                    // "over" onto what is there (premultiplied)
                    let keep = 1 - a
                    px[o] = UInt8(min(255, Double(px[o]) * keep + c.0 * a * 255))
                    px[o + 1] = UInt8(min(255, Double(px[o + 1]) * keep + c.1 * a * 255))
                    px[o + 2] = UInt8(min(255, Double(px[o + 2]) * keep + c.2 * a * 255))
                    px[o + 3] = UInt8(min(255, Double(px[o + 3]) * keep + a * 255))
                }
                y += 1
            }
        }
        guard let provider = CGDataProvider(data: Data(px) as CFData),
              let colorSpace = CGColorSpace(name: CGColorSpace.sRGB) else { return nil }
        return CGImage(
            width: w, height: h, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: w * 4,
            space: colorSpace, bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
            provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent)
    }
}
