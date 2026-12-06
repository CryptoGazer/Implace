//
//  DateWheel.swift
//  Implace
//
//  Step 2 (design: DateWheel), ported from implace.js line by line: years on a ball seen through a
//  fisheye (17 rows, rowTheta), dragged, flung or tapped; the chosen year moves to the centre and
//  the others fall off the ball as the months open round it like a clock; a month sends the days
//  flying from the ring into a table of numbers. A date read from the booklet spins to by itself.
//

import SwiftUI

private let ROWS = 17
private let HALF = Double(ROWS - 1) / 2
private let DELTA = 13 * Double.pi / 180
private let F = 40.0
private let DRAG_PX = 26.0

private func rowTheta(_ sDist: Double) -> Double { DELTA * (sDist + 0.9 * tanh(1.25 * sDist)) }
private func daysIn(_ y: Int, _ m: Int) -> Int {
    var c = DateComponents()
    c.year = y; c.month = m; c.day = 1
    let cal = Calendar(identifier: .gregorian)
    return cal.range(of: .day, in: .month, for: cal.date(from: c)!)!.count
}

/// The wheel's running state (the web keeps it in `st.current`), stepped once per frame.
final class WheelEngine {
    var pos: Double
    var vel = 0.0
    var drag: (y0: Double, pos0: Double, lastY: Double, lastT: Double, moved: Double, vy: Double)?
    var spin: (from: Double, to: Double, t0: Double, dur: Double)?
    var pM = 0.0, pD = 0.0, tM = 0.0, tD = 0.0
    var last = 0.0
    var wheelT = 0.0

    init(pos: Double) { self.pos = pos }

    func tick(_ now: Double, minY: Int, maxY: Int, rm: Bool) {
        let dt = last > 0 ? min(0.05, now - last) : 0.016
        last = now
        if let s = spin {
            let p = s.dur > 0 ? Motion.clamp01((now - s.t0) / s.dur) : 1
            pos = Motion.lerp(s.from, s.to, Motion.easeInOutCubic(p))
            vel = 0
            if p >= 1 { spin = nil }
        } else if drag != nil {
        } else if abs(vel) > 0.5 {
            pos += vel * dt
            vel *= exp(-dt * 3.2)
            if pos < Double(minY) - 0.45 || pos > Double(maxY) + 0.45 {
                pos = min(max(pos, Double(minY) - 0.45), Double(maxY) + 0.45)
                vel = 0
            }
        } else if now - wheelT > 0.14 {
            vel = 0
            let goal = Double(min(max(Int(pos.rounded()), minY), maxY))
            let d = goal - pos
            if abs(d) > 15e-4 { pos += d * (rm ? 1 : 1 - exp(-dt * 14)) } else { pos = goal }
        }
        let k = rm ? 60.0 : 1
        if pM != tM {
            pM = tM > pM ? min(tM, pM + dt * k / 0.9) : max(tM, pM - dt * k / 0.75)
        }
        if pD != tD && pM >= 1 - 1e-6 {
            pD = tD > pD ? min(tD, pD + dt * k / 0.85) : max(tD, pD - dt * k / 0.6)
        } else if pD != tD && tD == 0 {
            pD = max(0, pD - dt * k / 0.6)
        }
    }

    func spinTo(_ y: Double, minY: Int, maxY: Int, dur: Double?, rm: Bool) {
        let goal = Double(min(max(Int(y.rounded()), minY), maxY))
        if rm {
            spin = nil
            pos = goal
        } else {
            let d = dur ?? min(max(0.18 + 0.018 * abs(goal - pos), 0.22), 1.4)
            spin = (pos, goal, Date.timeIntervalSinceReferenceDate, d)
        }
        vel = 0
    }
}

struct DateWheelView: View {
    var lang: Lang
    var today: String
    var target: BirthDate?
    var minYear: Int
    var maxYear: Int
    var goBack: (WheelPhase, Int)?
    var reduceMotion: Bool
    var onChange: (BirthDate) -> Void
    var onPhase: (WheelPhase) -> Void

    var size: CGFloat = 400

