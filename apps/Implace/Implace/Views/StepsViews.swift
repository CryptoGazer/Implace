//
//  StepsViews.swift
//  Implace
//
//  Step 2 (the birth date: years → months → days, design: DateWheel), step c (the booklet and the
//  question disagree: the pharmacist decides) and step 4 (follow-up questions, design: Clarify).
//

import SwiftUI

// MARK: - Step 2

struct BirthStep: View {
    @Bindable var model: CounterModel
    var reduceMotion: Bool
    @State private var typing = false
    @State private var typed = ""
    @FocusState private var typedFocus: Bool
    private var t: Tr { model.tr }

    var body: some View {
        VStack(spacing: Space.s6) {
            DateWheelView(
                lang: model.lang, today: model.asOf, target: model.target, minYear: model.wheelMin, maxYear: model.wheelMax,
                goBack: model.wheelBack.map { ($0.to, $0.key) }, reduceMotion: reduceMotion,
                onChange: { model.onBirth($0) }, onPhase: { model.wheelPhase = $0 })

            if model.wheelPhase != .year {
                HStack(spacing: Space.s6) {
                    if model.wheelPhase == .day {
                        Button("‹ \(t("counter.wheel.month"))") { model.stepBack(.month) }.buttonStyle(TextButtonStyle(color: Ink.muted))
                    }
                    Button("‹ \(t("counter.wheel.year"))") { model.stepBack(.year) }.buttonStyle(TextButtonStyle(color: Ink.muted))
                }
            }

            if let pending = model.pendingBirth, let asked = model.askedAge, abs(Present.ageOn(pending.iso, model.asOf) - asked) > 1 {
                // The booklet and the question disagree: the pharmacist decides, nothing is taken silently.
                VStack(spacing: Space.s3) {
                    Text(t("counter.ageConflict", ["date": Present.swissDate(pending.iso), "age": Present.ageOn(pending.iso, model.asOf), "asked": asked]))
                        .font(Typeface.bodySm).foregroundStyle(Ink.soft).multilineTextAlignment(.center)
                    HStack(spacing: Space.s3) {
                        Button(t("counter.useBooklet", ["date": Present.swissDate(pending.iso)])) { Task { await model.confirmBirth(pending, decided: true) } }
                            .buttonStyle(TileStyle()).accessibilityIdentifier("useBooklet")
                        Button(t("counter.useQuestion", ["asked": asked])) { model.chooseAskedAge() }
                            .buttonStyle(TileStyle()).accessibilityIdentifier("useQuestion")
                    }
                }
                .frame(maxWidth: Space.field)
            } else if let pending = model.pendingBirth {
                VStack(spacing: Space.s3) {
                    Text(model.target != nil
                        ? t("counter.birthFromBooklet", ["date": Present.swissDate(pending.iso)])
                        : t("counter.birthPicked", ["date": Present.swissDate(pending.iso)]))
                        .font(Typeface.bodySm).foregroundStyle(Ink.soft)
                        .accessibilityIdentifier("birthPicked")
                    Button(t("counter.confirm")) { Task { await model.confirmBirth(pending) } }
                        .buttonStyle(TileStyle(primary: true))
                        .accessibilityIdentifier("confirmBirth")
                }
            }

            // Typing the date is quicker for a known one (and what the UI tests use).
            if typing {
                HStack(spacing: Space.s3) {
                    TextField("TT.MM.JJJJ", text: $typed)
                        .font(Typeface.display(22, .medium))
                        .keyboardType(.numbersAndPunctuation)
                        .focused($typedFocus)
                        .frame(width: 180)
                        .padding(.horizontal, Space.s4).padding(.vertical, Space.s3)
                        .glass()
                        .onSubmit(takeTyped)
                        .accessibilityIdentifier("birthTyped")
                    Button(t("counter.confirm"), action: takeTyped).buttonStyle(TileStyle())
                        .accessibilityIdentifier("birthTypedOk")
                }
            } else if model.pendingBirth == nil {
                Button(Native.text("typeDate", model.lang)) {
                    typing = true
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { typedFocus = true }
                }
                .buttonStyle(TextButtonStyle(color: Ink.muted))
                .accessibilityIdentifier("typeDate")
            }
        }
    }

