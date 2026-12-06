//
//  QueryField.swift
//  Implace
//
//  Step 1 (design: QueryField): one field on mist, the question in the serif voice, the
//  microphone above the syringe that sends it. The two labels drift in once at the welcome.
//

import SwiftUI

struct QueryFieldView: View {
    @Bindable var model: CounterModel
    var placeholder: String?
    var autoFocus: Bool
    var hintFor: Double
    var reduceMotion: Bool
    var onSubmit: (String) -> Void

    @FocusState private var focused: Bool
    @State private var showHints = false
    @State private var dictation = Dictation()
    private var t: Tr { model.tr }

    private var empty: Bool { model.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    var body: some View {
        HStack(alignment: .center, spacing: Space.s4) {
            TextField(placeholder ?? t.d("placeholder"), text: $model.text, axis: .vertical)
                .font(Typeface.query)
                .foregroundStyle(Ink.ink)
                .lineLimit(1...8)
                .focused($focused)
                .submitLabel(.send)
                .textInputAutocapitalization(.sentences)
                .autocorrectionDisabled(false)
                .accessibilityIdentifier("queryField")
                .onChange(of: model.text) { _, new in
                    // Return sends (the web's Enter); the field never keeps the line break.
                    if new.contains("\n") {
                        model.text = new.replacingOccurrences(of: "\n", with: "")
                        send()
                    }
                }
                .onSubmit(send)

            VStack(spacing: 10) {
                if dictation.available {
                    Button {
                        dictation.listening ? dictation.stop() : dictation.start(lang: model.lang) { model.text = $0 }
                    } label: {
                        MicrophoneIcon()
                            .frame(width: 44, height: 34)
                            .background(dictation.listening ? Ink.glassFog : .clear)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(StaticControlStyle())
                    .overlay(alignment: .top) {
                        WelcomeHint(text: t.d("speak"), visible: showHints, reduceMotion: reduceMotion)
                            .offset(y: -18)
                    }
                    .accessibilityLabel(dictation.listening ? t.d("micStop") : t.d("mic"))
                    .accessibilityIdentifier("mic")
                }
                Button(action: send) {
                    SendSyringeIcon()
                        .frame(width: 44, height: 50)
                        .contentShape(Rectangle())
                }
                .buttonStyle(StaticControlStyle())
                .disabled(empty)
                .overlay(alignment: .top) {
                    WelcomeHint(text: t.d("send"), visible: showHints, reduceMotion: reduceMotion)
                        .offset(y: 44)
                }
                .accessibilityLabel(t.d("send"))
                .accessibilityIdentifier("send")
            }
        }
        .padding(.leading, Space.s6)
        .padding(.trailing, Space.s3)
        .padding(.vertical, Space.s4)
        .frame(minHeight: 92)
        .glass()
        .onAppear {
            if autoFocus { DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { focused = true } }
        }
        .task(id: hintFor) {
            showHints = false
            guard hintFor > 0 else { return }
            try? await Task.sleep(for: .milliseconds(300))
            guard !Task.isCancelled else { return }
            showHints = true
            try? await Task.sleep(for: .seconds(hintFor))
            guard !Task.isCancelled else { return }
            showHints = false
        }
        .onDisappear { dictation.stop() }
    }

    private func send() {
        let question = model.text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !question.isEmpty else { return }
        dictation.stop()
        onSubmit(question)
    }
}

/// The control glyph keeps its rest pose while SwiftUI handles the tap and accessibility.
struct StaticControlStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View { configuration.label }
}

private struct WelcomeHint: View {
    var text: String
    var visible: Bool
    var reduceMotion: Bool

    var body: some View {
        Text(text)
            .font(Typeface.text(13))
            .foregroundStyle(Ink.muted)
            .fixedSize()
            .opacity(visible ? 1 : 0)
            .blur(radius: visible || reduceMotion ? 0 : 2)
            .offset(y: visible || reduceMotion ? 0 : 9)
            .animation(.easeInOut(duration: reduceMotion ? 0.17 : 0.38), value: visible)
            .allowsHitTesting(false)
            .accessibilityHidden(true)
    }
}

/// Step 0: the name types itself, holds, erases; a tap skips (design: Splash).
struct SplashView: View {
    var reduceMotion: Bool
    var onDone: () -> Void
    @State private var shown = 0
    @State private var caretOn = true
    private let word = Array("Implace")

