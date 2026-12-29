import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {runInNewContext} from 'node:vm';

const source = readFileSync(new URL('./static/flags.js', import.meta.url), 'utf8');
const draw = runInNewContext(source + '\ndrawChannelFlag');

function render(changes = {}) {
  const texts = [];
  const ctx = new Proxy({
    measureText: text => ({width:[...text].length * 10}),
    fillText: text => texts.push(text),
  }, {get(obj,key) { return obj[key] ?? (() => {}); }});
  const bounds = draw(ctx, {
    x:80, y:140, lift:60, width:390, height:640, reserved:[],
    name:'게임방', count:2, color:'#f54559', progress:1, phase:0, ...changes,
  });
  return {texts, ...bounds};
}

test('a closed pennant has no text and unfurls before the caption appears', () => {
  const closed = render({progress:0});
  const opening = render({progress:0.4});
  const open = render();
  assert.deepEqual(closed.texts, []);
  assert.deepEqual(opening.texts, []);
  assert.ok(closed.w < opening.w && opening.w < open.w);
  assert.deepEqual(open.texts, ['게임방 · 2명']);
  assert.deepEqual(render({count:0}).texts, ['게임방 · 0명']);
});

test('long names preserve counts and flags fit near screen edges', () => {
  for (const x of [14, 160, 311]) {
    const flag = render({x,y:55,width:320,name:'긴 채널 이름'.repeat(16),count:123});
    assert.match(flag.texts[0], /… · 123명$/);
    assert.ok(flag.x - flag.w/2 >= 0 && flag.x + flag.w/2 <= 320);
    assert.ok(flag.y - flag.h/2 >= 0);
  }
});

test('the unfurled flag avoids a nearby control when the other side is free', () => {
  const panel = {x:286,y:80,w:148,h:120};
  const flag = render({x:195,reserved:[panel]});
  assert.ok(flag.x + flag.w/2 < panel.x - panel.w/2);
});
