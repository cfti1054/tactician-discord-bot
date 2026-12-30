"""Lighting, physical materials and render cameras for the editable Blender scene."""
import json
from math import radians
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from ocean import shoreline


def node(mat, kind, x, y, **settings):
    n = mat.node_tree.nodes.new('ShaderNode' + kind)
    n.location = x, y
    for key, value in settings.items():
        setattr(n, key, value)
    return n


def noise(mat, coords, pos, scale, detail, stretch=None):
    x, y = pos
    link = mat.node_tree.links.new
    if stretch:
        axes = node(mat, 'VectorMath', x-185, y, operation='MULTIPLY')
        axes.inputs[1].default_value = stretch
        link(coords, axes.inputs[0])
        coords = axes.outputs[0]
    n = node(mat, 'TexNoise', x, y, noise_dimensions='3D')
    n.inputs['Scale'].default_value = scale
    n.inputs['Detail'].default_value = detail
    link(coords, n.inputs['Vector'])
    return n.outputs['Fac']


def palette(mat, source, pos, stops):
    n = node(mat, 'ValToRGB', *pos)
    ramp = n.color_ramp
    ramp.interpolation = 'EASE'
    ramp.elements.remove(ramp.elements[-1])
    for i, (value, rgb) in enumerate(stops):
        elem = ramp.elements.new(value) if i else ramp.elements[0]
        elem.position = value
        elem.color = (*rgb, 1)
    mat.node_tree.links.new(source, n.inputs[0])
    return n.outputs[0]


def surface(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    pos = node(mat, 'NewGeometry', -1400, 60).outputs['Position']
    return mat, bsdf, pos


def relief(mat, bsdf, source, amount, distance):
    bump = node(mat, 'Bump', -206, -232)
    bump.inputs['Strength'].default_value = amount
    bump.inputs['Distance'].default_value = distance
    mat.node_tree.links.new(source, bump.inputs['Height'])
    mat.node_tree.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])


def pigments(falls=False):
    mat, bsdf, p = surface('Cascade · whitewater' if falls else 'Harbour · mineral pigments')
    link = mat.node_tree.links.new
    colour = node(mat, 'VertexColor', -575, 425, layer_name='Color')
    if falls:
        field = noise(mat, p, (-986, 68), 1.0, 2.6, (23, .88, 1.15))
        stops = [(.27, (.28, .52, .57)), (.58, (.86, 1.04, 1.13)), (.68, (2.65, 1.45, 1.33))]
        bsdf.inputs['IOR'].default_value = 1.333
        bsdf.inputs['Roughness'].default_value = .24
        relief(mat, bsdf, field, .28, .018)
    else:
        field = noise(mat, p, (-976, 144), 4.3, 5.2)
        stops = [(.24, (.58, .51, .47)), (.53, (1.07, 1.03, .975)), (.76, (1.36, 1.31, 1.26))]
        grain = noise(mat, p, (-969, -308), 48, 2.1)
        rough = node(mat, 'MapRange', -478, -171)
        rough.inputs['To Min'].default_value = .44
        rough.inputs['To Max'].default_value = .91
        link(grain, rough.inputs[0])
        link(rough.outputs[0], bsdf.inputs['Roughness'])
        relief(mat, bsdf, grain, .33, .004)
    tone = palette(mat, field, (-718, 98), stops)
    mix = node(mat, 'MixRGB', -312, 222, blend_type='MULTIPLY')
    mix.inputs[0].default_value = 1
    link(colour.outputs[0], mix.inputs[1])
    link(tone, mix.inputs[2])
    link(mix.outputs[0], bsdf.inputs['Base Color'])
    return mat


def coast_image(scene):
    # Reuse the export's coastline polygons. Blender's north axis reverses the
    # web map's Z coordinate. The scalar field is packed inside the .blend.
    coasts = json.loads(Path(__file__).with_name('shores.json').read_text())
    size = 1024
    field = np.full((size, size), 255, dtype=np.uint8)
    for i, polygon in enumerate(coasts):
        obj = scene.objects['Cove' + str(i-1)] if i else scene.objects['Port']
        n = 288 if i else 576
        x = (size-n)//2 + round(obj.location.x*16)
        y = (size-n)//2 + round(obj.location.y*16)
        target = field[y:y+n, x:x+n]
        np.minimum(target, shoreline(polygon, n)[::-1], out=target)
    image = bpy.data.images.new('Foam · coast distance', width=size, height=size, is_data=True)
    rgba = np.ones((size, size, 4), dtype=np.float32)
    rgba[:, :, :3] = field[:, :, None] / 255
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    image.pack()
    return image


