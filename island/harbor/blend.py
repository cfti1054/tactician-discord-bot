"""Build native, editable Blender meshes and quantize their evaluated loop triangles for the web."""
import bpy, sys, math, os, struct, time, json, gzip, functools
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
os.chdir(root)
import world
print('Blender',bpy.app.version_string,flush=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.view_settings.view_transform='Standard'
bpy.context.preferences.filepaths.save_version=0
mat=bpy.data.materials.new('Island pigments')
mat.use_nodes=True
nodes=mat.node_tree.nodes
attr=nodes.new('ShaderNodeVertexColor')
attr.layer_name='Color';attr.location=(-440,220)
bsdf=nodes.get('Principled BSDF')
mat.node_tree.links.new(attr.outputs['Color'],bsdf.inputs['Base Color'])
bsdf.inputs['Roughness'].default_value=.89
@functools.lru_cache(None)
def rgb(hexcolor):
    return tuple(bytes.fromhex(hexcolor[1:]))
dirs=[Vector((math.cos(k*2.4),math.sin(k*2.4),.32+k*.18)).normalized() for k in range(9)]
def convert(name,model):
    verts={};polys=[];colors=[]
    for points,color in model.polys:
        indices=tuple(dict.fromkeys(verts.setdefault((x,-z,y),len(verts)) for x,y,z in points))
        if len(indices)<3:continue
        polys.append(indices);colors.append(color)
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(list(verts),[],polys)
    mesh.update()
    mesh.materials.append(mat)
    obj=bpy.data.objects.new(name,mesh);scene.collection.objects.link(obj)
    # Blender's BVH samples nearby geometry once to bake low-frequency contact shadows.
    ao=[1.]*len(verts)
    if not name.startswith(('Ship','Rotor','Falls')) and '--fast' not in sys.argv:
        tree=BVHTree.FromPolygons(list(verts),polys)
        for idx,xyz in enumerate(verts):
            p=Vector(xyz)
            occl=0
            for d in dirs:
                hit=tree.ray_cast(p+d*.034,d,1.35)[3]
                if hit!=None:occl+=1-hit/1.35
            ao[idx]=1-.33*occl/len(dirs)
    mesh.calc_loop_triangles()
    layer=mesh.color_attributes.new(name='Color',type='BYTE_COLOR',domain='CORNER')
    data=bytearray();indices=[];cache={};points=list(verts)
    for poly in mesh.polygons:
        col=colors[poly.index]; base=rgb(col);em=255 if col in ('#ffd782','#fff4c3') else 0
        for l in poly.loop_indices:
            vi=mesh.loops[l].vertex_index
            key=(vi,col)
            a=1 if em else ao[vi]
            layer.data[l].color_srgb=(*(v*a/255 for v in base),1)
            if key not in cache:
                x,z,y=points[vi]
                data.extend(struct.pack('<3h4B',round(x*1600),round(y*1600),round(-z*1600),*(round(v*a) for v in base),em))
                cache[key]=len(cache)
    for tri in mesh.loop_triangles:
        col=colors[tri.polygon_index]
        for vi in tri.vertices:indices.append(cache[(vi,col)])
    assert len(cache)<65536
    print(name,len(cache),len(indices)//3,flush=True)
    return obj, struct.pack('<II',len(cache),len(indices))+data+struct.pack('<%dH'%len(indices),*indices)
t=time.time()
models=world.make()
print('built',round(time.time()-t,2),flush=True)
Path("shores.json").write_text(json.dumps([models[name].coast for name in ("Port","Cove0","Cove1","Cove2","Cove3")]))
raw=bytearray()
for name,model in models.items():
    obj,chunk=convert(name,model)
    raw.extend(chunk)
    if name.startswith('Cove'):
        i=int(name[-1]);obj.location=((1 if i%2 else -1)*14,(1 if i<2 else -1)*8.5,0)
    elif name.startswith('Ship'):
        i=int(name[4:])-1;obj.location=(-10.8+5.4*(i%5),-14-5*(i//5),.32 if i==9 else 0)
    elif name=='Rotor':
        obj.location=(4.766,.326,4.6);obj.rotation_euler=(0,.52,-.11)
with open('port.bin.gz','wb') as output:output.write(gzip.compress(raw,compresslevel=8))
Path('parts.json').write_text(json.dumps(list(models)))
bpy.ops.object.light_add(type='SUN', location=(2,4,14))
sun=bpy.context.object
sun.rotation_euler=(math.radians(25),math.radians(-32),math.radians(-15))
sun.data.energy=2.2
scene.world=bpy.data.worlds.new('Haze');scene.world.color=(.42,.55,.69)
bpy.ops.object.camera_add(location=(0,-40,32),rotation=(math.radians(52),0,0))
scene.camera=bpy.context.object;scene.camera.data.type='ORTHO';scene.camera.data.ortho_scale=44
scene.render.resolution_x=1920;scene.render.resolution_y=1200
bpy.ops.wm.save_as_mainfile(filepath=str(root/'Archipelago.blend'),compress=True)
print('seconds',time.time()-t,'web size',os.stat('port.bin.gz').st_size,flush=True)

