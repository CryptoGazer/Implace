//
//  BookletViews.swift
//  Implace
//
//  Step 1.5, the vaccination booklet. On the iPad the pages are scanned with the camera (VisionKit's
//  document scanner finds the page, straightens it and takes up to 12 in a row), chosen from Photos
//  or dropped from another app; or the vaccinations are typed. Then the design's BookletNotice when
//  something could not be read, and EntryCheck for every entry the reader was unsure of.
//

import PhotosUI
import SwiftUI
import UniformTypeIdentifiers
import VisionKit

struct BookletStep: View {
    @Bindable var model: CounterModel
    @State private var scanning = false
    @State private var picking = false
    @State private var picked: [PhotosPickerItem] = []
    @State private var retakeAt = 0
    @State private var enterStart: Date?
    @Environment(\.accessibilityReduceMotion) private var systemReduceMotion
    private var reduceMotion: Bool { systemReduceMotion || Config.uiTesting }
    @State private var retaking = false
    private var t: Tr { model.tr }

    var body: some View {
        VStack(spacing: Space.s6) {
            Text(model.question)
                .font(Typeface.body).foregroundStyle(Ink.soft)
                .multilineTextAlignment(.center)
                .frame(maxWidth: Space.field)
                .accessibilityIdentifier("asked")

            if model.confirming, let entry = model.currentCheck {
                EntryCheckView(model: model, entry: entry)
            } else if model.typingOpen {
                VStack(alignment: .leading, spacing: Space.s3) {
                    BookletTextView(model: model) { typed in Task { await model.submitTyped(typed) } }
                    Text(t("counter.text.patientHint")).font(Typeface.caption).foregroundStyle(Ink.soft)
                    Button(t("counter.text.skip")) { model.continueRead() }
                        .buttonStyle(TextButtonStyle())
                        .accessibilityIdentifier("typedSkip")
                }
                .frame(maxWidth: Space.field)
            } else if let notice = model.notice {
                BookletNoticeView(model: model, warnings: notice) { n in
                    retakeAt = n
                    retaking = true
                }
            } else {
                drop
            }

            if !model.reading && !model.typingOpen && !model.confirming && model.notice == nil {
                Button(t("counter.typeBooklet")) { model.openTyping() }
                    .buttonStyle(TextButtonStyle())
                    .accessibilityIdentifier("typeBooklet")
            }
        }
        .fullScreenCover(isPresented: $scanning) {
            DocumentScanner { pages in
                scanning = false
                if !pages.isEmpty { Task { await model.readPhotos(pages) } }
            }
            .ignoresSafeArea()
        }
        .photosPicker(isPresented: $picking, selection: $picked, maxSelectionCount: 12, matching: .images)
        .onChange(of: picked) { _, items in
            guard !items.isEmpty else { return }
            picked = []
            Task {
                let pages = await BookletImages.load(items)
                await model.readPhotos(pages)
            }
        }
        .confirmationDialog(Native.text("retakeTitle", model.lang, ["n": retakeAt]), isPresented: $retaking, titleVisibility: .visible) {
            Button(Native.text("scan", model.lang)) { retakeScan = true }
            Button(Native.text("photos", model.lang)) { retakePick = true }
        }
        .fullScreenCover(isPresented: $retakeScan) {
            DocumentScanner { pages in
                retakeScan = false
                if let first = pages.first { model.retake(retakeAt, with: first) }
            }
            .ignoresSafeArea()
        }
        .photosPicker(isPresented: $retakePick, selection: $retakePicked, maxSelectionCount: 1, matching: .images)
        .onChange(of: retakePicked) { _, items in
            guard !items.isEmpty else { return }
            retakePicked = []
            Task {
                if let first = await BookletImages.load(items).first { model.retake(retakeAt, with: first) }
            }
        }
    }

    @State private var retakeScan = false
    @State private var retakePick = false
    @State private var retakePicked: [PhotosPickerItem] = []

