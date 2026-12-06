//
//  Icons.swift
//  Implace
//
//  The icons of Timur's Implace_05 design ("Значки — выбрано"), drawn from the same SVG numbers as
//  apps/web/src/components/implace/implace.js (MicCompact, SendSyringe, LockIcon) and moving as
//  implace.css moves them: the microphone's capsule lifts, the syringe leans on its foot and its
//  plunger gives (both overshoot a little and settle), the padlock pours into the syringe ("Налив").
//

import SwiftUI

private extension Color {
    static let deep = Ink.glassDeep          // --glass-deep
    static let glassC = Ink.glass            // --glass
    static let lit = Ink.glass3.opacity(0.8) // --glass-3 at 0.8
    static let inkG = Ink.glassInk           // --glass-ink
}

/// One SVG path at viewBox scale (the icon's frame is its viewBox in points).
struct SVGShape: Shape {
    var d: SVGPath
    init(_ d: String) { self.d = SVGPath(d) }
    init(path: SVGPath) { d = path }
    func path(in rect: CGRect) -> Path { d.path() }
}

private func box(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat) -> some View {
    Rectangle().frame(width: w, height: h).position(x: x + w / 2, y: y + h / 2)
}

// MARK: - Microphone (16 × 24)

struct MicIcon: View {
    /// The hint: the capsule lifts 2 pt out of its holder.
    var lifted = false
    /// Listening («Налив», Implace_05 "Нажатие"): the capsule empties to glass-fog and fills with
    /// the voice, up and down, until pressed again.
    var listening = false
    var reduceMotion = false

    var body: some View {
        ZStack(alignment: .topLeading) {
            ZStack(alignment: .topLeading) {
                SVGShape("M5.50 2.60 Q5.50 1.00 7.10 1.00 L8.90 1.00 Q10.50 1.00 10.50 2.60 L10.50 12.00 L5.50 12.00Z").fill(listening ? Ink.glassFog : Color.glassC)
                SVGShape("M8.70 1.00 L8.90 1.00 Q10.50 1.00 10.50 2.60 L10.50 12.00 L8.70 12.00Z").fill(listening ? Ink.glassFog : Color.deep)
                SVGShape("M5.50 2.20 L5.50 2.60 Q5.50 1.00 7.10 1.00 L8.70 1.00 L8.70 2.20Z").fill(Color.lit).opacity(listening ? 0 : 1)
                if listening {
                    TimelineView(.animation(paused: reduceMotion)) { tl in
                        let u = tl.date.timeIntervalSinceReferenceDate.truncatingRemainder(dividingBy: 1.3) / 1.3
                        let level = reduceMotion ? 0.6 : Motion.keyframes(u, [(0, 0.25), (0.18, 0.8), (0.34, 0.45), (0.52, 0.95), (0.70, 0.35), (0.86, 0.7), (1, 0.25)], .easeInOut)
                        // rect 5.5, 1.5, 5 × 10.5, scaled from its foot (8, 12)
                        Rectangle().fill(Color.glassC)
                            .frame(width: 5, height: 10.5 * level)
                            .position(x: 8, y: 12 - 10.5 * level / 2)
                    }
                    .frame(width: 16, height: 24)
                }
            }
            .animation(.easeOut(duration: 0.2), value: listening)
            .offset(y: lifted ? -2 : 0)
            .animation(CubicBezier(0.3, 1.7, 0.5, 1).animation(0.345), value: lifted)
            MicCup().stroke(Color.deep, style: StrokeStyle(lineWidth: 1.4, lineJoin: .miter))
            box(7.3, 15.2, 1.4, 6.3).foregroundStyle(Color.deep)
            box(7.3, 15.2, 0.63, 6.3).foregroundStyle(Color.inkG)
            SVGShape("M4.50 22.00 Q4.50 21.50 5.00 21.50 L11.00 21.50 Q11.50 21.50 11.50 22.00 L11.50 22.80 Q11.50 23.30 11.00 23.30 L5.00 23.30 Q4.50 23.30 4.50 22.80Z").fill(Color.deep)
            box(4.5, 21.5, 7, 0.72).foregroundStyle(Color.inkG)
        }
        .frame(width: 16, height: 24, alignment: .topLeading)
    }
}

