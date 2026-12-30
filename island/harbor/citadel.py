"""The hilltop keep and the red footbridge. Geometry uses local Y up, +Z seaward."""

from math import cos, pi, sin, tau
from random import Random


LIMESTONE = '#f0d6ae'
ASHLAR = ('#e9cca3', '#e9cfab', '#f3d7b1', '#f4deb8', '#e5c6a1', '#edd1ac')
CAP = '#fff0cc'
SAND = '#cc9368'
PLINTH = '#967664'
SLATE = '#235278'
RIDGE = '#428799'
INK = '#18334a'
GILT = '#f6b543'
EMIT = '#ffd782'
CRIMSON = '#c73638'


def _arch(m, point, width, height, depth, color):
    """The point function places each arched panel on a flat wall or turret tangent."""
    r = width / 2
    pts = [point(-r, 0, depth), point(r, 0, depth)]
    for i in range(9):
        pts.append(point(r*cos(i*pi/8), height-r+r*sin(i*pi/8), depth))
    m.face(pts, color)


def _lancet(m, x, y, z, angle, w, h, plain=False):
    s, c = sin(angle), cos(angle)

    def p(a, b, d):
        return (x+a*c+d*s, y+b, z-a*s+d*c)

    def strip(a, b, width, height, depth, color):
        m.face([p(a+dx*width, b+dy*height, depth)
                for dx, dy in ((-.5, 0), (.5, 0), (.5, 1), (-.5, 1))], color)

    if not plain:
        _arch(m, p, w*1.45, h+.046, .004, CAP)
    _arch(m, p, w, h, .012, INK)
    _arch(m, p, w*.61, h*.84, .018, EMIT)
    if plain:
        return
    strip(0, 0, w*.10, h*.86, .021, INK)
    strip(0, h*.56, w*.78, h*.054, .023, INK)
    m.box(p(0, -.014, 0), (w*1.5, .059, .16), SAND, -angle)
    m.box(p(0, .012, .021), (w*1.46, .032, .15), CAP, -angle)


def _pennon(m, x, y, z, size):
    """Folded swallowtail with a separate gilt selvedge and a trailing point."""
    m.cyl((x, y, z), .027*size, .92*size, INK, 7, .016*size)
    m.ball((x, y+.93*size, z), .059*size, GILT)
    prev = None
    for j in range(10):
        u = j/9
        row = []
        for v in (0, .11, .89, 1):
            a = u*(1.29-.18*v-.28*(1-abs(2*v-1))*u**5)
            b = .84-.41*v+.072*sin(u*6.1)-.056*u
            row.append((x+size*a, y+size*b, z+size*(.06*sin(10*u+v)+.07*u)))
        if prev:
            for k in range(3):
                m.face([prev[k],row[k],row[k+1],prev[k+1]],
                       GILT if k != 1 else ('#fb4a32' if j in (1,2,6,7,8) else CRIMSON))
        prev = row


