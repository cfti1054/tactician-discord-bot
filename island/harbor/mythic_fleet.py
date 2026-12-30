"""Legendary vessels of the outer sea. Local X points forward and Y is up."""
from math import cos, sin, pi, tau
from mesh import tone

GOLD = '#e8a443'
LIGHT = '#ffe499'
LAMP = '#ffd782'
DARK = '#242036'
SIDES = (-1, 1)


def mix(a, b, t):
    return tuple(x+(y-x)*t for x,y in zip(a,b))


def spar(m, path, widths, color, n=5):
    for i, (a,b) in enumerate(zip(path,path[1:])):
        m.rod(a,b,widths[i],color,n,widths[i+1])


def blade(m, base, tip, width, color, curve=(0,0,0), ridge=(0,.025,0)):
    """A swept, folded blade with a central keel, for leaves, scales and feathers."""
    prev = (base,base,base)
    for t, w in ((.24,.73),(.59,1),(.83,.56),(1,0)):
        p = mix(base,tip,t)
        centre = tuple(v+c*4*t*(1-t) for v,c in zip(p,curve))
        row = [tuple(v+d*w for v,d in zip(centre,axis)) for axis in
               (width, ridge, tuple(-u for u in width))]
        for j,paint in enumerate((color,tone(color,.78))):
            m.face([prev[j],prev[j+1],row[j+1],row[j]],paint)
        prev = row


def lantern(m, x, y, z):
    m.cyl((x,y,z),.053,.047,GOLD,6,.074)
    m.cyl((x,y+.047,z),.069,.124,LAMP,6,.064)
    m.cyl((x,y+.171,z),.087,.082,DARK,6,.017)
    m.ball((x,y+.253,z),.024,LIGHT)


def hull(m, paint, body, trim, deck, free, beam, length, rise):
    # Waterline belt, inset tumblehome, gilded rail, planked deck.
    frames = [(-1,.48,.77),(-.87,.78,.48),(-.61,.96,.16),(-.27,1,.04),
              (.17,1,0),(.53,.89,.12),(.75,.68,.38),(.91,.35,.72),(1,0,1)]
    profile = [(x*length,b*beam,y*rise) for x,b,y in frames]
    profile += [(x,-z,y) for x,z,y in reversed(profile[:-1])]

    def ring(h,b,rake):
        return [(x*rake,h+y,z*b) for x,z,y in profile]

    row=ring(-.33,.44,.76)
    m.face(row,body)
    for h,b,rake,col in [
        (-.016,.87,.91,tone(body,.64)),(.065,.93,.95,body),
        (.095,.945,.96,trim),(free*.69,1,.988,body),
        (free*.76,1.025,.992,trim),(free,.98,1,paint),
        (free+.028,1.02,1.007,trim),(free+.063,1.02,1.007,LIGHT),
        (free+.063,.91,.966,trim),(free-.017,.91,.966,body)
    ]:
        next_row=ring(h,b,rake)
        m.join(row,next_row,col)
        row=next_row
    for i in range(8):
        for j in range(9):
            a,b=j/9,(j+1)/9
            p=lambda t: mix(row[i],row[-1-i],t)
            q=lambda t: mix(row[i+1],row[-2-i],t)
            m.face([p(a),p(b),q(b),q(a)],tone(deck,(.92,1,.85,1,.97)[j%5]))

    for s in SIDES:
        for j in range(5):
            x=(-.58+j*.247)*length
            z=(.952,.993,1,1,.92)[j]*beam*s
            y=free*.46+(.03 if j in (0,4) else 0)
            m.rod((x,y,z*.944),(x,y,z+s*.046),.074,trim,8,.066)
            m.rod((x,y,z+s*.041),(x,y,z+s*.052),.048,LAMP,7)
        for i in (0,1,2,5,6,7):
            x,y,z=row[i]
            x1,y1,z1=row[i+1]
            m.cyl((x,y,s*z),.021,.212,trim,5)
            m.rod((x,y+.21,s*z),(x1,y1+.21,s*z1),.019,trim,5)
        lantern(m,-.92*length,free+rise*.64,s*beam*.589)


