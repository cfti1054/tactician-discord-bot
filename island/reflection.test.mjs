import assert from 'node:assert/strict';
import {test} from 'node:test';
import * as T from 'three';
import {waterReflection} from './harbor/reflection.js';

function setup() {
  const mirror = waterReflection();
  const eye = new T.OrthographicCamera(-16,16,10,-10,.1,200);
  const frames = [];
  let current;
  const gfx = {
    domElement:{width:1440,height:900},
    setRenderTarget(target) {current=target},
    render(scene,camera) {
      assert.equal(current.texture,mirror.texture);
      assert.ok(camera.layers.isEnabled(0) && !camera.layers.isEnabled(1));
      camera.updateMatrixWorld();
      frames.push({camera:camera.clone(),width:current.width});
    },
  };
  function render(t,low=false,mood=0) {
    eye.updateMatrixWorld();
    eye.updateProjectionMatrix();
    mirror.render(gfx,null,eye,t,mood,low);
    assert.equal(current,null);
  }
  return {mirror,eye,frames,render};
}

test('reflections stay aligned through orbit, pan and zoom, even with a frozen clock', () => {
  for (const low of [false,true]) {
    const {mirror,eye,frames,render}=setup();
    for (let i=0;i<36;i++) {
      const a=i*.21;
      eye.position.set(45*Math.sin(a),26+8*Math.sin(a*.4),45*Math.cos(a));
      eye.lookAt(3,1.4,-2);
      render(0,low);
      assert.equal(frames.length,i*2+1);
      eye.left-=.2; eye.right+=.2;
      render(0,low);
      assert.equal(frames.length,i*2+2);
      const {camera,width}=frames.at(-1);
      assert.ok(width>0 && width<=(low?448:896));
      // Points on the waterline must sample the same place in both views.
      for (const point of [[0,0,0],[3,0,-1],[-4,0,7]]) {
        const direct=new T.Vector3(...point).project(eye);
        const reflected=new T.Vector3(...point).project(camera);
        assert.ok(Math.abs(reflected.x-direct.x*mirror.zoom)<1e-6);
        assert.ok(Math.abs(reflected.y+direct.y*mirror.zoom)<1e-6);
      }
    }
  }
});

test('an idle view reuses its image until animation, lighting, roster or quality changes', () => {
  const {mirror,eye,frames,render}=setup();
  eye.position.set(4,18,34);
  eye.lookAt(0,0,0);
  render(0);
  render(.01);
  assert.equal(frames.length,1);
  render(.06);
  render(.06,false,2);
  mirror.invalidate();
  render(.06,false,2);
  render(.06,true,2);
  assert.equal(frames.length,5);
  assert.ok(frames[4].width<frames[3].width);
});
