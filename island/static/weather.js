// Open-Meteo current conditions for Seoul. Rates describe the most recent
// interval, while snow_depth is the standing snowpack in metres.
const IslandWeather = (() => {
  const clamp = n => Math.max(0, Math.min(1, n));
  function conditions(data) {
    if (!data) return {label:'정보 없음', snow:0, cover:0, rain:0, waves:0, cloud:0};
    const {code, snowfall=0, snow_depth=0, rain=0, showers=0, wind_speed_10m=0} = data;
    const storm = code >= 95;
    const shower = (code >= 80 && code <= 82) || showers > 0;
    const snowy = (code >= 71 && code <= 77) || code === 85 || code === 86 || snowfall > 0;
    const wet = storm || shower || (code >= 51 && code <= 67) || rain > 0;
    const heavy = [55,57,65,67,75,82,86].includes(code);
    const snow = snowy ? clamp(Math.max(heavy ? .95 : .56, snowfall*2)) : 0;
    const drops = wet ? clamp(Math.max(storm || heavy ? 1 : shower ? .78 : code < 60 ? .3 : .55,
                                        (rain+showers)*.65)) : 0;
    const waves = clamp(Math.max(storm ? 1 : shower ? .86 : drops*.73, (wind_speed_10m-12)/38));
    const cloud = wet || snowy ? .7+.3*Math.max(snow,drops) : code >= 3 ? .62 : code === 2 ? .3 : 0;
    const label = snowy ? (wet ? '진눈깨비' : '눈') : storm ? '뇌우' : shower ? '소나기' :
      wet ? '비' : code >= 45 ? '안개' : code === 3 ? '흐림' : code === 2 ? '구름 많음' : '맑음';
    return {label, snow, rain:drops, waves, cloud, cover:clamp(Math.max(snow*.85, Math.sqrt(snow_depth/.045)))};
  }

  // Stable, independent origins and fall speeds avoid repeating rows of rain.
  let seed=9427;
  function random() {
    seed=(Math.imul(seed,1664525)+1013904223)>>>0;
    return seed/4294967296;
  }
  const particles=Array.from({length:3*540},()=>({
    x:random(), y:random(), speed:.74+.5*random(), phase:random()*Math.PI*2
  }));
  function precipitation(ctx, w, h, t, weather, low) {
    if (!weather.snow && !weather.rain) return;
    const density = Math.min(1100, w*h/1350)*(low ? .46 : 1);
    ctx.save();
    for (let layer=0; layer<3; layer++) {
      const speed = .7+layer*.32;
      const offset = layer*540;
      ctx.beginPath();
      for (let i=0; i<density*weather.snow*.38; i++) {
        const flake = particles[i+offset];
        const y = (flake.y*(h+12)+t*speed*52*flake.speed)%(h+12)-6;
        const x = (flake.x*(w+64)+t*speed*14+25*Math.sin(t*1.1+flake.phase))%(w+64)-32;
        const r = speed*(1+flake.phase*.13);
        ctx.moveTo(x+r,y);
        ctx.arc(x,y,r,0,Math.PI*2);
      }
      ctx.fillStyle = 'rgba(244,251,255,'+(.48+layer*.2)+')';
      ctx.fill();
      ctx.beginPath();
      for (let i=0; i<density*weather.rain*.48; i++) {
        const drop = particles[i+offset];
        const y = (drop.y*(h+36)+t*speed*590*drop.speed)%(h+36)-18;
        const x = (drop.x*(w+24)+y*.24)%(w+24)-12;
        ctx.moveTo(x,y);
        ctx.lineTo(x+speed*2.4,y+speed*10);
      }
      ctx.lineWidth = speed;
      ctx.strokeStyle = 'rgba(195,227,252,'+(.18+layer*.08)+')';
      ctx.stroke();
    }
    ctx.restore();
  }
  return {conditions, precipitation};
})();
