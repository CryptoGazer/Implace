//
//  QueryField.swift
//  Implace
//
//  Step 0 (Splash), sign-in (SignIn) and step 1 (QueryField), as the web's design system does them
//  (implace.js + implace.css, Implace_05):
//  - the name types itself (each key pops in), holds with a blinking caret, erases; the caret stays;
//  - «Налив»: the field grows out of that caret — it drops to a bead, falls to the field's floor,
//    spreads along it and fills the plate from below with a wave on its surface, in glass, then
//    frosts to the field and the content appears (1.5 s);
//  - after the splash or the sign-in both hints play on their own for 2.3 s: the microphone's
//    capsule lifts and «Sprechen» drifts up out of a haze; the syringe leans on its foot and
//    «Senden» drifts up under it;
//  - sign-in: the padlock in the syringe's place pours into the syringe («Налив»).
//

import SwiftUI

// MARK: - The field's frame and its «Налив»

/// Where the splash caret stood, in screen coordinates; the field grows out of it.
typealias CaretRect = CGRect

private let emergeSeconds = 1.5
private let emergeTotal = 1.85  // EMERGE_MS

/// The field's plate (the web's .im-field::before) with the emerge, and the content over it.
struct FieldShell<Content: View, Actions: View>: View {
    var from: CaretRect?
    var focused: Bool
    var reduceMotion: Bool
    @ViewBuilder var content: Content
    @ViewBuilder var actions: Actions

    @State private var frame: CGRect = .zero
    @State private var start: Date?
    @State private var settled = false

    var body: some View {
        let emerging = start != nil && !settled
        HStack(alignment: .center, spacing: Space.s2) {
            content.frame(maxWidth: .infinity, alignment: .leading)
            actions
        }
        // the hints live inside the field, which is a little taller for them (pad 26/20/18, left 24)
        .padding(EdgeInsets(top: 26, leading: Space.s6, bottom: 18, trailing: 20))
        .modifier(ContentFade(start: start, active: from != nil && !reduceMotion))
        .background {
            if let from, !reduceMotion, let start, frame.width > 0, emerging {
                TimelineView(.animation) { tl in
                    EmergePlate(elapsed: tl.date.timeIntervalSince(start), from: from, field: frame, focused: focused)
                }
            } else if from != nil && !reduceMotion && start == nil {
                Color.clear
            } else {
                GlassBackground(pressed: focused).animation(.easeOut(duration: 0.2), value: focused)
            }
        }
        .background(GeometryReader { geo in
            Color.clear
                .onAppear {
                    frame = geo.frame(in: .global)
                    if from != nil && !reduceMotion && start == nil {
                        start = Date()
                        // the plain plate takes over once the emerge has run
                        DispatchQueue.main.asyncAfter(deadline: .now() + emergeTotal + 0.05) { settled = true }
                    }
                }
                .onChange(of: geo.frame(in: .global)) { _, f in frame = f }
        })
    }
}

/// The field's content appears once the glass has frosted (300 ms from 1.5 s).
private struct ContentFade: ViewModifier {
    var start: Date?
    var active: Bool

    func body(content: Content) -> some View {
        if active, let start {
            TimelineView(.animation(paused: Date().timeIntervalSince(start) > emergeTotal)) { tl in
                let t = tl.date.timeIntervalSince(start)
                content.opacity(CubicBezier.ease(Motion.clamp01((t - emergeSeconds) / 0.3)))
            }
        } else if active {
            content.opacity(0)
        } else {
            content
        }
    }
}

/// implace.css im-emerge, im-emerge-tint, im-emerge-wave, im-emerge-drift.
private struct EmergePlate: View {
    var elapsed: Double
    var from: CaretRect
    var field: CGRect
    var focused: Bool

