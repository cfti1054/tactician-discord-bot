const IslandVoyage = (() => {
  'use strict';
  const {arrival,departure,passage,harbourObstacles,clearLeg} = IslandNavigation;
  const clamp = f => Math.max(0,Math.min(1,f));
  const smooth = f => f*f*(3-2*f);
  const wrap = angle => Math.atan2(Math.sin(angle),Math.cos(angle));

  // Interpolate by distance so tighter bends do not slow down the hull.
  function point(path,distance) {
    let lo=0, hi=path.length-1;
    while (hi-lo>1) {
      const mid=(lo+hi)>>1;
      if (path[mid][2]<distance) lo=mid;
      else hi=mid;
    }
    const a=path[lo], b=path[hi], u=clamp((distance-a[2])/(b[2]-a[2]));
    return [a[0]+(b[0]-a[0])*u,a[1]+(b[1]-a[1])*u];
  }

  // A new layout can move a pier while a ship is still approaching. Keep
  // the clock (and hence opacity) when plotting the course to the new berth.
  function rechart(sites,user,trip) {
    if (trip?.departure) {
      const path=departure(sites,user.room,user.slot);
      return path ? {...trip,path,sites} : null;
    }
    if (!trip?.arrival) return null;
    const path = arrival(sites,user.room,user.slot);
    return path ? {...trip,path,sites} : null;
  }

  function plan(sites,user,old,indices,current,now,alreadyDocked,reduced) {
    if (reduced || alreadyDocked || user.room<1) return null;
    if (!old || old.room<1) {
      const path = arrival(sites,user.room,user.slot);
      if (!path) return null;
      return {arrival:true,sites,path,begin:now,duration:Math.min(4.7,3.35+path.at(-1)[2]*.09)};
    }
    if (old.channel_id===user.channel_id) {
      if (!current) return null;
      if (current.sites===sites && old.room===user.room && old.slot===user.slot) return current;
      return rechart(sites,user,current);
    }
    const from = indices.get(old.channel_id);
    if (!from || from===user.room) return null;
    const path = passage(sites,from,old.slot,user.room,user.slot);
    return path ? {arrival:false,sites,path,begin:now,duration:Math.min(4.8,Math.max(2,path.at(-1)[2]/6))} : null;
  }

  function leave(sites,user,now,reduced) {
    if (reduced || user.room<1) return null;
    const path=departure(sites,user.room,user.slot);
    return path ? {departure:true,sites,path,begin:now,duration:4.5} : null;
  }

  function previewTime(trip) {
    return trip.arrival ? 0 : trip.departure ? .48 : .32;
  }

  // Reverse the arrival easing on departure: accelerate from rest and
  // keep sailing through the fade, instead of slowing down at sea.
  function progress(trip,f) {
    if (trip.arrival) return smooth(f)+.76*f*(1-f)**2;
    if (trip.departure) return smooth(f)-.76*f*f*(1-f);
    return smooth(f);
  }

  function sample(trip,berth,now) {
    const {path,begin,duration,arrival,departure}=trip;
    // Compare timestamps directly so rounding cannot leave a wake at the exact arrival time.
    if (!departure && now>=begin+duration) return {x:berth[0],z:berth[1],angle:berth[2],opacity:1,wake:0,course:null};
    // A transfer starts with a brief chart preview while the ship turns.
    // Keep it inside the original travel time, before the next world poll.
    const preview = previewTime(trip);
    const elapsed = now-begin;
    const f = now>=begin+duration ? 1 : clamp((elapsed-preview)/(duration-preview));
    // An arriving vessel is already under way when it comes into view.
    // Ease down to zero speed and turn into its final mooring.
    const length = path.at(-1)[2];
    const distance = length*progress(trip,f);
    // Use the course under the hull for the heading. Look a little further
    // ahead at speed so the bow leads the turn instead of snapping at a knot.
    const ease = departure ? 1-f : f;
    const speed = length/(duration-preview)*(1-ease)*(6*ease+(arrival||departure ? .76*(1-3*ease) : 0));
    const [x,z]=point(path,distance);
    const [ax,az]=point(path,distance-.32);
    const [bx,bz]=point(path,distance+.32+Math.min(.8,speed*.065));
    const heading=Math.atan2(az-bz,bx-ax);
    let angle=heading;
    const mooring=smooth(clamp(1-(duration-elapsed)/.85));
    if (!departure && mooring>0) {
      // Choose the turn relative to the fixed approach. A curved approach
      // can cross +/- pi and otherwise reverse the turn at the last moment.
      const [px,pz]=point(path,length-.85);
      const approach=Math.atan2(pz-berth[1],berth[0]-px);
      angle+=(wrap(berth[2]-approach)-wrap(heading-approach))*mooring;
    }
    const opacity=departure ? smooth(clamp((1-f)/.78)) : arrival ? smooth(clamp(f/.82)) : 1;
    let course = null;
    if (!arrival && !departure && elapsed>0) {
      // Use the same curve as the hull with a gap in front of the bowsprit.
      const gap = Math.min(1.55,length*.25);
      const from = distance+gap;
      const to = elapsed>=preview ? length : gap+(length-gap)*smooth(elapsed/preview);
      if (from<to) course = {path,from,to,alpha:smooth(clamp((length-from)/1.25))};
    }
    const wake = opacity*Math.sqrt(clamp(speed/5));
    return {x,z,angle,opacity,course,wake};
  }

  // Find the closest point on the actual curved course, including long chords
  // between samples. Its normal gives the shortest direction out of the lane.
  function nearest(path,x,z) {
    let best=Infinity,along=0,nx=0,nz=0;
    for (let i=1;i<path.length;i++) {
      const [a,b,d]=path[i-1],[u,v,total]=path[i];
      const dx=u-a,dz=v-b,len=total-d;
      const k=clamp(((x-a)*dx+(z-b)*dz)/(len*len));
      const gap=(x-a-k*dx)**2+(z-b-k*dz)**2;
      if (gap>=best) continue;
      const side=(z-b)*dx-(x-a)*dz<0 ? -1 : 1;
      best=gap;along=d+k*len;nx=-side*dz/len;nz=side*dx/len;
    }
    return {gap:Math.sqrt(best),along,nx,nz};
  }

  // Invert the same easing as sample(). Only run this when a trip is plotted.
  function timeAt(trip,distance) {
    const fraction=clamp(distance/trip.path.at(-1)[2]);
    let lo=0,hi=1;
    for (let i=0;i<14;i++) {
      const mid=(lo+hi)/2;
      if (progress(trip,mid)<fraction) lo=mid; else hi=mid;
    }
    const preview=previewTime(trip);
    return trip.begin+preview+hi*(trip.duration-preview);
  }

  function planYields(sites,fleet,now) {
    const moving=[],moored=[];
    for (const ship of fleet.values()) {
      if (!ship.trip) moored.push(ship);
      else if (!ship.trip.arrival) moving.push(ship);
    }
    if (!moving.length) return;
    const land=harbourObstacles(sites);
    for (const ship of moored) {
      const [x,z]=ship.berth;
      const crossings=[];
      let clearBy=Infinity,release=0;
      for (const other of moving) {
        const trip=other.trip;
        const hit=nearest(trip.path,x,z);
        const radius=1.5*(ship.size+other.size)+.12;
        if (hit.gap>=radius) continue;
        const past=timeAt(trip,hit.along+radius);
        if (past<=now) continue;
        clearBy=Math.min(clearBy,timeAt(trip,hit.along-radius*.75));
        release=Math.max(release,past);
        crossings.push({...hit,radius,path:trip.path});
      }
      if (!crossings.length) continue;
      const obstacles=land.filter(([a,b,r])=>Math.abs(a-x)<r+4 && Math.abs(b-z)<r+4);
      for (const other of moored) {
        if (other===ship) continue;
        const [a,b]=other.berth;
        if (Math.abs(a-x)>7 || Math.abs(b-z)>7) continue;
        const r=1.28*(ship.size+other.size);
        obstacles.push([a,b,r,r]);
        if (other.yielding) obstacles.push([a+other.yielding.dx,b+other.yielding.dz,r,r]);
      }
      // Try both sides, then angle away from a neighbouring hull or the pier.
      // In a crowded anchorage choose the safest reachable point.
      let best=0,dx=0,dz=0;
      for (const hit of crossings) {
        const normal=Math.atan2(hit.nz,hit.nx);
        for (const turn of [0,.54,-.54,1,-1,Math.PI,Math.PI+.54,Math.PI-.54]) {
          const a=Math.cos(normal+turn),b=Math.sin(normal+turn);
          for (let step=.4;step<=3.21;step+=.4) {
            const u=x+a*step,v=z+b*step;
            if (!clearLeg(ship.berth,[u,v],obstacles)) break;
            let score=-step*.06;
            for (const route of crossings) {
              score+=Math.min(route.radius+.18,nearest(route.path,u,v).gap)-route.gap;
            }
            if (score>best) {best=score;dx=u-x;dz=v-z;}
          }
        }
      }
      if (!best) continue;
      const clear=Math.max(now+.38,clearBy);
      const begin=Math.max(now,clear-.95);
      const hold=Math.max(clear+.15,release);
      ship.yielding={dx,dz,begin,clear,hold,end:hold+1.12};
    }
  }

  function yieldPose({dx,dz,begin,clear,hold,end},now) {
    const returning=now>hold;
    const f=clamp(returning?(end-now)/(end-hold):(now-begin)/(clear-begin));
    const weight=smooth(f);
    const motion=f*(1-f)*4;
    return {x:dx*weight,z:dz*weight,yaw:.16*motion*(dx<0?-1:1)*(returning?-1:1),wake:.32*motion};
  }

  return {plan,rechart,leave,sample,planYields,yieldPose};
})();
