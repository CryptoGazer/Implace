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
    /// When the vapour starts flowing in (the answer's absorb); nil: already full.
    var fillFrom: Date?
    var delay: Double = 0
    var width: CGFloat = 44
    var height: CGFloat = 168
    var reduceMotion = false

    private var grey: Bool { look.grey }
    // As the web's drawVapor: the grey shot clearly fuller than an empty barrel, the green one
    // denser and livelier the more there is to give now.
    private var amount: Double { grey ? 0.75 : min(1, 0.3 + 0.28 * look.density) }

    var body: some View {
        // The Implace_05 card syringe uses the same proportions as the web canvas.
        let needleHeight = (height * 0.12).rounded()
        let barrelWidth = (width * 0.62).rounded()
        let barrelTop = needleHeight + 6
        let barrel = CGRect(
            x: (width - barrelWidth) / 2, y: barrelTop,
            width: barrelWidth, height: (height * 0.8).rounded() - barrelTop
        )
        let inside = CGRect(x: barrel.minX + 1.5, y: barrel.minY + 3, width: barrel.width - 3, height: barrel.height - 5)
        TimelineView(.animation(minimumInterval: 1.0 / 20, paused: reduceMotion || look.level == 0)) { timeline in
            let rows = inside.height * CGFloat(currentLevel(timeline.date))
            let t = reduceMotion ? 0 : timeline.date.timeIntervalSinceReferenceDate.truncatingRemainder(dividingBy: 10_000)
                * (0.06 + 0.22 * look.storm)
            ZStack(alignment: .topLeading) {
                Canvas { ctx, _ in
                    ctx.fill(Path(barrel), with: .color(Ink.glassFog.opacity(0.16)))
                    let facet = CGRect(x: barrel.minX + barrel.width * 0.68, y: barrel.minY,
                                       width: barrel.width * 0.32, height: barrel.height)
                    ctx.fill(Path(facet), with: .color(Ink.glassDeep.opacity(0.07)))
                    let litEdge = CGRect(x: barrel.minX + 3, y: barrel.minY + 4, width: 2, height: barrel.height - 8)
                    ctx.fill(Path(litEdge), with: .color(.white.opacity(0.55)))
                    if rows > 0.5 {
                        let tint = CGRect(x: barrel.minX, y: inside.maxY - rows, width: barrel.width, height: rows + 2)
                        ctx.fill(Path(tint), with: .color((grey ? Ink.murky : Ink.glass).opacity(0.1)))
                    }
                }
                if rows > 0.5, let shot = SyringeShot.image(
                    width: Int(inside.width.rounded()), height: Int(inside.height.rounded()), rows: Double(rows), time: t,
                    amount: amount, grey: grey, seed: UInt32(id.count * 131 + 7)) {
                    Image(decorative: shot, scale: 1)
                        .interpolation(.none)
                        .resizable()
                        .frame(width: inside.width, height: inside.height)
                        .offset(x: inside.minX, y: inside.minY)
                }
                Canvas { ctx, _ in drawHardware(ctx, barrel: barrel, needleHeight: needleHeight) }
            }
        }
        .frame(width: width, height: height)
        .background(GeometryReader { proxy in
            // The needle's tip, where the vapour flows in.
            let frame = proxy.frame(in: .global)
            Color.clear.preference(key: SinkKey.self, value: look.level > 0 ? [id: CGPoint(x: frame.midX, y: frame.minY)] : [:])
        })
        .accessibilityHidden(true)
    }

    /// 0 until the vapour arrives, then up to the look's level as the flow goes on (4.2 s).
    private func currentLevel(_ now: Date) -> Double {
        guard look.level > 0 else { return 0 }
        guard let start = fillFrom, !reduceMotion else { return look.level }
        let u = min(max((now.timeIntervalSince(start) - 0.4 - delay) / (VapourClock.suckSeconds - 0.6), 0), 1)
        return look.level * u * u * (3 - 2 * u)
    }

    private func drawHardware(_ ctx: GraphicsContext, barrel: CGRect, needleHeight: CGFloat) {
        let center = width / 2
        let color = GraphicsContext.Shading.color(Ink.glassDeep)
        let needle = Path { path in
            path.move(to: CGPoint(x: center - 0.8, y: needleHeight + 3))
            path.addLine(to: CGPoint(x: center - 0.8, y: 6.2))
            path.addLine(to: CGPoint(x: center + 0.8, y: 0.4))
            path.addLine(to: CGPoint(x: center + 0.8, y: needleHeight + 3))
            path.closeSubpath()
        }
        let hub = Path { path in
            path.move(to: CGPoint(x: center - 3, y: needleHeight))
            path.addLine(to: CGPoint(x: center + 3, y: needleHeight))
            path.addLine(to: CGPoint(x: center + barrel.width * 0.24, y: barrel.minY))
            path.addLine(to: CGPoint(x: center - barrel.width * 0.24, y: barrel.minY))
            path.closeSubpath()
        }
        let flange = CGRect(x: center - width * 0.4773, y: barrel.maxY, width: width * 0.9545, height: 6)
        let rod = CGRect(x: center - 3, y: flange.maxY, width: 6, height: height - 6.5 - flange.maxY)
        let thumb = CGRect(x: barrel.minX, y: height - 6.5, width: barrel.width, height: 6)
        ctx.fill(needle, with: color)
        ctx.fill(hub, with: color)
        ctx.fill(Path(flange), with: color)
        ctx.fill(Path(rod), with: color)
        ctx.fill(Path(thumb), with: color)
    }
}

/// These vector assets use the web's rest poses and sRGB colors from Implace_05.
struct SendSyringeIcon: View {
    var body: some View {
        Image("SendSyringe").renderingMode(.original).resizable()
            .frame(width: 24, height: 40)
            .accessibilityHidden(true)
    }
}

struct MicrophoneIcon: View {
    var body: some View {
        Image("MicCompact").renderingMode(.original).resizable()
            .frame(width: 16, height: 24)
            .accessibilityHidden(true)
    }
}

struct SignInLockIcon: View {
    var body: some View {
        Image("SignInLock").renderingMode(.original).resizable()
            .frame(width: 24, height: 40)
            .accessibilityHidden(true)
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

    static func image(width w: Int, height h: Int, rows: Double, time t: Double, amount amt: Double, grey: Bool, seed: UInt32) -> CGImage? {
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
        guard let provider = CGDataProvider(data: Data(px) as CFData),
              let colorSpace = CGColorSpace(name: CGColorSpace.sRGB) else { return nil }
        return CGImage(
            width: w, height: h, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: w * 4,
            space: colorSpace, bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
            provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent)
    }
}