    /// The drop zone (design: BookletDrop), with the iPad's two ways in: scanner and Photos.
    private var drop: some View {
        VStack(spacing: Space.s4) {
            VStack(spacing: Space.s3) {
                BookletIcon().frame(width: 48, height: 48)
                    .modifier(ZoneLineIn(start: enterStart, delay: 0.55))
                if model.reading {
                    Text(t.d("reading")).font(Typeface.heading).foregroundStyle(Ink.ink)
                    ThinkingView(label: t.d("reading"), reduceMotion: false)
                    Text(Native.text("pages", model.lang, ["n": model.photoCount])).font(Typeface.bodySm).foregroundStyle(Ink.soft)
                } else {
                    Text(Native.text("scanTitle", model.lang)).font(Typeface.heading).foregroundStyle(Ink.ink)
                        .multilineTextAlignment(.center)
                        .modifier(ZoneLineIn(start: enterStart, delay: 0.65))
                    Text(Native.text("scanHint", model.lang)).font(Typeface.bodySm).foregroundStyle(Ink.soft)
                        .multilineTextAlignment(.center)
                        .modifier(ZoneLineIn(start: enterStart, delay: 0.75))
                    HStack(spacing: Space.s3) {
                        Button {
                            scanning = true
                        } label: {
                            Label(Native.text("scan", model.lang), systemImage: "doc.viewfinder")
                        }
                        .buttonStyle(TileStyle(primary: true))
                        .disabled(!DocumentScanner.isSupported)
                        .accessibilityIdentifier("scanBooklet")
                        Button {
                            picking = true
                        } label: {
                            Label(Native.text("photos", model.lang), systemImage: "photo.on.rectangle")
                        }
                        .buttonStyle(TileStyle())
                        .accessibilityIdentifier("pickPhotos")
                    }
                    .padding(.top, Space.s2)
                    .modifier(ZoneLineIn(start: enterStart, delay: 0.85))
                }
            }
            .padding(.vertical, Space.s12)
            .padding(.horizontal, Space.s6)
            .frame(maxWidth: Space.field, minHeight: 260)
            .frame(maxWidth: Space.field)
            .modifier(ZoneEntrance(start: enterStart, question: model.question))
            .background { GlassBackground().modifier(ZoneOpen(start: enterStart)) }
            .dropDestination(for: Data.self) { items, _ in
                let pages = items.compactMap { BookletImages.jpeg($0) }
                guard !pages.isEmpty else { return false }
                Task { await model.readPhotos(Array(pages.prefix(12))) }
                return true
            }

            HStack {
                Spacer()
                Button(t.d("skip")) { model.skipBooklet() }
                    .buttonStyle(TextButtonStyle())
                    .disabled(model.reading)
                    .accessibilityIdentifier("skipBooklet")
            }
            .frame(maxWidth: Space.field)
            .modifier(ZoneFadeIn(start: enterStart, delay: 1.0, duration: 0.3))
        }
        .onAppear {
            if model.dropEnter && !reduceMotion && enterStart == nil { enterStart = Date() }
        }
    }
}

// MARK: - «Импульс по плашке» (Implace_05 "Переход", implace.css im-drop-*)

private let fieldHeight: CGFloat = 128
private let zoneTotal = 1.3

/// The plate opens downward from the question field's height (128 pt): .5 s cubic-bezier(.5,0,.2,1) from .35 s.
private struct ZoneOpen: ViewModifier {
    var start: Date?
    func body(content: Content) -> some View {
        if let start {
            TimelineView(.animation(paused: Date().timeIntervalSince(start) > zoneTotal)) { tl in
                let p = Motion.progress(tl.date.timeIntervalSince(start), delay: 0.35, duration: 0.5, CubicBezier(0.5, 0, 0.2, 1))
                content.mask {
                    GeometryReader { g in
                        Rectangle().frame(height: fieldHeight + (g.size.height - fieldHeight) * p)
                            .frame(maxHeight: .infinity, alignment: .top)
                    }
                }
            }
        } else {
            content
        }
    }
}

/// The plate's content stays inside the opening plate; the question wipes away behind a light band
/// that sweeps the plate right to left (.6 s cubic-bezier(.5,0,.5,1)).
private struct ZoneEntrance: ViewModifier {
    var start: Date?
    var question: String

