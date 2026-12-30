"""Treasure fleets, armoured longships and the transition to steam, levels 11–15.

The bow points along X. Hull stations, masts, and deck fittings share the
same water datum as the original harbour fleet.
"""
from math import cos, sin, pi, tau


GOLD = '#eab351'
GILT = '#ffe49c'
OAK = '#81422b'
TEAK = '#c88047'
CEDAR = '#532e29'
ROPE = '#463438'
VARNISH = '#9b362b'
NAVY = '#1e344e'
IRON = '#374d65'
STEEL = '#627f93'
GLASS = '#306683'
LAMP = '#ffd782'
IVORY = '#fff1cc'
SNOW = '#eef8ff'
BRONZE = '#b36539'


def _line(m, points, r, color, n=4):
    for a, b in zip(points, points[1:]):
        m.rod(a, b, r, color, n)


def _hull(m, color, length, beam, height, aft, fore, kind='wood'):
    """Swept planking and a recessed deck, with a separate metal waterline."""
    is_steel = kind == 'steel'
    viking = kind == 'long'
    stations = [(-1, .035 if viking else .61), (-.88, .39 if viking else .88),
                (-.66, .73 if viking else .98), (-.33, .96), (0, 1),
                (.36, .96), (.63, .8), (.84, .48), (1, .018)]
    profile = [(x*length, (aft if x<0 else fore)*x**4, w*beam)
               for x, w in stations]
    profile += [(x, y, -z) for x, y, z in reversed(profile)]
    rings = [
        (-.22, .73, .7, .0, NAVY if is_steel else CEDAR),
        (-.03, .91, .91, .0, '#a54335'),
        (.11, .98, .96, .14, '#b74437' if is_steel else OAK),
        (.15, .99, .97, .22, GILT),
        (.52, 1, .99, .68, NAVY if not viking else OAK),
        (.57, 1.017, .99, .7, STEEL if is_steel else GOLD),
        (.91, 1, 1, .95, color),
        (1, 1.014, 1, 1, SNOW if is_steel else GILT),
        (1, .93, .97, 1, IRON if is_steel else TEAK),
        (.81, .91, .96, .81, NAVY if is_steel else CEDAR),
    ]
    previous = None
    for h, width, rake, curve, paint in rings:
        ring = [(x*rake, (height*h if h>0 else h)+curve*y, z*width)
                for x, y, z in profile]
        if previous is None:
            m.face(ring[::-1], paint)
        else:
            m.join(previous, ring, paint)
        previous = ring
    deck = height*.81
    # Pair corresponding port/starboard stations instead of making a
    # single nonplanar polygon at the raised ends.
    for i in range(1, len(stations)):
        m.face([ring[i-1], ring[i], ring[-i-1], ring[-i]], STEEL if is_steel else TEAK)
    return deck


def _pennant(m, x, y, length, color):
    # Cloth bent away from the mast, split into two flying tails.
    a, b = (x, y, 0), (x, y-.16, 0)
    c, d = (x-length*.5, y+.045, .065), (x-length*.5, y-.115, .065)
    m.face([a, b, d, c], color)
    m.face([c, d, (x-length, y-.105, -.05)], color)
    m.face([c, (x-length, y-.015, -.05), (x-.69*length, y-.128, .02)], color)
    m.ball((x, y+.025, 0), .045, GOLD)


def _eye(m, p, sign, r, iris=LAMP):
    x, y, z = p
    m.rod((x,y,z), (x,y,z+sign*.031), r, GOLD, 8)
    m.rod((x,y,z+sign*.031), (x,y,z+sign*.043), r*.66, iris, 8)


