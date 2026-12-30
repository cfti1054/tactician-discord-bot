"""Quayside cottages and the lantern tower. Local +Y up, +Z toward the street."""
from math import sin, cos, tau
from random import Random

CHALK = '#fff2da'
OAK = '#955735'
DARK = '#55362c'
NAVY = '#203749'
TEAL = '#187477'
BRASS = '#d99240'
WINDOW = '#ffd782'
LIGHT = '#fff4c3'


def shade(c, amount):
    return '#' + ''.join(f'{min(255, round(int(c[i:i+2], 16)*amount)):02x}' for i in (1, 3, 5))


def house(m, style, roof):
    rng = Random(int(roof[1:], 16) + 171 * style)
    h = (1.08, 1.84, 1.28, 1.75)[style]
    rise = (.81, .78, .82, .94)[style]
    plaster = ('#f0c78e', '#ffefd3', '#ffe4c9', '#ffdfb4')[style]
    shutters = (TEAL, '#33657d', '#478d7d', '#395b6d')[style]
    wood = (OAK, '#693931', '#9f613f', '#95704c')[style]
    width, depth = .95, .739
    peak = h + rise
    tall = style in (1, 3)

    # A common local coordinate system for all four elevations, from street to attic.
    def side(i, x, y, dz):
        z = (width if i % 2 else depth) + dz
        return ((x,y,z), (z,y,-x), (-x,y,-z), (-z,y,x))[i]

    def panel(i,x,y,z,w,b,col):
        q = [(x-w/2,y-b/2), (x+w/2,y-b/2), (x+w/2,y+b/2), (x-w/2,y+b/2)]
        m.face([side(i,u,v,z) for u,v in q], col)

    def beam(i,x,y,z,w,b,d,c):
        m.box(side(i,x,y,z), (w,b,d), c, -tau*i/4)

    def window(i,x,y,shaded=False):
        # Outer lintel, shadow reveal, sash, divided lights and shutter louvers.
        panel(i,x,y,.004,.399,.467,DARK)
        panel(i,x,y,.009,.342,.416,CHALK if style != 1 else '#daac76')
        panel(i,x,y,.014,.293,.362,NAVY)
        panel(i,x,y,.019,.251,.314,WINDOW)
        panel(i,x,y,.022,.251,.11,'#79a1a3')
        panel(i,x,y+.075,.025,.26,.024,DARK)
        panel(i,x,y-.067,.025,.26,.024,DARK)
        panel(i,x,y,.029,.021,.352,DARK)
        if i != 2:
            beam(i,x,y-.237,.037,.442,.059,.13,shade(wood,1.12))
        if i == 0:
            beam(i,x,y+.228,.032,.435,.038,.089,wood)
        if shaded:
            for s in (-1,1):
                u = x + .245*s
                panel(i,u,y,.009,.099,.428,shade(shutters,.75))
                panel(i,u,y,.013,.078,.395,shutters)
                for k in range(6):
                    panel(i,u,y-.15+.06*k,.017,.075,.022,shade(shutters,1.22))

    def planter(x,y,seed):
        m.box((x,y,depth+.104),(.533,.131,.163),'#935036')
        m.box((x,y+.063,depth+.104),(.563,.036,.189),'#df8863')
        for dx in (-.158,.158):
            m.box((x+dx,y-.005,depth+.193),(.03,.139,.019),DARK)
        flowers = ('#f55860','#fff1ce','#ffd255','#ea3d43')
        for j in range(8):
            u,v = x+(j-3.5)*.064, y+rng.uniform(.08,.134)
            z = .856 + .039*(j%2)
            m.ball((u,v,z),(.078,.055,.079),rng.choice(('#356944','#87a741','#467b45')))
            # Fan of petals with a contrasting centre and trailing leaves.
            a = .6*j
            edge = [(u+sin(a+k*tau/6)*.046,v+.052+cos(a+k*tau/6)*.045,z+.054) for k in range(6)]
            m.face(edge[::-1], flowers[(j+seed)%4])
            if j%3==0:
                m.face([(u-.043,v,.944),(u+.022,v,.948),(u+.015,y-.086,.977)],'#5f913a')

    m.box((0,h/2,0),(width*2,h,depth*2),plaster)
    m.box((0,.073,0),(1.97,.146,1.54),'#897b70')
    m.box((0,h-.044,0),(1.956,.106,1.51),DARK)
    if tall:
        m.box((0,.922,0),(1.985,.085,1.54),wood)
        m.box((0,.974,0),(1.954,.028,1.52),shade(wood,1.28))
    for i in range(4):
        half = depth if i%2 else width
        # Stretcher bond in the stone foundations.
        for k in range(7):
            panel(i,half*(2*k-6)/7,.075,.039 if i%2 else .034,
                  2*half/7-.012,.128,shade('#c7ae92',rng.uniform(.85,1.1)))
        if i%2:
            knee = peak-(rise+.048)*depth/.895
            m.face([side(i,-depth,h,0),side(i,depth,h,0),side(i,depth,knee,0),
                    side(i,0,peak,0),side(i,-depth,knee,0)],plaster)
            beam(i,0,h+.341,.018,.056,.762,.055,wood)
            for s in (-1,1):
                m.rod(side(i,.556*s,h,.021),side(i,0,h+.394,.021),.034,wood,4)
            panel(i,0,h+.21,.055,.21,.252,DARK)
            panel(i,0,h+.21,.059,.145,.185,WINDOW)
            panel(i,0,h+.21,.065,.025,.2,wood)
        if i:
            for y in ([.554,1.382] if tall else [.57]):
                for s in (-1,1):
                    window(i,s*(.338 if i%2 else .488),y,i!=2 and style in (0,2))
        if style == 1:
            for sign in (-1,1):
                x = sign*(.635 if i%2 else .915)
                m.rod(side(i,x,.956,.031),side(i,x*.57,1.184,.031),.031,wood,4)
    for sx in (-1,1):
        for sz in (-1,1):
            m.box((width*sx,.5*h,depth*sz),(.081,h,.087),wood)
        if tall:
            beam(0,sx*.313,h*.5,.017,.052,h,.065,wood)
            if style==1:
                m.rod(side(0,sx*.313,.979,.024),side(0,sx*.502,1.174,.024),.035,wood,4)

    # Crown each pan tile along its centre and overlap the preceding course.
    # The visible lip and open shadow line read even at the overview camera.
    for s in (-1,1):
        def p(x,v,dy=0):
            return x,peak-(rise+.048)*v+dy,s*.895*v
        corners = [(-1.076,0),(1.076,0),(1.076,1),(-1.076,1)]
        for dy in (0,-.066):
            m.face([p(x,v,dy) for x,v in corners],shade(roof,.60))
        for a,b in zip(corners,corners[1:]+corners[:1]):
            m.face([p(*a),p(*b),p(*b,-.066),p(*a,-.066)],shade(roof,.73))
        for row in range(6):
            v,w = row/6,(row+1)/6
            left = -1.076
            for col in range(12):
                right = min(1.076,-1.076+(col+1-.5*(row%2))*2.152/11)
                if right-left<.01:
                    break
                tone = shade(roof,rng.uniform(.87,1.095))
                profile = [(left+.003,0),((left+right)*.5,rng.uniform(.016,.025)),(right-.003,0)]
                for (x0,d0),(x1,d1) in zip(profile,profile[1:]):
                    m.face([p(x0,v,.004+d0),p(x0,w,.029+d0),p(x1,w,.029+d1),p(x1,v,.004+d1)],tone)
                    m.face([p(x0,w),p(x1,w),p(x1,w,.029+d1),p(x0,w,.029+d0)],shade(tone,.75))
                left=right
        for x in (-1.077,1.077):
            m.rod(p(x,0,-.009),p(x,1,-.009),.049,CHALK if style!=1 else OAK,4)
        for j in range(8):
            x = (j-3.5)*.264
            m.box((x,h-.123,.818*s),(.067,.096,.159),wood)
        m.rod((-1.06,h-.098,.897*s),(1.06,h-.098,.897*s),.043,'#556465',6)
    for j in range(10):
        x = -1.091 + j*.218
        m.rod((x,peak+.018,0),(x+.225,peak+.018,0),.065,shade(roof,rng.uniform(.95,1.17)),6,.07)
    # Corbelled chimney with chimney pot and dark flue.
    cx = -.636 if style != 2 else .66
    m.box((cx,peak-.077,-.24),(.265,.731,.252),'#a56648')
    m.box((cx,peak+.225,-.24),(.313,.079,.299),'#873b2a')
    m.box((cx,peak+.283,-.24),(.257,.061,.235),'#e7bc91')
    m.box((cx,peak+.316,-.24),(.176,.012,.162),'#322724')
    for j in range(6):
        dx = (.029 if j%2 else -.029)
        panel(0,cx+dx,peak+.146-j*.083,-.851,.181,.062,'#d18c68')
        for sign in (-1,1):
            m.box((cx+.131*sign,peak+.134-j*.08,-.24+dx),(.012,.054,.156),'#c57b57')

    # Front entry, raised door panels, brass fitting and sandstone steps.
    door = -.44 if not tall else 0
    beam(0,door,.478,.028,.478,.851,.069,DARK)
    panel(0,door,.462,.066,.397,.773,shutters)
    panel(0,door,.68,.069,.294,.236,NAVY)
    panel(0,door,.68,.074,.246,.181,WINDOW)
    panel(0,door,.68,.078,.019,.184,DARK)
    for x in (door-.083,door+.083):
        panel(0,x,.326,.07,.131,.29,shade(shutters,.65))
        panel(0,x,.326,.075,.103,.259,shade(shutters,1.10))
    m.ball((door+.141,.466,.841),.03,BRASS)
    m.box((door,.065,.856),(.598,.13,.265),'#d6b28b')
    m.box((door,.128,.815),(.53,.062,.177),'#f1d1a6')
    window(0,.596 if tall else .456,.544,style!=1)
    if tall:
        window(0,-.596,.544,style!=1)
        for dx in (-.611,0,.611):
            window(0,dx,1.37,style==3)
    if style==2:
        # Bakery canvas over two bracketed arms, with a scalloped valance.
        for j in range(11):
            x = -.926+j*.1684
            c = '#df5037' if j%2==0 else '#fff3d2'
            path = [(1.17,.758),(1.077,.893),(1.012,1.038),(.984,1.178)]
            for (y0,z0),(y1,z1) in zip(path,path[1:]):
                m.face([(x,y0,z0),(x+.1684,y0,z0),(x+.1684,y1,z1),(x,y1,z1)],c)
            m.face([(x,.984,1.178),(x,.913,1.178),(x+.042,.873,1.178),
                    (x+.126,.873,1.178),(x+.1684,.913,1.178),(x+.1684,.984,1.178)],c)
        for s in (-1,1):
            m.rod((s*.873,.714,.763),(s*.873,.968,1.168),.024,wood,4)
    if style in (0,2,3):
        x = .31 if style==0 else -.215
        y = h + rise*.285
        m.box((x,y+.135,.394),(.487,.283,.458),plaster)
        m.face([(x-.244,y+.272,.623),(x+.244,y+.272,.623),(x,y+.519,.623)],plaster)
        for s in (-1,1):
            m.face([(x,y+.56,.052),(x,y+.56,.696),(x+s*.315,y+.222,.696),(x+s*.315,y+.222,.052)],shade(roof,.89))
            m.rod((x,y+.56,.696),(x+s*.315,y+.222,.696),.037,CHALK,4)
        panel(0,x,y+.204,-.113,.248,.235,DARK)
        panel(0,x,y+.204,-.107,.18,.177,WINDOW)
        panel(0,x,y+.204,-.101,.025,.186,DARK)
    if style==3:
        # Wrought iron balcony and projecting joists.
        m.box((0,1.09,.869),(1.59,.074,.309),'#d8af82')
        m.box((0,1.346,1.013),(1.62,.035,.036),NAVY)
        for j in range(13):
            m.box((-.78+j*.13,1.228,1.011),(.02,.242,.02),NAVY)
        for s in (-1,1):
            m.box((s*.782,1.347,.884),(.038,.032,.257),NAVY)
            m.rod((s*.716,.893,.764),(s*.716,1.079,.983),.03,wood,4)
    planter(.549 if tall else .43,.224,style)
    if style==1:
        planter(-.59,1.061,3)
    # A brass and glass wall lantern projects just to the left of the door.
    x = door-.286
    m.box((x,.811,.827),(.034,.034,.163),NAVY)
    m.cyl((x,.628,.897),.059,.132,LIGHT,5,.073)
    m.cyl((x,.758,.897),.087,.066,NAVY,5,.022)
    m.cyl((x,.602,.897),.036,.034,BRASS,5,.079)


