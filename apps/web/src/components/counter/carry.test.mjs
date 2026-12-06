// What a further question about the same person keeps from the earlier ones (bugs.md CTX-1).
// Run: node --test src/components/counter/carry.test.mjs (Node 22.18+ strips the types).
import assert from "node:assert/strict";
import { test } from "node:test";

import { agesDiffer, carry, doseConflicts, keepTold, NOBODY, remember, sexNow, withBooklet } from "./carry.ts";
import { notFoundLine } from "./docs-line.ts";

const q = (fields) => ({
  intent: "decision",
  vaccines: [],
  other_vaccines: [],
  conds: [],
  fact_updates: {},
  asks: [],
  q_de: "x",
  age: null,
  canton: null,
  sex: null,
  ...fields,
});

test("the sex a first question stated is kept for 'Und die Grippe?'", () => {
  const known = remember(NOBODY, q({ sex: "m", age: 40 }));
  const next = carry(q({ vaccines: ["influenza"] }), known);
  assert.equal(next.sex, "m"); // a man is not asked about a pregnancy again
});

test("the canton of residence a first question named is kept (TBE risk area)", () => {
  const known = remember(NOBODY, q({ canton: "TI", age: 50 }));
  assert.equal(carry(q({ vaccines: ["tbe"] }), known).canton, "TI");
});

test("what the new question says wins over what an earlier one said", () => {
  const known = remember(NOBODY, q({ sex: "m", canton: "ZH" }));
  const next = carry(q({ sex: "f", canton: "BE" }), known);
  assert.equal(next.sex, "f");
  assert.equal(next.canton, "BE");
  const updated = remember(known, q({ sex: "f", canton: "BE" }));
  assert.deepEqual(updated, { sex: "f", canton: "BE" });
});

test("a question that says nothing keeps what was known", () => {
  const known = remember(NOBODY, q({ sex: "f", canton: "GR" }));
  assert.deepEqual(remember(known, q({})), known);
});

test("a question about a canton's own rule is not where the person lives", () => {
  // "Darf eine Apotheke in Genf RSV impfen?": the canton of the rule, not a residence.
  const rule = q({ canton: "GE", vaccines: ["rsv"], asks: ["pharmacy_permission"] });
  assert.equal(remember(NOBODY, rule).canton, null);
  // ...and a carried residence does not turn such a question into one about the person.
  const known = remember(NOBODY, q({ canton: "ZH", age: 70 }));
  assert.equal(carry(q({ vaccines: ["rsv"], asks: ["pharmacy_permission"] }), known).canton, null);
});

test("a new person starts with nothing", () => {
  assert.deepEqual(NOBODY, { sex: null, canton: null });
  assert.equal(carry(q({}), NOBODY).sex, null);
});

test("doses an answer read from the question are kept for the next question (CTX-2)", () => {
  const dT = { id: "q1", antigens: ["dtp"], date: "2021-10-18", evidence: "self_reported" };
  const kept = keepTold([], [dT]);
  assert.equal(kept.length, 1);
  assert.equal(kept[0].date, "2021-10-18");
  // Each question numbers its doses q1, q2...: kept ones get ids of their own.
  const zoster = { id: "q1", antigens: ["zoster"], date: "2024-11-15", evidence: "self_reported" };
  const both = keepTold(kept, [zoster]);
  assert.deepEqual(both.map((r) => r.antigens[0]), ["dtp", "zoster"]);
  assert.equal(new Set(both.map((r) => r.id)).size, 2);
  assert.deepEqual(keepTold(both, []), both); // a question without doses changes nothing
});

test("a further question's age against the booklet's date: more than a year apart asks", () => {
  // Task 2: the same ±1 year rule as on the wheel (a birthday in between is no conflict).
  assert.equal(agesDiffer(66, 70), true);
  assert.equal(agesDiffer(66, 65), false);
  assert.equal(agesDiffer(66, 67), false);
  assert.equal(agesDiffer(66, null), false); // the question names no age
});

test("the sex from the booklet and from the question: a disagreement is asked (bug 18)", () => {
  assert.deepEqual(sexNow("f", "f", null), { sex: "f", ask: false });
  assert.deepEqual(sexNow("m", null, null), { sex: "m", ask: false }); // booklet only
  assert.deepEqual(sexNow(null, "f", null), { sex: "f", ask: false }); // question only
  assert.deepEqual(sexNow("f", "m", null), { sex: null, ask: true }); // never taken silently
  assert.deepEqual(sexNow("f", "m", "f"), { sex: "f", ask: false }); // the pharmacist chose
});

test("a question dose on another date than the booklet's is shown with the latest one (task 4)", () => {
  const booklet = [
    { id: "p1-1", antigens: ["dtp"], date: "2006-09-14", flags: [] },
    { id: "p1-2", antigens: ["dtp"], date: "2015-03-01", flags: [] },
    { id: "p2-1", antigens: ["zoster"], date: "2024-11-15", flags: [] },
  ];
  const told = [
    { id: "told-1", antigens: ["dtp"], date: "2021-10-18", flags: ["differs_from_records"] },
    { id: "told-2", antigens: ["influenza"], date: "2026-10-20", flags: [] },
  ];
  const found = doseConflicts(told, booklet);
  assert.equal(found.length, 1);
  assert.equal(found[0].told.id, "told-1");
  assert.equal(found[0].record.id, "p1-2"); // the latest dT, not the 2006 one
  assert.deepEqual(doseConflicts([], booklet), []);
});

test("'nothing in the documents' never stands large above the engine's cards (bug 17)", () => {
  const none = { kind: "unknown", answer: "Dazu finde ich in den offiziellen Dokumenten nichts." };
  assert.equal(notFoundLine(none, 0), "lead"); // nothing else on screen: as before
  assert.equal(notFoundLine(none, 3), "note"); // cards: a small note under them
  assert.equal(notFoundLine({ kind: "rag", answer: "D01 says…" }, 3), null);
  assert.equal(notFoundLine({ kind: "unknown", answer: "" }, 0), null);
  assert.equal(notFoundLine(null, 2), null);
});

test("the canton of the booklet's address counts below what the questions say (bug 18)", () => {
  // Address in Zürich: no question about stays in a TBE risk area.
  assert.equal(carry(q({ vaccines: ["tbe"] }), withBooklet(NOBODY, "ZH")).canton, "ZH");
  // The question names where the person lives now: it wins over an old address.
  assert.equal(carry(q({ canton: "TI" }), withBooklet(NOBODY, "ZH")).canton, "TI");
  // An earlier question about the same person wins too.
  const known = remember(NOBODY, q({ canton: "GR", age: 50 }));
  assert.equal(carry(q({}), withBooklet(known, "ZH")).canton, "GR");
  // "Darf eine Apotheke in Genf RSV impfen?": a canton's rule, not where the person lives.
  const rule = q({ vaccines: ["rsv"], asks: ["pharmacy_permission"] });
  assert.equal(carry(rule, withBooklet(NOBODY, "ZH")).canton, null);
  // No booklet, or no canton read from it: nothing changes.
  assert.equal(carry(q({}), withBooklet(NOBODY, null)).canton, null);
  assert.equal(carry(q({}), withBooklet(NOBODY, undefined)).canton, null);
});