/// "M3 8.5v2.5a5 5 0 0 0 10 0v-2.5": the holder's cup.
private struct MicCup: Shape {
    func path(in rect: CGRect) -> Path {
        var p = Path()
        p.move(to: CGPoint(x: 3, y: 8.5))
        p.addLine(to: CGPoint(x: 3, y: 11))
        p.addArc(center: CGPoint(x: 8, y: 11), radius: 5, startAngle: .degrees(180), endAngle: .degrees(0), clockwise: true)
        p.addLine(to: CGPoint(x: 13, y: 8.5))
        return p
    }
}

// MARK: - Send syringe (24 × 40)

struct SendSyringeIcon: View {
    /// The press («Импульс», Implace_05 "Нажатие"), from this moment for 1 s: never tilted; the
    /// plunger gives, a light band runs up the glass, the needle's tip glints.
    var pressStart: Date? = nil
    /// The hint: it leans on its foot, the plunger gives a little (not on an empty field).
    var hint = false
    var empty = false

    private var pressed: Bool { pressStart.map { Date().timeIntervalSince($0) < 1.0 } ?? false }
    private var plungerY: CGFloat { hint && !empty && !pressed ? -1 : 0 }
    private var contentScale: CGFloat { hint && !empty && !pressed ? 0.9515 : 1 }
    private var plungerAnim: Animation {
        hint ? CubicBezier(0.3, 1.8, 0.5, 1).animation(0.276, delay: 0.092) : CubicBezier(0.2, 0.7, 0.2, 1).animation(0.207)
    }

    var body: some View {
        TimelineView(.animation(paused: !pressed)) { tl in
            let p = pressStart.map { tl.date.timeIntervalSince($0) } ?? 9
            body(pulse: p < 1.0 ? p : nil)
        }
        .frame(width: 24, height: 40)
    }

    private func body(pulse t: Double?) -> some View {
        // im-send-push .9 s ease: 0 → −2.5 (20–45 %) → 0
        let push = t.map { Motion.keyframes(Motion.clamp01($0 / 0.9), [(0, 0), (0.2, -2.5), (0.45, -2.5), (1, 0)], .ease) } ?? 0
        // im-send-band .8 s cubic-bezier(.4,0,.2,1) from .1 s: up 19 pt, opacity 0 → .75 → .75 → 0
        let bandP = t.map { Motion.clamp01(($0 - 0.1) / 0.8) } ?? -1
        let bandCurve = CubicBezier(0.4, 0, 0.2, 1)
        let bandY = bandP < 0 ? 0 : Motion.keyframes(bandP, [(0, 0), (0.8, -19), (1, -19)], bandCurve)
        let bandO = bandP < 0 ? 0 : Motion.keyframes(bandP, [(0, 0), (0.1, 0.75), (0.8, 0.75), (1, 0)], bandCurve)
        // im-send-glint 1 s ease: deep → #7fc4b0 at 80 % → deep
        let glint = t.map { Motion.keyframes(Motion.clamp01($0), [(0, 0), (0.7, 0), (0.8, 1), (1, 0)], .ease) } ?? 0
        return ZStack(alignment: .topLeading) {
            ZStack(alignment: .topLeading) {
                SVGShape("M11 31.6 L13 31.6 L13 36.4 L11 36.4Z").fill(Color.deep)
                SVGShape("M8 36 L16 36 L16 38 L8 38Z").fill(Color.deep)
            }
            .offset(y: t != nil ? push : plungerY)
            .animation(t != nil ? nil : plungerAnim, value: plungerY)
            ZStack {
                SVGShape("M11 8.5 L11 3 L12 0 L12 8.5Z").fill(Color.deep)
                SVGShape("M11 8.5 L11 3 L12 0 L12 8.5Z").fill(Color(hex: 0x7FC4B0)).opacity(glint)
            }
            box(8, 10, 8, 20.6).foregroundStyle(Ink.glassFog)
            ZStack(alignment: .topLeading) {
                box(8, 10, 8, 20.6).foregroundStyle(Color.glassC)
                box(13, 10, 3, 20.6).foregroundStyle(Color.deep)
            }
            .frame(width: 24, height: 40, alignment: .topLeading)
            // transform-origin 0 10px: the content shrinks from below as far as the plunger goes in
            .scaleEffect(x: 1, y: contentScale, anchor: UnitPoint(x: 0, y: 10.0 / 40))
            .animation(plungerAnim, value: contentScale)
            box(8, 10, 5, 1).foregroundStyle(Color.lit)
            box(8, 27, 8, 2).foregroundStyle(Color.white).opacity(bandO).offset(y: bandY)
            SVGShape("M10 8 L14 8 L15 10.5 L9 10.5Z").fill(Color.deep)
            SVGShape("M5 30 L19 30 L19 32 L5 32Z").fill(Color.deep)
        }
        .frame(width: 24, height: 40, alignment: .topLeading)
        .rotationEffect(.degrees(hint && t == nil ? -8 : 0), anchor: .bottom)
        .offset(y: hint && t == nil ? 1 : 0)
        .animation(t != nil ? nil : (hint ? CubicBezier(0.3, 1.6, 0.5, 1).animation(0.506) : CubicBezier(0.3, 0, 0.3, 1).animation(0.391)), value: hint)
    }
}