    @State private var engine = WheelEngine(pos: 1958)
    @State private var phase: WheelPhase = .year
    @State private var year: Int?
    @State private var month: Int?
    @State private var day: Int?
    @State private var hoverM: Int?
    @State private var started = false

    private var nowY: Int { Int(today.prefix(4)) ?? 2026 }
    private var nowM: Int { Int(today.dropFirst(5).prefix(2)) ?? 12 }
    private var nowD: Int { Int(today.dropFirst(8).prefix(2)) ?? 6 }
    private func isFuture(_ y: Int, _ m: Int, _ d: Int) -> Bool { y > nowY || (y == nowY && (m > nowM || (m == nowM && d > nowD))) }
    private func monthOff(_ y: Int, _ m: Int) -> Bool { y > nowY || (y == nowY && m > nowM) }

    /// The width of a "0" in the wheel's face (Jost 600, 40 pt), as the web measures it.
    private static let natW: Double = {
        let font = UIFont(name: "JostRoman-SemiBold", size: 40) ?? .systemFont(ofSize: 40, weight: .semibold)
        return Double(("0" as NSString).size(withAttributes: [.font: font]).width)
    }()

    var body: some View {
        TimelineView(.animation) { tl in
            let now = tl.date.timeIntervalSinceReferenceDate
            let _ = engine.tick(now, minY: minYear, maxY: maxYear, rm: reduceMotion)
            ZStack(alignment: .topLeading) {
                yearGlyphs
                centreButton
                monthRing
                head
                dayTable
            }
            .frame(width: size, height: size, alignment: .topLeading)
        }
        .frame(width: size, height: size)
        .onAppear(perform: start)
        .onChange(of: goBack?.1) { _, _ in
            guard let to = goBack?.0 else { return }
            if to == .year { backToYear() } else if phase == .day { backToMonth() }
        }
    }

    // MARK: Years: the ball

    private var yearGlyphs: some View {
        let R = Double(size) * 0.4
        let c0 = Double(size) / 2
        let eM = Motion.easeInOutCubic(engine.pM)
        let pos = engine.pos, pM = engine.pM, pD = engine.pD
        let base = Int(pos.rounded())
        return ZStack(alignment: .topLeading) {
            ForEach(0..<ROWS, id: \.self) { r in
                let y = base + (r - Int(HALF))
                let sDist = Double(y) - pos
                let inRange = y >= minYear && y <= maxYear
                let isSel = year == y && pM > 0
                let lens = exp(-3 * sDist * sDist)
                let th = rowTheta(sDist) + (isSel ? 0 : (sDist >= 0 ? 1 : -1) * eM * 1.4)
                let at = min(abs(th), Double.pi / 2)
                let cth = cos(at)
                let sech = 1 / cosh(1.25 * sDist)
                let pitch = R * DELTA * (1 + 1.125 * sech * sech) * cth
                let rowFont = pitch * 0.92
                let chord = 2 * R * cth
                let spacing0 = chord * 0.235 * (1 + 0.16 * lens)
                let gw = min(spacing0 * 0.92, rowFont / F * Self.natW * 2.1)
                let geo = rowGeometry(sel: isSel, eM: eM, pD: pD, sx: gw / Self.natW, sy: rowFont / F, spacing: spacing0,
                                      yRow: R * sin((th < 0 ? -1 : 1) * at), bow: 0.065 * R * pow(sin(at), 2),
                                      op: rowOpacity(inRange: inRange, th: th, lens: lens, cth: cth, sel: isSel, eM: eM))
                let str = Array(String(y))
                ForEach(0..<4, id: \.self) { j in
                    if geo.op >= 0.01, j < str.count {
                        let u = (Double(j) - 1.5) / 1.5
                        let sg = geo.yRow < 0 ? 1.0 : -1.0
                        let dy = sg * geo.bow * u * u
                        let rot = atan(sg * 2 * geo.bow * u / (1.5 * geo.spacing)) * 180 / Double.pi
                        Text(String(str[j]))
                            .font(Typeface.display(40, .semibold))
                            .monospacedDigit()
                            .foregroundStyle(Ink.ink)
                            .fixedSize()
                            .scaleEffect(x: geo.sx, y: geo.sy)
                            .rotationEffect(.degrees(rot))
                            .position(x: c0 + (Double(j) - 1.5) * geo.spacing, y: c0 + geo.yRow + dy)
                            .opacity(geo.op)
                    }
                }
            }
        }
        .frame(width: size, height: size)
        .contentShape(Rectangle())
        .gesture(yearDrag, including: phase == .year && engine.pM < 0.02 ? .all : .none)
        .accessibilityElement()
        .accessibilityLabel(Tr(lang: lang).d("year"))
        .accessibilityValue(String(Int(engine.pos.rounded())))
        .accessibilityIdentifier("wheelYears")
        .accessibilityAdjustableAction { dir in
            engine.spinTo((engine.spin?.to ?? engine.pos.rounded()) + (dir == .increment ? -1 : 1), minY: minYear, maxY: maxYear, dur: 0.22, rm: reduceMotion)
        }
    }