def phoenix(m, color):
    hull(m,color,'#582436',GOLD,'#bc7543',.43,.5,1.28,.27)
    # Gilded breast and a sharply hooked beak framed by a swept crest.
    spar(m,[(.94,.33,0),(1.29,.64,0),(1.36,1,0),(1.51,1.16,0)],
         [.27,.205,.128,.131],GOLD,9)
    m.ball((1.51,1.16,0),(.19,.158,.15),LIGHT,2)
    spar(m,[(1.6,1.16,0),(1.773,1.129,0),(1.82,1.02,0)],[.105,.071,0],'#dd7622',7)
    for s in SIDES:
        m.ball((1.57,1.195,.124*s),.034,DARK)
        for i in range(4):
            blade(m,(1.45,1.18,.071*s),(1.062+.083*i,1.35+.089*i,s*(.19-.034*i)),
                  (.043,.062,0),[GOLD,color,'#ffb02c',color][i],ridge=(0,0,.027*s))
        # Swept wings. Leaves at different heights catch warm light from above.
        for layer, tint in enumerate((color,'#ff9321',LIGHT)):
            for i in range(6-layer):
                x=.82-.185*i
                z=(.95+.052*i-.109*layer)*s
                blade(m,(x,.37,s*.45),(x-.35-.098*i+.14*layer,.82+.104*i-.178*layer,z),
                      (.13,.022,-.024*s),tint,(.04,.04,.072*s),(.019,.034,.04*s))
        for i in range(3):
            blade(m,(-1.06,.59,.24*s),(-1.82+i*.11,1.13+i*.31,s*(.54-.14*i)),
                  (.084,.03,0),[GOLD,color,'#ff8230'][i],(-.067,-.1,.062*s),(0,0,.047*s))

    # Red silk is gathered in separate tongues with gold hems like licking fire.
    for x,low,top,w in [(-.32,.92,2.93,1.002),(.63,.85,2.22,.699)]:
        m.cyl((x,.38,0),.055,top-.38,DARK,8,.027)
        m.cyl((x,top-.12,0),.087,.12,GOLD,8,.064)
        blade(m,(x,top,0),(x-.077,top+.28,0),(.084,0,0),GOLD,(.059,0,0),(0,0,.04))
        for s in SIDES:
            m.rod((x,top-.22,0),(x-.23,.48,.45*s),.009,DARK,4)
        def sail(t,v):
            spread=w*(1-.59*t)*v
            return (x+.62*spread+.182*sin(pi*t)-.12*t*t,
                    low+(top-low-.1)*t+.203*v*v-.102*(1-t)*cos(3*pi*v),
                    -.79*spread+.056*sin(3*pi*v))
        for i in range(12):
            a,b=i/6-1,(i+1)/6-1
            high=(.58,.78,.71,.88,.865,.989,.989,.865,.88,.71,.78,.58)[i]
            for j in range(8):
                t,u=j*high/8,(j+1)*high/8
                tint=GOLD if j==0 else '#ff922c' if j==1 or i in (0,11) else color
                m.face([sail(t,a),sail(u,a),sail(u,b),sail(t,b)],tint)
            m.rod(sail(0,a),sail(0,b),.017,GOLD,4)
        for s in SIDES:
            m.rod(sail(0,s),(x,.48,-s*.44),.012,GOLD,4)
    for s in SIDES:
        m.rod((-.32,2.79,0),(-1.16,.78,.27*s),.009,GOLD,4)


