//
//  CounterView.swift
//  Implace
//
//  The counter screen (the web's ct-root): the fog behind everything, the top bar, one step at a
//  time in the middle, the answer with its side block. Laid out for the 11" iPad Pro in both
//  orientations: landscape puts the memo and the next actions beside the answer, portrait under it.
//

import SwiftUI

struct CounterView: View {
    @State var model: CounterModel
    @Environment(\.accessibilityReduceMotion) private var systemReduceMotion
    @Environment(\.scenePhase) private var scenePhase
    @State private var sinks: [String: CGPoint] = [:]
    @State private var lastInput = Date()
    @State private var absorbAt: Date?

    private var reduceMotion: Bool { systemReduceMotion || Config.uiTesting }
    private var t: Tr { model.tr }

    var body: some View {
        GeometryReader { proxy in
            ZStack(alignment: .top) {
                Ink.paper.ignoresSafeArea()
                if !UserDefaults.standard.bool(forKey: "noVapour") {
                    VapourView(level: FogLevel.of(model.step), absorb: model.absorb, sinks: sinks, reduceMotion: reduceMotion)
                    .ignoresSafeArea()
                }

                stage(proxy.size)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)

                TopBar(model: model)
                    .padding(.horizontal, Space.s8)
                    .padding(.top, 14)

                if let problem = model.problem, model.step != .signIn {
                    ProblemBanner(problem: problem, t: t)
                        .frame(maxHeight: .infinity, alignment: .bottom)
                        .padding(.bottom, Space.s12)
                        .transition(.opacity)
                }

                if model.step == .answer && model.askOpen {
                    AskOverlay(model: model)
                        .transition(.opacity)
                }

                // For the UI tests: which step is on screen (not shown, not read aloud).
                Text(model.step.rawValue)
                    .accessibilityIdentifier("step")
                    .opacity(0.001)
                    .frame(width: 1, height: 1)
                    .allowsHitTesting(false)
            }
            .coordinateSpace(name: "counter")
            .onPreferenceChange(SinkKey.self) { sinks = $0 }
        }
        .environment(\.locale, model.lang.locale)
        .tint(Ink.glassInk)
        .simultaneousGesture(TapGesture().onEnded { lastInput = Date() })
        .simultaneousGesture(DragGesture(minimumDistance: 4).onChanged { _ in lastInput = Date() })
        .onChange(of: model.text) { _, _ in lastInput = Date() }
        .onChange(of: model.step) { _, step in
            lastInput = Date()
            if step == .answer { absorbAt = Date() }
        }
        .onChange(of: scenePhase) { _, phase in if phase == .active { checkIdle() } }
        .task {
            // The clock, not a timer count: a sleeping iPad checks as soon as it is woken.
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(Config.uiTesting ? 1 : 15))
                checkIdle()
            }
        }
        .onAppear { UIApplication.shared.isIdleTimerDisabled = true }
        .preferredColorScheme(.light)
    }

    private func checkIdle() {
        guard model.personOnScreen, Date().timeIntervalSince(lastInput) >= Config.idleSeconds else { return }
        model.idleReset()
        lastInput = Date()
    }

    @ViewBuilder
    private func stage(_ size: CGSize) -> some View {
        let landscape = size.width > size.height
        Group {
            switch model.step {
            case .splash:
                SplashView(reduceMotion: reduceMotion) { model.afterSplash(caret: $0) }
            case .signIn:
                CenterStage { SignInView(model: model, from: model.caret, reduceMotion: reduceMotion) }
            case .question:
                CenterStage {
                    QueryFieldView(
                        model: model, placeholder: nil, autoFocus: true, from: model.caret, hintFor: model.introHint ? 2.3 : 0,
                        reduceMotion: reduceMotion
                    ) { model.submit($0) }
                    .frame(maxWidth: Space.field)
                    if model.idleCleared {
                        Text(t("counter.idleCleared", ["minutes": Int(Config.idleSeconds / 60)]))
                            .font(Typeface.caption).foregroundStyle(Ink.muted)
                            .accessibilityIdentifier("idleCleared")
                    }
                }
            case .booklet:
                CenterStage { BookletStep(model: model) }
            case .birth:
                CenterStage { BirthStep(model: model, reduceMotion: reduceMotion) }
            case .choice:
                CenterStage { ChoiceView(model: model) }
            case .thinking, .finishing:
                CenterStage {
                    if model.problem != nil {
                        Text(model.question).font(Typeface.body).foregroundStyle(Ink.soft).multilineTextAlignment(.center)
                            .frame(maxWidth: Space.field)
                    } else {
                        ThinkingView(label: t.d("thinking"), reduceMotion: reduceMotion)
                    }
                }
            case .clarify:
                CenterStage { ClarifyView(model: model, reduceMotion: reduceMotion) }
            case .answer:
                AnswerScreen(model: model, landscape: landscape, fillFrom: reduceMotion ? nil : absorbAt, reduceMotion: reduceMotion)
            }
        }
        .id(model.step)
        // out of the splash the field pours out of its caret: no step transition on top of that
        .transition(model.caret != nil ? .identity : .asymmetric(
            insertion: .modifier(active: StepInModifier(progress: 0), identity: StepInModifier(progress: 1)),
            removal: model.step == .splash ? .identity : .opacity.animation(.easeIn(duration: 0.15))))
        .animation(.timingCurve(0.2, 0.7, 0.2, 1, duration: reduceMotion ? 0.01 : 0.42), value: model.step)
    }
}

