import { test } from "node:test";
import assert from "node:assert/strict";
import { mergeSegments, holdingText, sparkHeights, formatClock, formatReal, pendingSeconds, formatLead } from "../model.mjs";
import { controllerSvg } from "../controller.mjs";

test("merge", () => assert.deepEqual(mergeSegments([...Array(6)].map(() => ["right","fire"]).concat([...Array(6)].map(() => ["jump"]))).map(s => [s.start, s.length, s.label]), [[0,6,"→ + FIRE"],[6,6,"JUMP"]]));
test("idle", () => assert.equal(mergeSegments(Array(12).fill([]))[0].label, "nothing"));
test("holding", () => { assert.equal(holdingText(["down","fire"]), "↓ + FIRE"); assert.equal(holdingText([]), "(nothing)"); assert.equal(holdingText(["right"]), "→ run"); assert.equal(holdingText(["down"]), "↓ prone"); assert.equal(holdingText(["up"]), "↑ aim"); });
test("spark cap", () => assert.deepEqual(sparkHeights([3, 6, 12]), [0.5, 1, 1]));
test("clocks", () => { assert.equal(formatClock(1.1), "0:01.1"); assert.equal(formatReal(33), "0:33"); assert.equal(formatReal(3725), "1:02:05"); });
test("lead share", () => { assert.equal(formatLead(0.625), "63%"); assert.equal(formatLead(0), "0%"); assert.equal(formatLead(null), "—"); });

test("merge keeps button order and labels runs", () => {
  const segs = mergeSegments([["left"], ["left"], ["jump", "right"], ["right", "jump"], []]);
  assert.deepEqual(segs.map(s => [s.start, s.length, s.label]), [[0, 2, "← run"], [2, 2, "→ + JUMP"], [4, 1, "nothing"]]);
  assert.deepEqual(segs[1].buttons, ["right", "jump"]);
});
test("merge of an empty plan", () => assert.deepEqual(mergeSegments([]), []));
test("holding orders like the pad", () => assert.equal(holdingText(["jump", "fire", "up"]), "↑ + FIRE + JUMP"));
test("spark custom cap", () => assert.deepEqual(sparkHeights([1, 0, -1], 2), [0.5, 0, 0]));
test("clock rounding", () => { assert.equal(formatClock(0), "0:00.0"); assert.equal(formatClock(61.25), "1:01.2"); assert.equal(formatReal(0), "0:00"); assert.equal(formatReal(59.9), "0:59"); });
test("pending seconds", () => { assert.equal(pendingSeconds(1000, 4200), 3.2); assert.equal(pendingSeconds(5000, 4000), 0); });
test("NES pad: B fires, A jumps, no shoulder buttons", () => {
  const s = controllerSvg("#4ea8ff", ["fire", "up"]);
  for (const b of ["B", "up"]) assert.match(s, new RegExp(`data-btn="${b}"[^>]*fill="#4ea8ff"`));
  for (const b of ["A", "down", "left", "right"]) assert.doesNotMatch(s, new RegExp(`data-btn="${b}"[^>]*fill="#4ea8ff"`));
  assert.match(controllerSvg("#ff5a5a", ["jump"]), /data-btn="A"[^>]*class="btn on"/);
  for (const b of ["L", "R", "X", "Y"]) assert.doesNotMatch(s, new RegExp(`data-btn="${b}"`));
  for (const t of [">FIRE<", ">JUMP<", ">SELECT<", ">START<"]) assert.ok(s.includes(t), t);
});