/// The plain syringe the padlock becomes (LockIcon's `im-ul-fs` group).
private struct PlainSyringe: View {
    var body: some View {
        ZStack(alignment: .topLeading) {
            SVGShape("M11 8.5 L11 3 L12 0 L12 8.5Z").fill(Color.deep)
            box(8, 10, 8, 20.6).foregroundStyle(Color.glassC)
            box(13, 10, 3, 20.6).foregroundStyle(Color.deep)
            box(8, 10, 5, 1).foregroundStyle(Color.lit)
            SVGShape("M10 8 L14 8 L15 10.5 L9 10.5Z").fill(Color.deep)
            SVGShape("M5 30 L19 30 L19 32 L5 32Z").fill(Color.deep)
            SVGShape("M11 31.6 L13 31.6 L13 36.4 L11 36.4Z").fill(Color.deep)
            SVGShape("M8 36 L16 36 L16 38 L8 38Z").fill(Color.deep)
        }
        .frame(width: 24, height: 40, alignment: .topLeading)
    }
}

// MARK: - Padlock and its pour (24 × 40)

/// The design's numbers for the padlock and every shape it flows into (implace.js UL, implace.css
/// im-ul-* keyframes). Paths of one morph have the same points, as CSS `d` animations need.
enum LockShapes {
    static let point = SVGPath("M12.00 30.80 L12.00 30.80 L12.00 30.80 L12.00 30.80 Z")
    static let flange = SVGPath("M5.00 30.00 L19.00 30.00 L19.00 32.00 L5.00 32.00 Z")
    static let rod = SVGPath("M11.00 31.60 L13.00 31.60 L13.00 36.40 L11.00 36.40 Z")
    static let thumb = SVGPath("M8.00 36.00 L16.00 36.00 L16.00 38.00 L8.00 38.00 Z")
    static let body = SVGPath("M5.00 18.88 L5.98 18.00 L7.33 18.00 L8.68 18.00 L10.03 18.00 L11.38 18.00 L12.73 18.00 L14.07 18.00 L15.42 18.00 L16.77 18.00 L18.12 18.00 L19.00 18.88 L19.00 20.13 L19.00 21.38 L19.00 22.63 L19.00 23.88 L19.00 25.13 L19.00 26.37 L19.00 27.62 L19.00 28.87 L19.00 30.12 L18.02 31.00 L16.67 31.00 L15.32 31.00 L13.97 31.00 L12.62 31.00 L11.27 31.00 L9.93 31.00 L8.58 31.00 L7.23 31.00 L5.88 31.00 L5.00 30.12 L5.00 28.87 L5.00 27.62 L5.00 26.37 L5.00 25.12 L5.00 23.87 L5.00 22.63 L5.00 21.38 L5.00 20.13 Z")
    static let barrel = SVGPath("M8.00 10.00 L8.80 10.00 L9.60 10.00 L10.40 10.00 L11.20 10.00 L12.00 10.00 L12.80 10.00 L13.60 10.00 L14.40 10.00 L15.20 10.00 L16.00 10.00 L16.00 12.06 L16.00 14.12 L16.00 16.18 L16.00 18.24 L16.00 20.30 L16.00 22.36 L16.00 24.42 L16.00 26.48 L16.00 28.54 L16.00 30.60 L15.20 30.60 L14.40 30.60 L13.60 30.60 L12.80 30.60 L12.00 30.60 L11.20 30.60 L10.40 30.60 L9.60 30.60 L8.80 30.60 L8.00 30.60 L8.00 28.54 L8.00 26.48 L8.00 24.42 L8.00 22.36 L8.00 20.30 L8.00 18.24 L8.00 16.18 L8.00 14.12 L8.00 12.06 Z")
    static let clip = SVGPath("M5.00 18.88 L5.88 18.00 L18.12 18.00 L19.00 18.88 L19.00 30.12 L18.12 31.00 L5.88 31.00 L5.00 30.12 Z")
    static let wave = SVGPath("M-9.00 31.00 Q-7.25 30.25 -5.50 31.00 Q-3.75 31.75 -2.00 31.00 Q-0.25 30.25 1.50 31.00 Q3.25 31.75 5.00 31.00 Q6.75 30.25 8.50 31.00 Q10.25 31.75 12.00 31.00 Q13.75 30.25 15.50 31.00 Q17.25 31.75 19.00 31.00 Q20.75 30.25 22.50 31.00 Q24.25 31.75 26.00 31.00 L26.00 45.00 L-9.00 45.00 Z")
    static let calm = SVGPath("M-9.00 31.00 Q-7.25 31.00 -5.50 31.00 Q-3.75 31.00 -2.00 31.00 Q-0.25 31.00 1.50 31.00 Q3.25 31.00 5.00 31.00 Q6.75 31.00 8.50 31.00 Q10.25 31.00 12.00 31.00 Q13.75 31.00 15.50 31.00 Q17.25 31.00 19.00 31.00 Q20.75 31.00 22.50 31.00 Q24.25 31.00 26.00 31.00 L26.00 45.00 L-9.00 45.00 Z")
    static let needlePoint = SVGPath("M12.00 10.50" + String(repeating: " L12.00 10.50", count: 47) + " Z")
    static let needle = SVGPath("M9.00 10.50 L9.27 9.83 L9.54 9.15 L9.81 8.48 L10.20 8.00 L10.93 8.00 L11.00 7.35 L11.00 6.62 L11.00 5.90 L11.00 5.17 L11.00 4.45 L11.00 3.72 L11.00 3.00 L11.08 2.75 L11.17 2.50 L11.25 2.25 L11.33 2.00 L11.42 1.75 L11.50 1.50 L11.58 1.25 L11.67 1.00 L11.75 0.75 L11.83 0.50 L11.92 0.25 L12.00 0.00 L12.00 1.06 L12.00 2.12 L12.00 3.17 L12.00 4.23 L12.00 5.29 L12.00 6.35 L12.00 7.40 L12.46 8.00 L13.52 8.00 L14.21 8.54 L14.61 9.52 L15.00 10.50 L14.50 10.50 L14.00 10.50 L13.50 10.50 L13.00 10.50 L12.50 10.50 L12.00 10.50 L11.50 10.50 L11.00 10.50 L10.50 10.50 L10.00 10.50 L9.50 10.50 Z")
    static let shackle = SVGPath("M6.60 19.00 L6.60 17.94 L6.60 16.88 L6.60 15.82 L6.60 14.76 L6.60 13.70 L6.60 12.64 L6.60 11.58 L6.60 10.52 L6.60 9.46 L6.60 8.40 L6.60 7.34 L6.60 6.28 L6.92 5.96 L7.23 5.65 L7.55 5.33 L7.86 5.02 L8.30 5.00 L8.74 5.00 L9.19 5.00 L9.64 5.00 L10.08 5.00 L10.53 5.00 L10.97 5.00 L11.42 5.00 L12.28 5.86 L12.70 6.89 L12.70 8.10 L12.70 9.31 L12.70 10.52 L12.70 11.73 L12.70 12.95 L12.70 14.16 L12.70 15.37 L12.70 16.58 L12.70 17.79 L12.70 19.00 L11.30 17.83 L11.30 15.26 L11.30 12.69 L11.30 10.12 L11.30 7.55 L9.65 6.40 L8.00 7.55 L8.00 10.12 L8.00 12.69 L8.00 15.26 L8.00 17.83 Z")
    static let cup = SVGPath("M6.30 -20.50 L6.30 -21.42 L6.30 -22.34 L6.33 -23.26 L6.45 -24.17 L6.73 -25.04 L7.09 -25.88 L7.65 -26.61 L8.28 -27.27 L9.01 -27.83 L9.83 -28.22 L10.70 -28.53 L11.61 -28.65 L12.52 -28.63 L13.43 -28.51 L14.28 -28.17 L15.09 -27.75 L15.82 -27.19 L16.43 -26.51 L16.97 -25.77 L17.32 -24.92 L17.56 -24.04 L17.68 -23.13 L17.70 -22.21 L17.70 -21.29 L17.57 -20.50 L16.65 -20.50 L16.30 -21.07 L16.30 -21.98 L16.30 -22.90 L16.19 -23.82 L15.92 -24.69 L15.47 -25.48 L14.87 -26.17 L14.14 -26.73 L13.29 -27.08 L12.39 -27.25 L11.48 -27.23 L10.59 -27.03 L9.76 -26.65 L9.03 -26.09 L8.45 -25.38 L8.04 -24.57 L7.79 -23.69 L7.70 -22.78 L7.70 -21.86 L7.70 -20.94 L7.22 -20.50 Z")
    static let key = SVGPath("M13.70 21.00 L16.30 21.00 L16.30 23.60 L15.70 24.20 L15.70 27.50 L14.30 27.50 L14.30 24.20 L13.70 23.60 Z")
}

