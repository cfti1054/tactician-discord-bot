import assert from 'node:assert/strict';
import {test} from 'node:test';
import {sailingCourses} from './harbor/courses.js';

const path = [[0,0,0],[3,4,5],[3,10,11],[7,10,15]];
const ship = (from,to,own=false) => ({own,course:{path,from,to,alpha:.75}});

test('the water guide clips both ends to the visible part of the planned course', () => {
  const {mesh,update} = sailingCourses({value:0});
  update([ship(2.5,8,true)],.04);
  assert.ok(mesh.visible && mesh.material.depthTest && !mesh.material.depthWrite);
  assert.ok(mesh.layers.isEnabled(1) && !mesh.layers.isEnabled(0));
  const {ends,stroke} = mesh.geometry.attributes;
  assert.equal(mesh.geometry.instanceCount,2);
  assert.deepEqual([...ends.array.slice(0,8)], [1.5,2,3,4, 3,4,3,7]);
  assert.deepEqual([...stroke.array.slice(0,8)], [2.5,5,1,.75, 5,8,1,.75]);

  update([ship(11,15,true)],.02);
  assert.equal(mesh.geometry.instanceCount,2);
  assert.deepEqual([...ends.array.slice(0,8)], [3,10,7,10, 7,10,7,10]);
  assert.deepEqual([...stroke.array.slice(0,8)], [11,15,1,.75, -1,-1,1,.75]);
  update([],.02);
  assert.equal(mesh.visible,false);
});

test('the two sides of each bend share tangent inputs without joining across clipped ends', () => {
  const {mesh,update} = sailingCourses({value:0});
  update([ship(0,15),ship(5,11)],.03);
  const {adjacent} = mesh.geometry.attributes;
  // Three connected legs, a destination beacon, then one isolated leg.
  assert.deepEqual([...adjacent.array.slice(0,12)], [0,0,3,10, 0,0,7,10, 3,4,7,10]);
  assert.deepEqual([...adjacent.array.slice(16,20)], [3,4,3,10]);
  update([ship(5,15)],.03);
  assert.deepEqual([...adjacent.array.slice(0,8)], [3,4,7,10, 3,4,7,10]);
});

test('simultaneous transfers share a batch and can finish independently', () => {
  const {mesh,update} = sailingCourses({value:0});
  update([ship(1,15,true)],.02);
  const others = Array.from({length:20},()=>ship(5,12));
  update([ship(1,15,true),...others],.02);
  assert.equal(mesh.geometry.instanceCount,4+2*others.length);
  const {stroke} = mesh.geometry.attributes;
  assert.equal(stroke.getZ(0),1);
  assert.equal(stroke.getZ(4),0);
  update(others,.02);
  assert.equal(mesh.geometry.instanceCount,2*others.length);
  assert.equal(stroke.getZ(0),0);
});
