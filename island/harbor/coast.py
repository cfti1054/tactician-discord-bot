from mesh import *
from random import uniform as u, choice as pick
R=random.random
cream='#fff1c5';wood='#a46138';dark='#6e4030';slate='#395974';brass='#ffbd40'
greens=['#83ab35','#adbf43','#6caa4f','#48874a','#428455','#9fba4b']
stone=['#77777b','#998f87','#b9ac99','#938b86','#736e76']


def details(x, z):
    # Adding leaf clusters or eroding a cliff shouldn't move other trees or the shore.
    return random.Random(round(7919*x) ^ (round(8953*z) << 6))


def outcrop(m,x,y,z,w,h,d,c,rng):
    # Tilted split planes with a narrow recessed seam and a sun-bleached crown.
    n=7 if w>.4 else 5
    twist=rng.random()*tau
    slope=rng.uniform(-.29,.29)
    skew=rng.uniform(-.19,.19)
    shape=[]
    for i in range(n):
        a=twist+tau*(i+rng.uniform(-.14,.14))/n
        shape.append((cos(a),sin(a),rng.uniform(.78,1.22)))
    layers=[(-.96,.66,.69),(-.19,1,.91),(.63,.87,1),(.88,.65,1.13)]
    if w>.72:
        layers[2:2]=[(.03,.88,.79),(.13,.99,.96)]
    last=None
    for v,r,tint in layers:
        ring=[]
        for a,b,s in shape:
            k=r*s*rng.uniform(.94,1.06)
            ring.append((x+w*(a*k+skew*v),y+h*(v+a*slope+b*.11),z+d*b*k))
        if not last:
            m.face(ring, tone(c,.69))
        else:
            for i in range(n):
                hue=tone(c,tint*rng.uniform(.93,1.06))
                m.face([last[i-1],ring[i-1],ring[i],last[i]],hue)
        last=ring
    m.face(last[::-1],tone(c,1.16))
    if w>.58 and rng.random()<.51:
        # A second split slab rather than a perfectly concentric boulder.
        outcrop(m,x+.49*w,y+.16*h,z-.31*d,w*.5,h*.84,d*.62,c,rng)


def rock(m,x,y,z,r,c=None):
    w,h,d=r*u(.8,1.16),r*u(.78,1.34),r*u(.68,1.25)
    c=c or pick(stone)
    if r<.23:
        m.ball((x,y,z),(w,h*.85,d),c)
    else:
        outcrop(m,x,y,z,w,h,d,c,details(x,z))


def tuft(m,x,y,z,r,rng):
    for i in range(6):
        a=i*2.4
        s,t=r*sin(a),r*cos(a)
        h=r*rng.uniform(.56,1.25)
        m.face([(x+s*.18+t*.12,y,z+t*.18-s*.12),
                (x+s*.18-t*.12,y,z+t*.18+s*.12),
                (x+s*.74,y+h,z+t*.74)],rng.choice(['#557e39','#bfca64','#89ac44','#779e36']))


