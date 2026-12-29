// The map and catalogue both index the ten Blender ships by cumulative voice hours.
const IslandModels = (() => {
  'use strict';
  const levels = [0, 5, 15, 30, 60, 100, 200, 350, 500, 1000];
  const ranks = ['나룻배', '돛단배', '소형 범선', '무역선', '대형 범선',
                 '갤리온선', '왕실 함선', '전설의 함선', '유령선', '천공선'];
  const tier = hours => levels.findLastIndex(min => hours >= min);
  return {levels, ranks, tier};
})();