def _tower(m, x, z, radius, height, crown, rng, royal=False, small=False):
    n = 12 if small else (20 if royal else 16)
    r, h = radius, height

    def point(a, y, dist):
        return (x+dist*sin(a), y, z+dist*cos(a))

    def ring(y, scale):
        return [point(i*tau/n, y, r*scale) for i in range(n)]

    previous = ring(-.10, 1.19)
    m.face(previous[::-1], PLINTH)

    def course(y, scale, color):
        nonlocal previous
        current = ring(y, scale)
        for i in range(n):
            m.face([previous[i-1], previous[i], current[i], current[i-1]],
                   color if isinstance(color, str) else rng.choice(color))
        previous = current

    course(h*.09,1.12,PLINTH)
    course(h*.10,1.13,SAND)
    course(h*.13,1.04,'#e4c8ab')
    course(h*.15,1.0,CAP)
    rows = 3 if small else int(h/.155)
    for i in range(1, rows+1):
        course(h*(.15+.715*i/rows),1.0,ASHLAR)
    # Projecting machicolations cast a deeply scalloped shadow below the eaves.
    course(h*.876,1.062,SAND)
    course(h*.90,1.09,PLINTH)
    course(h*.936,1.112,LIMESTONE)
    course(h*.99,1.112,ASHLAR)
    course(h,1.151,CAP)
    if not small:
        for i in range(n):
            a = (i+.5)*tau/n
            m.box(point(a,.875*h,r*1.02), (r*.158,.105*h,r*.16), LIMESTONE, -a)
        for y in (.226*h,.558*h):
            m.cyl((x,y,z),r*1.028,.041,SAND,n)
            m.cyl((x,y+.041,z),r*1.047,.027,CAP,n,r*1.029)
    for i in range(0,n,2):
        a = (i+.5)*tau/n
        X, Y, Z = point(a,.629*h,r*cos(pi/n))
        _lancet(m, X,Y,Z,a,r*.337,h*.178,small)
        if not small:
            X, Y, Z = point(a,.322*h,r*cos(pi/n))
            _lancet(m,X,Y,Z,a,r*.21,h*.145,True)

    # Flared slate spire, lifted eaves and descending courses of overlapping tiles.
    course(h+.05,1.29,INK)
    course(h+.094,1.29,GILT if royal else SLATE)
    course(h+.11,1.235,INK)
    tile_rows = 5 if small else (13 if royal else 10)
    for i in range(1,tile_rows+1):
        f = i/tile_rows
        y = h+.11+(crown-.11)*f
        w = .056+1.179*(1-f)**1.46
        course(y,w,('#2a6385','#295d81','#31718c','#306688') if i>1 else RIDGE)
        if i<tile_rows and not small:
            course(y+.006,w+.033,INK)
            course(y+.025,w+.033,'#427f99')
    course(h+crown+.087,.096,GILT)
    course(h+crown+.114,.047,GILT)
    m.face(previous,GILT)
    m.ball((x,h+crown+.158,z),r*.109,GILT)
    for i in range(0,n,4 if not small else 6):
        a = (i+.5)*tau/n
        if not small:
            # Copper eyebrow dormers on the lower skirt.
            dist = r*.905
            foot = h+.112*crown
            X,Y,Z = point(a,foot,dist)
            m.box((X,Y+r*.15,Z),(.30*r,.34*r,.32*r),LIMESTONE,-a)
            def gable(dx,dy,d):
                return (X+r*(dx*cos(a)+d*sin(a)),Y+r*dy,Z+r*(d*cos(a)-dx*sin(a)))
            m.face([gable(-.155,.31,.161),gable(.155,.31,.161),gable(0,.546,.161)],CAP)
            for side in (-.195,.195):
                m.face([gable(0,.546,.21),gable(side,.294,.21),gable(side,.294,-.32),gable(0,.546,-.32)],INK)
            _arch(m,gable,.164,.282,.169,INK)
            _arch(m,gable,.089,.226,.177,EMIT)
    if royal and not small:
        _pennon(m,x,h+crown+.16,z,1.09)
    else:
        m.cyl((x,h+crown+.14,z),.034,.31,GILT,7,0)


def _gate(m):
    # Gatehouse projects forward from the curtain. The stairs stop at the cascade.
    m.box((0,1.28,.86),(1.57,2.7,.79),LIMESTONE)
    for side in (-1,1):
        m.box((side*.719,1.21,1.268),(.14,2.52,.15),SAND)
        for j in range(13):
            m.box((side*.719,.114+j*.19,1.281),(.177 if j%2 else .215,.181,.17),
                  CAP if j%2 else '#e9c59b')
    def front(u,v,d):
        return u,v+.219,1.259+d
    _arch(m,front,1.172,1.431,.015,SAND)
    _arch(m,front,.978,1.329,.026,INK)
    _arch(m,front,.831,1.237,.034,'#295561')
    for i in range(-3,4):
        m.box((i*.107,.70,1.299),(.092,.95,.015),'#32606a' if i%2 else '#296272')
    for y in (.38,.889,1.111):
        m.box((0,y,1.321),(.796,.047,.043),INK)
    for side in (-1,1):
        m.ball((side*.107,.749,1.349),.041,GILT)
        m.box((side*.544,.623,1.302),(.112,.824,.122),CAP)
    for j in range(11):
        a,b = (j+.035)*pi/11,(j+.965)*pi/11
        def arch(t,r):
            return (r*cos(t),1.033+r*sin(t),1.351)
        outer = .677 if j==5 else .614
        m.face([arch(a,.485),arch(a,outer),arch(b,outer),arch(b,.485)],CAP if j%2 else '#e5ba93')
    for i in range(4):
        m.box((0,.178-.059*i,1.408+.117*i),(1.29+.092*i,.112,.198),ASHLAR[i])
    # Sun clock with spokes set into the central stepped gable.
    for z,r,c in ((1.256,.391,SAND),(1.293,.34,GILT),(1.33,.307,INK)):
        m.rod((0,2.1,z),(0,2.1,z+.043),r,c,20)
    for j in range(12):
        a = tau*j/12
        m.box((.24*cos(a),2.1+.24*sin(a),1.38),(.035,.046,.018),CAP)
    for b,c in ((.117,.149),(-.154,.069)):
        m.rod((0,2.1,1.395),(b,2.1+c,1.395),.019,GILT,5)
    m.ball((0,2.1,1.413),.042,GILT)
    for i in range(5):
        m.box((0,2.67+.139*i,.89),(1.66-.321*i,.143,.84),ASHLAR[i])
        m.box((0,2.739+.139*i,.89),(1.714-.321*i,.045,.883),CAP)
    m.cyl((0,3.31,1.184),.038,.285,GILT,6)
    m.ball((0,3.603,1.184),.065,GILT)


