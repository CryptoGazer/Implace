//
//  Theme.swift
//  Implace
//
//  The design tokens of Timur's Implace design system (docs/design/implace/tokens.json, the app's
//  implace-tokens.css): paper 0.8 warm, the 'geheilt II' palette (one spruce-green pigment built
//  like a cobalt, greys in its own hue), no lines or frames, sharp corners, air between groups.
//  Fonts: Jost for names, interface and numbers; Source Serif 4 for the voice (pair A).
//

import CoreText
import SwiftUI

extension Color {
    init(hex: UInt32, opacity: Double = 1) {
        self.init(
            .sRGB, red: Double((hex >> 16) & 0xFF) / 255, green: Double((hex >> 8) & 0xFF) / 255,
            blue: Double(hex & 0xFF) / 255, opacity: opacity)
    }
}

enum Ink {
    static let paper = Color(hex: 0xF6F3ED)
    static let mist = Color(hex: 0xEAEFEE)
    static let mistStrong = Color(hex: 0xDEE6E4)
    static let barrel = Color(hex: 0xDEE9E6)
    static let ink = Color(hex: 0x0B0F0E)
    static let soft = Color(hex: 0x38413F)
    static let muted = Color(hex: 0x56625F)
    static let disabled = Color(hex: 0xA4AEAB)
    static let glass = Color(hex: 0x156757)
    static let glass3 = Color(hex: 0x1B7A67)
    static let glassInk = Color(hex: 0x0F5345)
    static let glassDeep = Color(hex: 0x083D32)
    static let glassFog = Color(hex: 0xC8E2DA)
    static let murky = Color(hex: 0x9EAAA7)

    static let uiPaper = UIColor(red: 0xF6 / 255, green: 0xF3 / 255, blue: 0xED / 255, alpha: 1)
}

enum Space {
    static let s1: CGFloat = 4
    static let s2: CGFloat = 8
    static let s3: CGFloat = 12
    static let s4: CGFloat = 16
    static let s6: CGFloat = 24
    static let s8: CGFloat = 32
    static let s12: CGFloat = 48
    static let s16: CGFloat = 64
    static let s24: CGFloat = 96
    /// The question field's width and the answer's (design: measure-field, measure-answer).
    static let field: CGFloat = 720
    static let answer: CGFloat = 1040
}

/// The type scale of the tokens, in points (the web's px at 1:1, which on an 11" iPad reads like
/// the design's laptop screen at arm's length).
enum Typeface {
    static func display(_ size: CGFloat, _ weight: Font.Weight) -> Font { Fonts.jost(size, weight) }
    static func text(_ size: CGFloat, _ weight: Font.Weight = .regular, italic: Bool = false) -> Font {
        Fonts.serif(size, weight, italic: italic)
    }

    static let wordmark = display(112, .heavy)
    static let title = display(40, .bold)
    static let heading = display(26, .bold)
    static let vaccineName = display(20, .bold)
    static let status = display(15, .semibold)
    static let control = display(17, .medium)
    static let uiLabel = display(14, .semibold)
    static let yearCenter = display(60, .bold)
    static let clockMonth = display(30, .semibold)
    static let day = display(22, .medium)
    static let query = text(26)
    static let lead = text(22)
    static let question = text(22, .medium)
    static let body = text(17)
    static let bodySm = text(15)
    static let quote = text(16, italic: true)
    static let caption = text(13)
}

