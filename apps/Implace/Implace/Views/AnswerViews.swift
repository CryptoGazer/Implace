//
//  AnswerViews.swift
//  Implace
//
//  Step 6 (design: Answer, VisitPlan, VaccineCard, WeitereFragen). The answer scrolls; beside it,
//  level with its summary, the memo's QR, the further question and "Neue Person" stay put. On the
//  11" iPad in landscape the cards sit two per row; in portrait the column is narrower, one per row.
//

import SwiftUI

struct AnswerScreen: View {
    @Bindable var model: CounterModel
    var landscape: Bool
    var fillFrom: Date?
    var reduceMotion: Bool
    @State private var flash: String?
    @Environment(\.openURL) private var openURL
    private var t: Tr { model.tr }

    var body: some View {
        GeometryReader { geo in
            let side: CGFloat = landscape ? 280 : 232
            let gap: CGFloat = landscape ? 40 : 28
            let column = min(Space.answer, geo.size.width - Space.s8 * 2 - side - gap)
            HStack(alignment: .top, spacing: gap) {
                ScrollViewReader { scroller in
                    ScrollView {
                        content(width: column, twoPerRow: column >= 700) { vaccine in
                            withAnimation(.easeInOut(duration: 0.4)) { scroller.scrollTo("card.\(vaccine)", anchor: .center) }
                            flash = vaccine
                            DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) { if flash == vaccine { flash = nil } }
                        }
                        .frame(width: column, alignment: .leading)
                        .padding(.top, 40)
                        .padding(.bottom, 72)
                    }
                    .scrollIndicators(.hidden)
                    .mask(LinearGradient(stops: [.init(color: .clear, location: 0), .init(color: .black, location: 0.03), .init(color: .black, location: 1)],
                                         startPoint: .top, endPoint: .bottom))
                }
                .frame(width: column)
                SidePanel(model: model)
                    .frame(width: side)
                    .padding(.top, 40)
            }
            .padding(.top, 64)
            .padding(.horizontal, Space.s8)
            .frame(width: geo.size.width, alignment: .center)
        }
    }

    @ViewBuilder
    private func content(width: CGFloat, twoPerRow: Bool, goTo: @escaping (String) -> Void) -> some View {
        let p = model.parsed?.parsed
        let others = p?.others ?? []
        let docs = model.docs
        let result = model.result
        VStack(alignment: .leading, spacing: Space.s6) {
            if p?.intent == "out_of_scope" { lead(t("assistant.outOfScope")) }
            // Vaccines outside our codes go to the documents; without an answer from them, say so.
            if !others.isEmpty && (docs?.answer ?? "").isEmpty {
                lead(t("assistant.notInSources", ["list": others.joined(separator: ", ")]))
            }
            if model.nothingToShow { lead(t("assistant.dontKnow")) }
            if model.cantonAnswer == nil,
               (model.parsed?.plan == "unknown" && p?.intent != "out_of_scope")
                || (model.parsed?.plan == "rag" && (docs?.answer ?? "").isEmpty && others.isEmpty) {
                lead(t("assistant.dontKnow"))
            }
            // "Not in the documents, check here": only when it is the whole answer (bug 17).
            if model.cantonAnswer == nil, !(result.map { !$0.vaccines.isEmpty } ?? false), docs?.kind == "unknown",
               let answer = docs?.answer, !answer.isEmpty {
                lead(answer)
            }

            if let canton = model.cantonAnswer {
                VStack(alignment: .leading, spacing: Space.s3) {
                    Text(t("counter.fromCanton")).font(Typeface.uiLabel).foregroundStyle(Ink.muted)
                    Text(canton.answer).font(Typeface.body).foregroundStyle(Ink.ink)
                        .accessibilityIdentifier("cantonAnswer")
                    ForEach(Array((canton.citations ?? []).enumerated()), id: \.offset) { _, c in
                        SourceFigure(source: Present.source(c), lang: model.lang, quoteLang: .en)
                    }
                }
            }

            if let plan = model.plan {
                VisitPlanView(visits: plan, onGo: goTo)
            }

            if let result {
                if !Present.summary(result, model.asOf, open: model.skipped.count, t, withPlan: model.plan != nil).isEmpty {
                    Text(Present.summary(result, model.asOf, open: model.skipped.count, t, withPlan: model.plan != nil))
                        .font(Typeface.lead).foregroundStyle(Ink.ink)
                        .fixedSize(horizontal: false, vertical: true)
                        .accessibilityIdentifier("summary")
                }
                let afterScan = !model.records.isEmpty && (p?.vaccineList ?? []).isEmpty
                let cards = result.vaccines.map { Present.vaccineCard($0, result.citations, model.asOf, t) }
                let shown = afterScan
                    ? cards.sorted { (CardStatus.order.firstIndex(of: $0.status) ?? 9) < (CardStatus.order.firstIndex(of: $1.status) ?? 9) }
                    : cards
                LazyVGrid(columns: twoPerRow ? [GridItem(.flexible(), spacing: Space.s8, alignment: .top), GridItem(.flexible(), alignment: .top)]
                                             : [GridItem(.flexible(), alignment: .top)],
                          alignment: .leading, spacing: Space.s8) {
                    ForEach(Array(shown.enumerated()), id: \.element.id) { i, card in
                        VaccineCardView(intro: i == 0, card: card, lang: model.lang, fillFrom: fillFrom, delay: Double(i) * 0.14,
                                        flash: flash == card.id, reduceMotion: reduceMotion)
                            .id("card.\(card.id)")
                    }
                }
            }

            if model.cantonAnswer == nil, let docs, !docs.answer.isEmpty, docs.kind != "unknown" {
                VStack(alignment: .leading, spacing: Space.s3) {
                    Text(t("counter.fromDocuments")).font(Typeface.uiLabel).foregroundStyle(Ink.muted)
                    Text(docs.answer).font(Typeface.body).foregroundStyle(Ink.ink)
                        .fixedSize(horizontal: false, vertical: true)
                        .accessibilityIdentifier("docsAnswer")
                }
                .padding(.top, Space.s2)
            }

            if !model.records.isEmpty { records }
        }
    }

    private func lead(_ text: String) -> some View {
        Text(text).font(Typeface.lead).foregroundStyle(Ink.ink)
            .fixedSize(horizontal: false, vertical: true)
            .accessibilityIdentifier("lead")
    }

    private var records: some View {
        VStack(alignment: .leading, spacing: Space.s3) {
            Button(t("counter.records", ["count": model.records.count])) {
                withAnimation(.easeOut(duration: 0.2)) { model.showRecords.toggle() }
            }
            .buttonStyle(TextButtonStyle())
            .accessibilityIdentifier("records")
            if model.showRecords {
                VStack(alignment: .leading, spacing: Space.s1) {
                    ForEach(Array(model.records.enumerated()), id: \.offset) { _, r in
                        HStack(spacing: Space.s4) {
                            Text(Present.recordDate(r)).monospacedDigit().frame(minWidth: 96, alignment: .leading)
                            Text(Present.recordLabel(r, t))
                            if Present.needsCheck(r) {
                                Text(t("assistant.check")).font(Typeface.display(15, .semibold)).foregroundStyle(Ink.ink)
                            }
                        }
                        .font(Typeface.bodySm).foregroundStyle(Ink.soft)
                    }
                }
                let warnings = model.booklet?.warningList ?? []
                if !warnings.isEmpty {
                    VStack(alignment: .leading, spacing: Space.s1) {
                        ForEach(warnings, id: \.self) { Text(Present.warningText($0, t)).font(Typeface.bodySm).foregroundStyle(Ink.ink) }
                    }
                }
            }
        }
    }
}

