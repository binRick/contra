// The chat feed's timing: pure, no DOM, no clock.

/**
 * The partner messages on screen at videoMs, oldest first, each with at_ms (when its bubble appeared).
 * Message k appears at max(its own wall_ms, the previous message's appearance + holdMs), so a burst of messages in
 * one frame is shown one after another, holdMs apart, in order and none dropped; the newest maxShown are kept.
 */
export function chatQueue(messages, videoMs, holdMs = 2500, maxShown = 4) {
  const shown = [];
  let prev = -Infinity;
  for (const m of messages) {
    const at = Math.max(m.wall_ms, prev + holdMs);
    if (at > videoMs) break;
    shown.push({ ...m, at_ms: at });
    prev = at;
  }
  return shown.slice(-maxShown);
}
