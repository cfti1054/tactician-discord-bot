(() => {
  'use strict';
  const { levels, ranks, makeMesh, ship, viewMatrix, add, dot } = IslandModels;
  const byId = id => document.getElementById(id);
  const dialog = document.querySelector('dialog');
  const detail = byId('detail');
  const colors = [
    ['주황', '#ff7444'], ['노랑', '#ffbb38'], ['민트', '#2fb7aa'],
    ['하늘', '#69c9ef'], ['보라', '#bd81ff'], ['분홍', '#ef80b3']
  ];
  const features = [
    '낮은 나무 선체에 노 두 개와 세 줄의 벤치를 얹었어요.',
    '돛대 하나에 삼각 돛 두 장을 펼쳐요.',
    '두 단으로 부푼 사각 돛과 창문이 달린 선실이 생겨요.',
    '돛대 두 개에 앞뒤로 깃발을 달았어요.',
    '세 번째 돛대와 뱃머리의 긴 활대가 더해져요.',
    '금빛 테두리를 두르고 양쪽에 대포를 네 문씩 실었어요.',
    '돛대마다 금빛 장식이 생기고 뒤쪽 돛이 금색으로 바뀌어요.',
    '선체 양옆에 빛나는 금빛 띠가 생겨요.',
    '바닷빛으로 빛나는 돛과 어두운 선체가 특징이에요. 유령선의 색상은 고정돼요.',
    '돛 대신 기낭을 달아 물 위로 떠올라요.'
  ];

  // All cards share a single depth buffer. Copy each finished frame to a 2D canvas.
  function createRenderer() {
    const surface = document.createElement('canvas');
    const gl = surface.getContext('webgl2', {antialias:true, alpha:true});
    if (!gl) return drawTriangles;
    const program = gl.createProgram();
    function attach(type, source) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, '#version 300 es\n' + source);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
      gl.deleteShader(shader);
    }
    attach(gl.VERTEX_SHADER, `
      layout(location=0) in vec3 point;
      layout(location=1) in vec3 normal;
      layout(location=2) in vec4 color;
      uniform mat4 camera;
      uniform vec3 eye;
      out vec3 shade;
      void main(){
        gl_Position = camera * vec4(point,1.);
        vec3 n = dot(normal,eye) < 0. ? -normal : normal;
        float light = .67 + .46 * max(0., dot(n,vec3(-.45,.79,.40)));
        shade = color.rgb * mix(light,.34 + .74 * light,color.w);
      }`);
    attach(gl.FRAGMENT_SHADER, `
      precision highp float;
      in vec3 shade;
      out vec4 result;
      void main(){result=vec4(shade,1.);}`);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return drawTriangles;
    gl.useProgram(program);
    gl.enable(gl.DEPTH_TEST);
    gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
    for (let i=0;i<3;i++) {
      gl.enableVertexAttribArray(i);
      gl.vertexAttribPointer(i,i===2?4:3,gl.FLOAT,false,40,i*12);
    }
    const camera = gl.getUniformLocation(program,'camera');
    const eye = gl.getUniformLocation(program,'eye');
    let uploaded;
    return (ctx, data, matrix, direction) => {
      const {width,height} = ctx.canvas;
      if (surface.width !== width || surface.height !== height) {
        surface.width = width;
        surface.height = height;
        gl.viewport(0,0,width,height);
      }
      if (uploaded !== data) {
        gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);
        uploaded = data;
      }
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.uniformMatrix4fv(camera,false,matrix);
      gl.uniform3fv(eye,direction);
      gl.drawArrays(gl.TRIANGLES,0,data.length/10);
      ctx.drawImage(surface,0,0);
    };
  }

  function drawTriangles(ctx, data, matrix, direction) {
    const triangles = [];
    const {width,height} = ctx.canvas;
    for (let i=0;i<data.length;i+=30) {
      let depth = 0;
      const points = [i,i+10,i+20].map(j => {
        const [x,y,z] = data.subarray(j,j+3);
        depth += dot(direction,[x,y,z]);
        const axis = k => matrix[k]*x+matrix[k+4]*y+matrix[k+8]*z+matrix[k+12];
        return [(1+axis(0))*width/2,(1-axis(1))*height/2];
      });
      const n = data.subarray(i+3,i+6);
      const key = dot(n,[-.45,.79,.40])*Math.sign(dot(n,direction));
      const light = .67+.46*Math.max(0,key);
      const brightness = data[i+9] ? .34+.74*light : light;
      const rgb = Array.from(data.subarray(i+6,i+9), v => Math.round(255*v*brightness));
      triangles.push({points, depth, color:'rgb('+rgb.join(',')+')'});
    }
    for (const {points,color} of triangles.sort((a,b)=>a.depth-b.depth)) {
      ctx.beginPath();
      ctx.moveTo(...points[0]);
      ctx.lineTo(...points[1]);
      ctx.lineTo(...points[2]);
      ctx.closePath();
      ctx.fillStyle = ctx.strokeStyle = color;
      ctx.fill();
      ctx.stroke();
    }
  }

  const render = createRenderer();
  const homeAngle = -.34;
  const homePitch = .35;
  let index = 0, angle = homeAngle, pitch = homePitch, meshes = [];
  function draw(canvas, level, azimuth, elevation) {
    const ctx = canvas.getContext('2d');
    const {sin,cos} = Math;
    const direction = [sin(azimuth)*cos(elevation),sin(elevation),cos(azimuth)*cos(elevation)];
    const center = [0,level===0 ? .2 : level===9 ? .92 : 1,0];
    const half = level===0 ? 1.38 : 1.57;
    const matrix = viewMatrix(add(center,direction),center,half*canvas.width/canvas.height,half,6);
    ctx.clearRect(0,0,canvas.width,canvas.height);
    render(ctx,meshes[level],matrix,direction);
  }
  function redraw() {
    draw(detail,index,angle,pitch);
  }
  const label = i => 'LV. '+String(i+1).padStart(2,'0');
  const requirement = i => i===0 ? '기본 지급' : levels[i].toLocaleString('ko-KR')+'시간';
  function show(i) {
    index = (i+levels.length)%levels.length;
    byId('rank').textContent = label(index);
    byId('ship-title').textContent = ranks[index];
    byId('requirement').textContent = requirement(index);
    byId('feature').textContent = features[index];
    if (!dialog.open) dialog.showModal();
    redraw();
  }
  const cards = ranks.map((name,i) => {
    const button = byId('card').content.firstElementChild.cloneNode(true);
    button.querySelector('.level').textContent = label(i);
    button.querySelector('strong').textContent = name;
    button.querySelector('.hours').textContent = requirement(i);
    button.onclick = () => show(i);
    byId('fleet').append(button);
    return button.querySelector('canvas');
  });
  for (const [name,color] of colors) {
    const button = document.createElement('button');
    button.style.setProperty('--paint', color);
    button.setAttribute('aria-label', name);
    button.onclick = () => {
      for (const other of byId('paint').querySelectorAll('button')) {
        other.setAttribute('aria-pressed', String(other===button));
      }
      meshes = levels.map(hours => makeMesh(()=>ship({hours,color})));
      cards.forEach((canvas,i)=>draw(canvas,i,homeAngle,i===0 ? .62 : homePitch));
    };
    byId('paint').append(button);
  }
  byId('paint').querySelector('button').click();
  byId('close').onclick = () => dialog.close();
  byId('prev').onclick = () => show(index-1);
  byId('next').onclick = () => show(index+1);
  byId('reset').onclick = () => {
    angle = homeAngle;
    pitch = homePitch;
    redraw();
  };
  function rotateBy(dx,dy) {
    angle -= dx;
    pitch = Math.min(1.45,Math.max(-.2,pitch+dy));
    redraw();
  }
  let drag;
  detail.onpointerdown = event => {
    if (!event.isPrimary) return;
    detail.setPointerCapture(event.pointerId);
    drag = event;
  };
  detail.onlostpointercapture = () => { drag = null; };
  detail.onpointermove = event => {
    if (drag?.pointerId !== event.pointerId) return;
    rotateBy((event.clientX-drag.clientX)*.014,(event.clientY-drag.clientY)*.012);
    drag = event;
  };
  dialog.onkeydown = event => {
    const delta = {ArrowLeft:[-.2,0],ArrowRight:[.2,0],ArrowUp:[0,.15],ArrowDown:[0,-.15]};
    if (!delta[event.key]) return;
    event.preventDefault();
    rotateBy(...delta[event.key]);
  };
})();
