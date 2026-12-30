// Cumulative voice hours for ship levels 1–20, shared by the map and catalogue.
const IslandModels = (() => {
  'use strict';
  const levels = [0, 2, 5, 10, 20, 50, 70, 100, 150, 200,
                  270, 350, 420, 500, 550, 600, 700, 800, 900, 1000];
  const ranks = ['나룻배', '돛단배', '소형 범선', '무역선', '대형 범선',
                 '갤리온선', '왕실 함선', '전설의 함선', '유령선', '천공선',
                 '비취 보선', '철갑 거북선', '해룡선', '황동 증기선', '빙하 쇄빙선',
                 '불사조선', '숲의 방주', '월광선', '흑룡 전함', '별빛 기함'];
  const airborne = level => level===10 || level===20;
  const tier = hours => levels.findLastIndex(min => hours >= min);
  return {levels, ranks, tier, airborne};
})();
