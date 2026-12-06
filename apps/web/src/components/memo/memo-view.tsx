"use client";

import { useMemo, useSyncExternalStore } from "react";

import { decodeMemo, type MemoData, type MemoVaccine } from "./memo";
import { MEMO_TEXTS } from "./texts";
import "./memo.css";

const onHash = (fn: () => void) => {
  window.addEventListener("hashchange", fn);
  return () => window.removeEventListener("hashchange", fn);
};
const noop = () => () => undefined;
const swiss = (iso: string) => `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(0, 4)}`;

/** The patient explainer, built on the phone from the link's "#…" part (nothing is sent anywhere). */
export function MemoView() {
  // The "#…" part is read on the phone only (null while rendered on the server).
  const hash = useSyncExternalStore(onHash, () => window.location.hash, () => null);
  const canShare = useSyncExternalStore(
    noop,
    () => typeof navigator.share === "function",
    () => false,
  );
  const data = useMemo<MemoData | null | undefined>(() => (hash == null ? undefined : decodeMemo(hash)), [hash]);
  if (data === undefined) return null;
  if (data === null) return <main className="memo"><p className="memo-invalid">{MEMO_TEXTS.de.invalid}</p></main>;

  const t = MEMO_TEXTS[data.lang];
  const item = (v: MemoVaccine, extra?: string) => (
    <li key={v + (extra ?? "")} className="memo-item">
      <p className="memo-name">
        {t.names[v]}
        {extra && <span className="memo-extra"> · {extra}</span>}
      </p>
      <p className="memo-text">{t.protects[v]}</p>
    </li>
  );
  const anything = data.now.length + data.doctor.length + data.later.length > 0;
  return (
    <main className="memo" lang={data.lang}>
      <header className="memo-head">
        <h1 className="memo-title">{t.title}</h1>
        <p className="memo-meta">
          {[t.asOf(swiss(data.today)), data.age != null && t.age(data.age)].filter(Boolean).join(" · ")}
        </p>
      </header>

      {!anything && <p className="memo-lead">{t.nothing}</p>}
      {data.now.length > 0 && (
        <section className="memo-sec is-now">
          <h2>{t.now}</h2>
          <ul>{data.now.map((v) => item(v))}</ul>
        </section>
      )}
      {data.doctor.length > 0 && (
        <section className="memo-sec">
          <h2>{t.doctor}</h2>
          <ul>{data.doctor.map((v) => item(v))}</ul>
        </section>
      )}
      {data.later.length > 0 && (
        <section className="memo-sec">
          <h2>{t.later}</h2>
          <ul>
            {data.later.map((e) =>
              item(e.vaccine, [e.dose && t.dose(e.dose), t.laterItem(swiss(e.date))].filter(Boolean).join(", ")),
            )}
          </ul>
        </section>
      )}
      {data.ok.length > 0 && (
        <section className="memo-sec">
          <h2>{t.ok}</h2>
          <p className="memo-text">{data.ok.map((v) => t.names[v]).join(" · ")}</p>
        </section>
      )}
      {(data.now.length > 0 || data.doctor.length > 0) && (
        <section className="memo-sec">
          <h2>{t.after}</h2>
          <p className="memo-text">{t.afterText}</p>
          <p className="memo-text memo-strong">{t.whenDoctor}</p>
        </section>
      )}

      <footer className="memo-foot">
        <p>{t.decide}</p>
        <p>{t.source}</p>
        <p>{t.privacy}</p>
      </footer>

      <div className="memo-actions">
        {canShare && (
          <button
            type="button"
            className="memo-btn is-primary"
            onClick={() => void navigator.share({ title: t.title, url: window.location.href }).catch(() => undefined)}
          >
            {t.share}
          </button>
        )}
        <button type="button" className={canShare ? "memo-btn" : "memo-btn is-primary"} onClick={() => window.print()}>
          {t.print}
        </button>
      </div>
    </main>
  );
}
