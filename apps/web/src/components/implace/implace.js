"use client";
/* eslint-disable */
// Implace design system: the reference bundle from docs/design/implace/bundle.js, ported to an ES
// module (React from the app, exports instead of window.Implace). Changes to the reference:
// BookletDrop takes several photos (onFiles); Clarify shows `extra` under the current question;
// BookletText's reading line is a <div>, since it holds Thinking's <div> (a <p> cannot).
// The booklet's skip reads "Ohne Impfausweis weiter" (Pasha, chat 2026-12-05): a visible way on.
// The send syringe's hover hint shows on an empty field too (Timur: a hint is most useful then).
// DateWheel takes `goBack` (visible back buttons in the app: the hidden ones were not found).
// Answer keeps `urgent` cards up top; BookletNotice words timeout_page and name_differs and lists
// no photo lines under "none readable". Vaccine cards and the folded list show the status as words
// only: the status pictograms repeated the text next to them (Timur, 05.12).
// The vaccine card's caret stays with the last word of its name (nameWithCaret), also when the name wraps.
// VaccineCard `syringe` and Syringe `grey`: the syringe shows the shot, not the protection (Timur, 06.12):
// three looks: green, fast, 2.5x the particles (density) = give it here now; grey, calm, 3.5x fewer = a shot later or elsewhere; empty = nothing to give.
// VisitPlan + goToCard: the visit plan above the cards (design: VisitPlan); cards carry data-vaccine.
// QueryField `hintFor` and the buttons' `show` play the hover hints without a pointer (Timur, 05.12).
// The calculation stands on the card under the status, not behind "Berechnung anzeigen" inside
// the opened card: two clicks hid what the brief asks to show (Timur, 05.12).
// Types: implace.d.ts.
import * as React from "react";
  // src/util.js
  var { useState, useEffect, useRef, useLayoutEffect, useCallback, useMemo } = React;
  var clamp = (v, a, b) => v < a ? a : v > b ? b : v;
  var lerp = (a, b, t2) => a + (b - a) * t2;
  var smoothstep = (a, b, x) => {
    const t2 = clamp((x - a) / (b - a), 0, 1);
    return t2 * t2 * (3 - 2 * t2);
  };
  var easeInOutCubic = (t2) => t2 < 0.5 ? 4 * t2 * t2 * t2 : 1 - Math.pow(-2 * t2 + 2, 3) / 2;
  var easeOutCubic = (t2) => 1 - Math.pow(1 - t2, 3);
  function cx(...parts) {
    return parts.filter(Boolean).join(" ");
  }
  var RM_QUERY = "(prefers-reduced-motion: reduce)";
  function useReducedMotion(override) {
    const get = () => typeof window !== "undefined" && window.matchMedia ? window.matchMedia(RM_QUERY).matches : false;
    const [rm, setRm] = useState(get);
    useEffect(() => {
      if (!window.matchMedia) return void 0;
      const mq = window.matchMedia(RM_QUERY);
      const on = () => setRm(mq.matches);
      if (mq.addEventListener) mq.addEventListener("change", on);
      else mq.addListener(on);
      return () => mq.removeEventListener ? mq.removeEventListener("change", on) : mq.removeListener(on);
    }, []);
    return override == null ? rm : !!override;
  }
  var colorCtx = null;
  function parseColor(str, fallback = "#000000") {
    if (!colorCtx) colorCtx = document.createElement("canvas").getContext("2d");
    colorCtx.fillStyle = fallback;
    if (str) colorCtx.fillStyle = str;
    const v = String(colorCtx.fillStyle);
    if (v[0] === "#") return [1, 3, 5].map((i) => parseInt(v.slice(i, i + 2), 16) / 255);
    const m = v.match(/[\d.]+/g) || ["0", "0", "0"];
    return [m[0] / 255, m[1] / 255, m[2] / 255];
  }
  function tokenColor(el, name, fallback) {
    const v = getComputedStyle(el || document.documentElement).getPropertyValue("--" + name).trim();
    return parseColor(v || fallback, fallback);
  }
  function rgbString(c, a = 1) {
    return `rgba(${Math.round(c[0] * 255)},${Math.round(c[1] * 255)},${Math.round(c[2] * 255)},${a})`;
  }
  function rng(seed) {
    let s = seed >>> 0 || 1;
    return () => {
      s ^= s << 13;
      s ^= s >>> 17;
      s ^= s << 5;
      return (s >>> 0) % 1e5 / 1e5;
    };
  }
  var ACTION_STATUSES = ["catchup", "booster", "missing", "illegible"];
  var STATUS_ORDER = ["catchup", "booster", "missing", "illegible", "series", "current", "notRecommended"];

  // src/Icon.jsx
  var STATUS = {
    current: /* @__PURE__ */ React.createElement("g", null, /* @__PURE__ */ React.createElement("circle", { className: "im-i-good", cx: "8", cy: "8", r: "8" }), /* @__PURE__ */ React.createElement("path", { className: "im-i-knock-stroke", d: "M4.4 8.3l2.4 2.4 4.8-5" })),
    series: /* @__PURE__ */ React.createElement("g", null, /* @__PURE__ */ React.createElement("circle", { className: "im-i-empty", cx: "8", cy: "8", r: "8" }), /* @__PURE__ */ React.createElement("path", { className: "im-i-good", d: "M8 0a8 8 0 0 1 0 16z" })),
    booster: /* @__PURE__ */ React.createElement("g", null, /* @__PURE__ */ React.createElement("circle", { className: "im-i-act", cx: "8", cy: "8", r: "8" }), /* @__PURE__ */ React.createElement("path", { className: "im-i-knock-stroke", d: "M11.3 6.1A3.7 3.7 0 1 0 11.7 9.1" }), /* @__PURE__ */ React.createElement("path", { className: "im-i-knock", d: "M9.3 4.2l3.6-.9-.5 3.7z" })),
    catchup: /* @__PURE__ */ React.createElement("g", null, /* @__PURE__ */ React.createElement("circle", { className: "im-i-act", cx: "8", cy: "8", r: "8" }), /* @__PURE__ */ React.createElement("rect", { className: "im-i-knock", x: "7.05", y: "3.6", width: "1.9", height: "8.8" }), /* @__PURE__ */ React.createElement("rect", { className: "im-i-knock", x: "3.6", y: "7.05", width: "8.8", height: "1.9" })),
    missing: /* @__PURE__ */ React.createElement("g", null, /* @__PURE__ */ React.createElement("circle", { className: "im-i-unclear", cx: "8", cy: "8", r: "8" }), /* @__PURE__ */ React.createElement("path", { className: "im-i-knock-stroke", d: "M5.9 6.2a2.2 2.2 0 1 1 3.1 2c-.7.3-1 .8-1 1.5" }), /* @__PURE__ */ React.createElement("circle", { className: "im-i-knock", cx: "8", cy: "12", r: "1.05" })),
    illegible: /* @__PURE__ */ React.createElement("g", null, /* @__PURE__ */ React.createElement("circle", { className: "im-i-unclear", cx: "8", cy: "8", r: "8" }), /* @__PURE__ */ React.createElement("path", { className: "im-i-knock-stroke", d: "M3.8 9.2c1.1-2.4 2.2-2.4 3.2 0s2.1 2.4 3.2 0 1.6-1.6 2.1-.8" })),
    notRecommended: /* @__PURE__ */ React.createElement("g", null, /* @__PURE__ */ React.createElement("circle", { className: "im-i-empty", cx: "8", cy: "8", r: "8" }), /* @__PURE__ */ React.createElement("rect", { className: "im-i-mute", x: "4", y: "7.05", width: "8", height: "1.9" }))
  };
  var OTHER = {
    mic: {
      vb: "0 0 24 24",
      body: /* @__PURE__ */ React.createElement("g", null, /* @__PURE__ */ React.createElement("rect", { className: "im-i-fill", x: "8.5", y: "2.5", width: "7", height: "12" }), /* @__PURE__ */ React.createElement("path", { className: "im-i-stroke", d: "M5.5 11.2a6.5 6.5 0 0 0 13 0" }), /* @__PURE__ */ React.createElement("rect", { className: "im-i-fill", x: "11.1", y: "17.4", width: "1.8", height: "3.4" }), /* @__PURE__ */ React.createElement("rect", { className: "im-i-fill", x: "8", y: "20.2", width: "8", height: "1.8" }))
    },
    booklet: {
      vb: "0 0 48 48",
      body: /* @__PURE__ */ React.createElement("g", null, /* @__PURE__ */ React.createElement("rect", { className: "im-i-soft", x: "12", y: "6", width: "28", height: "36" }), /* @__PURE__ */ React.createElement("rect", { className: "im-i-fill", x: "8", y: "9", width: "28", height: "35" }), /* @__PURE__ */ React.createElement("rect", { className: "im-i-knock", x: "13", y: "17", width: "18", height: "2.4" }), /* @__PURE__ */ React.createElement("rect", { className: "im-i-knock", x: "13", y: "23", width: "13", height: "2.4" }), /* @__PURE__ */ React.createElement("rect", { className: "im-i-knock", x: "13", y: "29", width: "16", height: "2.4" }))
    },
    external: {
      vb: "0 0 16 16",
      body: /* @__PURE__ */ React.createElement("g", null, /* @__PURE__ */ React.createElement("path", { className: "im-i-stroke", d: "M6 3.5h6.5V10" }), /* @__PURE__ */ React.createElement("path", { className: "im-i-stroke", d: "M12.2 3.8L4 12" }))
    },
    caret: {
      vb: "0 0 16 16",
      body: /* @__PURE__ */ React.createElement("path", { className: "im-i-fill", d: "M6 3.5l5 4.5-5 4.5z" })
    }
  };
  function MicCompact({ on }) {
    return /* @__PURE__ */ React.createElement("svg", { className: cx("im-mic-svg", on && "is-on"), viewBox: "0 0 16 24", width: "16", height: "24", "aria-hidden": "true" }, /* @__PURE__ */ React.createElement("rect", { className: "im-i-fill im-mic-head", x: "5.5", y: "1", width: "5", height: "11" }), /* @__PURE__ */ React.createElement("path", { className: "im-i-stroke", style: { strokeWidth: 1.4 }, d: "M3 8.5v2.5a5 5 0 0 0 10 0v-2.5" }), /* @__PURE__ */ React.createElement("rect", { className: "im-i-fill", x: "7.3", y: "16", width: "1.4", height: "5.5" }), /* @__PURE__ */ React.createElement("rect", { className: "im-i-fill", x: "4.5", y: "21.5", width: "7", height: "1.8" }));
  }
  // The flange belongs to the barrel and never moves. Pressing moves the rod and thumb; a stopper
  // (hidden behind the flange at rest) rises inside the barrel, the glass content shrinks from below
  // and the emptied barrel shows as glass-fog.
  function SendSyringe({ pressed }) {
    const E = React.createElement;
    return E(
      "svg",
      { className: cx("im-send-svg", pressed && "is-pressed"), viewBox: "0 0 24 40", width: "24", height: "40", "aria-hidden": "true" },
      E("rect", { className: "im-i-needle", x: "11.3", y: "0.5", width: "1.4", height: "9" }),
      E("path", { className: "im-i-needle", d: "M9.6 9.2h4.8l.6 2.4H9z" }),
      E("path", { className: "im-i-empty", d: "M8.2 11.6h7.6l1.2 15.4H7z" }),
      E("path", { className: "im-i-body im-send-content", d: "M8.2 11.6h7.6l1.2 15.4H7z" }),
      E(
        "g",
        { className: "im-send-plunger" },
        E("rect", { className: "im-i-needle", x: "7.5", y: "27", width: "9", height: "1.6" }),
        E("rect", { className: "im-i-needle", x: "10.9", y: "27.5", width: "2.2", height: "8.3" }),
        E("rect", { className: "im-i-needle", x: "7", y: "35.6", width: "10", height: "2.4" })
      ),
      E("rect", { className: "im-i-needle", x: "3.5", y: "27", width: "17", height: "2.4" })
    );
  }
  function Icon({ name, size, title, className, style }) {
    const isStatus = Object.prototype.hasOwnProperty.call(STATUS, name);
    const def = isStatus ? { vb: "0 0 16 16", body: STATUS[name] } : OTHER[name];
    if (!def) return null;
    const s = size || (isStatus ? 16 : 24);
    return /* @__PURE__ */ React.createElement(
      "svg",
      {
        className: cx("im-icon", isStatus && "im-icon-status", className),
        viewBox: def.vb,
        width: s,
        height: s,
        style,
        role: title ? "img" : void 0,
        "aria-hidden": title ? void 0 : "true",
        "aria-label": title || void 0,
        focusable: "false"
      },
      def.body
    );
  }
  Icon.names = [...Object.keys(STATUS), ...Object.keys(OTHER)];

  // src/Texture.jsx
  var VERT = "attribute vec2 p; void main(){ gl_Position = vec4(p, 0.0, 1.0); }";
  var FRAG = `
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
uniform vec2 uRes;
uniform float uTime, uDrive, uDensity, uShape, uFlood, uVariant, uSeed, uPx, uBigMix, uDust, uReach, uSparkle, uVapor, uSuck, uSinkN;
uniform vec2 uSink[5];
uniform vec3 uFog, uMid, uDeep;

float hash(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p){
  vec2 i = floor(p); vec2 f = fract(p); vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x), u.y);
}
float fbm(vec2 p){
  float v = 0.0; float a = 0.5; mat2 m = mat2(1.6, 1.2, -1.2, 1.6);
  for (int i = 0; i < 4; i++){ v += a * noise(p); p = m * p; a *= 0.5; }
  return v;
}
float fbm3(vec2 p){
  float v = 0.0; float a = 0.5; mat2 m = mat2(1.6, 1.2, -1.2, 1.6);
  for (int i = 0; i < 3; i++){ v += a * noise(p); p = m * p; a *= 0.5; }
  return v / 0.875;
}
float segDist(vec2 p, vec2 a, vec2 b){
  vec2 pa = p - a; vec2 ba = b - a;
  float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
  return length(pa - ba * h);
}

void main(){
  vec2 frag0 = gl_FragCoord.xy;
  float asp = uRes.x / uRes.y;
  // App change (uSuck 0..1, the answer's syringes take the substance in): each point shows what was
  // further out along a soft, swirling flow towards the syringes; it thins as it goes and the space
  // round each syringe clears first, so nothing piles up and nothing collapses into a point
  vec2 pp = vec2(frag0.x / uRes.x * asp, frag0.y / uRes.y);
  vec2 disp = vec2(0.0);
  float near = 9.0;
  if (uSuck > 0.0) {
    vec2 acc = vec2(0.0);
    float wsum = 0.0;
    for (int i = 0; i < 5; i++) {
      if (float(i) >= uSinkN) break;
      vec2 d = vec2(uSink[i].x * asp, uSink[i].y) - pp;
      float dl = length(d) + 1e-3;
      near = min(near, dl);
      float w = 1.0 / (dl * dl + 0.02);
      acc += w * d / dl;
      wsum += w;
    }
    vec2 dir = acc / max(wsum, 1e-4);
    vec2 perp = vec2(-dir.y, dir.x);
    disp = (dir + perp * 0.45 * sin(uSuck * 3.0 + pp.x * 2.3 + pp.y * 1.7)) * uSuck * 0.9;
  }
  float fadeS = (1.0 - smoothstep(0.5, 1.0, uSuck)) * smoothstep(0.0, 0.03 + 0.4 * uSuck, near);
  vec2 frag = frag0 - disp * uRes.y;
  vec2 uv = frag / uRes;                    // y = 0 at the bottom edge
  float drv = uDrive;                       // time that speeds up with density
  float amount = clamp(uDensity + 0.35 * uFlood, 0.0, 1.0);   // how much substance there is now
  float level = min(0.06 + 0.42 * uShape + 0.16 * uFlood, 0.6); // where it lives; drains slowly, so it dissolves in place
  vec3 col = uMid; float a = 0.0;

  if (uVapor > 0.5) {
    // App change (lab trial, uVapor 1): dense uneven vapour — swirling clouds drawn with grain,
    // thicker and higher as the answer nears (uDensity), saturated in the middle, folds of light
    float top = level + 0.22 + 0.5 * uReach;
    if (uv.y > top + 0.25) { gl_FragColor = vec4(0.0); return; }
    vec2 p = vec2(uv.x * asp, uv.y) * 1.5 + uSeed;
    float tv = uTime * 0.05 + drv * 0.035;
    vec2 q = vec2(fbm3(p + vec2(0.0, tv)), fbm3(p + vec2(5.2, 1.3) - vec2(tv * 0.7, 0.0))) * 0.9375;
    vec2 r = vec2(fbm3(p + 3.0 * q + vec2(1.7, 9.2) + tv * 0.5), fbm3(p + 3.0 * q + vec2(8.3, 2.8) - tv * 0.4)) * 0.9375;
    float f = fbm(p + 3.5 * r);
    float env = 1.0 - smoothstep(top - 0.5, top + 0.08, uv.y + (f - 0.5) * 0.35);
    float body = smoothstep(0.32 + 0.12 * (1.0 - amount), 0.78, f) * env;
    body *= 0.6 + 0.4 * smoothstep(0.0, 0.07, abs(r.x - 0.52));   // folds of light inside
    float dens = body * (0.45 + 0.75 * amount);
    dens *= fadeS;
    float g = hash(floor(frag0 / max(uPx, 1.0)) + uSeed);           // fixed grain, the clouds move under it
    a = clamp(dens * 1.25 + (g - 0.5) * 0.7 * smoothstep(0.02, 0.5, dens), 0.0, 1.0) * smoothstep(0.03, 0.12, dens);
    col = mix(uFog, mix(uMid, uDeep, smoothstep(0.55, 0.95, f)), smoothstep(0.1, 0.6, dens));
  } else if (uVariant < 0.5) {
    // A — fog of condensate droplets: sparse, airy, each droplet jumps on its own nervous tick.
    // Two grids: fine dust (4.5 px) and large droplets (13.5 px, three dust cells). The denser it
    // gets, the more the dust gathers into large droplets, so step 5 reads as heavy condensate
    // and never as a field of pixels. Droplets stay inside their cell, so none is cut square.
    if (uv.y > level + 0.3 + uReach) { gl_FragColor = vec4(0.0); return; }
    float bigPx = 13.5 * uPx;
    // App change (lab trial, uSparkle 1): sparkling water — the droplets are bubbles that rise, each
    // column of cells at its own speed, and keep their place in it instead of jumping
    float bRise = uSparkle * uTime * (16.0 + 22.0 * hash(vec2(floor(frag.x / bigPx), 7.1))) * uPx;
    vec2 fb = frag - vec2(0.0, bRise);
    vec2 bcell = floor(fb / bigPx);
    vec2 buv = ((bcell + 0.5) * bigPx + vec2(0.0, bRise)) / uRes;
    vec2 p = vec2(buv.x * asp, buv.y) * 1.4 + uSeed;
    float tt = uTime * 0.3 + drv * 0.25;
    float qn = fbm(p + vec2(tt * 0.12, -tt * 0.07));
    float f = fbm(p * 1.7 + 2.0 * qn + vec2(-tt * 0.05, tt * 0.09));
    float edge = level + (noise(vec2(buv.x * asp * 3.0, tt * 0.4)) - 0.5) * 0.16 + (f - 0.5) * 0.12;
    float body = 1.0 - smoothstep(edge - 0.32, edge + 0.03, buv.y);
    float ink = body * (0.35 + 0.65 * smoothstep(0.25, 0.75, f));
    // dust thins out as it gathers into droplets
    float dustAmt = amount < 0.42 ? amount : mix(0.42, 0.2, smoothstep(0.42, 0.92, amount));
    float bigAmt = smoothstep(0.3, 0.95, amount);
    float deep = 0.35 + 0.65 * uDensity;

    // fine dust
    float fPx = bigPx / 3.0;
    float fRise = uSparkle * uTime * (26.0 + 34.0 * hash(vec2(floor(frag.x / fPx), 3.3))) * uPx;
    vec2 gp = (frag - vec2(0.0, fRise)) / fPx;
    vec2 cell = floor(gp);
    vec2 fr = fract(gp) - 0.5;
    float h0 = hash(cell + uSeed);
    float tick = (1.0 - step(0.5, uSparkle)) * mod(floor(drv * (1.2 + 2.6 * uDensity) + h0 * 17.0), 997.0);
    float hr = hash(cell + tick * 0.73 + 5.7);
    float rad = 0.22 + 0.14 * hr * hr;
    vec2 jit = (vec2(hash(cell + tick * 1.37), hash(cell + tick * 2.11 + 3.1)) - 0.5) * 2.0 * (0.48 - rad);
    float prob = ink * ink * (0.08 + 0.6 * dustAmt) + body * 0.015 * dustAmt;
    // a hash of exactly 0 would light a cell with no chance at all: none where prob is 0
    prob *= fadeS;
    float on = step(hash(cell + tick * 3.3 + 9.2), prob) * step(1e-6, prob);
    float d = length(fr - jit) * fPx;
    // App change: the fine dust comes in as the answer nears (uDust 0 on the first steps, 1 later)
    float aF = on * uDust * (1.0 - smoothstep(rad * fPx - 0.6, rad * fPx + 0.6, d)) * (0.55 + 0.4 * ink);
    vec3 cF = mix(uFog, mix(uMid, uDeep, step(0.72, hash(cell + 4.4)) * deep), 0.55 + 0.45 * ink);

    // large droplets: a lens — slightly lighter middle, denser rim
    float b0 = hash(bcell + uSeed + 31.0);
    float btick = (1.0 - step(0.5, uSparkle)) * mod(floor(drv * (0.8 + 1.9 * uDensity) + b0 * 13.0), 997.0);
    float bhr = hash(bcell + btick * 0.61 + 2.3);
    // App change: without dust, no droplet smaller than medium-small
    float brad = mix(0.2, 0.13, uDust) + 0.27 * bhr * bhr;
    vec2 bjit = (vec2(hash(bcell + btick * 1.91 + 7.0), hash(bcell + btick * 2.73 + 1.7)) - 0.5) * 2.0 * (0.48 - brad);
    bjit.x = clamp(bjit.x + uSparkle * 0.06 * sin(uTime * 1.7 + b0 * 6.2832), brad - 0.48, 0.48 - brad);
    float bprob = (ink * ink * 0.75 + body * 0.03) * bigAmt;
    // light steps (TEXTURE_BIG): large droplets at uBigMix of the dust's count over the same area
    // (a large cell holds nine dust cells), so a few already show before the dust gathers
    bprob = max(bprob, uBigMix * 9.0 * (ink * ink * (0.08 + 0.6 * dustAmt) + body * 0.015 * dustAmt));
    // App change: a few stray droplets above the fog, up to uReach of the screen height over where it
    // thins out (TEXTURE_REACH grows step by step), rarer the higher they are. Measured from the mean
    // level, not the noisy edge, which runs well above the droplets you see.
    float base = level - 0.05;
    float up = clamp((buv.y - base) / max(uReach, 1e-3), 0.0, 1.0);
    bprob = max(bprob, step(1e-3, uReach) * step(base, buv.y) * 0.006 * (1.0 - up) * (1.0 - up));
    bprob *= fadeS;
    float bon = step(hash(bcell + btick * 3.7 + 4.1), bprob) * step(1e-6, bprob);
    vec2 bdv = (fb / bigPx - bcell - 0.5 - bjit) * bigPx;
    float bd = length(bdv);
    float br = brad * bigPx;
    float lens = 0.82 + 0.18 * smoothstep(0.25 * br, br, bd);
    // a bubble: a thin rim, an almost clear middle, a small light up left
    float ring = 0.22 + 0.78 * smoothstep(0.5 * br, br, bd);
    float hl = uSparkle * (1.0 - smoothstep(0.12 * br, 0.3 * br, length(bdv - vec2(-0.34, 0.34) * br)));
    float aB = bon * (1.0 - smoothstep(br - 0.7, br + 0.7, bd)) * (0.5 + 0.42 * ink) * max(mix(lens, ring, uSparkle), hl);
    vec3 cB = mix(uFog, mix(uMid, uDeep, step(0.62, hash(bcell + 8.8)) * deep), 0.6 + 0.4 * ink);
    cB = mix(cB, vec3(1.0), hl * 0.8);

    a = aB + aF * (1.0 - aB);
    col = a > 0.0 ? (cB * aB + cF * aF * (1.0 - aB)) / a : uMid;
  }
  gl_FragColor = vec4(col * a, a);
}`;
  function makeGL(canvas) {
    let gl = null;
    try {
      gl = canvas.getContext("webgl", { premultipliedAlpha: true, alpha: true, antialias: false, depth: false, stencil: false, preserveDrawingBuffer: false });
    } catch (e) {
      gl = null;
    }
    if (!gl) return null;
    const sh = (type, src) => {
      const s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) || "shader");
      return s;
    };
    try {
      const prog = gl.createProgram();
      gl.attachShader(prog, sh(gl.VERTEX_SHADER, VERT));
      gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FRAG));
      gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error("link");
      gl.useProgram(prog);
      const buf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
      const loc = gl.getAttribLocation(prog, "p");
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
      const u = {};
      ["uRes", "uTime", "uDrive", "uDensity", "uShape", "uFlood", "uPx", "uVariant", "uSeed", "uBigMix", "uDust", "uReach", "uSparkle", "uVapor", "uSuck", "uSinkN", "uSink[0]", "uFog", "uMid", "uDeep"].forEach((n) => u[n] = gl.getUniformLocation(prog, n));
      gl.clearColor(0, 0, 0, 0);
      return { gl, u };
    } catch (e) {
      return null;
    }
  }
  function makeLines(canvas, seed) {
    const c = canvas.getContext("2d");
    const rand = rng(Math.round(seed * 1e3) + 11);
    const gauss = () => {
      let u = 0;
      while (u === 0) u = rand();
      return Math.sqrt(-2 * Math.log(u)) * Math.cos(6.2832 * rand());
    };
    let W = 0;
    let H = 0;
    let dpr = 1;
    let boilT = 0;
    let band0 = 100;
    const S = [];
    const walk = (sc, from) => {
      const pts = sc.base;
      let x;
      let h;
      if (from <= 0) {
        pts.length = 0;
        x = sc.hx;
        h = sc.hv * band0;
      } else {
        pts.length = from;
        x = pts[from - 1][0];
        h = pts[from - 1][1];
      }
      const ax = -Math.sin(sc.ang) * sc.advSign;
      const ay = Math.cos(sc.ang) * sc.advSign;
      const top = sc.cap;
      for (let i = Math.max(0, from); i < sc.n; i++) {
        if (i > 0) {
          const sign = i % 2 ? 1 : -1;
          const ang = sc.ang + gauss() * 0.28;
          const len = sc.span * (0.5 + 0.75 * rand());
          x += Math.cos(ang) * len * sign + ax * sc.adv;
          h += Math.sin(ang) * len * sign + ay * sc.adv;
          if (h < 2) h = 4 - h;
          if (h > top) h = 2 * top - h;
          h = clamp(h, 2, top);
          if (Math.abs(x - sc.hx) > sc.span * 2.2) sc.advSign = -sc.advSign;
        }
        pts.push([x, h]);
      }
      sc.jit = pts.map(() => [0, 0]);
    };
    const build = () => {
      S.length = 0;
      const n = clamp(Math.round(W * H / 9e3), 10, 130);
      for (let i = 0; i < n; i++) {
        const sc = {
          hx: (i + rand()) / n * W * 1.1 - W * 0.05,
          hv: 0,
          cap: 0,
          ang: rand() * Math.PI,
          span: 28 + 72 * rand(),
          adv: 3 + 9 * rand(),
          advSign: rand() < 0.5 ? -1 : 1,
          n: 18 + Math.floor(rand() * 28),
          w: 0.6 + 0.8 * Math.pow(rand(), 2),
          tone: rand(),
          th: 0,
          base: [],
          jit: []
        };
        sc.cap = band0 * (0.45 + 0.5 * rand());
        sc.hv = Math.pow(rand(), 1.3) * 0.9 * sc.cap / band0;
        sc.th = sc.hv * 0.55 + rand() * 0.45;
        walk(sc, 0);
        S.push(sc);
      }
    };
    const resize = (cur) => {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = canvas.clientWidth;
      const h = canvas.clientHeight;
      if (Math.abs(w - W) < 1 && Math.abs(h - H) < 1 && S.length) return;
      W = Math.max(2, w);
      H = Math.max(2, h);
      canvas.width = Math.round(W * dpr);
      canvas.height = Math.round(H * dpr);
      band0 = Math.max(60, H * 0.5);
      build();
    };
    const levelOf = (cur) => Math.min(0.06 + 0.42 * cur.shape + 0.16 * cur.flood, 0.6);
    return {
      step(dt, cur) {
        resize(cur);
        const heat = clamp(0.15 + 0.85 * cur.density + 0.5 * cur.flood, 0, 1.4);
        boilT -= dt * 1e3;
        if (boilT <= 0) {
          boilT = 1e3 / (11 + 5 * Math.min(heat, 1));
          const amp = 0.9 + 2.6 * heat;
          const re = 0.03 + 0.1 * heat;
          for (let i = 0; i < S.length; i++) {
            const sc = S[i];
            if (rand() < re) walk(sc, 2 + Math.floor(rand() * (sc.n - 2)));
            for (let k = 0; k < sc.jit.length; k++) {
              sc.jit[k][0] = gauss() * amp;
              sc.jit[k][1] = gauss() * amp;
            }
          }
        }
      },
      snapshot(cur, colors) {
        this.draw(cur, colors);
        return { w: canvas.width, h: canvas.height, px: c.getImageData(0, 0, canvas.width, canvas.height).data, flip: false, scale: dpr, pre: false };
      },
      clear() {
        c.setTransform(1, 0, 0, 1, 0, 0);
        c.clearRect(0, 0, canvas.width, canvas.height);
      },
      draw(cur, colors) {
        resize(cur);
        c.setTransform(dpr, 0, 0, dpr, 0, 0);
        c.globalCompositeOperation = "source-over";
        c.clearRect(0, 0, W, H);
        const amt = clamp(cur.density + 0.35 * cur.flood, 0, 1);
        const frac = 0.06 + 0.94 * amt;
        const band = Math.max(40, H * levelOf(cur));
        const deepShare = 0.18 + 0.3 * cur.density;
        c.lineJoin = "miter";
        c.miterLimit = 3;
        c.lineCap = "butt";
        for (let i = 0; i < S.length; i++) {
          const sc = S[i];
          if (sc.th > frac) continue;
          const col = sc.tone < deepShare ? colors.deep : sc.tone < 0.92 ? colors.mid : colors.fog;
          c.strokeStyle = rgbString(col, clamp((0.32 + 0.4 * (1 - sc.tone * 0.5)) * (0.6 + 0.4 * amt), 0, 1));
          c.lineWidth = sc.w;
          c.beginPath();
          for (let k = 0; k < sc.base.length; k++) {
            const p = sc.base[k];
            const j = sc.jit[k];
            const x = p[0] + j[0];
            const y = H - p[1] + j[1];
            if (k === 0) c.moveTo(x, y);
            else c.lineTo(x, y);
          }
          c.stroke();
        }
        c.globalCompositeOperation = "destination-in";
        const m = c.createLinearGradient(0, H, 0, Math.max(0, H - band * 1.05));
        m.addColorStop(0, "rgba(0,0,0,1)");
        m.addColorStop(0.6, "rgba(0,0,0,1)");
        m.addColorStop(1, "rgba(0,0,0,0)");
        c.fillStyle = m;
        c.fillRect(0, 0, W, H);
        c.globalCompositeOperation = "source-over";
      }
    };
  }
  function makeFog(canvas, seed) {
    const ctx = makeGL(canvas);
    const ctx2d = ctx ? null : canvas.getContext("2d");
    let time = 12 + seed;
    let drive = 12 + seed;
    let pxScale = 1;
    const size = (vap) => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      // the vapour's grain is per CSS pixel: no need for more pixels than that (performance)
      pxScale = vap ? 1 : Math.min(dpr, 1.5);
      const w = Math.max(2, Math.round(canvas.clientWidth * pxScale));
      const h = Math.max(2, Math.round(canvas.clientHeight * pxScale));
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
    };
    return {
      step(dt, cur) {
        time += dt;
        drive += dt * (0.4 + 3 * Math.pow(cur.density, 1.3) + 1.5 * cur.flood);
        if (drive > 900) drive -= 800;
      },
      snapshot(cur, colors) {
        this.draw(cur, colors);
        if (ctx) {
          const { gl } = ctx;
          const px = new Uint8Array(canvas.width * canvas.height * 4);
          gl.readPixels(0, 0, canvas.width, canvas.height, gl.RGBA, gl.UNSIGNED_BYTE, px);
          return { w: canvas.width, h: canvas.height, px, flip: true, scale: pxScale, pre: true };
        }
        return null;
      },
      clear() {
        if (ctx) ctx.gl.clear(ctx.gl.COLOR_BUFFER_BIT);
        else if (ctx2d) ctx2d.clearRect(0, 0, canvas.width, canvas.height);
      },
      draw(cur, colors) {
        size(!!cur.vapor);
        if (ctx) {
          const { gl, u } = ctx;
          gl.viewport(0, 0, canvas.width, canvas.height);
          gl.uniform2f(u.uRes, canvas.width, canvas.height);
          gl.uniform1f(u.uTime, time);
          gl.uniform1f(u.uDrive, drive);
          gl.uniform1f(u.uDensity, cur.density);
          gl.uniform1f(u.uShape, cur.shape);
          gl.uniform1f(u.uPx, pxScale);
          gl.uniform1f(u.uFlood, cur.flood);
          gl.uniform1f(u.uVariant, 0);
          gl.uniform1f(u.uSeed, seed);
          gl.uniform1f(u.uBigMix, cur.bigMix || 0);
          gl.uniform1f(u.uDust, cur.dust == null ? 1 : cur.dust);
          gl.uniform1f(u.uReach, cur.reach || 0);
          gl.uniform1f(u.uSparkle, cur.sparkle ? 1 : 0);
          gl.uniform1f(u.uVapor, cur.vapor ? 1 : 0);
          gl.uniform1f(u.uSuck, cur.suck || 0);
          gl.uniform1f(u.uSinkN, cur.sinks ? cur.sinks.length / 2 : 0);
          if (cur.sinks) gl.uniform2fv(u["uSink[0]"], new Float32Array([...cur.sinks, ...new Array(10 - cur.sinks.length).fill(0)]));
          gl.uniform3fv(u.uFog, colors.fog);
          gl.uniform3fv(u.uMid, colors.mid);
          gl.uniform3fv(u.uDeep, colors.deep);
          gl.clear(gl.COLOR_BUFFER_BIT);
          gl.drawArrays(gl.TRIANGLES, 0, 3);
        } else if (ctx2d) {
          const { width: w, height: h } = canvas;
          ctx2d.clearRect(0, 0, w, h);
          const top = h * (1 - Math.min(1, 0.12 + 0.45 * cur.shape + 0.2 * cur.flood));
          const gr = ctx2d.createLinearGradient(0, h, 0, top);
          gr.addColorStop(0, rgbString(colors.mid, 0.25 + 0.3 * cur.density));
          gr.addColorStop(0.55, rgbString(colors.fog, 0.3));
          gr.addColorStop(1, rgbString(colors.fog, 0));
          ctx2d.fillStyle = gr;
          ctx2d.fillRect(0, top, w, h - top);
        }
      }
    };
  }
  function Texture({ variant = "fog", density = 0.15, flood = 0, bigMix = 0, dust = 1, reach = 0, sparkle = false, vapor = false, absorb, reducedMotion, className, style, seed = 3.7 }) {
    const ref = useRef(null);
    const flyRef = useRef(null);
    const absorbRef = useRef(() => {
    });
    const rm = useReducedMotion(reducedMotion);
    const target = useRef({ density, flood, rm });
    target.current = { density: clamp(density, 0, 1), flood: clamp(flood, 0, 1), bigMix: clamp(bigMix, 0, 1), dust: clamp(dust, 0, 1), reach: clamp(reach, 0, 0.8), sparkle: !!sparkle, vapor: !!vapor, rm };
    const kick = useRef(() => {
    });
    const lines = variant === "lines";
    const hiddenRef = useRef(false);
    useEffect(() => {
      hiddenRef.current = false;
      kick.current();
    }, [density, flood, bigMix, dust, reach, sparkle, vapor, rm]);
    const pendingRef = useRef(false);
    useEffect(() => {
      if (!absorb) return void 0;
      pendingRef.current = true;
      const r = requestAnimationFrame(() => absorbRef.current());
      return () => cancelAnimationFrame(r);
    }, [absorb]);
    useEffect(() => {
      const canvas = ref.current;
      if (!canvas) return void 0;
      const eng = lines ? makeLines(canvas, seed) : makeFog(canvas, seed);
      const cur = { density: target.current.density, shape: target.current.density, flood: target.current.flood, bigMix: target.current.bigMix, dust: target.current.dust, reach: target.current.reach };
      let colors = null;
      let colorsAt = -1e9;
      let raf = 0;
      let last = 0;
      let lastDraw = 0;
      let visible = true;
      let alive = true;
      const fly = flyRef.current;
      const fc = fly ? fly.getContext("2d") : null;
      const frand = rng(Math.round(seed * 777) + 5);
      const fgauss = () => {
        let u = 0;
        while (u === 0) u = frand();
        return Math.sqrt(-2 * Math.log(u)) * Math.cos(6.2832 * frand());
      };
      let parts = [];
      let styles = [];
      let suck = null;
      const SUCK_MS = 4200;
      absorbRef.current = () => {
        pendingRef.current = false;
        if (!fc || target.current.rm) return;
        const host = canvas.parentElement;
        if (!host) return;
        const box = canvas.getBoundingClientRect();
        const sinks = Array.from(host.querySelectorAll("[data-im-sink]")).map((el) => {
          const r = el.getBoundingClientRect();
          return { el, need: parseInt(el.getAttribute("data-im-need"), 10) || 0, x: r.left - box.left + r.width / 2, y: r.top - box.top };
        }).filter((k) => k.need > 0);
        if (!sinks.length) return;
        if (!lines) {
          // App change (Timur, 06.12): the fog (droplets or vapour) is drawn into the syringes in the
          // shader and stays what it is; the syringes in view, five at most, take it in
          const H2 = box.height || 1;
          const W2 = box.width || 1;
          const inView = sinks.filter((k2) => k2.y > -20 && k2.y < H2 + 20).sort((a2, b2) => a2.y - b2.y || a2.x - b2.x);
          const list = (inView.length ? inView : sinks).slice(0, 5);
          cur.sinks = list.flatMap((k2) => [k2.x / W2, 1 - k2.y / H2]);
          suck = { t0: performance.now(), sinks: list, sent: list.map(() => 0) };
          kick.current();
          return;
        }
        readColors(performance.now());
        const snap = eng.snapshot(cur, colors);
        if (!snap) return;
        const { w, h, px, flip, scale } = snap;
        const W = box.width;
        const cell = Math.max(2, Math.round(3 * scale));
        const pts = [];
        for (let by = 0; by < h; by += cell) {
          for (let bx = 0; bx < w; bx += cell) {
            let best = 0;
            let bi = -1;
            for (let y = by; y < by + cell && y < h; y++) {
              for (let x = bx; x < bx + cell && x < w; x++) {
                const i = (y * w + x) * 4 + 3;
                if (px[i] > best) {
                  best = px[i];
                  bi = i - 3;
                }
              }
            }
            if (best < 50) continue;
            const pi = bi / 4;
            const sxp = pi % w;
            const syp = (pi - sxp) / w;
            const a = best / 255;
            const lum = (px[bi] + px[bi + 1] + px[bi + 2]) / 3 / (snap.pre ? Math.max(a, 0.01) : 1);
            pts.push({ x: sxp / scale, y: (flip ? h - 1 - syp : syp) / scale, a, lum });
          }
        }
        if (!pts.length) return;
        const cap = 9e3;
        const keepP = Math.min(1, cap / pts.length);
        hiddenRef.current = true;
        eng.clear();
        const lumDeep = 95;
        const lumFog = 200;
        styles = [colors.deep, colors.mid, colors.fog].flatMap((c) => [rgbString(c, 0.5), rgbString(c, 0.85)]);
        const t0 = performance.now();
        const sig = Math.max(160, W * 0.35);
        const counts = sinks.map(() => 0);
        const list = [];
        for (let i = 0; i < pts.length; i++) {
          if (keepP < 1 && frand() > keepP) continue;
          const q = pts[i];
          let tot = 0;
          const wts = sinks.map((k2) => {
            const d = (q.x - k2.x) / sig;
            const v = k2.need * Math.exp(-d * d);
            tot += v;
            return v;
          });
          let r = frand() * tot;
          let si = 0;
          while (si < sinks.length - 1 && r > wts[si]) r -= wts[si++];
          const k = sinks[si];
          counts[si] += 1;
          const dist = Math.hypot(q.x - k.x, q.y - k.y);
          const tone = q.lum < lumDeep ? 0 : q.lum > lumFog ? 2 : 1;
          list.push({
            si,
            x0: q.x,
            y0: q.y,
            s: 0.9 + 1.9 * q.a,
            b: tone * 2 + (q.a > 0.6 ? 1 : 0),
            t0: t0 + Math.min(1, dist / (box.height * 1.1)) * 520 + frand() * 160,
            dur: Math.min(1400, 480 + dist * 0.6),
            bend: fgauss() * 55,
            dead: false
          });
        }
        list.forEach((p) => {
          const k = sinks[p.si];
          p.sink = k.el;
          p.w = k.need / Math.max(1, counts[p.si]);
        });
        list.sort((u, v) => u.b - v.b);
        parts = list;
        kick.current();
      };
      const drawFly = (now) => {
        if (!fc) return;
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const W = fly.clientWidth;
        const H = fly.clientHeight;
        if (fly.width !== Math.round(W * dpr) || fly.height !== Math.round(H * dpr)) {
          fly.width = Math.round(W * dpr);
          fly.height = Math.round(H * dpr);
        }
        fc.setTransform(dpr, 0, 0, dpr, 0, 0);
        fc.clearRect(0, 0, W, H);
        if (!parts.length) return;
        const box = fly.getBoundingClientRect();
        const tips = /* @__PURE__ */ new Map();
        const tipOf = (el) => {
          let t2 = tips.get(el);
          if (!t2) {
            const r = el.getBoundingClientRect();
            t2 = [r.left - box.left + r.width / 2, r.top - box.top + 1];
            tips.set(el, t2);
          }
          return t2;
        };
        let cur2 = -1;
        let alive2 = 0;
        for (let i = 0; i < parts.length; i++) {
          const p = parts[i];
          if (p.dead) continue;
          let x = p.x0;
          let y = p.y0;
          let s = p.s;
          if (now >= p.t0) {
            const e = (now - p.t0) / p.dur;
            if (e >= 1) {
              p.dead = true;
              p.sink.dispatchEvent(new CustomEvent("im-absorb", { detail: { w: p.w } }));
              continue;
            }
            const tip = tipOf(p.sink);
            const k = 0.25 * e + 0.75 * e * e;
            const cxm = p.x0 + (tip[0] - p.x0) * 0.3 + p.bend;
            const cym = p.y0 + (tip[1] - p.y0) * 0.75;
            const a = 1 - k;
            x = a * a * p.x0 + 2 * a * k * cxm + k * k * tip[0];
            y = a * a * p.y0 + 2 * a * k * cym + k * k * tip[1];
            s = p.s * (1 - 0.55 * e);
          }
          alive2++;
          if (p.b !== cur2) {
            cur2 = p.b;
            fc.fillStyle = styles[cur2];
          }
          fc.fillRect(x - s / 2, y - s / 2, s, s);
        }
        if (!alive2) parts = [];
      };
      const readColors = (now) => {
        if (colors && now - colorsAt < 600) return;
        colorsAt = now;
        colors = {
          fog: tokenColor(canvas, "glass-fog", "#cfe5dc"),
          mid: tokenColor(canvas, "glass", "#2f8a68"),
          deep: tokenColor(canvas, "glass-deep", "#0f4a39")
        };
      };
      const frame = (now) => {
        raf = 0;
        if (!alive) return;
        const dt = last ? Math.min(0.05, (now - last) / 1e3) : 0.016;
        last = now;
        const tg = target.current;
        const kD = 1 - Math.exp(-dt * (tg.rm ? 12 : tg.density < cur.density ? 6 : 2.4));
        const kS = 1 - Math.exp(-dt * (tg.rm ? 12 : tg.density < cur.shape ? 0.8 : 2.4));
        const kF = 1 - Math.exp(-dt * (tg.rm ? 12 : tg.flood > cur.flood ? 6 : 4));
        // a new question after the answer: the fog comes back
        if (!suck && cur.suck && tg.density > cur.density + 0.02) cur.suck = 0;
        // while the syringes take the fog in, it keeps its density and only flows away
        if (!pendingRef.current && !suck) {
          cur.density += (tg.density - cur.density) * kD;
          cur.shape += (tg.density - cur.shape) * kS;
          cur.flood += (tg.flood - cur.flood) * kF;
          cur.bigMix += (tg.bigMix - cur.bigMix) * kD;
          cur.dust += (tg.dust - cur.dust) * kD;
          cur.reach += (tg.reach - cur.reach) * kD;
          cur.sparkle = tg.sparkle;
          cur.vapor = tg.vapor;
        }
        const settled = Math.abs(tg.density - cur.density) < 2e-3 && Math.abs(tg.density - cur.shape) < 2e-3 && Math.abs(tg.flood - cur.flood) < 2e-3 && Math.abs(tg.dust - cur.dust) < 2e-3 && Math.abs(tg.reach - cur.reach) < 2e-3;
        if (suck) {
          const u = clamp((now - suck.t0) / SUCK_MS, 0, 1);
          cur.suck = u * u * (3 - 2 * u);
          suck.sinks.forEach((k2, i) => {
            const want = k2.need * u;
            if (want - suck.sent[i] >= 0.5 || u >= 1 && want > suck.sent[i]) {
              k2.el.dispatchEvent(new CustomEvent("im-absorb", { detail: { w: want - suck.sent[i] } }));
              suck.sent[i] = want;
            }
          });
          if (u >= 1) suck = null;
        }
        if (!tg.rm) eng.step(dt, cur);
        if (parts.length || fc && fly.width) {
          readColors(now);
          drawFly(now);
        }
        if (hiddenRef.current) {
          if (lastDraw >= 0) eng.clear();
          lastDraw = -1;
        } else if (lines || tg.rm || now - lastDraw > (tg.sparkle ? 0 : 31)) {
          readColors(now);
          eng.draw(cur, colors);
          lastDraw = now;
        }
        const keepGoing = visible && !document.hidden && (!tg.rm || !settled) || parts.length > 0;
        if (keepGoing) raf = requestAnimationFrame(frame);
        else last = 0;
      };
      kick.current = () => {
        if (!raf && alive) raf = requestAnimationFrame(frame);
      };
      const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(() => kick.current()) : null;
      if (ro) ro.observe(canvas);
      const io = typeof IntersectionObserver !== "undefined" ? new IntersectionObserver((e) => {
        visible = e[0] ? e[0].isIntersecting : true;
        if (visible) kick.current();
      }) : null;
      if (io) io.observe(canvas);
      const onVis = () => !document.hidden && kick.current();
      document.addEventListener("visibilitychange", onVis);
      const onLost = (e) => e.preventDefault();
      canvas.addEventListener("webglcontextlost", onLost);
      kick.current();
      return () => {
        alive = false;
        if (raf) cancelAnimationFrame(raf);
        if (ro) ro.disconnect();
        if (io) io.disconnect();
        document.removeEventListener("visibilitychange", onVis);
        canvas.removeEventListener("webglcontextlost", onLost);
        kick.current = () => {
        };
      };
    }, [seed, lines]);
    return /* @__PURE__ */ React.createElement(React.Fragment, null, /* @__PURE__ */ React.createElement("canvas", { key: lines ? "lines" : "fog", ref, className: "im-texture" + (className ? " " + className : ""), style, "aria-hidden": "true" }), /* @__PURE__ */ React.createElement("canvas", { ref: flyRef, className: "im-texture im-texture-fly", style, "aria-hidden": "true" }));
  }
  // steps 1 and 1.5 are 10% and 15% denser than they were (0.10, 0.16); to step back to +5% / +10%:
  // 1: 0.105, 1.5: 0.176; to undo: 1: 0.1, 1.5: 0.16
  // App change (Timur, 06.12): the steps read as the answer condensing — more substance step by step,
  // the first ones as a few clear droplets (no fine dust, nothing smaller than medium-small), the
  // dust coming in as the answer nears.
  var TEXTURE_STEPS = { 0: 0.04, 1: 0.15, 1.5: 0.21, 2: 0.3, 3: 0.35, 4: 0.45, 5: 0.92, 6: 0.05 };
  var TEXTURE_DUST = { 1: 0, 1.5: 0, 2: 0.2, 3: 0.5, 4: 1 };
  // how far over the fog's edge a few stray droplets climb, as a share of the screen height: higher
  // with each step, so the approach shows in height and not only in density
  var TEXTURE_REACH = { 1: 0.1, 1.5: 0.17, 2: 0.24, 3: 0.31, 4: 0.38, 5: 0.45 };
  // large droplets per dust droplet, over the same area, on the light steps (fog only); elsewhere they
  // only appear as the dust gathers
  var TEXTURE_BIG = { 1: 0.3, 1.5: 0.34, 2: 0.3, 3: 0.2, 4: 0.1 };

  // src/i18n.js
  var STRINGS = {
    de: {
      status: {
        current: "aktuell",
        series: "Serie läuft",
        booster: "Auffrischung fällig",
        catchup: "Nachholimpfung nötig",
        missing: "Angaben fehlen",
        illegible: "Eintrag unleserlich",
        notRecommended: "nicht empfohlen"
      },
      place: { here: "hier erlaubt", doctor: "Arzt nötig" },
      pay: { insurance: "Kasse übernimmt", self: "Selbstzahlung" },
      why: "Warum",
      calc: "Berechnung anzeigen",
      calcHide: "Berechnung ausblenden",
      sources: "Quellen",
      page: "S.",
      version: "Version",
      asOf: "Stand",
      open: "Quelle öffnen",
      details: "Details",
      placeholder: "Fragen Sie in eigenen Worten …",
      send: "Senden",
      mic: "Diktieren",
      micStop: "Diktat beenden",
      speak: "Sprechen",
      dropTitle: "Impfausweis hierher ziehen",
      dropOver: "Loslassen zum Einlesen",
      dropPick: "oder Foto / PDF auswählen",
      reading: "Ausweis wird gelesen …",
      skip: "Ohne Impfausweis weiter",
      thinking: "Einen Moment …",
      year: "Geburtsjahr",
      month: "Geburtsmonat",
      day: "Geburtstag",
      backYear: "Jahr ändern",
      backMonth: "Monat ändern",
      more: (n) => n === 1 ? "1 weitere Impfung" : `${n} weitere Impfungen`,
      showAll: "alle zeigen",
      collapse: "einklappen",
      lang: "Sprache",
      skipIntro: "Klicken zum Überspringen",
      booklet: {
        partialHead: "Gelesen, mit Lücken.",
        failedHead: "Der Impfausweis konnte nicht gelesen werden.",
        dateHead: "Geburtsdatum bitte selbst eingeben",
        photo: {
          photo_small: (n) => `Foto ${n}: zu klein – einzelne Zeilen fehlen vielleicht.`,
          photo_blurry: (n) => `Foto ${n}: unscharf – einzelne Zeilen fehlen vielleicht.`,
          photo_dark: (n) => `Foto ${n}: zu dunkel – einzelne Zeilen fehlen vielleicht.`,
          page_unreadable: (n) => `Foto ${n}: nicht lesbar – die übrigen Fotos sind gelesen.`,
          timeout_page: (n) => `Foto ${n}: nicht rechtzeitig gelesen – bitte nochmals versuchen.`,
          name_differs: (n) => `Foto ${n}: anderer Name als auf dem ersten Foto – aus einem anderen Impfausweis?`,
          not_an_image: (n) => `Datei ${n} ist kein Bild.`
        },
        reason: {
          no_entries: "Auf den Fotos sind keine Impfeinträge zu finden.",
          too_many_photos: "Höchstens 12 Fotos pro Ausweis.",
          service_unavailable: "Das Einlesen ist gerade nicht verfügbar.",
          all_unreadable: "Keines der Fotos ist lesbar.",
          birth_date_conflict: "Im Ausweis stehen zwei verschiedene Daten.",
          birth_date_unclear: "Das Datum im Ausweis ist nicht eindeutig."
        },
        retake: "Neu aufnehmen",
        typeMissing: "Fehlende Impfungen eintippen",
        type: "Impfungen eintippen",
        otherPhoto: "Anderes Foto",
        continueRead: "Mit dem Gelesenen weiter",
        toDate: "Weiter zum Geburtsdatum",
        textHint: "Impfungen aus dem Ausweis eintippen – eine pro Zeile, Datum so genau wie bekannt.",
        textPlaceholder: "Tetanus/Diphtherie 03.2015 · Gürtelrose 2023, 2 Dosen · Grippe Okt. 2025",
        textSend: "Senden (Ctrl/⌘ + Enter)",
        textKeys: "Enter – neue Zeile · Ctrl/⌘ + Enter – senden",
        textReading: "Eingaben werden gelesen …"
      },
      signin: {
        login: "Benutzername oder GLN",
        password: "Passwort",
        submit: "Anmelden",
        checking: "Wird geprüft …",
        failed: "Anmeldung fehlgeschlagen",
        tooMany: (n) => n > 0 ? `Zu viele Versuche – in ${n} s erneut` : "Zu viele Versuche – bitte später erneut",
        expired: "Sitzung abgelaufen – bitte neu anmelden",
        signOut: "Abmelden"
      },
      check: {
        count: (i, n) => `${i} von ${n}`,
        asWritten: "Im Ausweis steht:",
        doubt: { date: "Datum unsicher", product: "Impfstoff nicht erkannt", other: "Eintrag unsicher" },
        question: "Stimmt das?",
        confirm: "Stimmt",
        illegible: "Unleserlich",
        correct: "Korrigieren",
        back: "Zurück",
        hint: "Eintrag so eintippen, wie er im Ausweis steht – Impfung und Datum.",
        photo: "Ausschnitt aus dem Impfausweis"
      },
      quote: ["„", "“"]
    },
    fr: {
      status: {
        current: "à jour",
        series: "série en cours",
        booster: "rappel à faire",
        catchup: "rattrapage nécessaire",
        missing: "données manquantes",
        illegible: "inscription illisible",
        notRecommended: "non recommandé"
      },
      place: { here: "autorisé ici", doctor: "médecin nécessaire" },
      pay: { insurance: "pris en charge par la caisse", self: "à la charge du patient" },
      why: "Pourquoi",
      calc: "Afficher le calcul",
      calcHide: "Masquer le calcul",
      sources: "Sources",
      page: "p.",
      version: "version",
      asOf: "état",
      open: "Ouvrir la source",
      details: "Détails",
      placeholder: "Posez votre question avec vos propres mots …",
      send: "Envoyer",
      mic: "Dicter",
      micStop: "Arrêter la dictée",
      speak: "Parler",
      dropTitle: "Glissez le carnet de vaccination ici",
      dropOver: "Relâchez pour lire le carnet",
      dropPick: "ou choisissez une photo / un PDF",
      reading: "Lecture du carnet …",
      skip: "Continuer sans carnet",
      thinking: "Un instant …",
      year: "Année de naissance",
      month: "Mois de naissance",
      day: "Jour de naissance",
      backYear: "Changer l’année",
      backMonth: "Changer le mois",
      more: (n) => n === 1 ? "1 autre vaccin" : `${n} autres vaccins`,
      showAll: "tout afficher",
      collapse: "replier",
      lang: "Langue",
      skipIntro: "Cliquez pour passer",
      booklet: {
        partialHead: "Lu, avec des lacunes.",
        failedHead: "Le carnet de vaccination n’a pas pu être lu.",
        dateHead: "Veuillez saisir vous-même la date de naissance",
        photo: {
          photo_small: (n) => `Photo ${n} : trop petite – des lignes manquent peut-être.`,
          photo_blurry: (n) => `Photo ${n} : floue – des lignes manquent peut-être.`,
          photo_dark: (n) => `Photo ${n} : trop sombre – des lignes manquent peut-être.`,
          page_unreadable: (n) => `Photo ${n} : illisible – les autres photos ont été lues.`,
          timeout_page: (n) => `Photo ${n} : pas lue à temps – veuillez réessayer.`,
          name_differs: (n) => `Photo ${n} : autre nom que sur la première photo – d’un autre carnet ?`,
          not_an_image: (n) => `Le fichier ${n} n’est pas une image.`
        },
        reason: {
          no_entries: "Aucune vaccination ne figure sur les photos.",
          too_many_photos: "12 photos au maximum par carnet.",
          service_unavailable: "La lecture n’est pas disponible pour le moment.",
          all_unreadable: "Aucune des photos n’est lisible.",
          birth_date_conflict: "Le carnet indique deux dates différentes.",
          birth_date_unclear: "La date dans le carnet n’est pas claire."
        },
        retake: "Reprendre la photo",
        typeMissing: "Saisir les vaccins manquants",
        type: "Saisir les vaccins",
        otherPhoto: "Autre photo",
        continueRead: "Continuer avec ce qui a été lu",
        toDate: "Continuer vers la date de naissance",
        textHint: "Saisissez les vaccins du carnet – un par ligne, date aussi précise que connue.",
        textPlaceholder: "Tétanos/diphtérie 03.2015 · Zona 2023, 2 doses · Grippe oct. 2025",
        textSend: "Envoyer (Ctrl/⌘ + Entrée)",
        textKeys: "Entrée – nouvelle ligne · Ctrl/⌘ + Entrée – envoyer",
        textReading: "Lecture de la saisie …"
      },
      signin: {
        login: "Nom d’utilisateur ou GLN",
        password: "Mot de passe",
        submit: "Se connecter",
        checking: "Vérification …",
        failed: "Échec de la connexion",
        tooMany: (n) => n > 0 ? `Trop d’essais – réessayer dans ${n} s` : "Trop d’essais – réessayer plus tard",
        expired: "Session expirée – veuillez vous reconnecter",
        signOut: "Se déconnecter"
      },
      check: {
        count: (i, n) => `${i} sur ${n}`,
        asWritten: "Dans le carnet :",
        doubt: { date: "Date incertaine", product: "Vaccin non reconnu", other: "Inscription incertaine" },
        question: "Est-ce exact ?",
        confirm: "C’est exact",
        illegible: "Illisible",
        correct: "Corriger",
        back: "Retour",
        hint: "Saisissez l’inscription telle qu’elle figure dans le carnet – vaccin et date.",
        photo: "Extrait du carnet de vaccination"
      },
      quote: ["« ", " »"]
    },
    en: {
      status: {
        current: "up to date",
        series: "series in progress",
        booster: "booster due",
        catchup: "catch-up needed",
        missing: "details missing",
        illegible: "entry illegible",
        notRecommended: "not recommended"
      },
      place: { here: "allowed here", doctor: "doctor needed" },
      pay: { insurance: "covered by insurance", self: "self-pay" },
      why: "Why",
      calc: "Show calculation",
      calcHide: "Hide calculation",
      sources: "Sources",
      page: "p.",
      version: "version",
      asOf: "as of",
      open: "Open source",
      details: "Details",
      placeholder: "Ask in your own words …",
      send: "Send",
      mic: "Dictate",
      micStop: "Stop dictation",
      speak: "Speak",
      dropTitle: "Drop the vaccination booklet here",
      dropOver: "Release to read",
      dropPick: "or choose a photo / PDF",
      reading: "Reading the booklet …",
      skip: "Continue without booklet",
      thinking: "One moment …",
      year: "Year of birth",
      month: "Month of birth",
      day: "Day of birth",
      backYear: "Change year",
      backMonth: "Change month",
      more: (n) => n === 1 ? "1 more vaccine" : `${n} more vaccines`,
      showAll: "show all",
      collapse: "collapse",
      lang: "Language",
      skipIntro: "Click to skip",
      booklet: {
        partialHead: "Read, with gaps.",
        failedHead: "The vaccination booklet could not be read.",
        dateHead: "Please enter the date of birth yourself",
        photo: {
          photo_small: (n) => `Photo ${n}: too small – some lines may be missing.`,
          photo_blurry: (n) => `Photo ${n}: blurry – some lines may be missing.`,
          photo_dark: (n) => `Photo ${n}: too dark – some lines may be missing.`,
          page_unreadable: (n) => `Photo ${n}: unreadable – the other photos were read.`,
          timeout_page: (n) => `Photo ${n}: not read in time – please try again.`,
          name_differs: (n) => `Photo ${n}: a different name than on the first photo – from another booklet?`,
          not_an_image: (n) => `File ${n} is not an image.`
        },
        reason: {
          no_entries: "No vaccination entries were found in the photos.",
          too_many_photos: "12 photos at most per booklet.",
          service_unavailable: "Reading is not available right now.",
          all_unreadable: "None of the photos is readable.",
          birth_date_conflict: "The booklet shows two different dates.",
          birth_date_unclear: "The date in the booklet is unclear."
        },
        retake: "Retake",
        typeMissing: "Type the missing vaccinations",
        type: "Type the vaccinations",
        otherPhoto: "Another photo",
        continueRead: "Continue with what was read",
        toDate: "Continue to date of birth",
        textHint: "Type the vaccinations from the booklet – one per line, date as precise as known.",
        textPlaceholder: "Tetanus/diphtheria 03.2015 · Shingles 2023, 2 doses · Flu Oct 2025",
        textSend: "Send (Ctrl/⌘ + Enter)",
        textKeys: "Enter – new line · Ctrl/⌘ + Enter – send",
        textReading: "Reading your entries …"
      },
      signin: {
        login: "Username or GLN",
        password: "Password",
        submit: "Sign in",
        checking: "Checking …",
        failed: "Sign-in failed",
        tooMany: (n) => n > 0 ? `Too many attempts – try again in ${n} s` : "Too many attempts – try again later",
        expired: "Session expired – please sign in again",
        signOut: "Sign out"
      },
      check: {
        count: (i, n) => `${i} of ${n}`,
        asWritten: "The booklet says:",
        doubt: { date: "Date uncertain", product: "Vaccine not recognised", other: "Entry uncertain" },
        question: "Is this right?",
        confirm: "That’s right",
        illegible: "Illegible",
        correct: "Edit",
        back: "Back",
        hint: "Type the entry as it stands in the booklet – vaccination and date.",
        photo: "Excerpt from the vaccination booklet"
      },
      quote: ["“", "”"]
    },
    it: {
      status: {
        current: "aggiornato",
        series: "serie in corso",
        booster: "richiamo da fare",
        catchup: "recupero necessario",
        missing: "mancano dati",
        illegible: "iscrizione illeggibile",
        notRecommended: "non raccomandato"
      },
      place: { here: "permesso qui", doctor: "serve il medico" },
      pay: { insurance: "pagato dalla cassa malati", self: "a carico della persona" },
      why: "Perché",
      calc: "Mostra il calcolo",
      calcHide: "Nascondi il calcolo",
      sources: "Fonti",
      page: "p.",
      version: "Versione",
      asOf: "Stato",
      open: "Apri la fonte",
      details: "Dettagli",
      placeholder: "Chieda con parole sue …",
      send: "Invia",
      mic: "Dettare",
      micStop: "Termina la dettatura",
      speak: "Parli",
      dropTitle: "Trascini qui il libretto delle vaccinazioni",
      dropOver: "Rilasci per leggere",
      dropPick: "oppure scelga una foto / un PDF",
      reading: "Lettura del libretto …",
      skip: "Continua senza libretto",
      thinking: "Un momento …",
      year: "Anno di nascita",
      month: "Mese di nascita",
      day: "Giorno di nascita",
      backYear: "Cambia l’anno",
      backMonth: "Cambia il mese",
      more: (n) => n === 1 ? "1 altra vaccinazione" : `${n} altre vaccinazioni`,
      showAll: "mostra tutto",
      collapse: "riduci",
      lang: "Lingua",
      skipIntro: "Clicchi per saltare",
      booklet: {
        partialHead: "Letto, con lacune.",
        failedHead: "Il libretto delle vaccinazioni non ha potuto essere letto.",
        dateHead: "Inserisca personalmente la data di nascita",
        photo: {
          photo_small: (n) => `Foto ${n}: troppo piccola – forse mancano alcune righe.`,
          photo_blurry: (n) => `Foto ${n}: sfocata – forse mancano alcune righe.`,
          photo_dark: (n) => `Foto ${n}: troppo scura – forse mancano alcune righe.`,
          page_unreadable: (n) => `Foto ${n}: illeggibile – le altre foto sono state lette.`,
          timeout_page: (n) => `Foto ${n}: non letta in tempo – riprovi.`,
          name_differs: (n) => `Foto ${n}: nome diverso dalla prima foto – da un altro libretto?`,
          not_an_image: (n) => `Il file ${n} non è un’immagine.`
        },
        reason: {
          no_entries: "Sulle foto non si trovano iscrizioni di vaccinazioni.",
          too_many_photos: "Al massimo 12 foto per libretto.",
          service_unavailable: "La lettura al momento non è disponibile.",
          all_unreadable: "Nessuna foto è leggibile.",
          birth_date_conflict: "Nel libretto ci sono due date diverse.",
          birth_date_unclear: "La data nel libretto non è univoca."
        },
        retake: "Rifai la foto",
        typeMissing: "Inserisca le vaccinazioni mancanti",
        type: "Inserisca le vaccinazioni",
        otherPhoto: "Altra foto",
        continueRead: "Continua con quanto letto",
        toDate: "Avanti alla data di nascita",
        textHint: "Inserisca le vaccinazioni del libretto – una per riga, con la data più precisa possibile.",
        textPlaceholder: "Tetano/difterite 03.2015 · Herpes zoster 2023, 2 dosi · Influenza ott. 2025",
        textSend: "Invia (Ctrl/⌘ + Invio)",
        textKeys: "Invio – nuova riga · Ctrl/⌘ + Invio – invia",
        textReading: "Lettura dei dati …"
      },
      signin: {
        login: "Nome utente o GLN",
        password: "Password",
        submit: "Accedi",
        checking: "Verifica in corso …",
        failed: "Accesso non riuscito",
        tooMany: (n) => n > 0 ? `Troppi tentativi – riprovi tra ${n} s` : "Troppi tentativi – riprovi più tardi",
        expired: "Sessione scaduta – acceda di nuovo",
        signOut: "Esci"
      },
      check: {
        count: (i, n) => `${i} di ${n}`,
        asWritten: "Nel libretto c’è scritto:",
        doubt: { date: "Data incerta", product: "Vaccino non riconosciuto", other: "Iscrizione incerta" },
        question: "È corretto?",
        confirm: "È corretto",
        illegible: "Illeggibile",
        correct: "Correggi",
        back: "Indietro",
        hint: "Scriva l’iscrizione come è nel libretto – vaccinazione e data.",
        photo: "Estratto dal libretto delle vaccinazioni"
      },
      quote: ["«", "»"]
    }
  };
  function t(lang) {
    return STRINGS[lang] || STRINGS.de;
  }
  var LOCALE = { de: "de-CH", fr: "fr-CH", it: "it-CH", en: "en-GB" };
  function locale(lang) {
    return LOCALE[lang] || "de-CH";
  }
  function monthNames(lang) {
    const fmt = new Intl.DateTimeFormat(locale(lang), { month: "long", timeZone: "UTC" });
    return Array.from({ length: 12 }, (_, i) => fmt.format(new Date(Date.UTC(2001, i, 15))));
  }

  // src/Splash.jsx
  function Splash({ text = "Implace", lang = "de", onDone, contained = false, reducedMotion }) {
    const rm = useReducedMotion(reducedMotion);
    const [n, setN] = useState(rm ? text.length : 0);
    const [typing, setTyping] = useState(!rm);
    const [out, setOut] = useState(false);
    const [gone, setGone] = useState(false);
    const timers = useRef([]);
    const done = useRef(false);
    const rootRef = useRef(null);
    const caretRef = useRef(null);
    const finish = () => {
      if (done.current) return;
      done.current = true;
      timers.current.forEach(clearTimeout);
      setOut(true);
      timers.current = [setTimeout(() => {
        const el = caretRef.current;
        const r = !rm && el ? el.getBoundingClientRect() : null;
        onDone && onDone(r && r.width && r.height ? { left: r.left, top: r.top, width: r.width, height: r.height } : null);
        timers.current.push(setTimeout(() => setGone(true), 80));
      }, 320)];
    };
    useEffect(() => {
      const at = (ms, fn) => timers.current.push(setTimeout(fn, ms));
      if (rm) {
        at(1400, finish);
      } else {
        let ms = 420;
        for (let i = 1; i <= text.length; i++) {
          ms += 120 + Math.round(Math.random() * 90);
          at(ms, () => setN(i));
        }
        ms += 200;
        at(ms, () => setTyping(false));
        ms += 1100;
        at(ms, () => setTyping(true));
        for (let i = text.length - 1; i >= 0; i--) {
          ms += 135;
          at(ms, () => setN(i));
        }
        ms += 120;
        at(ms, () => setTyping(false));
        ms += 700;
        at(ms, finish);
      }
      const key = (e) => {
        if (e.key === "Tab") return;
        finish();
      };
      window.addEventListener("keydown", key);
      if (rootRef.current) rootRef.current.focus({ preventScroll: true });
      return () => {
        timers.current.forEach(clearTimeout);
        window.removeEventListener("keydown", key);
      };
    }, []);
    return /* @__PURE__ */ React.createElement(
      "div",
      {
        ref: rootRef,
        className: cx("im-splash", contained && "is-contained", out && "is-out", gone && "is-gone"),
        onClick: finish,
        tabIndex: -1,
        "aria-label": text
      },
      /* @__PURE__ */ React.createElement("div", { className: "im-splash-word wordmark", "aria-hidden": "true" }, text.slice(0, n).split("").map((ch, i) => /* @__PURE__ */ React.createElement("span", { key: i, className: cx("im-key", rm && "is-still") }, ch)), /* @__PURE__ */ React.createElement("span", { ref: caretRef, className: cx("im-caret", !typing && !rm && "is-blinking", rm && "is-hidden") })),
      /* @__PURE__ */ React.createElement("span", { className: "im-splash-hint caption" }, t(lang).skipIntro)
    );
  }

  // src/Controls.jsx
  var EMERGE_MS = 660;
  var MIC_R = 22;
  // the lifted capsule's top in the microphone button (34px button, 24px icon, capsule at y 1, lifted 3px)
  var MIC_CAP_TOP = 3;

  // src/SendButton.jsx — the syringe send button with its hover hint.
  // On hover (or keyboard focus) the syringe leans, the plunger gives a little, and the word
  // hops out under it like a desk lamp: crouch, leap, land with a squash. Leaving without a
  // press plays the way back, always from wherever the motion is at that moment.
  var E_RISE = "cubic-bezier(0.2, 0.8, 0.4, 1)";
  var E_FALL = "cubic-bezier(0.6, 0, 0.9, 0.5)";
  var E_SET = "cubic-bezier(0.3, 0, 0.3, 1)";
  var tf = (x, y, sx, sy) => `translate(${x}px, ${y}px) scale(${sx}, ${sy})`;
  var tilt = (deg, y) => `rotate(${deg}deg) translateY(${y}px)`;
  // The word sits on a half circle cupped around the syringe's foot, the mirror of the microphone's
  // arch, as far from the pressed plunger as the arch is from the lifted capsule. The syringe leans
  // toward the text, the plunger gives, the word pops out of the foot like a desk lamp: crouch,
  // stretch out, land in a squash.
  var SEND_HINT = {
    arc: {
      syr: {
        inMs: 440,
        in: [{ offset: 0, easing: E_SET }, { offset: 0.3, transform: tilt(3, 0.5), easing: "cubic-bezier(0.4, 0, 0.2, 1)" }, { offset: 0.72, transform: tilt(-13, 1.5), easing: E_SET }, { offset: 1, transform: tilt(-10, 1) }],
        outMs: 360,
        out: [{ offset: 0, easing: E_SET }, { offset: 0.55, transform: tilt(2.5, 0), easing: E_SET }, { offset: 1, transform: tilt(0, 0) }]
      },
      word: {
        inMs: 600, inDelay: 90,
        in: [
          { offset: 0, transform: tf(0, 0, 0.25, 0.25), opacity: 0, easing: E_SET },
          { offset: 0.16, transform: tf(0, 0, 0.6, 0.32), opacity: 1, easing: "cubic-bezier(0.5, 0, 0.3, 1)" },
          { offset: 0.4, transform: tf(0, 0, 0.9, 1.16), opacity: 1, easing: E_RISE },
          { offset: 0.56, transform: tf(0, 0, 1.03, 1.05), easing: E_FALL },
          { offset: 0.72, transform: tf(0, 0, 1.12, 0.86), easing: E_RISE },
          { offset: 0.87, transform: tf(0, 0, 0.98, 1.03), easing: E_SET },
          { offset: 1, transform: tf(0, 0, 1, 1), opacity: 1 }
        ],
        outMs: 320,
        out: [
          { offset: 0, easing: E_SET },
          { offset: 0.3, transform: tf(0, 0, 1.1, 0.84), opacity: 1, easing: E_RISE },
          { offset: 0.55, transform: tf(0, 0, 0.92, 1.1), opacity: 1, easing: E_FALL },
          { offset: 1, transform: tf(0, 0, 0.25, 0.25), opacity: 0 }
        ]
      }
    },
    // reduced motion: no tilt and no hop, the word only fades
    fade: {
      word: {
        inMs: 160, inDelay: 0,
        in: [{ offset: 0, transform: tf(0, 0, 1, 1), opacity: 0 }, { offset: 1, transform: tf(0, 0, 1, 1), opacity: 1 }],
        outMs: 140,
        out: [{ offset: 0 }, { offset: 1, transform: tf(0, 0, 1, 1), opacity: 0 }]
      }
    }
  };
  var ARC_LAYOUT = {
    // the mirror of the microphone's arch (MIC_ARC): same radius, never stretched
    arc: { span: 200, r0: 28, gapMin: 4, insetEm: 0.5, fill: false, dir: "down" }
  };
  // the microphone's arch, spaced so its letters read as far apart as the cup's (measured on the
  // rendered ink in Source Serif 4: the arch's tops fan out, so it takes a smaller gap than the cup)
  var MIC_ARC = { dir: "up", r0: 28, span: 200, gapMin: 2.5, inset: 0, fill: false };
  // where the pressed plunger's end sits in the send button, and how far the word keeps from it:
  // the same gap the microphone's arch keeps from the lifted capsule
  var SEND_FOOT = 41;
  var ARC_CLEAR_EM = 0.98;
  var SEND_HINTS = ["arc"];
  // Letters on a half circle, by their measured widths. "up" arches over the centre, tops outward;
  // "down" cups under it, tops inward. Where the letters crowd — at their bases for the arch, at their
  // tops for the cup — the spacing is measured on that circle and never drops under gapMin, so a cup
  // spreads its letters instead of squeezing their tops together. With fill, a short word is spread
  // to fill the span; a long one widens the radius. Returns { r, ext } with each letter's centre.
  function layArc(els, o) {
    const ws = els.map((el) => el.offsetWidth || 7);
    const hs = els.map((el) => el.offsetHeight || 18);
    const n = els.length;
    const total = ws.reduce((a, b) => a + b, 0);
    const span = o.span * Math.PI / 180;
    const gapMin = o.gapMin || 0;
    const ext = [];
    let r;
    const inset = o.inset || 0;
    r = Math.max(o.r0, (total + gapMin * (n - 1)) / span + inset);
    const ri = r - inset;
    const gap = n > 1 ? o.fill === false ? gapMin : Math.max(gapMin, (span * ri - total) / (n - 1)) : 0;
    let at = -(total + gap * (n - 1)) / 2;
    els.forEach((el, i) => {
      const th = (at + ws[i] / 2) / ri;
      at += ws[i] + gap;
      const phi = o.dir === "up" ? -Math.PI / 2 + th : Math.PI / 2 - th;
      const rot = o.dir === "up" ? th : -th;
      const x = r * Math.cos(phi), y = r * Math.sin(phi);
      el.style.left = x.toFixed(2) + "px";
      el.style.top = y.toFixed(2) + "px";
      el.style.transform = `translate(-50%, -50%) rotate(${(rot * 180 / Math.PI).toFixed(2)}deg)`;
      const c = Math.abs(Math.cos(rot)), sn = Math.abs(Math.sin(rot));
      ext.push({ x, y, hx: ws[i] / 2 * c + hs[i] / 2 * sn, hy: ws[i] / 2 * sn + hs[i] / 2 * c });
    });
    return { r, ext };
  }
  function clearArc(els) {
    els.forEach((el) => {
      el.style.left = el.style.top = el.style.transform = "";
    });
  }
  // re-lay when the webfonts arrive and widths change
  function useArcLayout(lay, deps) {
    useLayoutEffect(() => {
      let alive = true;
      lay();
      const f = document.fonts;
      const again = () => alive && lay();
      if (f && f.ready) f.ready.then(again);
      if (f && f.addEventListener) f.addEventListener("loadingdone", again);
      return () => {
        alive = false;
        if (f && f.removeEventListener) f.removeEventListener("loadingdone", again);
      };
    }, deps);
  }
  // play from the current state: the computed style already holds a running animation's value
  function hintPlay(el, frames, ms, delay, fromCurrent) {
    if (!el || typeof el.animate !== "function") return;
    const cs = getComputedStyle(el);
    const cur = { transform: cs.transform && cs.transform !== "none" ? cs.transform : "none", opacity: cs.opacity };
    if (el.getAnimations) el.getAnimations().forEach((a) => a.cancel());
    let fs = frames;
    if (fromCurrent || !frames[0].transform) fs = [Object.assign({}, frames[0], cur, { offset: 0 })].concat(frames.slice(1));
    el.animate(fs, { duration: ms, delay: fromCurrent ? 0 : delay || 0, fill: "both" });
  }
  function SendButton({ lang = "de", label, hintText, pressed = false, disabled = false, empty = false, hint = "arc", reducedMotion, type = "submit", onClick, show = false }) {
    const s = t(lang);
    const rm = useReducedMotion(reducedMotion);
    const v = hint && SEND_HINT[hint] && hint !== "fade" ? hint : null;
    const mode = v ? rm ? "fade" : v : null;
    const off = disabled || empty;
    const [on, setOn] = useState(false);
    const wrap = useRef(null);
    const shown = useRef(false);
    const word = hintText || s.send;
    const lay = v && ARC_LAYOUT[v];
    const arc = lay ? v : null;
    useArcLayout(() => {
      const w = wrap.current;
      if (!w) return;
      const els = Array.prototype.slice.call(w.querySelectorAll(".im-send-hint-l"));
      const inner = w.querySelector(".im-send-hint-in");
      const hintEl = w.querySelector(".im-send-hint");
      if (!lay) {
        clearArc(els);
        if (inner) inner.style.transformOrigin = "";
        if (hintEl) hintEl.style.top = "";
        return;
      }
      const fs = hintEl ? parseFloat(getComputedStyle(hintEl).fontSize) || 13 : 13;
      const res = layArc(els, Object.assign({}, lay, { inset: (lay.insetEm || 0) * fs }));
      // the cup's inner text edge (x-height, 0.19em inside the letter centres) keeps the microphone's gap
      if (hintEl) hintEl.style.top = (SEND_FOOT - (res.r - 0.19 * fs - ARC_CLEAR_EM * fs)).toFixed(1) + "px";
      if (inner) inner.style.transformOrigin = "0px 0px";
    }, [arc, word]);
    const run = (enter) => {
      const w = wrap.current;
      const spec = mode && SEND_HINT[mode];
      if (!w || !spec || shown.current === enter) return;
      shown.current = enter;
      setOn(enter);
      const svg = w.querySelector(".im-send-svg");
      const inner = w.querySelector(".im-send-hint-in");
      const letters = Array.prototype.slice.call(w.querySelectorAll(".im-send-hint-l"));
      if (spec.syr) hintPlay(svg, enter ? spec.syr.in : spec.syr.out, enter ? spec.syr.inMs : spec.syr.outMs, 0, true);
      if (spec.word) {
        const vis = inner && parseFloat(getComputedStyle(inner).opacity) > 0.02;
        hintPlay(inner, enter ? spec.word.in : spec.word.out, enter ? spec.word.inMs : spec.word.outMs, spec.word.inDelay, !enter || vis);
      }
    };
    // a new variant or language starts from rest
    useEffect(() => {
      const w = wrap.current;
      shown.current = false;
      setOn(false);
      if (w) w.querySelectorAll(".im-send-svg, .im-send-hint-in, .im-send-hint-l").forEach((el) => el.getAnimations && el.getAnimations().forEach((a) => a.cancel()));
    }, [mode, word]);
    // App change: the hint explains the button, so it shows on an empty field too (the plunger
    // stays put there, see implace.css); only a truly disabled button (reading) takes it back.
    useEffect(() => {
      if (disabled) run(false);
    }, [disabled]);
    // App change: `show` plays the hover hint without a pointer (after sign-in / the splash).
    useEffect(() => {
      if (!disabled) run(show);
    }, [show]);
    const enter = (e) => {
      if (disabled || e.pointerType === "touch") return;
      run(true);
    };
    const leave = (e) => {
      if (e.pointerType === "touch") return;
      run(false);
    };
    return /* @__PURE__ */ React.createElement(
      "span",
      {
        ref: wrap,
        className: "im-send-wrap",
        onPointerEnter: mode ? enter : void 0,
        onPointerLeave: mode ? leave : void 0,
        onFocus: mode ? (e) => {
          if (!disabled && e.target.matches && e.target.matches(":focus-visible")) run(true);
        } : void 0,
        onBlur: mode ? () => run(false) : void 0
      },
      /* @__PURE__ */ React.createElement("button", { type, className: cx("im-iconbtn", "im-send", empty && "is-empty", on && "is-hint"), "data-hint": mode || void 0, "aria-label": label || s.send, disabled: off, onClick }, /* @__PURE__ */ React.createElement(SendSyringe, { pressed })),
      mode && /* @__PURE__ */ React.createElement("span", { className: "im-send-hint caption", "data-v": mode, "data-arc": arc || void 0, "aria-hidden": "true", lang }, /* @__PURE__ */ React.createElement("span", { className: "im-send-hint-in" }, Array.from(word).map((ch, i) => /* @__PURE__ */ React.createElement("span", { key: i, className: "im-send-hint-l" }, ch === " " ? "\xA0" : ch))))
    );
  }
  function LangSwitch({ value = "de", onChange, langs = ["en", "de", "fr", "it"], label }) {
    const refs = useRef([]);
    const onKey = (e, i) => {
      const d = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
      if (!d) return;
      e.preventDefault();
      const j = (i + d + langs.length) % langs.length;
      onChange && onChange(langs[j]);
      refs.current[j] && refs.current[j].focus();
    };
    return /* @__PURE__ */ React.createElement("div", { className: "im-lang ui-label", role: "radiogroup", "aria-label": label || t(value).lang }, langs.map((l, i) => /* @__PURE__ */ React.createElement("span", { key: l, className: "im-lang-item" }, i > 0 && /* @__PURE__ */ React.createElement("span", { className: "im-lang-sep", "aria-hidden": "true" }, "/"), /* @__PURE__ */ React.createElement(
      "button",
      {
        ref: (el) => refs.current[i] = el,
        type: "button",
        role: "radio",
        "aria-checked": l === value,
        tabIndex: l === value ? 0 : -1,
        className: cx("im-lang-btn", l === value && "is-active"),
        lang: l,
        onClick: () => onChange && onChange(l),
        onKeyDown: (e) => onKey(e, i)
      },
      l.toUpperCase()
    ))));
  }
  // src/MicButton.jsx — the dictation button with its hover hint. On hover (or keyboard focus) the
  // capsule lifts out of its holder and turns glass, and the speak word bursts out of it letter by
  // letter onto a half circle over the microphone — flung out like a comic balloon, overshooting and
  // springing back onto the arc. Leaving pulls the letters back into the capsule, last one first.
  function micIn(r, i) {
    const sg = i % 2 ? 1 : -1;
    return [
      { offset: 0, transform: `translateY(${r}px) scale(0.2) rotate(${28 * sg}deg)`, opacity: 0, easing: "cubic-bezier(0.15, 0.85, 0.35, 1)" },
      { offset: 0.14, opacity: 1 },
      { offset: 0.46, transform: `translateY(${(-0.24 * r).toFixed(1)}px) scale(1.2) rotate(${-7 * sg}deg)`, opacity: 1, easing: E_SET },
      { offset: 0.66, transform: `translateY(${(0.09 * r).toFixed(1)}px) scale(0.93) rotate(${3 * sg}deg)`, easing: E_SET },
      { offset: 0.84, transform: `translateY(${(-0.03 * r).toFixed(1)}px) scale(1.03) rotate(${-1 * sg}deg)`, easing: E_SET },
      { offset: 1, transform: "translateY(0px) scale(1) rotate(0deg)", opacity: 1 }
    ];
  }
  function micOut(r, i) {
    const sg = i % 2 ? 1 : -1;
    return [
      { offset: 0, easing: E_SET },
      { offset: 0.3, transform: `translateY(${(-0.12 * r).toFixed(1)}px) scale(1.08) rotate(${4 * sg}deg)`, opacity: 1, easing: "cubic-bezier(0.55, 0, 0.85, 0.4)" },
      { offset: 1, transform: `translateY(${r}px) scale(0.2) rotate(${-20 * sg}deg)`, opacity: 0 }
    ];
  }
  function MicButton({ lang = "de", listening = false, disabled = false, onMic, hint = true, hintText, reducedMotion, show = false }) {
    const s = t(lang);
    const rm = useReducedMotion(reducedMotion);
    const mode = hint ? rm ? "fade" : "burst" : null;
    const [on, setOn] = useState(false);
    const wrap = useRef(null);
    const shown = useRef(false);
    const radius = useRef(MIC_R);
    const word = hintText || s.speak;
    useArcLayout(() => {
      const w = wrap.current;
      if (!w) return;
      const hintEl = w.querySelector(".im-mic-hint");
      const fs = hintEl ? parseFloat(getComputedStyle(hintEl).fontSize) || 13 : 13;
      // spaced like Д1 under the syringe: at least 4px where the letters crowd (here their bases)
      const res = layArc(Array.prototype.slice.call(w.querySelectorAll(".im-arc-l")), Object.assign({}, ARC_LAYOUT.arc, MIC_ARC));
      // the arch's baselines keep the same gap from the lifted capsule as the cup keeps from the plunger
      if (hintEl) hintEl.style.top = (MIC_CAP_TOP - ARC_CLEAR_EM * fs + res.r - 0.29 * fs).toFixed(1) + "px";
      radius.current = res.r;

    }, [mode, word]);
    const run = (enter) => {
      const w = wrap.current;
      if (!w || !mode || shown.current === enter) return;
      shown.current = enter;
      setOn(enter);
      if (mode === "fade") {
        const spec = SEND_HINT.fade.word;
        hintPlay(w.querySelector(".im-mic-hint-in"), enter ? spec.in : spec.out, enter ? spec.inMs : spec.outMs, 0, true);
        return;
      }
      const gs = Array.prototype.slice.call(w.querySelectorAll(".im-arc-g"));
      const r = radius.current, n = gs.length;
      gs.forEach((g, i) => {
        if (enter) hintPlay(g, micIn(r, i), 560, 90 + i * 30, parseFloat(getComputedStyle(g).opacity) > 0.02);
        else {
          hintPlay(g, micOut(r, i), 240, 0, true);
          const a = g.getAnimations ? g.getAnimations()[0] : null;
          if (a) a.effect.updateTiming({ delay: (n - 1 - i) * 25 });
        }
      });
    };
    useEffect(() => {
      const w = wrap.current;
      shown.current = false;
      setOn(false);
      if (w) w.querySelectorAll(".im-arc-g, .im-mic-hint-in").forEach((el) => el.getAnimations && el.getAnimations().forEach((a) => a.cancel()));
    }, [mode, word]);
    useEffect(() => {
      if (disabled) run(false);
    }, [disabled]);
    // App change: `show` plays the hover hint without a pointer (after sign-in / the splash).
    useEffect(() => {
      if (!disabled) run(show);
    }, [show]);
    return /* @__PURE__ */ React.createElement(
      "span",
      {
        ref: wrap,
        className: "im-mic-wrap",
        onPointerEnter: mode ? (e) => {
          if (!disabled && e.pointerType !== "touch") run(true);
        } : void 0,
        onPointerLeave: mode ? (e) => {
          if (e.pointerType !== "touch") run(false);
        } : void 0,
        onFocus: mode ? (e) => {
          if (!disabled && e.target.matches && e.target.matches(":focus-visible")) run(true);
        } : void 0,
        onBlur: mode ? () => run(false) : void 0
      },
      /* @__PURE__ */ React.createElement(
        "button",
        {
          type: "button",
          className: cx("im-iconbtn", "im-mic", listening && "is-on", on && "is-hint"),
          "aria-pressed": listening,
          "aria-label": listening ? s.micStop : s.mic,
          onClick: () => onMic && onMic(!listening),
          disabled
        },
        /* @__PURE__ */ React.createElement(MicCompact, { on: listening })
      ),
      mode && /* @__PURE__ */ React.createElement("span", { className: "im-mic-hint caption", "data-v": mode, "aria-hidden": "true", lang }, /* @__PURE__ */ React.createElement("span", { className: "im-mic-hint-in" }, Array.from(word).map((ch, i) => /* @__PURE__ */ React.createElement("span", { key: i, className: "im-arc-l" }, /* @__PURE__ */ React.createElement("span", { className: "im-arc-g" }, ch === " " ? "\xA0" : ch)))))
    );
  }
  // step 0 → 1: a field grows out of the splash caret (QueryField, SignIn); returns the --im-from-* style
  function useEmerge(formRef, from, rm) {
    const [emerge, setEmerge] = useState(null);
    useLayoutEffect(() => {
      const el = formRef.current;
      const c = from && typeof from.getBoundingClientRect === "function" ? from.getBoundingClientRect() : from;
      if (rm || !el || !c || !c.width || !c.height) return void 0;
      const f = el.getBoundingClientRect();
      if (!f.width || !f.height) return void 0;
      const k = el.offsetWidth ? f.width / el.offsetWidth : 1;
      const cl = c.left != null ? c.left : c.x, ct = c.top != null ? c.top : c.y;
      setEmerge({
        "--im-from-x": ((cl + c.width / 2 - (f.left + f.width / 2)) / k).toFixed(1) + "px",
        "--im-from-y": ((ct + c.height / 2 - (f.top + f.height / 2)) / k).toFixed(1) + "px",
        "--im-from-sx": (c.width / f.width).toFixed(4),
        "--im-from-sy": (c.height / f.height).toFixed(4)
      });
      const id = setTimeout(() => setEmerge(null), EMERGE_MS);
      return () => clearTimeout(id);
    }, []);
    return emerge;
  }
  function QueryField({
    lang = "de",
    value,
    defaultValue = "",
    onChange,
    onSubmit,
    onMic,
    listening = false,
    placeholder,
    autoFocus = false,
    disabled = false,
    from,
    reducedMotion,
    sendHint = "arc",
    micHint = true,
    hintFor = 0
  }) {
    const s = t(lang);
    const rm = useReducedMotion(reducedMotion);
    // App change: both hints show on their own for `hintFor` ms once the field has emerged.
    const [demo, setDemo] = useState(false);
    useEffect(() => {
      if (!hintFor) return;
      const wait = from ? 700 : 300;
      const on = setTimeout(() => setDemo(true), wait);
      const off = setTimeout(() => setDemo(false), wait + hintFor);
      return () => {
        clearTimeout(on);
        clearTimeout(off);
      };
    }, []);
    const [inner, setInner] = useState(defaultValue);
    const v = value != null ? value : inner;
    const [pressed, setPressed] = useState(false);
    const ta = useRef(null);
    const tm = useRef(0);
    const formRef = useRef(null);
    useLayoutEffect(() => {
      const el = ta.current;
      if (!el) return;
      el.style.height = "auto";
      el.style.height = el.scrollHeight + "px";
    }, [v, lang]);
    const emerge = useEmerge(formRef, from, rm);
    useEffect(() => {
      if (autoFocus && ta.current) ta.current.focus({ preventScroll: true });
      return () => clearTimeout(tm.current);
    }, []);
    const set = (x) => {
      if (value == null) setInner(x);
      onChange && onChange(x);
    };
    const submit = () => {
      const q = v.trim();
      if (!q || disabled) return;
      setPressed(true);
      clearTimeout(tm.current);
      tm.current = setTimeout(() => setPressed(false), 320);
      onSubmit && onSubmit(q);
    };
    const empty = !v.trim();
    return /* @__PURE__ */ React.createElement(
      "form",
      {
        ref: formRef,
        className: cx("im-field", listening && "is-listening", disabled && "is-disabled", emerge && "is-emerging"),
        style: emerge || void 0,
        onSubmit: (e) => {
          e.preventDefault();
          submit();
        }
      },
      /* @__PURE__ */ React.createElement(
        "textarea",
        {
          ref: ta,
          className: "im-field-input query",
          rows: 1,
          value: v,
          lang,
          placeholder: placeholder || s.placeholder,
          "aria-label": placeholder || s.placeholder,
          disabled,
          onChange: (e) => set(e.target.value),
          onKeyDown: (e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }
        }
      ),
      /* @__PURE__ */ React.createElement("div", { className: "im-field-actions" }, /* @__PURE__ */ React.createElement(MicButton, { lang, listening, disabled, onMic, hint: micHint, reducedMotion: rm, show: demo }), /* @__PURE__ */ React.createElement(SendButton, { lang, pressed, disabled, empty, hint: sendHint, reducedMotion: rm, show: demo, onClick: (e) => {
        e.preventDefault();
        submit();
      } }))
    );
  }
  function BookletDrop({ lang = "de", onFile, onFiles, onSkip, reading = false, accept = "image/*,application/pdf" }) {
    const s = t(lang);
    const [over, setOver] = useState(false);
    const depth = useRef(0);
    const input = useRef(null);
    const take = (files) => {
      const list = files ? Array.from(files) : [];
      if (list.length && onFiles) onFiles(list);
      else if (list[0] && onFile) onFile(list[0]);
    };
    return /* @__PURE__ */ React.createElement("div", { className: "im-drop-wrap" }, /* @__PURE__ */ React.createElement(
      "div",
      {
        className: cx("im-drop", over && "is-over", reading && "is-reading"),
        role: "button",
        tabIndex: reading ? -1 : 0,
        "aria-label": `${s.dropTitle} — ${s.dropPick}`,
        "aria-busy": reading || void 0,
        onClick: () => !reading && input.current && input.current.click(),
        onKeyDown: (e) => {
          if (!reading && (e.key === "Enter" || e.key === " ")) {
            e.preventDefault();
            input.current && input.current.click();
          }
        },
        onDragEnter: (e) => {
          e.preventDefault();
          depth.current += 1;
          setOver(true);
        },
        onDragOver: (e) => e.preventDefault(),
        onDragLeave: () => {
          depth.current = Math.max(0, depth.current - 1);
          if (!depth.current) setOver(false);
        },
        onDrop: (e) => {
          e.preventDefault();
          depth.current = 0;
          setOver(false);
          take(e.dataTransfer && e.dataTransfer.files);
        }
      },
      /* @__PURE__ */ React.createElement(Icon, { name: "booklet", size: 48, className: "im-drop-icon" }),
      /* @__PURE__ */ React.createElement("div", { className: "im-drop-title heading" }, reading ? s.reading : over ? s.dropOver : s.dropTitle),
      reading ? /* @__PURE__ */ React.createElement(Thinking, { lang }) : /* @__PURE__ */ React.createElement("div", { className: "im-drop-pick body" }, s.dropPick),
      /* @__PURE__ */ React.createElement("input", { ref: input, type: "file", accept, multiple: !!onFiles, hidden: true, onChange: (e) => {
        take(e.target.files);
        e.target.value = "";
      } })
    ), !reading && /* @__PURE__ */ React.createElement("button", { type: "button", className: "im-textbtn control", onClick: () => onSkip && onSkip() }, s.skip));
  }
  function Thinking({ lang = "de", label, reducedMotion, className }) {
    const rm = useReducedMotion(reducedMotion);
    return /* @__PURE__ */ React.createElement("div", { className: cx("im-thinking", rm && "is-still", className), role: "status" }, /* @__PURE__ */ React.createElement("span", { className: "im-dot" }), /* @__PURE__ */ React.createElement("span", { className: "im-dot" }), /* @__PURE__ */ React.createElement("span", { className: "im-dot" }), /* @__PURE__ */ React.createElement("span", { className: "im-sr" }, label || t(lang).thinking));
  }

  // src/DateWheel.jsx
  var ROWS = 17;
  var HALF = (ROWS - 1) / 2;
  var DELTA = 13 * Math.PI / 180;
  var F = 40;
  var DRAG_PX = 26;
  var daysIn = (y, m) => new Date(y, m, 0).getDate();
  var pad = (n) => String(n).padStart(2, "0");
  function rowTheta(sDist) {
    return DELTA * (sDist + 0.9 * Math.tanh(1.25 * sDist));
  }
  function DateWheel({
    lang = "de",
    minYear,
    maxYear,
    initialYear = 1958,
    today,
    target,
    onChange,
    onPhaseChange,
    goBack,
    size = 400,
    reducedMotion,
    autoFocus = false
  }) {
    const rm = useReducedMotion(reducedMotion);
    const s = t(lang);
    const names = useMemo(() => monthNames(lang), [lang]);
    const now = useMemo(() => today ? new Date(today) : /* @__PURE__ */ new Date(), [today && String(today)]);
    const nowY = now.getFullYear();
    const nowM = now.getMonth() + 1;
    const nowD = now.getDate();
    const maxY = maxYear != null ? maxYear : nowY - 16;
    const minY = minYear != null ? minYear : nowY - 110;
    const clampY = (y) => clamp(Math.round(y), minY, maxY);
    const [phase, setPhase] = useState("year");
    const [year, setYear] = useState(null);
    const [month, setMonth] = useState(null);
    const [day, setDay] = useState(null);
    const [hoverM, setHoverM] = useState(null);
    const [kbdM, setKbdM] = useState(null);
    const [focusD, setFocusD] = useState(1);
    const root = useRef(null);
    const yearsEl = useRef(null);
    const ringEl = useRef(null);
    const daysEl = useRef(null);
    const headEl = useRef(null);
    const centreEl = useRef(null);
    const measureEl = useRef(null);
    const glyphs = useRef([]);
    const ringBtns = useRef([]);
    const dayBtns = useRef([]);
    const st = useRef(null);
    if (!st.current) {
      st.current = { pos: clamp(initialYear, minY, maxY), vel: 0, drag: null, spin: null, pM: 0, pD: 0, tM: 0, tD: 0, last: 0, raf: 0, natW: 23.2, buf: "", bufT: 0, wheelT: 0, ariaY: null, input: "pointer" };
    }
    const live = useRef({});
    live.current = { year, month, minY, maxY, size, rm, phase, onChange, onPhaseChange, nowY, nowM, nowD };
    const isFuture = (y, m, d) => y > nowY || y === nowY && (m > nowM || m === nowM && d > nowD);
    const monthOff = (y, m) => y > nowY || y === nowY && m > nowM;
    const paint = () => {
      const S = st.current;
      const L = live.current;
      const sz = L.size;
      const R = sz * 0.4;
      const c0 = sz / 2;
      const eM = easeInOutCubic(S.pM);
      const eD = easeInOutCubic(S.pD);
      const natW = S.natW;
      const base = Math.round(S.pos);
      for (let r = 0; r < ROWS; r++) {
        const els = glyphs.current[r];
        if (!els) continue;
        const y = base + (r - HALF);
        const sDist = y - S.pos;
        const inRange = y >= L.minY && y <= L.maxY;
        const isSel = L.year === y && S.pM > 0;
        const lens = Math.exp(-3 * sDist * sDist);
        let th = rowTheta(sDist);
        if (!isSel) th += (sDist >= 0 ? 1 : -1) * eM * 1.4;
        const at = Math.min(Math.abs(th), Math.PI / 2);
        const cth = Math.cos(at);
        const sech = 1 / Math.cosh(1.25 * sDist);
        const pitch = R * DELTA * (1 + 1.125 * sech * sech) * cth;
        const rowFont = pitch * 0.92;
        const chord = 2 * R * cth;
        let spacing = chord * 0.235 * (1 + 0.16 * lens);
        const gw = Math.min(spacing * 0.92, rowFont / F * natW * 2.1);
        let sx = gw / natW;
        let sy = rowFont / F;
        let yRow = R * Math.sin(Math.sign(th) * at);
        let bow = 0.065 * R * Math.pow(Math.sin(at), 2);
        let op = inRange ? 1 - smoothstep(1, 1.5, Math.abs(th)) : 0;
        op *= 0.35 + 0.65 * Math.max(lens, cth * cth * cth);
        if (!isSel) op *= (1 - eM) * (1 - eM);
        if (isSel) {
          const k = 60 / F;
          sx = lerp(sx, k, eM);
          sy = lerp(sy, k, eM);
          spacing = lerp(spacing, natW * k * 1.02, eM);
          yRow = lerp(yRow, 0, eM);
          bow = lerp(bow, 0, eM);
          op = lerp(op, 1, eM) * (1 - smoothstep(0, 0.35, S.pD));
        }
        const str = String(y);
        for (let j = 0; j < 4; j++) {
          const el = els[j];
          if (!el) continue;
          if (op < 0.01) {
            if (el.style.visibility !== "hidden") el.style.visibility = "hidden";
            continue;
          }
          const u = (j - 1.5) / 1.5;
          const sg = yRow < 0 ? 1 : -1;
          const dy = sg * bow * u * u;
          const rot = Math.atan(sg * 2 * bow * u / (1.5 * spacing)) * 180 / Math.PI;
          const x = c0 + (j - 1.5) * spacing;
          const yy = c0 + yRow + dy;
          if (el.textContent !== str[j]) el.textContent = str[j];
          el.style.visibility = "visible";
          el.style.opacity = op.toFixed(3);
          el.style.transform = `translate(${x.toFixed(1)}px,${yy.toFixed(1)}px) rotate(${rot.toFixed(2)}deg) scale(${sx.toFixed(3)},${sy.toFixed(3)}) translate(-50%,-50%)`;
        }
      }
      const Rr = R * 0.97;
      const open = Math.sin(eM * Math.PI / 2);
      for (let m = 1; m <= 12; m++) {
        const el = ringBtns.current[m];
        if (!el) continue;
        const a = m * Math.PI / 6;
        const upper = Math.cos(a) > 0;
        let op = smoothstep(upper ? 0.3 : 0.08, upper ? 1 : 0.8, eM) * (1 - eD) * (1 - eD);
        const spread = 1 + 0.22 * eD;
        const x = c0 + Rr * Math.sin(a) * spread;
        const y = c0 - Rr * Math.cos(a) * open * spread;
        const sc = 1 - 0.25 * eD;
        if (op < 0.01) {
          el.style.visibility = "hidden";
          continue;
        }
        el.style.visibility = "visible";
        el.style.opacity = op.toFixed(3);
        el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) scale(${sc.toFixed(3)},${(sc * (0.25 + 0.75 * open)).toFixed(3)}) translate(-50%,-50%)`;
      }
      const N2 = L.year && L.month ? daysIn(L.year, L.month) : 0;
      const cw = sz * 0.118;
      const ch = sz * 0.104;
      const gx = c0 - 3 * cw;
      const gy = c0 - sz * 0.16;
      for (let d = 1; d <= 31; d++) {
        const el = dayBtns.current[d];
        if (!el) continue;
        if (d > N2 || S.pD <= 1e-3) {
          el.style.visibility = "hidden";
          continue;
        }
        const a = (d - 1) / N2 * Math.PI * 2;
        const local = clamp((S.pD - 0.35 * (d - 1) / N2) / 0.65, 0, 1);
        const e = easeOutCubic(local);
        const x = lerp(c0 + Rr * Math.sin(a), gx + (d - 1) % 7 * cw, e);
        const y = lerp(c0 - Rr * Math.cos(a), gy + Math.floor((d - 1) / 7) * ch, e);
        el.style.visibility = e < 0.01 ? "hidden" : "visible";
        el.style.opacity = e.toFixed(3);
        el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) scale(${(0.6 + 0.4 * e).toFixed(3)}) translate(-50%,-50%)`;
      }
      if (headEl.current) {
        headEl.current.style.opacity = eD.toFixed(3);
        headEl.current.style.transform = `translateY(${((1 - eD) * 10).toFixed(1)}px)`;
        headEl.current.style.visibility = eD < 0.01 ? "hidden" : "visible";
      }
      if (yearsEl.current) yearsEl.current.style.pointerEvents = L.phase === "year" && S.pM < 0.02 ? "auto" : "none";
      if (centreEl.current) centreEl.current.style.pointerEvents = L.phase === "month" ? "auto" : "none";
    };
    const tick = (tnow) => {
      const S = st.current;
      const L = live.current;
      S.raf = 0;
      const dt = S.last ? Math.min(0.05, (tnow - S.last) / 1e3) : 0.016;
      S.last = tnow;
      let active = false;
      if (S.spin) {
        const p = S.spin.dur > 0 ? clamp((tnow - S.spin.t0) / S.spin.dur, 0, 1) : 1;
        S.pos = lerp(S.spin.from, S.spin.to, easeInOutCubic(p));
        S.vel = 0;
        if (p >= 1) S.spin = null;
        else active = true;
      } else if (S.drag) {
        active = true;
      } else if (Math.abs(S.vel) > 0.5) {
        S.pos += S.vel * dt;
        S.vel *= Math.exp(-dt * 3.2);
        if (S.pos < L.minY - 0.45 || S.pos > L.maxY + 0.45) {
          S.pos = clamp(S.pos, L.minY - 0.45, L.maxY + 0.45);
          S.vel = 0;
        }
        active = true;
      } else if (tnow - S.wheelT > 140) {
        S.vel = 0;
        const goal = clamp(Math.round(S.pos), L.minY, L.maxY);
        const d = goal - S.pos;
        if (Math.abs(d) > 15e-4) {
          S.pos += d * (L.rm ? 1 : 1 - Math.exp(-dt * 14));
          active = true;
        } else S.pos = goal;
      } else active = true;
      const k = L.rm ? 60 : 1;
      if (S.pM !== S.tM) {
        S.pM = S.tM > S.pM ? Math.min(S.tM, S.pM + dt * k / 0.9) : Math.max(S.tM, S.pM - dt * k / 0.75);
        active = true;
      }
      if (S.pD !== S.tD && S.pM >= 1 - 1e-6) {
        S.pD = S.tD > S.pD ? Math.min(S.tD, S.pD + dt * k / 0.85) : Math.max(S.tD, S.pD - dt * k / 0.6);
        active = true;
      } else if (S.pD !== S.tD && S.tD === 0) {
        S.pD = Math.max(0, S.pD - dt * k / 0.6);
        active = true;
      }
      paint();
      const ry = clamp(Math.round(S.pos), L.minY, L.maxY);
      if (ry !== S.ariaY && yearsEl.current) {
        S.ariaY = ry;
        yearsEl.current.setAttribute("aria-valuenow", String(ry));
        yearsEl.current.setAttribute("aria-valuetext", String(ry));
      }
      if (active) S.raf = requestAnimationFrame(tick);
      else S.last = 0;
    };
    const kick = () => {
      if (!st.current.raf) st.current.raf = requestAnimationFrame(tick);
    };
    const spinTo = (y, dur) => {
      const S = st.current;
      const L = live.current;
      const goal = clamp(Math.round(y), L.minY, L.maxY);
      if (L.rm) {
        S.spin = null;
        S.pos = goal;
      } else {
        S.spin = { from: S.pos, to: goal, t0: performance.now(), dur: dur != null ? dur : clamp(180 + 18 * Math.abs(goal - S.pos), 220, 1400) };
      }
      S.vel = 0;
      kick();
    };
    const spinBy = (n) => {
      const S = st.current;
      spinTo((S.spin ? S.spin.to : Math.round(S.pos)) + n, 220);
    };
    const selectYear = (y) => {
      const S = st.current;
      const L = live.current;
      if (y < L.minY || y > L.maxY) return;
      S.spin = null;
      S.vel = 0;
      S.pos = y;
      live.current.year = y;
      setYear(y);
      setKbdM(null);
      S.tM = 1;
      S.tD = 0;
      setPhase("month");
      kick();
    };
    const selectMonth = (m) => {
      const L = live.current;
      if (!L.year || monthOff(L.year, m)) return;
      live.current.month = m;
      setMonth(m);
      setHoverM(null);
      const N2 = daysIn(L.year, m);
      setFocusD((d) => clamp(d, 1, N2));
      st.current.tD = 1;
      setPhase("day");
      kick();
    };
    const selectDay = (d) => {
      const L = live.current;
      if (!L.year || !L.month || isFuture(L.year, L.month, d)) return;
      setDay(d);
      setFocusD(d);
      if (L.onChange) L.onChange({ year: L.year, month: L.month, day: d, iso: `${L.year}-${pad(L.month)}-${pad(d)}` });
    };
    const backToYear = () => {
      const S = st.current;
      S.tD = 0;
      S.tM = 0;
      setPhase("year");
      kick();
    };
    const backToMonth = () => {
      st.current.tD = 0;
      setPhase("month");
      kick();
    };
    // App addition: visible "Jahr ändern / Monat ändern" buttons outside the wheel step back here.
    useEffect(() => {
      if (!goBack) return;
      if (goBack.to === "year") backToYear();
      else if (live.current.phase === "day") backToMonth();
    }, [goBack && goBack.key]);
    useLayoutEffect(() => {
      const measure = () => {
        if (measureEl.current && measureEl.current.offsetWidth) st.current.natW = measureEl.current.offsetWidth;
        paint();
      };
      measure();
      if (document.fonts && document.fonts.ready) document.fonts.ready.then(measure);
      if (autoFocus && yearsEl.current) yearsEl.current.focus({ preventScroll: true });
      return () => {
        if (st.current.raf) cancelAnimationFrame(st.current.raf);
        st.current.raf = 0;
        clearTimeout(st.current.bufT);
      };
    }, []);
    useLayoutEffect(() => {
      paint();
    });
    useEffect(() => {
      const el = yearsEl.current;
      if (!el) return void 0;
      const onWheel = (e) => {
        if (live.current.phase !== "year") return;
        e.preventDefault();
        const S = st.current;
        const L = live.current;
        S.spin = null;
        S.vel = 0;
        const d = e.deltaMode === 1 ? e.deltaY * 0.34 : e.deltaMode === 2 ? e.deltaY * 3 : e.deltaY * 0.01;
        S.pos = clamp(S.pos + d, L.minY - 0.45, L.maxY + 0.45);
        S.wheelT = performance.now();
        kick();
      };
      el.addEventListener("wheel", onWheel, { passive: false });
      return () => el.removeEventListener("wheel", onWheel);
    }, []);
    useEffect(() => {
      if (onPhaseChange) onPhaseChange(phase);
      const el = root.current;
      if (!el || !el.contains(document.activeElement)) return;
      const to = phase === "year" ? yearsEl.current : phase === "month" ? ringEl.current : dayBtns.current[focusD];
      if (to) to.focus({ preventScroll: true });
    }, [phase]);
    useEffect(() => {
      if (phase !== "day") return;
      const el = dayBtns.current[focusD];
      if (el && daysEl.current && daysEl.current.contains(document.activeElement)) el.focus({ preventScroll: true });
    }, [focusD]);
    const targetKey = target ? `${target.year}-${target.month || ""}-${target.day || ""}` : "";
    useEffect(() => {
      if (!target) return void 0;
      const S = st.current;
      const L = live.current;
      const ty = clamp(target.year, L.minY, L.maxY);
      const fast = L.rm;
      const timers = [];
      const at = (ms2, fn) => timers.push(setTimeout(fn, ms2));
      let ms = 0;
      if (S.tM > 0 || S.tD > 0) {
        S.tD = 0;
        S.tM = 0;
        setPhase("year");
        kick();
        ms += fast ? 40 : 950;
      }
      const spinDur = clamp(180 + 18 * Math.abs(ty - S.pos), 220, 1400);
      at(ms, () => spinTo(ty, fast ? 0 : clamp(320 + 22 * Math.abs(ty - st.current.pos), 500, 1600)));
      ms += fast ? 40 : Math.max(spinDur, 500) + 600;
      at(ms, () => selectYear(ty));
      ms += fast ? 40 : 1050;
      if (target.month) {
        at(ms, () => setHoverM(target.month));
        ms += fast ? 40 : 520;
        at(ms, () => selectMonth(target.month));
        ms += fast ? 40 : 1e3;
        if (target.day) at(ms, () => selectDay(target.day));
      }
      return () => timers.forEach(clearTimeout);
    }, [targetKey]);
    const onPointerDown = (e) => {
      if (live.current.phase !== "year" || e.button > 0) return;
      const S = st.current;
      e.currentTarget.setPointerCapture && e.currentTarget.setPointerCapture(e.pointerId);
      S.spin = null;
      S.vel = 0;
      S.drag = { y0: e.clientY, pos0: S.pos, lastY: e.clientY, lastT: performance.now(), moved: 0, vy: 0 };
      kick();
    };
    const onPointerMove = (e) => {
      const S = st.current;
      const D = S.drag;
      if (!D) return;
      const L = live.current;
      const dy = e.clientY - D.y0;
      S.pos = clamp(D.pos0 - dy / DRAG_PX, L.minY - 0.45, L.maxY + 0.45);
      const tn = performance.now();
      const dts = (tn - D.lastT) / 1e3;
      if (dts > 0) D.vy = D.vy * 0.6 + -(e.clientY - D.lastY) / DRAG_PX / dts * 0.4;
      D.lastY = e.clientY;
      D.lastT = tn;
      D.moved = Math.max(D.moved, Math.abs(dy));
    };
    const onPointerUp = (e) => {
      const S = st.current;
      const D = S.drag;
      if (!D) return;
      S.drag = null;
      const L = live.current;
      if (D.moved < 5) {
        const rect = yearsEl.current.getBoundingClientRect();
        const rel = e.clientY - rect.top - rect.height / 2;
        const R = L.size * 0.4 * rect.height / L.size;
        const base = Math.round(S.pos);
        let best = base;
        let bestD = Infinity;
        for (let k = -HALF; k <= HALF; k++) {
          const y = base + k;
          if (y < L.minY || y > L.maxY) continue;
          const th = rowTheta(y - S.pos);
          if (Math.abs(th) > 1.45) continue;
          const d = Math.abs(R * Math.sin(th) - rel);
          if (d < bestD) {
            bestD = d;
            best = y;
          }
        }
        if (best === base && Math.abs(S.pos - base) < 0.35) selectYear(base);
        else spinTo(best);
      } else {
        S.vel = L.rm ? 0 : clamp(D.vy, -45, 45);
        if (Math.abs(S.vel) < 1.2) S.vel = 0;
      }
      kick();
    };
    const onYearsKey = (e) => {
      const S = st.current;
      const L = live.current;
      const k = e.key;
      if (k === "ArrowDown") spinBy(1);
      else if (k === "ArrowUp") spinBy(-1);
      else if (k === "PageDown") spinBy(10);
      else if (k === "PageUp") spinBy(-10);
      else if (k === "Home") spinTo(L.minY);
      else if (k === "End") spinTo(L.maxY);
      else if (k === "Enter" || k === " ") selectYear(clamp(Math.round(S.spin ? S.spin.to : S.pos), L.minY, L.maxY));
      else if (/^[0-9]$/.test(k)) {
        S.buf = (S.buf + k).slice(-4);
        clearTimeout(S.bufT);
        const b = S.buf;
        const n = parseInt(b, 10);
        let goal = null;
        if (b.length === 4) {
          goal = n;
          S.buf = "";
        } else if (b.length === 3) goal = n * 10;
        else if (b.length === 2) {
          if (n === 19 || n === 20) goal = n === 19 ? 1950 : 2e3;
          else {
            goal = 1900 + n <= L.maxY && 1900 + n >= L.minY ? 1900 + n : 2e3 + n;
            S.buf = "";
          }
        } else if (n >= 3) goal = 1900 + n * 10;
        if (goal != null) spinTo(goal);
        S.bufT = setTimeout(() => S.buf = "", 1300);
      } else return;
      e.preventDefault();
    };
    const firstOpenMonth = () => {
      for (let m = 1; m <= 12; m++) if (!monthOff(year, m)) return m;
      return 1;
    };
    const onRingKey = (e) => {
      const k = e.key;
      const cur = kbdM || month || firstOpenMonth();
      const move = (d) => {
        let m = cur;
        for (let i = 0; i < 12; i++) {
          m = (m - 1 + d + 12) % 12 + 1;
          if (!monthOff(year, m)) break;
        }
        setKbdM(m);
      };
      if (k === "ArrowRight" || k === "ArrowDown") move(1);
      else if (k === "ArrowLeft" || k === "ArrowUp") move(-1);
      else if (k === "Enter" || k === " ") selectMonth(cur);
      else if (k === "Escape" || k === "Backspace") backToYear();
      else if (/^[0-9]$/.test(k)) {
        const S = st.current;
        S.buf = (S.buf + k).slice(-2);
        clearTimeout(S.bufT);
        let m = parseInt(S.buf, 10);
        if (m > 12 || m < 1) {
          S.buf = k;
          m = parseInt(k, 10);
        }
        if (m >= 1 && m <= 12 && !monthOff(year, m)) setKbdM(m);
        S.bufT = setTimeout(() => S.buf = "", 800);
      } else return;
      e.preventDefault();
    };
    const N = year && month ? daysIn(year, month) : 0;
    const onDaysKey = (e) => {
      const k = e.key;
      const go = (d) => setFocusD(clamp(d, 1, N));
      if (k === "ArrowRight") go(focusD + 1);
      else if (k === "ArrowLeft") go(focusD - 1);
      else if (k === "ArrowDown") go(focusD + 7);
      else if (k === "ArrowUp") go(focusD - 7);
      else if (k === "Home") go(1);
      else if (k === "End") go(N);
      else if (k === "Escape" || k === "Backspace") backToMonth();
      else return;
      e.preventDefault();
    };
    const named = hoverM || (kbdM && phase === "month" ? kbdM : null);
    const idBase = useRef("im-w" + Math.random().toString(36).slice(2, 7)).current;
    return /* @__PURE__ */ React.createElement(
      "div",
      {
        ref: root,
        className: cx("im-wheel", "is-" + phase),
        style: { width: size, height: size },
        lang,
        onKeyDownCapture: () => st.current.input = "key",
        onPointerDownCapture: () => st.current.input = "pointer"
      },
      /* @__PURE__ */ React.createElement("span", { ref: measureEl, className: "im-glyph im-glyph-measure", "aria-hidden": "true" }, "0"),
      /* @__PURE__ */ React.createElement(
        "div",
        {
          ref: yearsEl,
          className: "im-wheel-years",
          role: "spinbutton",
          tabIndex: phase === "year" ? 0 : -1,
          "aria-label": s.year,
          "aria-valuemin": minY,
          "aria-valuemax": maxY,
          "aria-hidden": phase !== "year" || void 0,
          onKeyDown: onYearsKey,
          onPointerDown,
          onPointerMove,
          onPointerUp,
          onPointerCancel: onPointerUp
        },
        Array.from({ length: ROWS }, (_, r) => /* @__PURE__ */ React.createElement("span", { key: r, className: "im-yrow", "aria-hidden": "true" }, [0, 1, 2, 3].map((j) => /* @__PURE__ */ React.createElement(
          "span",
          {
            key: j,
            className: "im-glyph",
            ref: (el) => {
              if (!glyphs.current[r]) glyphs.current[r] = [];
              glyphs.current[r][j] = el;
            }
          }
        ))))
      ),
      /* @__PURE__ */ React.createElement(
        "button",
        {
          ref: centreEl,
          type: "button",
          className: "im-wheel-centre",
          tabIndex: -1,
          "aria-label": year ? `${year} — ${s.backYear}` : s.backYear,
          "aria-hidden": phase !== "month" || void 0,
          onClick: backToYear
        }
      ),
      /* @__PURE__ */ React.createElement(
        "div",
        {
          ref: ringEl,
          className: "im-wheel-ring",
          role: "listbox",
          tabIndex: phase === "month" ? 0 : -1,
          "aria-label": s.month,
          "aria-hidden": phase !== "month" || void 0,
          "aria-activedescendant": phase === "month" && kbdM ? `${idBase}-m${kbdM}` : void 0,
          onKeyDown: onRingKey,
          onFocus: () => phase === "month" && !kbdM && st.current.input === "key" && setKbdM(month || firstOpenMonth()),
          onPointerMove: () => kbdM && setKbdM(null),
          style: { pointerEvents: phase === "month" ? "auto" : "none" }
        },
        Array.from({ length: 12 }, (_, i) => {
          const m = i + 1;
          const off = year ? monthOff(year, m) : false;
          return /* @__PURE__ */ React.createElement(
            "button",
            {
              key: m,
              id: `${idBase}-m${m}`,
              ref: (el) => ringBtns.current[m] = el,
              type: "button",
              role: "option",
              tabIndex: -1,
              "aria-selected": month === m,
              "aria-disabled": off || void 0,
              "aria-label": names[i],
              className: cx("im-month", named === m && !off && "is-named", month === m && "is-selected", off && "is-off", kbdM === m && "is-kbd"),
              onPointerEnter: () => !off && setHoverM(m),
              onPointerLeave: () => setHoverM((h) => h === m ? null : h),
              onClick: () => selectMonth(m)
            },
            /* @__PURE__ */ React.createElement("span", { className: "im-m-num clock-month" }, m),
            /* @__PURE__ */ React.createElement("span", { className: "im-m-name heading" }, names[i])
          );
        })
      ),
      /* @__PURE__ */ React.createElement("div", { ref: headEl, className: "im-wheel-head heading", "aria-hidden": phase !== "day" || void 0 }, /* @__PURE__ */ React.createElement("button", { type: "button", className: "im-head-btn", tabIndex: phase === "day" ? 0 : -1, onClick: backToMonth, "aria-label": `${month ? names[month - 1] : ""} — ${s.backMonth}` }, month ? names[month - 1] : ""), /* @__PURE__ */ React.createElement("button", { type: "button", className: "im-head-btn", tabIndex: phase === "day" ? 0 : -1, onClick: backToYear, "aria-label": `${year || ""} — ${s.backYear}` }, year || "")),
      /* @__PURE__ */ React.createElement(
        "div",
        {
          ref: daysEl,
          className: "im-wheel-days",
          role: "group",
          "aria-label": s.day,
          "aria-hidden": phase !== "day" || void 0,
          onKeyDown: onDaysKey,
          style: { pointerEvents: phase === "day" ? "auto" : "none" }
        },
        Array.from({ length: 31 }, (_, i) => {
          const d = i + 1;
          const off = !year || !month || d > N || isFuture(year, month, d);
          return /* @__PURE__ */ React.createElement(
            "button",
            {
              key: d,
              ref: (el) => dayBtns.current[d] = el,
              type: "button",
              className: cx("im-day day", off && "is-off", day === d && "is-selected"),
              disabled: off,
              tabIndex: phase === "day" && d === focusD ? 0 : -1,
              "aria-pressed": day === d,
              "aria-label": month ? `${d}. ${names[month - 1]} ${year}` : String(d),
              onClick: () => selectDay(d)
            },
            d
          );
        })
      )
    );
  }

  // src/Booklet.jsx
  var PHOTO_SOFT = ["photo_small", "photo_blurry", "photo_dark"];
  // App change: a photo that timed out was not read either (worded on its own in booklet.photo).
  var PHOTO_HARD = ["page_unreadable", "timeout_page", "not_an_image"];
  var WHOLE = ["no_entries", "too_many_photos", "service_unavailable"];
  var DATE = ["birth_date_conflict", "birth_date_unclear"];
  function readWarnings(warnings = [], photos) {
    const perPhoto = {};
    const flags = [];
    warnings.forEach((w) => {
      const [code, n] = String(w).split(":");
      if (n) (perPhoto[n] = perPhoto[n] || []).push(code);
      else flags.push(code);
    });
    const numbers = Object.keys(perPhoto).map(Number).sort((a, b) => a - b);
    const hardPhotos = numbers.filter((n) => perPhoto[n].some((c) => PHOTO_HARD.includes(c)));
    const allUnreadable = photos != null && photos > 0 && hardPhotos.length >= photos;
    const whole = flags.filter((f) => WHOLE.includes(f));
    const failed = whole.length > 0 || allUnreadable;
    const date = flags.find((f) => DATE.includes(f)) || null;
    const lines = numbers.map((n) => {
      const codes = perPhoto[n];
      const code = codes.find((c) => PHOTO_HARD.includes(c)) || codes.find((c) => PHOTO_SOFT.includes(c)) || codes[0];
      return { n, code, hard: PHOTO_HARD.includes(code) };
    });
    return { failed, whole, allUnreadable, lines, date };
  }
  function BookletNotice({ lang = "de", warnings = [], photos, onRetake, onType, onOtherPhoto, onSkip, onContinue }) {
    const s = t(lang).booklet;
    const st = t(lang);
    const r = readWarnings(warnings, photos);
    const go = onContinue || onSkip;
    const lineText = (l) => s.photo[l.code] ? s.photo[l.code](l.n) : `${l.code} ${l.n}`;
    return /* @__PURE__ */ React.createElement("section", { className: "im-notice im-step-in", lang, "aria-live": "polite" }, r.failed ? /* @__PURE__ */ React.createElement("div", { className: "im-notice-block" }, /* @__PURE__ */ React.createElement("p", { className: "im-notice-h heading" }, /* @__PURE__ */ React.createElement(Icon, { name: "missing", size: 16, className: "is-hard" }), s.failedHead), /* @__PURE__ */ React.createElement("ul", { className: "im-notice-list body" }, r.whole.map((c) => /* @__PURE__ */ React.createElement("li", { key: c, className: "im-notice-item" }, s.reason[c] || c)), r.allUnreadable && !r.whole.length && /* @__PURE__ */ React.createElement("li", { className: "im-notice-item" }, s.reason.all_unreadable), !r.whole.length && !r.allUnreadable && r.lines.map((l) => /* @__PURE__ */ React.createElement("li", { key: l.n, className: "im-notice-item" }, lineText(l)))), /* @__PURE__ */ React.createElement("div", { className: "im-notice-actions" }, /* @__PURE__ */ React.createElement("button", { type: "button", className: "im-tile control is-primary", onClick: () => onType && onType() }, s.type), /* @__PURE__ */ React.createElement("button", { type: "button", className: "im-textbtn control", onClick: () => onOtherPhoto && onOtherPhoto() }, s.otherPhoto), /* @__PURE__ */ React.createElement("button", { type: "button", className: "im-textbtn control", onClick: () => onSkip && onSkip() }, st.skip))) : r.lines.length > 0 ? /* @__PURE__ */ React.createElement("div", { className: "im-notice-block" }, /* @__PURE__ */ React.createElement("p", { className: "im-notice-h heading" }, s.partialHead), /* @__PURE__ */ React.createElement("ul", { className: "im-notice-list" }, r.lines.map((l) => /* @__PURE__ */ React.createElement("li", { key: l.n, className: "im-notice-item" }, /* @__PURE__ */ React.createElement(Icon, { name: l.hard ? "missing" : "illegible", size: 16, className: l.hard ? "is-hard" : void 0 }), /* @__PURE__ */ React.createElement("span", { className: "im-notice-text body" }, lineText(l)), /* @__PURE__ */ React.createElement("button", { type: "button", className: "im-textbtn control", onClick: () => onRetake && onRetake(l.n) }, s.retake)))), /* @__PURE__ */ React.createElement("div", { className: "im-notice-actions" }, /* @__PURE__ */ React.createElement("button", { type: "button", className: "im-tile control", onClick: () => onType && onType() }, s.typeMissing), !r.date && go && /* @__PURE__ */ React.createElement("button", { type: "button", className: "im-textbtn control", onClick: () => go() }, s.continueRead))) : null, r.date && !r.failed && /* @__PURE__ */ React.createElement("div", { className: "im-notice-block" }, /* @__PURE__ */ React.createElement("p", { className: "im-notice-h heading" }, /* @__PURE__ */ React.createElement(Icon, { name: "missing", size: 16 }), s.dateHead), /* @__PURE__ */ React.createElement("p", { className: "im-notice-item body" }, s.reason[r.date]), /* @__PURE__ */ React.createElement("div", { className: "im-notice-actions" }, /* @__PURE__ */ React.createElement("button", { type: "button", className: "im-tile control is-primary", onClick: () => go && go() }, s.toDate))));
  }
  function BookletText({ lang = "de", value, defaultValue = "", onChange, onSubmit, reading = false, error = null, placeholder, autoFocus = false, hint, rows = 3 }) {
    const s = t(lang).booklet;
    const [inner, setInner] = useState(defaultValue);
    const v = value != null ? value : inner;
    const [pressed, setPressed] = useState(false);
    const ta = useRef(null);
    const tm = useRef(0);
    const rm = useReducedMotion();
    useLayoutEffect(() => {
      const el = ta.current;
      if (!el) return;
      el.style.height = "auto";
      el.style.height = el.scrollHeight + "px";
    }, [v, lang]);
    useEffect(() => {
      if (autoFocus && ta.current) ta.current.focus({ preventScroll: true });
      return () => clearTimeout(tm.current);
    }, []);
    const set = (x) => {
      if (value == null) setInner(x);
      onChange && onChange(x);
    };
    const submit = () => {
      const text = v.trim();
      if (!text || reading) return;
      setPressed(true);
      clearTimeout(tm.current);
      tm.current = setTimeout(() => setPressed(false), rm ? 0 : 320);
      onSubmit && onSubmit(text);
    };
    const empty = !v.trim();
    return /* @__PURE__ */ React.createElement("div", { className: "im-btext-wrap", lang }, error ? /* @__PURE__ */ React.createElement("p", { className: "im-btext-msg is-error body-sm", role: "alert" }, /* @__PURE__ */ React.createElement(Icon, { name: "missing", size: 16, className: "is-hard" }), error) : reading ? /* @__PURE__ */ React.createElement("div", { className: "im-btext-msg body-sm", role: "status" }, /* @__PURE__ */ React.createElement(Thinking, { lang, className: "is-small" }), s.textReading) : /* @__PURE__ */ React.createElement("p", { className: "im-btext-msg body-sm" }, hint || s.textHint), /* @__PURE__ */ React.createElement(
      "form",
      {
        className: cx("im-field", "im-btext", reading && "is-reading"),
        onSubmit: (e) => {
          e.preventDefault();
          submit();
        }
      },
      /* @__PURE__ */ React.createElement(
        "textarea",
        {
          ref: ta,
          className: "im-field-input im-btext-input body",
          rows,
          value: v,
          readOnly: reading,
          "aria-busy": reading || void 0,
          "aria-invalid": error ? true : void 0,
          placeholder: placeholder || s.textPlaceholder,
          "aria-label": hint || s.textHint,
          onChange: (e) => set(e.target.value),
          onKeyDown: (e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
              e.preventDefault();
              submit();
            }
          }
        }
      ),
      /* @__PURE__ */ React.createElement("div", { className: "im-field-actions" }, /* @__PURE__ */ React.createElement("button", { type: "submit", className: cx("im-iconbtn", "im-send", (empty || reading) && "is-empty"), "aria-label": s.textSend, disabled: empty || reading, onClick: (e) => {
        e.preventDefault();
        submit();
      } }, /* @__PURE__ */ React.createElement(SendSyringe, { pressed: pressed || reading })))
    ), /* @__PURE__ */ React.createElement("p", { className: "im-btext-keys caption" }, s.textKeys));
  }

  // src/EntryCheck.jsx — step 1.5: the pharmacist confirms an entry the reader was unsure of, one at a
  // time, before the entries go into the calculation. The crop of the booklet line, what was read
  // (disease, date as precise as it was read, the line as written), why it is unsure — a word and an
  // icon, never colour alone — and three tiles. Answered entries rise, blur and fade as in Clarify.
  var DOUBT_ICON = { date: "illegible", product: "missing", other: "missing" };
  function EntryCheck({ lang = "de", entry, image, index = 1, total = 1, history = [], onConfirm, onIllegible, onCorrect, reading = false, error = null, hotkeys = true, reducedMotion }) {
    const s = t(lang).check;
    const rm = useReducedMotion(reducedMotion);
    const [mode, setMode] = useState("ask");
    const [chosen, setChosen] = useState(null);
    const tiles = useRef([]);
    const wrap = useRef(null);
    const hadFocus = useRef(false);
    const tm = useRef(0);
    const key = index + ":" + (entry ? entry.label + entry.date : "");
    useEffect(() => {
      setMode("ask");
      setChosen(null);
      if (hadFocus.current && tiles.current[0]) tiles.current[0].focus({ preventScroll: true });
    }, [key]);
    useEffect(() => () => clearTimeout(tm.current), []);
    const opts = [
      { id: "confirm", label: s.confirm, primary: true },
      { id: "illegible", label: s.illegible },
      { id: "correct", label: s.correct }
    ];
    const pick = (id) => {
      if (chosen || mode !== "ask" || !entry) return;
      hadFocus.current = !!(wrap.current && wrap.current.contains(document.activeElement));
      if (id === "correct") {
        setMode("correct");
        return;
      }
      setChosen(id);
      clearTimeout(tm.current);
      tm.current = setTimeout(() => {
        if (id === "confirm") onConfirm && onConfirm();
        else onIllegible && onIllegible();
      }, rm ? 60 : 240);
    };
    useEffect(() => {
      if (!hotkeys || mode !== "ask") return void 0;
      const onKey = (e) => {
        const tag = e.target && e.target.tagName || "";
        if (/INPUT|TEXTAREA|SELECT/.test(tag) || e.metaKey || e.ctrlKey || e.altKey) return;
        const n = parseInt(e.key, 10);
        if (n >= 1 && n <= opts.length) {
          e.preventDefault();
          pick(opts[n - 1].id);
        }
      };
      window.addEventListener("keydown", onKey);
      return () => window.removeEventListener("keydown", onKey);
    });
    const past = history.slice(-3);
    return /* @__PURE__ */ React.createElement(
      "section",
      { ref: wrap, className: cx("im-ec", rm && "is-still"), lang },
      /* @__PURE__ */ React.createElement("div", { className: "im-ec-past", "aria-hidden": "true" }, past.map((h, i) => {
        const depth = past.length - i;
        return /* @__PURE__ */ React.createElement(
          "div",
          { key: history.length - past.length + i, className: cx("im-ec-past-item", "d" + depth, depth === 1 && "is-new") },
          /* @__PURE__ */ React.createElement("p", { className: "im-ec-past-q body" }, h.question),
          /* @__PURE__ */ React.createElement("p", { className: "im-ec-past-a control" }, h.answer)
        );
      })),
      entry && /* @__PURE__ */ React.createElement(
        "div",
        { key, className: "im-ec-cur" },
        /* @__PURE__ */ React.createElement("p", { className: "im-ec-count caption", "aria-live": "polite" }, s.count(index, total)),
        image && /* @__PURE__ */ React.createElement("img", { className: "im-ec-img", src: image, alt: s.photo }),
        /* @__PURE__ */ React.createElement(
          "div",
          { className: "im-ec-read" },
          /* @__PURE__ */ React.createElement(
            "p",
            { className: "im-ec-entry" },
            /* @__PURE__ */ React.createElement("span", { className: "im-ec-label vaccine-name" }, entry.label),
            /* @__PURE__ */ React.createElement("span", { className: "im-ec-date vaccine-name" }, entry.date)
          ),
          entry.asWritten && /* @__PURE__ */ React.createElement("p", { className: "im-ec-written body-sm" }, s.asWritten, " ", entry.asWritten),
          /* @__PURE__ */ React.createElement("p", { className: "im-ec-doubt status" }, /* @__PURE__ */ React.createElement(Icon, { name: DOUBT_ICON[entry.doubt] || "missing", size: 16 }), s.doubt[entry.doubt] || s.doubt.other)
        ),
        /* @__PURE__ */ React.createElement(
          "div",
          { role: "group", "aria-labelledby": "ec-q-" + index },
          /* @__PURE__ */ React.createElement("p", { id: "ec-q-" + index, className: "im-ec-q question" }, s.question),
          mode === "ask" ? /* @__PURE__ */ React.createElement("div", { className: "im-tiles" }, opts.map((o, i) => /* @__PURE__ */ React.createElement(
            "button",
            {
              key: o.id,
              ref: (el) => tiles.current[i] = el,
              type: "button",
              className: cx("im-tile control", o.primary && "is-primary", chosen === o.id && "is-chosen", chosen && chosen !== o.id && "is-dim"),
              "aria-pressed": chosen === o.id,
              "aria-keyshortcuts": String(i + 1),
              onClick: () => pick(o.id)
            },
            o.label
          ))) : /* @__PURE__ */ React.createElement(
            "div",
            { className: "im-ec-fix" },
            /* @__PURE__ */ React.createElement(BookletText, { lang, defaultValue: entry.label + " " + entry.date, hint: s.hint, rows: 1, reading, error, autoFocus: true, onSubmit: (text) => onCorrect && onCorrect(text) }),
            !reading && /* @__PURE__ */ React.createElement("button", { type: "button", className: "im-textbtn control im-ec-back", onClick: () => setMode("ask") }, s.back)
          )
        )
      )
    );
  }

  // src/SignIn.jsx — the pharmacist signs in. The same field as QueryField: two lines inside one tonal
  // plate, placeholders only. Where QueryField has its syringe there is a grey padlock, built from the
  // syringe's own parts (needle and hub, barrel, plunger), so that on success it opens, fills with
  // glass and its parts flow into the send syringe — a morph of shapes, not a swap of pictures. Then
  // the field is the step-1 question field.
  var arcPts = (cx, cy, r, a0, a1, n) => Array.from({ length: n + 1 }, (_, i) => {
    const a = (a0 + (a1 - a0) * i / n) * Math.PI / 180;
    return [cx + r * Math.cos(a), cy - r * Math.sin(a)];
  });
  var LOCK = {
    shackle: [[6.5, 19], [6.5, 12]].concat(arcPts(12, 12, 5.5, 180, 0, 10), [[17.5, 12], [17.5, 19], [15.5, 19], [15.5, 12]], arcPts(12, 12, 3.5, 0, 180, 10), [[8.5, 12], [8.5, 19]]),
    body: [[5, 18], [19, 18], [19, 31], [5, 31]],
    key: [[11.2, 22], [12.8, 22], [12.8, 27.2], [11.2, 27.2]],
    flange: [[12, 31], [12, 31], [12, 31], [12, 31]],
    rod: [[12, 31], [12, 31], [12, 31], [12, 31]],
    thumb: [[12, 31], [12, 31], [12, 31], [12, 31]]
  };
  // the send syringe of SendSyringe, part for part
  var SYRINGE = {
    shackle: [[9, 11.6], [9.6, 9.2], [11.3, 9.2], [11.3, 0.5], [12.7, 0.5], [12.7, 9.2], [14.4, 9.2], [15, 11.6]],
    body: [[8.2, 11.6], [15.8, 11.6], [17, 27], [7, 27]],
    key: [[12, 19], [12, 19], [12, 19], [12, 19]],
    flange: [[3.5, 27], [20.5, 27], [20.5, 29.4], [3.5, 29.4]],
    rod: [[10.9, 29.4], [13.1, 29.4], [13.1, 35.8], [10.9, 35.8]],
    thumb: [[7, 35.6], [17, 35.6], [17, 38], [7, 38]]
  };
  // the open padlock: the shackle lifts out of the body and swings on its left leg
  var turn = (pts, cx, cy, deg, dy) => {
    const a = deg * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
    return pts.map(([x, y]) => [cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c + dy]);
  };
  var LOCK_OPEN = Object.assign({}, LOCK, { shackle: turn(LOCK.shackle, 7.5, 18, -16, -4.5) });
  // both outlines resampled by length, so any part can flow into any other
  function resample(pts, n) {
    const ring = pts.concat([pts[0]]);
    const seg = [];
    let total = 0;
    for (let i = 0; i < ring.length - 1; i++) {
      const l = Math.hypot(ring[i + 1][0] - ring[i][0], ring[i + 1][1] - ring[i][1]);
      seg.push(l);
      total += l;
    }
    if (total === 0) return Array.from({ length: n }, () => pts[0].slice());
    const out = [];
    for (let k = 0; k < n; k++) {
      let d = total * k / n, i = 0;
      while (i < seg.length - 1 && d > seg[i]) d -= seg[i++];
      const t2 = seg[i] ? d / seg[i] : 0;
      out.push([lerp(ring[i][0], ring[i + 1][0], t2), lerp(ring[i][1], ring[i + 1][1], t2)]);
    }
    return out;
  }
  var LOCK_N = { shackle: 48, body: 4, key: 4, flange: 4, rod: 4, thumb: 4 };
  var shapeOf = (src) => {
    const o = {};
    Object.keys(LOCK_N).forEach((k) => o[k] = LOCK_N[k] === 4 ? src[k] : resample(src[k], LOCK_N[k]));
    return o;
  };
  var SH_LOCK = shapeOf(LOCK), SH_OPEN = shapeOf(LOCK_OPEN), SH_SYRINGE = shapeOf(SYRINGE);
  var mixShape = (a, b, e) => {
    const o = {};
    Object.keys(a).forEach((k) => o[k] = a[k].map((p, i) => [lerp(p[0], b[k][i][0], e), lerp(p[1], b[k][i][1], e)]));
    return o;
  };
  var ptsAttr = (pts) => pts.map((p) => p[0].toFixed(2) + "," + p[1].toFixed(2)).join(" ");
  // the springs of the syringe and the microphone: the capsule's lift, the plunger's give
  var springOut = (x) => {
    const c1 = 1.25, c3 = c1 + 1, y = x - 1;
    return 1 + c3 * y * y * y + c1 * y * y;
  };

  var SIGNIN_OPEN_MS = 320, SIGNIN_HOLD_MS = 120, SIGNIN_MORPH_MS = 460, SIGNIN_SETTLE_MS = 260;
  function LockIcon({ partsRef }) {
    const P = (k, cls) => /* @__PURE__ */ React.createElement("polygon", { ref: (el) => partsRef.current[k] = el, className: cls, points: ptsAttr(SH_LOCK[k]) });
    return /* @__PURE__ */ React.createElement("svg", { className: "im-lock-svg", viewBox: "0 0 24 40", width: "24", height: "40", "aria-hidden": "true" }, P("body", "im-lock-body"), P("key", "im-lock-key"), /* @__PURE__ */ React.createElement("g", { className: "im-lock-shackle-g" }, P("shackle", "im-lock-shackle")), P("flange", "im-lock-plunger"), P("rod", "im-lock-plunger"), P("thumb", "im-lock-plunger"));
  }
  function SignIn({ lang = "de", onSubmit, busy = false, error = null, retryAfter = 0, onUnlocked, from, autoFocus = true, reducedMotion }) {
    const s = t(lang);
    const si = s.signin;
    const rm = useReducedMotion(reducedMotion);
    const [login, setLogin] = useState("");
    const [pass, setPass] = useState("");
    const [phase, setPhase] = useState("locked");
    const [shake, setShake] = useState(0);
    const [note, setNote] = useState(null);
    const [wait, setWait] = useState(0);
    const formRef = useRef(null);
    const loginRef = useRef(null);
    const passRef = useRef(null);
    const parts = useRef({});
    const raf = useRef(0);
    const timers = useRef([]);
    const sent = useRef(false);
    const prevBusy = useRef(busy);
    const emerge = useEmerge(formRef, from, rm);
    const at = (ms, fn) => timers.current.push(setTimeout(fn, ms));
    useEffect(() => {
      if (autoFocus && loginRef.current) loginRef.current.focus({ preventScroll: true });
      return () => {
        timers.current.forEach(clearTimeout);
        cancelAnimationFrame(raf.current);
      };
    }, []);
    const draw = (shape) => Object.keys(shape).forEach((k) => {
      const el = parts.current[k];
      if (el) el.setAttribute("points", ptsAttr(shape[k]));
    });
    const tween = (a, b, ms, ease, done) => {
      cancelAnimationFrame(raf.current);
      const t0 = performance.now();
      const tick = (now) => {
        const x = Math.min(1, (now - t0) / ms);
        draw(mixShape(a, b, ease(x)));
        if (x < 1) raf.current = requestAnimationFrame(tick);
        else done && done();
      };
      raf.current = requestAnimationFrame(tick);
    };
    const unlock = () => {
      if (rm) {
        draw(SH_SYRINGE);
        setPhase("field");
        onUnlocked && onUnlocked();
        return;
      }
      setPhase("open");
      tween(SH_LOCK, SH_OPEN, SIGNIN_OPEN_MS, springOut, () => {
        at(SIGNIN_HOLD_MS, () => {
          setPhase("morph");
          tween(SH_OPEN, SH_SYRINGE, SIGNIN_MORPH_MS, easeInOutCubic, () => {
            setPhase("field");
            at(SIGNIN_SETTLE_MS, () => onUnlocked && onUnlocked());
          });
        });
      });
    };
    // the server's answer: busy ends without an error — open; with one — shudder, clear the password
    useEffect(() => {
      const was = prevBusy.current;
      prevBusy.current = busy;
      if (!was || busy || !sent.current) return;
      sent.current = false;
      if (!error) unlock();
      else fail(error);
    }, [busy, error]);
    const fail = (code) => {
      setPass("");
      setShake((n) => n + 1);
      if (code === "tooMany" && retryAfter > 0) setWait(Math.ceil(retryAfter));
      else {
        setNote(code);
        at(code === "expired" ? 6e3 : 3200, () => setNote((n) => n === code ? null : n));
      }
      if (passRef.current) passRef.current.focus({ preventScroll: true });
    };
    useEffect(() => {
      if (wait <= 0) return void 0;
      const id = setTimeout(() => setWait((w) => w - 1), 1e3);
      return () => clearTimeout(id);
    }, [wait]);
    const ready = login.trim() && pass && !busy && wait <= 0 && phase === "locked";
    const submit = () => {
      if (!ready) return;
      sent.current = true;
      setNote(null);
      onSubmit && onSubmit(login.trim(), pass);
    };
    const passHolder = wait > 0 ? si.tooMany(wait) : note === "failed" ? si.failed : note === "expired" ? si.expired : note === "tooMany" ? si.tooMany(0) : si.password;
    const done = phase === "morph" || phase === "field";
    return /* @__PURE__ */ React.createElement(
      "form",
      {
        ref: formRef,
        className: cx("im-field", "im-signin", emerge && "is-emerging", "is-" + phase, busy && "is-busy"),
        style: emerge || void 0,
        lang,
        "aria-busy": busy || void 0,
        autoComplete: "on",
        onSubmit: (e) => {
          e.preventDefault();
          submit();
        }
      },
      /* @__PURE__ */ React.createElement(
        "div",
        { className: "im-signin-lines" },
        /* @__PURE__ */ React.createElement("input", {
          ref: loginRef,
          className: "im-signin-input query",
          type: "text",
          name: "username",
          autoComplete: "username",
          autoCapitalize: "off",
          spellCheck: false,
          value: login,
          placeholder: si.login,
          "aria-label": si.login,
          disabled: done,
          onChange: (e) => setLogin(e.target.value),
          onKeyDown: (e) => {
            if (e.key === "Enter" && !e.nativeEvent.isComposing) {
              e.preventDefault();
              if (passRef.current) passRef.current.focus();
            }
          }
        }),
        /* @__PURE__ */ React.createElement("input", {
          ref: passRef,
          className: cx("im-signin-input query", note && "is-note"),
          type: "password",
          name: "password",
          autoComplete: "current-password",
          value: pass,
          placeholder: passHolder,
          "aria-label": si.password,
          "aria-describedby": note || wait > 0 ? "im-signin-note" : void 0,
          disabled: done,
          onChange: (e) => {
            setPass(e.target.value);
            if (note && note !== "expired") setNote(null);
          },
          onKeyDown: (e) => {
            if (e.key === "Enter" && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }
        }),
        /* @__PURE__ */ React.createElement("span", { id: "im-signin-note", className: "im-sr", role: "status" }, note || wait > 0 ? passHolder : busy ? si.checking : ""),
        /* @__PURE__ */ React.createElement("span", { className: "im-signin-ghost query", "aria-hidden": "true" }, s.placeholder)
      ),
      /* @__PURE__ */ React.createElement(
        "div",
        { className: "im-field-actions" },
        /* @__PURE__ */ React.createElement("span", { className: "im-signin-mic", "aria-hidden": "true" }, /* @__PURE__ */ React.createElement(MicCompact, { on: false })),
        /* @__PURE__ */ React.createElement(
          "button",
          { key: shake, type: "submit", className: cx("im-iconbtn", "im-send", "im-lock", !ready && !done && "is-empty", shake && "is-shake"), "aria-label": si.submit, disabled: !ready, onClick: (e) => {
            e.preventDefault();
            submit();
          } },
          /* @__PURE__ */ React.createElement(LockIcon, { partsRef: parts })
        )
      )
    );
  }

  // src/Clarify.jsx
  function Clarify({ lang = "de", history = [], question, options = [], extra, onAnswer, height = 440, anchor = 0.52, hotkeys = true, reducedMotion }) {
    const rm = useReducedMotion(reducedMotion);
    const [chosen, setChosen] = useState(null);
    const refs = useRef({});
    const tiles = useRef([]);
    const hadFocus = useRef(false);
    const wrap = useRef(null);
    const tm = useRef(0);
    const items = history.map((h, i) => ({ key: "c" + i, q: h.question, a: h.answer, past: true }));
    if (question != null) items.push({ key: "c" + history.length, q: question, options, past: false });
    const curKey = question != null ? "c" + history.length : null;
    const gap = 28;
    useLayoutEffect(() => {
      let acc = 0;
      for (let i = items.length - 1; i >= 0; i--) {
        const it = items[i];
        const el = refs.current[it.key];
        if (!el) continue;
        let off = 0;
        if (it.past) {
          acc += el.offsetHeight + gap;
          off = -acc;
        }
        el.style.transform = `translateY(${off}px)`;
      }
    });
    useEffect(() => {
      setChosen(null);
      if (hadFocus.current && tiles.current[0]) tiles.current[0].focus({ preventScroll: true });
    }, [curKey]);
    useEffect(() => () => clearTimeout(tm.current), []);
    const pick = (opt) => {
      if (chosen) return;
      hadFocus.current = !!(wrap.current && wrap.current.contains(document.activeElement));
      setChosen(opt.id);
      clearTimeout(tm.current);
      tm.current = setTimeout(() => onAnswer && onAnswer(opt.id, opt), rm ? 60 : 240);
    };
    useEffect(() => {
      if (!hotkeys) return void 0;
      const onKey = (e) => {
        const tag = e.target && e.target.tagName || "";
        if (/INPUT|TEXTAREA|SELECT/.test(tag) || e.metaKey || e.ctrlKey || e.altKey) return;
        const n = parseInt(e.key, 10);
        if (n >= 1 && n <= options.length) {
          e.preventDefault();
          pick(options[n - 1]);
        }
      };
      window.addEventListener("keydown", onKey);
      return () => window.removeEventListener("keydown", onKey);
    });
    const anchorPx = Math.round(height * anchor);
    const depthOf = {};
    for (let i = items.length - 1, d = 0; i >= 0; i--, d++) {
      const it = items[i];
      depthOf[it.key] = it.past ? question != null ? d : d + 1 : 0;
    }
    return /* @__PURE__ */ React.createElement("div", { ref: wrap, className: cx("im-clarify", rm && "is-still"), style: { height } }, items.map((it) => {
      const depth = depthOf[it.key];
      const style = { top: anchorPx };
      return /* @__PURE__ */ React.createElement(
        "div",
        {
          key: it.key,
          ref: (el) => refs.current[it.key] = el,
          className: cx("im-cq", it.past ? "is-past" : "is-current", depth > 0 && "d" + Math.min(depth, 3)),
          style,
          "aria-hidden": depth >= 3 || void 0
        },
        it.past ? /* @__PURE__ */ React.createElement(React.Fragment, null, /* @__PURE__ */ React.createElement("p", { className: "im-cq-q body" }, it.q), /* @__PURE__ */ React.createElement("p", { className: "im-cq-a control" }, it.a)) : /* @__PURE__ */ React.createElement("div", { role: "group", "aria-labelledby": "q-" + it.key }, /* @__PURE__ */ React.createElement("p", { id: "q-" + it.key, className: "im-cq-q question", "aria-live": "polite" }, it.q), /* @__PURE__ */ React.createElement("div", { className: "im-tiles" }, it.options.map((o, i) => /* @__PURE__ */ React.createElement(
          "button",
          {
            key: o.id,
            ref: (el) => tiles.current[i] = el,
            type: "button",
            className: cx("im-tile control", chosen === o.id && "is-chosen", chosen && chosen !== o.id && "is-dim"),
            "aria-pressed": chosen === o.id,
            "aria-keyshortcuts": i < 9 ? String(i + 1) : void 0,
            onClick: () => pick(o)
          },
          o.label
        ))), extra && /* @__PURE__ */ React.createElement("div", { className: "im-cq-extra" }, extra))
      );
    }));
  }

  // src/Syringe.jsx
  var STATUS_LOOK = {
    current: { level: 0.9, storm: 0.04 },
    series: { level: 0.5, storm: 0.3 },
    booster: { level: 0.2, storm: 0.78 },
    catchup: { level: 0.1, storm: 1 },
    missing: { level: null, storm: 0.22, murky: true },
    illegible: { level: null, storm: 0.22, murky: true },
    notRecommended: { level: 0, storm: 0 }
  };
  function roundRect(c, x, y, w, h, r) {
    const rr = Math.min(r, w / 2, h / 2);
    c.beginPath();
    if (rr <= 0) {
      c.rect(x, y, w, h);
      return;
    }
    c.moveTo(x + rr, y);
    c.arcTo(x + w, y, x + w, y + h, rr);
    c.arcTo(x + w, y + h, x, y + h, rr);
    c.arcTo(x, y + h, x, y, rr);
    c.arcTo(x, y, x + w, y, rr);
    c.closePath();
  }
  function Syringe({ status = "current", texture = "fog", level, storm, murky, grey = false, density = 1, height = 176, width = 44, delay = 0, play = true, absorb = false, reducedMotion, seed = 7, className }) {
    const ref = useRef(null);
    const rm = useReducedMotion(reducedMotion);
    const look = STATUS_LOOK[status] || STATUS_LOOK.current;
    const cfg = useRef({});
    cfg.current = {
      level: level != null ? clamp(level, 0, 1) : look.level,
      storm: storm != null ? clamp(storm, 0, 1) : look.storm,
      murky: murky != null ? murky : !!look.murky,
      grey,
      density: clamp(density, 0.5, 2.5),
      texture,
      rm,
      play,
      delay,
      absorb: absorb && !rm
    };
    const goalNow = cfg.current.murky ? 1 : cfg.current.level || 0;
    const need = cfg.current.murky ? 26 : goalNow > 0 ? Math.round(8 + 40 * goalNow) : 0;
    cfg.current.need = need;
    const kick = useRef(() => {
    });
    useEffect(() => kick.current(), [status, level, storm, murky, grey, density, rm, play, texture, absorb]);
    useEffect(() => {
      const canvas = ref.current;
      if (!canvas) return void 0;
      const c = canvas.getContext("2d");
      const rand = rng(seed * 9973 + 17);
      const W = width;
      const H = height;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(W * dpr);
      canvas.height = Math.round(H * dpr);
      const cx2 = W / 2;
      const needleH = Math.round(H * 0.12);
      const hubH = 6;
      const bw = Math.round(W * 0.62);
      const bx = cx2 - bw / 2;
      const bt = needleH + hubH;
      const bb = Math.round(H * 0.8);
      const innerTop = bt + 3;
      const innerH = bb - innerTop - 2;
      const gauss = () => {
        let u = 0;
        while (u === 0) u = rand();
        return Math.sqrt(-2 * Math.log(u)) * Math.cos(6.2832 * rand());
      };
      const xL = bx + 1.5;
      const xR = bx + bw - 1.5;
      const yB = bb - 2;
      const DROPS = Array.from({ length: 375 }, () => {
        const r0 = rand();
        return { x: xL + rand() * (xR - xL), f: Math.pow(rand(), 1.2), r: 0.55 + 0.9 * r0 * r0 + (rand() < 0.05 ? 0.8 : 0), tone: rand() };
      });
      const HATCH = [0, 1, 2].map((i) => ({ tilt: (rand() - 0.5) * 1.3, adv: 3.4 + 2.6 * rand(), tone: rand(), w: i === 0 ? 1.1 : 0.85, base: [], jit: [] }));
      let hatchFor = -1;
      // App change (lab trial, texture "vapor"): the shot as grainy vapour, like the background's
      // Dampf — drawn per CSS pixel into a small canvas, with a fixed grain, flowing with time
      const VW = Math.max(1, Math.ceil(xR - xL));
      const VH = Math.max(1, Math.ceil(innerH));
      let vap = null;
      const vapor = () => {
        if (vap) return vap;
        const cv = document.createElement("canvas");
        cv.width = VW;
        cv.height = VH;
        const vc = cv.getContext("2d");
        const grain = new Float32Array(VW * VH).map(() => rand());
        vap = { cv, vc, img: vc.createImageData(VW, VH), grain };
        return vap;
      };
      const vh = (x, y) => {
        let h = Math.imul(x | 0, 374761393) + Math.imul(y | 0, 668265263) + Math.imul(seed | 0, 2246822519);
        h = Math.imul(h ^ h >>> 13, 1274126177);
        return ((h ^ h >>> 16) >>> 0) / 4294967296;
      };
      const vnoise = (x, y) => {
        const ix = Math.floor(x);
        const iy = Math.floor(y);
        const fx = x - ix;
        const fy = y - iy;
        const ux = fx * fx * (3 - 2 * fx);
        const uy = fy * fy * (3 - 2 * fy);
        const a = vh(ix, iy), b = vh(ix + 1, iy), c0 = vh(ix, iy + 1), d = vh(ix + 1, iy + 1);
        return a + (b - a) * ux + (c0 - a) * uy + (a - b - c0 + d) * ux * uy;
      };
      const vfbm = (x, y) => 0.5 * vnoise(x, y) + 0.25 * vnoise(x * 2.1 + 3.1, y * 2.1 + 1.7) + 0.125 * vnoise(x * 4.3 + 7.2, y * 4.3 + 5.3);
      const sstep = (a, b, x) => {
        const t2 = clamp((x - a) / (b - a), 0, 1);
        return t2 * t2 * (3 - 2 * t2);
      };
      const drawVapor = (k, fillH, murk) => {
        const v = vapor();
        const d = v.img.data;
        // As the background's Dampf: clouds larger than the barrel, so it reads as soft vapour and
        // not as patches; the density shows through grain (a dot where the fixed grain is under it);
        // the clouds only flow into each other, they do not scroll
        const t2 = k.rm ? 0 : performance.now() / 1e3 * (0.06 + 0.22 * k.storm);
        const grey = murk || k.grey;
        // the grey shot clearly fuller than an empty barrel: denser, a darker grey in its folds
        const amt = grey ? 0.75 : clamp(0.3 + 0.28 * (k.density || 1), 0, 1);
        const haze = grey ? colors.murky : colors.fog;
        const mid = grey ? colors.murky : colors.glass;
        const hi = grey ? colors.murky.map((v, i) => v * 0.55 + colors.needle[i] * 0.45) : colors.deep;
        const rows = Math.min(VH, Math.round(fillH));
        // performance: the slow clouds are recomputed about 20 times a second, their density once
        // per 2x2 pixels; the grain stays per pixel
        const nowMs = performance.now();
        if (v.rows === rows && nowMs - (v.at || 0) < 50) {
          c.imageSmoothingEnabled = false;
          c.drawImage(v.cv, xL, yB - VH, VW, VH);
          return;
        }
        v.rows = rows;
        v.at = nowMs;
        for (let by = 0; by < VH; by += 2) {
          for (let bx = 0; bx < VW; bx += 2) {
            const fb = VH - 1 - by;
            const px = bx / 30;
            const py = fb / 30;
            const q = vfbm(px + 0.13 * t2, py + 0.07 * t2);
            const f = vfbm(px + 1.4 * q + 0.05 * t2, py + 1.4 * q - 0.06 * t2);
            const rise = 1 - 0.3 * (fb / VH);
            const base = clamp((f - 0.24) / 0.3, 0, 1) * amt * rise;
            const e = sstep(0.5, 0.85, f) * (grey ? 0.7 : 1);
            const cr = mid[0] + (hi[0] - mid[0]) * e;
            const cg = mid[1] + (hi[1] - mid[1]) * e;
            const cb = mid[2] + (hi[2] - mid[2]) * e;
            for (let y = by; y < by + 2 && y < VH; y++) {
              const fromBottom = VH - 1 - y;
              for (let x = bx; x < bx + 2 && x < VW; x++) {
                const o = (y * VW + x) * 4;
                if (fromBottom >= rows) {
                  d[o + 3] = 0;
                  continue;
                }
                const dens = base * sstep(0, 10, rows - fromBottom);
                const on = v.grain[y * VW + x] < dens * 1.15;
                d[o] = (on ? cr : haze[0]) * 255;
                d[o + 1] = (on ? cg : haze[1]) * 255;
                d[o + 2] = (on ? cb : haze[2]) * 255;
                d[o + 3] = (on ? (grey ? 0.8 : 0.92) * (0.65 + 0.35 * dens) : dens * (grey ? 0.4 : 0.3)) * 255;
              }
            }
          }
        }
        v.vc.putImageData(v.img, 0, 0);
        c.imageSmoothingEnabled = false;
        c.drawImage(v.cv, xL, yB - VH, VW, VH);
      };
      const scribble = (hc, colH, from) => {
        const pts = hc.base;
        pts.length = Math.max(0, from);
        let i = pts.length;
        let h = i ? pts[i - 1][1] : rand() * hc.adv;
        while (h < colH + 4 && i < 400) {
          const right = i % 2 === 1;
          const x = right ? xR + 2 - rand() * bw * 0.3 : xL - 2 + rand() * bw * 0.3;
          if (i) h += hc.adv * (0.5 + rand());
          pts.push([x, h + hc.tilt * (x - cx2) + gauss() * 0.8]);
          i++;
        }
        hc.jit = pts.map(() => [0, 0]);
      };
      let boilT = 0;
      let colors = null;
      let raf = 0;
      let last = 0;
      let t0 = 0;
      let shown = 0;
      let alive = true;
      let visible = true;
      let wasPlay = cfg.current.play;
      let arrived = 0;
      let fallback = false;
      let visDrops = 0;
      const onArrive = (ev) => {
        arrived += ev && ev.detail && ev.detail.w || 1;
        kick.current();
      };
      canvas.addEventListener("im-absorb", onArrive);
      const readColors = () => {
        colors = {
          barrel: tokenColor(canvas, "barrel", "#dde8e4"),
          needle: tokenColor(canvas, "needle", "#56635e"),
          glass: tokenColor(canvas, "glass", "#2f8a68"),
          deep: tokenColor(canvas, "glass-deep", "#0f4a39"),
          fog: tokenColor(canvas, "glass-fog", "#cfe5dc"),
          murky: tokenColor(canvas, "murky", "#9aaea7")
        };
      };
      const step = (dt) => {
        const k = cfg.current;
        const st = k.storm;
        const goal = k.murky ? 1 : k.level || 0;
        const colH = Math.max(6, innerH * goal);
        const rt = Math.sqrt(dt);
        const sp = (1.5 + 46 * st) * rt;
        const leap = (0.08 + 3 * st * st) * dt;
        const reflect = (p) => {
          if (p.x < xL) p.x = 2 * xL - p.x;
          if (p.x > xR) p.x = 2 * xR - p.x;
          p.x = clamp(p.x, xL, xR);
          if (p.f < 0) p.f = -p.f;
          if (p.f > 1) p.f = 2 - p.f;
          p.f = clamp(p.f, 0, 1);
        };
        for (let i = 0; i < DROPS.length; i++) {
          const p = DROPS[i];
          p.x += gauss() * sp;
          p.f += gauss() * sp / colH;
          if (rand() < leap) {
            p.x += gauss() * 6;
            p.f += gauss() * 8 / colH;
          }
          reflect(p);
        }
        boilT -= dt * 1e3;
        if (boilT <= 0) {
          boilT = 220 - 160 * st;
          const amp = 0.3 + 1.6 * st;
          const colNow = Math.max(6, innerH * (k.murky ? 1 : k.level || 0));
          for (let i = 0; i < HATCH.length; i++) {
            const hc = HATCH[i];
            if (hc.base.length > 3 && rand() < 0.05 + 0.3 * st) scribble(hc, colNow, 2 + Math.floor(rand() * (hc.base.length - 2)));
            for (let q = 0; q < hc.jit.length; q++) {
              hc.jit[q][0] = gauss() * amp;
              hc.jit[q][1] = gauss() * amp;
            }
          }
        }
      };
      const draw = () => {
        const k = cfg.current;
        c.setTransform(dpr, 0, 0, dpr, 0, 0);
        c.clearRect(0, 0, W, H);
        c.fillStyle = rgbString(colors.needle, 1);
        c.fillRect(cx2 - 0.8, 3, 1.6, needleH);
        c.beginPath();
        c.moveTo(cx2 - 0.8, 3.2);
        c.lineTo(cx2 + 0.8, 0.4);
        c.lineTo(cx2 + 0.8, 3.2);
        c.closePath();
        c.fill();
        c.beginPath();
        c.moveTo(cx2 - 3, needleH);
        c.lineTo(cx2 + 3, needleH);
        c.lineTo(cx2 + bw * 0.24, bt);
        c.lineTo(cx2 - bw * 0.24, bt);
        c.closePath();
        c.fill();
        c.fillStyle = rgbString(colors.barrel, 1);
        roundRect(c, bx, bt, bw, bb - bt, 0);
        c.fill();
        c.save();
        roundRect(c, bx, bt, bw, bb - bt, 0);
        c.clip();
        const murk = k.murky;
        const fillH = murk ? innerH * shown : innerH * shown;
        const top = bb - 2 - fillH;
        const sJ = k.rm ? 0 : k.storm;
        if (fillH > 0.5) {
          if (!murk) {
            c.fillStyle = rgbString(k.grey ? colors.murky : colors.glass, 0.1);
            c.fillRect(bx, top, bw, bb - top);
          } else {
            const g = c.createLinearGradient(0, bb, 0, bt);
            g.addColorStop(0, rgbString(colors.murky, 0.32 * shown));
            g.addColorStop(1, rgbString(colors.murky, 0.06 * shown));
            c.fillStyle = g;
            c.fillRect(bx, bt, bw, bb - bt);
          }
          const tone = (t2) => murk || k.grey ? rgbString(colors.murky, 0.55 + 0.4 * t2) : t2 < 0.3 ? rgbString(colors.deep, 0.85) : t2 < 0.88 ? rgbString(colors.glass, 0.95) : rgbString(colors.fog, 0.95);
          const goal = murk ? 1 : k.level || 0;
          const colH = innerH * goal;
          const yOf = (p) => yB - 1 - p.f * (colH - 2);
          if (k.texture === "lines") {
            c.save();
            c.beginPath();
            c.rect(bx, murk ? bt : top, bw, bb - (murk ? bt : top));
            c.clip();
            const colH2 = innerH * (murk ? 1 : goal);
            const key = Math.round(colH2) + (murk ? 1e3 : 0);
            if (hatchFor !== key) {
              hatchFor = key;
              HATCH.forEach((hc) => {
                if (murk) hc.adv = 4 + 2 * hc.tone;
                scribble(hc, colH2, 0);
              });
            }
            c.lineJoin = "miter";
            c.miterLimit = 3;
            c.lineCap = "butt";
            const nh = murk ? 2 : HATCH.length;
            for (let i = 0; i < nh; i++) {
              const hc = HATCH[i];
              c.strokeStyle = tone(hc.tone);
              c.lineWidth = hc.w * (murk ? 0.85 : 1);
              c.beginPath();
              for (let q = 0; q < hc.base.length; q++) {
                const x = hc.base[q][0] + hc.jit[q][0];
                const y = yB - hc.base[q][1] + hc.jit[q][1];
                if (q === 0) c.moveTo(x, y);
                else c.lineTo(x, y);
              }
              c.stroke();
            }
            c.restore();
          } else if (k.texture === "vapor") {
            drawVapor(k, fillH, murk);
          } else {
            const nAll = Math.min(DROPS.length, Math.max(1, Math.round(150 * (murk ? 0.8 : Math.max(goal, 0.1) * (k.density || 1)))));
            const viaNeedle = k.absorb && !fallback;
            const now2 = performance.now();
            const n = viaNeedle ? Math.round(nAll * clamp(arrived / Math.max(1, k.need), 0, 1)) : nAll;
            if (viaNeedle && n > visDrops) {
              for (let i = visDrops; i < n; i++) DROPS[i].born = now2 + (i - visDrops) * 12;
              visDrops = n;
            }
            for (let i = 0; i < n; i++) {
              const p = DROPS[i];
              let y = yOf(p);
              let x = p.x;
              if (viaNeedle && p.born) {
                const e = clamp((now2 - p.born) / 320, 0, 1);
                const ee = easeOutCubic(e);
                y = bt + 2 + (y - bt - 2) * ee;
                x = cx2 + (x - cx2) * ee;
              } else if (y < top - 1) continue;
              c.fillStyle = tone(p.tone);
              c.beginPath();
              c.arc(x, y, p.r * (murk ? 0.85 : 1), 0, 6.283);
              c.fill();
            }
          }
        }
        c.restore();
        c.fillStyle = rgbString(colors.needle, 1);
        roundRect(c, cx2 - W * 0.47, bb, W * 0.94, 4, 0);
        c.fill();
        c.fillRect(cx2 - 1.6, bb + 4, 3.2, H - bb - 9);
        roundRect(c, cx2 - bw * 0.5, H - 5, bw, 4.5, 0);
        c.fill();
      };
      const frame = (now) => {
        raf = 0;
        if (!alive) return;
        const k = cfg.current;
        const dt = last ? Math.min(0.05, (now - last) / 1e3) : 0.016;
        last = now;
        if (!t0) t0 = now;
        const goal = k.murky ? 1 : k.level;
        const absorbing = k.absorb && k.play && !fallback && k.need > 0;
        if (absorbing && arrived === 0 && now - t0 > 3200) fallback = true;
        if (k.rm || !k.play) {
          shown = k.play ? goal : 0;
        } else if (absorbing) {
          const f = clamp(arrived / k.need, 0, 1);
          shown += (goal * f - shown) * (1 - Math.exp(-dt * 12));
        } else {
          const el = (now - t0 - k.delay) / 900;
          const e = easeOutCubic(clamp(el, 0, 1));
          shown = shown + (goal * e - shown) * (el >= 1 ? 1 - Math.exp(-dt * 8) : 1);
        }
        if (!k.rm) step(dt);
        if (!colors) readColors();
        draw();
        const settling = !k.rm && k.play && ((now - t0 - k.delay) / 900 < 1.1 || k.absorb && !fallback && arrived < k.need);
        const moving = !k.rm && (k.storm > 1e-3 || k.murky || settling);
        if (visible && !document.hidden && moving) raf = requestAnimationFrame(frame);
        else last = 0;
      };
      kick.current = () => {
        colors = null;
        if (cfg.current.play && !wasPlay) {
          t0 = 0;
          arrived = 0;
          fallback = false;
        }
        wasPlay = cfg.current.play;
        if (!raf && alive) raf = requestAnimationFrame(frame);
      };
      const io = typeof IntersectionObserver !== "undefined" ? new IntersectionObserver((e) => {
        visible = e[0] ? e[0].isIntersecting : true;
        if (visible) kick.current();
      }) : null;
      if (io) io.observe(canvas);
      const onVis = () => !document.hidden && kick.current();
      document.addEventListener("visibilitychange", onVis);
      kick.current();
      return () => {
        alive = false;
        if (raf) cancelAnimationFrame(raf);
        if (io) io.disconnect();
        document.removeEventListener("visibilitychange", onVis);
        canvas.removeEventListener("im-absorb", onArrive);
        kick.current = () => {
        };
      };
    }, [width, height, seed]);
    return /* @__PURE__ */ React.createElement(
      "canvas",
      {
        ref,
        className: "im-syringe" + (className ? " " + className : ""),
        style: { width, height },
        "aria-hidden": "true",
        "data-im-sink": absorb ? "" : void 0,
        "data-im-need": absorb ? need : void 0
      }
    );
  }

  // src/Answer.jsx
  var uid = 0;
  // App change: the caret stays with the name's last word (one unbreakable piece), also when a
  // narrow card (iPad) wraps the name.
  function nameWithCaret(name) {
    const str = String(name || "");
    const k = Math.max(str.lastIndexOf(" "), str.lastIndexOf("\u200B"), str.lastIndexOf("-"));
    const caret = React.createElement(Icon, { name: "caret", size: 14, className: "im-vcard-caret" });
    return [str.slice(0, k + 1), React.createElement("span", { key: "tail", className: "im-vcard-name-tail" }, str.slice(k + 1), caret)];
  }
  function VaccineCard({
    id: cardId,
    syringe,
    lang = "de",
    name,
    status = "current",
    statusText,
    due,
    place,
    payment,
    why,
    calculation = [],
    sources = [],
    open,
    defaultOpen = false,
    onToggle,
    delay = 0,
    play = true,
    syringeHeight = 168,
    texture = "fog",
    absorb = false,
    reducedMotion
  }) {
    const s = t(lang);
    const [innerOpen, setInnerOpen] = useState(defaultOpen);
    const isOpen = open != null ? open : innerOpen;
    const id = useRef("im-v" + ++uid).current;
    // App change (Timur, 06.12): lines beyond the brief (who pays) show for 2 s after the card comes
    // in, then fade like the syringe's hints; hovering the card brings them back
    const [quiet, setQuiet] = useState(false);
    useEffect(() => {
      const tm = setTimeout(() => setQuiet(true), delay + 2e3);
      return () => clearTimeout(tm);
    }, []);
    const toggle = () => {
      if (open == null) setInnerOpen(!isOpen);
      onToggle && onToggle(!isOpen);
    };
    const placeText = place === "here" || place === "doctor" ? s.place[place] : place;
    const payText = payment === "insurance" || payment === "self" ? s.pay[payment] : payment;
    const q = s.quote;
    const action = ACTION_STATUSES.includes(status);
    return /* @__PURE__ */ React.createElement("article", { className: cx("im-vcard", isOpen && "is-open", action && "is-action", quiet && "is-quiet"), lang, "data-vaccine": cardId }, /* @__PURE__ */ React.createElement(Syringe, { status, texture, absorb, height: syringeHeight, width: 44, delay, play, reducedMotion, ...syringe || {}, seed: (name || "").length + 3 }), /* @__PURE__ */ React.createElement("div", { className: "im-vcard-text" }, /* @__PURE__ */ React.createElement("button", { type: "button", className: "im-vcard-head", "aria-expanded": isOpen, "aria-controls": id + "-d", onClick: toggle }, /* @__PURE__ */ React.createElement("span", { className: "im-vcard-name vaccine-name" }, ...nameWithCaret(name)), /* @__PURE__ */ React.createElement("span", { className: "im-vcard-status status" }, statusText || s.status[status]), calculation.length > 0 && /* @__PURE__ */ React.createElement("span", { className: "im-calc im-vcard-calc" }, calculation.map((st, i) => /* @__PURE__ */ React.createElement("span", { key: i, className: "im-calc-step" }, /* @__PURE__ */ React.createElement("span", { className: "im-calc-n ui-label" }, i + 1), /* @__PURE__ */ React.createElement("span", { className: "im-calc-l body-sm" }, st.label), st.value && /* @__PURE__ */ React.createElement("span", { className: "im-calc-v status" }, st.value)))), due && /* @__PURE__ */ React.createElement("span", { className: "im-vcard-line body-sm" }, due), placeText && /* @__PURE__ */ React.createElement("span", { className: cx("im-vcard-line body-sm", place === "doctor" && "is-strong") }, placeText), payText && /* @__PURE__ */ React.createElement("span", { className: "im-vcard-line im-vcard-thread body-sm" }, payText)), /* @__PURE__ */ React.createElement("div", { className: "im-vcard-details", id: id + "-d", hidden: !isOpen }, why && /* @__PURE__ */ React.createElement("section", { className: "im-vsec" }, /* @__PURE__ */ React.createElement("h4", { className: "im-vsec-h ui-label" }, s.why), /* @__PURE__ */ React.createElement("p", { className: "body" }, why)), sources.length > 0 && /* @__PURE__ */ React.createElement("section", { className: "im-vsec" }, /* @__PURE__ */ React.createElement("h4", { className: "im-vsec-h ui-label" }, s.sources), sources.map((src, i) => {
      const ql = t(src.lang || lang).quote;
      const meta = [
        src.document,
        src.version && `${s.version} ${src.version}`,
        src.date && `${s.asOf} ${src.date}`,
        src.page != null && `${s.page} ${src.page}`
      ].filter(Boolean);
      return /* @__PURE__ */ React.createElement("figure", { key: i, className: "im-source" }, /* @__PURE__ */ React.createElement("blockquote", { className: "quote", lang: src.lang || lang }, ql[0], src.quote, ql[1]), /* @__PURE__ */ React.createElement("figcaption", { className: "caption" }, meta.join(" · "), src.url && /* @__PURE__ */ React.createElement(React.Fragment, null, " · ", /* @__PURE__ */ React.createElement("a", { className: "im-link", href: src.url, target: "_blank", rel: "noreferrer noopener" }, s.open, /* @__PURE__ */ React.createElement(Icon, { name: "external", size: 12 })))));
    })))));
  }
  // App addition (design: VisitPlan) — one column per visit, left to right in time; today's on mist.
  // Only vaccine names; a name goes to its card below, which lights up once.
  function VisitPlan({ visits = [], onGo }) {
    if (!visits.length) return null;
    return React.createElement(
      "div",
      { className: "im-plan" },
      React.createElement(
        "div",
        { className: "im-plan-cols", style: { "--n": visits.length } },
        visits.map((v) => React.createElement(
          "div",
          { key: v.id, className: cx("im-plan-c", v.now && "is-now") },
          React.createElement("p", { className: "im-plan-h vaccine-name" }, v.label),
          v.items.map((it) => React.createElement(
            "div",
            { key: it.vaccine + it.label, className: "body" },
            React.createElement("button", { type: "button", className: "im-plan-name", onClick: () => onGo && onGo(it.vaccine) }, it.label)
          ))
        ))
      )
    );
  }
  /** Scroll to a vaccine's card and light it up once. */
  function goToCard(root, vaccine, reducedMotion) {
    const el = root && root.querySelector('.im-vcard[data-vaccine="' + vaccine + '"]');
    if (!el) return;
    el.scrollIntoView({ behavior: reducedMotion ? "auto" : "smooth", block: "center" });
    el.classList.remove("im-flash");
    void el.offsetWidth;
    el.classList.add("im-flash");
  }
  function Answer({ lang = "de", summary, vaccines = [], afterScan = false, play = true, texture = "fog", absorb = false, reducedMotion, stagger = 140 }) {
    const s = t(lang);
    const sorted = [...vaccines].sort((a, b) => STATUS_ORDER.indexOf(a.status) - STATUS_ORDER.indexOf(b.status));
    // App change (Timur, 06.12): every vaccine gets its card, nothing is folded behind "n weitere
    // Impfungen · alle zeigen"; after a scan the cards to act on still come first.
    const main = afterScan ? sorted : vaccines;
    const card = (v, i) => /* @__PURE__ */ React.createElement(VaccineCard, { key: v.id || v.name, lang, ...v, texture, absorb, delay: i * stagger, play, reducedMotion });
    return /* @__PURE__ */ React.createElement("section", { className: "im-answer", lang }, summary && /* @__PURE__ */ React.createElement("p", { className: "im-answer-sum lead" }, summary), /* @__PURE__ */ React.createElement("div", { className: "im-grid" }, main.map(card)));
  }

  // src/samples.js
  var SRC = {
    de: { quote: "Musterzitat: Hier steht der wörtliche Auszug aus der Quelle — ungekürzt, unverändert, mit Seitenangabe.", document: "Musterquelle", version: "1.0", date: "01.01.2026", page: 12, url: "#", lang: "de" },
    fr: { quote: "Citation type : ici figure l’extrait littéral de la source — intégral, inchangé, avec la page.", document: "Source type", version: "1.0", date: "01.01.2026", page: 12, url: "#", lang: "fr" },
    en: { quote: "Sample quote: the verbatim excerpt from the source goes here — complete, unchanged, with its page.", document: "Sample source", version: "1.0", date: "01.01.2026", page: 12, url: "#", lang: "en" }
  };
  var V = {
    dt: {
      status: "booster",
      place: "here",
      payment: "insurance",
      de: {
        name: "Diphtherie / Tetanus",
        due: "fällig seit 14.06.2023",
        why: "Ab 65 Jahren wird die Auffrischung alle 10 Jahre empfohlen. Die letzte Dosis im Ausweis liegt länger zurück.",
        calculation: [
          { label: "Geburtsdatum", value: "14.06.1958" },
          { label: "Letzte dT-Dosis laut Ausweis", value: "02.05.2012" },
          { label: "+ 10 Jahre (Intervall ab 65)", value: "02.05.2022" },
          { label: "65. Geburtstag", value: "14.06.2023" },
          { label: "Fällig ab dem späteren Datum", value: "14.06.2023" }
        ]
      },
      fr: {
        name: "Diphtérie / tétanos",
        due: "à faire depuis le 14.06.2023",
        why: "Dès 65 ans, un rappel est recommandé tous les 10 ans. La dernière dose inscrite dans le carnet remonte à plus longtemps.",
        calculation: [
          { label: "Date de naissance", value: "14.06.1958" },
          { label: "Dernière dose dT selon le carnet", value: "02.05.2012" },
          { label: "+ 10 ans (intervalle dès 65 ans)", value: "02.05.2022" },
          { label: "65e anniversaire", value: "14.06.2023" },
          { label: "À faire dès la date la plus tardive", value: "14.06.2023" }
        ]
      },
      en: {
        name: "Diphtheria / tetanus",
        due: "due since 14.06.2023",
        why: "From age 65 a booster is recommended every 10 years. The last dose in the booklet is older than that.",
        calculation: [
          { label: "Date of birth", value: "14.06.1958" },
          { label: "Last dT dose in the booklet", value: "02.05.2012" },
          { label: "+ 10 years (interval from 65)", value: "02.05.2022" },
          { label: "65th birthday", value: "14.06.2023" },
          { label: "Due from the later date", value: "14.06.2023" }
        ]
      }
    },
    hz: {
      status: "catchup",
      place: "doctor",
      payment: "insurance",
      de: { name: "Herpes zoster", due: "ab sofort · 2 Dosen", why: "Ab 65 Jahren empfohlen; im Ausweis ist keine Dosis eingetragen." },
      fr: { name: "Zona (herpès zoster)", due: "dès maintenant · 2 doses", why: "Recommandé dès 65 ans ; aucune dose n’est inscrite dans le carnet." },
      en: { name: "Herpes zoster", due: "now · 2 doses", why: "Recommended from age 65; no dose is recorded in the booklet." }
    },
    pn: {
      status: "missing",
      place: "here",
      payment: "insurance",
      de: { name: "Pneumokokken", due: "Eintrag fehlt — bitte nachfragen", why: "Im Ausweis findet sich kein Eintrag; frühere Impfungen sind möglich." },
      fr: { name: "Pneumocoques", due: "aucune inscription — à demander", why: "Aucune inscription dans le carnet ; une vaccination antérieure reste possible." },
      en: { name: "Pneumococcus", due: "no entry — please ask", why: "The booklet has no entry; an earlier vaccination is possible." }
    },
    hb: {
      status: "illegible",
      place: "here",
      payment: "self",
      de: { name: "Hepatitis B", due: "Eintrag von 1998 nicht lesbar", why: "Datum und Dosis des Eintrags lassen sich nicht sicher lesen." },
      fr: { name: "Hépatite B", due: "inscription de 1998 illisible", why: "La date et la dose de l’inscription ne sont pas lisibles avec certitude." },
      en: { name: "Hepatitis B", due: "1998 entry not readable", why: "The date and dose of the entry cannot be read with certainty." }
    },
    fsme: {
      status: "series",
      place: "here",
      payment: "insurance",
      de: { name: "FSME", due: "2 von 3 Dosen · Dosis 3 ab 14.03.2027" },
      fr: { name: "Encéphalite à tiques (FSME)", due: "2 doses sur 3 · dose 3 dès le 14.03.2027" },
      en: { name: "Tick-borne encephalitis", due: "2 of 3 doses · dose 3 from 14.03.2027" }
    },
    flu: {
      status: "current",
      place: "here",
      payment: "insurance",
      de: { name: "Influenza", due: "geimpft 10/2026 · nächste ab Oktober 2027" },
      fr: { name: "Grippe", due: "vacciné·e 10/2026 · prochaine dès octobre 2027" },
      en: { name: "Influenza", due: "vaccinated 10/2026 · next from October 2027" }
    },
    mmr: {
      status: "notRecommended",
      place: null,
      payment: null,
      de: { name: "Masern / Mumps / Röteln", due: "vor 1964 geboren" },
      fr: { name: "Rougeole / oreillons / rubéole", due: "né·e avant 1964" },
      en: { name: "Measles / mumps / rubella", due: "born before 1964" }
    }
  };
  function vaccine(key, lang, withSources) {
    const v = V[key];
    const l = v[lang] || v.de;
    return {
      id: key,
      status: v.status,
      place: v.place,
      payment: v.payment,
      name: l.name,
      due: l.due,
      why: l.why,
      calculation: l.calculation || [],
      sources: withSources ? [SRC[lang] || SRC.de] : []
    };
  }
  var SUMMARY = {
    asked: {
      de: "Für Frau Keller (68) ist die Auffrischung gegen Starrkrampf fällig; gegen Gürtelrose fehlt die Impfung.",
      fr: "Pour Mme Keller (68 ans), le rappel contre le tétanos est à faire ; le vaccin contre le zona manque.",
      en: "For Mrs Keller (68), the tetanus booster is due; the shingles vaccine is missing."
    },
    scan: {
      de: "Laut Ausweis ist bei Frau Keller (68) zweimal etwas zu tun, zwei Einträge sind unklar.",
      fr: "Selon le carnet, deux vaccins sont à faire pour Mme Keller (68 ans) et deux inscriptions ne sont pas claires.",
      en: "According to the booklet, Mrs Keller (68) needs two vaccinations and two entries are unclear."
    }
  };
  var QUERY = {
    de: "Braucht Frau Keller eine Auffrischung gegen Starrkrampf, und was ist mit Gürtelrose?",
    fr: "Mme Keller a-t-elle besoin d’un rappel contre le tétanos, et qu’en est-il du zona ?",
    en: "Does Mrs Keller need a tetanus booster, and what about shingles?"
  };
  var QUESTIONS = {
    de: [
      { q: "Besteht eine Immunschwäche oder eine immunsuppressive Therapie?", o: ["Ja", "Nein", "Weiss nicht"] },
      { q: "Hatte Frau Keller schon einmal Gürtelrose?", o: ["Ja, in den letzten 12 Monaten", "Ja, früher", "Nein", "Weiss nicht"] },
      { q: "Kommt sie regelmässig mit Säuglingen unter 6 Monaten in Kontakt?", o: ["Ja", "Nein"] }
    ],
    fr: [
      { q: "Y a-t-il une immunodéficience ou un traitement immunosuppresseur ?", o: ["Oui", "Non", "Je ne sais pas"] },
      { q: "Mme Keller a-t-elle déjà eu un zona ?", o: ["Oui, au cours des 12 derniers mois", "Oui, plus tôt", "Non", "Je ne sais pas"] },
      { q: "Est-elle régulièrement en contact avec des nourrissons de moins de 6 mois ?", o: ["Oui", "Non"] }
    ],
    en: [
      { q: "Is there an immune deficiency or immunosuppressive therapy?", o: ["Yes", "No", "Don’t know"] },
      { q: "Has Mrs Keller had shingles before?", o: ["Yes, in the last 12 months", "Yes, earlier", "No", "Don’t know"] },
      { q: "Is she regularly in contact with infants under 6 months?", o: ["Yes", "No"] }
    ]
  };
  // fictional crops of a booklet line for the previews: handwriting on a warm page, the unsure part smudged
  function bookletCrop(left, right, smudge) {
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 200"><defs><filter id="b"><feGaussianBlur stdDeviation="${smudge === "date" ? 2.6 : 0.4}"/></filter><filter id="c"><feGaussianBlur stdDeviation="${smudge === "product" ? 2.4 : 0.4}"/></filter><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#efe8d9"/><stop offset="1" stop-color="#e3dac6"/></linearGradient></defs><rect width="600" height="200" fill="url(#g)"/><path d="M0 52H600M0 148H600" stroke="#c9bfa9" stroke-width="2"/><path d="M372 0V200" stroke="#c9bfa9" stroke-width="2"/><text x="24" y="40" font-family="Arial, sans-serif" font-size="15" fill="#8d8371">Impfung / Vaccin</text><text x="388" y="40" font-family="Arial, sans-serif" font-size="15" fill="#8d8371">Datum / Date</text><g transform="rotate(-1.5 300 110)" font-family="'Segoe Script','Bradley Hand','Snell Roundhand',cursive" font-style="italic" fill="#2b2f3a"><text x="30" y="118" font-size="34" filter="url(#c)">${left}</text><text x="398" y="118" font-size="38" filter="url(#b)">${right}</text></g></svg>`;
    return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
  }
  var CHECK_LABEL = {
    dt: { de: "Diphtherie / Tetanus", fr: "Diphtérie / Tétanos", en: "Diphtheria / Tetanus" },
    hb: { de: "Hepatitis B", fr: "Hépatite B", en: "Hepatitis B" },
    pn: { de: "Pneumokokken", fr: "Pneumocoques", en: "Pneumococcus" }
  };
  var CHECK_ENTRIES = [
    { k: "dt", date: "1977", asWritten: "rappel Tétanos (recopié) · 1977", doubt: "date", image: bookletCrop("rappel Tétanos (recopié)", "?? 1977", "date") },
    { k: "hb", date: "14.05.2019", asWritten: "Hep. B … · 14.5.19", doubt: "product", image: bookletCrop("Hep. B Impfst. 2/3", "14.5.19", "product") },
    { k: "pn", date: "06.2013", asWritten: "Pneumo · 6/13", doubt: "date" }
  ];
  var checks = (lang) => CHECK_ENTRIES.map((e) => ({ entry: { label: CHECK_LABEL[e.k][lang] || CHECK_LABEL[e.k].de, date: e.date, asWritten: e.asWritten, doubt: e.doubt }, image: e.image }));
  var SAMPLE = {
    birth: { year: 1958, month: 6, day: 14 },
    today: "2026-12-05",
    query: (lang) => QUERY[lang] || QUERY.de,
    questions: (lang) => QUESTIONS[lang] || QUESTIONS.de,
    summary: (kind, lang) => (SUMMARY[kind] || SUMMARY.asked)[lang] || SUMMARY.asked.de,
    vaccine,
    asked: (lang) => [vaccine("dt", lang, true), vaccine("hz", lang, true)],
    scan: (lang) => ["dt", "hz", "pn", "hb", "fsme", "flu", "mmr"].map((k) => vaccine(k, lang, k === "dt" || k === "hz")),
    all: (lang) => Object.keys(V).map((k) => vaccine(k, lang, true)),
    // unsure booklet entries for EntryCheck: [{ entry, image }]; the third has no crop
    checks
  };

  // src/index.jsx
  export {
    Texture,
    Splash,
    LangSwitch,
    QueryField,
    BookletDrop,
    BookletNotice,
    BookletText,
    readWarnings,
    DateWheel,
    Thinking,
    Clarify,
    EntryCheck,
    SignIn,
    Syringe,
    VaccineCard,
    Answer,
    VisitPlan,
    goToCard,
    Icon,
    SendSyringe,
    SendButton,
    SEND_HINTS,
    MicButton,
    MicCompact,
    TEXTURE_STEPS,
    TEXTURE_BIG,
    TEXTURE_DUST,
    TEXTURE_REACH,
    STATUS_LOOK,
    ACTION_STATUSES,
    STATUS_ORDER,
    STRINGS,
    monthNames,
    SAMPLE
  };