struct LockIcon: View {
    enum Phase { case locked, pour, field }
    var phase: Phase
    var pourStart: Date?
    var failStart: Date?
    var busy: Bool
    var empty: Bool
    var hint = false

    private static let soft = CubicBezier(0.45, 0, 0.2, 1)

    private var animating: Bool {
        busy || (phase == .pour) || (failStart.map { Date().timeIntervalSince($0) < 2.1 } ?? false)
    }

    var body: some View {
        TimelineView(.animation(paused: !animating && phase != .pour)) { tl in
            Canvas { ctx, _ in draw(&ctx, tl.date) }
                .frame(width: 24, height: 40)
        }
        .frame(width: 24, height: 40)
        .opacity(empty && phase == .locked ? 0.5 : 1)
        .animation(.easeOut(duration: 0.2), value: empty)
    }

    private func mix(_ a: Color, _ b: Color, _ t: Double) -> Color {
        let ua = UIColor(a), ub = UIColor(b)
        var r1: CGFloat = 0, g1: CGFloat = 0, b1: CGFloat = 0, a1: CGFloat = 0
        var r2: CGFloat = 0, g2: CGFloat = 0, b2: CGFloat = 0, a2: CGFloat = 0
        ua.getRed(&r1, green: &g1, blue: &b1, alpha: &a1)
        ub.getRed(&r2, green: &g2, blue: &b2, alpha: &a2)
        let f = CGFloat(t)
        return Color(.sRGB, red: r1 + (r2 - r1) * f, green: g1 + (g2 - g1) * f, blue: b1 + (b2 - b1) * f, opacity: a1 + (a2 - a1) * f)
    }

