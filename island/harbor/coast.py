from mesh import *
from random import uniform as u, choice as pick
R=random.random
cream='#fff1c5';wood='#a46138';dark='#6e4030';slate='#395974';brass='#ffbd40'
greens=['#6db73a','#a2ce39','#60ae4d','#2a985f','#348753','#9fc932']
stone=['#84807b','#aa9d8d','#bcb093','#9f968c','#847d80']
def rock(m,x,y,z,r,c=None):
    m.ball((x,y,z),(r*u(.8,1.16),r*u(.78,1.34),r*u(.68,1.25)),c or pick(stone))

def land(m,x,z,rx,rz,top,grass='#96c64e',beach=False,offset=0):
    n=48 if rx>5 else 26
    seed=u(0,tau)
    def point(i):
        a=i*tau/n
        k=1+.034*sin(a*5+seed)+.049*cos(a*3+seed*.8)+u(-.023,.023)
        return rx*cos(a)*k,rz*sin(a)*k
    P=[point(i) for i in range(n)]
    if beach: m.coast=[(x+1.10*a,z+1.10*b) for a,b in P]
    h=top-offset
    if beach:
        stages=[(1.15,-.60,'#eac480'),(1.09,.04,'#efd289'),(1.06,.11,'#ffe7a4'),(.965,.27,'#fbe498'),(.93,.39,'#b1b368'),(.935,.7,'#79a346'),(.918,.88,grass),(.87,1,grass)]
    else:
        stages=[(1.1,-.19,'#776862'),(1.065,.22,'#a78872'),(.995,.66,'#aa9484'),(.958,.82,'#95735d'),(.974,.865,'#689445'),(.954,.962,grass),(.907,1,grass)]
    prev=None
    for j,(ratio,t,c) in enumerate(stages):
        ring=[(x+a*ratio,offset+h*(t+(u(-.032,.032) if j<len(stages)-1 else 0)),z+b*ratio) for a,b in P]
        if prev:
            for i in range(n):
                col=tone(c,u(.94,1.04))
                m.face([prev[i-1],prev[i],ring[i]],col)
                m.face([prev[i-1],ring[i],ring[i-1]],tone(col,u(.967,1.03)))
        prev=ring
    for i in range(n):
        m.face([prev[i-1],prev[i],(x,top,z)],tone(grass,u(.985,1.015)))
    for i,(a,b) in enumerate(P):
        if beach and b>-.15*rz and R()<.76:continue
        if not beach and R()<.24:continue
        r=u(.09,.19)*min(rx,rz)
        height=h*u(.36,.79)
        if beach:height*=.34
        k=u(.95,1.07)
        m.ball((x+k*a,offset+h*.16,z+k*b),(r,height,r*.94),pick(stone))
        if R()<.6:rock(m,x+1.12*a,offset+.03,z+1.12*b,r*u(.2,.52))

def pine(m,x,y,z,h):
    m.cyl((x,y,z),h*.058,h*.52,dark,5,h*.035)
    leaf=pick(['#2f895b','#298458','#3f9966','#3e9750','#308168','#216e58'])
    for j in range(3):
        m.cyl((x,y+(.17+j*.215)*h,z),h*(.275-.051*j),(.405+.025*j)*h,tone(leaf,.9+.109*j),7,0)

def bush(m,x,y,z,r):
    m.ball((x,y+r*.28,z),(r,r*u(.68,.96),r),pick(greens))

def oak(m,x,y,z,h,pink=False):
    m.cyl((x,y,z),.074*h,h*.68,dark,7,.042*h)
    leaf=pick(['#f887ad','#ffadc1','#ff97ab']) if pink else pick(['#37894b','#6ba727','#86bc36','#64ac45','#4da340'])
    for i in range(5):
        d=[.29,.24,.29,.26,0][i]
        X=x+h*d*cos(i*1.57);Z=z+h*d*sin(i*1.57)
        if i<4:m.rod((x,y+h*.24,z),(X,y+h*.6,Z),h*.045,dark,5,h*.021)
        r=u(.285,.38)*h
        m.ball((X,y+h*(.89 if i==4 else u(.5,.72)),Z),(r,r*.96,r),tone(leaf,1.13 if i==4 else u(.92,1.09)),2 if i==4 or pink else 1)
        if pink:
            for j in range(10):
                a=j*tau/10
                m.ball((X+r*.88*cos(a),y+h*(.89 if i==4 else .61)+u(-.36,.39)*r,Z+r*.86*sin(a)),(r*.35,r*.29,r*.36),pick(['#ff9ebe','#ffcbd1','#ef789e','#fcacba']))