    var body: some View {
        let curve = CubicBezier(0.45, 0, 0.3, 1)
        let p = Motion.clamp01(elapsed / emergeSeconds)
        let fw = field.width, fh = field.height
        let fx = from.midX - field.midX, fy = from.midY - field.midY
        let tx = Motion.keyframes(p, [(0, fx), (0.18, fx), (0.38, fx), (0.52, 0), (0.82, 0), (1, 0)], curve)
        let ty = Motion.keyframes(p, [(0, fy), (0.18, fy), (0.38, fh * 0.5 - 4), (0.52, fh * 0.5 - 2), (0.82, 0), (1, 0)], curve)
        let sx = Motion.keyframes(p, [(0, from.width / fw), (0.18, 6 / fw), (0.38, 6 / fw), (0.52, 1), (0.82, 1), (1, 1)], curve)
        let sy = Motion.keyframes(p, [(0, from.height / fh), (0.18, 6 / fh), (0.38, 6 / fh), (0.52, 4 / fh), (0.82, 1), (1, 1)], curve)
        let frost = Motion.keyframes(p, [(0, 0), (0.82, 0), (1, 1)], curve)
        let waveTop = Motion.keyframes(p, [(0, fh - 9), (0.52, fh - 9), (0.82, -5), (1, -5)], curve)
        let waveOpacity = Motion.keyframes(p, [(0, 0), (0.52, 0), (0.54, 1), (0.80, 1), (0.92, 0), (1, 0)], curve)
        ZStack(alignment: .topLeading) {
            ZStack {
                GlassBackground(pressed: focused).opacity(frost)
                Rectangle().fill(Ink.glass).opacity(1 - frost)
            }
            .frame(width: fw, height: fh)
            .scaleEffect(x: sx, y: sy, anchor: .center)
            .offset(x: tx, y: ty)
            if waveOpacity > 0.001 {
                EmergeWave(drift: elapsed)
                    .frame(width: fw, height: 6)
                    .offset(y: waveTop)
                    .opacity(waveOpacity)
            }
        }
        .frame(width: fw, height: fh, alignment: .topLeading)
    }
}

/// "M0 3 Q12.5 0 25 3 Q37.5 6 50 3 L50 6 L0 6Z" repeated every 50 pt, drifting 50 pt per 0.8 s.
private struct EmergeWave: View {
    var drift: Double
    var body: some View {
        Canvas { ctx, size in
            let shift = -50 * (drift.truncatingRemainder(dividingBy: 0.8) / 0.8)
            var x = shift
            while x < size.width {
                var p = Path()
                p.move(to: CGPoint(x: x, y: 3))
                p.addQuadCurve(to: CGPoint(x: x + 25, y: 3), control: CGPoint(x: x + 12.5, y: 0))
                p.addQuadCurve(to: CGPoint(x: x + 50, y: 3), control: CGPoint(x: x + 37.5, y: 6))
                p.addLine(to: CGPoint(x: x + 50, y: 6))
                p.addLine(to: CGPoint(x: x, y: 6))
                p.closeSubpath()
                ctx.fill(p, with: .color(Ink.glass))
                x += 50
            }
        }
    }
}

// MARK: - Step 1

struct QueryFieldView: View {
    @Bindable var model: CounterModel
    var placeholder: String?
    var autoFocus: Bool
    var from: CaretRect? = nil
    /// Both hints play on their own for this long once the field is in (after sign-in / the splash).
    var hintFor: Double
    var reduceMotion: Bool
    var onSubmit: (String) -> Void

    @FocusState private var focused: Bool
    @State private var pressStart: Date?
    @State private var demo = false
    @State private var dictation = Dictation()
    private var t: Tr { model.tr }

