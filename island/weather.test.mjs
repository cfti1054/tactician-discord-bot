import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {runInNewContext} from 'node:vm';
import {swellField,exposureAt} from './harbor/swell.js';

const source = readFileSync(new URL('./static/weather.js',import.meta.url),'utf8');
const {conditions} = runInNewContext(source+'\nIslandWeather');

test('snow falls with or without reported depth, and can remain after clearing', () => {
  for (const code of [71,73,75,77,85,86]) {
    const w = conditions({code});
    assert.ok(w.snow > 0 && w.cover > 0 && !w.rain);
  }
  const snowpack = conditions({code:0,snow_depth:.05});
  assert.equal(snowpack.snow,0);
  assert.equal(snowpack.cover,1);
  assert.ok(conditions({code:3,snowfall:.02}).snow > 0);
});

test('showers, thunderstorms and wind produce swells, independent of daylight', () => {
  for (const code of [80,81,82,95,96,99]) {
    const w = conditions({code});
    assert.ok(w.rain > 0 && w.waves > .8 && !w.snow);
  }
  assert.ok(conditions({code:3,showers:.2}).waves > conditions({code:61}).waves);
  assert.equal(conditions({code:0,wind_speed_10m:70}).waves,1);
  for (const data of [null,{code:0}]) {
    const w = conditions(data);
    assert.equal(w.waves+w.snow+w.rain+w.cover+w.cloud,0);
  }
});

test('vessel roll and trim track the slope of the displaced water across time', () => {
  const field=swellField();
  const eps=.0001;
  for (const time of [0,4.7,60,36000]) {
    field.advance(time);
    for (const [x,z] of [[0,0],[6.7,10],[-32,17]]) {
      const h=(u,v)=>field.sample(u,v,.86).height;
      const {height,dx,dz}=field.sample(x,z,.86);
      assert.ok(Math.abs(height)<.48);
      assert.ok(Math.abs(dx-(h(x+eps,z)-h(x-eps,z))/(2*eps))<1e-6);
      assert.ok(Math.abs(dz-(h(x,z+eps)-h(x,z-eps))/(2*eps))<1e-6);
      assert.equal(Math.abs(field.sample(x,z,0).height),0);
    }
  }
});

test('both island and reef shorelines shelter moored hulls', () => {
  const data=new Uint8Array(8).fill(255);
  const shore={width:{x:4,y:8},texture:{image:{data,width:2}}};
  assert.equal(exposureAt(shore,0,0),1);
  data[0]=0;
  assert.equal(exposureAt(shore,-1,-1),0);
  data[7]=0;
  assert.equal(exposureAt(shore,2,2),0);
  assert.equal(exposureAt(shore,2,-2),1);
});
