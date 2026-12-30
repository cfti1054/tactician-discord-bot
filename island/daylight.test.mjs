import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {runInNewContext} from 'node:vm';

const source = readFileSync(new URL('./static/daylight.js', import.meta.url), 'utf8');
const lighting = runInNewContext(source + '\nislandLightingAt');
const midnight = Date.parse('2026-12-29T00:00:00+09:00');
const at = hour => lighting(midnight + hour * 3600000);

test('KST light cycle stays anchored across UTC and Korean date boundaries', () => {
  for (const hour of [0, 5, 19, 23, 24, 29]) {
    assert.equal(at(hour).period, 2);
    assert.equal(at(hour).lamps, 1);
  }
  for (const hour of [7, 12, 17, 31]) {
    assert.equal(at(hour).period, 0);
    assert.equal(at(hour).lamps, 0);
  }
  assert.equal(at(6).period, 1);
  assert.equal(at(18).period, 1);
  assert.equal(at(6).dawn, 1);
  assert.equal(at(18).dawn, 0);
});

test('dawn and dusk interpolate continuously, including across midnight', () => {
  let previous = at(0);
  for (let minute = 1; minute <= 1440; minute++) {
    const current = at(minute / 60);
    for (const key of ['period', 'lamps', 'dawn']) {
      assert.ok(Math.abs(current[key] - previous[key]) < 0.03);
    }
    if (minute > 300 && minute <= 420) assert.ok(current.period < previous.period);
    if (minute > 1020 && minute <= 1140) assert.ok(current.period > previous.period);
    previous = current;
  }
});
