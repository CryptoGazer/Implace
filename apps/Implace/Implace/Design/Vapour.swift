//
//  Vapour.swift
//  Implace
//
//  The background texture 'Dampf' (Timur, 06.12: the app's texture, in the background and in the
//  answer's syringes). The Metal shader (Vapour.metal) draws it; this view feeds it as the web's
//  Texture does: the density eases towards each step's TEXTURE_STEPS value (quicker down than up),
//  time speeds up with the density, and on the answer the vapour flows into the syringes in view
//  over 4.2 s, then stays gone until the next question.
//

import MetalKit
import SwiftUI

/// Per step, as the web's TEXTURE_STEPS and TEXTURE_REACH (the vapour uses only these two).
nonisolated struct FogLevel: Equatable, Sendable {
    var density: Double
    var reach: Double

    static func of(_ step: Step) -> FogLevel {
        // The sign-in sits where step 1 sits; a choice where the wheel's age choice sits.
        let key: Step = step == .signIn ? .question : step == .choice ? .birth : step
        let density: [Step: Double] = [
            .splash: 0.04, .question: 0.15, .booklet: 0.21, .birth: 0.3, .thinking: 0.35, .clarify: 0.45,
            .finishing: 0.92, .answer: 0.05,
        ]
        let reach: [Step: Double] = [.question: 0.1, .booklet: 0.17, .birth: 0.24, .thinking: 0.31, .clarify: 0.38, .finishing: 0.45]
        return FogLevel(density: density[key] ?? 0.15, reach: reach[key] ?? 0)
    }
}

/// Where the vapour flows on the answer: the syringes' needle tips, in screen coordinates.
struct SinkKey: PreferenceKey {
    static let defaultValue: [String: CGPoint] = [:]
    static func reduce(value: inout [String: CGPoint], nextValue: () -> [String: CGPoint]) {
        value.merge(nextValue()) { $1 }
    }
}

/// The texture's running state (the web keeps it in `cur`), stepped once per frame.
nonisolated final class VapourClock {
    static let suckSeconds = 4.2
    var time = 12 + 3.7
    var drive = 12 + 3.7
    var density: Double?
    var shape = 0.0
    var reach = 0.0
    var suck = 0.0
    var suckStart: Date?
    var sinks: [Float] = Array(repeating: 0, count: 10)
    var sinkCount = 0
    private var last: Date?

    func step(_ now: Date, target: FogLevel, still: Bool) {
        let dt = last.map { min(0.05, now.timeIntervalSince($0)) } ?? 0.016
        last = now
        guard let d = density else {
            density = target.density
            shape = target.density
            reach = target.reach
            return
        }
        if let start = suckStart {
            let u = min(max(now.timeIntervalSince(start) / Self.suckSeconds, 0), 1)
            suck = u * u * (3 - 2 * u)
            if u >= 1 { suckStart = nil }
        } else {
            // A new question after the answer: the vapour comes back.
            if suck > 0 && target.density > d + 0.02 { suck = 0 }
            let kD = 1 - exp(-dt * (still ? 12 : (target.density < d ? 6 : 2.4)))
            let kS = 1 - exp(-dt * (still ? 12 : (target.density < shape ? 0.8 : 2.4)))
            density = d + (target.density - d) * kD
            shape += (target.density - shape) * kS
            reach += (target.reach - reach) * kD
        }
        if !still {
            time += dt
            drive += dt * (0.4 + 3 * pow(density ?? 0, 1.3))
            if drive > 900 { drive -= 800 }
        }
    }
}

/// The background, drawn by Metal on its own thread (its own display link), so a slow frame never
/// holds up the screen's animations; the shader is compiled on the device at launch, one pixel per
/// point like the web's canvas at one pixel per CSS pixel.
struct VapourView: UIViewRepresentable {
    var level: FogLevel
    /// A new value starts the flow into the sinks (the syringes' needles).
    var absorb: Int
    var sinks: [String: CGPoint]
    var reduceMotion: Bool

    func makeUIView(context: Context) -> VapourLayerView { VapourLayerView() }

    func updateUIView(_ view: VapourLayerView, context: Context) {
        view.engine.set(target: level, still: reduceMotion)
        view.sinks = sinks
        if absorb != view.absorbSeen {
            view.absorbSeen = absorb
            if absorb > 0 && !reduceMotion {
                // Give the cards a moment to lay out, then take the needles in view (up to five).
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { view.startSuck() }
            }
        }
    }
}

