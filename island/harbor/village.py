"""Coastal houses and a striped lantern tower, local +Y up and +Z toward the quay."""
from math import sin, cos, tau
from random import Random

CHALK = '#fff1cf'
OAK = '#925534'
DARK = '#61382d'
NAVY = '#244055'
TEAL = '#1b858a'
BRASS = '#e69b3a'
WINDOW = '#ffd782'
LIGHT = '#fff4c3'


def shade(c, amount):
    return '#' + ''.join(f'{min(255, round(int(c[i:i+2], 16)*amount)):02x}' for i in (1, 3, 5))


def house(m, style, roof):
    rng = Random(103 + style)
    h = (1.08, 1.84, 1.28, 1.75)[style]
    rise = (.81, .78, .82, .94)[style]
    plaster = ('#ffedcc', '#f6dcae', '#fff3d6', '#ffe3ae')[style]
    shutters = (TEAL, '#2e6c86', '#509d87', '#345574')[style]
    width, depth = .95, .739
    peak = h + rise

    def wall(p, size, c, side=1):
        # A small flat piece of painted trim, visible from the street or the back.
        x,y,z = p
        a,b = size[0]/2, size[1]/2
        m.face([(x-a,y-b,z*side), (x+a,y-b,z*side), (x+a,y+b,z*side), (x-a,y+b,z*side)], c)

    def timber(a, b, r=.035, c=OAK):
        m.rod(a,b,r,c,4)

    def window(x, y, shutters_on=True, side=1):
        z = depth
        wall((x,y,z+.007),(.36,.436),DARK,side)
        wall((x,y,z+.012),(.282,.36),WINDOW,side)
        wall((x,y,z+.017),(.027,.375),OAK,side)
        wall((x,y+.024,z+.018),(.295,.026),OAK,side)
        if not shutters_on:
            return
        for s in (-1,1):
            wall((x+s*.238,y,z+.011),(.108,.425),shutters,side)
            for v in (-.127,.127):
                wall((x+s*.238,y+v,z+.015),(.108,.037),shade(shutters,.74),side)
        m.box((x,y-.23,(z+.056)*side),(.442,.068,.128),OAK)

    m.box((0,h/2,0),(width*2,h,depth*2),plaster)
    m.box((0,.073,0),(1.97,.146,1.54),'#988780')
    m.box((0,h-.045,0),(1.956,.114,1.51),DARK)
    if style in (1,3):
        m.box((0,.948,0),(1.985,.085,1.54),OAK if style == 1 else '#e3b878')
    for s in (-1,1):
        x = width*s
        m.face([(x,h,-depth),(x,h,depth),(x,peak,0)],plaster)
        for sign in (-1,1):
            m.box((x,.5*h,sign*depth),(.075,h,.075),DARK if style==1 else '#dba778')
        # Painted gable end, small loft opening, and side windows.
        timber((x,h,0),(x,peak-.014,0),.042)
        for v in (-1,1):
            timber((x,h+.03,.45*v),(x,h+.34,0),.036)
        for y in ([.59,1.38] if style in (1,3) else [.59]):
            for dz in (-.338,.338):
                for front,ww,hh,color in [(.007,.38,.418,DARK),(.012,.30,.34,WINDOW),
                                           (.017,.026,.35,OAK),(.019,.31,.024,OAK)]:
                    px = x+s*front
                    m.face([(px,y+dy*hh/2,dz+t*ww/2) for dy,t in [(-1,-1),(-1,1),(1,1),(1,-1)]],color)
        if style==1:
            m.box((s*.326,h*.5,depth),(.063,h,.056),OAK)
            timber((s*.326,.992,depth+.02),(s*.542,1.169,depth+.02),.033)
            timber((s*.926,.992,depth+.02),(s*.716,1.169,depth+.02),.033)
    for y in ([.57,1.35] if style in (1,3) else [.57]):
        for dx in (-.48,.48):
            window(dx,y,False,-1)

    # Both slopes have staggered, lightly varied baked clay tiles with darkened eaves.
    for s in (-1,1):
        def point(u,v,dy=0):
            return (u,peak-rise*v+dy,.895*s*v)
        corners = [(-1.076,0),(1.076,0),(1.076,1),(-1.076,1)]
        m.face([point(u,v,-.056) for u,v in corners],shade(roof,.67))
        for a,b in zip(corners,corners[1:]+corners[:1]):
            m.face([point(*a),point(*b),point(*b,-.056),point(*a,-.056)],shade(roof,.72))
        for row in range(5):
            start = -1.076
            for col in range(10):
                end = min(1.076,-1.076+(col+1-.5*(row%2))*2.152/9)
                if end <= start:
                    break
                m.face([point(start,row/5),point(end,row/5),point(end,(row+1)/5,.017),point(start,(row+1)/5,.017)],
                       shade(roof,rng.uniform(.93,1.065)))
                start = end
            m.face([point(-1.076,(row+1)/5),point(1.076,(row+1)/5),
                    point(1.076,(row+1)/5,.017),point(-1.076,(row+1)/5,.017)],shade(roof,.72))
        for u in (-1.077,1.077):
            timber(point(u,0,-.012),point(u,1,-.012),.043,CHALK if style!=1 else OAK)
    timber((-1.093,peak+.015,0),(1.093,peak+.015,0),.068,shade(roof,1.08))

    # Chimney with corbelled crown and soot-dark flue.
    cx = -.636 if style != 2 else .66
    m.box((cx,peak-.077,-.24),(.265,.731,.252),'#e7bb94')
    m.box((cx,peak+.22,-.24),(.313,.079,.299),'#aa5437')
    m.box((cx,peak+.259,-.24),(.176,.034,.162),DARK)
    for dx,y in ((-.046,.08),(.049,-.03),(-.054,-.098)):
        wall((cx+dx,peak+y,-.11),(.121,.052),'#c88058')

    # Quayside door with carved upper panel, brass knob and sandstone steps.
    doorway = -.44 if style in (0,2) else 0
    wall((doorway,.482,.759),(.492,.856),DARK)
    wall((doorway,.466,.764),(.407,.78),shutters)
    wall((doorway,.68,.769),(.294,.234),NAVY)
    wall((doorway,.68,.773),(.237,.16),WINDOW)
    wall((doorway,.68,.777),(.022,.16),DARK)
    wall((doorway,.327,.778),(.301,.302),shade(shutters,.82))
    m.ball((doorway+.144,.426,.792),(.041,.041,.041),BRASS)
    m.box((doorway,.068,.856),(.594,.136,.265),'#e7c59d')
    window(.492 if doorway else .596,.544,style!=1)
    if style in (1,3):
        window(-.596,.544,style!=1)
        for dx in (-.611,0,.611):
            window(dx,1.396,style==3)
    if style == 2:
        # Striped bakery canvas with valance and two timber arms.
        for i in range(9):
            x = -.926 + i*.206
            c = '#e35b41' if i%2==0 else '#fff6ce'
            m.face([(x,1.184,.758),(x+.206,1.184,.758),(x+.206,.984,1.178),(x,.984,1.178)],c)
            wall((x+.103,.944,1.178),(.206,.08),c)
            m.face([(x,.904,1.178),(x+.103,.855,1.178),(x+.206,.904,1.178)],c)
        for s in (-1,1):
            timber((s*.873,.714,.763),(s*.873,.968,1.168),.028)
    if style in (0,2,3):
        # Gabled dormer above the eave.
        x = .285 if style==0 else -.213
        y = h + rise*.32
        m.box((x,y+.144,.394),(.5,.294,.458),plaster)
        m.face([(x-.25,y+.287,.623),(x+.25,y+.287,.623),(x,y+.549,.623)],plaster)
        for s in (-1,1):
            m.face([(x,y+.594,.029),(x,y+.594,.696),(x+s*.325,y+.258,.696),(x+s*.325,y+.258,.029)],shade(roof,.85))
            timber((x,y+.594,.696),(x+s*.325,y+.258,.696),.037,CHALK)
        wall((x,y+.193,.632),(.248,.244),DARK)
        wall((x,y+.193,.638),(.18,.188),WINDOW)
        wall((x,y+.193,.645),(.025,.19),DARK)
    # Small planter with painted flowers.
    x = .55
    m.box((x,.294,.846),(.566,.152,.177),'#b56042')
    m.box((x,.36,.846),(.609,.05,.199),OAK)
    m.box((x,.403,.864),(.562,.071,.164),'#599440')
    for i in range(5):
        wall((x+.113*(i-2),.401+.028*(i%2),.955),(.079,.074),('#ff6971','#f8c13e','#fff2cd')[i%3])