    func body(content: Content) -> some View {
        if let start {
            TimelineView(.animation(paused: Date().timeIntervalSince(start) > zoneTotal)) { tl in
                let t = tl.date.timeIntervalSince(start)
                let open = Motion.progress(t, delay: 0.35, duration: 0.5, CubicBezier(0.5, 0, 0.2, 1))
                let sweep = Motion.clamp01(t / 0.6)
                let wipe = CubicBezier(0.5, 0, 0.5, 1)(sweep)
                content
                    .mask {
                        GeometryReader { g in
                            Rectangle().frame(height: fieldHeight + (g.size.height - fieldHeight) * open)
                                .frame(maxHeight: .infinity, alignment: .top)
                        }
                    }
                    .overlay(alignment: .topLeading) {
                        GeometryReader { g in
                            ZStack(alignment: .topLeading) {
                                // the question, wiped away from the right (clip-path inset(0 100% 0 0))
                                Text(question)
                                    .font(Typeface.query).foregroundStyle(Ink.ink)
                                    .lineLimit(1).truncationMode(.tail)
                                    .frame(width: max(0, g.size.width - Space.s6 - 84), height: fieldHeight, alignment: .leading)
                                    .mask(alignment: .leading) {
                                        Rectangle().frame(width: max(0, (g.size.width - Space.s6 - 84) * (1 - wipe)))
                                    }
                                    .offset(x: Space.s6)
                                // the band: 34 pt of light, from the right edge to past the left one
                                if t < 0.6 {
                                    Rectangle().fill(Color.white.opacity(0.6))
                                        .frame(width: 34, height: fieldHeight)
                                        .offset(x: Motion.lerp(g.size.width - 34, -34, wipe))
                                        .opacity(Motion.keyframes(sweep, [(0, 0), (0.1, 1), (0.9, 1), (1, 0)], .linear))
                                }
                            }
                        }
                        .allowsHitTesting(false)
                    }
            }
        } else {
            content
        }
    }
}

/// The zone's lines come in one by one: from 6 pt lower and transparent, .35 s ease.
private struct ZoneLineIn: ViewModifier {
    var start: Date?
    var delay: Double
    func body(content: Content) -> some View {
        if let start {
            TimelineView(.animation(paused: Date().timeIntervalSince(start) > zoneTotal)) { tl in
                let p = Motion.progress(tl.date.timeIntervalSince(start), delay: delay, duration: 0.35)
                content.opacity(p).offset(y: (1 - p) * 6)
            }
        } else {
            content
        }
    }
}

private struct ZoneFadeIn: ViewModifier {
    var start: Date?
    var delay: Double
    var duration: Double
    func body(content: Content) -> some View {
        if let start {
            TimelineView(.animation(paused: Date().timeIntervalSince(start) > zoneTotal)) { tl in
                content.opacity(Motion.progress(tl.date.timeIntervalSince(start), delay: delay, duration: duration))
            }
        } else {
            content
        }
    }
}

/// The booklet icon (design: Icon 'booklet').
struct BookletIcon: View {
    var body: some View {
        Canvas { ctx, size in
            let s = size.width / 48
            let r = { (x: Double, y: Double, w: Double, h: Double) in Path(CGRect(x: x * s, y: y * s, width: w * s, height: h * s)) }
            ctx.fill(r(12, 6, 28, 36), with: .color(Ink.glassFog))
            ctx.fill(r(8, 9, 28, 35), with: .color(Ink.glassInk))
            for (y, w) in [(17.0, 18.0), (23, 13), (29, 16)] { ctx.fill(r(13, y, w, 2.4), with: .color(Ink.paper)) }
        }
        .accessibilityHidden(true)
    }
}

/// Typed vaccinations, one per line (design: BookletText). Return = new line; the syringe sends.
struct BookletTextView: View {
    @Bindable var model: CounterModel
    var initial: String = ""
    var hint: String?
    var onSubmit: (String) -> Void
    @State private var text = ""
    @FocusState private var focused: Bool
    private var t: Tr { model.tr }

    var body: some View {
        let typed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        VStack(alignment: .leading, spacing: Space.s2) {
            if let error = model.typeError {
                Text(error).font(Typeface.bodySm).foregroundStyle(Ink.ink).accessibilityIdentifier("typeError")
            }
            Text(hint ?? t.d("booklet.textHint")).font(Typeface.bodySm).foregroundStyle(Ink.soft)
            HStack(alignment: .bottom, spacing: Space.s4) {
                TextField(t.d("booklet.textPlaceholder"), text: $text, axis: .vertical)
                    .font(Typeface.text(20))
                    .lineLimit(3...10)
                    .focused($focused)
                    .disabled(model.typing)
                    .accessibilityIdentifier("bookletText")
                Button {
                    if !typed.isEmpty { onSubmit(typed) }
                } label: {
                    SendSyringeIcon()
                        .frame(width: 44, height: 50).contentShape(Rectangle())
                }
                .buttonStyle(StaticControlStyle())
                .disabled(model.typing || typed.isEmpty)
                .accessibilityLabel(t.d("send"))
                .accessibilityIdentifier("bookletSend")
            }
            .padding(.leading, Space.s6).padding(.trailing, Space.s3).padding(.vertical, Space.s4)
            .glass()
            Text(model.typing ? t.d("booklet.textReading") : Native.text("typeKeys", model.lang))
                .font(Typeface.caption).foregroundStyle(Ink.muted)
                .frame(maxWidth: .infinity, alignment: .trailing)
        }
        .onAppear {
            text = initial
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { focused = true }
        }
    }
}