    private func draw(_ ctx: inout GraphicsContext, _ now: Date) {
        typealias M = Motion
        let t = pourStart.map { now.timeIntervalSince($0) } ?? (phase == .field ? 99 : -1)
        let pouring = t >= 0
        let abs = now.timeIntervalSinceReferenceDate
        if phase == .field {
            drawPlain(&ctx)
            return
        }
        // a refused sign-in: the glass rises halfway and drains back, the key glows
        let ft = failStart.map { now.timeIntervalSince($0) } ?? -1

        // fn, rd, tb: the flange, rod and thumb slide out of a point
        let p = { (delay: Double, dur: Double) in pouring ? M.progress(t, delay: delay, duration: dur, Self.soft) : 0 }
        ctx.fill(SVGPath.mix(LockShapes.point, LockShapes.flange, p(1.35, 0.5)).path(), with: .color(.deep))
        ctx.fill(SVGPath.mix(LockShapes.point, LockShapes.rod, p(1.43, 0.5)).path(), with: .color(.deep))
        ctx.fill(SVGPath.mix(LockShapes.point, LockShapes.thumb, p(1.47, 0.5)).path(), with: .color(.deep))

        // bd: the body turns glass, then becomes the barrel
        let bodyGlass = pouring && t >= 1.2
        ctx.fill(SVGPath.mix(LockShapes.body, LockShapes.barrel, p(1.35, 0.5)).path(), with: .color(bodyGlass ? .glassC : Ink.muted))

        // glassin: the two facets and the rising glass, clipped to the body
        if !(pouring && t >= 1.35) {
            var inner = ctx
            inner.clip(to: LockShapes.clip.path())
            let facets = pouring ? 1 - M.progress(t, delay: 0.7, duration: 0.4) : 1
            inner.opacity = facets
            inner.fill(Path(CGRect(x: 10.04, y: 17, width: 2.8, height: 15)), with: .color(Color(hex: 0x6F7B78)))
            inner.fill(Path(CGRect(x: 12.84, y: 17, width: 7, height: 15)), with: .color(Color(hex: 0x414B48)))
            inner.opacity = 1
            var rise = 0.0
            if pouring { rise = -13 * M.progress(t, delay: 0.45, duration: 0.75, CubicBezier(0.65, 0, 0.35, 1)) }
            if ft >= 0 {
                let local = M.clamp01((ft - 0.4) / 1.6)
                rise = M.keyframes(local, [(0, 0), (0.4, -6), (0.55, -6), (1, 0)], CubicBezier(0.4, 0, 0.2, 1))
            }
            let drift = -7 * (abs.truncatingRemainder(dividingBy: 1.1) / 1.1)
            let wave = pouring ? SVGPath.mix(LockShapes.wave, LockShapes.calm, M.progress(t, delay: 1.15, duration: 0.45, .easeOut)) : LockShapes.wave
            inner.fill(wave.path(offset: CGPoint(x: drift, y: rise)), with: .color(.glassC))
        }

        // sd, st: the barrel's dark side and lit top come in last
        let sides = pouring ? M.progress(t, delay: 1.85, duration: 0.25) : 0
        if sides > 0 {
            ctx.fill(Path(CGRect(x: 13, y: 10, width: 3, height: 20.6)), with: .color(Color.deep.opacity(sides)))
            ctx.fill(Path(CGRect(x: 8, y: 10, width: 5, height: 1)), with: .color(Ink.glass3.opacity(sides)))
        }

        // nd: the needle and hub grow out of the barrel's top
        ctx.fill(SVGPath.mix(LockShapes.needlePoint, LockShapes.needle, p(1.4, 0.5)).path(), with: .color(.deep))

        // sh > spin > shp: the shackle lifts, then flows up into the microphone's cup
        var lift = 0.0
        if pouring {
            if t < 1.35 {
                lift = M.progress(t, delay: 1.05, duration: 0.35, CubicBezier(0.3, 1.5, 0.5, 1))
            } else {
                lift = 1 - M.progress(t, delay: 1.35, duration: 0.5, Self.soft)
            }
        }
        var twitch = 0.0
        if busy && !pouring {
            let u = abs.truncatingRemainder(dividingBy: 0.9) / 0.9
            let steps: [(Double, Double)] = [(0, 0), (0.18, -0.9), (0.31, 0), (0.52, -0.5), (0.64, -1.1), (0.77, 0), (0.9, -0.4)]
            twitch = steps.last { u >= $0.0 }?.1 ?? 0
        }
        let cupP = p(1.35, 0.6)
        var sh = ctx
        // translateY(-3) rotate(18deg) about (12, 19)
        sh.translateBy(x: 12, y: 19 + (-3 * lift) + twitch)
        sh.rotate(by: .degrees(18 * lift))
        sh.translateBy(x: -12, y: -19)
        // spin: rotate(180deg) about (12, -23)
        sh.translateBy(x: 12, y: -23)
        sh.rotate(by: .degrees(180 * cupP))
        sh.translateBy(x: -12, y: 23)
        sh.fill(SVGPath.mix(LockShapes.shackle, LockShapes.cup, cupP).path(), with: .color(mix(Ink.muted, .deep, cupP)))

        // ky: the keyhole turns glass, then goes
        var keyColor = Ink.paper
        if hint { keyColor = .glassC }
        if pouring { keyColor = mix(Ink.paper, .glassC, M.progress(t, delay: 0.3, duration: 0.25)) }
        if ft >= 0 {
            let local = M.clamp01((ft - 0.3) / 1.6)
            keyColor = mix(Ink.paper, .glassC, M.keyframes(local, [(0, 0), (0.25, 1), (0.6, 1), (1, 0)], .ease))
        }
        let keyOpacity = pouring ? 1 - M.progress(t, delay: 1.35, duration: 0.2) : 1
        ctx.fill(LockShapes.key.path(), with: .color(keyColor.opacity(keyOpacity)))
    }