    private struct RowGeo { var sx, sy, spacing, yRow, bow, op: Double }

    private func rowOpacity(inRange: Bool, th: Double, lens: Double, cth: Double, sel: Bool, eM: Double) -> Double {
        var op = inRange ? 1 - Motion.smoothstep(1, 1.5, abs(th)) : 0
        op *= 0.35 + 0.65 * max(lens, cth * cth * cth)
        if !sel { op *= (1 - eM) * (1 - eM) }
        return op
    }

    private func rowGeometry(sel: Bool, eM: Double, pD: Double, sx: Double, sy: Double, spacing: Double, yRow: Double, bow: Double, op: Double) -> RowGeo {
        guard sel else { return RowGeo(sx: sx, sy: sy, spacing: spacing, yRow: yRow, bow: bow, op: op) }
        let k = 60 / F
        return RowGeo(
            sx: Motion.lerp(sx, k, eM), sy: Motion.lerp(sy, k, eM),
            spacing: Motion.lerp(spacing, Self.natW * k * 1.02, eM),
            yRow: Motion.lerp(yRow, 0, eM), bow: Motion.lerp(bow, 0, eM),
            op: Motion.lerp(op, 1, eM) * (1 - Motion.smoothstep(0, 0.35, pD)))
    }

    private var yearDrag: some Gesture {
        DragGesture(minimumDistance: 0, coordinateSpace: .local)
            .onChanged { v in
                let now = Date.timeIntervalSinceReferenceDate
                if engine.drag == nil {
                    engine.spin = nil
                    engine.vel = 0
                    engine.drag = (v.startLocation.y, engine.pos, v.startLocation.y, now, 0, 0)
                }
                guard var d = engine.drag else { return }
                let dy = v.location.y - d.y0
                engine.pos = min(max(d.pos0 - dy / DRAG_PX, Double(minYear) - 0.45), Double(maxYear) + 0.45)
                let dts = now - d.lastT
                if dts > 0 { d.vy = d.vy * 0.6 + (-(v.location.y - d.lastY) / DRAG_PX / dts) * 0.4 }
                d.lastY = v.location.y
                d.lastT = now
                d.moved = max(d.moved, abs(dy))
                engine.drag = d
            }
            .onEnded { v in
                guard let d = engine.drag else { return }
                engine.drag = nil
                if d.moved < 5 {
                    // a tap: the year whose row is nearest to the finger
                    let rel = v.location.y - Double(size) / 2
                    let R = Double(size) * 0.4
                    let base = Int(engine.pos.rounded())
                    var best = base
                    var bestD = Double.infinity
                    for k in -Int(HALF)...Int(HALF) {
                        let y = base + k
                        guard y >= minYear, y <= maxYear else { continue }
                        let th = rowTheta(Double(y) - engine.pos)
                        if abs(th) > 1.45 { continue }
                        let dd = abs(R * sin(th) - rel)
                        if dd < bestD { bestD = dd; best = y }
                    }
                    if best == base && abs(engine.pos - Double(base)) < 0.35 { selectYear(base) } else {
                        engine.spinTo(Double(best), minY: minYear, maxY: maxYear, dur: nil, rm: reduceMotion)
                    }
                } else {
                    engine.vel = reduceMotion ? 0 : min(max(d.vy, -45), 45)
                    if abs(engine.vel) < 1.2 { engine.vel = 0 }
                }
            }
    }

