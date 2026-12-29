const harborUrl = new URL(document.currentScript.dataset.harborSrc, document.currentScript.src);

function mountShipCatalogue(catalogue) {
  'use strict';
  if (catalogue.querySelector('#fleet')) return;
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
      <canvas width="480" height="446" aria-hidden="true"></canvas>
      <strong></strong>
      <span class="hours"></span>
    </button>
  </template>

<dialog class="ship-detail" aria-labelledby="ship-title">
  <div class="line">
    <span id="rank" class="level"></span>
    <button class="btn btn-ghost" id="close" aria-label="닫기">닫기 ×</button>
  </div>
  <canvas id="detail" width="1000" height="840" aria-label="드래그하거나 방향키로 선박 회전" tabindex="0"></canvas>
  <div class="line">
    <button class="btn" id="prev" aria-label="이전 선박">‹</button>
    <div>
      <h2 id="ship-title" aria-live="polite"></h2>
      <p class="hours" id="requirement"></p>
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
    '돛마다 금빛 테두리를 두르고 맨 위 돛을 한 가지 색으로 물들였어요.',
    '가운데 돛대가 높아지고 꼭대기에 금빛 장식이 생겨요.',
    '바닷빛으로 빛나는 돛과 어두운 선체가 특징이에요. 유령선의 색상은 고정돼요.',
    '돛 대신 기낭을 달아 물 위로 떠올라요.'
  ];

  const homeAngle = .28;
  const homePitch = .32;
  let index = 0, angle = homeAngle, pitch = homePitch;
  let draw, paint = null;
  function redraw() {
    draw(detail, index, angle, pitch, paint);
  }
  function redrawCards() {
    cards.forEach((canvas,i) => draw(canvas, i, homeAngle, i === 0 ? .62 : homePitch, paint));
  }
  const label = i => 'LV. '+String(i+1).padStart(2,'0');
  const requirement = i => i===0 ? '기본 지급' : levels[i].toLocaleString('ko-KR')+'시간';
  function show(i) {
    index = (i+levels.length)%levels.length;
    byId('rank').textContent = label(index);
    byId('ship-title').textContent = ranks[index];
    byId('requirement').textContent = requirement(index);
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
    return button.querySelector('canvas');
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
      const {createShipPreview} = await import(harborUrl.href);
      draw = await createShipPreview();
      redrawCards();
      for (const card of byId('fleet').children) card.disabled = false;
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
}

const standaloneCatalogue = document.querySelector('main.catalogue');
if (standaloneCatalogue) mountShipCatalogue(standaloneCatalogue);
