// Cumulative voice hours for ship levels 1–20, shared by the map and catalogue.
const IslandModels = (() => {
  'use strict';
  const levels = [0, 2, 5, 10, 20, 50, 70, 100, 150, 200,
                  270, 350, 420, 500, 550, 600, 700, 800, 900, 1000];
  const ranks = ['나룻배', '돛단배', '소형 범선', '무역선', '대형 범선',
                 '갤리온선', '왕실 함선', '전설의 함선', '유령선', '천공선',
                 '비취 보선', '철갑 거북선', '해룡선', '황동 증기선', '빙하 쇄빙선',
                 '불사조선', '숲의 방주', '월광선', '흑룡 전함', '별빛 기함'];
  const tier = hours => levels.findLastIndex(min => hours >= min);
  // All hulls share the same waterline. Only the reveal adds a brief swell.
  const hullHeight = (bob, upgrade) => .027 + bob + .06*(upgrade?.glow ?? 0);
  // Keep the authoritative level for the guide and roster. The scene alone
  // holds on to the previous hull until the light has passed its tallest mast.
  function nextUpgrade(old, user, active, reduced) {
    if (reduced || !(old?.room > 0) || user.room < 1 || user.level < old.level) return null;
    if (user.level === old.level) return active ?? null;
    return {from:old.level, to:user.level, begin:null, progress:0, cut:-.5, glow:0};
  }
  function advanceUpgrade(effect, time) {
    effect.begin ??= time;
    const p = effect.progress = Math.min(1, (time - effect.begin) / 2.6);
    const x = Math.max(0, Math.min(1, (p - .12) / .64));
    const sweep = x*x*(3 - 2*x);
    effect.cut = -.5 + 4.1*sweep;
    effect.glow = Math.sin(Math.PI*p)**2;
    return p >= 1;
  }
  return {levels, ranks, tier, hullHeight, nextUpgrade, advanceUpgrade};
})();