def lighthouse(m):
    """Sandstone plinth, scarlet tapered tower, lantern gallery and brass finial."""
    red, crimson = '#ef4735', '#b9312e'
    warm, granite = '#fff3de', '#81909a'
    def tier(y,h,r,top,c,n=20):
        m.cyl((0,y,0),r,h,c,n,top)

    rng = Random(1773)

    def radial(angle,y,r):
        return (sin(angle)*r, y, cos(angle)*r)

    def bond(bottom,top,lower,upper,color,rows,stones):
        # Each painted course projects over darker mortar, with a fine bevel
        # catching the sun and a half-brick offset between successive rows.
        tier(bottom,top-bottom,lower-.018,upper-.018,shade(color,.76),32)
        for j in range(rows):
            y = bottom+(top-bottom)*j/rows
            z = bottom+(top-bottom)*(j+1)/rows
            r = lower+(upper-lower)*j/rows
            t = lower+(upper-lower)*(j+1)/rows
            for k in range(stones):
                a = (k+.5*(j%2))*tau/stones+.18
                b = a+tau/stones-.005
                d = rng.uniform(.002,.008)
                c = shade(color,rng.uniform(.927,1.025))
                foot = [radial(i,y+.002,r+d) for i in (a,b)]
                head = [radial(i,z-.009,t+d+.001) for i in (a,b)]
                lip = [radial(i,z-.003,t+d-.011) for i in (a,b)]
                m.face([*foot,*reversed(head)],c)
                m.face([*head,*reversed(lip)],shade(c,1.04))
                for i,p,q in zip((a,b),foot,head):
                    m.face([p,q,radial(i,z-.006,t-.038),radial(i,y+.003,r-.038)],shade(c,.77))

    bond(0,.145,1.066,1.026,granite,1,26)
    bond(.145,.258,1.004,.978,'#bcc0bc',1,24)
    tier(.258,.063,.945,.945,NAVY)
    def radius(y):
        return .903-(y-.32)*.082

    stripes = [.32,1.41,2.17,3.15,3.93,4.54]
    for i,(bottom,top) in enumerate(zip(stripes,stripes[1:])):
        bond(bottom,top,radius(bottom),radius(top),red if i%2 else warm,
             [6,4,5,4,3][i], [24,22,20,18,16][i])
    for y in [1.412,3.152]:
        tier(y,.044,radius(y)+.022,radius(y)+.019,crimson)

    # Inset frames and sloped stone sills on all sides of the tower.
    def panel(angle,y,w,h,distance,color):
        def point(u,v):
            r = radius(y+v) + distance
            return (sin(angle)*r+u*cos(angle),y+v,cos(angle)*r-u*sin(angle))
        m.face([point(a*w/2,b*h/2) for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))],color)
    for i in range(4):
        angle = .25*tau*i+.174
        for offset,y in ((.52,1.004),(0,1.784),(-.44,2.671),(.12,3.554),(.67,4.226)):
            if not i and y < 1.1:
                continue
            a = angle+offset
            panel(a,y,.258,.373,.015,shade('#e3bb85',.91))
            panel(a,y,.223,.336,.021,NAVY)
            panel(a,y,.159,.263,.031,WINDOW)
            panel(a,y,.16,.056,.034,'#8aafba')
            panel(a,y,.183,.024,.037,NAVY)
            panel(a,y,.023,.28,.039,NAVY)
            m.box(radial(a,y+.179,radius(y)+.016),(.273,.055,.093),CHALK,-a)
            m.box(radial(a,y-.179,radius(y)+.035),(.308,.052,.124),granite,-a)
    a = .233
    for side in (-1,1):
        m.box(radial(a+side*.302,.745,.868),(.076,.968,.102),granite,-a)
    for j in range(11):
        q=tau*j/22
        foot=radial(a,1.198,.872)
        m.box((foot[0]+.295*cos(q)*cos(a),1.189+.27*sin(q),
               foot[2]-.295*cos(q)*sin(a)),(.083,.101,.094),'#d5bd9c',-a)
    panel(a,.791,.554,.931,.018,DARK)
    panel(a,.762,.462,.89,.026,TEAL)
    panel(a,1.01,.3,.236,.031,NAVY)
    panel(a,1.01,.232,.166,.037,WINDOW)
    panel(a,.612,.319,.364,.033,'#11656f')
    m.ball(radial(a+.18,.813,.946),(.045,.046,.044),BRASS)
    for j in range(3):
        m.box(radial(a,.06+.105*j,1.254-.167*j),(.72,.117,.233),'#b9ab98',-a)

    # Cantilevered upper gallery.
    tier(4.534,.109,.602,.749,NAVY)
    tier(4.643,.145,.75,.958,CHALK)
    tier(4.788,.093,.986,.986,NAVY)
    tier(4.881,.046,.964,.964,BRASS)
    for i in range(12):
        a,b = tau*i/12,tau*(i+1)/12
        m.rod(radial(a,4.92,.91),radial(a,5.33,.91),.025,NAVY,4)
        for y,r,c in ((5.105,.014,NAVY),(5.315,.026,NAVY)):
            m.rod(radial(a,y,.91),radial(b,y,.91),r,c,4)
        if i%2 == 0:
            m.rod(radial(a,4.36,.552),radial(a,4.816,.863),.05,NAVY,4)
    tier(4.927,.171,.616,.603,red,12)
    tier(5.098,.07,.647,.647,NAVY,12)
    tier(5.168,.682,.548,.548,LIGHT,12)
    for i in range(12):
        a=tau*i/12
        m.rod(radial(a,5.162,.55),radial(a,5.86,.55),.036,NAVY,5)
    for y in (5.245,5.307,5.722,5.784):
        tier(y,.018,.556,.556,'#efae42',12)
    tier(5.47,.035,.564,.564,BRASS,12)
    tier(5.85,.094,.644,.644,NAVY,12)
    tier(5.944,.063,.756,.756,crimson)
    tier(6.007,.278,.755,.361,red)
    tier(6.285,.12,.361,.12,red)
    tier(6.405,.113,.101,.063,NAVY,10)
    m.ball((0,6.524,0),(.089,.107,.089),BRASS)
    for i in range(12):
        a=tau*i/12
        m.rod(radial(a,6.002,.754),radial(a,6.29,.365),.012,'#b6402f',4)
        m.rod(radial(a,6.29,.365),radial(a,6.407,.119),.012,'#b6402f',4)