def _treasure(m, color):
    dark = '#164750'
    deck = _hull(m, color, 1.41, .54, .47, .28, .14)
    # A pair of swept hip roofs overlooking the wake.
    for tier, (x, y, w, d) in enumerate([(-1, .52, .385, .417), (-1.08, .97, .252, .275)]):
        m.box((x,y+.177,0), (w*1.7,.365,d*1.75), VARNISH)
        for s in (-1,1):
            for k in (-1,0,1):
                m.box((x+k*w*.5,y+.213,s*d*.88), (w*.34,.159,.025), LAMP)
            m.box((x-w*.86,y+.21,s*d*.39), (.03,.145,d*.48), LAMP)
        for s in (-1,1):
            def eave(k, t):
                return (x+w*k*(1-.34*t), y+.386+.158*t+.105*k*k*(1-t)**2,
                        s*d*(1.16-t))
            for j in range(6):
                a, b = j/3-1, (j+1)/3-1
                m.face([eave(a,0),eave(b,0),eave(b,1),eave(a,1)], dark)
                m.rod(eave(a,0),eave(b,0),.022,GOLD,4)
                m.rod(eave(a,0),eave(a,1),.013,color,3)
            if tier == 0:
                for k in (-1,1):
                    u, v, z = eave(k,0)
                    m.cyl((u,v-.225,z),.013,.23,GOLD,4)
                    m.ball((u,v-.18,z),(.073,.098,.073), '#ec4a2e')
                    m.cyl((u,v-.327,z),.018,.058,GOLD,4)
        m.box((x,y+.54,0),(w*1.68,.046,d*.41),GILT)
    # Three different sizes of fluted fan sail. The trailing leech is
    # scalloped between bamboo battens and the stripes follow the camber.
    for x, low, top, width, rows in [(-.72,1.54,2.54,.66,5),
                                    (.08,.93,2.98,.96,7),(.958,.78,2.25,.84,5)]:
        m.cyl((x,deck,0), .046, top-deck, CEDAR, 7, .026)
        m.cyl((x,top-.228,0), .047, .065, GOLD, 6)
        _pennant(m,x,top-.012,.39,'#e95634')
        for s in (-1,1):
            m.rod((x,top-.26,0),(x+.16,.49,s*.38),.009,ROPE,3)

        def panel(t, u):
            chord = width*(.64+.42*sin(pi*(.09+t*.878)))
            sweep = (u-.715)*chord
            return (x+sweep-.155*t+.033*sin(pi*u),
                    low+(top-.255-low)*t+(.218+.045*sin(pi*t))*(.66-u)-.095*sin(pi*u),
                    -.59*sweep+.16*sin(pi*u)+.04*sin(pi*t*rows))

        for j in range(rows):
            for k in range(6):
                u, v = k/6, (k+1)/6
                for h in (0,.5):
                    a, b = (j+h)/rows, (j+h+.5)/rows
                    dye = color if k in (1,2,3,4) else dark
                    if j==0 and not h:
                        dye = GOLD
                    m.face([panel(a,u),panel(a,v),panel(b,v),panel(b,u)],dye)
        for j in range(rows+1):
            _line(m,[panel(j/rows,k/4) for k in range(5)],.014, GILT if j%2==0 else GOLD,3)
    for s in (-1,1):
        _eye(m,(1.204,.417,.245*s),s,.074,NAVY)
        _line(m,[(.47,.51,.49*s),(.89,.576,.398*s),(1.32,.735,.147*s),
                 (1.51,.86,.041*s)],.033,VARNISH)
        m.ball((1.52,.87,.05*s),.055,GOLD)
    m.rod((.94,.532,0),(1.723,.88,0),.051,OAK,7,.019)
    m.rod((.958,2,0),(1.716,.88,0),.01,ROPE,3)