    /// "14.06.1958", "14.6.58" or "1958-06-14": a valid date not after today.
    private func takeTyped() {
        let s = typed.trimmingCharacters(in: .whitespaces)
        var parts: [Int]
        if s.contains("-") {
            parts = s.split(separator: "-").compactMap { Int($0) }
            if parts.count == 3 { parts = [parts[2], parts[1], parts[0]] }
        } else {
            parts = s.split(whereSeparator: { $0 == "." || $0 == "/" || $0 == " " }).compactMap { Int($0) }
        }
        guard parts.count == 3 else { return }
        var year = parts[2]
        let thisYear = Int(model.asOf.prefix(4)) ?? 2026
        if year < 100 { year += year + 2000 > thisYear ? 1900 : 2000 }
        let date = BirthDate(year: year, month: parts[1], day: parts[0])
        var c = DateComponents()
        c.year = date.year; c.month = date.month; c.day = date.day
        guard let real = Calendar(identifier: .gregorian).date(from: c),
              Calendar(identifier: .gregorian).component(.day, from: real) == date.day,
              date.iso <= model.asOf, year >= thisYear - 120 else { return }
        typing = false
        typed = ""
        model.wheelPhase = .day
        model.onBirth(date)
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

    @State private var phase: WheelPhase = .year
    @State private var year: Int?
    @State private var month = 1
    @State private var day: Int?
    @State private var spun = false

    private var t: Tr { Tr(lang: lang) }
    private let size: CGFloat = 420

    var body: some View {
        VStack(spacing: Space.s4) {
            Text(phase == .year ? t.d("year") : phase == .month ? t.d("month") : t.d("day"))
                .font(Typeface.uiLabel).foregroundStyle(Ink.muted)
            ZStack {
                switch phase {
                case .year: years
                case .month: months
                case .day: days
                }
            }
            .frame(width: size, height: size)
            .animation(.easeInOut(duration: 0.3), value: phase)
        }
        .onAppear(perform: spinToTarget)
        .onChange(of: goBack?.1) { _, _ in
            guard let to = goBack?.0 else { return }
            day = nil
            setPhase(to)
        }
    }

    private func setPhase(_ p: WheelPhase) {
        phase = p
        onPhase(p)
    }

    /// A date read from the booklet: the wheel spins to it by itself.
    private func spinToTarget() {
        guard let target, !spun else {
            if year == nil { year = min(max(1958, minYear), maxYear) }
            return
        }
        spun = true
        year = min(max(1958, minYear), maxYear)
        let pause = reduceMotion ? 0.05 : 0.55
        DispatchQueue.main.asyncAfter(deadline: .now() + pause) {
            withAnimation(.easeInOut(duration: reduceMotion ? 0 : 0.8)) { year = target.year }
            DispatchQueue.main.asyncAfter(deadline: .now() + pause * 2) {
                month = target.month
                setPhase(.month)
                DispatchQueue.main.asyncAfter(deadline: .now() + pause) {
                    day = target.day
                    setPhase(.day)
                    onChange(BirthDate(year: target.year, month: target.month, day: target.day))
                }
            }
        }
    }

    // Years: a column through a fisheye, the middle one large.
    private var years: some View {
        GeometryReader { geo in
            ScrollView(.vertical, showsIndicators: false) {
                LazyVStack(spacing: 0) {
                    ForEach((minYear...maxYear).reversed(), id: \.self) { y in
                        Button {
                            withAnimation { year = y }
                            month = month
                            setPhase(.month)
                        } label: {
                            Text(String(y))
                                .font(Typeface.yearCenter)
                                .foregroundStyle(Ink.ink)
                                .frame(width: size, height: 64)
                                .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .visualEffect { content, proxy in
                            let mid = proxy.frame(in: .scrollView).midY
                            let d = abs(mid - geo.size.height / 2) / (geo.size.height / 2)
                            return content.scaleEffect(max(0.38, 1 - d * 0.75)).opacity(max(0.12, 1 - d * 1.05))
                        }
                        .accessibilityIdentifier("year.\(y)")
                    }
                }
                .scrollTargetLayout()
            }
            .contentMargins(.vertical, (geo.size.height - 64) / 2, for: .scrollContent)
            .scrollTargetBehavior(.viewAligned)
            .scrollPosition(id: $year, anchor: .center)
            .overlay {
                Rectangle().fill(Ink.mist.opacity(0.0)).frame(height: 64).allowsHitTesting(false)
                    .overlay(alignment: .top) { Rectangle().fill(Ink.glass.opacity(0.35)).frame(width: 60, height: 2) }
                    .overlay(alignment: .bottom) { Rectangle().fill(Ink.glass.opacity(0.35)).frame(width: 60, height: 2) }
            }
        }
    }

    // Months: a clock ring round the year.
    private var months: some View {
        let names = Strings.shared.monthNames(lang)
        let radius: CGFloat = size / 2 - 46
        return ZStack {
            Text(String(year ?? 1958)).font(Typeface.yearCenter).foregroundStyle(Ink.ink)
            ForEach(1...12, id: \.self) { m in
                let angle = Double(m - 1) / 12 * 2 * .pi - .pi / 2
                Button {
                    month = m
                    day = nil
                    setPhase(.day)
                } label: {
                    Text(String(names[m - 1].prefix(3)))
                        .font(Typeface.display(22, .semibold))
                        .foregroundStyle(m == month && target != nil ? Ink.paper : Ink.ink)
                        .frame(width: 70, height: 56)
                        .background { if m == month && target != nil { Ink.glassInk } else { GlassBackground() } }
                }
                .buttonStyle(.plain)
                .offset(x: cos(angle) * radius, y: sin(angle) * radius)
                .accessibilityIdentifier("month.\(m)")
            }
        }
    }

    // Days: the month's table of numbers; days after today are inactive.
    private var days: some View {
        let y = year ?? 1958
        var c = DateComponents()
        c.year = y; c.month = month; c.day = 1
        let cal = Calendar(identifier: .gregorian)
        let first = cal.date(from: c)!
        let count = cal.range(of: .day, in: .month, for: first)!.count
        let names = Strings.shared.monthNames(lang)
        return VStack(spacing: Space.s4) {
            Text("\(names[month - 1]) \(String(y))").font(Typeface.clockMonth).foregroundStyle(Ink.ink)
            LazyVGrid(columns: Array(repeating: GridItem(.fixed(52), spacing: 6), count: 7), spacing: 6) {
                ForEach(1...count, id: \.self) { d in
                    let iso = String(format: "%04d-%02d-%02d", y, month, d)
                    let future = iso > today
                    Button {
                        day = d
                        onChange(BirthDate(year: y, month: month, day: d))
                    } label: {
                        Text("\(d)")
                            .font(Typeface.day)
                            .foregroundStyle(future ? Ink.disabled : (day == d ? Ink.paper : Ink.ink))
                            .frame(width: 52, height: 46)
                            .background { if day == d { Ink.glassInk } else { GlassBackground() } }
                    }
                    .buttonStyle(.plain)
                    .disabled(future)
                    .accessibilityIdentifier("day.\(d)")
                }
            }
        }
    }
}

// MARK: - Step c

struct ChoiceView: View {
    @Bindable var model: CounterModel

    var body: some View {
        VStack(spacing: Space.s6) {
            Text(model.question).font(Typeface.body).foregroundStyle(Ink.soft).multilineTextAlignment(.center)
                .frame(maxWidth: Space.field)
            if let choice = model.choice {
                VStack(spacing: Space.s4) {
                    Text(choice.text).font(Typeface.lead).foregroundStyle(Ink.ink).multilineTextAlignment(.center)
                        .accessibilityIdentifier("choiceText")
                    FlowRow(spacing: Space.s3) {
                        ForEach(Array(choice.options.enumerated()), id: \.element.id) { i, option in
                            Button(option.label) { option.pick() }
                                .buttonStyle(TileStyle())
                                .accessibilityIdentifier("choice.\(i)")
                        }
                    }
                }
                .frame(maxWidth: Space.field)
            }
        }
    }
}

// MARK: - Step 4

/// The question line and borderless tiles; answered questions climb, blur and fade.
struct ClarifyView: View {
    @Bindable var model: CounterModel
    var reduceMotion: Bool
    private var t: Tr { model.tr }

    var body: some View {
        VStack(alignment: .leading, spacing: Space.s6) {
            VStack(alignment: .leading, spacing: Space.s4) {
                let recent = Array(model.history.suffix(4))
                ForEach(Array(recent.enumerated()), id: \.element.id) { i, turn in
                    let age = Double(recent.count - i)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(turn.question).font(Typeface.bodySm).foregroundStyle(Ink.muted)
                        Text(turn.answer).font(Typeface.status).foregroundStyle(Ink.glassInk)
                    }
                    .opacity(max(0.15, 1 - age * 0.22))
                    .blur(radius: reduceMotion ? 0 : max(0, (age - 1) * 0.6))
                    .transition(.move(edge: .bottom).combined(with: .opacity))
                }
            }
            .animation(.easeOut(duration: 0.35), value: model.history)

            if let q = model.currentQuestion {
                VStack(alignment: .leading, spacing: Space.s4) {
                    Text(model.questionText(q.fact))
                        .font(Typeface.question).foregroundStyle(Ink.ink)
                        .fixedSize(horizontal: false, vertical: true)
                        .accessibilityIdentifier("clarifyQuestion")
                        .accessibilityValue(q.fact)
                    HStack(spacing: Space.s3) {
                        tile("yes", t("answer.yes"))
                        tile("no", t("answer.no"))
                        tile("skip", t("counter.dontKnow"))
                    }
                    if let conditions = q.conditions, !conditions.isEmpty {
                        VStack(alignment: .leading, spacing: Space.s2) {
                            Text(t("overview.conditions")).font(Typeface.caption).foregroundStyle(Ink.muted)
                            ScrollView {
                                LazyVGrid(columns: [GridItem(.flexible(), alignment: .topLeading), GridItem(.flexible(), alignment: .topLeading)],
                                          alignment: .leading, spacing: Space.s1) {
                                    ForEach(conditions, id: \.self) { c in
                                        Text("• \(c)").font(Typeface.bodySm).foregroundStyle(Ink.soft)
                                            .frame(maxWidth: .infinity, alignment: .leading)
                                    }
                                }
                            }
                            .frame(maxHeight: 220)
                            if let id = q.citation, let c = model.result?.citations[id] {
                                let src = Present.source(c)
                                Text("\(src.document) · \(t("details.page", ["page": src.page.map(String.init) ?? ""]))")
                                    .font(Typeface.caption).foregroundStyle(Ink.muted)
                            }
                        }
                    }
                }
                .id(q.fact)
                .transition(.asymmetric(insertion: .move(edge: .bottom).combined(with: .opacity), removal: .opacity))
            }
        }
        .frame(maxWidth: Space.field, alignment: .leading)
        .animation(.easeOut(duration: reduceMotion ? 0 : 0.3), value: model.currentQuestion?.fact)
    }

    private func tile(_ id: String, _ label: String) -> some View {
        Button(label) { Task { await model.onAnswer(id) } }
            .buttonStyle(TileStyle())
            .accessibilityIdentifier("answer.\(id)")
    }
}

/// Tiles that wrap onto the next line when they do not fit (choices with long labels).
struct FlowRow: Layout {
    var spacing: CGFloat = 8

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let width = proposal.width ?? 720
        var x: CGFloat = 0, y: CGFloat = 0, row: CGFloat = 0, widest: CGFloat = 0
        for s in subviews {
            let size = s.sizeThatFits(.unspecified)
            if x > 0 && x + size.width > width { x = 0; y += row + spacing; row = 0 }
            x += size.width + spacing
            widest = max(widest, x - spacing)
            row = max(row, size.height)
        }
        return CGSize(width: min(width, widest), height: y + row)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        // Rows centred, as the web's flex-wrap with justify-content: center.
        var rows: [[(LayoutSubview, CGSize)]] = [[]]
        var x: CGFloat = 0
        for s in subviews {
            let size = s.sizeThatFits(.unspecified)
            if x > 0 && x + size.width > bounds.width { rows.append([]); x = 0 }
            rows[rows.count - 1].append((s, size))
            x += size.width + spacing
        }
        var y = bounds.minY
        for row in rows {
            let width = row.reduce(0) { $0 + $1.1.width } + spacing * CGFloat(max(0, row.count - 1))
            var x = bounds.minX + (bounds.width - width) / 2
            let height = row.map(\.1.height).max() ?? 0
            for (s, size) in row {
                s.place(at: CGPoint(x: x, y: y), proposal: ProposedViewSize(size))
                x += size.width + spacing
            }
            y += height + spacing
        }
    }
}