def land(m,x,z,rx,rz,top,grass='#96c64e',beach=False,offset=0):
    n=48 if rx>5 else 26
    seed=u(0,tau)
    rng=details(x,z)
    def point(i):
        a=i*tau/n
        k=1+.034*sin(a*5+seed)+.049*cos(a*3+seed*.8)+u(-.023,.023)
        return rx*cos(a)*k,rz*sin(a)*k
    P=[point(i) for i in range(n)]
    if beach: m.coast=[(x+1.10*a,z+1.10*b) for a,b in P]
    h=top-offset
    snow=grass=='#deeff5'
    grass=grass if snow else tone(grass,.93)
    if beach:
        stages=[(1.15,-.60,'#b48e5e'),(1.09,.04,'#dfba79'),(1.06,.11,'#f4d998'),(.965,.27,'#ffe5a7'),(.93,.39,'#b3a272'),(.935,.7,'#8c8767'),(.918,.88,grass),(.87,1,grass)]
    else:
        stages=[(1.1,-.19,'#645957'),(1.065,.22,'#877774'),(.995,.66,'#9c8c7e'),(.958,.82,'#bba792'),(.974,.865,'#738e38'),(.954,.962,grass),(.907,1,grass)]
    prev=None
    edge=[rng.uniform(-.045,.045) for _ in P]
    for j,(ratio,t,c) in enumerate(stages):
        ring=[]
        for i,(a,b) in enumerate(P):
            jitter=u(-.032,.032) if j<len(stages)-1 else 0
            if beach and j<3:
                k=ratio
                lift=jitter
            else:
                k=ratio+edge[i]+rng.uniform(-.016,.016)
                lift=0 if j==len(stages)-1 else jitter+edge[i]*1.19
            ring.append((x+a*k,offset+h*(t+lift),z+b*k))
        if prev:
            for i in range(n):
                col=tone(c,u(.94,1.04))
                m.face([prev[i-1],ring[i],prev[i]],col)
                m.face([prev[i-1],ring[i-1],ring[i]],tone(col,u(.967,1.03)))
        prev=ring
    # Extra ground samples capture the shadows under eaves and forest edges.
    steps = max(3,round(rx*1.95))
    hues = [tone(grass,u(.987,1.013)) for _ in range(n)]
    last = [(x, top, z)]*n
    for j in range(1, steps+1):
        ring = [(x+(X-x)*j/steps, top, z+(Z-z)*j/steps) for X,_,Z in prev]
        for i in range(n):
            m.face([last[i-1],last[i],ring[i],ring[i-1]],hues[i])
        last = ring
    for i,(a,b) in enumerate(P):
        if beach and b>-.15*rz and R()<.76:continue
        if not beach and R()<.24:continue
        if b>0 and abs(x+a+.55)<1.05 and not beach: continue
        r=u(.09,.19)*min(rx,rz)
        height=h*u(.36,.79)
        if beach:height*=.34
        k=u(.95,1.07)
        outcrop(m,x+k*a,offset+h*.16,z+k*b,r,height*1.1,r*.94,pick(stone),rng)
        if R()<.6:rock(m,x+1.12*a,offset+.03,z+1.12*b,r*u(.2,.52))
    # Serrated turf overhangs and occasional boulders break up the terrace edges.
    for i,(a,b) in enumerate(P):
        if b>0 and abs(a)<1.12:continue
        if beach and rx>5 and (abs(a+2.55)<.8 or abs(a-1.81)<.9) and b>0:continue
        px,_,pz=prev[i]
        if not snow:
            for j in range(2 if rx>5 else 1):
                f=rng.random()
                X=px+(prev[i-1][0]-px)*f
                Z=pz+(prev[i-1][2]-pz)*f
                tuft(m,X,top-.026,Z,rng.uniform(.079,.19),rng)
        if beach and rx>5:
            for j in range(rng.randrange(1,5)):
                k=rng.uniform(.97,1.099)
                r=rng.uniform(.035,.18)
                m.ball((x+a*k+rng.uniform(-.16,.16),offset+h*(.29-1.8*(k-.96)),z+b*k),
                       (r,.57*r,.74*r),rng.choice(stone))
        if rx>2 and rng.random()<.84:
            X=x+a*(.945+edge[i])
            Z=z+b*(.945+edge[i])
            r=rng.uniform(.26,.59)*min(1,rx*.25)
            outcrop(m,X,offset+h*.56,Z,r,h*rng.uniform(.32,.47),r*.94,rng.choice(stone),rng)
            if not snow and rng.random()<.74:
                m.ball((X,offset+h*.93,Z),(r*.91,h*.125,r*.81),tone(grass,rng.uniform(.68,.95)))


def pine(m,x,y,z,h):
    rng=details(x,z)
    m.cyl((x,y,z),h*.044,h*.89,'#754e35',6,h*.009)
    leaf=pick(['#336c46','#288052','#529158','#4c8b4e','#33775d','#226b55'])
    # Radial sprays of overlapping fir branches. Each branch has a central fold,
    # an upturned tip, and two hanging winglets.
    for j in range(5):
        level=.18+j*.142
        r=(.265-.041*j)*h
        hue=tone(leaf,.81+.095*j)
        m.cyl((x,y+h*level,z),r*.75,h*(.29 if j==4 else .241),hue,5,0)
        n=8-j
        start=rng.random()*tau
        for i in range(n):
            a=start+i*tau/n
            c,s=cos(a),sin(a)
            size=r*rng.uniform(.82,1.19)
            depth=y+h*(level+rng.uniform(-.034,.034))
            def pt(along,side,lift):
                return (x+size*(along*c-side*s),depth+size*lift,z+size*(along*s+side*c))
            root=pt(.055,0,.81+j*.069)
            mid=pt(.66,0,.19)
            tip=pt(1,0,.015)
            hue2=tone(hue,rng.uniform(.97,1.1))
            for side in [-1,1]:
                wing=pt(.63,.27*side,-.087)
                fork=pt(.87,.205*side,-.14)
                m.face([root,wing,mid],hue2)
                m.face([mid,wing,fork],tone(hue2,.92))
                m.face([mid,fork,tip],tone(hue2,1.09))


