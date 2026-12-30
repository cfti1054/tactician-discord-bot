import * as T from 'three'

// The reflected camera sees layer zero. Only the direct view renders the
// water itself, the ship contact shadows, and the transparent light halos.
export function waterReflection() {
  const view = new T.OrthographicCamera()
  const target = new T.WebGLRenderTarget(1, 1)
  view.zoom = .94 // overscan for samples displaced by ripples at screen edges
  const lastPose = new T.Matrix4(), lastProjection = new T.Matrix4()
  let lastTime = -Infinity, lastLow, lastMood

  function invalidate() {
    lastTime = -Infinity
  }

  function render(gfx, scene, camera, time, mood, low) {
    // Reuse the last image briefly when resting. A changed view must always
    // be redrawn, even if reduced motion keeps the animation clock frozen.
    if (lastLow === low && lastMood === mood && time-lastTime < (low ? .1 : .05)
        && lastPose.equals(camera.matrixWorld) && lastProjection.equals(camera.projectionMatrix)) return

    const {width,height} = gfx.domElement
    const scale = Math.min(1,(low ? 448 : 896)/Math.max(width,height))
    target.setSize(Math.max(1,Math.round(width*scale)),Math.max(1,Math.round(height*scale)))
    view.left = camera.left
    view.right = camera.right
    view.top = camera.top
    view.bottom = camera.bottom
    view.near = camera.near
    view.far = camera.far
    view.position.copy(camera.position)
    view.position.y *= -1
    // Reflect the pose across y=0. The sea shader reverses the texture's Y axis.
    const {x,y,z,w} = camera.quaternion
    view.quaternion.set(-x,y,-z,w)
    view.updateProjectionMatrix()
    gfx.setRenderTarget(target)
    gfx.render(scene, view)
    gfx.setRenderTarget(null)

    lastPose.copy(camera.matrixWorld)
    lastProjection.copy(camera.projectionMatrix)
    lastTime = time
    lastLow = low
    lastMood = mood
  }
  return {texture:target.texture, zoom:view.zoom, render, invalidate}
}