enum Fonts {
    /// The web app's own font files (latin subsets of the Google Fonts it loads), registered once.
    static func register() {
        for name in ["Jost", "SourceSerif4", "SourceSerif4-Italic"] {
            guard let url = Bundle.main.url(forResource: name, withExtension: "woff2") else { continue }
            CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil)
        }
    }

    private static let jostNames: [Font.Weight: String] = [
        .regular: "Jost-Regular", .medium: "JostRoman-Medium", .semibold: "JostRoman-SemiBold",
        .bold: "JostRoman-Bold", .heavy: "JostRoman-ExtraBold", .black: "JostRoman-ExtraBold",
    ]
    private static let serifNames: [Font.Weight: String] = [
        .light: "SourceSerif4Roman-Light", .regular: "SourceSerif4Roman-Regular", .medium: "SourceSerif4Roman-Medium",
        .semibold: "SourceSerif4Roman-SemiBold", .bold: "SourceSerif4Roman-Bold",
    ]
    private static let italicNames: [Font.Weight: String] = [
        .regular: "SourceSerif4Italic-Italic", .medium: "SourceSerif4Italic-Medium", .semibold: "SourceSerif4Italic-SemiBold",
    ]

    static func jost(_ size: CGFloat, _ weight: Font.Weight) -> Font {
        .custom(jostNames[weight] ?? "Jost-Regular", fixedSize: size)
    }

    static func serif(_ size: CGFloat, _ weight: Font.Weight, italic: Bool) -> Font {
        let name = italic ? (italicNames[weight] ?? "SourceSerif4Italic-Italic") : (serifNames[weight] ?? "SourceSerif4Roman-Regular")
        return .custom(name, fixedSize: size)
    }

    static func uiSerif(_ size: CGFloat) -> UIFont {
        UIFont(name: "SourceSerif4Roman-Regular", size: size) ?? .systemFont(ofSize: size)
    }

    static func uiJost(_ size: CGFloat, _ weight: Font.Weight = .medium) -> UIFont {
        UIFont(name: jostNames[weight] ?? "Jost-Regular", size: size) ?? .systemFont(ofSize: size)
    }
}

/// A borderless tile on mist (design: im-tile): the design's only button shape besides text buttons.
struct TileStyle: ButtonStyle {
    var primary = false
    /// im-tile: min-height 48, padding 12 / 16; pressed 0.98; chosen glass ink; the others dimmed.
    var minHeight: CGFloat = 48
    var horizontalPadding: CGFloat = Space.s4
    var chosen = false
    var dim = false

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(Typeface.control)
            .foregroundStyle(primary ? Ink.paper : Ink.ink)
            .foregroundStyle(chosen ? Ink.paper : (primary ? Ink.paper : Ink.ink))
            .padding(.horizontal, horizontalPadding)
            .padding(.vertical, Space.s3)
            .frame(minHeight: minHeight)
            .background {
                // Green buttons stay solid; every other tile is glass (Timur, 06.12).
                if primary || chosen { configuration.isPressed && !chosen ? Ink.ink : Ink.glassInk } else { GlassBackground(pressed: configuration.isPressed) }
            }
            .contentShape(Rectangle())
            .scaleEffect(configuration.isPressed ? 0.98 : 1)
            .opacity(dim ? 0.35 : 1)
            .animation(.easeOut(duration: 0.15), value: configuration.isPressed)
            .animation(.easeOut(duration: 0.25), value: dim)
            .animation(.easeOut(duration: 0.2), value: chosen)
    }
}

/// A quiet text button (design: im-textbtn), in the glass ink or muted.
struct TextButtonStyle: ButtonStyle {
    var color: Color = Ink.glassInk

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(Typeface.control)
            .foregroundStyle(configuration.isPressed ? Ink.ink : color)
            .padding(.vertical, 10)
            .padding(.horizontal, 4)
            .contentShape(Rectangle())
    }
}

extension View {
    /// The steps come in like the web's ct-in: from 14 pt below, blurred, fading in.
    func stepTransition() -> some View {
        transition(.asymmetric(
            insertion: .modifier(active: StepInModifier(progress: 0), identity: StepInModifier(progress: 1)),
            removal: .opacity.animation(.easeIn(duration: 0.15))))
    }
}

struct StepInModifier: ViewModifier {
    var progress: Double
    func body(content: Content) -> some View {
        content
            .opacity(progress)
            .offset(y: (1 - progress) * 14)
            .blur(radius: (1 - progress) * 6)
    }
}

/// An icon button that moves only as the design moves it (no system press highlight).
struct StaticControlStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.contentShape(Rectangle())
    }
}
