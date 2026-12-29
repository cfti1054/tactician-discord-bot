from coast import *
from village import house,lighthouse
from ships import ship
random.seed(78245)

def model(m,fn,loc,scale=1,a=0,*opts):
    obj=Mesh(); fn(obj,*opts);m.merge(obj,loc,scale,a)
def villa(m,x,y,z,s,a,style,c):
    model(m,house,(x,y,z),s,a,style,c)
def turret(m,x,y,z,r,h):
    m.cyl((x,y,z),r*1.055,h*.18,'#a99886',12)
    m.cyl((x,y+.16*h,z),r,h*.85,'#ffe0b6',12,r*.97)
    for j in (.36,.82,.9,.97):m.cyl((x,y+h*j,z),r*(1.02 if j<.9 else 1.12),.084,'#e3ae79',12)
    for i in range(7):
        a=i*tau/7
        X=x+sin(a)*r*.985;Z=z+cos(a)*r*.985
        m.box((X,y+h*.655,Z),(.252*r,.29*h,.051),'#3a5163',-a)
        m.box((X,y+h*.644,Z),(.126*r,.233*h,.058),'#ffd782',-a)
    for j in range(3):
        m.cyl((x,y+h+j*r*.675,z),r*(1.36-j*.426),r*.715,'#237182' if j==0 else '#278794',12,r*(.8-j*.36))
    m.cyl((x,y+h+2*r,z),.068,.89,wood,6,.028)
    m.ball((x,y+h+2*r+.125,z),(.113,)*3,brass)
    y+=h+2*r+.82
    m.face([(x,y,z),(x+.94,y+.036,z+.104),(x+.56,y-.139,z+.07),(x+.77,y-.338,z+.09),(x,y-.326,z)],'#f14329')

def keep(m):
    m.box((0,1.08,0),(2.84,2.16,1.66),'#f8d5ad')
    m.box((0,.56,.845),(.74,1.19,.135),dark)
    m.box((0,.56,.92),(.58,1.01,.08),'#2e6273')
    for i in range(7):
        m.box(((i-3)*.395,2.28,.71),(.24,.34,.26),'#ffe1ba')
    m.box((0,1.95,.76),(3,.17,.26),'#d99e70')
    turret(m,-.36,0,-.6,.88,3.76)
    turret(m,-1.37,0,.51,.56,2.23)
    turret(m,1.37,0,.45,.62,2.74)
def bridge(m,x,z,y,span):
    for i in range(17):
        t=i/16; X=x+(t-.5)*span; Y=y+.29*sin(pi*t)
        m.box((X,Y,z),(span/16+.004,.13,.87),'#cb6333')
        if i%4==0:
            for s in [-1,1]:
                m.cyl((X,Y-.18,z+s*.402),.056,.72,'#a73e24',6)
                m.ball((X,Y+.55,z+s*.402),(.073,)*3,brass)
        if i:
            for s in [-1,1]:
                m.rod((last[0],last[1]+.38,z+s*.402),(X,Y+.38,z+s*.402),.046,'#ce4724',5)
        last=(X,Y)
def stream(m,points):
    prev=None
    for z,y,x,r in points:
        row=[(x+t*r,y,z) for t in [-1,-.78,-.62,-.27,.19,.64,.73,1]]
        if prev:
            for i,c in enumerate(['#b7fffa','#65dedc','#3bbdd3','#47cee0','#35bad7','#a8faf4','#69dce1']):
                m.face([prev[i],row[i],row[i+1],prev[i+1]],c)
        prev=row
    for z,y,x,r in points:
        if 1.8 < y < 2.76 or .24 < y < 1.15:continue
        for s in [-1,1]:
            for i in range(3):rock(m,x+(r+.09)*s+u(-.06,.06),y-.125,z+u(-.25,.25),u(.12,.27))
def upland(m,x,y,z,s):
    n=8; a0=R();last=None
    for t,r,hue in [(0,1,'#726763'),(.48,.84,'#877c79'),(.82,.64,'#a39784'),(1,.38,'#879549'),(1.06,.26,'#97b557')]:
        ring=[]
        for j in range(n):
            a=tau*j/n+a0; q=u(.87,1.16)*s*r
            ring.append((x+q*cos(a)+t*.25,y+t*s*1.3+u(-.055,.055)*s,z+q*sin(a)))
        if last:
            for j in range(n):
                m.face([last[j-1],ring[j-1],ring[j]],tone(hue,u(.87,1.08)))
                m.face([last[j-1],ring[j],last[j]],tone(hue,u(.82,1.08)))
        last=ring
    m.face(last,'#94b549')