def grove(m, color):
    bark='#643e2d'
    ivy='#236340'
    hull(m,color,'#6f422e','#e29b52','#b67a4b',.445,.572,1.365,.18)
    # Living mast with twisting roots and a stepped crown.
    spar(m,[(-.38,.31,0),(-.32,.91,.02),(-.5,1.33,.1),(-.29,1.94,-.041),(-.48,2.71,-.03)],
         [.248,.21,.15,.101,.044],bark,8)
    for i in range(6):
        a=i*tau/6
        spar(m,[(-.34,.95,0),(-.32+.32*cos(a),.56,.202*sin(a)),
                (-.32+.592*cos(a),.441,.51*sin(a))],[.073,.091,.022],bark)
    crown=[(-.77,2.29,.33,.602),(-1.12,1.98,-.22,.584),(-.54,2.68,-.07,.66),
           (.006,2.44,-.47,.568),(.222,2.15,.224,.465),(-.45,2.19,-.684,.497)]
    for i,(x,y,z,r) in enumerate(crown):
        spar(m,[(-.41,1.33,0),(-.39+.59*(x+.39),y-.491,z*.49),(x,y,z)],
             [.115,.097,.039],bark,6)
        m.ball((x,y-.073,z),(r,r*.432,r*.889),ivy,2)
        for j in range(7):
            a=j*2.4
            u=x+.612*r*cos(a)
            v=z+.528*r*sin(a)
            m.ball((u,y+.04,v),(.476*r,.359*r,.51*r),
                   [color,'#71b347','#99c95a'][j%3])
            if j%2==1:
                m.ball((u,y+.334*r,v),(.071,.086,.081),'#ffad77')
        m.ball((x,y+.15,z),(.74*r,.419*r,.67*r),'#92cb54' if i%2==0 else color,2)
        if z>0:
            m.rod((x,y,z+.19),(x,y-.398,z+.19),.009,bark,4)
            lantern(m,x,y-.645,z+.19)
    # A small shrine with a sweeping, tiled roof and lit interior.
    m.box((-.926,.822,0),(.596,.699,.737),bark)
    for s in SIDES:
        for i in range(3):
            x=-1.112+.185*i
            m.box((x,.87,.375*s),(.151,.321,.015),LAMP)
            m.box((x,.89,.387*s),(.167,.018,.019),bark)
            m.box((-.926+.305*s,.89,(i-1)*.217),(.016,.347,.143),LAMP)
        for i in range(10):
            t=i/9
            x=-1.388+.92*t
            y=1.153+.131*(1-2*t)**4
            spar(m,[(x,1.538,0),(x,1.225,.389*s),(x,y,.544*s)],
                 [.065,.074,.041],'#258883' if i%2==0 else '#216d72',5)
            if i in (0,9):
                m.ball((x,y,.55*s),.048,GOLD)
    m.rod((-1.412,1.535,0),(-.472,1.535,0),.055,GOLD)
    # Translucent-looking leaf veins, with each half billowing out of plane.
    m.cyl((.53,.4,0),.042,1.497,bark,7,.022)
    for s in SIDES:
        top=(.563,1.94,.14*s)
        for i in range(6):
            a,b=i/6,(i+1)/6
            def leaf(t,v):
                spread=sin(t*pi)**.77
                return (.5+.36*t+spread*(.502*v+.138),
                        .591+1.577*t-.188*v*spread,
                        s*(.021+.28*t+spread*(.395+.131*v+.16*(1-v*v))))
            for j in range(6):
                u,v=j/3-1,(j+1)/3-1
                tint=('#bddf59' if j in (0,5) else color if j<3 else '#74be42')
                m.face([leaf(a,u),leaf(a,v),leaf(b,v),leaf(b,u)],tint)
            m.rod(leaf(a,0),leaf(b,0),.015,LIGHT,4)
            if i in (1,2,3,4):
                for direction in SIDES:
                    m.rod(leaf(a,0),leaf(b,direction),.01,LIGHT,3)
        m.rod(top,leaf(1,0),.013,bark,4)
        m.rod(leaf(.5,1),(1.32,.631,0),.012,GOLD,4)
        for i in range(15):
            x=-1.08+i*.144
            z=s*(.536-.23*abs(x)**3)
            h=.531+.097*x*x
            blade(m,(x,h,z),(x+.19*sin(i*4),h+.281+.091*cos(i),z+.264*s),
                  (.117,.01,0),color if i%2 else '#87bd38',(.03,.042,.044*s),(.018,.072,0))
            if i%3==1:
                m.ball((x,h+.138,z+.099*s),.079,'#ffc766')
        for j in range(3):
            x=-.87+j*.713
            for i in range(6):
                h=.612-.075*i
                u=x+.071*sin(i*1.36)
                z=s*(.609-.064*abs(u))
                m.ball((u,h,z),(.081,.094,.044),color if i%2 else '#8abd4b')
    blade(m,(1.14,.43,0),(1.677,1.08,0),(0,0,.172),GOLD,(.132,-.15,0),(.041,.03,0))


def star(m, p, size, color=LIGHT):
    x,y,z=p
    for i in range(8):
        def vertex(k):
            a=k*pi/4
            r=size*(.32 if k%2 else 1)
            return (x+r*cos(a),y+r*sin(a),z)
        for s in SIDES:
            m.face([(x,y,z+s*size*.32),vertex(i),vertex(i+1)],color)


