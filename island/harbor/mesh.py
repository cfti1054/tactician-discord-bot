import math, random
from math import sin,cos,tau,pi,sqrt
from mathutils import Vector
from mathutils.geometry import tessellate_polygon
import bmesh

def tone(c,v):
    return '#'+''.join('%02x'%min(255,max(0,round(int(c[i:i+2],16)*v))) for i in (1,3,5))
def make_ico(sub):
    bm=bmesh.new()
    bmesh.ops.create_icosphere(bm,subdivisions=sub,radius=1.0)
    shape=[[tuple(v.co) for v in f.verts] for f in bm.faces]
    bm.free()
    return shape

class Mesh:
    ico={}
    def __init__(self):
        self.polys=[]
        self.groups={0:'Terrain'}
    def section(self,name):
        self.groups[len(self.polys)]=name
    def face(self,pts,c):
        self.polys.append((list(pts),c))
    def merge(self,model,p,s=1,a=0):
        x,y,z=p; C=cos(a)*s; S=sin(a)*s
        for poly,c in model.polys:
            self.face([(x+X*C-Z*S,y+Y*s,z+Z*C+X*S) for X,Y,Z in poly],c)
    def join(self,A,B,c):
        n=len(A)
        for i in range(n):
            self.face([A[i-1],A[i],B[i],B[i-1]],c)
    def box(self,p,size,c,yaw=0):
        x,y,z=p; w,h,d=[v*.5 for v in size]; C=cos(yaw); S=sin(yaw)
        A,B=[[(x+X*C-Z*S,y+Y,z+Z*C+X*S) for X,Z in [(-w,-d),(w,-d),(w,d),(-w,d)]] for Y in (-h,h)]
        self.face(A,c);self.face(B[::-1],c);self.join(A,B,c)
    def rod(self,a,b,r,c,n=6,r2=None):
        a,b=Vector(a),Vector(b)
        if (a-b).length<1e-6:return
        T=(b-a).normalized()
        u=T.orthogonal().normalized()
        v=T.cross(u)
        dirs=[u*cos(i*tau/n)+v*sin(i*tau/n) for i in range(n)]
        A=[tuple(a+q*r) for q in dirs]
        self.face(A[::-1],c)
        if r2==0:
            for i in range(n):self.face([A[i-1],A[i],tuple(b)],c)
        else:
            B=[tuple(b+q*(r if r2 is None else r2)) for q in dirs]
            self.join(A,B,c); self.face(B,c)
    def cyl(self,p,r,h,c,n=10,r2=None):
        self.rod(p,(p[0],p[1]+h,p[2]),r,c,n,r2)
    def ball(self,p,size,c,sub=1):
        if sub not in self.ico:self.ico[sub]=make_ico(sub)
        x,y,z=p
        if isinstance(size,(float,int)):size=(size,)*3
        w,h,d=size
        for poly in self.ico[sub]:
            self.face([(x+a*w,y+b*h,z+t*d) for a,b,t in poly],c)
    def torus(self,p,r,w,c,n=16):
        x,y,z=p
        prev=None
        for i in range(n+1):
            a=i*tau/n
            ring=[(x+cos(a)*(r+w*cos(j*tau/5)),y+w*sin(j*tau/5),z+sin(a)*(r+w*cos(j*tau/5))) for j in range(5)]
            if prev:self.join(prev,ring,c)
            prev=ring

