const harborUrl = new URL(document.currentScript.dataset.harborSrc, document.currentScript.src);

function mountShipCatalogue(catalogue) {
  'use strict';
  const { levels, ranks } = IslandModels;
  catalogue.innerHTML = `
  <header>
    <div class="catalogue-title">
      <p class="brand">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
          <path d="M11 2 3 15h8ZM13 5v10h8ZM1 17h22l-4 5H5Z"/>
        </svg>
        먼종별 아일랜드
      </p>
      <h1>선박 도감</h1>
    </div>
    <div id="paint" role="group" aria-label="미리보기 색상"><span>선박 색상</span></div>
  </header>
  <p class="hint">누적 음성 시간에 따라 배가 성장해요. 배를 선택하면 확대해서 돌려볼 수 있어요.</p>
  <p id="preview-status" role="status" class="hint">선박을 불러오는 중…</p>
  <section id="fleet" aria-label="단계별 선박"></section>
  <template id="card">
    <button class="ship" type="button" aria-haspopup="dialog">
      <span class="level"></span>
      <svg class="ship-lock" viewBox="0 0 24 24" role="img" aria-label="잠김">
        <rect x="5" y="10" width="14" height="11" rx="3"/>
        <path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3"/>
      </svg>
      <canvas width="480" height="446" aria-hidden="true"></canvas>
      <strong></strong>
      <span class="hours"></span>
    </button>
  </template>

<dialog class="ship-detail" aria-labelledby="ship-title" aria-describedby="requirement">
  <div class="line">
    <span id="rank" class="level"></span>
    <button class="btn btn-ghost" id="close" aria-label="닫기">닫기 ×</button>
  </div>
  <canvas id="detail" width="1000" height="840" aria-label="드래그하거나 방향키로 선박 회전" tabindex="0"></canvas>
  <div class="line">
    <button class="btn" id="prev" aria-label="이전 선박">‹</button>
    <div>
      <h2 id="ship-title" aria-live="polite"></h2>
      <p class="hours" id="requirement" aria-live="polite"></p>
    </div>
    <button class="btn" id="next" aria-label="다음 선박">›</button>
  </div>
  <p id="feature"></p>
  <div class="line">
    <span class="text-small">드래그 · 방향키로 회전</span>
    <button class="btn" id="reset">시점 초기화</button>
  </div>
</dialog>`;
  const byId = id => catalogue.querySelector('#' + id);
  const dialog = catalogue.querySelector('dialog');
  const detail = byId('detail');
  const colors = [
    ['기본 색상', null],
    ['주황', '#ff7444'], ['노랑', '#ffbb38'], ['민트', '#2fb7aa'],
    ['하늘', '#69c9ef'], ['보라', '#bd81ff'], ['분홍', '#ef80b3']
  ];
  const features = [
    '낮은 나무 선체에 노 두 개와 세 줄의 벤치를 얹었어요.',
    '돛대 하나에 삼각 돛 두 장을 펼쳐요.',
    '두 단으로 부푼 사각 돛과 창문이 달린 선실이 생겨요.',
    '두 돛대에 사각 돛을 달고 뱃머리에 삼각 돛을 더했어요.',
    '세 번째 돛대와 뱃머리의 긴 활대가 더해져요.',
    '금빛 테두리를 두르고 양쪽에 대포를 네 문씩 실었어요.',
    '왕실의 문장을 수놓은 돛과 금빛 난간을 갖췄어요.',
    '높은 돛대 아래 별 문양을 새긴 돛이 펼쳐져요.',
    '어두운 선체 위로 찢어진 돛이 바닷빛을 내요.',
    '줄무늬 기낭과 한 쌍의 황동 엔진을 달고 항해해요.',
    '가로 활대를 촘촘히 엮은 부채꼴 돛이 바람을 받아요.',
    '철갑 지붕 아래 노를 젓고 용머리가 뱃길을 열어요.',
    '뱃머리에 용을 새기고 양옆으로 둥근 방패를 걸었어요.',
    '돛 대신 증기 기관과 커다란 외륜으로 항해해요.',
    '두꺼운 장갑과 얼음을 가르는 튼튼한 뱃머리가 특징이에요.',
    '황금빛 불사조가 날개를 펼치고 불꽃을 닮은 돛이 솟아올라요.',
    '갑판에 나무가 뿌리를 내리고 잎사귀 사이로 작은 성소가 보여요.',
    '초승달과 별이 새겨진 밤빛 돛을 따라 항해해요.',
    '검은 용의 뿔과 날개가 보랏빛 돛을 감싸요.',
    '별을 품은 황금 고리와 상아색 날개가 선체를 감싸요.'
  ];

  const homeAngle = .28;
  const homePitch = .32;
  let index = 0, angle = homeAngle, pitch = homePitch;
  let draw, paint = null;
  function redraw() {
    draw(detail, index, angle, pitch, paint);
  }
  function redrawCards() {
    cards.forEach((card,i) => draw(card.querySelector('canvas'), i, homeAngle, i === 0 ? .62 : homePitch, paint));
  }
  const label = i => 'LV. '+String(i+1).padStart(2,'0');
  const requirement = i => i===0 ? '기본 지급' : levels[i].toLocaleString('ko-KR')+'시간';
  let myLevel = null;
  const isLocked = i => myLevel !== null && i >= myLevel;
  function updateDetail() {
    const locked = isLocked(index);
    dialog.classList.toggle('locked', locked);
    byId('requirement').textContent = locked ? '누적 '+requirement(index)+'에 열려요' : requirement(index);
  }
  function show(i) {
    index = (i+levels.length)%levels.length;
    byId('rank').textContent = label(index);
    byId('ship-title').textContent = ranks[index];
    updateDetail();
    byId('feature').textContent = features[index];
    if (!dialog.open) dialog.showModal();
    redraw();
  }
  const cards = ranks.map((name,i) => {
    const button = byId('card').content.firstElementChild.cloneNode(true);
    button.disabled = true;
    button.querySelector('.level').textContent = label(i);
    button.querySelector('strong').textContent = name;
    button.querySelector('.hours').textContent = requirement(i);
    button.onclick = () => show(i);
    byId('fleet').append(button);
    return button;
  });
  for (const [name,color] of colors) {
    const button = document.createElement('button');
    if (color) button.style.setProperty('--paint', color);
    button.setAttribute('aria-pressed', String(color === null));
    button.setAttribute('aria-label', name);
    button.onclick = () => {
      for (const other of byId('paint').querySelectorAll('button')) {
        other.setAttribute('aria-pressed', String(other===button));
      }
      paint = color;
      if (draw) redrawCards();
    };
    byId('paint').append(button);
  }
  async function loadPreview() {
    const status = byId('preview-status');
    status.textContent = '선박을 불러오는 중…';
    try {
      draw = await loadShipPreview();
      redrawCards();
      for (const card of cards) card.disabled = false;
      status.hidden = true;
    } catch {
      draw = null;
      status.textContent = '선박을 표시할 수 없어요. 연결 상태와 WebGL 2 지원 여부를 확인해 주세요. ';
      const retry = document.createElement('button');
      retry.className = 'btn';
      retry.textContent = '다시 시도';
      retry.onclick = loadPreview;
      status.append(retry);
    }
  }
  loadPreview();
  byId('close').onclick = () => dialog.close();
  byId('prev').onclick = () => show(index-1);
  byId('next').onclick = () => show(index+1);
  byId('reset').onclick = () => {
    angle = homeAngle;
    pitch = homePitch;
    redraw();
  };
  let pendingFrame = 0;
  function rotateBy(dx,dy) {
    angle -= dx;
    pitch = Math.min(1.45,Math.max(-.2,pitch+dy));
    if (!pendingFrame) pendingFrame = requestAnimationFrame(() => {
      pendingFrame = 0;
      if (dialog.open) redraw();
    });
  }
  let drag;
  detail.onpointerdown = event => {
    if (!event.isPrimary) return;
    detail.setPointerCapture(event.pointerId);
    drag = event;
  };
  detail.onlostpointercapture = () => { drag = null; };
  detail.onpointermove = event => {
    if (drag?.pointerId !== event.pointerId) return;
    rotateBy((event.clientX-drag.clientX)*.014,(event.clientY-drag.clientY)*.012);
    drag = event;
  };
  dialog.onkeydown = event => {
    const delta = {ArrowLeft:[-.2,0],ArrowRight:[.2,0],ArrowUp:[0,.15],ArrowDown:[0,-.15]};
    if (!delta[event.key]) return;
    event.preventDefault();
    rotateBy(...delta[event.key]);
  };
  return function setLevel(level) {
    if (myLevel === level) return;
    myLevel = level;
    cards.forEach((card,i) => {
      card.classList.toggle('locked', isLocked(i));
      if (i+1 === level) card.setAttribute('aria-current','true');
      else card.removeAttribute('aria-current');
    });
    if (dialog.open) updateDetail();
  };
}

// Both the logbook and catalogue copy their thumbnails from one WebGL context.
let previewRenderer;
function loadShipPreview() {
  return previewRenderer ??= import(harborUrl.href)
    .then(module => module.createShipPreview())
    .catch(error => { previewRenderer = null; throw error; });
}

const standaloneCatalogue = document.querySelector('main.catalogue');
if (standaloneCatalogue) mountShipCatalogue(standaloneCatalogue);
