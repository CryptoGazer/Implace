//
//  Dictation.swift
//  Implace
//
//  The microphone in the question field: Apple's speech recognition in the screen's language
//  (Swiss German, French, Italian; English), on the iPad itself where the language allows it,
//  with the vaccines' names as hints. The web app streams to ElevenLabs Scribe through
//  /api/voice/token instead; on the iPad the system's recogniser needs no server and no key.
//

import AVFoundation
import Observation
import Speech

@Observable
final class Dictation {
    private(set) var listening = false
    var available: Bool { SFSpeechRecognizer.authorizationStatus() != .denied && SFSpeechRecognizer.authorizationStatus() != .restricted }

    @ObservationIgnored private let engine = AVAudioEngine()
    @ObservationIgnored private var request: SFSpeechAudioBufferRecognitionRequest?
    @ObservationIgnored private var task: SFSpeechRecognitionTask?
    @ObservationIgnored private var prefix = ""

    /// The words the recogniser should expect at a pharmacy counter.
    private static let hints = [
        "Grippe", "Gürtelrose", "Herpes zoster", "Shingrix", "Pneumokokken", "Prevenar", "COVID", "RSV", "Arexvy", "Abrysvo",
        "FSME", "Zecken", "Tetanus", "Diphtherie", "Pertussis", "dTpa", "Boostrix", "Impfausweis", "Methotrexat",
        "zona", "pneumocoques", "coqueluche", "encéphalite à tiques", "carnet de vaccination",
        "herpes zoster", "pneumococco", "antinfluenzale", "libretto delle vaccinazioni", "shingles", "pneumococcal",
    ]

    private static func locale(_ lang: Lang) -> Locale {
        switch lang {
        case .de: Locale(identifier: "de-CH")
        case .fr: Locale(identifier: "fr-CH")
        case .it: Locale(identifier: "it-CH")
        case .en: Locale(identifier: "en-GB")
        }
    }

    func start(lang: Lang, onText: @escaping (String) -> Void) {
        guard !listening else { return }
        SFSpeechRecognizer.requestAuthorization { status in
            Task { @MainActor in
                guard status == .authorized else { return }
                AVAudioApplication.requestRecordPermission { granted in
                    Task { @MainActor in
                        guard granted else { return }
                        self.begin(lang: lang, onText: onText)
                    }
                }
            }
        }
    }

    private func begin(lang: Lang, onText: @escaping (String) -> Void) {
        let recognizer = SFSpeechRecognizer(locale: Self.locale(lang))
            ?? SFSpeechRecognizer(locale: Locale(identifier: lang.rawValue))
        guard let recognizer, recognizer.isAvailable else { return }
        let request = SFSpeechAudioBufferRecognitionRequest()
        request.shouldReportPartialResults = true
        request.contextualStrings = Self.hints
        request.addsPunctuation = true
        if recognizer.supportsOnDeviceRecognition { request.requiresOnDeviceRecognition = true }
        self.request = request

        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.record, mode: .measurement, options: .duckOthers)
        try? session.setActive(true, options: .notifyOthersOnDeactivation)

        let input = engine.inputNode
        let format = input.outputFormat(forBus: 0)
        input.removeTap(onBus: 0)
        input.installTap(onBus: 0, bufferSize: 1024, format: format) { buffer, _ in
            request.append(buffer)
        }
        engine.prepare()
        do { try engine.start() } catch { return }
        listening = true
        task = recognizer.recognitionTask(with: request) { [weak self] result, error in
            let text = result?.bestTranscription.formattedString
            let final = result?.isFinal ?? false
            Task { @MainActor in
                guard let self else { return }
                if let text { onText(text) }
                if error != nil || final { self.stop() }
            }
        }
    }

    func stop() {
        guard listening else { return }
        listening = false
        engine.stop()
        engine.inputNode.removeTap(onBus: 0)
        request?.endAudio()
        task?.finish()
        request = nil
        task = nil
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }
}