def _turtle(m, color):
    _hull(m, color, 1.36, .62, .54, .098, .116)
    # Faceted, vaulted iron shell with staggered plates and centre spikes.
    def vault(u,v):
        return (1.19*u,.594+.54*(1-.62*u**4)*(1-.82*v*v),
                v*.62*(1-.19*u**4))

    for i in range(16):
        for j in range(8):
            a,b=i/8-1,(i+1)/8-1
            s,t=j/4-1,(j+1)/4-1
            m.face([vault(a,s),vault(a,t),vault(b,t),vault(b,s)],NAVY)
    for j in range(-4,5):
        for i in range(-6,7):
            u, v = (i+.5*(j%2))*.145,j*.214
            if u>.93:
                continue
            panel = []
            for k in range(6):
                angle=tau*(k+.5)/6
                x,y,z=vault(u+.078*cos(angle),v+.137*sin(angle))
                panel.append((x,y+.018,z))
            x,y,z=vault(u,v)
            top=(x,y+.038,z)
            dye = (STEEL,'#738da2','#4d657c')[(i+j*3)%3]
            for k in range(6):
                m.face([panel[k-1],panel[k],top],dye)
            if i%2==0 and j%2==0:
                m.rod(top,(x+.026*u,y+.194,z+.082*v),.046,GILT,5,0)
    for s in (-1,1):
        end=[vault(s,k/4) for k in range(-4,5)]
        m.face(end+[(1.19*s,.44,.5),(1.19*s,.44,-.5)],IRON)
        _line(m,end,.031,GOLD,5)
        _line(m,[vault(k/4,s) for k in range(-4,5)],.045,VARNISH)
        for i in range(7):
            x=-.93+i*.299
            z=s*(.633-.074*x**4)
            m.box((x,.37,z),(.18,.167,.047),CEDAR)
            m.rod((x,.382,z),(x,.382,z+s*.119),.068,IRON,7)
            m.rod((x,.382,z+s*.11),(x,.382,z+s*.131),.074,GOLD,7)
            m.rod((x,.382,z+s*.13),(x,.382,z+s*.135),.049,NAVY,7)
            m.rod((x+.06,.276,z*.91),(x-.151,.04,s*1.046),.026,TEAK,5)
            m.rod((x-.126,.073,s*.976),(x-.187,.008,s*1.106),.054,OAK,4,.071)
    # The forward dragon's open jaws house a cannon.
    m.rod((1.13,.44,0),(1.34,.927,0),.176,color,9,.135)
    m.ball((1.405,1.016,0),(.244,.212,.233),GOLD,2)
    m.ball((1.584,1.023,0),(.211,.103,.183),GOLD)
    m.rod((1.51,.932,0),(1.79,.932,0),.101,NAVY,8,.067)
    m.rod((1.78,.932,0),(1.812,.932,0),.083,BRONZE,8)
    m.rod((1.81,.932,0),(1.82,.932,0),.051,NAVY,8)
    m.ball((1.543,.837,0),(.205,.055,.173),VARNISH)
    for s in (-1,1):
        _eye(m,(1.482,1.088,s*.172),s,.07,LAMP)
        m.rod((1.36,1.145,.14*s),(1.139,1.479,.227*s),.064,GILT,6,0)
        for i in range(3):
            m.rod((1.313,.858+i*.094,.14*s),(1.05,.92+i*.124,.33*s),.078,color,5,0)
        _line(m,[(1.664,1.02,.116*s),(1.534,.956,.35*s),(1.19,1.081,.46*s)],.019,GILT)
    # Tall war standard and split tails fly behind the carapace.
    m.cyl((-.46,.91,0),.042,1.353,CEDAR,7,.031)
    _pennant(m,-.46,2.22,.83,color)
    for j in range(3):
        x=-.46-j*.234
        z=.084*sin(j*1.79)
        b=.084*sin((j+1)*1.79)
        y=2.016-j*.024
        m.face([(x,y,z),(x-.234,y-.024,b),(x-.234,y-.378,b),(x,y-.354,z)],
               GOLD if j==0 else color)
    for s in (-1,1):
        m.rod((-.46,2.05,0),(-.93,.809,s*.374),.012,ROPE,3)
        m.cyl((-1.165,.52,s*.355),.026,.72,GOLD,5)
        m.ball((-1.165,1.238,s*.355),.081,LAMP)


