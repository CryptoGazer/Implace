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
            } else if model.pendingBirth == nil && Config.uiTesting {
                // only for the UI tests: the web has the wheel alone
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

/// Step 4 (design: Clarify): the current question sits at 52 % of a 440-pt area and rises in;
/// answered ones climb above it, 28 apart, and fade and blur with their depth (0.88 / 0.4 / 0).
/// A chosen tile turns glass ink, the others dim, and the answer goes 240 ms later.
struct ClarifyView: View {
    @Bindable var model: CounterModel
    var reduceMotion: Bool
    @State private var chosen: String?
    @Namespace private var stack
    private var t: Tr { model.tr }
    private let height: CGFloat = 440
    private var anchor: CGFloat { (height * 0.52).rounded() }

    var body: some View {
        let past = model.history
        let current = model.currentQuestion
        ZStack(alignment: .topLeading) {
            // the answered questions, newest nearest, climbing above the current one
            VStack(alignment: .leading, spacing: 28) {
                ForEach(Array(past.enumerated()), id: \.element.id) { i, turn in
                    let depth = past.count - i + (current == nil ? 1 : 0) - (current == nil ? 1 : 0)
                    VStack(alignment: .leading, spacing: Space.s1) {
                        Text(turn.question).font(Typeface.body).foregroundStyle(Ink.soft)
                            .fixedSize(horizontal: false, vertical: true)
                        Text(turn.answer).font(Typeface.control).foregroundStyle(Ink.glassInk)
                    }
                    .matchedGeometryEffect(id: turn.question, in: stack, properties: .position, isSource: false)
                    .opacity(depth == 1 ? 0.88 : depth == 2 ? 0.4 : 0)
                    .blur(radius: reduceMotion ? 0 : (depth == 1 ? 0.3 : depth == 2 ? 1.5 : 3))
                    .accessibilityHidden(depth >= 3)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .frame(height: anchor - 28, alignment: .bottom)

            if let q = current {
                VStack(alignment: .leading, spacing: 0) {
                    Text(model.questionText(q.fact))
                        .font(Typeface.question).foregroundStyle(Ink.ink)
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(.bottom, Space.s6)
                        .accessibilityIdentifier("clarifyQuestion")
                        .accessibilityValue(q.fact)
                    FlowLeft(spacing: Space.s3) {
                        tile("yes", t("answer.yes"))
                        tile("no", t("answer.no"))
                        tile("skip", t("counter.dontKnow"))
                    }
                    if let conditions = q.conditions, !conditions.isEmpty {
                        conditionsList(conditions, q.citation).padding(.top, Space.s6)
                    }
                }
                .matchedGeometryEffect(id: model.questionText(q.fact), in: stack, properties: .position)
                .offset(y: anchor)
                .id(q.fact)
                .transition(reduceMotion ? .identity : .asymmetric(
                    insertion: .modifier(active: RiseIn(p: 0), identity: RiseIn(p: 1)),
                    removal: .identity))
            }
        }
        .frame(maxWidth: Space.field, alignment: .topLeading)
        .frame(height: height, alignment: .top)
        .animation(reduceMotion ? nil : CubicBezier(0.2, 0.7, 0.2, 1).animation(0.6), value: past.count)
        .animation(reduceMotion ? nil : CubicBezier(0.2, 0.7, 0.2, 1).animation(0.5), value: current?.fact)
        .onChange(of: current?.fact) { _, _ in chosen = nil }
    }

    private func tile(_ id: String, _ label: String) -> some View {
        Button(label) {
            guard chosen == nil else { return }
            chosen = id
            DispatchQueue.main.asyncAfter(deadline: .now() + (reduceMotion ? 0.06 : 0.24)) {
                Task { await model.onAnswer(id) }
            }
        }
        .buttonStyle(TileStyle(chosen: chosen == id, dim: chosen != nil && chosen != id))
        .accessibilityIdentifier("answer.\(id)")
    }

    private func conditionsList(_ conditions: [String], _ citation: String?) -> some View {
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
            if let id = citation, let c = model.result?.citations[id] {
                let src = Present.source(c)
                Text("\(src.document) · \(t("details.page", ["page": src.page.map(String.init) ?? ""]))")
                    .font(Typeface.caption).foregroundStyle(Ink.muted)
            }
        }
    }
}

/// im-rise .5 s: from 18 pt lower, transparent and blurred 6.
private struct RiseIn: ViewModifier {
    var p: Double
    func body(content: Content) -> some View {
        content.opacity(p).offset(y: (1 - p) * 18).blur(radius: (1 - p) * 6)
    }
}

/// Tiles in a row from the left, wrapping (im-tiles: flex-wrap, gap 12).
struct FlowLeft: Layout {
    var spacing: CGFloat = 12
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
        var x = bounds.minX, y = bounds.minY, row: CGFloat = 0
        for s in subviews {
            let size = s.sizeThatFits(.unspecified)
            if x > bounds.minX && x + size.width > bounds.maxX { x = bounds.minX; y += row + spacing; row = 0 }
            s.place(at: CGPoint(x: x, y: y), proposal: ProposedViewSize(size))
            x += size.width + spacing
            row = max(row, size.height)
        }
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
