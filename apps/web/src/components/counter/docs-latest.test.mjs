// The documents' answer the screen shows is the one for the latest request (bugs.md, "Ответ
// документов запрашивается до уточнений"; P3). Run: node --test src/components/counter/docs-latest.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import { latestAnswer } from "./docs-latest.ts";

const later = (value, ms) => new Promise((ok) => setTimeout(() => ok(value), ms));
const failLater = (ms) => new Promise((_, no) => setTimeout(() => no(new Error("503")), ms));

test("no request: nothing to wait for", async () => {
  assert.equal(await latestAnswer(() => null), null);
});

test("one request, not replaced: its answer", async () => {
  const first = later("general text", 5);
  assert.equal(await latestAnswer(() => first), "general text");
});

test("asked again after the follow-up answers: the first answer, even arriving later, is dropped", async () => {
  const ref = { current: later("nur ab 65", 30) }; // asked before the follow-up questions
  setTimeout(() => (ref.current = later("chronic disease: recommended", 5)), 1);
  assert.equal(await latestAnswer(() => ref.current), "chronic disease: recommended");
});

test("the first request fails after it was replaced: the new one still answers", async () => {
  const ref = { current: failLater(10) };
  setTimeout(() => (ref.current = later("with the answers", 20)), 1);
  assert.equal(await latestAnswer(() => ref.current), "with the answers");
});

test("the latest request fails: the failure is reported (for 'Erneut versuchen')", async () => {
  const ref = { current: later("stale", 5) };
  ref.current = failLater(5);
  await assert.rejects(latestAnswer(() => ref.current), /503/);
});

test("a reset while waiting (no request any more): nothing", async () => {
  const ref = { current: later("for the previous person", 20) };
  setTimeout(() => (ref.current = null), 1);
  assert.equal(await latestAnswer(() => ref.current), null);
});