def _longship(m, color):
    deck=_hull(m,color,1.493,.441,.367,.38,.44,'long')
    # Carved tail and golden dragon neck, each tapering towards its tip.
    for s in (-1,1):
        spline=[(1.077,.418,.12),(1.324,.618,.133),(1.493,.934,.094)]
        spline += ([(1.358,1.136,.084),(1.196,1.104,.067),(1.231,.978,.026)]
                   if s<0 else [(1.457,1.165,.082),(1.54,1.247,.11)])
        for (x,y,w),(u,v,r) in zip(spline,spline[1:]):
            m.rod((s*x,y,0),(s*u,v,0),w,GOLD,7,r)
            for side in (-1,1):
                m.rod((s*x,y,side*w*.901),(s*u,v,side*r*.901),.026,OAK,4,.017)
    m.ball((1.56,1.267,0),(.167,.144,.129),GOLD,2)
    m.rod((1.579,1.273,0),(1.765,1.218,0),.098,GILT,6,.066)
    m.rod((1.559,1.171,0),(1.761,1.118,0),.048,GOLD,6,.031)
    for s in (-1,1):
        _eye(m,(1.576,1.309,.097*s),s,.046,NAVY)
        m.rod((1.467,1.338,.053*s),(1.259,1.53,.151*s),.055,GOLD,6,0)
        for i in range(4):
            m.rod((1.446,1.209-i*.107,.04*s),(1.269,1.191-i*.11,.125*s),
                  .061,color,5,0)
        for k in range(3):
            x=1.646+k*.047
            m.rod((x,1.19-k*.011,.049*s),(x+.018,1.127-k*.01,.049*s),.021,IVORY,4,0)
    for i in range(-4,5):
        x=i*.244
        m.box((x,.381,0),(.122,.044,.726-.17*abs(x)**2),OAK)
        for s in (-1,1):
            y=.349+.144*x**4
            z=s*(.461-.124*x*x)
            # Painted cross on iron-bound shields with domed bosses.
            m.rod((x,y,z-s*.034),(x,y,z+s*.024),.142,GOLD,10)
            m.rod((x,y,z+s*.024),(x,y,z+s*.035),.123,color if i%2 else NAVY,10)
            m.box((x,y,z+s*.038),(.036,.237,.009),GILT)
            m.box((x,y,z+s*.039),(.233,.032,.009),GILT)
            m.ball((x,y,z+s*.052),(.048,.048,.028),GOLD)
            m.rod((x+.111,.311,z*.87),(x-.134,.051,.883*s),.018,TEAK,4)
            m.rod((x-.134,.051,.883*s),(x-.25,-.018,1.076*s),.029,OAK,4,.059)

    # Wind-bellied striped wool sail, emblazoned on both sides with
    # a raised gold compass rose that follows the curvature of the cloth.
    def panel(u,t,offset=0):
        billow=(1-.52*u*u)*sin(pi*t)
        return (u*(.966+.086*t)+.127*billow,
                .782+1.693*t-.103*(1-u*u)*(1-t),
                -.568*u+.318*billow+offset)
    m.cyl((0,deck,0),.054,2.577, OAK,8,.032)
    _pennant(m,0,2.866,.663,color)
    m.rod(panel(-1.133,1),panel(1.133,1),.036,CEDAR,7,.027)
    for i in range(16):
        for j in range(12):
            a,b=i/8-1,(i+1)/8-1
            h,k=j/12,(j+1)/12
            dye=IVORY if i in (2,3,12,13) else color
            if j in (0,11):
                dye=GILT if (j+i)%2 else GOLD
            m.face([panel(a,h),panel(b,h),panel(b,k),panel(a,k)],dye)
    for s in (-1,1):
        def medallion(r, angle):
            return panel(.44*r*cos(angle),.539+.28*r*sin(angle),s*.017)
        for i in range(24):
            a,b=i*tau/24,(i+1)*tau/24
            m.face([medallion(0,a),medallion(.66,a),medallion(.66,b)],NAVY)
            m.face([medallion(.61,a),medallion(.61,b),medallion(.71,b),
                    medallion(.71,a)],GILT)
        for i in range(8):
            a=tau*i/8
            x,y,z=medallion(0,a)
            tip=medallion(.76 if i%2 else 1.1,a)
            h=(x,y,z+.048*s)
            m.face([h,medallion(.305,a-.39),tip],GILT)
            m.face([h,tip,medallion(.305,a+.39)],GOLD)
        _line(m,[panel(s,k/6) for k in range(7)],.014,GOLD)
        m.rod((0,2.705,0),panel(s*1.088,1),.009,ROPE,3)
        m.rod(panel(s,0),(s*.811,.408,-s*.32),.014,ROPE,3)
        m.rod((0,2.673,0),(1.367*s,.737,0),.011,ROPE,3)
        for k in range(3):
            m.rod((0,1.945,0),(-.672+k*.322,.34,s*.381),.009,ROPE,3)


