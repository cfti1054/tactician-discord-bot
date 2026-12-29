"""Harbour fleet. Local +X points to the bowsprit, Y is height above sea level."""
from math import cos, sin, pi, tau


def ship(m, level, color):
    """Build one vertex-coloured model. Levels 1..10 match the island logbook."""
    ghost, sky = level == 9, level == 10
    ink = '#20283c' if not ghost else '#132d43'
    accent = '#4df6cd' if ghost else color
    brass = '#ffe09a' if not ghost else '#88ffef'
    gold = '#edad48' if not ghost else '#38ccc1'
    cream = '#fff3cd' if not ghost else '#88fcea'
    oak = '#834934' if not ghost else '#214656'
    wood = '#c6733f' if not ghost else '#22687a'
    teak = '#eaa660' if not ghost else '#2f7588'
    rope = '#533336' if not ghost else ink
    rail = brass if level >= 5 else cream
    face, rod, box, cyl = m.face, m.rod, m.box, m.cyl

    def tie(a, b, c=rope, r=.009):
        rod(a,b,r,c,3)

    # Raked stem, broad stern, tumblehome and a pair of gilded rubbing strakes.
    length = 1.24 if level == 1 else 1.15 if level <= 4 else 1.25
    beam = .42 if level < 4 else .465 if level < 6 else .53
    free = .22 if level == 1 else .335 if level <= 4 else .43
    stations = [(-1,.49,.10),(-.85,.83,.055),(-.53,.99,.01),
                (.05,1,0),(.49,.925,.025),(.79,.57,.105),(1,0,.19)]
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
            (.075,.96,.955,wood if level < 4 else gold),
            (free*.75,1,.987,oak if level<5 else ink),
            (free*.82,1.02,.995,rail),
            (free,1,1,accent),
            (free+.04,1.015,1.005,rail),
            (free+.04,.91,.95,teak),
            (free-.062,.91,.95,oak)]:
        row=ring(height,breadth,rake)
        band(last,row,c)
        last=row
    for i in range(len(last)):
        face([last[i-1],last[i],(0,free-.062,0)],teak)
    deck=free-.052

    if level == 1:
        for x in (-.67,-.13,.42):
            box((x,free+.012,0),(.2,.051,.78),wood)
            for side in (-1,1):
                cyl((x,free+.036,side*.28),.019,.011,brass,5)
        for side in (-1,1):
            rod((.25,.348,.08*side),(-.49,.066,1.043*side),.03,brass,6)
            box((-.51,.072,1.072*side),(.42,.05,.12),accent,-side*.914)
            cyl((-.05,.214,.398*side),.048,.073,oak,6)
        return

    # Bow rail, beakhead and mooring bollards.
    if level >= 4 and not sky:
        rod((.83,free+.079,0),(1.68,free+.413,0),.049,wood,6,.021)
        rod((1.58,free+.373,0),(1.69,free+.417,0),.033,gold,6)
        tie((1.181,.18,0),(1.66,free+.41,0))
    for s in (-1,1):
        cyl((.776,free+.033,s*.199),.039,.117,oak,6)
        cyl((.776,free+.149,s*.199),.049,.022,gold,6)
    if level >= 3:
        # Raised aft gallery with inset transom windows and a tiled roof.
        x=-.773
        span=beam*.69
        box((x,free+.131,0),(.54,.34,2*span),ink)
        for side in (-1,1):
            for i in (-1,0,1):
                box((x+i*.162,free+.156,side*(span+.003)),(.109,.129,.017),brass)
        for i in (-1,0,1):
            box((x-.274,free+.155,i*span*.58),(.025,.148,span*.39),brass)
        box((x,free+.304,0),(.623,.052,2*span+.089),rail)
        box((x,free+.348,0),(.599,.056,2*span+.078),accent)
        if level >= 5:
            for s in (-1,1):
                cyl((-1.01,free+.376,span*s),.025,.156,oak,5)
                m.ball((-1.01,free+.544,span*s),(.057,.073,.057),brass)
            box((x-.262,free+.407,0),(.074,.09,span*2),wood)
        if level >= 6:
            for side in (-1,1):
                for i,z in enumerate((.955,.995,1,.968)):
                    cx=-.563+i*.333
                    rod((cx,.214,side*(beam*z-.046)),(cx,.214,side*(beam*z+.126)),.067,ink,6,.052)
                    rod((cx,.214,side*(beam*z+.092)),(cx,.214,side*(beam*z+.117)),.062,gold,6)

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
        # Silk airship, two harness hoops, horizontal fins and a stern propeller.
        mid=1.881
        n=16
        profile=[(-1.38,.036),(-1.23,.339),(-.93,.536),(-.65,.604),
                 (-.61,.608),(0,.657),(.61,.608),(.65,.604),(.93,.536),(1.23,.339),(1.38,.036)]
        hoops=[[(x,mid+r*cos(tau*k/n),r*sin(tau*k/n)) for k in range(n)] for x,r in profile]
        for j in range(1,len(hoops)):
            for k in range(n):
                c=gold if j in (1,4,7,10) else (accent,accent,cream,cream)[k%4]
                face([hoops[j-1][k-1],hoops[j-1][k],hoops[j][k],hoops[j][k-1]],c)
        rod((-1.505,mid,0),(-1.36,mid,0),.075,gold,7)
        rod((1.357,mid,0),(1.487,mid,0),.081,gold,7,.008)
        for s in (-1,1):
            for x in (-.63,.63):
                tie((x,.4,.386*s),(x,mid-.231,.562*s),gold,.02)
            face([(-.83,mid,.37*s),(-1.219,mid,.855*s),(-1.394,mid,.843*s),(-1.306,mid,.147*s)],accent)
            tie((-1.219,mid,.855*s),(-1.394,mid,.843*s),brass,.027)
            box((-1.452,mid+.242*s,0),(.046,.373,.084),wood)
        cyl((0,mid+.62,0),.018,.396,oak,5)
        pennant(0,mid+1.016,.48)
        return

    def jib(x,y,low,tip,c):
        # Cambered triangular foresail.
        def p(u,t):
            return (x+u*(tip-x), low+t*(y-low), -.303*u+.144*sin(pi*t))
        for j in range(4):
            v=j/4
            u=(j+1)/4
            pts=[p(0,v),p(1-v,v),p(1-u,u)]
            if j<3: pts.append(p(0,u))
            face(pts,c)
        tie(p(0,1),p(1,0),rope,.008)
        tie(p(0,0),p(1,0),gold,.014)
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

    def square_rig(x,y,w,low,tiers,main=False):
        cyl((x,deck,0),.046,y-deck,oak,7,.021)
        cyl((x,y-.206,0),.046,.067,brass,6)
        pennant(x,y,.484 if main else .332)
        for s in (-1,1):
            tie((x,y-.371,0),(x-.15,free+.07,beam*.86*s))
        for j in range(tiers):
            h=(y-.21-low)/tiers
            bottom=low+j*h
            span=w*(1-j*.142)
            def panel(v,t):
                # Sweep the yard diagonally so broadside and bow views both read well.
                bulge=sin(t*pi)*(.21-.073*v*v)
                size=span*(1.03-.14*t)
                return (x+.026+v*size*.62+bulge,bottom+t*(h-.02)-.09*(1-v*v)*(1-t),-v*size*.79)
            rod(panel(-1.11,1),panel(1.11,1),.023,oak,5)
            for k in range(4):
                u,v=k*.5-1,k*.5-.5
                for strip in range(4):
                    t,b=strip*.25,(strip+1)*.25
                    pigment=accent if k in (0,3) or (level>=7 and j==tiers-1) else cream
                    if strip==0 and level>=7: pigment=gold
                    if ghost: pigment=cream if k in (0,3) else accent
                    face([panel(u,t),panel(v,t),panel(v,b),panel(u,b)],pigment)
                if level>=7 and k%2==0:
                    tie(panel(u,.0),panel(v,.0),gold,.011)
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
