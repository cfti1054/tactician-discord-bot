"""Harbour fleet. Local +X points to the bowsprit, Y is height above sea level."""
from math import cos, sin, pi, tau


def ship(m, level, color):
    """Build the original ten vessels, from a rowboat to the sky galleon."""
    ghost, sky = level == 9, level == 10
    ink = '#20283c' if not ghost else '#132d43'
    accent = color
    brass = '#ffe09a' if not ghost else '#88ffef'
    gold = '#edad48' if not ghost else '#38ccc1'
    cream = '#fff3cd' if not ghost else '#88fcea'
    oak = '#834934' if not ghost else '#214656'
    wood = '#c6733f' if not ghost else '#22687a'
    teak = '#eaa660' if not ghost else '#2f7588'
    rope = '#533336' if not ghost else ink
    rail = brass if level >= 5 else cream
    glass = '#ffd782' if not ghost else '#bcfff1'
    iron = '#394359' if not ghost else '#246175'
    face, rod, box, cyl = m.face, m.rod, m.box, m.cyl

    def tie(a, b, c=rope, r=.009):
        rod(a,b,r,c,3)

    def lamp(x,y,z,size=1):
        # Capped storm lantern. Only its glass emits light at night.
        cyl((x,y,z),.045*size,.035*size,gold,6,.061*size)
        cyl((x,y+.035*size,z),.053*size,.093*size,glass,6)
        cyl((x,y+.128*size,z),.071*size,.058*size,ink,6,.016*size)
        m.ball((x,y+.19*size,z),.019*size,brass)

    def barrel(x,z,s=1):
        def stave(h):
            return (x,deck+h*s,z)
        cyl(stave(0),.091*s,.133*s,wood,9,.111*s)
        cyl(stave(.133),.111*s,.112*s,oak,9,.092*s)
        for y in (.042,.183):
            cyl(stave(y),.108*s,.022*s,iron,9)
        cyl(stave(.244),.084*s,.01*s,teak,9)
        cyl(stave(.253),.022*s,.01*s,rope,6)

    def cargo(x,z,s,lift=0):
        base=deck+lift
        box((x,base+s/2,z),(s,s,s),wood)
        for j in (-1,1):
            box((x+j*s*.35,base+s/2,z),(.029,s+.012,s+.017),oak)
            for i in (-1,1):
                tie((x-i*s*.46,base+.04,z+j*.51*s),(x+i*s*.46,base+s-.04,z+j*.51*s),teak,.017)

    # Raked stem, broad stern, tumblehome and a pair of gilded rubbing strakes.
    length = 1.24 if level == 1 else 1.15 if level <= 4 else 1.25
    beam = .42 if level < 4 else .465 if level < 6 else .53
    free = .22 if level == 1 else .335 if level <= 4 else .43
    stations = [(-1,.49,.10),(-.93,.70,.072),(-.85,.83,.055),(-.53,.99,.01),
                (-.22,1.01,.002),(.05,1,0),(.29,.978,.008),(.49,.925,.025),
                (.66,.79,.058),(.79,.57,.105),(.92,.247,.151),(1,0,.19)]
    sheer = .53 if level == 1 else 1
    outline = [(length*x,beam*w,sheer*rise) for x,w,rise in stations]
    outline += [(x,-z,h) for x,z,h in reversed(outline[:-1])]

    def ring(height, breadth, rake=1):
        return [(x*rake,height+h,z*breadth) for x,z,h in outline]

    def band(a,b,c):
        for i in range(len(a)):
            face([a[i-1],a[i],b[i],b[i-1]],c)

    last = ring(-.25,.58,.79)
    face(last,rope)
    for height,breadth,rake,c in [
            (.035,.93,.935,'#ad4436' if not ghost else ink),
            (.066,.96,.955,wood if level < 4 else gold),
            (free*.48,.982,.969,oak if level<5 else ink),
            (free*.51,.992,.977,rope),
            (free*.72,1,.987,wood if level<5 else iron),
            (free*.75,1.022,.993,rope),
            (free*.82,1.02,.995,rail),
            (free,1,1,accent),
            (free+.04,1.015,1.005,rail),
            (free+.04,.91,.95,teak),
            (free-.062,.91,.95,oak)]:
        row=ring(height,breadth,rake)
        band(last,row,c)
        last=row
    # Recessed plank floor clipped to the exact inside of the gunwales.
    deck=free-.062
    floor=[(x,deck,z) for x,y,z in last]
    for i in range(len(last)):
        if last[i][1]>deck or last[i-1][1]>deck:
            face([last[i-1],last[i],floor[i],floor[i-1]],oak)
    for j in range(len(stations)-1):
        a,b=floor[j],floor[j+1]
        face([a,b,(b[0],deck,-b[2]),(a[0],deck,-a[2])],oak)
        for k in range(8):
            u=k*.25-1
            v=u+.236
            face([(p[0],deck+.002,p[2]*t) for p,t in ((a,u),(b,u),(b,v),(a,v))],
                 wood if k%3==0 else teak)

    if level == 1:
        # Binding rings, shaped blades and a bow painter coiled for mooring.
        for x in (-.67,-.13,.42):
            box((x,free+.012,0),(.2,.051,.78),wood)
            box((x,free+.038,0),(.174,.012,.736),teak)
            for side in (-1,1):
                cyl((x,free+.042,side*.28),.019,.011,brass,5)
        for side in (-1,1):
            rod((.25,.36,.08*side),(-.44,.103,.97*side),.028,wood,7)
            rod((.25,.36,.08*side),(.13,.316,.235*side),.035,oak,7)
            blade=[]
            for t,r in ((0,.027),(.18,.085),(.84,.106),(1,.069)):
                x,z=-.36-.319*t,.866+.405*t
                y=.139-.092*t
                blade.append([(x+v*r*.78,y+h,(z+v*r*.62)*side)
                              for v,h in ((1,0),(0,.02),(-1,0),(0,-.02))])
            for a,b,c in zip(blade,blade[1:],(oak,accent,brass)):
                m.join(a,b,c)
            face(blade[-1],brass)
            cyl((-.05,.214,.398*side),.048,.073,oak,6)
            cyl((-.05,.279,.398*side),.053,.022,gold,6)
            for x in (-.9,-.44,.17,.75):
                w=.39 if abs(x)<.6 else .32
                rod((x,.16,side*(w-.056)),(x,.236,side*w),.021,oak,4)
        for i in range(3):
            m.torus((.712,.186+.026*i,.06),.112,.015,cream,11)
        cyl((.964,.165,0),.046,.207,oak,7)
        cyl((.964,.36,0),.06,.032,gold,7)
        tie((.77,.246,.111),(.97,.312,0),cream,.014)
        barrel(-.907,.037,.64)
        return

    # Bow rail, beakhead and mooring bollards.
    if level >= 4 and not sky:
        rod((.83,free+.079,0),(1.68,free+.413,0),.049,wood,6,.021)
        rod((1.58,free+.373,0),(1.69,free+.417,0),.033,gold,6)
        tie((1.181,.18,0),(1.66,free+.41,0))
    for s in (-1,1):
        cyl((.776,free+.033,s*.199),.039,.117,oak,6)
        cyl((.776,free+.149,s*.199),.049,.022,gold,6)
        # Slender gunwale rail follows the curve of the deck.
        previous=None
        for x,z,h in stations[2 if level==2 else 3:]:
            a=(length*x,free+.037+h,z*beam*s)
            b=(a[0],a[1]+(.088 if level<5 else .122),a[2])
            if z or s>0:
                tie(a,b,gold if level>=5 else oak,.016)
            if previous:
                tie(previous,b,rail,.017)
            previous=b
        if level<6:
            for cx in (-.46,-.14,.18,.49):
                z=beam*(.96 if cx>.32 else .987)
                rod((cx,.183,s*(z-.035)),(cx,.183,s*(z+.024)),.05,gold,8)
                rod((cx,.183,s*(z+.023)),(cx,.183,s*(z+.028)),.036,ink,8)
        # A pair of gilded cheeks on the raised stem.
        for i in (0,1):
            tie((length*.791,free*.57+i*.041,s*beam*.58),
                (length*1.04,free+.164+i*.029,.015*s),gold,.017)
    if level==2:
        barrel(-.69,.152,.73)
        cargo(-.38,-.129,.208)
        box((-.878,free+.015,0),(.18,.054,.618),teak)
        lamp(-.88,free+.042,-.165,.77)
        for i in range(2):
            m.torus((.507,deck+.023+i*.031,.097),.117,.016,cream,12)
    if level==3:
        barrel(.468,-.154,.91)
        cargo(.301,.167,.234)
    if level==4:
        for x in (-.234,.083):
            cargo(x,.174,.302)
            barrel(x,-.201,1.12)
        cargo(-.096,.19,.254,.311)
    if level>=5:
        # Grated hold and capstan on the foredeck.
        box((.252,deck+.041,0),(.397,.081,.414),ink)
        for i in range(6):
            box((.081+.068*i,deck+.09,0),(.034,.029,.416),teak)
        for side in (-1,1):
            box((.252,deck+.1,.21*side),(.428,.058,.037),oak)
        cyl((.922,deck,.0),.083,.237,oak,7)
        cyl((.922,deck+.22,.0),.113,.031,gold,8)
        tie((.922,deck+.19,-.208),(.922,deck+.19,.208),teak,.021)
    if level in (7,8,9):
        # The prows of the royal, solar and ghost vessels carry a winged carving.
        rod((1.154,.398,0),(1.469,.694,0),.105,gold,7,.059)
        m.ball((1.445,.703,0),(.136,.097,.089),brass)
        rod((1.486,.709,0),(1.643,.665,0),.061,gold,6,0)
        for s in (-1,1):
            m.ball((1.499,.734,.07*s),.025,ink)
            for j in range(4):
                x=1.034+j*.044
                y=.895-.062*j
                z=s*(.254+.05*j)
                foot=(1.357,.54+.027*j,.056*s)
                tip=(x,y,z)
                m.join([foot,(1.306,.57,.127*s),(1.27,.61,.094*s)],
                       [tip,(x+.023,y-.08,z),(x+.047,y-.06,z-.018*s)],
                       brass if j%2 else gold)
    if level >= 3:
        # Raised aft gallery with inset transom windows and a tiled roof.
        x=-.773
        span=beam*.69
        box((x,free+.131,0),(.54,.34,2*span),ink)
        for side in (-1,1):
            for i in (-1,0,1):
                cx=x+i*.162
                box((cx,free+.156,side*(span+.003)),(.109,.132,.017),glass)
                box((cx,free+.156,side*(span+.018)),(.013,.132,.016),oak)
            for dy in (.074,.236):
                box((x,free+dy,side*(span+.012)),(.556,.022,.035),gold)
        for i in (-1,0,1):
            box((x-.274,free+.155,i*span*.58),(.025,.148,span*.39),glass)
            box((x-.289,free+.155,i*span*.58),(.012,.148,.017),oak)
        for dy in (.071,.24):
            box((x-.275,free+dy,0),(.042,.025,span*2),gold)
        box((x,free+.304,0),(.623,.052,2*span+.089),rail)
        box((x,free+.348,0),(.599,.056,2*span+.078),accent)
        if level >= 5:
            for s in (-1,1):
                cyl((-1.01,free+.376,span*s),.025,.08,oak,5)
                lamp(-1.01,free+.45,span*s,.9)
            box((x-.262,free+.407,0),(.074,.09,span*2),wood)
        if level >= 6 and not sky:
            for side in (-1,1):
                for i,z in enumerate((.955,.995,1,.968)):
                    cx=-.563+i*.333
                    rod((cx,.214,side*(beam*z-.046)),(cx,.214,side*(beam*z+.126)),.067,ink,6,.052)
                    rod((cx,.214,side*(beam*z+.092)),(cx,.214,side*(beam*z+.117)),.062,gold,6)
                    rod((cx,.214,side*(beam*z+.123)),(cx,.214,side*(beam*z+.131)),.033,'#101720',6)

    def pennant(x,y,length):
        a=(x,y,0)
        b=(x-length*.56,y+.051,.063)
        c=(x-length,y-.019,-.018)
        d=(x-length*.56,y-.088,.063)
        e=(x,y-.149,0)
        face([a,b,d,e],accent)
        face([b,c,d],accent)
        face([a,(x-.034,y+.006,.008),(x-.034,y-.143,.008),e],brass)

    if sky:
        # Longitudinal silk gores meet a brass cage, suspended engine nacelles
        # and twin rudders. Short stays connect every spar to the gondola.
        mid=1.881
        n=24
        profile=[(-1.38,.036),(-1.23,.339),(-.93,.536),(-.65,.604),
                 (-.61,.608),(0,.657),(.61,.608),(.65,.604),(.93,.536),(1.23,.339),(1.38,.036)]
        hoops=[[(x,mid+r*cos(tau*k/n),r*sin(tau*k/n)) for k in range(n)] for x,r in profile]
        for j in range(1,len(hoops)):
            for k in range(n):
                c=gold if j in (1,4,7,10) else (accent if k%6<4 else cream)
                face([hoops[j-1][k-1],hoops[j-1][k],hoops[j][k],hoops[j][k-1]],c)
        for j in (3,7):
            for k in range(n):
                tie(hoops[j][k-1],hoops[j][k],brass,.016)
                if k%3==0:
                    m.ball(hoops[j][k],.028,oak)
        for k in range(0,n,6):
            for j in range(2,len(hoops)-1):
                tie(hoops[j-1][k],hoops[j][k],wood,.012)
        rod((-1.505,mid,0),(-1.36,mid,0),.075,gold,7)
        rod((1.357,mid,0),(1.487,mid,0),.081,gold,7,.008)
        for s in (-1,1):
            for x in (-.63,.63):
                tie((x,.4,.386*s),(x,mid-.231,.562*s),gold,.02)
                tie((x*.35,.43,.486*s),(x,mid-.231,.562*s),rope,.011)
                tie((x*1.37,.53,.227*s),(x,mid-.231,.562*s),rope,.011)
            # Sunburst badge inlaid at the equator.
            for k in range(16):
                def badge(i):
                    a=tau*i/16
                    r=.326 if i%4==0 else .209 if i%2==0 else .088
                    return (cos(a)*r,mid+sin(a)*r,s*(.681-.51*r*r))
                face([(0,mid,.697*s),badge(k),badge(k+1)],brass if k%2 else gold)
            m.ball((0,mid,.69*s),(.084,.084,.037),ink)
            face([(-.83,mid,.37*s),(-1.219,mid,.855*s),(-1.394,mid,.843*s),(-1.306,mid,.147*s)],accent)
            tie((-1.219,mid,.855*s),(-1.394,mid,.843*s),brass,.027)
            fin=[(-.79,mid+.441*s,0),(-1.266,mid+.83*s,0),(-1.412,mid+.786*s,0),(-1.302,mid+.068*s,0)]
            face(fin,accent)
            for a,b in zip(fin,fin[1:]):
                tie(a,b,brass,.02)
            for x in (-.343,.194):
                tie((x,.37,.377*s),(x,.608,.833*s),gold,.042)
            def engine(x):
                return (x,.608,.833*s)
            for a,b,r1,r2,c in ((-.608,-.414,.053,.157,iron),(-.414,-.35,.164,.164,gold),
                                  (-.35,.183,.159,.133,accent),(.183,.231,.145,.145,gold),
                                  (.231,.374,.13,.044,ink)):
                rod(engine(a),engine(b),r1,c,10,r2)
            for j in range(3):
                a=j*tau/3+.372
                b=(-.608,.608+.324*cos(a),.833*s+.324*sin(a))
                rod(engine(-.608),b,.034,oak,5,.051)
                m.ball(b,.045,brass)
            m.ball(engine(-.62),.078,gold)
        cyl((0,mid+.62,0),.018,.396,oak,5)
        pennant(0,mid+1.016,.48)
        return

    def jib(x,y,low,tip,c):
        # The tapering panels bow out between the bolt ropes.
        def p(u,t):
            f=u*(1-t)
            return (x+f*(tip-x),low+t*(y-low)-.071*(1-t)*sin(pi*u),
                    -.303*f+.225*sin(pi*u)*(1-t)+.029*sin(pi*t))
        for j in range(8):
            v,u=j/8,(j+1)/8
            for k in range(6):
                a,b=k/6,(k+1)/6
                pts=[p(a,v),p(b,v),p(b,u)]
                if j<7: pts.append(p(a,u))
                if ghost and j==0 and k%2:
                    pts=pts[1:]
                pigment=c
                if level==2 and j in (1,2): pigment=accent if c==cream else cream
                if level==4 and j==1: pigment=cream
                face(pts,pigment)
        tie(p(0,1),p(1,0),rope,.011)
        if not ghost:
            for k in range(6):
                tie(p(k/6,0),p((k+1)/6,0),gold,.012)
        mast = .02 if level == 2 else -.075 if level == 3 else .49 if level == 4 else .656
        tie(p(0,1),(mast,y+.07,0))
        tie(p(0,0),(mast,low,0),oak,.016)
        tie(p(1,0),(tip,free+(.16 if level<=3 else .38),0))

    if level == 2:
        cyl((.02,deck,0),.035,1.894,oak,7,.021)
        pennant(.02,deck+1.884,.413)
        jib(.06,1.938,.576,1.115,accent)
        jib(-.022,1.958,.48,-.983,cream)
        tie((.02,2.036,0),(-1.06,.475,0))
        for s in (-1,1): tie((.02,1.96,0),(-.101,free,.407*s))
        return

    def emblem(panel):
        # Sew the insignia along the actual camber, offset from the silk.
        def stitch(u,t):
            x,y,z=panel(u,t)
            return (x+.024,y,z+.02)
        if level==7:
            for i in range(8):
                a=-.48+i*.12
                b=a+.12
                top=(.72,.54,.42,.63,.867,.63,.42,.54,.72)
                face([stitch(a,.32),stitch(b,.32),stitch(b,top[i+1]),stitch(a,top[i])],
                     gold if i%2 else brass)
                face([stitch(a,.16),stitch(b,.16),stitch(b,.256),stitch(a,.256)],brass)
            for u,h in ((-.48,.74),(0,.9),(.48,.74)):
                m.ball(stitch(u,h),.028,cream)
        elif level==8:
            def ray(i):
                a=tau*i/16
                r=.448 if i%4==0 else .326 if not i%2 else .143
                return stitch(1.14*cos(a)*r,.51+sin(a)*r)
            for i in range(16):
                face([stitch(0,.51),ray(i),ray(i+1)],brass if i%2 else gold)
            m.ball(stitch(0,.51),.062,cream)

    def square_rig(x,y,w,low,tiers,main=False):
        cyl((x,deck,0),.046,y-deck,oak,7,.021)
        cyl((x,y-.206,0),.046,.067,brass,6)
        pennant(x,y,.484 if main else .332)
        for s in (-1,1):
            tie((x,y-.371,0),(x-.15,free+.07,beam*.86*s))
            if main:
                def shroud(dx,t):
                    return (x+dx*(1-t),free+.082+t*(y-free-.46),beam*.936*s*(1-t))
                for dx in (-.269,.112):
                    tie(shroud(dx,0),shroud(dx,1))
                for i in range(1,9):
                    if ghost and i%3==1:
                        continue
                    tie(shroud(-.269,i/12),shroud(.112,i/12),rope,.007)
                m.ball(shroud(-.269,0),.041,gold)
        for j in range(tiers):
            h=(y-.21-low)/tiers
            bottom=low+j*h
            span=w*(1-j*.142)
            def panel(v,t):
                # Sweep the yard diagonally so broadside and bow views both read well.
                bulge=sin(t*pi)*(.21-.073*v*v)+.018*cos(4*pi*v)*sin(pi*t)
                size=span*(1.03-.14*t)
                return (x+.026+v*size*.62+bulge,bottom+t*(h-.02)-.09*(1-v*v)*(1-t),-v*size*.79)
            rod(panel(-1.11,1),panel(1.11,1),.023,oak,5)
            marked=main and level in (7,8) and j!=0
            columns=12 if marked or ghost else 8
            rows=9 if marked else 6
            for k in range(columns):
                u=2*k/columns-1
                v=2*(k+1)/columns-1
                for strip in range(rows):
                    t,b=strip/rows,(strip+1)/rows
                    side=min(k,columns-1-k)
                    pigment=accent if side<2 else cream
                    if level==4: pigment=cream if (k//2+j)%2 else accent
                    if level==5: pigment=accent if j or strip in (1,2) else cream
                    if level==6: pigment=accent if strip>0 and side else cream
                    if level>=7:
                        pigment=accent if marked or j==tiers-1 or side==0 else cream
                        if not strip: pigment=gold
                    lo=hi=t
                    if ghost:
                        pigment=cream if side==0 else accent
                        # Irregular tears end at different heights on each yard.
                        damage=(k*7+3*j+int(x*17))%11
                        if (damage==2 and strip==3) or (damage==5 and not strip):
                            continue
                        if not strip:
                            lo=.154 if damage%2 else -.087
                            hi=.114 if damage%3==0 else -.055
                    face([panel(u,lo),panel(v,hi),panel(v,b),panel(u,b)],pigment)
                if not ghost:
                    tie(panel(u,0),panel(v,0),gold if level>=7 else rope,.009)
            if marked: emblem(panel)
            for v in (-1,1):
                if not ghost:
                    tie(panel(v,0),panel(v*1.09,1),rope,.007)
                tie(panel(v*1.11,1),(x,bottom+h+.124,0),rope,.007)
        if level>=5:
            cyl((x,y-.321,0),.105,.078,wood,9,.143)
            cyl((x,y-.249,0),.149,.03,gold,9)

    if level == 3:
        square_rig(-.075,2.281,.846,.627,2,True)
        jib(.203,1.921,.59,1.131,cream)
    elif level==4:
        square_rig(-.412,2.342,.661,.841,2,True)
        square_rig(.49,1.964,.571,.648,2)
        jib(.615,1.693,.803,1.582,accent)
    else:
        main_height=2.55+.094*min(4,level-5)
        square_rig(-.109,main_height,.715,.791,3 if level>=6 else 2,True)
        square_rig(.656,main_height-.429,.562,.812,2)
        square_rig(-.822,main_height-.524,.524,1.095,2)
        jib(.794,main_height-.705,.873,1.611,cream)
        tie((-.109,main_height-.131,0),(.656,main_height-.56,0))
        tie((-.109,main_height-.131,0),(-.822,main_height-.65,0))
        if level>=8:
            m.ball((-.109,main_height+.02,0),(.067,.096,.067),gold)