def _saloon(m, x, y, length, width, h, color, count, ice=False):
    """Deckhouse with clipped corners, continuous cornice and divided glazing."""
    def rim(a, b):
        u,v=a*.5,b*.5
        cut=min(.103,u*.4,v*.4)
        return [(-u,-v+cut),(-u+cut,-v),(u-cut,-v),(u,-v+cut),
                (u,v-cut),(u-cut,v),(-u+cut,v),(-u,v-cut)]
    previous=None
    for dy,extra,dye in [(0,0,color),(.12,0,color),(.23,0,SNOW if ice else IVORY),
                         (.79,.047 if ice else 0,GLASS if ice else NAVY),(.84,.032,color),
                         (.91,.139,GOLD),(.987,.139,color),(1,.086,STEEL if ice else TEAK)]:
        ring=[(x+u,y+h*dy,v) for u,v in rim(length+extra,width+extra)]
        if previous:
            m.join(previous,ring,dye)
        previous=ring
    m.face(ring,SNOW if ice else TEAK)
    for s in (-1,1):
        step=(length-.197)/count
        for k in range(count):
            u=x+step*(k-(count-1)/2)
            m.box((u,y+h*.51,s*(width*.5+.017)),(step*.77,h*.414,.018),
                  LAMP if (k%3==0 or not ice) else '#7ac9e4')
        for j in range(3):
            m.box((x+s*(length*.5+.017),y+.518*h,(j-1)*width*.247),
                  (.019,h*.427,width*.15),LAMP if not ice or j==1 else '#83cfed')


def _paddle(m, color):
    deck=_hull(m,color,1.546,.461,.37,.045,.086)
    copper='#c66933'
    _saloon(m,-.208,deck,1.823,.841,.407,color,9)
    _saloon(m,.303,.686,.803,.689,.402,color,4)
    # Two brass-banded, raked smokestacks with recessed soot-black throats.
    for x,height in [(-.824,1.965),(-.42,2.164)]:
        def funnel(h):
            return (x-.106*(h-.712),h,0)
        m.rod(funnel(.648),funnel(height),.156,copper,10,.117)
        for h,size,dye in [(.724,.176,IRON),(1.227,.154,color),(height-.312,.149,NAVY),
                           (height-.239,.156,GOLD),(height-.109,.159,NAVY)]:
            m.rod(funnel(h),funnel(h+.067),size,dye,10)
        m.rod(funnel(height-.057),funnel(height),.167,GOLD,10,.177)
        m.rod(funnel(height),funnel(height+.014),.131,ROPE,10)
        for s in (-1,1):
            m.rod(funnel(height-.257),(x+.18,.713,s*.403),.01,ROPE,3)
            m.rod(funnel(height-.257),(x-.276,.706,s*.405),.01,ROPE,3)
    # Brass side wheels. The spokes support real transverse paddles.
    for s in (-1,1):
        def wheel(a,r,z):
            return (-.089+cos(a)*r,.39+sin(a)*r,z*s)
        for k in range(16):
            a,b=tau*k/16,tau*(k+1)/16
            m.rod(wheel(a,.06,.836),wheel(a,.462,.836),.027,copper,4,.016)
            m.rod(wheel(a,.424,.842),wheel(b,.424,.842),.032,GOLD,5)
            m.rod(wheel(a,.441,.568),wheel(b,.441,.568),.028,NAVY,4)
            m.face([wheel(a,.372,.555),wheel(a,.478,.555),wheel(a,.478,.854),
                    wheel(a,.372,.854)],OAK if k%2 else TEAK)
            if k<8:
                m.face([wheel(a,.502,.495),wheel(b,.502,.495),
                        wheel(b,.502,.866),wheel(a,.502,.866)],color)
                m.rod(wheel(a,.501,.876),wheel(b,.501,.876),.023,GILT,4)
        for a,b,r,dye in [(.405,.869,.113,IRON),(.84,.91,.139,GOLD),
                          (.91,.937,.095,color),(.937,.963,.049,GILT)]:
            m.rod(wheel(0,0,a),wheel(0,0,b),r,dye,10)
        # Deck railings either side of the paddle boxes.
        for centre in (-.854,.894):
            for i in range(5):
                m.cyl((centre+(i-2)*.134,.349,s*.381),.016,.196,GOLD,5)
            m.box((centre,.542,s*.381),(.577,.029,.037),IVORY)
        for x in (.088,.54):
            m.cyl((x,1.057,s*.29),.022,.203,GOLD,5)
            m.ball((x,1.249,s*.29),.053,LAMP)
    m.cyl((1.095,.34,0),.036,1.398,CEDAR,7,.018)
    _pennant(m,1.095,1.722,.416,color)
    m.rod((1.095,1.542,0),(-.558,1.926,0),.011,ROPE,3)
    m.rod((1.095,1.542,0),(1.535,.447,0),.012,ROPE,3)
    m.rod((1.094,.557,0),(1.664,1.03,0),.039,GOLD,6,.021)
    _line(m,[(1.096,1.316,0),(1.664,1.03,0),(1.664,.768,0)],.012,ROPE)
    m.ball((1.664,.74,0),.058,IRON)
    m.cyl((-1.304,.35,0),.026,.86,BRONZE,5)
    _pennant(m,-1.304,1.194,.397,'#de5440')