/// The visit plan above the cards: one column per visit, left to right in time; today's on mist.
struct VisitPlanView: View {
    var visits: [Visit]
    var onGo: (String) -> Void

    var body: some View {
        HStack(alignment: .top, spacing: 0) {
            ForEach(visits) { v in
                VStack(alignment: .leading, spacing: Space.s2) {
                    Text(v.label).font(Typeface.vaccineName).foregroundStyle(Ink.ink)
                    ForEach(v.items, id: \.label) { item in
                        Button(item.label) { onGo(item.vaccine) }
                            .font(Typeface.body).foregroundStyle(Ink.ink)
                            .buttonStyle(.plain)
                            .multilineTextAlignment(.leading)
                    }
                }
                .padding(Space.s4)
                .frame(maxWidth: .infinity, alignment: .topLeading)
                .background { if v.now { GlassBackground() } }
                .accessibilityElement(children: .combine)
                .accessibilityIdentifier("visit.\(v.id)")
            }
        }
    }
}

/// One vaccine: syringe + name, status in words, the calculation, due, place, payment; the name
/// opens why and the sources.
struct VaccineCardView: View {
    /// The first card plays the sources hint once on arrival and holds it 2.3 s after its last letter.
    var intro = false
    @State private var qdOn = false
    var card: VaccineCardModel
    var lang: Lang
    var fillFrom: Date?
    var delay: Double
    var flash: Bool
    var reduceMotion: Bool
    @State private var open = false
    /// Who pays shows for 2 s after the card comes in, then fades; a touch brings it back.
    @State private var quiet = false
    private var t: Tr { Tr(lang: lang) }