def main():
    m=Mesh()
    land(m,0,0,9.24,6.65,1.12,'#abce50',True)
    land(m,-.38,-2.48,6.96,3.85,2.64,'#8dc445',False,.93)
    land(m,-.86,-3.12,3.21,2.49,4.05,'#94cb4e',False,2.55)
    model(m,keep,(-.96,4.05,-3.15),.78,-.24)
    # rocky forest ridges
    for x,y,z,s in [(-5.5,1.1,-4.14,2.34),(-4.21,2.14,-4.83,2.88),(-3.61,2.29,-5.2,2.1),(-7.1,1.1,-2.84,1.84),(3.4,2,-4.63,2.24),(2.75,2.3,-5.26,1.82),(5.1,1.29,-3.78,2.08),(6.54,1.03,-2.72,1.79)]:
        upland(m,x,y,z,s)
    for i in range(72):
        a=R()*tau;r=u(.62,.93); x=-.38+6.95*cos(a)*r;z=-2.48+3.85*sin(a)*r
        if z>-.36 and x>-.12 or abs(x)<2.86 and z>-3.5:continue
        pine(m,x,2.48,z,u(.94,2.37))
    for x,z,h in [(-3,-2.2,2.12),(-2.68,-1.9,1.42),(.94,-2,1.86),(1.56,-3.3,2.34),(.21,-4.4,1.27),(-2.14,-4.54,2.17)]:
        pine(m,x,3.96,z,h)
    for i in range(39):
        a=R()*tau; x=8.11*cos(a);z=5.37*sin(a)
        if z>2.63:continue
        if abs(x)>6.87 or z<-3.8:pine(m,x,.96,z,u(1,2.66))
    land(m,-5.71,2.45,2.14,1.93,1.86,'#9cca5b',False,1.02)
    model(m,lighthouse,(-5.69,1.86,2.56),.86,-.1)
    for i in range(11):
        a=i*.603
        bush(m,-5.71+1.52*cos(a),1.88,2.45+1.38*sin(a),u(.29,.56))
    for x,z,h in [(-7.24,.74,2.9),(-6.6,.6,2.48),(-4,.99,1.78),(7.51,1.64,2.24),(7.24,2.12,1.82),(-2.83,3.05,1.33)]:
        oak(m,x,1.1,z,h)
    model(m,mill,(4.86,2.63,-1.18),.84,.11)
    for i in range(12):
        a=i*.26+.11;bush(m,4.86+1.17*cos(a),2.62,-1.18+sin(a),u(.16,.34))
    red='#d95328';blue='#207e97';gold='#e69729'
    for x,y,z,s,a,k,c in [
        (-3.86,2.65,-1.49,.76,-.35,1,blue),(-2.34,2.66,-.66,.64,.13,2,red),
        (1.72,2.65,-1.87,.72,-.18,3,red),(3.06,2.64,-1.27,.59,.06,0,gold),
        (1.16,1.12,1.83,.87,-.11,1,red),(3.01,1.12,1.77,.84,-.12,3,blue),
        (4.72,1.12,1.4,.82,-.02,0,red),(6.15,1.12,.71,.75,.48,1,red),
        (5.59,1.12,3.12,.76,.27,2,gold), (3.88,1.12,3.89,.68,-.11,2,red),
        (-2.25,1.12,1.77,.73,-.2,0,'#c5492b'),(-3.82,1.12,4.35,.68,-.452,2,blue),
        (-1.86,1.12,4.95,.72,-.24,1,red)]:
        villa(m,x,y,z,s,a,k,c)
    path(m,[(-6,4.73),(-4.31,5.39),(-2.71,5.89),(-1.21,5.99)],.58,1.13)
    path(m,[(-4,3.41),(-2,3.32),(.73,3.19),(2.72,3.08),(2.13,4.72),(1.69,6.03)],.61,1.13)
    path(m,[(2.43,3.07),(4.21,2.77),(6.47,2.4)],.46,1.13)
    path(m,[(1.96,4.84),(4.7,4.66),(6.48,3.7)],.47,1.13)
    water=Mesh()
    stream(water,[(-1.52,4.1,-.65,.45),(-.32,4.12,-.63,.48),(-.06,2.75,-.51,.52),(1.73,2.77,-.48,.61),(2.07,1.21,-.53,.7),(3.31,1.197,-.51,.65),(4.9,1.21,-.26,.588),(6.57,1.23,.041,.61),(6.96,.39,.1,.678),(7.58,.365,.145,.7),(7.89,.064,.175,.73)])
    bridge(m,-.44,3.25,1.24,2.17)
    for j in range(14):
        x=1.51+j*.292;z=5.21-.20*j*.288
        m.box((x,.49,z),(.307,1.14,.342),pick(stone))
        m.box((x,1.068,z),(.327,.142,.392),'#d9c6a0')
    dock(m,1.81,5.06,3.36,.76,1.31)
    for i in range(4):m.box((1.81,1.06-i*.065,5.11+i*.16),(1.36,.104,.186),wood)
    dock(m,-2.55,5.84,1.92,.64,.86)
    fence(m,(2.58,5.067),(4.8,4.61),1.14,4)
    fence(m,(-6.78,4.34),(-5.31,4.91),1.15,3)
    for x,z in [(-1.52,4.01),(3.4,3.06),(6.41,3.03),(-3.46,2.86),(1.36,4.78),(-5.27,4.38),(5.96,2.07)]:
        spring(m,x,z,1.15,.34,9)
    for i in range(65):
        a=u(0,tau)
        x,z=8.11*cos(a),5.62*sin(a)
        if abs(x)<3.3 and z>0:continue
        if z>3.95 and x>0:continue
        bush(m,x,1.01,z,u(.26,.69))
    for x,z in [(-8.3,4.58),(-9.81,2.03),(8.18,4.62),(6.44,5.67),(-6.13,6.11),(9.42,-3.31),(-8.27,-5.01),(-3.68,7.13),(4.86,6.84)]:
        for i in range(5):rock(m,x+u(-.7,.7),-.053,z+u(-.61,.61),u(.11,.68))
    # Irregular cliff bands, treeline, tall grasses and flowers
    for xx,yy,zz,sz in [(-4.21,2.14,-4.83,2.88),(-5.5,1.1,-4.14,2.34),(3.4,2,-4.63,2.24),(5.1,1.29,-3.78,2.08),(-7,1.1,-2.84,1.84)]:
        for j in range(8):
            a=u(.21,3.01);s=u(.31,.84)
            x=xx+sz*cos(a)*(1-s*.53);z=zz+sz*sin(a)*(1-s*.51)
            y=yy+sz*s*1.23
            rock(m,x,y-.19,z,sz*u(.139,.215),'#908a77')
            if j%2:pine(m,x,y,z,u(.8,1.61))
            else:bush(m,x,y+.12,z,.4)
        pine(m,xx,yy+sz*1.29,zz,.99)
    for i in range(45):
        a=u(0,pi);r=u(.81,.93)
        x=-.38+6.95*cos(a)*r;z=-2.48+3.85*sin(a)*r
        if abs(x+.48)<1 or 4<x<5.6:continue
        bush(m,x,2.62,z,u(.13,.392))
    for x,z in [(-5,3.97),(2.32,3.72),(6.62,2.25),(-3.33,2.44),(4.82,4.18),(-1.66,3.73),(.81,4.2)]:
        bush(m,x,1.18,z,.328)
        spring(m,x,z,1.28,.42,13)
    for x,y,z in [(2.7,2.66,.54),(-1.92,2.66,.34),(.57,2.66,.33),(3.77,2.66,-.15),(.47,4.05,-1.95),(-1.78,4.05,-1.52)]:
        spring(m,x,z,y,.35,14)
    for x,y,z in [(-2.07,1.17,3.04),(2.91,1.17,4.88),(5.97,1.17,2.79),(-4.91,1.12,4.93),(2.43,1.12,5.35)]:
        m.cyl((x,y,z),.048,.78,slate,6)
        m.cyl((x,y+.78,z),.094,.24,'#ffd782',6,.125)
        m.cyl((x,y+1.02,z),.151,.15,slate,7,0)
    return m,water


