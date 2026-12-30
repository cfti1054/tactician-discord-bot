"""The floating star flagship. Positive X is the bow, Y points up."""
from math import cos, sin, pi, tau

INK = '#172043'
INDIGO = '#293279'
BRONZE = '#b36629'
GOLD = '#f4b843'
SUN = '#ffe798'
IVORY = '#fff5dd'
PEARL = '#b4d8ec'
GLASS = '#66f4ff'
LAMP = '#ffd782'


def ship(m, level, color):
    rod, face, cyl = m.rod, m.face, m.cyl

    # A tiered, swept hull with an illuminated lower keel and a gilded prow.
    frames = [(-1.42,.25,.25),(-1.27,.44,.18),(-.95,.56,.09),(-.57,.60,.03),
              (-.15,.61,0),(.30,.59,.025),(.70,.51,.06),(1,.37,.12),
              (1.27,.22,.24),(1.56,0,.49)]
    outline = frames+[(x,-w,h) for x,w,h in frames[-2::-1]]
    prev = None
    for y, width, length, pigment in [
        (-.31,.12,.54,INK),(-.22,.35,.62,BRONZE),(-.16,.53,.71,GLASS),
        (-.04,.73,.84,INDIGO),(.025,.82,.88,GOLD),(.24,.96,.96,INK),
        (.29,1,.98,SUN),(.43,1,1,color),(.475,1.025,1.014,GOLD),
        (.495,.91,.97,IVORY),(.45,.86,.94,BRONZE)
    ]:
        rim = [(x*length,y+lift*length,w*width) for x,w,lift in outline]
        if prev is not None:
            m.join(prev,rim,pigment)
        else:
            face(rim,INK)
        prev = rim
    for i,p in enumerate(prev):
        face([prev[i-1],p,(0,.45,0)],INDIGO)

    for side in (-1,1):
        def rail(x,z,y):
            return (x,.62+y,side*z)
        for i,frame in enumerate(frames[:-1]):
            x,w,h = frame
            p = rail(*frame)
            rod((x,.45+h,side*w),p,.021,BRONZE,5)
            rod(p,rail(*frames[i+1]),.025,SUN,5)
        for i in range(8):
            x=-.91+i*.244
            w=.59-.078*x*x-.014*x
            y=.145+.08*x*x
            rod((x,y,w*side*.84),(x,y,w*side),.078,GOLD,8)
            rod((x,y,w*side),(x,y,(w+.02)*side),.052,LAMP,8)
        # Six overlapping, ridged porcelain feathers on each side. Recessed
        # blue facets make the individual tips read at map scale.
        for i in range(6):
            t=i/5
            a=(.61-.24*t,.39+.12*t,side*(.49+.045*t))
            b=(-1.72+1.50*t,1.47-.98*t,side*(.81+.42*t))
            def plume(q,offset):
                w=sin(pi*q)*.15
                return (a[0]+q*(b[0]-a[0])+offset*w*.37,
                        a[1]+q**1.55*(b[1]-a[1])+offset*w,
                        a[2]+q*(b[2]-a[2])+(1-abs(offset))*.062*sin(pi*q))
            for j in range(5):
                u,v=j/5,(j+1)/5
                for sign,pigment in [(1,IVORY),(-1,PEARL if i%2==0 else color)]:
                    face([plume(u,0),plume(v,0),plume(v,sign),plume(u,sign)],pigment)
                rod(plume(u,1),plume(v,1),.014,GOLD,4)
        hub=(.49,.505,.64*side)
        rod((.49,.505,.45*side),hub,.21,BRONZE,12,.18)
        rod(hub,(.49,.505,.71*side),.176,GOLD,12,.136)
        m.ball((.49,.505,.714*side),(.10,.10,.073),GLASS)
        # White-and-gold beakhead with a swept mane.
        for i in range(3):
            a=(1.32,.79,.068*side)
            b=(.89+.13*i,1.04+.13*i,(.39-.056*i)*side)
            face([a,b,(1.415,.98,.052*side)],IVORY if i!=1 else color)
            rod(a,b,.031,GOLD,5,.007)
    rod((1.25,.58,0),(1.65,1.08,0),.128,GOLD,8,.077)
    rod((1.56,1.05,0),(1.9,1.16,0),.116,SUN,7,.006)
    m.ball((1.605,1.088,0),(.075,.114,.086),GLASS)

    # Spired quarterdeck, crown turrets and tapered stained-glass lanterns.
    def tower(x,y,z,r,h):
        cyl((x,y,z),r,h*.48,INDIGO,8)
        for i in range(8):
            a=tau*i/8
            cyl((x+r*.936*cos(a),y+h*.1,z+r*.936*sin(a)),r*.152,h*.32,LAMP,5)
        cyl((x,y+h*.43,z),r*1.1,.048,GOLD,10)
        cyl((x,y+h*.47,z),r*1.20,h*.20,color,10,r*.69)
        cyl((x,y+h*.67,z),r*.69,h*.28,INDIGO,10,r*.11)
        cyl((x,y+h*.78,z),r*.39,h*.26,SUN,7,0)
    tower(-1.09,.64,0,.268,1.37)
    for side in (-1,1):
        tower(-.92,.57,side*.33,.146,.87)
        tower(.78,.57,side*.24,.122,.69)
    cyl((-.11,.46,0),.407,.25,INK,12,.30)
    for y,r,h,p in [(.7,.36,.068,GOLD),(.768,.25,.22,GLASS),(.988,.29,.065,SUN)]:
        cyl((-.11,y,0),r,h,p,12)
    for s in (-1,1):
        rod((s*.46-.12,.63,0),(s*.38-.12,1.68,0),.093,GOLD,7,.03)
        rod((s*.28-.12,.84,0),(s*.125-.12,1.55,0),.071,IVORY,6,.026)

    # Sail fans flank the astrolabe without obscuring its open centre.
    for side in (-1,1):
        foot=(side*.56-.07,.79,0)
        tip=(side*1.24-.07,2.49 if side<0 else 2.18,0)
        rod(foot,tip,.038,GOLD,7,.016)
        m.ball(tip,.062,SUN)
        for j in range(3):
            def sail(u,v):
                height=.14+.265*j+.25*v
                return (foot[0]+(tip[0]-foot[0])*height+side*u*(.63-.08*j-.24*v),
                        foot[1]+(tip[1]-foot[1])*height-.32*u**1.5-.047*sin(pi*u),
                        side*(.40*u+.108*sin(pi*v)*sin(pi*u)))
            for k in range(5):
                a,b=k/5,(k+1)/5
                for strip in range(4):
                    c,d=strip/4,(strip+1)/4
                    face([sail(a,c),sail(b,c),sail(b,d),sail(a,d)],
                         IVORY if k==4 else color if strip>0 else INDIGO)
                rod(sail(a,0),sail(b,0),.015,SUN,4)
                rod(sail(a,1),sail(b,1),.014,GOLD,4)
        rod(tip,(side*1.42,.88,0),.009,BRONZE,3)

    # Gimballed twin rings, compass points, hanging star and sapphire core.
    def orbit(a,r,tilt=0):
        return (-.12+cos(a)*r,2.17+sin(a)*r,tilt*cos(a))
    for r,w,tilt,p in [(.774,.051,0,GOLD),(.69,.019,.22,GLASS),(.807,.017,0,SUN)]:
        for k in range(32):
            rod(orbit(k*tau/32,r,tilt),orbit((k+1)*tau/32,r,tilt),w,p,5)
    for k in range(8):
        a=k*tau/8
        m.ball(orbit(a,.777),.079,GLASS if k%2==0 else SUN)
        rod(orbit(a,.82),orbit(a,1.086 if k%2==0 else .944),.073,GOLD,5,0)
        for s in (-1,1):
            spine=(-.12,2.17,s*.18)
            tip=orbit(a,.63 if k%2==0 else .399)
            face([spine,orbit(a-pi/8,.207),tip],SUN)
            face([spine,orbit(a+pi/8,.207),tip],GOLD)
    for s in (-1,1):
        m.ball((-.12,2.17,s*.161),(.155,.19,.104),color)
        m.ball((-.12,2.17,s*.218),(.083,.12,.076),GLASS)
    rod((-.12,2.8,0),(-.12,2.94,0),.019,SUN,5)