def keep(m, small=False):
    rng = Random(379)
    m.box((0,1.058,0),(3.46,2.215,1.959),LIMESTONE)
    m.box((0,.126,0),(3.59,.367,2.078),PLINTH)
    m.box((0,.322,0),(3.604,.081,2.094),CAP)
    for y,w,c in ((1.918,.061,SAND),(2.009,.135,PLINTH),(2.1,.087,CAP),(2.197,.132,LIMESTONE)):
        m.box((0,y,0),(3.63,w,2.107),c)
    for i in range(-5,6):
        for side in (-1,1):
            m.box((i*.316,2.36,.977*side),(.20,.26,.18),LIMESTONE)
            m.box((i*.316,2.502,.977*side),(.227,.052,.222),CAP)
    for x in (-1.01,1.01):
        _lancet(m,x,.861,.982,0,.196,.73,small)
        _lancet(m,x,.861,-.982,pi,.193,.73,small)
    _gate(m)
    _tower(m,-.486,-.543,.814,4.424,2.417,rng,True,small)
    _tower(m,1.151,-.737,.53,3.79,1.97,rng,False,small)
    _tower(m,-1.637,.574,.522,2.468,1.585,rng,False,small)
    _tower(m,1.598,.615,.601,2.965,1.753,rng,False,small)
    if not small:
        _tower(m,-1.585,-.745,.41,3.135,1.364,rng)
        _pennon(m,1.151,5.96,-.737,.674)
        for side in (-1,1):
            for i in range(4):
                x = side*(.839+i*.082)
                for j in range(rng.randint(3,9)):
                    m.ball((x+rng.uniform(-.05,.05),1.96-.09*j,1.034+rng.uniform(0,.051)),
                           (.078,.107,.069),rng.choice(('#42754d','#628337','#739441')))


def bridge(m,x,z,y,span):
    rng = Random(925)
    def p(t,h=0,d=0):
        return (x+(t-.5)*span,y+.292*sin(pi*t)+h,z+d)
    for i in range(21):
        a,b = i/21, (i+1)/21
        A,B = [[p(t,h,d) for t,d in ((a,-.429),(a,.429),(b,.429),(b,-.429))]
               for h in (-.089,.014)]
        m.join(A,B,'#75371f')
        m.face(B,rng.choice(('#ca6d3a','#cb814b','#d89159','#dc9452')))
        m.face(A[::-1],'#673322')
    for side in (-1,1):
        d = .413*side
        for i in range(20):
            a,b = i/20, (i+1)/20
            for offset,h,w,c in ((d,-.159,.179,'#862e20'),(d,-.049,.063,'#eb552b'),
                                 (d,.135,.041,'#c9402d'),(d,.352,.064,'#f24c28')):
                A,B = [[p(t,h+dy*w,offset+dz*.043) for dy,dz in ((-.5,-1),(.5,-1),(.5,1),(-.5,1))]
                       for t in (a,b)]
                m.join(A,B,c)
            m.box(p(a,.227,d),(.024,.224,.038),'#93251b')
        for j in range(5):
            t = j/4
            m.box(p(t,.148,d),(.104,.66,.114),'#b12c20')
            m.box(p(t,.439,d),(.142,.056,.145),INK)
            m.box(p(t,.467,d),(.123,.028,.124),GILT)
            if j in (0,4):
                m.box(p(t,-.181,d),(.328,.462,.304),PLINTH)
                m.box(p(t,.027,d),(.35,.097,.335),LIMESTONE)
                m.cyl(p(t,.501,d),.107,.166,EMIT,6)
                m.cyl(p(t,.481,d),.136,.036,INK,6)
                m.cyl(p(t,.658,d),.146,.129,INK,6,.016)
                for i in range(6):
                    a=tau*i/6
                    X,Y,Z=p(t,.504,d)
                    m.cyl((X+.106*cos(a),Y,Z+.106*sin(a)),.011,.167,INK,4)
                m.ball(p(t,.796,d),.035,GILT)
            else:
                m.ball(p(t,.522,d),.054,GILT)
