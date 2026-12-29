// Position a temporary label above the projected island, clear of the map controls.
function channelLabelBounds(x,y,w,h,width,height,reserved) {
  const clamp=(v,extent,limit)=>Math.max(extent/2+6,Math.min(limit-extent/2-6,v));
  x=clamp(x,w,width);
  y=clamp(y,h,height);
  const clear=(a,b)=>!reserved.some(r=>
    Math.abs(a-r.x)<(w+r.w)/2+6 && Math.abs(b-r.y)<(h+r.h)/2+6);
  let best={x,y,w,h};
  if(clear(x,y))return best;

  // Try the edges of nearby panels and their corners when controls are stacked.
  const xs=[x],ys=[y];
  for(const r of reserved){
    const dx=(w+r.w)/2+7,dy=(h+r.h)/2+7;
    xs.push(clamp(r.x-dx,w,width),clamp(r.x+dx,w,width));
    ys.push(clamp(r.y-dy,h,height),clamp(r.y+dy,h,height));
  }
  let distance=Infinity;
  for(const a of xs)for(const b of ys){
    const d=(a-x)**2+(b-y)**2;
    if(d<distance&&clear(a,b)){
      best={x:a,y:b,w,h};
      distance=d;
    }
  }
  return best;
}

const channelGraphemes=typeof Intl.Segmenter==='function'&&new Intl.Segmenter('ko');
function fitChannelName(ctx,name,limit) {
  if(ctx.measureText(name).width<=limit)return name;
  // Don't cut emoji sequences or separate combining marks from their letters.
  const letters=channelGraphemes
    ?Array.from(channelGraphemes.segment(name),g=>g.segment)
    :Array.from(name);
  let low=0,high=letters.length;
  while(low<high){
    const mid=Math.ceil((low+high)/2);
    if(ctx.measureText(letters.slice(0,mid).join('')+'…').width<=limit)low=mid;
    else high=mid-1;
  }
  return letters.slice(0,low).join('')+'…';
}

function drawChannelLabel(ctx,{x,y,width,height,reserved=[],name,count,progress}) {
  if(!(progress>0)||width<82||height<42)return null;
  ctx.save();
  const compact=width<525, h=compact?28:32;
  ctx.font='650 '+(compact?13:14)+'px "Pretendard","Malgun Gothic",sans-serif';
  const population=count+'명', counter=ctx.measureText(population).width;
  const budget=Math.min(width-12,compact?192:238)-counter-44;
  const text=budget>=ctx.measureText('…').width?fitChannelName(ctx,name,budget):'';
  const w=Math.min(width-12,counter+(text?44+ctx.measureText(text).width:34));
  const box=channelLabelBounds(x,y-h/2+5*(1-progress),w,h,width,height,reserved);
  const left=box.x-w/2,top=box.y-h/2;
  ctx.globalAlpha=progress;
  ctx.beginPath();
  ctx.roundRect(left,top,w,h,h/2);
  ctx.fillStyle='rgba(5,34,51,.91)';
  ctx.shadowColor='#041e3359';ctx.shadowOffsetY=3;ctx.shadowBlur=8;
  ctx.fill();
  ctx.shadowColor='transparent';
  ctx.strokeStyle='#cbf5ff55';ctx.lineWidth=1;ctx.stroke();

  ctx.beginPath();
  ctx.arc(left+13,box.y,3.2,0,Math.PI*2);
  ctx.fillStyle=count?'#8cf4d7':'#a6b7c4';ctx.fill();
  ctx.textBaseline='middle';
  ctx.textAlign='left';
  ctx.fillStyle='#fff9ed';
  if(text)ctx.fillText(text,left+23,box.y+.5);
  ctx.fillStyle='#8cf4d7';
  ctx.textAlign='right';
  ctx.fillText(population,left+w-11,box.y+.5,w-34);
  ctx.restore();
  return box;
}
