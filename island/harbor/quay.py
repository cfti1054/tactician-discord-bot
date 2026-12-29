"""Whitewater, quayside goods, and the harbour master's signal flags."""
from math import pi, sin, cos, ceil, hypot
from random import Random
from mesh import tone


def stream(bank, water, points):
    bank.section('Riverbank')
    rng = Random(3926)
    # The lip of each terrace curls out before dropping in front of the rock wall.
    line = [points[0]]
    for a,b in zip(points,points[1:]):
        z,y,x,r = a
        if y-b[1] > .5:
            line.extend([(z+.05,y-.034,x,r*.99), (z+.102,y-.17,x,r*.978)])
        line.append(b)
    last = None
    for seg,(a,b) in enumerate(zip(line,line[1:])):
        distance = hypot(b[0]-a[0],b[1]-a[1])
        steps = max(1,ceil(distance/.119))
        for j in range(0 if not seg else 1,steps+1):
            z,y,x,r = [l+(h-l)*j/steps for l,h in zip(a,b)]
            slopes = abs(b[1]-a[1])>abs(b[0]-a[0])
            crest = max(0,1-min(hypot(z-Z,y-Y) for Z,Y in [(.215,2.75),(2.07,1.21),(7,.4),(7.89,.06)])/.36)
            row = []
            for k in range(19):
                t=(k-9)/9
                f=.027*sin(t*10+z*3)+rng.uniform(-.011,.011)
                row.append((x+t*r*(1+sin(z*6)*.035), y+(.014 if slopes else f), z+(f if slopes else 0)))
            if last:
                for k in range(18):
                    foam = rng.random()*.28+.64*crest
                    if slopes:
                        foam+=.4+.15*sin(k*2.15)
                    if k in [0,17]: foam+=.33
                    color=tuple(round(a+(b-a)*min(1,foam)) for a,b in zip((25,160,168),(225,255,246)))
                    water.face([last[k],row[k],row[k+1],last[k+1]],'#%02x%02x%02x'%color)
            last=row
            if j%2:continue
            for s in [-1,1]:
                w=rng.uniform(.08,.215)
                X=x+(r+w*.24)*s
                bank.ball((X,y-w*.52,z),(w,w*rng.uniform(.81,1.42),w*1.3),rng.choice(['#736653','#847e70','#474f4a','#909185','#677564']))
                if slopes or rng.random()<.55:continue
                for k in range(6):
                    q=X+s*.05+rng.uniform(-.07,.07)
                    bank.face([(q,y+.012,z-.024),(q,y+.012,z+.024),(q+rng.uniform(-.07,.07),y+rng.uniform(.09,.28),z+rng.uniform(-.13,.13))],rng.choice(['#a6bb49','#647e34','#9fba52']))
    for Z,Y,X,r in [(.215,2.75,-.51,.56),(2.07,1.21,-.53,.68),(7,.4,.1,.7),(7.89,.06,.175,.82)]:
        for j in range(50):
            a = rng.uniform(-1,1)
            w = rng.uniform(.028,.134)
            water.ball((X+a*r,Y+rng.uniform(-.05,.035),Z+rng.uniform(-.19,.21)),(w,w*.8,w*1.1),rng.choice(['#c9fffb','#f6fffa','#9ff1ee']))


def waterfront(m):
    rng = Random(179)
    m.section('Quay')
    # Coursed stone breakwater with a dressed cap and iron rings.
    for row in range(4):
        for j in range(12-row%2):
            x=1.43+(j+.5*(row%2))*.337
            z=5.417-.064*j-.032*(row%2)
            m.box((x,.131+row*.267,z),(.324,.253,.15),tone('#b9a78c',rng.uniform(.79,1.13)),-.19)
    for j in range(13):
        m.box((1.37+j*.319,1.091,5.31-j*.061),(.311,.105,.46),'#dac3a4',-.19)
    for i in (4,8,10):
        x,z=1.43+i*.337,5.417-.064*i
        m.cyl((x,.878,z+.063),.063,.1,'#37444b',7)
        for k in range(12):
            def ring(k):
                a=k*pi/6
                return (x+.091*cos(a),.817+.091*sin(a),z+.096)
            m.rod(ring(k),ring(k+1),.014,'#454d50',4)
    m.section('Signal flags')
    def bunting(a,b):
        def pt(t):
            return (a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t-.21*sin(t*pi),a[2]+(b[2]-a[2])*t)
        for i in range(12):
            t=i/12
            l=pt(t)
            r=pt(t+1/12)
            m.rod(l,r,.011,'#654537',4)
            if i%3==1:continue
            x,y,z=pt(t+1/24)
            m.face([pt(t+.006),pt(t+.068),(x+.04,y-.173,z+.11)],['#d65235','#17688a','#f2ba44','#fdf3d6'][i%4])
    for start,end in [((-4.94,2.65,5.15),(-2.61,2.65,5.91)),((2.7,2.58,5.24),(5.1,2.58,4.88))]:
        for x,y,z in (start,end):
            m.cyl((x,1.08,z),.033,y-1.08,'#574539',8)
            m.ball((x,y,z),.05,'#e6b258')
        bunting(start,end)

    # A striped canvas fish stall on the east waterfront.
    m.section('Fish market')
    def market(x,y,z,a):
        def v(X,Y,Z):return (x+X*cos(a)-Z*sin(a),y+Y,z+X*sin(a)+Z*cos(a))
        for i in (-1,1):
            m.rod(v(i*.633,0,0),v(i*.633,1.017,0),.034,'#704229',6)
            m.rod(v(i*.633,.58,0),v(i*.633,.88,.426),.021,'#513027',5)
        m.box(v(0,.185,.04),(1.31,.37,.55),'#764329',a)
        for i in range(13):
            m.box(v(-.608+i*.102,.184,.32),(.096,.38,.049),tone('#aa693b',rng.uniform(.91,1.17)),a)
        for j in range(11):
            c='#fef3cb' if j%2 else '#288785'
            x0=-.742+j*.135
            for z0,z1,h0,h1 in [(-.35,.014,.92,1.07),(.014,.26,1.07,1.02),(.26,.53,1.02,.89),(.53,.53,.89,.784)]:
                m.face([v(x0,h0,z0),v(x0+.135,h0,z0),v(x0+.135,h1,z1),v(x0,h1,z1)],c)
        for j,c in enumerate(('#ef9a25','#afd142','#da4e2a','#faad43')):
            m.box(v(-.46+j*.303,.4,.075),(.295,.07,.446),'#d09b5e',a)
            for i in range(9):
                m.ball(v(-.55+j*.303+.08*(i%3),.459,.18-.108*(i//3)),(.047,.056,.063),c)
    market(6.88,1.105,2.32,-.85)
    market(-5.88,1.1,4.05,.42)
    for x,z in ((1.93,8.067),(-2.36,7.31),(-2.65,7.35)):
        # Coiled rope.
        for i in range(56):
            def point(k):
                a=k*pi/7
                r=.12-.00128*k
                return (x+r*cos(a),(.84 if x>0 else .72)+.00068*k,z+r*sin(a))
            m.rod(point(i),point(i+1),.012,'#e9c78e',4)
