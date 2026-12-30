import * as T from 'three';
import {loadModels} from './render.js';
import accents from './ship-colors.json';

export async function createShipPreview() {
  const models = await loadModels();
  const renderer = new T.WebGLRenderer({alpha:true, antialias:true});
  const camera = new T.OrthographicCamera(-2, 2, 2, -2, .1, 24);
  const scene = new T.Scene();
  const source = new T.Color();
  const accent = new T.Color();
  // Keep the map's shared vertex colours immutable. Preview tints only affect this material.
  const material = new T.ShaderMaterial({
    side: T.DoubleSide,
    uniforms: {source:{value:source}, accent:{value:accent}, eye:{value:camera.position}},
    vertexShader: `
      attribute vec4 pigment;
      uniform vec3 source, accent;
      varying vec3 coord, paint;
      varying float glow;
      void main() {
        coord = position;
        paint = distance(pigment.rgb, source) < .001 ? accent : pigment.rgb;
        glow = pigment.a;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
      }`,
    fragmentShader: `
      uniform vec3 eye;
      varying vec3 coord, paint;
      varying float glow;
      void main() {
        vec3 n = normalize(cross(dFdx(coord), dFdy(coord)));
        vec3 v = normalize(eye-coord);
        vec3 sun = normalize(vec3(-.57,1.,.63));
        float diffuse = max(0.,dot(n,sun));
        float rim = pow(1.-clamp(dot(n,v),0.,1.),3.);
        float brass = smoothstep(.57,.90,paint.r)*smoothstep(.17,.42,paint.g-paint.b);
        float shine = pow(max(dot(n,normalize(v+sun)),0.),24.);
        vec3 ambient = mix(vec3(.40,.52,.67),vec3(.78,.87,1.),n.y*.5+.5);
        vec3 light = ambient+vec3(.64,.54,.38)*diffuse;
        vec3 col = paint*light+vec3(.16,.29,.36)*rim;
        col += vec3(1.,.85,.60)*shine*(.08+.55*brass);
        col += vec3(.32,.16,.04)*glow*glow;
        col = mix(col,vec3(1.,.86,.55),step(.96,glow)*.82);
        gl_FragColor = vec4(col/(1.+max(col-.83,vec3(0.))*.60),1.);
      }`,
  });
  const ship = new T.Mesh(models.Ship1, material);
  scene.add(ship);

  // Render every level on one WebGL surface. Frame the cards by their
  // projected silhouette and keep the detail view stable during rotation.
  return (canvas, index, yaw, pitch, color) => {
    const geometry = ship.geometry = models['Ship' + (index + 1)];
    if (!geometry.boundingSphere) geometry.computeBoundingSphere();
    const {radius, center} = geometry.boundingSphere;
    const {width, height} = canvas;
    camera.position.setFromSphericalCoords(10, Math.PI/2 - pitch, yaw).add(center);
    camera.lookAt(center);
    const aspect = width/height;
    let frame = radius*1.035, x = 0, y = 0;
    if (canvas.id !== 'detail') {
      camera.updateMatrixWorld();
      const view = camera.matrixWorldInverse.elements;
      const pos = geometry.attributes.position.array;
      let left=Infinity, right=-Infinity, bottom=Infinity, top=-Infinity;
      for (let i=0; i<pos.length; i+=3) {
        const u=pos[i]*view[0]+pos[i+1]*view[4]+pos[i+2]*view[8]+view[12];
        const v=pos[i]*view[1]+pos[i+1]*view[5]+pos[i+2]*view[9]+view[13];
        left=Math.min(left,u); right=Math.max(right,u);
        bottom=Math.min(bottom,v); top=Math.max(top,v);
      }
      frame=Math.max((right-left)/aspect,top-bottom)*.592;
      x=(left+right)*.5; y=(top+bottom)*.5;
    }
    camera.top=y+frame; camera.bottom=y-frame;
    camera.right=x+frame*aspect; camera.left=x-frame*aspect;
    camera.updateProjectionMatrix();
    // The shader and pigment attribute both use display-space RGB.
    source.setHex(parseInt(accents[index].slice(1),16), T.LinearSRGBColorSpace);
    if (color) accent.setHex(parseInt(color.slice(1), 16), T.LinearSRGBColorSpace);
    else accent.copy(source);
    if (renderer.domElement.width !== width || renderer.domElement.height !== height) {
      renderer.setSize(width, height, false);
    }
    renderer.render(scene, camera);
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, width, height);
    ctx.drawImage(renderer.domElement, 0, 0);
  };
}