def lunar(m, color):
    navy='#212558'
    blue='#4593bd'
    hull(m,color,navy,GOLD,'#5377a8',.394,.486,1.307,.327)
    # Open crescent over a star chamber at the stern.
    m.cyl((-.914,.39,0),.384,.536,navy,12,.362)
    for i in range(12):
        a=i*tau/12
        m.box((-.914+.376*cos(a),.709,.376*sin(a)),(.017,.233,.123),LAMP,-a)
    for h,r in [(.549,.398),(.86,.399),(.978,.37)]:
        m.cyl((-.914,h,0),r,.043,GOLD,12)
    m.ball((-.914,.937,0),(.389,.256,.389),blue,2)
    cx,cy=-1.047,1.71
    for i in range(22):
        def moon_point(k,j,s):
            t=k/22
            a=pi*.269+t*pi*1.462
            r=.669-j*.352*sin(pi*t)
            return (cx+r*cos(a),cy+r*sin(a),s*(.045+.073*sin(t*pi)))
        for s in SIDES:
            m.face([moon_point(i,0,s),moon_point(i,1,s),moon_point(i+1,1,s),
                    moon_point(i+1,0,s)],LIGHT)
            j=(s+1)//2
            m.face([moon_point(i,j,1),moon_point(i,j,-1),moon_point(i+1,j,-1),
                    moon_point(i+1,j,1)],GOLD)
    # Tilted orbital rings track a luminous four-pointed star.
    star(m,(cx+.12,cy,0),.201,LAMP)
    for j in range(2):
        def orbit(k):
            a=k*tau/22
            return (cx+.12+.327*cos(a),cy+.199*sin(a)+(1-2*j)*.163*cos(a),.268*sin(a))
        for i in range(22):
            m.rod(orbit(i),orbit(i+1),.016,GOLD if j else blue,4)
        m.ball(orbit(3+9*j),.06,LIGHT)

    # Star-chart sails with sewn hems. Use the same curved surface for the
    # seams and constellation to keep the gold inlay on the silk.
    for x,top,extent in [(-.122,2.945,.944),(.757,2.103,.782)]:
        m.cyl((x,.37,0),.042,top-.37,navy,8,.023)
        m.cyl((x,top-.133,0),.059,.148,GOLD,6,.036)
        star(m,(x,top+.087,0),.138,LAMP)
        for s in SIDES:
            m.rod((x,top-.11,0),(x-.14,.514,.379*s),.01,GOLD,4)
        def sail(t,v):
            w=extent*(1-t**1.19)
            return (x+w*(v-.218)+.13*sin(pi*t),.677+(top-.846)*t-.126*sin(v*pi)*(1-t),
                    (.48-v)*w+.251*sin(pi*t)*sin(pi*v))
        for i in range(10):
            a,b=i/10,(i+1)/10
            for j in range(9):
                u,v=j/9,(j+1)/9
                tint=GOLD if i==0 or j==0 else blue if i==1 or j==8 else color
                m.face([sail(a,u),sail(a,v),sail(b,v),sail(b,u)],tint)
            for j in (0,1):
                m.rod(sail(a,j),sail(b,j),.012,LIGHT,4)
        for side in SIDES:
            prev=None
            for k,(t,v) in enumerate([(.276,.26),(.397,.43),(.278,.719),(.491,.682),
                                      (.551,.349),(.696,.428)]):
                a,b,c=sail(t,v)
                p=(a+.022*side,b,c+.029*side)
                if prev:
                    m.rod(prev,p,.006,LIGHT,3)
                star(m,p,.051 if k%3 else .078,LIGHT)
                prev=p
        m.rod((x,top-.05,0),(x+extent,.731,0),.011,LIGHT,4)
    m.rod((.814,.551,0),(1.755,.966,0),.049,GOLD,7,.017)
    star(m,(1.733,.955,0),.13,LAMP)
    for s in SIDES:
        for i in range(4):
            x=-1.04+.577*i
            blade(m,(x+.26,.421,.455*s),(x-.421,.68+i*.06,.828*s),
                  (0,.086,0),blue,(0,-.129,.121*s),(0,.012,.037*s))
            star(m,(x,.494,.52*s),.072,LIGHT)