def crown(m,x,y,z,r,c,rng,clusters=3):
    m.ball((x,y,z),(r,.79*r,r),tone(c,.84))
    for j in range(clusters):
        a=2.4*j
        h=(j+.5)/clusters
        radius=r*(.8-.49*h)
        k=r*rng.uniform(.37,.59)
        pos=(x+radius*cos(a),y+r*(h-.26),z+radius*sin(a))
        m.ball(pos,(k,.86*k,k),tone(c,.88+.24*h))


def bush(m,x,y,z,r):
    h=r*u(.68,.96)
    c=pick(greens)
    rng=details(x,z)
    if r<.34:m.ball((x,y+r*.28,z),(r,h,r),c)
    else:crown(m,x,y+r*.21,z,r*.89,c,rng)
    if r>.4:tuft(m,x+r*.38,y,z+r*.77,r*.54,rng)


def oak(m,x,y,z,h,pink=False):
    rng=details(x,z)
    m.cyl((x,y,z),.064*h,h*.72,'#6e4930',7,.024*h)
    leaf=pick(['#eb7399','#fc9bb6','#fc8e9e']) if pink else pick(['#479846','#77a337','#94b62f','#689e35','#578e42'])
    for i in range(5):
        d=[.29,.24,.29,.26,0][i]
        X=x+h*d*cos(i*1.57); Z=z+h*d*sin(i*1.57)
        r=u(.285,.38)*h
        Y=y+h*(.91 if i==4 else u(.5,.72))
        color=tone(leaf,1.13 if i==4 else u(.91,1.09))
        if i<4:
            joint=((x+X)*.5,y+.368*h,(z+Z)*.5)
            m.rod((x,y+h*.25,z),joint,h*.04,dark,5,h*.026)
            m.rod(joint,(X,Y,Z),h*.03,dark,5,h*.009)
            m.rod(joint,(X+.22*r,Y-.36*r,Z-.41*r),h*.023,dark,5,h*.006)
        crown(m,X,Y,Z,r*.95,color,rng,5 if pink else 8)
        if pink:
            for j in range(10):
                a=j*tau/10
                m.ball((X+r*.88*cos(a),Y+u(-.36,.39)*r,Z+r*.86*sin(a)),
                       (r*.30,r*.24,r*.32),pick(['#ff9ebe','#ffcbd1','#ef789e','#fcacba']))
        # Sunlit foliage clusters around the broken outline of the canopy.
        for j in range(7 if pink else 13):
            a=2.4*j
            alt=rng.uniform(-.31,1.3)
            radial=rng.uniform(.91,1.15)*r*cos(alt)
            size=r*rng.uniform(.098,.24)
            hue=tone(color,rng.uniform(.9,1.15)+.09*sin(alt))
            m.ball((X+radial*cos(a),Y+.94*r*sin(alt),Z+radial*sin(a)),(size,size*.8,size),hue)


def palm(m,x,y,z,h):
    prev=(x,y,z)
    for i in range(5):
        j=(i+1)/5
        tip=(x+.16*h*j**2,y+h*.78*j,z-.025*h*j)
        m.rod(prev,tip,h*(.056-.006*i),wood if i%2 else '#ba7743',7,h*(.05-.006*i))
        m.cyl(tip,h*(.056-.006*i),h*.017,'#7e5339',7)
        prev=tip
    for i in range(10):
        d=i*tau/10; L=u(.46,.62)*h
        def pt(s,w,lift):
            v=s*(1-s)*1.05+(.24*s if i%2 else -.15*s)+lift
            return (tip[0]+L*(cos(d)*s-sin(d)*w),tip[1]+L*v,tip[2]+L*(sin(d)*s+cos(d)*w))
        color=pick(['#589d37','#50ae49','#95bd3d','#358e4b'])
        for j in range(8):
            a=j/8;b=(j+1)/8
            for side in [-1,1]:
                w=.137*side*sin(.248+2.85*a)
                m.face([pt(a,0,0),pt(b,0,0),pt(b+.06,.74*w,-.086),pt(a+.11,w,-.113)],
                       tone(color,1.05 if (i+j)%2 else .93))
    for i in range(3):m.ball((tip[0]+.09*i,tip[1]-.056,tip[2]+.09),(.102,)*3,wood)