    private var empty: Bool { model.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    var body: some View {
        FieldShell(from: from, focused: focused, reduceMotion: reduceMotion) {
            TextField("", text: $model.text, prompt: Text(placeholder ?? t.d("placeholder")).foregroundStyle(Ink.muted), axis: .vertical)
                .font(Typeface.query)
                .foregroundStyle(Ink.ink)
                .lineLimit(1...5)
                .padding(.vertical, 6)
                .focused($focused)
                .submitLabel(.send)
                .textInputAutocapitalization(.sentences)
                .accessibilityIdentifier("queryField")
                .onChange(of: model.text) { _, new in
                    // Return sends (the web's Enter); the field never keeps the line break.
                    if new.contains("\n") {
                        model.text = new.replacingOccurrences(of: "\n", with: "")
                        send()
                    }
                }
                .onSubmit(send)
        } actions: {
            VStack(spacing: 0) {
                micButton
                sendButton
            }
        }
        .frame(maxWidth: Space.field)
        .onAppear {
            if autoFocus { DispatchQueue.main.asyncAfter(deadline: .now() + (from != nil ? emergeTotal : 0.35)) { focused = true } }
            if hintFor > 0 {
                let wait = from != nil ? 1.8 : 0.3
                DispatchQueue.main.asyncAfter(deadline: .now() + wait) { demo = true }
                DispatchQueue.main.asyncAfter(deadline: .now() + wait + hintFor) { demo = false }
            }
        }
        .onDisappear { dictation.stop() }
    }

    @ViewBuilder private var micButton: some View {
        Button {
            dictation.listening ? dictation.stop() : dictation.start(lang: model.lang) { model.text = $0 }
        } label: {
            MicIcon(lifted: demo, listening: dictation.listening, reduceMotion: reduceMotion)
                .frame(width: 44, height: 34)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .overlay(alignment: .top) {
            // the word's centre line 9 pt above the microphone's box
            VaporHint(word: t.d("speak"), on: demo, reduceMotion: reduceMotion)
                .alignmentGuide(.top) { d in d.height / 2 + 9 }
        }
        .accessibilityLabel(dictation.listening ? t.d("micStop") : t.d("mic"))
        .accessibilityIdentifier("mic")
    }

    @ViewBuilder private var sendButton: some View {
        Button(action: send) {
            SendSyringeIcon(pressStart: reduceMotion ? nil : pressStart, hint: demo, empty: empty)
                .frame(width: 44, height: 50)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(empty)
        .overlay(alignment: .top) {
            // the word's centre line 52 pt down the syringe's box, cupped under its foot
            VaporHint(word: t.d("send"), on: demo, reduceMotion: reduceMotion)
                .alignmentGuide(.top) { d in d.height / 2 - 52 }
        }
        .accessibilityLabel(t.d("send"))
        .accessibilityIdentifier("send")
    }

    private func send() {
        guard !empty else { return }
        dictation.stop()
        let q = model.text
        pressStart = Date()
        onSubmit(q)
    }
}

/// Listening: the microphone's button on glass fog, breathing to mist-strong (im-listen 1.6 s).
private struct MicGlow: View {
    var on: Bool
    var body: some View {
        if on {
            TimelineView(.animation) { tl in
                let u = tl.date.timeIntervalSinceReferenceDate.truncatingRemainder(dividingBy: 1.6) / 1.6
                let k = CubicBezier.ease(u < 0.5 ? u * 2 : 2 - u * 2)
                Rectangle().fill(Ink.glassFog).overlay(Rectangle().fill(Ink.mistStrong).opacity(k))
            }
        }
    }
}

// MARK: - Step 0

/// The name types itself, holds, erases; a tap skips. The caret stays for the field to grow out of.
struct SplashView: View {
    var reduceMotion: Bool
    var onDone: (CaretRect?) -> Void

    @State private var shown = 0
    @State private var typedAt: [Int: Date] = [:]
    @State private var blinking = false
    @State private var out = false
    @State private var caretFrame: CGRect = .zero
    @State private var done = false
    private let word = Array("Implace")

    var body: some View {
        ZStack {
            Ink.paper.opacity(out ? 0 : 1)
                .animation(.easeOut(duration: 0.32), value: out)
                .ignoresSafeArea()
            TimelineView(.animation) { tl in
                HStack(alignment: .center, spacing: 0) {
                    ForEach(0..<shown, id: \.self) { i in
                        key(i, tl.date)
                    }
                    caret(tl.date)
                }
            }
        }
        .contentShape(Rectangle())
        .onTapGesture { finish() }
        .task { await play() }
        .accessibilityIdentifier("splash")
    }

    /// im-press 160 ms cubic-bezier(0.2, 0.7, 0.2, 1): from 0.05 em lower, 0.93 and faint, past 1.012.
    private func key(_ i: Int, _ now: Date) -> some View {
        let curve = CubicBezier(0.2, 0.7, 0.2, 1)
        let p = typedAt[i].map { Motion.clamp01(now.timeIntervalSince($0) / 0.16) } ?? 1
        let em = 112.0
        let y = Motion.keyframes(p, [(0, 0.05 * em), (0.55, 0.012 * em), (1, 0)], curve)
        let s = Motion.keyframes(p, [(0, 0.93), (0.55, 1.012), (1, 1)], curve)
        let o = Motion.keyframes(p, [(0, 0.3), (0.55, 1), (1, 1)], curve)
        return Text(String(word[i]))
            .font(Typeface.wordmark)
            .foregroundStyle(Ink.ink.opacity(out ? 0 : o))
            .animation(.easeOut(duration: 0.2), value: out)
            .scaleEffect(reduceMotion ? 1 : s)
            .offset(y: reduceMotion ? 0 : y)
    }

    /// 0.07 em × 0.8 em of glass, 0.05 em after the letters; blinks (1 s steps) while it waits.
    private func caret(_ now: Date) -> some View {
        let on = out || !blinking || Int(now.timeIntervalSinceReferenceDate * 2) % 2 == 0
        return Rectangle().fill(Ink.glass)
            .frame(width: 112 * 0.07, height: 112 * 0.8)
            .padding(.leading, 112 * 0.05)
            .opacity(on ? 1 : 0)
            .background(GeometryReader { geo in
                Color.clear
                    .onAppear { caretFrame = geo.frame(in: .global) }
                    .onChange(of: geo.frame(in: .global)) { _, f in caretFrame = f }
            })
    }

    private func play() async {
        if reduceMotion {
            shown = word.count
            try? await Task.sleep(for: .milliseconds(1400))
            finish()
            return
        }
        try? await Task.sleep(for: .milliseconds(420))
        for i in 1...word.count {
            guard !done else { return }
            try? await Task.sleep(for: .milliseconds(120 + Int.random(in: 0...90)))
            typedAt[i - 1] = Date()
            shown = i
        }
        try? await Task.sleep(for: .milliseconds(200))
        blinking = true
        try? await Task.sleep(for: .milliseconds(1100))
        blinking = false
        for i in stride(from: word.count - 1, through: 0, by: -1) {
            guard !done else { return }
            try? await Task.sleep(for: .milliseconds(135))
            shown = i
        }
        try? await Task.sleep(for: .milliseconds(120))
        blinking = true
        try? await Task.sleep(for: .milliseconds(700))
        finish()
    }

    private func finish() {
        guard !done else { return }
        done = true
        out = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.32) {
            onDone(reduceMotion || caretFrame.width == 0 ? nil : caretFrame)
        }
    }
}

// MARK: - Sign-in

/// QueryField's field with login and password lines; the padlock in the syringe's place pours into
/// the syringe when the server lets the pharmacist in; a refusal rises the glass and drains it back.
struct SignInView: View {
    @Bindable var model: CounterModel
    var from: CaretRect?
    var reduceMotion: Bool

    @State private var login = ""
    @State private var password = ""
    @State private var phase: LockIcon.Phase = .locked
    @State private var pourStart: Date?
    @State private var failStart: Date?
    @State private var note: SignInError?
    @State private var wait = 0
    @State private var sent = false
    @FocusState private var field: Int?
    private var t: Tr { model.tr }

    private var ready: Bool {
        !login.trimmingCharacters(in: .whitespaces).isEmpty && !password.isEmpty && !model.signBusy && wait <= 0 && phase == .locked
    }

    private var passHolder: String {
        if wait > 0 { return t.d("signin.tooMany", ["n": wait]) }
        switch note {
        case .failed: return t.d("signin.failed")
        case .expired: return t.d("signin.expired")
        case .tooMany: return t.d("signin.tooManyLater")
        case nil: return t.d("signin.password")
        }
    }

    var body: some View {
        TimelineView(.animation(paused: phase != .pour)) { tl in
            let pt = pourStart.map { tl.date.timeIntervalSince($0) } ?? -1
            // the words leave as the shapes flow; the microphone and the question's placeholder come with the syringe
            let inputs = pt < 0 ? 1 : 1 - Motion.progress(pt, delay: 1.35, duration: 0.3)
            let ghost = phase == .field ? 1 : (pt < 0 ? 0 : Motion.progress(pt, delay: 1.9, duration: 0.35))
            FieldShell(from: from, focused: field != nil, reduceMotion: reduceMotion) {
                ZStack(alignment: .leading) {
                    VStack(alignment: .leading, spacing: 0) {
                        TextField("", text: $login, prompt: Text(t.d("signin.login")).foregroundStyle(Ink.muted))
                            .textContentType(.username)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .focused($field, equals: 0)
                            .submitLabel(.next)
                            .onSubmit { field = 1 }
                            .padding(.vertical, 6)
                            .accessibilityIdentifier("login")
                        SecureField("", text: $password, prompt: Text(passHolder).foregroundStyle(Ink.muted))
                            .textContentType(.password)
                            .focused($field, equals: 1)
                            .submitLabel(.go)
                            .onSubmit(submit)
                            .padding(.vertical, 6)
                            .onChange(of: password) { _, _ in if note != nil && note != .expired { note = nil } }
                            .accessibilityIdentifier("password")
                    }
                    .font(Typeface.query)
                    .foregroundStyle(Ink.ink)
                    .disabled(phase != .locked)
                    .opacity(inputs)
                    Text(t.d("placeholder")).font(Typeface.query).foregroundStyle(Ink.muted)
                        .lineLimit(1)
                        .padding(.vertical, 6)
                        .offset(y: -6)
                        .opacity(ghost)
                        .allowsHitTesting(false)
                }
            } actions: {
                VStack(spacing: 0) {
                    MicIcon().frame(width: 44, height: 34).opacity(ghost)
                    Button(action: submit) {
                        LockIcon(phase: phase, pourStart: pourStart, failStart: failStart, busy: model.signBusy, empty: !ready && phase == .locked)
                            .frame(width: 44, height: 50)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .disabled(!ready)
                    .accessibilityLabel(t.d("signin.submit"))
                    .accessibilityIdentifier("signInSubmit")
                }
            }
        }
        .frame(maxWidth: Space.field)
        .onAppear {
            if model.signError == .expired { note = .expired }
            DispatchQueue.main.asyncAfter(deadline: .now() + (from != nil ? emergeTotal : 0.3)) { field = 0 }
        }
        .onChange(of: model.signBusy) { was, busy in
            // the server's answer: busy ends without an error — open; with one — refuse
            guard was, !busy, sent else { return }
            sent = false
            if model.signError == nil && model.signedIn { unlock() } else { fail(model.signError ?? .failed) }
        }
        .task(id: wait) {
            guard wait > 0 else { return }
            try? await Task.sleep(for: .seconds(1))
            wait -= 1
        }
    }

    private func submit() {
        guard ready else { return }
        sent = true
        note = nil
        Task { await model.signIn(login: login.trimmingCharacters(in: .whitespaces), password: password) }
    }

    private func unlock() {
        field = nil
        if reduceMotion {
            phase = .field
            model.unlocked()
            return
        }
        pourStart = Date()
        phase = .pour
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.15) {
            phase = .field
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) {
                password = ""
                model.unlocked()
            }
        }
    }

    private func fail(_ code: SignInError) {
        password = ""
        failStart = Date()
        if code == .tooMany, let r = model.retryAfter, r > 0 {
            wait = r
        } else {
            note = code
            let keep: Double = code == .expired ? 6 : 3.2
            DispatchQueue.main.asyncAfter(deadline: .now() + keep) { if note == code { note = nil } }
        }
        field = 1
    }
}
