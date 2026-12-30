import json
from pathlib import Path
from coast import *
from village import house,lighthouse
from ships import ship
from eastern_fleet import ship as eastern_ship
from mythic_fleet import ship as mythic_ship
from flagship import ship as flagship
from citadel import keep, bridge
from quay import stream, waterfront
random.seed(78245)
SHIP_COLORS = json.loads(Path(__file__).with_name('ship-colors.json').read_text(encoding='utf8'))

def model(m,fn,loc,scale=1,a=0,*opts):
    obj=Mesh(); fn(obj,*opts);m.merge(obj,loc,scale,a)
def villa(m,x,y,z,s,a,style,c):
    model(m,house,(x,y,z),s,a,style,c)
def upland(m,x,y,z,s):
    # Broken promontories with shoulders of exposed flinty basalt.
    rng=details(x,z)
    n=16
    tilt=rng.uniform(-.37,.25)
    angular=[rng.uniform(.86,1.12) for _ in range(n)]
    last=None
    for t,r,hue in [(0,1,'#685d58'),(.41,.9,'#867771'),(.6,.78,'#959083'),(.64,.76,'#736856'),(.81,.63,'#ac9c84'),(.98,.39,'#7a9248'),(1.04,.26,'#94ad54')]:
        ring=[]
        for j in range(n):
            a=tau*j/n
            q=rng.uniform(.92,1.09)*angular[j]*s*r
            ring.append((x+q*cos(a)+t*s*tilt,y+t*s*1.27+rng.uniform(-.065,.065)*s,z+q*sin(a)))
        if last:
            for j in range(n):
                face=[last[j-1],ring[j-1],ring[j],last[j]]
                m.face(face,tone(hue,rng.uniform(.86,1.09)))
        last=ring
    m.face(last[::-1],'#94b549')
    for i in range(18):
        a=rng.uniform(.19,pi-.08)
        k=rng.uniform(.36,.93)
        w=rng.uniform(.07,.24)*s
        px=x+cos(a)*k*s+tilt*s*(1-k)
        pz=z+sin(a)*k*s*.88
        h=s*(1.15-k**2*.96)
        outcrop(m,px,y+h,pz,w,.16*s,w*1.14,rng.choice(stone),rng)
        if i%3==0:pine(m,px,y+h+.075*s,pz,rng.uniform(.25,.48)*s)
    # Wind-exposed summits carry loose bands of spruce and low juniper.
    state=random.getstate()
    for i in range(10):
        a=tau*(i+rng.uniform(-.27,.27))/10
        f=rng.uniform(.16,.47)
        X=x+tilt*s+s*f*cos(a)
        Z=z+s*f*sin(a)
        Y=y+s*(1.29-.53*max(0,f-.24))
        r=s*rng.uniform(.083,.162)
        if i%3:
            pine(m,X,Y-.075*s,Z,s*rng.uniform(.28,.53))
        else:
            outcrop(m,X,Y-.07*s,Z,r,r*1.3,r,'#978974',rng)
        bush(m,X+.3*r,Y-.02*s,Z+.3*r,r*.83)
    random.setstate(state)
    # Keep the random stream for the existing pine and shore positions.
    for _ in range(224):R()