/// When the booklet was not (fully) read (design: BookletNotice): a) partly — a line per photo,
/// "Neu aufnehmen" for that photo; b) not at all — type the vaccinations first; c) birth date unclear.
struct BookletNoticeView: View {
    @Bindable var model: CounterModel
    var warnings: [String]
    var onRetake: (Int) -> Void
    private var t: Tr { model.tr }

    var body: some View {
        let r = ReadWarnings(warnings, photos: model.photoCount)
        VStack(alignment: .leading, spacing: Space.s6) {
            if r.failed {
                block(head: t.d("booklet.failedHead"), icon: .missing) {
                    ForEach(lines(r), id: \.self) { Text($0).font(Typeface.body).foregroundStyle(Ink.soft) }
                    HStack(spacing: Space.s4) {
                        Button(t.d("booklet.type")) { model.openTyping() }.buttonStyle(TileStyle(primary: true))
                            .accessibilityIdentifier("noticeType")
                        Button(t.d("booklet.otherPhoto")) { model.otherPhoto() }.buttonStyle(TextButtonStyle())
                        Button(t.d("skip")) { model.skipBooklet() }.buttonStyle(TextButtonStyle())
                            .accessibilityIdentifier("noticeSkip")
                    }
                }
            } else if !r.lines.isEmpty {
                block(head: t.d("booklet.partialHead"), icon: nil) {
                    ForEach(r.lines, id: \.n) { line in
                        HStack(spacing: Space.s3) {
                            StatusIcon(status: line.hard ? .missing : .illegible)
                            Text(photoLine(line)).font(Typeface.body).foregroundStyle(Ink.soft)
                            Spacer(minLength: Space.s3)
                            Button(t.d("booklet.retake")) { onRetake(line.n) }.buttonStyle(TextButtonStyle())
                        }
                    }
                    HStack(spacing: Space.s4) {
                        Button(t.d("booklet.typeMissing")) { model.openTyping() }.buttonStyle(TileStyle())
                        if r.date == nil {
                            Button(t.d("booklet.continueRead")) { model.continueRead() }.buttonStyle(TextButtonStyle())
                                .accessibilityIdentifier("noticeContinue")
                        }
                    }
                }
            }
            if let date = r.date, !r.failed {
                block(head: t.d("booklet.dateHead"), icon: .missing) {
                    Text(t.d("booklet.reason.\(date)")).font(Typeface.body).foregroundStyle(Ink.soft)
                    Button(t.d("booklet.toDate")) { model.continueRead() }.buttonStyle(TileStyle(primary: true))
                        .accessibilityIdentifier("noticeToDate")
                }
            }
        }
        .frame(maxWidth: Space.field, alignment: .leading)
    }

    private func lines(_ r: ReadWarnings) -> [String] {
        if !r.whole.isEmpty { return r.whole.map { t.d("booklet.reason.\($0)") } }
        if r.allUnreadable { return [t.d("booklet.reason.all_unreadable")] }
        return r.lines.map(photoLine)
    }

    private func photoLine(_ l: (n: Int, code: String, hard: Bool)) -> String {
        Strings.shared.dHas("booklet.photo.\(l.code)", model.lang) ? t.d("booklet.photo.\(l.code)", ["n": l.n]) : "\(l.code) \(l.n)"
    }

    private func block<C: View>(head: String, icon: CardStatus?, @ViewBuilder content: () -> C) -> some View {
        VStack(alignment: .leading, spacing: Space.s4) {
            HStack(spacing: Space.s3) {
                if let icon { StatusIcon(status: icon) }
                Text(head).font(Typeface.heading).foregroundStyle(Ink.ink)
            }
            content()
        }
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("bookletNotice")
    }
}

/// One entry the reader was unsure of (design: EntryCheck): "Stimmt" / "Unleserlich" / "Korrigieren".
struct EntryCheckView: View {
    @Bindable var model: CounterModel
    var entry: VaccinationRecord
    @State private var correcting = false
    private var t: Tr { model.tr }