def dragon(m, color):
    iron='#251b36'
    slate='#49365b'
    copper='#cc7d48'
    ember='#ff5b37'
    hull(m,color,iron,copper,'#59374d',.544,.553,1.313,.283)
    # Ram prow and the extended lower jaw of a carved wyvern.
    spar(m,[(.832,.332,0),(1.242,.667,0),(1.129,1.127,0),(1.381,1.382,0)],
         [.359,.25,.184,.216],slate,8)
    m.ball((1.391,1.369,0),(.305,.195,.245),iron,2)
    spar(m,[(1.421,1.326,0),(1.695,1.296,0),(1.807,1.236,0)],
         [.161,.118,.092],slate,7)
    m.rod((1.345,1.198,0),(1.791,1.034,0),.129,iron,6,.067)
    for s in SIDES:
        m.ball((1.506,1.382,.213*s),(.092,.043,.033),ember)
        m.ball((1.545,1.381,.239*s),.024,LAMP)
        m.rod((1.215,1.536,.191*s),(1.601,1.415,.204*s),.075,copper,5,.014)
        for i in range(4):
            x=1.538+.074*i
            m.rod((x,1.252,.103*s),(x+.016,1.102-.017*(i%2),.086*s),.032,LIGHT,5,0)
        spar(m,[(1.343,1.472,.086*s),(1.105,1.65,.267*s),(.977,1.879,.366*s)],
             [.107,.069,0],GOLD,7)
        for i in range(3):
            blade(m,(1.34,1.352-.13*i,.177*s),(.887,1.562-.142*i,.529*s),
                  (0,.106,0),slate,ridge=(0,0,.067*s))
        for i in range(9):
            x=-.98+i*.237
            z=s*(.564-.149*x*x)
            blade(m,(x+.141,.538,z),(x-.241,.23,z+s*.031),
                  (.139,-.069,0),slate if i%2 else iron,ridge=(0,0,.073*s))
            m.rod((x,.517,z),(x-.091,.731,z+.112*s),.057,copper,5,0)
        for i in range(4):
            x=-.706+.421*i
            z=s*(.516-.064*x*x)
            m.rod((x,.294,z),(x,.32,z+.226*s),.087,iron,8,.065)
            m.rod((x,.317,z+.196*s),(x,.32,z+.227*s),.082,copper,8)
            m.rod((x,.32,z+.227*s),(x,.32,z+.232*s),.052,DARK,7)
    # An asymmetric pair of swept bat wings forms the two mainsails. Each
    # membrane is cut into scallops between articulated spars.
    for s in SIDES:
        x=-.015+s*.29
        h=2.793-.116*s
        wrist=(x+.087,h,.883*s)
        upper_arm=(x-.411,1.439,s*.71)
        spar(m,[(x,.453,.27*s),upper_arm,wrist],[.154,.091,.064],iron,7)
        m.ball(wrist,.103,copper)
        m.rod(wrist,(x+.195,h+.316,.92*s),.075,LIGHT,6,0)
        ends=[(x-1.388,h-.285,.893*s),(x-1.305,h-.972,1.087*s),
              (x-.999,1.267,1.164*s),upper_arm,(x+.31,.789,.624*s),
              (x+.51,1.275,.968*s),(x+.611,2.281,.941*s)]
        for i,b in enumerate(ends):
            m.rod(wrist,b,.044,iron,6,.022)
            if i!=3:
                m.rod(mix(wrist,b,.947),b,.046,GOLD,5,0)
            if i==0:
                continue
            a=ends[i-1]
            def web(t,v):
                d=sin(pi*v)
                u=t-.16*t*t*d
                px,py,pz=mix(wrist,mix(a,b,v),u)
                return (px,py,pz+s*d*.09*sin(pi*t))
            for j in range(6):
                t,u=j/6,(j+1)/6
                for k in range(6):
                    v,w=k/6,(k+1)/6
                    dye=DARK if not j else color if k in (1,2,3,4) else '#602b90'
                    if j==5:
                        dye='#bc73dc'
                    m.face([web(t,v),web(t,w),web(u,w),web(u,v)],dye)
        # Finned keep with narrow glowing arrow slits.
        m.box((-.984,.899,.224*s),(.519,.615,.212),iron)
        for i in range(3):
            m.box((-1.142+.149*i,.935,.341*s),(.058,.217,.019),LAMP)
        m.cyl((-.985,1.21,.205*s),.311,.435,slate,6,.018)
        m.cyl((-.985,1.58,.205*s),.054,.161,GOLD,6,0)
    spar(m,[(-1.134,.509,0),(-1.541,.918,0),(-1.711,1.467,0)],
         [.177,.123,.055],iron,7)
    for s in SIDES:
        blade(m,(-1.693,1.389,0),(-1.803,1.989,.447*s),
              (.097,0,0),color,ridge=(0,.033,.041*s))


def ship(m, level, color):
    {16:phoenix, 17:grove, 18:lunar, 19:dragon}[level](m,color)