def palm(m,x,y,z,h):
    prev=(x,y,z)
    for i in range(5):
        j=(i+1)/5
        tip=(x+.16*h*j**2,y+h*.78*j,z-.025*h*j)
        m.rod(prev,tip,h*(.06-.006*i),wood if i%2 else '#ba7743',7,h*(.05-.006*i));prev=tip
    for i in range(10):
        d=i*tau/10; L=u(.46,.62)*h
        def pt(a,b,c):
            return (tip[0]+L*(cos(d)*a-sin(d)*b),tip[1]+L*(c+(.24*a if i%2 else -.14*a)),tip[2]+L*(sin(d)*a+cos(d)*b))
        a=tip;b=pt(.4,0,.28);c=pt(.81,0,.2);e=pt(1,0,-.07)
        color=pick(['#54a137','#52bb43','#8fc52e','#34984b'])
        for s in (-1,1):
            f=pt(.38,.155*s,.16);g=pt(.72,.132*s,.069)
            m.face([a,b,f],color);m.face([b,c,g,f],color);m.face([g,c,e],color)
    for i in range(3):m.ball((tip[0]+.09*i,tip[1]-.056,tip[2]+.09),(.102,)*3,wood)

def path(m,points,w,y):
    for (x,z),(X,Z) in zip(points,points[1:]):
        a=math.atan2(Z-z,X-x)
        m.box(((x+X)/2,y+.012,(z+Z)/2),(math.hypot(X-x,Z-z),.035,w),'#eac577',a)
        m.cyl((X,y,Z),w*.5,.032,'#ecc879',9)
        for j in range(int(math.hypot(X-x,Z-z)*2)):
            t=R()
            m.box((x+t*(X-x)+u(-.15,.15),y+.036,z+t*(Z-z)+u(-.15,.15)),(u(.12,.31),.018,.14),'#ffdf9a',a+u(-.12,.12))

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
        m.box((x,h,z+i*l/n),(w+u(-.035,.035),.14,l/n*.965),pick(['#be7943','#d38a4b','#e5a260','#d79353']))
    for side in [-1,1]:
        xx=x+side*w*.441
        m.box((xx,h-.14,z+l*.5),(.15,.13,l),dark)
        for i in range(int(l)+1):
            zz=z+(l-.16)*i/int(l)
            m.cyl((xx,-.24,zz),.088,h+.56,dark,7)
            m.cyl((xx,h+.18,zz),.098,.085,'#e7ca92',7)
            m.cyl((xx,h+.31,zz),.09,.038,wood,7)
    for i in range(3):
        m.box((x-w*.28+(i%2)*.33,h+.24+.314*(i//2),z+l*.33),(.31,.33,.32),wood if i!=1 else '#b95a2d')
    m.cyl((x+w*.31,h+.07,z+.4*l),.154,.395,'#a46231',8)
    for b in [.13,.36]:m.cyl((x+w*.31,h+b,z+.4*l),.162,.054,slate,8)

def spring(m,x,z,y,r,n=20):
    for i in range(n):
        d=u(.04,.12)
        m.ball((x+u(-r,r),y+d,z+u(-r,r)),(d,d*1.23,d*.93),pick(['#fff6c3','#ec6360','#ffb432','#ffffe5']))

def mill(m):
    m.cyl((0,0,0),1.1,.44,'#a68a74',12,.99)
    m.cyl((0,.43,0),.99,2.68,'#fff2cc',12,.666)
    m.cyl((0,3.08,0),.816,1.1,'#40718b',12,0)
    for h,r in [(.45,1.028),(1.84,.876),(2.96,.745)]:
        m.cyl((0,h,0),r,.11,dark,12)
    m.cyl((0,4.1,0),.064,.31,brass,7,0)
    m.box((0,.51,.934),(.57,1.02,.13),'#215059')
    for i in range(7):
        t=i*tau/7
        m.box((sin(t)*.852,1.47,cos(t)*.852),(.33,.41,.1),wood,-t)
        m.box((sin(t)*.88,1.47,cos(t)*.88),(.23,.31,.1),'#ffd782',-t)
def rotor(m):
    for i in range(4):
        a=i*pi*.5
        def p(r,v=0,z=0):return (r*cos(a)-v*sin(a),r*sin(a)+v*cos(a),z)
        m.rod(p(0),p(2.28),.059,dark,6)
        m.rod(p(.57,.335),p(2.27,.48),.033,wood,5)
        m.face([p(.58),p(2.26),p(2.26,.48),p(.58,.335)],'#fff4d6')
        for j in range(6):
            f=j/5;r=.57+1.7*f
            m.rod(p(r,0,.03),p(r,.36+.12*f,.03),.022,wood,4)
    m.rod((0,0,-.52),(0,0,.14),.21,wood,9)
    m.rod((0,0,.14),(0,0,.24),.142,brass,9,.087)