def satellite(i):
    random.seed(48+i)
    m=Mesh()
    land(m,0,0,2.52,2.17,.74,['#9fcb57','#92bd50','#aaca60','#deeff5'][i],True)
    if i==0:
        villa(m,.49,.74,-.22,.81,-.245,2,'#e64e26')
        palm(m,-1.26,.74,-.22,2.84);palm(m,-.95,.74,-1,2.51);palm(m,1.49,.74,.25,1.88)
        for j in range(8):
            def pt(k):return (-1.13+.573*cos(k*pi/4),1.41,1.01+.57*sin(k*pi/4))
            m.face([pt(j),pt(j+1),(-1.13,1.76,1.01)],'#ff6f3b' if j%2 else cream)
        m.cyl((-1.13,.74,1.01),.045,1,dark,6)
    elif i==1:
        oak(m,-1.14,.74,-.37,2.22,True)
        oak(m,1.14,.74,-.62,2.81,True)
        oak(m,-.12,.74,-1.09,2.04,True)
        for s in [-1,1]:
            m.cyl((s*.578,.74,.706),.078,1.43,'#d33724',9)
            m.cyl((s*.578,.74,.706),.088,.352,slate,9)
            m.cyl((s*.578,1.61,.706),.16,.25,'#ffd782',8)
        for y,w,c in [(1.85,1.53,'#be2921'),(2.16,1.94,'#c33324'),(2.27,2.08,slate)]:
            m.box((0,y,.706),(w,.129,.18),c)
        spring(m,-.97,.76,.74,.47)
    elif i==2:
        model(m,keep,(0,.74,-.25),.64,-.2)
        for x,z in [(-1.52,0),(-1.3,-.84),(1.42,.21),(.87,1)]:
            pine(m,x,.7,z,u(.9,1.83))
    else:
        villa(m,.28,.74,.19,.83,.21,1,'#d35a36')
        for x,z in [(-1.26,.05),(-1.73,.62),(-.56,-1.06),(.24,-1.44),(1.21,-.94),(1.68,-.24)]:
            h=u(1.2,2.75)
            pine(m,x,.73,z,h)
            for j in range(3):m.cyl((x,.73+(.24+.214*j)*h,z),h*(.227-.046*j),h*(.359+.022*j),'#fafcff',7,0)
    dock(m,0,1.55,1.77,.481,.756)
    if i==1:
        # Blossom clusters, stepping stones and bronze lanterns
        for j in range(6):
            m.ball((u(-.12,.12),.769,1.67-.31*j),(.33,.076,.188),'#c49075')
        for a in (-1,1):
            for x,z in [(1.1,1.14),(1.64,.22)]:
                m.cyl((x*a,.74,z),.104,.47,wood,6)
                m.cyl((x*a,1.21,z),.151,.29,'#ffd782',8)
                m.cyl((x*a,1.5,z),.24,.15,slate,8,.042)
            for j in range(26):
                x=u(.56,1.58)*a;z=u(.15,1.14)
                m.ball((x,.78,z),(.07,.047,.07),pick(['#ffd0da','#fee5b0','#f995c7']))
    if i==3:
        for j in range(6):
            rock(m,1.48*cos(j),.74,.88*sin(j),.19,'#d5ecfe')
    for j in range(16):
        a=j*tau/16
        if abs(cos(a))<.32 and sin(a)>0: continue
        if i<3:bush(m,1.82*cos(a),.697,1.52*sin(a),u(.18,.421))
        rock(m,2.66*cos(a),-.052,2.27*sin(a),u(.15,.42))
    return m

def make():
    town,falls=main()
    models={'Port':town,'Falls':falls}
    rotor_mesh=Mesh();rotor(rotor_mesh)
    models['Rotor']=rotor_mesh
    for i in range(4):models['Cove%d'%i]=satellite(i)
    for i,c in enumerate(['#faa640','#ea5232','#10b9ae','#d94553','#e98b27','#e4552a','#168fb3','#c12e41','#35d0ba','#d44848']):
        s=Mesh();ship(s,i+1,c);models['Ship%d'%(i+1)]=s
    return models