def path(m,points,w,y):
    for j,((x,z),(X,Z)) in enumerate(zip(points,points[1:])):
        a=math.atan2(Z-z,X-x)
        length=math.hypot(X-x,Z-z)
        m.box(((x+X)/2,y+.012,(z+Z)/2),(length,.035,w),'#b89a6d',a)
        m.cyl((X,y,Z),w*.5,.032,'#d6b382',9)
        rng=details(x,z)
        n=max(3,round(length/.235))
        for k in range(n):
            for row in range(3):
                mid=(k+.5+(row%2-.5)*.38)*length/n
                v=(row-1)*w/3
                px=x+mid*cos(a)-v*sin(a)
                pz=z+mid*sin(a)+v*cos(a)
                col=rng.choice(['#dbc194','#e4c795','#d9bc86','#eccf99','#f3daac'])
                m.box((px,y+.031+rng.uniform(0,.005)+.003*j,pz),(length/n-.014,.022,w*.305),col,a+rng.uniform(-.046,.046))
            if rng.random()<.35:
                mid=(k+.5)*length/n
                v=rng.choice([-1,1])*.64*w
                tuft(m,x+mid*cos(a)-v*sin(a),y-.014,z+mid*sin(a)+v*cos(a),rng.uniform(.09,.15),rng)
        # Preserve the established placement sequence for the outer gardens.
        for _ in range(int(length*2)):
            for _ in range(5):R()


def fence(m,p,q,y,n):
    x,z=p;X,Z=q
    for i in range(n+1):
        f=i/n;xx=x+(X-x)*f;zz=z+(Z-z)*f
        m.box((xx,y+.235,zz),(.1,.47,.1),wood)
        m.box((xx,y+.47,zz),(.113,.061,.113),cream)
    for v in (.16,.35):m.rod((x,y+v,z),(X,y+v,Z),.035,'#dd9b57',5)


