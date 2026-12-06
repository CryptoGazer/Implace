"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { Lang } from "@/components/implace/implace";
import { ApiError, voiceSession } from "@/lib/api";

/*
 * Dictation for the microphone next to the send syringe (PLAN.md §8).
 *
 * ElevenLabs Scribe Realtime first: the API hands out a single-use token (its key stays on the
 * server) and the browser streams the microphone straight to ElevenLabs; the text appears in the
 * field while the pharmacist speaks, vaccine brands spelled right. When voice input is not
 * connected (no key: 503) or ElevenLabs cannot be reached, the browser's own speech recognition
 * takes over (Chrome sends the audio to Google; Firefox has none). Nothing is stored here.
 */

type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onend: (() => void) | null;
  onerror: (() => void) | null;
  start: () => void;
  stop: () => void;
};

const VOICE: Record<Lang, string> = { de: "de-CH", fr: "fr-CH", it: "it-CH", en: "en-GB" };

function engine(): (new () => Recognition) | undefined {
  if (typeof window === "undefined") return undefined;
  const w = window as unknown as {
    SpeechRecognition?: new () => Recognition;
    webkitSpeechRecognition?: new () => Recognition;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
}

// ----------------------------------------------------------------------------- ElevenLabs

const IDLE_MS = 15_000; // no new words for this long: the microphone switches itself off
const START_MS = 6_000; // ElevenLabs must open the session by then, else the browser's recognition
const MAX_PENDING = 100; // chunks of 100 ms kept while the session opens (the first words count)
const RATE = 16_000; // 16-bit mono PCM at this rate, as the API's voice session says

/**
 * The microphone at the audio context's rate (44.1 or 48 kHz) -> 16-bit PCM at `rate`, posted
 * every 100 ms. Each output sample is the mean of the input samples it covers: a plain low-pass
 * against aliasing, enough for speech. Loaded from a Blob, so no file has to be served for it.
 */
const PCM_WORKLET = `
class Pcm16 extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const rate = options.processorOptions.rate;
    this.step = sampleRate / rate;
    this.size = Math.round(rate / 10);
    this.out = new Int16Array(this.size);
    this.n = 0;
    this.t = 0;
    this.sum = 0;
    this.count = 0;
  }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    for (let i = 0; i < ch.length; i++) {
      this.sum += ch[i];
      this.count += 1;
      this.t += 1;
      if (this.t < this.step) continue;
      this.t -= this.step;
      const v = Math.max(-1, Math.min(1, this.sum / this.count));
      this.sum = 0;
      this.count = 0;
      this.out[this.n++] = v < 0 ? v * 0x8000 : v * 0x7fff;
      if (this.n === this.size) {
        this.port.postMessage(this.out.buffer, [this.out.buffer]);
        this.out = new Int16Array(this.size);
        this.n = 0;
      }
    }
    return true;
  }
}
registerProcessor("pcm16", Pcm16);
`;

type Stream = { stop: () => void };

type ScribeMessage = { message_type: string; text?: string; error?: string };

function canStream(): boolean {
  return (
    typeof window !== "undefined" &&
    !!navigator.mediaDevices?.getUserMedia &&
    typeof AudioWorkletNode !== "undefined" &&
    typeof WebSocket !== "undefined"
  );
}

function base64(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(s);
}

/**
 * Opens one ElevenLabs session. Resolves once ElevenLabs has started it; rejects if it cannot
 * (the caller falls back to the browser's recognition). Audio heard while the session opens is
 * kept and sent first, so the pharmacist can speak as soon as the button lights up.
 * `onEnd` fires when the session ends by itself (silence, time limit, an error).
 */
async function scribe(
  ctx: AudioContext,
  lang: Lang,
  onText: (text: string) => void,
  onEnd: () => void,
): Promise<Stream> {
  let mic: MediaStream | undefined;
  let node: AudioWorkletNode | undefined;
  let ws: WebSocket | undefined;
  let idle: number | undefined;
  let ended = false;

  const stop = () => {
    if (ended) return;
    ended = true;
    window.clearInterval(idle);
    if (node) {
      node.port.onmessage = null;
      node.disconnect();
    }
    mic?.getTracks().forEach((track) => track.stop()); // the browser's recording dot goes off
    void ctx.close().catch(() => undefined);
    if (ws) {
      // Nothing reaches the field after a stop (the question may already be sent).
      ws.onmessage = ws.onerror = ws.onclose = null;
      ws.close();
    }
  };
  const end = () => {
    if (ended) return;
    stop();
    onEnd();
  };

  try {
    // Token, microphone and audio worklet at once: each takes a few hundred milliseconds.
    const session = voiceSession(lang);
    session.catch(() => undefined); // awaited below, after the microphone
    const worklet = URL.createObjectURL(new Blob([PCM_WORKLET], { type: "text/javascript" }));
    const loading = ctx.audioWorklet.addModule(worklet).finally(() => URL.revokeObjectURL(worklet));
    loading.catch(() => undefined);
    mic = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    await loading;

    // Recording starts now, before the session is open: the chunks wait until ElevenLabs has
    // started it, so the first words are not lost (the session opens 0.5-1.5 s after the click).
    let started = false;
    const pending: ArrayBuffer[] = [];
    const send = (chunk: ArrayBuffer) =>
      ws?.send(
        JSON.stringify({
          message_type: "input_audio_chunk",
          audio_base_64: base64(chunk),
          commit: false,
          sample_rate: RATE,
        }),
      );
    node = new AudioWorkletNode(ctx, "pcm16", { processorOptions: { rate: RATE } });
    node.port.onmessage = (e: MessageEvent<ArrayBuffer>) => {
      if (started && ws?.readyState === WebSocket.OPEN) send(e.data);
      else if (!started && pending.length < MAX_PENDING) pending.push(e.data);
    };
    ctx.createMediaStreamSource(mic).connect(node);
    node.connect(ctx.destination); // silent (the processor writes no output); connected, it runs
    await ctx.resume();

    const { url, sample_rate } = (await session).data;
    if (sample_rate !== RATE) throw new Error(`voice: the session expects ${sample_rate} Hz`);
    const socket = new WebSocket(url);
    ws = socket;

    // The field shows the closed segments and the one being spoken.
    const committed: string[] = [];
    let partial = "";
    let heard = Date.now();
    const show = () => onText([...committed, partial].join(" ").replace(/\s+/g, " ").trim());

    await new Promise<void>((resolve, reject) => {
      const timer = window.setTimeout(() => reject(new Error("voice: no session")), START_MS);
      const fail = (why: string) => {
        window.clearTimeout(timer);
        if (started) end();
        else reject(new Error(`voice: ${why}`));
      };
      socket.onmessage = (e: MessageEvent<string>) => {
        const m = JSON.parse(e.data) as ScribeMessage;
        if (m.message_type === "session_started") {
          window.clearTimeout(timer);
          started = true;
          heard = Date.now();
          pending.splice(0).forEach(send);
          resolve();
        } else if (m.message_type === "partial_transcript") {
          if (m.text && m.text !== partial) heard = Date.now();
          partial = m.text ?? "";
          show();
        } else if (m.message_type === "committed_transcript") {
          if (m.text) {
            committed.push(m.text);
            heard = Date.now();
          }
          partial = "";
          show();
        } else if (m.error) {
          fail(m.message_type); // auth_error, quota_exceeded, session_time_limit_exceeded...
        }
      };
      socket.onerror = () => fail("socket error");
      socket.onclose = () => fail("closed");
    });

    idle = window.setInterval(() => {
      if (Date.now() - heard > IDLE_MS) end();
    }, 1000);
    return { stop };
  } catch (e) {
    stop();
    throw e;
  }
}

// ----------------------------------------------------------------------------- the hook

/** `onText` gets the whole dictated text so far; nothing arrives after `stop()`. */
export function useDictation(lang: Lang, onText: (text: string) => void) {
  const [listening, setListening] = useState(false);
  // Voice input not connected on this server: the browser's recognition from then on.
  const [streamOff, setStreamOff] = useState(false);
  const rec = useRef<Recognition | null>(null);
  const stream = useRef<Stream | null>(null);
  // Every start and stop begins a new run; late events of an earlier run are dropped.
  const run = useRef(0);
  const supported = !!engine() || (canStream() && !streamOff);

  const stop = useCallback(() => {
    run.current += 1;
    stream.current?.stop();
    stream.current = null;
    rec.current?.stop();
    rec.current = null;
    setListening(false);
  }, []);

  const browser = useCallback(
    (attempt: number) => {
      const Engine = engine();
      if (!Engine) return false;
      const r = new Engine();
      r.lang = VOICE[lang];
      r.interimResults = true;
      r.continuous = true;
      r.onresult = (e) => {
        // stop() makes Chrome deliver one last result: it must not refill a sent question.
        if (run.current !== attempt) return;
        const text = Array.from(e.results, (res) => res[0]?.transcript ?? "").join(" ");
        onText(text.trim());
      };
      r.onend = r.onerror = () => {
        if (run.current === attempt) setListening(false);
      };
      rec.current = r;
      r.start();
      return true;
    },
    [lang, onText],
  );

  const start = useCallback(() => {
    stop();
    const attempt = run.current;
    setListening(true);
    if (!canStream() || streamOff) {
      if (!browser(attempt)) setListening(false);
      return;
    }
    // Created in the click itself: Safari lets an audio context run only from a user gesture.
    const ctx = new AudioContext();
    const ended = () => {
      if (run.current !== attempt) return;
      stream.current = null;
      setListening(false);
    };
    scribe(ctx, lang, (text) => run.current === attempt && onText(text), ended)
      .then((s) => {
        if (run.current === attempt) stream.current = s;
        else s.stop(); // switched off while the session was opening
      })
      .catch((e: unknown) => {
        if (run.current !== attempt) return;
        if (e instanceof ApiError && e.status === 503 && e.message.includes("not connected")) {
          setStreamOff(true);
        }
        // Microphone refused: the browser's recognition would be refused too.
        const refused = e instanceof DOMException && ["NotAllowedError", "SecurityError"].includes(e.name);
        if (refused || !browser(attempt)) setListening(false);
      });
  }, [lang, onText, stop, browser, streamOff]);

  useEffect(() => stop, [stop]);

  return { supported, listening, start, stop };
}