    var body: some View {
        HStack(alignment: .top, spacing: Space.s4) {
            SyringeView(look: card.syringe, id: card.id, fillFrom: fillFrom, delay: delay, reduceMotion: reduceMotion)
            VStack(alignment: .leading, spacing: 6) {
                Button {
                    withAnimation(.easeOut(duration: 0.25)) { open.toggle() }
                    quiet = false
                } label: {
                    HStack(alignment: .center, spacing: 0) {
                        Text(card.name).font(Typeface.vaccineName).foregroundStyle(Ink.ink).multilineTextAlignment(.leading)
                        // the green dot to the sources (Implace_05 "Karten — Punkt zu den Quellen")
                        SourceDot(on: qdOn, lang: lang, reduceMotion: reduceMotion).padding(.leading, 8)
                    }
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("card.\(card.id).name")
                Text(t.d("status.\(card.status.rawValue)")).font(Typeface.status).foregroundStyle(Ink.ink)
                    .accessibilityIdentifier("card.\(card.id).status")
                if !card.calculation.isEmpty {
                    VStack(alignment: .leading, spacing: 3) {
                        ForEach(Array(card.calculation.enumerated()), id: \.offset) { i, step in
                            HStack(alignment: .firstTextBaseline, spacing: Space.s3) {
                                Text("\(i + 1)").font(Typeface.uiLabel).foregroundStyle(Ink.ink).frame(width: 14, alignment: .leading)
                                Text(step.label).font(Typeface.bodySm).foregroundStyle(Ink.soft)
                                Spacer(minLength: Space.s3)
                                if let v = step.value { Text(v).font(Typeface.status).foregroundStyle(Ink.ink).monospacedDigit() }
                            }
                        }
                    }
                    .padding(.vertical, 2)
                }
                if let due = card.due { Text(due).font(Typeface.bodySm).foregroundStyle(Ink.soft).accessibilityIdentifier("card.\(card.id).due") }
                if let place = card.place {
                    Text(place).font(card.placeStrong ? Typeface.text(15, .semibold) : Typeface.bodySm)
                        .foregroundStyle(card.placeStrong ? Ink.ink : Ink.soft)
                        .accessibilityIdentifier("card.\(card.id).place")
                }
                if let pay = card.payment {
                    Text(pay).font(Typeface.bodySm).foregroundStyle(Ink.soft)
                        // on a touch screen who pays stays (implace.css: @media (hover: none))
                        .accessibilityIdentifier("card.\(card.id).payment")
                }
                if open { details.transition(.opacity.combined(with: .move(edge: .top))) }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(Space.s2)
        .background(flash ? Ink.glassFog.opacity(0.6) : .clear)
        .animation(.easeOut(duration: 0.5), value: flash)
        .contentShape(Rectangle())
        .onTapGesture { withAnimation(.easeOut(duration: 0.3)) { quiet = false } }
        .task {
            try? await Task.sleep(for: .seconds(2 + delay + (fillFrom == nil ? 0 : 2.5)))
            withAnimation(.easeIn(duration: 0.6)) { quiet = true }
        }
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("card.\(card.id)")
        .onAppear {
            guard intro, !reduceMotion else { return }
            let n = Double(SourceDot.hint(lang).count)
            DispatchQueue.main.asyncAfter(deadline: .now() + delay + 0.7) { qdOn = true }
            DispatchQueue.main.asyncAfter(deadline: .now() + delay + 0.7 + 0.16 + n * 0.055 + 2.3) { qdOn = false }
        }
    }

    private var details: some View {
        VStack(alignment: .leading, spacing: Space.s4) {
            if let why = card.why {
                VStack(alignment: .leading, spacing: Space.s2) {
                    Text(t.d("why")).font(Typeface.uiLabel).foregroundStyle(Ink.muted)
                    Text(why).font(Typeface.body).foregroundStyle(Ink.ink).fixedSize(horizontal: false, vertical: true)
                }
            }
            if !card.sources.isEmpty {
                VStack(alignment: .leading, spacing: Space.s3) {
                    Text(t.d("sources")).font(Typeface.uiLabel).foregroundStyle(Ink.muted)
                    ForEach(card.sources, id: \.self) { SourceFigure(source: $0, lang: lang, quoteLang: $0.lang) }
                }
            }
        }
        .padding(.top, Space.s2)
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("card.\(card.id).details")
    }
}

/// A verbatim quote with its document, version, page and link (design: im-source).
struct SourceFigure: View {
    var source: SourceItem
    var lang: Lang
    var quoteLang: Lang
    @Environment(\.openURL) private var openURL
    private var t: Tr { Tr(lang: lang) }

    var body: some View {
        let q = Strings.shared.quotes(quoteLang)
        VStack(alignment: .leading, spacing: Space.s2) {
            Text(q.0 + source.quote + q.1).font(Typeface.quote).foregroundStyle(Ink.ink)
                .fixedSize(horizontal: false, vertical: true)
                .environment(\.locale, quoteLang.locale)
            HStack(spacing: 0) {
                Text(meta).font(Typeface.caption).foregroundStyle(Ink.muted)
                if let raw = source.url, let url = URL(string: raw) {
                    Text(" · ").font(Typeface.caption).foregroundStyle(Ink.muted)
                    Button {
                        openURL(url)
                    } label: {
                        HStack(spacing: 3) {
                            Text(t.d("open"))
                            Image(systemName: "arrow.up.right").font(.system(size: 9, weight: .semibold))
                        }
                        .font(Typeface.caption).foregroundStyle(Ink.glassInk)
                    }
                    .buttonStyle(.plain)
                }
            }
        }
    }

    private var meta: String {
        [source.document, source.version.map { "\(t.d("version")) \($0)" }, source.page.map { "\(t.d("page")) \($0)" }]
            .compactMap { $0 }.joined(separator: " · ")
    }
}

/// Beside the answer: the memo's QR first (impossible to miss), the further question, "Neue Person".
struct SidePanel: View {
    @Bindable var model: CounterModel
    @Environment(\.openURL) private var openURL
    private var t: Tr { model.tr }

    var body: some View {
        VStack(alignment: .leading, spacing: Space.s4) {
            if let url = model.memoURL {
                VStack(alignment: .leading, spacing: Space.s3) {
                    Text(t("counter.memo.title")).font(Typeface.vaccineName).foregroundStyle(Ink.ink)
                    Button { openURL(url) } label: {
                        QRImage(text: url.absoluteString)
                            .aspectRatio(1, contentMode: .fit)
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel(t("counter.memo.qr"))
                    .accessibilityIdentifier("memoQR")
                    .accessibilityValue(url.absoluteString)
                    Text(t("counter.memo.scan")).font(Typeface.caption).foregroundStyle(Ink.soft)
                    Button { openURL(url) } label: {
                        Text(t("counter.memo.open")).lineLimit(1).minimumScaleFactor(0.75).frame(maxWidth: .infinity)
                    }
                    .buttonStyle(TileStyle(primary: true, horizontalPadding: Space.s2))
                    .accessibilityIdentifier("memoOpen")
                }
                .padding(.horizontal, Space.s4).padding(.top, Space.s4).padding(.bottom, Space.s4)
                .glass()
            }
            Button { withAnimation(.easeOut(duration: 0.25)) { model.askOpen = true } } label: {
                HStack {
                    Text(t("counter.ask")).font(Typeface.vaccineName).multilineTextAlignment(.leading)
                    Spacer(minLength: Space.s3)
                    Image(systemName: "arrow.right").font(.system(size: 16, weight: .light))
                }
                .foregroundStyle(Ink.ink)
                .padding(.horizontal, Space.s6).padding(.vertical, Space.s3)
                .frame(maxWidth: .infinity, minHeight: 60, alignment: .leading)
                .glass()
            }
            .buttonStyle(.plain)
            .accessibilityIdentifier("askTile")
            Button { model.reset() } label: {
                Text(t("counter.newPerson")).font(Typeface.vaccineName).foregroundStyle(Ink.ink)
                    .padding(.horizontal, Space.s6)
                    .frame(maxWidth: .infinity, minHeight: 60, alignment: .leading)
                    .glass()
            }
            .buttonStyle(.plain)
            .accessibilityIdentifier("newPerson")
        }
    }
}

struct QRImage: View {
    var text: String
    var body: some View {
        GeometryReader { geo in
            if let image = QR.image(text, size: geo.size.width) {
                Image(uiImage: image).interpolation(.none).resizable().scaledToFit()
                    .padding(8).background(Color.white)
            }
        }
    }
}

/// The further question in its own window over the answer (Timur, 06.12).
struct AskOverlay: View {
    @Bindable var model: CounterModel
    private var t: Tr { model.tr }

    var body: some View {
        ZStack {
            Rectangle().fill(.ultraThinMaterial).ignoresSafeArea()
            Ink.paper.opacity(0.86).ignoresSafeArea()
                .onTapGesture { withAnimation { model.askOpen = false } }
            VStack(alignment: .trailing, spacing: Space.s3) {
                QueryFieldView(model: model, placeholder: t("counter.nextQuestion"), autoFocus: true, hintFor: 0, reduceMotion: Config.uiTesting) { q in
                    model.askOpen = false
                    model.submit(q)
                }
                Button(t("details.close")) { withAnimation { model.askOpen = false } }
                    .buttonStyle(TextButtonStyle(color: Ink.muted))
                    .accessibilityIdentifier("askClose")
            }
            .frame(maxWidth: Space.field)
            .padding(Space.s6)
        }
    }
}

/// The green dot to the sources (Implace_05 "Karten — Punkt zu den Quellen", implace.css .im-qd):
/// on, it turns into a magnifier and a caret types the hint beside it, 55 ms a letter from 160 ms.
struct SourceDot: View {
    var on: Bool
    var lang: Lang
    var reduceMotion: Bool
    @State private var onAt: Date?

    static func hint(_ lang: Lang) -> [Character] {
        Array(["de": "Quellen anzeigen", "fr": "Voir les sources", "it": "Mostra le fonti", "en": "Show sources"][lang.rawValue] ?? "Quellen anzeigen")
    }

    var body: some View {
        ZStack {
            ZStack(alignment: .topLeading) {
                // the ring: r 3.2 filled → r 4.6, transparent, stroke 1.7 (.22 s cubic-bezier(.3,1.5,.5,1))
                Circle()
                    .fill(Ink.glass.opacity(on ? 0 : 1))
                    .overlay(Circle().strokeBorder(Ink.glass, lineWidth: on ? 1.7 : 0))
                    .frame(width: (on ? 4.6 : 3.2) * 2 + (on ? 1.7 : 0), height: (on ? 4.6 : 3.2) * 2 + (on ? 1.7 : 0))
                    .position(x: 6, y: 6)
                    .animation(reduceMotion ? nil : CubicBezier(0.3, 1.5, 0.5, 1).animation(0.22), value: on)
                // the handle: 4.6 × 1.7 at (9, 8.4), turned 45°, grows from its corner (.2 s, from .08 s)
                Rectangle().fill(Ink.glass)
                    .frame(width: 4.6, height: 1.7)
                    .scaleEffect(on ? 1 : 0, anchor: .topLeading)
                    .animation(reduceMotion ? nil : CubicBezier(0.3, 1.4, 0.5, 1).animation(0.2, delay: 0.08), value: on)
                    .rotationEffect(.degrees(45), anchor: .topLeading)
                    .offset(x: 9, y: 8.4)
            }
            .frame(width: 14, height: 14, alignment: .topLeading)
        }
        .frame(width: 22, height: 22)
        .overlay(alignment: .leading) {
            if on, let onAt {
                TimelineView(.animation) { tl in
                    let chars = Self.hint(lang)
                    let t = tl.date.timeIntervalSince(onAt)
                    let typed = reduceMotion ? chars.count : min(chars.count, max(0, Int(floor((t - 0.16) / 0.055)) + 1))
                    let doneAt = 0.16 + Double(chars.count - 1) * 0.055
                    let caretOn = typed > 0 && (t < doneAt + 0.055 || Int((t - doneAt) / 0.55) % 2 == 0)
                    HStack(spacing: 0) {
                        Text(String(chars.prefix(typed))).font(Typeface.caption).foregroundStyle(Ink.muted)
                        Rectangle().fill(Ink.glass).frame(width: 1, height: 13 * 0.95)
                            .opacity(caretOn && !reduceMotion ? 1 : 0)
                            .padding(.leading, 1)
                    }
                    .fixedSize()
                }
                .offset(x: 26)
                .allowsHitTesting(false)
            }
        }
        .onChange(of: on) { _, new in onAt = new ? Date() : nil }
        .accessibilityHidden(true)
    }
}
