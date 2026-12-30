import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {runInNewContext} from 'node:vm';

const source = ['navigation','voyage'].map(name =>
  readFileSync(new URL('./static/'+name+'.js',import.meta.url),'utf8')).join('\n');
const {sitesFor,berth,plan,sample} = runInNewContext(source+'\n({...IslandNavigation,...IslandVoyage})');
const sites = sitesFor(4,false);
const indices = new Map([['a',1],['b',2],['c',3],['d',4]]);
const member = {room:1,slot:0,channel_id:'a'};
const dock = berth(sites[1],0);

function checkDocked(pose,[x,z,angle]) {
  assert.ok(Math.hypot(pose.x-x,pose.z-z)<1e-6);
  assert.ok(Math.cos(pose.angle-angle)>1-1e-6);
  assert.equal(pose.opacity,1);
  assert.ok(Math.abs(pose.wake)<1e-8);
  assert.equal(pose.course,null);
}

test('new and previously offline ships fade in while sailing from open water', () => {
  for (const old of [undefined,{room:-1,slot:-1,channel_id:null}]) {
    const trip = plan(sites,member,old,indices,null,7,false,false);
    assert.ok(trip.arrival && trip.begin===7 && trip.duration>0);
    const start = sample(trip,dock,trip.begin);
    assert.ok(Math.hypot(start.x-dock[0],start.z-dock[1])>4);
    assert.equal(start.opacity,0);
    assert.equal(start.wake,0);
    assert.equal(start.course,null);
    let previous = start;
    for (let i=1;i<=60;i++) {
      const pose = sample(trip,dock,trip.begin+trip.duration*i/60);
      assert.equal(pose.course,null);
      assert.ok([pose.x,pose.z,pose.angle,pose.wake].every(Number.isFinite));
      assert.ok(pose.opacity>=previous.opacity && pose.opacity<=1);
      if (i===24) {
        assert.ok(pose.opacity>0 && pose.opacity<1 && pose.wake>0);
        assert.ok(Math.hypot(pose.x-start.x,pose.z-start.z)>0.5);
        assert.ok(Math.hypot(pose.x-dock[0],pose.z-dock[1])>0.5);
      }
      previous = pose;
    }
    checkDocked(sample(trip,dock,trip.begin+trip.duration),dock);
  }
});

test('polls and berth changes preserve an arrival without replaying it once docked', () => {
  const trip = plan(sites,member,undefined,indices,null,7,false,false);
  const now = trip.begin+trip.duration*.4;
  const refreshed = plan(sites,{...member},member,indices,trip,now,false,false);
  assert.deepEqual(sample(refreshed,dock,now),sample(trip,dock,now));
  const other = {...member,slot:1};
  const moved = plan(sites,other,member,indices,refreshed,now,false,false);
  assert.equal(moved.begin,trip.begin);
  const target = berth(sites[1],other.slot);
  assert.equal(sample(moved,target,now).opacity,sample(trip,dock,now).opacity);
  checkDocked(sample(moved,target,moved.begin+moved.duration),target);
  const portrait = sitesFor(4,true);
  const resized = plan(portrait,other,other,indices,moved,now,false,false);
  const newDock = berth(portrait[1],other.slot);
  assert.equal(sample(resized,newDock,now).opacity,sample(trip,dock,now).opacity);
  checkDocked(sample(resized,newDock,resized.begin+resized.duration),newDock);
  assert.equal(plan(sites,other,other,indices,null,20,false,false),null);
});

test('initially moored ships and reduced motion skip arrivals and transfers', () => {
  assert.equal(plan(sites,member,undefined,indices,null,7,true,false),null);
  assert.equal(plan(sites,member,undefined,indices,null,7,false,true),null);
  assert.equal(plan(sites,member,{room:2,slot:0,channel_id:'b'},indices,null,7,false,true),null);
});

test('a channel transfer sails from the previous berth at full opacity', () => {
  const other = {...member,room:2,channel_id:'b'};
  const trip = plan(sites,other,member,indices,null,7,false,false);
  assert.ok(trip && !trip.arrival);
  const target = berth(sites[other.room],other.slot);
  const start = sample(trip,target,trip.begin);
  assert.ok(Math.hypot(start.x-dock[0],start.z-dock[1])<1e-6);
  for (const f of [0,.25,.5,.75,1]) {
    assert.equal(sample(trip,target,trip.begin+trip.duration*f).opacity,1);
  }
  checkDocked(sample(trip,target,trip.begin+trip.duration),target);
});

test('the course is traced before departure and retreats ahead of the bow around the island', () => {
  const other = {...member,room:2,channel_id:'b'};
  const trip = plan(sites,other,member,indices,null,7,false,false);
  const target = berth(sites[other.room],other.slot);
  const {path,begin,duration} = trip;
  const total = path.at(-1)[2];
  assert.ok(path.length>4, 'the passage includes a detour beyond the two pier approaches');

  const preview = sample(trip,target,begin+.16);
  assert.ok(Math.hypot(preview.x-dock[0],preview.z-dock[1])<1e-6);
  assert.equal(preview.course.path,path);
  assert.ok(preview.course.from>=0 && preview.course.from<preview.course.to);
  assert.ok(preview.course.to<total && preview.course.alpha>0 && preview.course.alpha<=1);

  let previous = preview.course.from;
  for (const elapsed of [.32,duration*.25,duration*.5,duration*.75]) {
    const {x,z,course} = sample(trip,target,begin+elapsed);
    assert.equal(course.path,path);
    assert.ok(Math.abs(course.to-total)<1e-6);
    assert.ok(course.alpha>0 && course.alpha<=1);
    // Locate the ship on the actual polyline independently of the animation easing.
    const distance = p => Math.hypot(x-p[0],z-p[1]);
    const leg = path.findIndex((p,i) => i>0 &&
      Math.abs(distance(path[i-1])+distance(p)-(p[2]-path[i-1][2]))<1e-6);
    assert.ok(leg>0);
    const travelled = path[leg][2]-distance(path[leg]);
    assert.ok(course.from>travelled && course.from<course.to);
    assert.ok(course.from>=previous);
    previous = course.from;
  }
  assert.equal(sample(trip,target,begin+duration).course,null);
});

test('the bow turns smoothly through a nearly opposite approach into the berth', () => {
  const layout=sitesFor(6,true);
  const from={room:6,slot:0,channel_id:'f'}, to={room:3,slot:1,channel_id:'c'};
  const trip=plan(layout,to,from,new Map([['f',6],['c',3]]),null,0,false,false);
  const target=berth(layout[3],1);
  let previous=sample(trip,target,0);
  assert.equal(sample(trip,target,.16).wake,0);
  for (let frame=1;frame<=Math.ceil(trip.duration*60);frame++) {
    const next=sample(trip,target,frame/60);
    assert.ok(Math.cos(next.angle-previous.angle)>Math.cos(Math.PI/18));
    previous=next;
  }
  checkDocked(previous,target);
});
