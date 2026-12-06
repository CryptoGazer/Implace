//
//  Native.swift
//  Implace
//
//  The few words only the iPad needs (the web drops a file where the iPad scans a page), in the
//  four languages of the counter. Everything else comes from the web app's own messages.
//

import Foundation

enum Native {
    private static let words: [String: [Lang: String]] = [
        "scanTitle": [
            .de: "Impfausweis fotografieren", .fr: "Photographier le carnet de vaccination",
            .it: "Fotografare il libretto delle vaccinazioni", .en: "Photograph the vaccination booklet",
        ],
        "scanHint": [
            .de: "Seiten mit der Kamera scannen oder Fotos wählen – bis 12 Seiten.",
            .fr: "Scanner les pages avec la caméra ou choisir des photos – jusqu’à 12 pages.",
            .it: "Scansionare le pagine con la fotocamera o scegliere delle foto – fino a 12 pagine.",
            .en: "Scan the pages with the camera or choose photos – up to 12 pages.",
        ],
        "scan": [.de: "Scannen", .fr: "Scanner", .it: "Scansiona", .en: "Scan"],
        "photos": [.de: "Aus Fotos wählen", .fr: "Choisir dans Photos", .it: "Scegli da Foto", .en: "Choose from Photos"],
        "pages": [.de: "{n} Seite(n)", .fr: "{n} page(s)", .it: "{n} pagina/e", .en: "{n} page(s)"],
        "retakeTitle": [.de: "Foto {n} neu aufnehmen", .fr: "Reprendre la photo {n}", .it: "Rifare la foto {n}", .en: "Retake photo {n}"],
        "typeKeys": [
            .de: "Zeilenschalter – neue Zeile · Spritze – senden", .fr: "Retour – nouvelle ligne · seringue – envoyer",
            .it: "Invio – nuova riga · siringa – inviare", .en: "Return – new line · syringe – send",
        ],
        "typeDate": [.de: "Datum eintippen", .fr: "Saisir la date", .it: "Inserire la data", .en: "Type the date"],
        "dictationDenied": [
            .de: "Diktieren ist nicht erlaubt: Einstellungen › Implace › Mikrofon und Spracherkennung.",
            .fr: "Dictée non autorisée : Réglages › Implace › Micro et Reconnaissance vocale.",
            .it: "Dettatura non consentita: Impostazioni › Implace › Microfono e Riconoscimento vocale.",
            .en: "Dictation is not allowed: Settings › Implace › Microphone and Speech Recognition.",
        ],
    ]

    static func text(_ key: String, _ lang: Lang, _ values: [String: Any] = [:]) -> String {
        var s = words[key]?[lang] ?? words[key]?[.de] ?? key
        for (k, v) in values { s = s.replacingOccurrences(of: "{\(k)}", with: "\(v)") }
        return s
    }
}
