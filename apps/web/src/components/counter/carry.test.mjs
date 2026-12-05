// What a further question about the same person keeps from the earlier ones (bugs.md CTX-1).
// Run: node --test src/components/counter/carry.test.mjs (Node 22.18+ strips the types).
import assert from "node:assert/strict";
import { test } from "node:test";

import { carry, keepTold, NOBODY, remember } from "./carry.ts";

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