def dock(m,x,z,l,h=.46,w=1.14):
    n=round(l/.21)
    for i in range(n):
        m.box((x,h,z+i*l/n),(w+u(-.035,.035),.14,l/n*.965),pick(['#a5704c','#be8453','#e09c5d','#c8945f']))
        for side in [-1,1]:
            m.face([(x+side*w*.365+p,h+.073,z+i*l/n+q)
                    for p,q in [(-.017,-.017),(.017,-.017),(.017,.017),(-.017,.017)]],'#483d30')
    for side in [-1,1]:
        xx=x+side*w*.441
        m.box((xx,h-.14,z+l*.5),(.15,.13,l),dark)
        for i in range(int(l)+1):
            zz=z+(l-.16)*i/int(l)
            m.cyl((xx,-.24,zz),.088,h+.56,dark,8)
            for v in [.18,.23]:
                m.cyl((xx,h+v,zz),.098,.038,'#edd19a',8)
            m.cyl((xx,h+.31,zz),.09,.038,wood,8)
            if i:
                step=(l-.16)/int(l)
                prev=(xx,h+.21,zz-step)
                for j in range(1,7):
                    p=(xx,h+.21-.12*sin(j*pi/6),zz-step*(1-j/6))
                    m.rod(prev,p,.017,'#d7ae76',4)
                    prev=p
    # Keep the descending ramps clear of cargo, especially on the narrow west pier.
    if x<0:
        return
    cargo_z = z+l*.74 if x>0 else z+l*.33
    for i in range(3):
        X=x-w*.28+(i%2)*.33;Y=h+.24+.337*(i//2);Z=cargo_z
        m.box((X,Y,Z),(.3,.31,.31),'#a16035' if i!=1 else '#b95a2d')
        for side in [-1,1]:
            m.box((X+side*.138,Y,Z),(.042,.33,.33),'#cc9152')
            m.box((X,Y+side*.147,Z),(.309,.041,.34),'#dca264')
        m.rod((X-.13,Y-.13,Z+.156),(X+.13,Y+.13,Z+.156),.027,'#dca364',4)
    keg_z = z+l*(.805 if x>0 else .4)
    m.cyl((x+w*.31,h+.07,keg_z),.154,.395,'#a46231',10)
    for b in [.13,.36]:m.cyl((x+w*.31,h+b,keg_z),.162,.041,slate,10)


def harbour_lamp(m):
    # The right-hand bollard carries a glazed, brass-capped oil lantern.
    # The same point is used by the renderer for its glow and water reflection.
    x,z=.334,3.16
    iron='#243846'
    copper='#bc7946'
    for y,r,h,end,c in [
        (.79,.119,.067,.117,iron),(.857,.109,.068,.071,copper),
        (.925,.071,.295,.061,iron),(1.2,.078,.074,.192,iron),
        (1.274,.19,.044,.19,brass),(1.318,.147,.336,.176,'#fff4c3'),
        (1.654,.191,.043,.22,iron),(1.697,.239,.032,.239,copper),
        (1.729,.237,.129,.085,slate),(1.858,.088,.047,.062,copper),
    ]:
        m.cyl((x,y,z),r,h,c,8,end)
    for j in range(4):
        a=pi*(.25+j*.5)
        m.rod((x+.153*cos(a),1.307,z+.153*sin(a)),
              (x+.184*cos(a),1.66,z+.184*sin(a)),.016,iron,5)
    m.ball((x,1.93,z),.046,brass)


def spring(m,x,z,y,r,n=20):
    rng=details(x,z)
    for i in range(n):
        d=u(.04,.12)
        X,Z=x+u(-r,r),z+u(-r,r)
        c=pick(['#fff6c3','#ec6360','#ffb432','#ffffe5'])
        tuft(m,X,y-.02,Z,d*1.72,rng)
        m.ball((X,y+d*1.32,Z),(d*.83,d*.83,d*.83),c)

def mill(m):
    # Stone footing, limewashed plaster and a cap of overlapping blue slate.
    m.cyl((0,0,0),1.09,.44,'#998570',20,.986)
    m.cyl((0,.43,0),.99,2.68,'#fff0cd',24,.666)
    rng=details(4.86,-1.18)
    for j in range(3):
        r=1.11-j*.032
        for i in range(16):
            a=tau*(i+.50*(j%2))/16
            m.box((r*sin(a),j*.145+.067,r*cos(a)),(.36,.133,.077),rng.choice(stone),-a)
    for i in range(7):
        radius=.852-.104*i
        m.cyl((0,3.04+i*.149,0),radius,.167,tone('#38667b',.88+i*.03),20,max(0,radius-.145))
    for h,r in [(.45,1.028),(1.91,.856),(2.96,.745)]:
        m.cyl((0,h,0),r,.093,dark,20)
        m.cyl((0,h+.08,0),r,.032,'#c98f50',20)
    m.cyl((0,4.061,0),.051,.431,brass,7,0)
    m.ball((0,4.185,0),.093,brass)
    m.box((0,.545,.979),(.55,1.086,.121),dark)
    for j in range(5):
        m.box(((j-2)*.09,.525,1.044),(.082,1,.036),'#276568')
    m.box((0,.79,1.068),(.269,.29,.022),slate)
    m.box((0,.79,1.082),(.22,.24,.021),'#ffd782')
    m.box((0,.79,1.097),(.019,.247,.012),dark)
    m.box((0,.79,1.097),(.22,.019,.012),dark)
    m.ball((.173,.506,1.086),.036,brass)
    for i in range(8):
        a=i*tau/8+.2
        def sash(r,y,w,h,c):
            m.box((sin(a)*r,y,cos(a)*r),(w,h,.084),c,-a)
        sash(.887,1.41,.315,.465,wood)
        sash(.925,1.41,.239,.386,'#ffd782')
        sash(.945,1.41,.033,.389,dark)
        sash(.949,1.41,.24,.035,dark)
        sash(.965,1.153,.398,.062,'#b8a18a')
        sash(.776,2.425,.241,.386,wood)
        sash(.8,2.425,.178,.318,'#ffd782')


def rotor(m):
    for i in range(4):
        a=i*pi*.5
        def p(r,v=0,z=0):return (r*cos(a)-v*sin(a),r*sin(a)+v*cos(a),z)
        m.rod(p(0),p(2.28),.061,dark,6,.041)
        m.rod(p(.57,.335),p(2.27,.48),.033,wood,5)
        for j in range(9):
            f=j/8;r=.57+1.7*f
            width=.335+.145*f
            m.rod(p(r,0,.03),p(r,width+.028,.03),.018,wood,4)
            if j<8:
                # The canvas billows slightly between the ash ribs.
                for k in range(2):
                    r0=r+k*.10625
                    r1=r0+.10625
                    m.face([p(r0,.01),p(r1,.01),p(r1,width+.009*(k+1),(1-k)*.048),p(r0,width+.009*k,k*.048)],
                           '#f4deaf' if k else '#fff6d6')
        m.rod(p(.57,.18,.057),p(2.27,.24,.057),.012,'#ba8853',4)
        m.rod(p(.07,0,.19),p(.87,0,.06),.02,slate,5)
    m.rod((0,0,-.52),(0,0,.14),.21,wood,12)
    m.rod((0,0,.14),(0,0,.24),.142,brass,12,.087)
    m.rod((0,0,.237),(0,0,.25),.065,slate,9)
