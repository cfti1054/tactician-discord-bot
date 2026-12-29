import * as T from 'three';
import {loadModels} from './render.js';

// Primary sail or hull pigments baked by world.py. The ghost ship has its own fixed palette.
const accents = [
  0xfaa640, 0xea5232, 0x10b9ae, 0xd94553, 0xe98b27,
  0xe4552a, 0x168fb3, 0xc12e41, null, 0xd44848,
];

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
    uniforms: {source:{value:source}, accent:{value:accent}},
    vertexShader: `
      attribute vec4 pigment;
      uniform vec3 source, accent;
      varying vec3 coord, paint;
      void main() {
        coord = position;
        paint = distance(pigment.rgb, source) < .001 ? accent : pigment.rgb;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
      }`,
    fragmentShader: `
      varying vec3 coord, paint;
      void main() {
        vec3 n = normalize(cross(dFdx(coord), dFdy(coord)));
        float diffuse = max(0., dot(n, normalize(vec3(-.54, 1., .39))));
        vec3 light = vec3(.62, .74, .84) * (.96 + .15*n.y)
                   + vec3(.64, .53, .38) * diffuse;
        gl_FragColor = vec4(paint*light, 1.);
      }`,
  });
  const ship = new T.Mesh(models.Ship1, material);
  scene.add(ship);

  // Render on demand into one WebGL surface, even with all ten cards displayed.
  return (canvas, index, yaw, pitch, color) => {
    const geometry = ship.geometry = models['Ship' + (index + 1)];
    if (!geometry.boundingSphere) geometry.computeBoundingSphere();
    const {radius, center} = geometry.boundingSphere;
    const {width, height} = canvas;
    const frame = radius * 1.06;
    camera.top = frame;
    camera.bottom = -frame;
    camera.right = frame * width / height;
    camera.left = -camera.right;
    camera.position.setFromSphericalCoords(10, Math.PI/2 - pitch, yaw).add(center);
    camera.lookAt(center);
    camera.updateProjectionMatrix();
    // The shader and pigment attribute both use display-space RGB.
    source.setHex(accents[index] ?? 0, T.LinearSRGBColorSpace);
    if (color && accents[index]) accent.setHex(parseInt(color.slice(1), 16), T.LinearSRGBColorSpace);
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