def _crystal(m, base, radius, height, dx, dz):
    """Offset tips and coloured facets suggest a fractured glacial prism."""
    x,y,z=base
    rings=[]
    for rise,w in [(0,.64),(.19,1),(.73,.834)]:
        rings.append([(x+rise*dx+radius*w*cos(tau*i/6), y+height*rise,
                       z+rise*dz+radius*w*sin(tau*i/6)) for i in range(6)])
    tip=(x+dx,y+height,z+dz)
    shades=['#3591bf','#54c9ed','#c6f8ff','#73deff','#a0f3ff','#57a7d6']
    for i in range(6):
        m.face([rings[0][i-1],rings[0][i],rings[1][i],rings[1][i-1]],'#347fbc')
        m.face([rings[1][i-1],rings[1][i],rings[2][i],rings[2][i-1]], shades[i])
        m.face([rings[2][i-1],rings[2][i],tip], SNOW if i%2 else '#92eaff')


def _ice(m, color):
    deck=_hull(m,color,1.534,.582,.597,.04,.179,'steel')
    # Reinforced ice knife, sloping chines and sweeps of white armour.
    for s in (-1,1):
        chine=[(.643,.071,.533),(.935,.096,.438),(1.246,.124,.281),
               (1.423,.19,.135),(1.547,.327,.025)]
        for i in range(4):
            x,y,z=chine[i]
            u,v,w=chine[i+1]
            bottom=[(x,y,z*s),(u,v,w*s)]
            upper=[(u+.112,v+.421,w*1.043*s),(x+.112,y+.421,z*1.043*s)]
            m.face(bottom+upper, '#7cb6d9' if i%2 else '#98cee5')
            m.rod(*bottom,.029,NAVY,4)
            m.rod(*upper,.027,SNOW,4)
            m.rod(bottom[1],upper[0],.023,STEEL,4)
        _line(m,[(1.183,.012,.246*s),(1.59,.329,.091*s),
                 (1.731,.785,.036*s),(1.264,.636,.306*s)],.051,SNOW,6)
        m.face([(1.386,.073,.021*s),(1.631,.269,.043*s),(1.742,.796,.036*s),
                (1.422,.72,.158*s)],color)
        for i in range(6):
            x=-1.134+i*.302
            z=(.592-.042*x*x)*s
            _eye(m,(x,.408,z),s,.052,GLASS)
        # A gilded snowflake on the forward armour.
        for i in range(6):
            a=tau*i/6
            m.rod((.879,.412,.536*s),
                  (.879+.115*cos(a),.412+.115*sin(a),(.536-.04*cos(a))*s),
                  .017,GILT,4)
        m.ball((.879,.412,.536*s),.041,GILT)
        # Aft ice hold with an open rim, and two framed guardrails.
        m.box((-1.104,.664,.361*s),(.617,.193,.063),IRON)
        for centre, h in [(-1.093,.585),(.838,.64)]:
            for j in range(4):
                m.cyl((centre+(j-1.5)*.152,h-.067,s*.412),.014,.236,STEEL,5)
            m.box((centre,h+.161,s*.412),(.505,.023,.034),SNOW)
    m.rod((1.424,.006,0),(1.722,.78,0),.082,STEEL,6,.068)
    m.rod((1.365,.716,0),(1.728,.783,0),.071,SNOW,6)
    for i,(x,r,h,dx) in enumerate([(-1.283,.115,.658,-.238),(-1.027,.232,1.088,-.264),
                                  (-.87,.142,.742,.063)]):
        _crystal(m,(x,.542,0),r,h,dx,.026*(i-1))
    for s in (-1,1):
        _crystal(m,(-1.162,.62,.232*s),.146,.592,-.135,.142*s)
        _crystal(m,(-.907,.62,.216*s),.125,.423,-.02,.104*s)
    _crystal(m,(1.176,.58,0),.143,.495,.27,0)

    # Stepped glass bridge, overhanging radar platform, twin exhausts.
    _saloon(m,-.098,deck,1.312,.974,.422,color,7,True)
    _saloon(m,.144,.906,.729,.771,.384,SNOW,4,True)
    _saloon(m,.118,1.278,.653,1.042,.361,color,4,True)
    for s in (-1,1):
        m.rod((-.516,.875,s*.363),(-.672,1.63,s*.387),.14,NAVY,8,.109)
        m.rod((-.552,1.067,s*.366),(-.645,1.497,s*.382),.144,color,8,.124)
        m.rod((-.65,1.489,s*.382),(-.661,1.552,s*.384),.138,GOLD,8)
        m.rod((-.672,1.612,s*.387),(-.682,1.651,s*.39),.123,STEEL,8)
        m.rod((-.682,1.651,s*.39),(-.686,1.655,s*.39),.082,NAVY,8)
        m.rod((.361,1.676,.415*s),(.477,1.692,.415*s),.072,IRON,8)
        m.rod((.477,1.692,.415*s),(.481,1.692,.415*s),.066,LAMP,8)
        # Orange lifeboat under the bridge wing, hung on white davits.
        m.ball((-.332,.951,s*.552),(.307,.092,.124),'#ee812e',2)
        for x in (-.504,-.16):
            _line(m,[(x,.927,.421*s),(x,1.156,.545*s),(x,1.14,.632*s),
                     (x,.953,.613*s)],.018,SNOW)
    m.cyl((.104,1.602,0),.082,.96,IRON,8,.027)
    m.cyl((.104,2.192,0),.042,.26,SNOW,6)
    m.ball((.104,2.564,0),.062,LAMP)
    m.rod((-.208,1.63,0),(.104,2.176,0),.027,STEEL,5)
    for h,w in [(1.883,.444),(2.206,.257)]:
        m.box((.104,h,0),(.072,.052,w*2),SNOW)
        for s in (-1,1):
            m.rod((.104,h-.194,0),(.104,h,.813*s*w),.018,STEEL,4)
            m.ball((.104,h+.053,s*w),.047,GOLD)
    m.cyl((.104,1.95,0),.124,.086,GLASS,9)
    m.ball((.104,2.041,0),(.159,.142,.159),SNOW,2)
    _pennant(m,.104,2.503,.508,color)
    m.rod((.104,2.284,0),(1.067,1.271,0),.009,ROPE,3)
    m.cyl((1.067,.583,0),.024,.72,IRON,5,.016)
    m.ball((1.067,1.301,0),.044,LAMP)


def ship(m, level, color):
    """Construct one harbour model. The caller supplies its tintable pigment."""
    builders={11:_treasure,12:_turtle,13:_longship,14:_paddle,15:_ice}
    builders[level](m,color)