    private func drawPlain(_ ctx: inout GraphicsContext) {
        ctx.fill(SVGPath("M11 8.5 L11 3 L12 0 L12 8.5Z").path(), with: .color(.deep))
        ctx.fill(Path(CGRect(x: 8, y: 10, width: 8, height: 20.6)), with: .color(.glassC))
        ctx.fill(Path(CGRect(x: 13, y: 10, width: 3, height: 20.6)), with: .color(.deep))
        ctx.fill(Path(CGRect(x: 8, y: 10, width: 5, height: 1)), with: .color(.lit))
        ctx.fill(SVGPath("M10 8 L14 8 L15 10.5 L9 10.5Z").path(), with: .color(.deep))
        ctx.fill(SVGPath("M5 30 L19 30 L19 32 L5 32Z").path(), with: .color(.deep))
        ctx.fill(SVGPath("M11 31.6 L13 31.6 L13 36.4 L11 36.4Z").path(), with: .color(.deep))
        ctx.fill(SVGPath("M8 36 L16 36 L16 38 L8 38Z").path(), with: .color(.deep))
    }
}

// MARK: - The hint «Dampf» (implace.css .im-vh)

/// A straight word centred on its button: the letters drift up out of a haze one after another
/// and settle, the last keeps a blinking glass caret; leaving sinks them back, last letter first.
struct VaporHint: View {
    var word: String
    var on: Bool
    var reduceMotion: Bool

