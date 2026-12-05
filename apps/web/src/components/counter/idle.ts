"use client";

import { useEffect, useRef } from "react";

/**
 * The person's data goes after 10 minutes without input on this client (PLAN.md: "Clear
 * session + auto-timeout"): a pharmacist who walks away from the counter leaves nothing on screen.
 */
export const IDLE_MS = 10 * 60 * 1000;
// Any sign that someone is at the screen; pointermove too, so reading an answer is not "idle".
const EVENTS = ["pointerdown", "pointermove", "keydown", "wheel", "touchstart", "scroll", "input"] as const;
const CHECK_EVERY_MS = 15_000;

/**
 * Calls onIdle once `active` has had no input for `ms`. Time is read from the clock, not counted
 * by a timer: a sleeping laptop or a background tab runs timers late, so the check also runs when
 * the tab is shown or focused again, before the old screen can be read.
 */
export function useIdleReset(active: boolean, onIdle: () => void, ms: number = IDLE_MS): void {
  const last = useRef(0);
  const callback = useRef(onIdle);
  useEffect(() => {
    callback.current = onIdle;
  });

  useEffect(() => {
    const seen = () => {
      last.current = Date.now();
    };
    seen();
    for (const e of EVENTS) window.addEventListener(e, seen, { capture: true, passive: true });
    return () => {
      for (const e of EVENTS) window.removeEventListener(e, seen, { capture: true });
    };
  }, []);

  useEffect(() => {
    if (!active) return;
    const check = () => {
      if (Date.now() - last.current >= ms) callback.current();
    };
    const shown = () => {
      if (document.visibilityState === "visible") check();
    };
    const timer = window.setInterval(check, CHECK_EVERY_MS);
    document.addEventListener("visibilitychange", shown);
    window.addEventListener("focus", check);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", shown);
      window.removeEventListener("focus", check);
    };
  }, [active, ms]);
}
