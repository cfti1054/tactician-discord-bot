// KST is UTC+9. The map uses a fixed daily schedule, independent of the device timezone.
function islandLightingAt(epochMs) {
  const hour = (epochMs / 3600000 + 9) % 24;
  const morning = hour < 12;
  const smooth = t => t * t * (3 - 2 * t);
  // Travel from daylight (0) through twilight (1) to night (2), reversed at sunrise.
  const t = Math.max(0, Math.min(2, morning ? 7 - hour : hour - 17));
  const period = t < 1 ? smooth(t) : 1 + smooth(t - 1);
  return {
    period,
    dawn: morning ? 1 - Math.abs(period - 1) : 0,
    lamps: smooth(t / 2),
  };
}