    var body: some View {
        let index = max(1, model.checkTotal - model.openChecks + 1)
        let total = max(model.checkTotal, model.openChecks)
        VStack(alignment: .leading, spacing: Space.s4) {
            ForEach(model.checkHistory.suffix(3)) { turn in
                VStack(alignment: .leading, spacing: 2) {
                    Text(turn.question).font(Typeface.bodySm).foregroundStyle(Ink.muted)
                    Text(turn.answer).font(Typeface.status).foregroundStyle(Ink.glassInk)
                }
                .opacity(0.55).blur(radius: 0.3)
            }
            Text(t.d("count", ["i": index, "n": total])).font(Typeface.uiLabel).foregroundStyle(Ink.muted)
            HStack(spacing: Space.s3) {
                StatusIcon(status: Present.doubt(entry) == "date" ? .illegible : .missing)
                Text(t.d("check.doubt.\(Present.doubt(entry))")).font(Typeface.status).foregroundStyle(Ink.ink)
            }
            Text("\(Present.recordLabel(entry, t)) · \(Present.recordDate(entry))")
                .font(Typeface.question).foregroundStyle(Ink.ink)
                .accessibilityIdentifier("checkEntry")
            let written = [entry.productRaw, entry.dateRaw].compactMap { $0 }.joined(separator: " · ")
            if !written.isEmpty {
                Text("\(t.d("check.asWritten")) \(written)").font(Typeface.bodySm).foregroundStyle(Ink.soft)
            }
            if let error = model.typeError, !correcting {
                Text(error).font(Typeface.bodySm).foregroundStyle(Ink.ink)
            }
            if correcting {
                BookletTextView(model: model, initial: written, hint: t.d("check.hint")) { typed in
                    Task {
                        await model.correctEntry(typed)
                        if model.typeError == nil { correcting = false }
                    }
                }
                Button(t.d("check.back")) { correcting = false }.buttonStyle(TextButtonStyle(color: Ink.muted))
            } else {
                Text(t.d("check.question")).font(Typeface.question).foregroundStyle(Ink.ink)
                HStack(spacing: Space.s3) {
                    Button(t.d("check.confirm")) { model.checkEntry(keep: true) }.buttonStyle(TileStyle())
                        .accessibilityIdentifier("checkConfirm")
                    Button(t.d("check.illegible")) { model.checkEntry(keep: false) }.buttonStyle(TileStyle())
                        .accessibilityIdentifier("checkIllegible")
                    Button(t.d("check.correct")) { correcting = true }.buttonStyle(TileStyle())
                        .accessibilityIdentifier("checkCorrect")
                }
            }
        }
        .frame(maxWidth: Space.field, alignment: .leading)
        .id(entry.id)
        .transition(.opacity)
    }
}

/// The scanner (VisionKit): pages straightened and cropped, handed over as JPEGs.
struct DocumentScanner: UIViewControllerRepresentable {
    var onDone: ([Data]) -> Void

    static var isSupported: Bool { VNDocumentCameraViewController.isSupported }

    func makeUIViewController(context: Context) -> VNDocumentCameraViewController {
        let vc = VNDocumentCameraViewController()
        vc.delegate = context.coordinator
        return vc
    }

    func updateUIViewController(_ vc: VNDocumentCameraViewController, context: Context) {}

    func makeCoordinator() -> Coordinator { Coordinator(onDone: onDone) }

    final class Coordinator: NSObject, VNDocumentCameraViewControllerDelegate {
        let onDone: ([Data]) -> Void
        init(onDone: @escaping ([Data]) -> Void) { self.onDone = onDone }

        func documentCameraViewController(_ controller: VNDocumentCameraViewController, didFinishWith scan: VNDocumentCameraScan) {
            let pages = (0..<min(scan.pageCount, 12)).compactMap { BookletImages.jpeg(scan.imageOfPage(at: $0)) }
            onDone(pages)
        }

        func documentCameraViewControllerDidCancel(_ controller: VNDocumentCameraViewController) { onDone([]) }

        func documentCameraViewController(_ controller: VNDocumentCameraViewController, didFailWithError error: Error) { onDone([]) }
    }
}

enum BookletImages {
    /// The longest side at most 2400 px, JPEG 0.85: sharp enough for handwriting, well under 20 MB.
    static func jpeg(_ image: UIImage) -> Data? {
        let maxSide: CGFloat = 2400
        let size = image.size
        let scale = min(1, maxSide / max(size.width, size.height))
        let target = CGSize(width: (size.width * scale).rounded(), height: (size.height * scale).rounded())
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        let resized = UIGraphicsImageRenderer(size: target, format: format).image { _ in
            image.draw(in: CGRect(origin: .zero, size: target))
        }
        return resized.jpegData(compressionQuality: 0.85)
    }

    static func jpeg(_ data: Data) -> Data? { UIImage(data: data).flatMap(jpeg) }

    static func load(_ items: [PhotosPickerItem]) async -> [Data] {
        var pages: [Data] = []
        for item in items.prefix(12) {
            if let data = try? await item.loadTransferable(type: Data.self), let page = jpeg(data) { pages.append(page) }
        }
        return pages
    }
}