def main():
    m=Mesh()
    land(m,0,0,9.24,6.65,1.12,'#abce50',True)
    land(m,-.38,-2.48,6.96,3.85,2.64,'#8dc445',False,.93)
    land(m,-.86,-3.12,3.21,2.49,4.05,'#94cb4e',False,2.55)
    m.section("Citadel")
    model(m,keep,(-.96,4.05,-3.15),.78,-.24)
    m.section("Highlands")
    # rocky forest ridges
    for x,y,z,s in [(-5.5,1.1,-4.14,2.34),(-4.21,2.14,-4.83,2.88),(-3.61,2.29,-5.2,2.1),(-7.1,1.1,-2.84,1.84),(3.4,2,-4.63,2.24),(2.75,2.3,-5.26,1.82),(5.1,1.29,-3.78,2.08),(6.54,1.03,-2.72,1.79)]:
        upland(m,x,y,z,s)
    for i in range(72):
        a=R()*tau;r=u(.62,.93); x=-.38+6.95*cos(a)*r;z=-2.48+3.85*sin(a)*r
        if z>-.36 and x>-.12 or abs(x)<2.86 and z>-3.5:continue
        pine(m,x,2.48,z,u(.94,2.37))
    for x,z,h in [(-3,-2.2,2.12),(-2.68,-1.9,1.42),(.94,-2,1.86),(1.56,-3.3,2.34),(.91,-4.39,1.27),(-2.14,-4.54,2.17)]:
        pine(m,x,3.96,z,h)
    for i in range(39):
        a=R()*tau; x=8.11*cos(a);z=5.37*sin(a)
        if z>2.63:continue
        if abs(x)>6.87 or z<-3.8:pine(m,x,.96,z,u(1,2.66))
    land(m,-5.71,2.45,2.14,1.93,1.86,'#9cca5b',False,1.02)
    m.section("Lighthouse")
    model(m,lighthouse,(-5.69,1.86,2.56),.86,-.1)
    m.section("Orchard")
    for i in range(11):
        a=i*.603
        bush(m,-5.71+1.52*cos(a),1.88,2.45+1.38*sin(a),u(.29,.56))
    for x,z,h in [(-7.24,.74,2.9),(-6.6,.6,2.48),(-4,.99,1.78),(7.51,1.64,2.24),(7.24,2.12,1.82),(-2.83,3.05,1.33)]:
        oak(m,x,1.1,z,h)
    m.section("Windmill")
    model(m,mill,(4.86,2.63,-1.18),.84,.11)
    for i in range(12):
        a=i*.26+.11;bush(m,4.86+1.17*cos(a),2.62,-1.18+sin(a),u(.16,.34))
    red='#cb5833';blue='#276179';gold='#d99045'
    for x,y,z,s,a,k,c in [
        (-3.86,2.65,-1.49,.76,-.35,1,blue),(-2.34,2.66,-.66,.64,.13,2,red),
        (1.72,2.65,-1.87,.72,-.18,3,red),(3.06,2.64,-1.27,.59,.06,0,gold),
        (1.16,1.12,1.83,.87,-.11,1,red),(3.01,1.12,1.77,.84,-.12,3,blue),
        (4.72,1.12,1.4,.82,-.02,0,red),(6.15,1.12,.71,.75,.48,1,red),
        (5.59,1.12,3.12,.76,.27,2,gold), (3.88,1.12,3.89,.68,-.11,2,red),
        (-2.25,1.12,1.77,.73,-.2,0,'#c5492b'),(-3.82,1.12,4.35,.68,-.452,2,blue),
        (-1.86,1.12,4.95,.72,-.24,1,red)]:
        m.section("House")
        villa(m,x,y,z,s,a,k,c)
    m.section("Laneways")
    path(m,[(-6,4.73),(-4.31,5.39),(-2.71,5.89),(-1.21,5.99)],.58,1.13)
    path(m,[(-4,3.41),(-2,3.32),(.73,3.19),(2.72,3.08),(2.13,4.72),(1.69,6.03)],.61,1.13)
    path(m,[(2.43,3.07),(4.21,2.77),(6.47,2.4)],.46,1.13)
    path(m,[(1.96,4.84),(4.7,4.66),(6.48,3.7)],.47,1.13)
    water=Mesh()
    stream(m,water,[(-1.52,4.1,-.65,.45),(-.12,4.12,-.63,.48),(.215,2.75,-.51,.52),(1.73,2.77,-.48,.61),(2.07,1.21,-.53,.7),(3.31,1.197,-.51,.65),(4.9,1.21,-.26,.588),(6.57,1.23,.041,.61),(6.96,.39,.1,.678),(7.58,.365,.145,.7),(7.89,.064,.175,.73)])
    m.section("Bridge")
    bridge(m,-.44,3.25,1.24,2.17)
    m.section("Piers")
    for j in range(14):
        x=1.51+j*.292;z=5.21-.20*j*.288
        m.box((x,.49,z),(.307,1.14,.342),pick(stone))
        m.box((x,1.068,z),(.327,.142,.392),'#d9c6a0')
    dock(m,1.81,5.06,3.36,.76,1.31)
    for j in range(5):
        m.box((1.81,1.13-j*.09,6.21+j*.171),(1.04,.117,.182),wood)
    dock(m,-2.55,5.84,1.92,.64,.86)
    fence(m,(2.58,5.067),(4.8,4.61),1.14,4)
    fence(m,(-6.78,4.34),(-5.31,4.91),1.15,3)
    for j in range(5):
        m.box((-2.55,1.113-j*.102,6.045+j*.145),(.792,.112,.163),wood)
    # A granite spring under the forecourt feeds the falls below the citadel.
    m.section("Springhead")
    for j in range(9):
        m.box((-.605+.192*(j-4),4.18,-1.375),(.188,.101,.756),'#d3bc95')
    for side in [-1,1]:
        x=-.605+.708*side
        for i in range(3):
            m.box((x,4.103,-1.58+.245*i),(.273,.402,.233),'#bc9879')
        m.box((x,4.339,-1.331),(.268,.098,.83),'#ebd8af')
        m.cyl((x,4.38,-1.06),.081,.234,slate,8)
        m.ball((x,4.63,-1.06),.098,'#ffd782')
    waterfront(m)
    m.section("Gardens")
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
    rng=details(87,20)
    m.section("Wildflowers")
    for x,y,z,w,d in [(-4.38,1.12,4.98,.34,.18),(-3.32,1.12,5.38,.39,.19),(-1.12,1.12,5.53,.26,.58),
                      (.96,1.12,4.16,.39,.57),(2.45,1.12,5.36,.46,.28),(1.03,1.12,5.48,.24,.4),
                      (2.9,1.12,3.41,.28,.29),(-1.46,2.64,.29,.34,.26),(1.13,2.64,.46,.38,.44),
                      (2.95,2.64,-.13,.46,.28),(.458,4.05,-1.27,.27,.32),(-1.82,4.05,-1.33,.36,.33),
                      (-6.01,1.86,3.48,.47,.36),(-4.71,1.86,2.85,.24,.46)]:
        for j in range(28):
            a=rng.uniform(0,tau)
            r=rng.random()**.5
            X,Z=x+w*r*cos(a),z+d*r*sin(a)
            h=rng.uniform(.076,.228)
            tuft(m,X,y-.023,Z,h,rng)
            if j%4==0:
                m.ball((X,y+h*.79,Z),(.048,.04,.05),rng.choice(['#ffd24a','#f5edc5','#cf5253','#faf6fa']))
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
        model(m,keep,(0,.74,-.25),.57,-.2,True)
        for x,z in [(-1.52,0),(-1.3,-.84),(1.42,.21),(.87,1)]:
            pine(m,x,.7,z,u(.9,1.83))
    else:
        villa(m,.28,.74,.19,.83,.21,1,'#d35a36')
        for x,z in [(-1.26,.05),(-1.73,.62),(-.56,-1.06),(.24,-1.44),(1.21,-.94),(1.68,-.24)]:
            h=u(1.2,2.75)
            pine(m,x,.73,z,h)
            for j in range(3):m.cyl((x,.73+(.24+.214*j)*h,z),h*(.227-.046*j),h*(.359+.022*j),'#fafcff',7,0)
    dock(m,0,1.55,1.77,.481,.756)
    harbour_lamp(m)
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

def fleet():
    for level, color in enumerate(SHIP_COLORS,1):
        build = ship if level<=10 else eastern_ship if level<=15 else mythic_ship if level<=19 else flagship
        model = Mesh()
        build(model,level,color)
        yield f'Ship{level}',model

def make():
    town,falls=main()
    models={'Port':town,'Falls':falls}
    rotor_mesh=Mesh();rotor(rotor_mesh)
    models['Rotor']=rotor_mesh
    for i in range(4):models['Cove%d'%i]=satellite(i)
    models.update(fleet())
    return models

