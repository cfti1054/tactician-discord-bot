const IslandVoyage = (() => {
  'use strict';
  const {arrival,passage} = IslandNavigation;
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

  function sample({path,begin,duration,arrival},berth,now) {
    // A transfer starts with a brief chart preview while the ship turns.
    // Keep it inside the original travel time, before the next world poll.
    const preview = arrival ? 0 : .32;
    const elapsed = now-begin;
    const f = clamp((elapsed-preview)/(duration-preview));
    if (f>=1) return {x:berth[0],z:berth[1],angle:berth[2],opacity:1,wake:0,course:null};
    // An arriving vessel is already under way when it comes into view.
    // Ease down to zero speed and turn into its final mooring.
    const length = path.at(-1)[2];
    const distance = length*(arrival ? smooth(f)+.76*f*(1-f)**2 : smooth(f));
    // Use the course under the hull for the heading. Look a little further
    // ahead at speed so the bow leads the turn instead of snapping at a knot.
    const speed = length/(duration-preview)*(1-f)*(6*f+(arrival ? .76*(1-3*f) : 0));
    const [x,z]=point(path,distance);
    const [ax,az]=point(path,distance-.32);
    const [bx,bz]=point(path,distance+.32+Math.min(.8,speed*.065));
    const heading=Math.atan2(az-bz,bx-ax);
    let angle=heading;
    const mooring=smooth(clamp(1-(duration-elapsed)/.85));
    if (mooring>0) {
      // Choose the turn relative to the fixed approach. A curved approach
      // can cross +/- pi and otherwise reverse the turn at the last moment.
      const [px,pz]=point(path,length-.85);
      const approach=Math.atan2(pz-berth[1],berth[0]-px);
      angle+=(wrap(berth[2]-approach)-wrap(heading-approach))*mooring;
    }
    const opacity=arrival ? smooth(clamp(f/.82)) : 1;
    let course = null;
    if (!arrival && elapsed>0) {
      // Use the same curve as the hull with a gap in front of the bowsprit.
      const gap = Math.min(1.55,length*.25);
      const from = distance+gap;
      const to = elapsed>=preview ? length : gap+(length-gap)*smooth(elapsed/preview);
      if (from<to) course = {path,from,to,alpha:smooth(clamp((length-from)/1.25))};
    }
    const wake = opacity*Math.sqrt(clamp(speed/5));
    return {x,z,angle,opacity,course,wake};
  }

  return {plan,rechart,sample};
})();