def lighthouse(m):
    """Sandstone plinth, scarlet tapered tower, lantern gallery and brass finial."""
    red, crimson = '#ef4735', '#b9312e'
    warm, granite = '#fff3de', '#81909a'
    def tier(y,h,r,top,c,n=20):
        m.cyl((0,y,0),r,h,c,n,top)

    tier(0,.145,1.066,1.026,granite)
    tier(.145,.113,1.004,.978,'#bcc0bc')
    tier(.258,.063,.945,.945,NAVY)
    def radius(y):
        return .903-(y-.32)*.082

    stripes = [.32,1.41,2.17,3.15,3.93,4.54]
    for i,(bottom,top) in enumerate(zip(stripes,stripes[1:])):
        tier(bottom,top-bottom,radius(bottom),radius(top),red if i%2 else warm)
    for y in [1.412,3.152]:
        tier(y,.044,radius(y)+.022,radius(y)+.019,crimson)

    def radial(angle,y,r):
        return (sin(angle)*r, y, cos(angle)*r)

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
            panel(a,y,.235,.349,.013,NAVY)
            panel(a,y,.145,.253,.02,WINDOW)
            panel(a,y,.177,.027,.026,NAVY)
            m.box(radial(a,y-.179,radius(y)+.035),(.308,.052,.124),granite,-a)
    a = .233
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
    tier(5.47,.035,.564,.564,BRASS,12)
    tier(5.85,.094,.644,.644,NAVY,12)
    tier(5.944,.063,.756,.756,crimson)
    tier(6.007,.278,.755,.361,red)
    tier(6.285,.12,.361,.12,red)
    tier(6.405,.113,.101,.063,NAVY,10)
    m.ball((0,6.524,0),(.089,.107,.089),BRASS)
