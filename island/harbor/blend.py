"""Build native, editable Blender meshes and quantize their evaluated loop triangles for the web."""
import bpy, sys, math, os, struct, time, json, gzip, functools
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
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
dirs=[Vector((math.cos(k*2.4),math.sin(k*2.4),.24+k*.125)).normalized() for k in range(14)]
LIT = {'#ffd782', '#fff4c3'}

def lamplight(points,polys,colors,radius):
    # Reserve 255 for panes and encode their local spill in the remaining alpha
    # range. A single nearest-point query at build time keeps night lighting cheap.
    lamps={vi for p,c in zip(polys,colors) if c in LIT for vi in p}
    if not lamps:
        return bytes(len(points))
    tree=KDTree(len(lamps))
    for vi in lamps:
        tree.insert(points[vi],vi)
    tree.balance()
    spill=bytearray(len(points))
    for i,p in enumerate(points):
        distance=tree.find(p)[2]
        if distance<radius:
            spill[i]=round(224*(1-distance/radius)**2)
    return spill

def convert(name,model):
    verts={};polys=[];colors=[]
    groups=[]
    for index,(points,color) in enumerate(model.polys):
        if index in model.groups:
            groups.append((len(polys),model.groups[index]))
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
    accent = world.SHIP_COLORS[int(name[4:])-1] if name.startswith('Ship') else None
    if not name.startswith(('Rotor','Falls')) and '--fast' not in sys.argv:
        tree=BVHTree.FromPolygons(list(verts),polys)
        bias,reach = (.008,.28) if accent else (.034,1.35)
        for idx,xyz in enumerate(verts):
            p=Vector(xyz)
            occl=0
            for d in dirs:
                hit=tree.ray_cast(p+d*bias,d,reach)[3]
                if hit!=None:occl+=1-hit/reach
            ao[idx]=1-.46*occl/len(dirs)
    mesh.calc_loop_triangles()
    layer=mesh.color_attributes.new(name='Color',type='BYTE_COLOR',domain='CORNER')
    data=bytearray();indices=[];cache={};points=list(verts)
    spill=lamplight(points,polys,colors,.32 if accent else 1.24)
    for poly in mesh.polygons:
        col=colors[poly.index]; base=rgb(col);em=255 if col in LIT else 0
        for l in poly.loop_indices:
            vi=mesh.loops[l].vertex_index
            key=(vi,col)
            # Keep the exact dye colour as the catalogue's repaint mask.
            a=1 if em or col==accent else ao[vi]
            layer.data[l].color_srgb=(*(v*a/255 for v in base),1)
            if key not in cache:
                x,z,y=points[vi]
                data.extend(struct.pack('<3h4B',round(x*1600),round(y*1600),round(-z*1600),*(round(v*a) for v in base),em or spill[vi]))
                cache[key]=len(cache)
    for tri in mesh.loop_triangles:
        col=colors[tri.polygon_index]
        for vi in tri.vertices:indices.append(cache[(vi,col)])
    if name=='Port' and '--web-only' not in sys.argv:
        # Web uses one indexed draw; keep local pivots and individual houses in Blender.
        group=bpy.data.collections.new('Port | village and headland')
        scene.collection.children.link(group)
        obj.name='Web merge'
        pivot_obj=bpy.data.objects.new('Port',None)
        group.objects.link(pivot_obj)
        for (start,label),end in zip(groups, [v[0] for v in groups[1:]]+[len(polys)]):
            faces=polys[start:end]
            if not faces:continue
            ids={}
            local=[tuple(ids.setdefault(i,len(ids)) for i in face) for face in faces]
            pts=[points[i] for i in ids]
            bounds=[(min(a),max(a)) for a in zip(*pts)]
            pivot=Vector((sum(bounds[0])*.5,sum(bounds[1])*.5,bounds[2][0]))
            part=bpy.data.meshes.new(label)
            part.from_pydata([Vector(v)-pivot for v in pts],[],local)
            part.update()
            tint=part.color_attributes.new(name='Color',type='BYTE_COLOR',domain='CORNER')
            first=mesh.polygons[start].loop_start
            for i,datum in enumerate(tint.data):
                datum.color_srgb=layer.data[first+i].color_srgb
            item=bpy.data.objects.new(label,part)
            item.parent=pivot_obj
            item.location=pivot
            group.objects.link(item)
        bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.meshes.remove(mesh)
        obj=None
    code = "I" if len(cache)>65535 else "H"
    print(name,len(cache),len(indices)//3,flush=True)
    return obj, struct.pack('<II',len(cache),len(indices))+data+struct.pack('<%d%s'%(len(indices),code),*indices)
t=time.time()
models=world.make()
print('built',round(time.time()-t,2),flush=True)
Path("shores.json").write_text(json.dumps([models[name].coast for name in ("Port","Cove0","Cove1","Cove2","Cove3")]))
raw=bytearray()
for name,model in models.items():
    obj,chunk=convert(name,model)
    raw.extend(chunk)
    if name=='Falls':
        obj.parent=bpy.data.objects.get('Port')
    if name.startswith('Cove'):
        i=int(name[-1]);obj.location=((1 if i%2 else -1)*19.25,(1 if i<2 else -1)*8.5,0)
    elif name.startswith('Ship'):
        i=int(name[4:])-1
        # Pairs on either side of the four outer harbours, outside camera 01.
        side = 1 if i%2 else -1
        x,y,angle = [(17,4.86,.47),(21.66,5.47,-.45),(16.21,-10.85,.78),
                     (21.6,-11.54,-.48),(18.5,-13.65,.21),(16,1.35,.2),
                     (21.4,.7,-.18),(17.3,-4.68,.27),(22.1,-4.99,-.24),
                     (19.8,12.62,.16)][i//2]
        obj.location=(side*x,y,.42 if i in (9,19) else 0)
        obj.rotation_euler.z=side*angle
    elif name=='Rotor':
        obj.parent=bpy.data.objects.get('Port')
        obj.location=(4.766,.326,4.6);obj.rotation_euler=(0,.52,-.11)
with open('port.bin.gz','wb') as output:output.write(gzip.compress(raw,compresslevel=7,mtime=0))
Path('parts.json').write_text(json.dumps(list(models)))
if '--web-only' in sys.argv:
    print('Finished web geometry',time.time()-t,flush=True)
    sys.exit(0)
from studio import setup
setup(scene)
bpy.ops.wm.save_as_mainfile(filepath=str(root/'Archipelago.blend'),compress=True)
print('seconds',time.time()-t,'web size',os.stat('port.bin.gz').st_size,flush=True)