def sea(scene):
    mat, bsdf, pos = surface('Lagoon · foam, shoals and wind ripples')
    link = mat.node_tree.links.new
    uv = node(mat, 'VectorMath', -1195, 475, operation='MULTIPLY_ADD')
    uv.inputs[1].default_value = (1/64, 1/64, 0)
    uv.inputs[2].default_value = (.5, .5, 0)
    link(pos, uv.inputs[0])
    chart = node(mat, 'TexImage', -997, 536, image=coast_image(scene), extension='EXTEND')
    link(uv.outputs[0], chart.inputs[0])
    swell = noise(mat, pos, (-985, 119), 1.78, 3.5, (1, 1.97, 1))
    disturb = node(mat, 'Math', -668, 274, operation='MULTIPLY_ADD')
    link(swell, disturb.inputs[0])
    disturb.inputs[1].default_value = .103
    link(chart.outputs[0], disturb.inputs[2])
    col = palette(mat, disturb.outputs[0], (-440, 290), [
        (.074, (.083, .49, .43)), (.159, (.86, .98, 1.0)),
        (.176, (.135, .76, .68)), (.20, (.039, .61, .57)),
        (.209, (.19, .70, .66)), (.226, (.042, .557, .532)),
        (.321, (.008, .324, .41)), (.458, (.003, .141, .245)),
        (.592, (.003, .073, .159)),
    ])
    link(col, bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = .145
    bsdf.inputs['IOR'].default_value = 1.333
    bsdf.inputs['Metallic'].default_value = .11
    ripples = noise(mat, pos, (-828, -269), 4.55, 2.8, (.86, 2.2, 1))
    relief(mat, bsdf, ripples, .49, .036)
    bpy.ops.mesh.primitive_plane_add(size=250, location=(0,0,-.012))
    plane = bpy.context.object
    plane.name = 'Sea · tidal shallows'
    plane.data.materials.append(mat)
    plane.hide_select = True


def setup(scene):
    land, falls = pigments(), pigments(True)
    for obj in scene.objects:
        if obj.type == 'MESH':
            obj.data.materials.clear()
            obj.data.materials.append(falls if obj.name == 'Falls' else land)
    sea(scene)
    scene.world = bpy.data.worlds.new('Horizon · skylight')
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes.get('Background')
    sky.inputs['Color'].default_value = (.50, .72, 1.0, 1)
    sky.inputs['Strength'].default_value = .57

    def rig(label, data, eye, target):
        obj = bpy.data.objects.new(label, data)
        scene.collection.objects.link(obj)
        obj.location = eye
        obj.rotation_euler = (Vector(target)-Vector(eye)).to_track_quat('-Z','Y').to_euler()
        return obj

    sun = bpy.data.lights.new('Low sun', 'SUN')
    sun.energy, sun.angle, sun.color = 3.75, radians(7), (1.0, .801, .608)
    rig('Sun · late afternoon', sun, (-16, -8, 19), (0, 0, 0))
    for name, eye, energy, size, tint in [
        ('Sky · front fill', (7,-12,14), 1150, 13, (.76,.87,1.0)),
        ('Sky · sun glitter', (4,18,13), 3200, 8, (1.0,.90,.73)),
    ]:
        area = bpy.data.lights.new(name, 'AREA')
        area.shape, area.size = 'DISK', size
        area.energy, area.color = energy, tint
        rig(name,area,eye,(0, 0, 1))

    def camera(name, eye, target, width):
        data = bpy.data.cameras.new(name)
        data.type, data.ortho_scale = 'ORTHO', width
        data.passepartout_alpha = 1
        return rig(name, data, eye, target)

    camera('02 · Archipelago and fleet', (0,-53,42), (0,0,1.25), 52)
    scene.camera = camera('01 · Port of lights', (2.7,-36,27), (0,0,3.4), 25.8)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 10
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 1920, 1280
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = .32
    for area in bpy.context.screen.areas if bpy.context.screen else ():
        if area.type == 'VIEW_3D':
            view = area.spaces.active
            view.overlay.show_overlays = False
            view.region_3d.view_perspective = 'CAMERA'
            view.shading.type = 'MATERIAL'
            view.shading.use_scene_world = True
            view.shading.use_scene_lights = True