/// A step in the middle of the screen (the web's ct-stage), scrolling if the keyboard needs room.
struct CenterStage<Content: View>: View {
    @ViewBuilder var content: Content

    var body: some View {
        ScrollView {
            VStack(spacing: Space.s6) { content }
                .padding(.horizontal, Space.s16)
                .padding(.top, 96)
                .padding(.bottom, Space.s12)
                .frame(maxWidth: .infinity)
                .containerRelativeFrame(.vertical, alignment: .center) { length, _ in length }
        }
        .scrollBounceBehavior(.basedOnSize)
        .scrollDismissesKeyboard(.interactively)
    }
}

struct TopBar: View {
    @Bindable var model: CounterModel
    private var t: Tr { model.tr }

    var body: some View {
        HStack(spacing: Space.s6) {
            if ![.splash, .signIn, .question, .answer].contains(model.step) {
                Button(t("counter.newPerson")) { model.reset() }
                    .buttonStyle(TextButtonStyle())
                    .accessibilityIdentifier("newPersonTop")
            }
            Spacer()
            if model.step != .splash {
                if model.signedIn && model.step != .signIn {
                    Button(t.d("signin.signOut")) { Task { await model.signOut() } }
                        .buttonStyle(TextButtonStyle(color: Ink.muted))
                        .accessibilityIdentifier("signOut")
                }
                CantonSwitch(model: model)
                LangSwitch(model: model)
            }
        }
        .frame(height: 44)
    }
}

struct CantonSwitch: View {
    @Bindable var model: CounterModel

    var body: some View {
        Menu {
            Picker(model.tr("counter.pharmacy"), selection: $model.canton) {
                ForEach(CANTONS, id: \.self) { Text($0).tag($0) }
            }
        } label: {
            HStack(spacing: Space.s2) {
                Text(model.tr("counter.pharmacy")).font(Typeface.uiLabel).foregroundStyle(Ink.muted)
                Text(model.canton).font(Typeface.display(15, .bold)).foregroundStyle(Ink.ink)
            }
            .padding(.vertical, 8).padding(.horizontal, 4)
        }
        .accessibilityIdentifier("canton")
    }
}

/// EN / DE / FR / IT, top right (design: LangSwitch).
struct LangSwitch: View {
    @Bindable var model: CounterModel
    private let langs: [Lang] = [.en, .de, .fr, .it]

    var body: some View {
        HStack(spacing: 6) {
            ForEach(Array(langs.enumerated()), id: \.element) { i, lang in
                if i > 0 { Text("/").font(Typeface.display(14, .regular)).foregroundStyle(Ink.disabled) }
                Button {
                    withAnimation(.easeOut(duration: 0.2)) { model.lang = lang }
                } label: {
                    Text(lang.rawValue.uppercased())
                        .font(Typeface.display(14, model.lang == lang ? .bold : .medium))
                        .foregroundStyle(model.lang == lang ? Ink.ink : Ink.muted)
                        .frame(minWidth: 30, minHeight: 40)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("lang.\(lang.rawValue)")
                .accessibilityAddTraits(model.lang == lang ? .isSelected : [])
            }
        }
    }
}

struct ProblemBanner: View {
    var problem: Problem
    var t: Tr

    var body: some View {
        HStack(spacing: Space.s3) {
            Text(problem.kind == .failed ? t("assistant.failed", ["status": problem.status ?? 0]) : t("counter.problem.\(problem.kind.rawValue)"))
                .font(Typeface.body).foregroundStyle(Ink.ink)
                .accessibilityIdentifier("problem")
            Button(t("form.retry")) { problem.retry() }
                .buttonStyle(TextButtonStyle())
                .accessibilityIdentifier("retry")
        }
        .padding(.vertical, Space.s3).padding(.horizontal, Space.s4)
        .background(Ink.mist)
        .frame(maxWidth: Space.field)
    }
}

struct ThinkingView: View {
    var label: String
    var reduceMotion: Bool

    /// im-thinking: three 10-pt glass dots, 10 apart, each jumping 14 pt (1.1 s ease-in-out,
    /// 0 / .15 / .3 s apart); reduced motion: they pulse instead.
    var body: some View {
        TimelineView(.animation) { tl in
            let now = tl.date.timeIntervalSinceReferenceDate
            HStack(alignment: .bottom, spacing: 10) {
                ForEach(0..<3) { i in
                    let u = ((now - Double(i) * 0.15).truncatingRemainder(dividingBy: reduceMotion ? 1.4 : 1.1) + (reduceMotion ? 1.4 : 1.1))
                        .truncatingRemainder(dividingBy: reduceMotion ? 1.4 : 1.1) / (reduceMotion ? 1.4 : 1.1)
                    let y = reduceMotion ? 0 : Motion.keyframes(u, [(0, 0), (0.35, -14), (0.7, 0), (1, 0)], .easeInOut)
                    let o = reduceMotion ? Motion.keyframes(u, [(0, 0.35), (0.5, 1), (1, 0.35)], .easeInOut) : 1
                    Circle().fill(Ink.glass).frame(width: 10, height: 10).offset(y: y).opacity(o)
                }
            }
            .frame(height: 30, alignment: .bottom)
        }
        .accessibilityElement()
        .accessibilityLabel(label)
        .accessibilityIdentifier("thinking")
    }
}
