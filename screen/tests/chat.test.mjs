import { test } from "node:test";
import assert from "node:assert/strict";
import { chatQueue } from "../chat.mjs";

const msg = (i, wall_ms, side = i % 2 ? "P2" : "P1") => ({ decision: 1, side, ai: side === "P1" ? "CLAUDE" : "CHATGPT", text: `m${i}`, wall_ms });

test("chat queue holds bursts", () => {
  const five = [0, 1, 2, 3, 4].map(i => msg(i, 10_000));
  const at = t => chatQueue(five, t, 2500, 10).map(m => m.text);
  assert.deepEqual(at(9_999), []);
  assert.deepEqual(at(10_000), ["m0"]);
  assert.deepEqual(at(12_499), ["m0"]);
  assert.deepEqual(at(12_500), ["m0", "m1"]);
  assert.deepEqual(at(17_500), ["m0", "m1", "m2", "m3"]);
  assert.deepEqual(at(20_000), ["m0", "m1", "m2", "m3", "m4"]); // none dropped, in order
  assert.deepEqual(chatQueue(five, 20_000).map(m => m.at_ms), [12_500, 15_000, 17_500, 20_000]); // newest 4 shown
});

test("a message later than the hold keeps its own time", () => {
  const ms = [msg(0, 1000), msg(1, 9000)];
  assert.deepEqual(chatQueue(ms, 1e9).map(m => m.at_ms), [1000, 9000]);
});

test("chat queue is pure", () => {
  const ms = [msg(0, 5), msg(1, 5), msg(2, 6000)];
  const copy = structuredClone(ms);
  const a = chatQueue(ms, 6000), b = chatQueue(ms, 6000);
  assert.deepEqual(a, b);
  assert.deepEqual(ms, copy);
  assert.deepEqual(chatQueue([], 1e9), []);
});
