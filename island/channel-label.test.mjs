import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {runInNewContext} from 'node:vm';

const source = readFileSync(new URL('./static/channel-label.js', import.meta.url), 'utf8');
const draw = runInNewContext(source + '\ndrawChannelLabel');

function render(changes = {}) {
  const texts = [], dots = [], fills = [];
  const ctx = new Proxy({
    measureText: text => ({width:[...text].length * 10}),
    fillText(text) { texts.push(text); },
    arc() { dots.push(true); },
    fill() { fills.push({alpha:this.globalAlpha, color:this.fillStyle}); },
  }, {get(obj,key) { return obj[key] ?? (() => {}); }});
  const bounds = draw(ctx, {
    x:195,y:140,width:390,height:640,reserved:[],
    name:'게임방',count:2,progress:1,...changes,
  });
  return {texts,dots,fills,bounds};
}

test('idle channels draw no decoration and have no label hit target', () => {
  assert.deepEqual(render({progress:0}),{texts:[],dots:[],fills:[],bounds:null});
});

test('the label fades up to the island top and indicates a vacant channel', () => {
  const opening = render({progress:.4}), open = render(), empty = render({count:0});
  assert.equal(opening.fills[0].alpha,.4);
  assert.equal(opening.bounds.y-open.bounds.y,3);
  assert.equal(open.bounds.y+open.bounds.h/2,140);
  assert.equal(open.bounds.x,195);
  assert.deepEqual(open.texts,['게임방','2명']);
  assert.deepEqual(empty.texts,['게임방','0명']);
  assert.equal(open.dots.length,1);
  assert.notEqual(open.fills[1].color,empty.fills[1].color);
});

test('long names keep the count and fit even at the corners of a mobile screen', () => {
  for (const x of [0,160,320]) for (const y of [0,640]) {
    const {texts,bounds:b} = render({x,y,width:320,name:'긴 채널 이름'.repeat(16),count:123});
    assert.match(texts[0],/…$/);
    assert.equal(texts[1],'123명');
    assert.ok(b.x-b.w/2>=0 && b.x+b.w/2<=320);
    assert.ok(b.y-b.h/2>=0 && b.y+b.h/2<=640);
  }
});

test('name elision keeps grouped emoji intact', () => {
  const {texts} = render({name:'게임방에서놀자👨‍👨‍👧‍👧'.repeat(2)});
  assert.equal(texts[0],'게임방에서놀자…');
});

test('the label avoids stacked buttons and the server header', () => {
  const reserved = [{x:132,y:40,w:236,h:50},{x:36,y:99,w:42,h:42},{x:36,y:148,w:42,h:42}];
  const {bounds:b} = render({x:50,y:56,reserved});
  for (const r of reserved)
    assert.ok(Math.abs(b.x-r.x)>(b.w+r.w)/2 || Math.abs(b.y-r.y)>(b.h+r.h)/2);
  assert.ok(b.x-b.w/2>=0 && b.y-b.h/2>=0);
});