final class VapourLayerView: UIView {
    override class var layerClass: AnyClass { CAMetalLayer.self }
    let engine = VapourEngine()
    var sinks: [String: CGPoint] = [:]
    var absorbSeen = 0
    private var thread: Thread?

    init() {
        super.init(frame: .zero)
        isOpaque = false
        backgroundColor = .clear
        isUserInteractionEnabled = false
        let layer = self.layer as! CAMetalLayer
        layer.device = engine.device
        layer.pixelFormat = .bgra8Unorm
        layer.framebufferOnly = true
        layer.isOpaque = false
        layer.contentsScale = 1
        layer.maximumDrawableCount = 3
        engine.layer = layer
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    override func layoutSubviews() {
        super.layoutSubviews()
        let layer = self.layer as! CAMetalLayer
        layer.contentsScale = 1
        layer.drawableSize = CGSize(width: max(1, bounds.width), height: max(1, bounds.height))
        engine.setSize(bounds.size)
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        if window != nil, thread == nil {
            let engine = self.engine
            let t = Thread { engine.runLoop() }
            t.name = "implace.vapour"
            t.qualityOfService = .userInteractive
            thread = t
            t.start()
        } else if window == nil {
            engine.stop()
            thread = nil
        }
    }

    func startSuck() {
        guard let window else { return }
        let frame = convert(bounds, to: window)
        guard frame.width > 0, frame.height > 0 else { return }
        let inView = sinks.values
            .filter { $0.y > frame.minY - 20 && $0.y < frame.maxY + 20 }
            .sorted { ($0.y, $0.x) < ($1.y, $1.x) }
            .prefix(5)
        guard !inView.isEmpty else { return }
        var flat: [Float] = []
        for p in inView {
            flat.append(Float((p.x - frame.minX) / frame.width))
            flat.append(Float(1 - (p.y - frame.minY) / frame.height))
        }
        engine.suck(flat + Array(repeating: 0, count: 10 - flat.count), count: inView.count)
    }
}

/// Runs on the vapour's own thread: steps the clock and draws one frame per display refresh.
nonisolated final class VapourEngine: NSObject, @unchecked Sendable {
    let device = MTLCreateSystemDefaultDevice()
    private var queue: MTLCommandQueue?
    private var pipeline: MTLRenderPipelineState?
    private let lock = NSLock()
    private var target = FogLevel(density: 0.15, reach: 0.1)
    private var still = false
    private var size = CGSize(width: 1, height: 1)
    private var pendingSuck: ([Float], Int)?
    private var running = true
    private var link: CADisplayLink?
    private let clock = VapourClock()
    weak var layer: CAMetalLayer?

    override init() {
        super.init()
        guard let device else { return }
        queue = device.makeCommandQueue()
        do {
            let library = try device.makeLibrary(source: VapourShader.source, options: nil)
            let desc = MTLRenderPipelineDescriptor()
            desc.vertexFunction = library.makeFunction(name: "vapourVertex")
            desc.fragmentFunction = library.makeFunction(name: "vapourFragment")
            desc.colorAttachments[0].pixelFormat = .bgra8Unorm
            pipeline = try device.makeRenderPipelineState(descriptor: desc)
        } catch {
            print("Vapour shader: \(error)")
        }
    }

    func set(target: FogLevel, still: Bool) {
        lock.lock(); self.target = target; self.still = still; lock.unlock()
    }

    func setSize(_ s: CGSize) {
        lock.lock(); size = s; lock.unlock()
    }

    func suck(_ sinks: [Float], count: Int) {
        lock.lock(); pendingSuck = (sinks, count); lock.unlock()
    }

    func stop() {
        lock.lock(); running = false; lock.unlock()
    }

    func runLoop() {
        let link = CADisplayLink(target: self, selector: #selector(frame(_:)))
        link.preferredFrameRateRange = CAFrameRateRange(minimum: 30, maximum: 60, preferred: 60)
        link.add(to: .current, forMode: .default)
        self.link = link
        while true {
            lock.lock(); let go = running; lock.unlock()
            if !go { break }
            _ = RunLoop.current.run(mode: .default, before: Date().addingTimeInterval(0.25))
        }
        link.invalidate()
    }

    @objc private func frame(_ link: CADisplayLink) {
        lock.lock()
        let target = self.target, still = self.still, size = self.size, suck = pendingSuck
        pendingSuck = nil
        lock.unlock()
        if let (sinks, count) = suck {
            clock.sinks = sinks
            clock.sinkCount = count
            clock.suck = 0
            clock.suckStart = Date()
        }
        clock.step(Date(), target: target, still: still)
        // Reduced motion: a still picture, a few times a second is plenty.
        if still && link.preferredFrameRateRange.maximum > 4 {
            link.preferredFrameRateRange = CAFrameRateRange(minimum: 2, maximum: 4, preferred: 4)
        } else if !still && link.preferredFrameRateRange.maximum < 60 {
            link.preferredFrameRateRange = CAFrameRateRange(minimum: 30, maximum: 60, preferred: 60)
        }
        guard let layer, let pipeline, let queue, let drawable = layer.nextDrawable(),
              let buffer = queue.makeCommandBuffer() else { return }
        let pass = MTLRenderPassDescriptor()
        pass.colorAttachments[0].texture = drawable.texture
        pass.colorAttachments[0].loadAction = .clear
        pass.colorAttachments[0].clearColor = MTLClearColor(red: 0, green: 0, blue: 0, alpha: 0)
        pass.colorAttachments[0].storeAction = .store
        guard let encoder = buffer.makeRenderCommandEncoder(descriptor: pass) else { return }
        var u: [Float] = [
            Float(size.width), Float(size.height), Float(clock.time), Float(clock.drive),
            Float(clock.density ?? target.density), Float(clock.shape), Float(clock.reach), 3.7,
            Float(clock.suck), Float(clock.sinkCount),
        ]
        u += clock.sinks
        u += Self.rgb(0xC8E2DA) + Self.rgb(0x156757) + Self.rgb(0x083D32)
        encoder.setRenderPipelineState(pipeline)
        encoder.setFragmentBytes(&u, length: u.count * MemoryLayout<Float>.stride, index: 0)
        encoder.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
        encoder.endEncoding()
        buffer.present(drawable)
        buffer.commit()
    }

    private static func rgb(_ hex: UInt32) -> [Float] {
        [Float((hex >> 16) & 0xFF) / 255, Float((hex >> 8) & 0xFF) / 255, Float(hex & 0xFF) / 255]
    }
}

/// Timur's 'Dampf', ported line by line from the design system's WebGL shader (implace.js,
/// Texture FRAG, the uVapor branch): dense uneven vapour, swirling clouds drawn with a fixed
/// grain, thicker and higher as the answer nears; on the answer it flows towards the syringes.
nonisolated enum VapourShader {
    static let source = """
    #include <metal_stdlib>
    using namespace metal;

    struct VOut { float4 pos [[position]]; };

    vertex VOut vapourVertex(uint vid [[vertex_id]]) {
        float2 p = float2(float((vid << 1) & 2), float(vid & 2));
        VOut o;
        o.pos = float4(p * 2.0 - 1.0, 0.0, 1.0);
        return o;
    }

    static float hash2(float2 p) {
        p = fract(p * float2(123.34, 456.21));
        p += dot(p, p + 45.32);
        return fract(p.x * p.y);
    }
    static float noise2(float2 p) {
        float2 i = floor(p);
        float2 f = fract(p);
        float2 u = f * f * (3.0 - 2.0 * f);
        return mix(mix(hash2(i), hash2(i + float2(1.0, 0.0)), u.x), mix(hash2(i + float2(0.0, 1.0)), hash2(i + float2(1.0, 1.0)), u.x), u.y);
    }
    static float fbm4(float2 p) {
        float v = 0.0; float a = 0.5; float2x2 m = float2x2(float2(1.6, 1.2), float2(-1.2, 1.6));
        for (int i = 0; i < 4; i++) { v += a * noise2(p); p = m * p; a *= 0.5; }
        return v;
    }
    static float fbm3(float2 p) {
        float v = 0.0; float a = 0.5; float2x2 m = float2x2(float2(1.6, 1.2), float2(-1.2, 1.6));
        for (int i = 0; i < 3; i++) { v += a * noise2(p); p = m * p; a *= 0.5; }
        return v / 0.875;
    }

    // u: 0 resX, 1 resY, 2 time, 3 drive, 4 density, 5 shape, 6 reach, 7 seed, 8 suck, 9 sinkN,
    // 10..19 five sinks (x, y up, 0..1), 20..22 fog, 23..25 mid, 26..28 deep
    fragment float4 vapourFragment(VOut in [[stage_in]], constant float *u [[buffer(0)]]) {
        float2 res = float2(u[0], u[1]);
        float2 frag0 = float2(in.pos.x, res.y - in.pos.y);   // y up from the bottom edge, as GL
        float asp = res.x / res.y;
        float2 pp = float2(frag0.x / res.x * asp, frag0.y / res.y);
        float2 disp = float2(0.0);
        float near = 9.0;
        float suck = u[8];
        int sinkN = int(u[9]);
        if (suck > 0.0 && sinkN > 0) {
            float2 acc = float2(0.0);
            float wsum = 0.0;
            for (int i = 0; i < 5; i++) {
                if (i >= sinkN) break;
                float2 d = float2(u[10 + 2 * i] * asp, u[11 + 2 * i]) - pp;
                float dl = length(d) + 1e-3;
                near = min(near, dl);
                float w = 1.0 / (dl * dl + 0.02);
                acc += w * d / dl;
                wsum += w;
            }
            float2 dir = acc / max(wsum, 1e-4);
            float2 perp = float2(-dir.y, dir.x);
            disp = (dir + perp * 0.45 * sin(suck * 3.0 + pp.x * 2.3 + pp.y * 1.7)) * suck * 0.9;
        }
        float fadeS = (1.0 - smoothstep(0.5, 1.0, suck)) * smoothstep(0.0, 0.03 + 0.4 * suck, near);
        float2 frag = frag0 - disp * res.y;
        float2 uv = frag / res;
        float amount = clamp(u[4], 0.0, 1.0);
        float level = min(0.06 + 0.42 * u[5], 0.6);
        float top = level + 0.22 + 0.5 * u[6];
        if (uv.y > top + 0.25) { return float4(0.0); }
        float seed = u[7];
        float2 p = float2(uv.x * asp, uv.y) * 1.5 + seed;
        float tv = u[2] * 0.05 + u[3] * 0.035;
        float2 q = float2(fbm3(p + float2(0.0, tv)), fbm3(p + float2(5.2, 1.3) - float2(tv * 0.7, 0.0))) * 0.9375;
        float2 r = float2(fbm3(p + 3.0 * q + float2(1.7, 9.2) + tv * 0.5), fbm3(p + 3.0 * q + float2(8.3, 2.8) - tv * 0.4)) * 0.9375;
        float f = fbm4(p + 3.5 * r);
        float env = 1.0 - smoothstep(top - 0.5, top + 0.08, uv.y + (f - 0.5) * 0.35);
        float body = smoothstep(0.32 + 0.12 * (1.0 - amount), 0.78, f) * env;
        body *= 0.6 + 0.4 * smoothstep(0.0, 0.07, abs(r.x - 0.52));
        float dens = body * (0.45 + 0.75 * amount);
        dens *= fadeS;
        float g = hash2(floor(frag0) + seed);
        float a = clamp(dens * 1.25 + (g - 0.5) * 0.7 * smoothstep(0.02, 0.5, dens), 0.0, 1.0) * smoothstep(0.03, 0.12, dens);
        float3 fog = float3(u[20], u[21], u[22]);
        float3 mid = float3(u[23], u[24], u[25]);
        float3 deep = float3(u[26], u[27], u[28]);
        float3 col = mix(fog, mix(mid, deep, smoothstep(0.55, 0.95, f)), smoothstep(0.1, 0.6, dens));
        return float4(col * a, a);
    }
    """
}

/// Glass (Timur, 06.12, the lab's "1.5x"): the mist blocks a little see-through, the vapour
/// blurred behind them, a hairline of light on top. The tint is darker than mist so the block
/// keeps the matte block's lightness over the paper. Sharp corners, no frame.
struct GlassBackground: View {
    var pressed = false

    /// mist 94 % + ink-muted 6 %, at 46 % (the web's color-mix); pressed: mist-strong at 60 %.
    static let tint = Color(hex: 0xE1E7E5)

    var body: some View {
        ZStack {
            Rectangle().fill(.ultraThinMaterial)
            Rectangle().fill(pressed ? Ink.mistStrong.opacity(0.6) : Self.tint.opacity(0.46))
        }
        .overlay(alignment: .top) { Rectangle().fill(Color.white.opacity(0.6)).frame(height: 1) }
        .overlay { Rectangle().strokeBorder(Color.white.opacity(0.22), lineWidth: 1) }
        .environment(\.colorScheme, .light)
    }
}

extension View {
    func glass(pressed: Bool = false) -> some View { background(GlassBackground(pressed: pressed)) }
}
