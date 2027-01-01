const harborUrl = new URL(document.currentScript.dataset.harborSrc, document.currentScript.src);

function mountShipCatalogue(catalogue, applyPaint) {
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
  <div class="paint-actions" hidden>
    <span id="paint-status" role="status"></span>
    <button type="button" id="apply-paint" class="btn" disabled>내 배에 적용</button>
  </div>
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

  const homeAngle = .28;
  const homePitch = .32;
  let index = 0;
  let draw, paint = null, saved = null, saving = false;
  const apply = byId('apply-paint'), status = byId('paint-status');
  function updatePaint(message) {
    const changed = paint !== saved;
    apply.disabled = saving || !changed;
    status.textContent = message || (changed ? '적용하면 다른 멤버에게도 보여요.' : '현재 내 배에 적용된 색상이에요.');
  }
  function selectPaint(color) {
    paint = color;
    byId('paint').querySelectorAll('button').forEach((button,i) => {
      button.setAttribute('aria-pressed', String(colors[i][1] === paint));
    });
    if (draw) {
      redrawCards();
      if (dialog.open) redraw();
    }
    updatePaint();
  }
  if (applyPaint) {
    apply.parentElement.hidden = false;
    apply.onclick = async () => {
      if (saving || paint === saved) return;
      saving = true;
      const color = paint;
      updatePaint('저장 중…');
      let message;
      try {
        await applyPaint(color);
        saved = color;
        if (paint === color) message = '내 배에 적용했어요.';
      } catch (error) {
        message = error.message;
      }
      saving = false;
      updatePaint(message);
    };
    updatePaint();
  }
  const {redraw,reset} = bindShipView(dialog, (angle,pitch) => draw(detail,index,angle,pitch,paint));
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
    button.title = name;
    button.onclick = () => selectPaint(color);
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
  byId('reset').onclick = () => reset(homeAngle,homePitch);
  return function setLevel(level, color = null) {
    if (!saving && saved !== color) {
      const previewing = paint !== saved;
      saved = color;
      if (previewing) updatePaint();
      else selectPaint(color);
    }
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

function bindShipView(dialog, render) {
  const detail = dialog.querySelector('canvas');
  let angle = .28, pitch = .32;
  const redraw = () => render(angle,pitch);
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
  return {redraw, reset(yaw,tilt) { angle=yaw; pitch=tilt; redraw(); }};
}

// Render only the nearby rows and reuse one thumbnail per hull and paint.
function rankShipPreviews(drawer, dialog) {
  const cache = new Map(), detail = dialog.querySelector('canvas');
  let selected;
  const view = bindShipView(dialog, (angle,pitch) => {
    selected.draw(detail,selected.tier,angle,pitch,selected.color);
  });
  dialog.querySelector('button').onclick = () => dialog.close();
  const observer = new IntersectionObserver(entries => {
    for (const {target,isIntersecting} of entries) {
      if (!isIntersecting) continue;
      observer.unobserve(target);
      target.loadPreview();
    }
  }, {root:drawer,rootMargin:'120px'});
  function buttonFor({name,color},tier) {
    const button = document.createElement('button');
    const title = IslandModels.ranks[tier];
    button.type = 'button';
    button.disabled = true;
    button.setAttribute('aria-haspopup','dialog');
    button.setAttribute('aria-label',name+'의 '+title+' 확대');
    button.innerHTML = '<svg aria-hidden="true"><use href="#sail"/></svg>';
    button.loadPreview = async () => {
      try {
        const draw = await loadShipPreview();
        if (!button.isConnected) return;
        const key = tier+':'+(color||'');
        const pitch = tier === 0 ? .62 : .32;
        if (!cache.has(key)) {
          const canvas = document.createElement('canvas');
          canvas.width = 184;
          canvas.height = 160;
          draw(canvas,tier,-.42,pitch,color);
          cache.set(key,canvas.toDataURL());
        }
        const image = new Image();
        image.alt = '';
        image.src = cache.get(key);
        button.replaceChildren(image);
        button.disabled = false;
        button.onclick = () => {
          selected = {draw,tier,color};
          dialog.querySelector('bdi').textContent = name;
          dialog.querySelector('h2').textContent = 'Lv. '+(tier+1)+' · '+title;
          dialog.showModal();
          view.reset(-.42,pitch);
        };
      } catch {
        // Preserve the sail and level if WebGL preview creation fails.
      }
    };
    observer.observe(button);
    return button;
  }
  return {buttonFor,clear:()=>observer.disconnect()};
}

// The logbook, rankings and catalogue all share one WebGL context.
let previewRenderer;
function loadShipPreview() {
  return previewRenderer ??= import(harborUrl.href)
    .then(module => module.createShipPreview())
    .catch(error => { previewRenderer = null; throw error; });
}

const standaloneCatalogue = document.querySelector('main.catalogue');
if (standaloneCatalogue) mountShipCatalogue(standaloneCatalogue);