    var body: some View {
        HStack(spacing: 0) {
            Text(String(word.prefix(shown)))
                .font(Typeface.wordmark)
                .foregroundStyle(Ink.ink)
            Rectangle().fill(Ink.glass).frame(width: 6, height: 104)
                .opacity(caretOn ? 1 : 0)
                .padding(.leading, 4)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .contentShape(Rectangle())
        .onTapGesture { onDone() }
        .task {
            if reduceMotion { onDone(); return }
            try? await Task.sleep(for: .milliseconds(450))
            for i in 1...word.count {
                shown = i
                try? await Task.sleep(for: .milliseconds(110))
            }
            try? await Task.sleep(for: .milliseconds(900))
            for i in stride(from: word.count - 1, through: 0, by: -1) {
                shown = i
                try? await Task.sleep(for: .milliseconds(45))
            }
            try? await Task.sleep(for: .milliseconds(250))
            onDone()
        }
        .accessibilityIdentifier("splash")
    }
}

/// Sign-in uses the same padlock glyph as the web's sign-in field.
struct SignInView: View {
    @Bindable var model: CounterModel
    @State private var login = ""
    @State private var password = ""
    @FocusState private var field: Int?
    private var t: Tr { model.tr }

    var body: some View {
        VStack(alignment: .leading, spacing: Space.s3) {
            if let error = errorText {
                Text(error).font(Typeface.bodySm).foregroundStyle(Ink.ink)
                    .accessibilityIdentifier("signInError")
            }
            HStack(spacing: Space.s4) {
                VStack(alignment: .leading, spacing: 6) {
                    TextField(t.d("signin.login"), text: $login)
                        .textContentType(.username)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .focused($field, equals: 0)
                        .submitLabel(.next)
                        .onSubmit { field = 1 }
                        .accessibilityIdentifier("login")
                    SecureField(t.d("signin.password"), text: $password)
                        .textContentType(.password)
                        .focused($field, equals: 1)
                        .submitLabel(.go)
                        .onSubmit(submit)
                        .accessibilityIdentifier("password")
                }
                .font(Typeface.text(24))
                .disabled(model.signBusy)
                Button(action: submit) {
                    SignInLockIcon()
                        .opacity(login.isEmpty || password.isEmpty ? 0.5 : 1)
                        .frame(width: 44, height: 48)
                        .contentShape(Rectangle())
                }
                .buttonStyle(StaticControlStyle())
                .disabled(model.signBusy)
                .accessibilityLabel(t.d("signin.submit"))
                .accessibilityIdentifier("signInSubmit")
            }
            .padding(.leading, Space.s6).padding(.trailing, Space.s3).padding(.vertical, Space.s4)
            .glass()
            if model.signBusy {
                Text(t.d("signin.checking")).font(Typeface.caption).foregroundStyle(Ink.muted)
            }
        }
        .frame(maxWidth: Space.field)
        .onAppear { DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { field = 0 } }
        .onChange(of: model.signBusy) { was, busy in
            guard was, !busy, model.signError == nil, model.signedIn else { return }
            field = nil
            password = ""
            model.unlocked()
        }
    }

    private var errorText: String? {
        switch model.signError {
        case .failed: t.d("signin.failed")
        case .expired: t.d("signin.expired")
        case .tooMany:
            (model.retryAfter ?? 0) > 0 ? t.d("signin.tooMany", ["n": model.retryAfter!]) : t.d("signin.tooManyLater")
        case nil: nil
        }
    }

    private func submit() {
        guard !login.isEmpty, !password.isEmpty, !model.signBusy else { return }
        Task { await model.signIn(login: login.trimmingCharacters(in: .whitespaces), password: password) }
    }
}