    // MARK: Months: the clock ring

    private var centreButton: some View {
        Button(action: backToYear) { Color.clear.frame(width: 200, height: 84).contentShape(Rectangle()) }
            .buttonStyle(.plain)
            .position(x: size / 2, y: size / 2)
            .allowsHitTesting(phase == .month)
            .accessibilityHidden(phase != .month)
            .accessibilityLabel(Tr(lang: lang).d("backYear"))
    }

    private var monthRing: some View {
        let R = Double(size) * 0.4
        let Rr = R * 0.97
        let c0 = Double(size) / 2
        let eM = Motion.easeInOutCubic(engine.pM)
        let eD = Motion.easeInOutCubic(engine.pD)
        let open = sin(eM * Double.pi / 2)
        let names = Strings.shared.monthNames(lang)
        return ZStack(alignment: .topLeading) {
            ForEach(1...12, id: \.self) { m in
                let a = Double(m) * Double.pi / 6
                let upper = cos(a) > 0
                let op = Motion.smoothstep(upper ? 0.3 : 0.08, upper ? 1 : 0.8, eM) * (1 - eD) * (1 - eD)
                let spread = 1 + 0.22 * eD
                let x = c0 + Rr * sin(a) * spread
                let y = c0 - Rr * cos(a) * open * spread
                let sc = 1 - 0.25 * eD
                let off = year.map { monthOff($0, m) } ?? false
                let named = hoverM == m && !off
                if op >= 0.01 {
                    Button { selectMonth(m) } label: {
                        ZStack {
                            Text("\(m)")
                                .font(Typeface.display(30, .semibold)).monospacedDigit()
                                .foregroundStyle(off ? Ink.disabled : (month == m ? Ink.glassInk : Ink.soft))
                                .opacity(named ? 0 : 1).scaleEffect(named ? 0.7 : 1)
                            Text(names[m - 1])
                                .font(Typeface.display(20, .bold)).foregroundStyle(Ink.ink)
                                .fixedSize()
                                .opacity(named ? 1 : 0).scaleEffect(named ? 1 : 0.85)
                        }
                        .animation(.easeInOut(duration: 0.18), value: named)
                        .frame(minWidth: 56, minHeight: 56)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .disabled(off)
                    .scaleEffect(x: sc, y: sc * (0.25 + 0.75 * open))
                    .position(x: x, y: y)
                    .opacity(op)
                    .allowsHitTesting(phase == .month)
                    .accessibilityLabel(names[m - 1])
                    .accessibilityIdentifier("month.\(m)")
                }
            }
        }
        .frame(width: size, height: size)
    }

    // MARK: Days: from the ring into a table

    private var head: some View {
        let eD = Motion.easeInOutCubic(engine.pD)
        let names = Strings.shared.monthNames(lang)
        return HStack(spacing: 26 * 0.3) {
            Button(month.map { names[$0 - 1] } ?? "", action: backToMonth)
            Button(year.map(String.init) ?? "", action: backToYear)
        }
        .buttonStyle(HeadButtonStyle())
        .font(Typeface.heading)
        .frame(width: size)
        .offset(y: size * 0.07 + (1 - eD) * 10)
        .opacity(eD)
        .allowsHitTesting(phase == .day)
    }

    private var dayTable: some View {
        let R = Double(size) * 0.4
        let Rr = R * 0.97
        let c0 = Double(size) / 2
        let n2 = year.flatMap { y in month.map { daysIn(y, $0) } } ?? 0
        let cw = Double(size) * 0.118
        let ch = Double(size) * 0.104
        let gx = c0 - 3 * cw
        let gy = c0 - Double(size) * 0.16
        let pD = engine.pD
        return ZStack(alignment: .topLeading) {
            if n2 > 0 && pD > 1e-3, let y = year, let m = month {
                ForEach(1...n2, id: \.self) { d in
                    let a = Double(d - 1) / Double(n2) * Double.pi * 2
                    let local = Motion.clamp01((pD - 0.35 * Double(d - 1) / Double(n2)) / 0.65)
                    let e = Motion.easeOutCubic(local)
                    let x = Motion.lerp(c0 + Rr * sin(a), gx + Double((d - 1) % 7) * cw, e)
                    let yy = Motion.lerp(c0 - Rr * cos(a), gy + Double((d - 1) / 7) * ch, e)
                    let off = isFuture(y, m, d)
                    if e >= 0.01 {
                        Button { selectDay(d) } label: {
                            Text("\(d)")
                                .font(Typeface.display(22, day == d ? .bold : .medium)).monospacedDigit()
                                .foregroundStyle(off ? Ink.disabled : (day == d ? Ink.paper : Ink.ink))
                                .frame(width: 44, height: 40)
                                .background(day == d ? Ink.glassInk : .clear)
                                .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .disabled(off)
                        .animation(.easeOut(duration: 0.15), value: day)
                        .scaleEffect(0.6 + 0.4 * e)
                        .position(x: x, y: yy)
                        .opacity(e)
                        .allowsHitTesting(phase == .day)
                        .accessibilityIdentifier("day.\(d)")
                    }
                }
            }
        }
        .frame(width: size, height: size)
    }

    // MARK: Phases

    private func setPhase(_ p: WheelPhase) {
        phase = p
        onPhase(p)
    }

    private func selectYear(_ y: Int) {
        guard y >= minYear, y <= maxYear else { return }
        engine.spin = nil
        engine.vel = 0
        engine.pos = Double(y)
        year = y
        engine.tM = 1
        engine.tD = 0
        setPhase(.month)
    }

    private func selectMonth(_ m: Int) {
        guard let y = year, !monthOff(y, m) else { return }
        month = m
        hoverM = nil
        engine.tD = 1
        setPhase(.day)
    }

    private func selectDay(_ d: Int) {
        guard let y = year, let m = month, !isFuture(y, m, d) else { return }
        day = d
        onChange(BirthDate(year: y, month: m, day: d))
    }

    private func backToYear() {
        engine.tD = 0
        engine.tM = 0
        day = nil
        setPhase(.year)
    }

    private func backToMonth() {
        engine.tD = 0
        day = nil
        setPhase(.month)
    }

    /// The ball rests on 1958 (or the nearest year in range); a booklet's date spins to by itself.
    private func start() {
        guard !started else { return }
        started = true
        engine.pos = Double(min(max(1958, minYear), maxYear))
        guard let target else { return }
        let fast = reduceMotion
        let ty = min(max(target.year, minYear), maxYear)
        var ms = 0.0
        let at = { (s: Double, fn: @escaping () -> Void) in DispatchQueue.main.asyncAfter(deadline: .now() + s, execute: fn) }
        let spinDur = min(max(0.18 + 0.018 * abs(Double(ty) - engine.pos), 0.22), 1.4)
        at(ms) {
            engine.spinTo(Double(ty), minY: minYear, maxY: maxYear,
                          dur: fast ? 0 : min(max(0.32 + 0.022 * abs(Double(ty) - engine.pos), 0.5), 1.6), rm: fast)
        }
        ms += fast ? 0.04 : max(spinDur, 0.5) + 0.6
        at(ms) { selectYear(ty) }
        ms += fast ? 0.04 : 1.05
        at(ms) { hoverM = target.month }
        ms += fast ? 0.04 : 0.52
        at(ms) { selectMonth(target.month) }
        ms += fast ? 0.04 : 1.0
        at(ms) { selectDay(target.day) }
    }
}

private struct HeadButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .foregroundStyle(configuration.isPressed ? Ink.glassInk : Ink.ink)
            .padding(.vertical, 2).padding(.horizontal, 4)
    }
}