    @State private var shownAt: Date?

    var body: some View {
        let chars = Array(word)
        let n = chars.count
        HStack(spacing: 0) {
            ForEach(Array(chars.enumerated()), id: \.offset) { i, ch in
                let delayIn = 0.069 + Double(i) * 0.069
                let delayOut = Double(n - 1 - i) * 0.023
                Text(ch == " " ? "\u{00A0}" : String(ch))
                    .font(Typeface.text(13))
                    .foregroundStyle(Ink.muted)
                    .overlay(alignment: .topTrailing) {
                        if i == n - 1 && on && !reduceMotion {
                            HintCaret(start: (shownAt ?? Date()).addingTimeInterval(0.805 + Double(i) * 0.069))
                                .offset(x: 2, y: 13 * 0.25 * 1.4 / 1.4)
                        }
                    }
                    // opacity 575 ms, blur 736 ms, rise 805 ms cubic-bezier(0.16, 0.8, 0.3, 1) when shown
                    .opacity(on ? 1 : 0)
                    .animation(on ? .easeOut(duration: reduceMotion ? 0.172 : 0.575).delay(reduceMotion ? 0 : delayIn)
                               : .easeIn(duration: reduceMotion ? 0.172 : 0.23).delay(reduceMotion ? 0 : delayOut), value: on)
                    .blur(radius: on || reduceMotion ? 0 : 2)
                    .animation(on ? .easeOut(duration: 0.736).delay(delayIn) : .easeIn(duration: 0.23).delay(delayOut), value: on)
                    .offset(x: on || reduceMotion ? 0 : (i % 2 == 1 ? -2 : 2), y: on || reduceMotion ? 0 : 9)
                    .animation(on ? CubicBezier(0.16, 0.8, 0.3, 1).animation(0.805, delay: delayIn) : .easeIn(duration: 0.299).delay(delayOut), value: on)
            }
        }
        .fixedSize()
        .allowsHitTesting(false)
        .accessibilityHidden(true)
        .onChange(of: on) { _, new in if new { shownAt = Date() } }
    }
}

/// The 1-pt glass caret after the hint's last letter, blinking every 1.219 s.
private struct HintCaret: View {
    var start: Date
    var body: some View {
        TimelineView(.periodic(from: start, by: 0.6095)) { tl in
            let visible = tl.date >= start && Int(tl.date.timeIntervalSince(start) / 0.6095) % 2 == 0
            Rectangle().fill(Ink.glass).frame(width: 1, height: 13 * 0.85)
                .opacity(visible ? 1 : 0)
        }
    }
}
