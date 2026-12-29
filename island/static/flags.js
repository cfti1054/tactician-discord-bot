// The mast is anchored to the projected shore. Keep the lettering upright when orbiting.
function drawChannelFlag(ctx, {x,y,lift,width,height,reserved,name,count,color,progress,phase}) {
  ctx.save();
  const small = width < 525;
  const fontSize = small ? 13 : 15;
  ctx.font = '700 ' + fontSize + 'px system-ui,sans-serif';
  const h = (small ? 14 : 17) + 11 * progress;
  const folded = small ? 22 : 27;
  const edge = 7;
  x = Math.max(edge,Math.min(width-edge,x));
  const top = Math.max(edge,Math.min(height-38,y-lift));
  // Pick a side using the fully open size, so it won't flip halfway through unfolding.
  const available = dir => {
    let room = (dir > 0 ? width-x : x) - edge;
    for (const box of reserved) {
      if (box.y+box.h/2 < top-4 || box.y-box.h/2 > top+34) continue;
      const distance = (box.x-x)*dir - box.w/2;
      if (distance >= 0) room = Math.min(room,distance-5);
    }
    return room;
  };
  const right = available(1), left = available(-1);
  const dir = right >= (small ? 156 : 215) || right >= left ? 1 : -1;
  let text = '', w = folded;
  if (progress > 0) {
    const budget = Math.max(76,Math.min(small ? 156 : 215,Math.max(left,right))) - 28;
    const suffix = ' · ' + count + '명';
    text = name + suffix;
    if (ctx.measureText(text).width > budget) {
      const chars = Array.from(name);
      while (chars.length && ctx.measureText(chars.join('')+'…'+suffix).width > budget) chars.pop();
      text = chars.join('')+'…'+suffix;
    }
    w += (ctx.measureText(text).width+28-folded)*progress;
  }

  ctx.translate(x,top);
  ctx.scale(dir,1);
  ctx.lineCap='round';
  ctx.beginPath();ctx.moveTo(0,-2);ctx.lineTo(0,y-top);
  ctx.strokeStyle='#563722';ctx.lineWidth=3.6;ctx.stroke();
  ctx.strokeStyle='#e9b46a';ctx.lineWidth=1.6;ctx.stroke();
  ctx.beginPath();ctx.arc(0,-2,2.8,0,Math.PI*2);
  ctx.fillStyle='#ffdf8c';ctx.fill();

  // The leading edge stays pinned while the swallowtail ripples in the wind.
  const wave = Math.sin(phase)*(2.6-progress);
  const tip = Math.sin(phase-1.8)*(2.1-progress);
  ctx.beginPath();ctx.moveTo(1,0);
  ctx.bezierCurveTo(w*.4,-wave,w*.68,wave,w,tip);
  ctx.lineTo(w-6,h/2+tip);ctx.lineTo(w,h+tip);
  ctx.bezierCurveTo(w*.68,h+wave,w*.4,h-wave,1,h);
  ctx.closePath();
  ctx.shadowColor='#05223788';ctx.shadowOffsetY=2;ctx.shadowBlur=4;
  ctx.fillStyle=color;ctx.fill();
  ctx.shadowColor='transparent';
  ctx.strokeStyle='#ffe3a6';ctx.lineWidth=1.2;ctx.stroke();
  ctx.clip();
  ctx.fillStyle='#fff4d5';
  ctx.globalAlpha=progress;ctx.fillRect(7,-4,w,h+8);
  ctx.globalAlpha=1-progress;
  ctx.beginPath();ctx.moveTo(7,h/2);ctx.lineTo(10,h/2-4);
  ctx.lineTo(13,h/2);ctx.lineTo(10,h/2+4);ctx.fill();
  if (progress > .8) {
    ctx.globalAlpha=(progress-.8)*5;
    ctx.translate(w/2,h/2);ctx.scale(dir,1);
    ctx.fillStyle='#442e22';ctx.textAlign='center';ctx.textBaseline='middle';
    ctx.fillText(text,0,.5);
  }
  ctx.restore();
  return {x:x+dir*w/2,y:top+h/2,w,h};
}
