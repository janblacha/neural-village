"""A miniature valley. Coordinates and decorative details are display-only."""
from math import cos, sin, hypot, tau
from random import Random

from .mesh import Mesh

PLACES = ((0, -2.6), (-10.9, -8.7), (-12.5, 6), (13.5, 5.5))
LABELS = ((0, 9.3), (-11.6, -4.4), (-13, 11.6), (11.5, 11.6))
# Waypoints are ordered from each clearing toward the village square.
ROUTES = ((), ((-6,-7.6),(-4,-4.5)), ((-9,4),(-6,0)), ((10.8,0),(5,0),(4,-2)))
NAMES = ("Village", "Berry bushes", "Forest", "Gold mine")
COATS = (0xC84A35, 0x346CB1, 0xE99B29, 0x87487D, 0x319F88, 0xBB5533, 0x4955A2, 0xD87086)
TIMBER, OAK, DARK = 0x955C36, 0xCA8A4D, 0x54382C
ROCKS = (0x90949B, 0x78818B, 0xA7A59B, 0xB9B2A2)


def river(y):
    return 7.1 + 1.65*sin(y*.26 + .4) + .75*sin(y*.47)


def shadow(m, x, y, rx, ry):
    for scale, alpha in ((1.2, .11), (.92, .16), (.68, .19)):
        m.oval(x+rx*.2, y+ry*.16, .075, rx*scale, ry*scale, 0x293526, alpha)


def pine(m, shade, x, y, size, rng):
    shadow(shade, x, y, size*.39, size*.32)
    m.taper(x, y, 0, size*.075, size*.048, size*.52, TIMBER, 6)
    cols = rng.choice(((0x205847, 0x29745A, 0x49915F), (0x235C51, 0x327B62, 0x56A171),
                       (0x2C6247, 0x468445, 0x73A847), (0x1B5350, 0x25665B, 0x40856C)))
    for i, col in enumerate(cols):
        m.taper(x, y, size*(.22+i*.185), size*(.275-.049*i), 0, size*.45, col, 8, 1, x+i*.2)


def barrel(m, x, y, size=.32, z=0):
    m.taper(x, y, z, size, size, size*1.52, OAK, 10)
    for k in (.21, 1.13):
        m.taper(x, y, z+size*k, size*1.04, size*1.04, size*.17, DARK, 10)


def building(root, x, y, scale, angle, roof, granary=False):
    """Timber frame, plaster infill, overlapping red tiles and ridge cap."""
    m = Mesh()
    def box(u, v, z, w, d, h, col):
        m.box(u, v, z, w, d, h, col)
    box(0, 0, 0, 3.1, 2.25, .35, 0x969187)
    box(0, 0, .35, 3, 2.12, 1.52, 0xFFE0A1)
    for u in (-1.42, -.5, .5, 1.42):
        box(u, 0, .31, .12, 2.25, 1.6, TIMBER)
    box(0, 0, 1.61, 3.13, 2.26, .17, TIMBER)
    box(0, -1.11, .33, .85, .12, 1.28, DARK)
    for i in range(5):
        box((i-2)*.15, -1.18, .34, .135, .07, 1.19, TIMBER)
    for z in (.54, 1.33):
        box(0, -1.24, z, .77, .05, .09, OAK)
    for side in (-1, 1):
        for u, col, w in ((.96, TIMBER, .59), (.96, 0x493932, .45), (.96, 0xFFBD53, .32)):
            box(side*u, -1.16+w*.1, .8, w, .08, w, col)
        box(.96*side, -1.18, .8, .055, .05, .43, DARK)
        m.face([(side*1.5, v, z) for v, z in ((-1.09, 1.75), (1.09, 1.75), (0, 2.97))], TIMBER)
        box(side*1.5, 0, 2, .07, .45, .43, DARK)
        box(side*1.52, 0, 2.05, .07, .34, .3, 0xFFC564)
        box(side*1.5, 0, .35, .1, .14, 1.35, TIMBER)
        for k in range(5):
            v = k*.28
            z = 3.04-v*.94
            m.face([(u, side*b, c) for u, b, c in
                    ((-1.74, v, z), (1.74, v, z), (1.74, v+.3, z-.28), (-1.74, v+.3, z-.28))],
                   roof, (1 if side < 0 else .7)*(.96+.04*(k%2)))
            box(0, side*(v+.29), z-.34, 3.5, .06, .07, roof)
    box(0, 0, 2.98, 3.55, .19, .14, 0xFE9252 if granary else roof)
    for k in range(3):
        box(0, -1.29-k*.22, 0, 1.15, .26, .34-k*.1, OAK)
    box(1.09, .4, 2.25, .42, .42, 1.05, 0x96847A)
    box(1.09, .4, 3.26, .51, .51, .15, 0x604E45)
    if granary:
        box(-.8, 0, 3, .07, .07, 1.25, DARK)
        m.face([(u, 0, z) for u, z in ((-.8, 4.23), (.19, 3.99), (-.8, 3.71))], 0xFFCA49)
    node = m.attach(root,"granary" if granary else "house")
    node.set_pos(x,y,0)
    node.set_h(angle)
    node.set_scale(scale)


def mine(m, shade, rng):
    x, y = 11.5, 10
    shadow(shade, x, y, 4, 3)
    for u, v, r, h in ((-2.6, .7, 1.85, 2.2), (-1.6, 1.8, 2, 3.4), (.5, 1.5, 2.3, 4.3),
                       (2.5, 1, 1.9, 2.8), (2, -.55, 1.25, 1.6), (-1.6, -.55, 1.12, 1.6)):
        m.taper(x+u, y+v, 0, r*1.17, r*.52, h, rng.choice(ROCKS), 7, .9, u)
    m.box(x, y-.44, 0, 2.4, 2.48, 2.15, 0x382F30)
    for side in (-1, 1):
        m.box(x+side*1.18, y-1.72, 0, .34, .38, 2.24, TIMBER)
        m.box(x+side*1.18, y-1.73, .1, .41, .44, .44, DARK)
        m.box(x+side*.45, y-3.95, .15, .11, 4.72, .11, 0x575659)
        for k in range(4):
            m.stone(x+side*(1.6+rng.random()), y-1.8-rng.random()*.4, 0, rng.uniform(.21,.5),
                    rng.choice((0xEFA62A, 0xFFCD4A, 0x938B81)))
    for j in range(9):
        m.box(x, y-1.87-j*.54, .06, 1.46, .22, .1, TIMBER)
    m.box(x, y-1.69, 2.08, 3.18, .52, .39, OAK)
    m.box(x, y-1.8, 2.47, 2.63, .42, .14, DARK)
    m.box(x, y-4.9, .32, 1.23, .86, .65, TIMBER)
    m.box(x, y-4.9, .86, 1.34, .96, .16, DARK)
    for k in range(6):
        m.stone(x+rng.uniform(-.45,.45), y-4.9+rng.uniform(-.25,.25), .99, .21, 0xFFC442)


def path(m, points, width, rng):
    for (x, y), (a, b) in zip(points, points[1:]):
        n = int(hypot(a-x, b-y)*2)+1
        for i in range(n+1):
            t = i/n
            u, v = x+t*(a-x), y+t*(b-y)
            r = width*rng.uniform(.94, 1.13)
            m.oval(u, v, .016, r, r, 0xCCA867)
            m.oval(u, v, .021, r*.85, r*.85, 0xE7C184)
            m.oval(u+rng.uniform(-r,r), v+rng.uniform(-r,r), .023, .11, .06, 0xD3AF73)


def valley(root, cfg):
    rng = Random(254)
    m, shade = Mesh(), Mesh()
    # Faceted meadow with a few broad patches of darker grass.
    def point(i, j):
        return (i*2.7+rng.uniform(-.8, .8), j*2.7+rng.uniform(-.8, .8), -.01)
    grid = {(i,j):point(i,j) for i in range(-23,24) for j in range(-23,24)}
    for i in range(-23,23):
        for j in range(-23,23):
            a,b,c,d = [grid[k] for k in ((i,j), (i+1,j), (i+1,j+1), (i,j+1))]
            level = .99 + .035*sin(i*1.25+j*.52) + .034*cos(.9*j-i*.41)
            for tri in ((a,b,c), (a,c,d)):
                m.face(tri, 0x94BC55, level+rng.uniform(-.03,.03))

    for i in range(1,len(PLACES)):
        path(m, [PLACES[i], *ROUTES[i], PLACES[0]], .89, rng)
    path(m, [PLACES[0],(0,1)], .89, rng)
    for x, y in PLACES:
        for i in range(13):
            m.oval(x+rng.uniform(-1.9,1.9), y+rng.uniform(-.95,.95), .019, 1.7, 1.55, 0xE7C184)
    # River, pale shallows, ripples and a plank bridge.
    for j in range(-88,88):
        y = j*.6
        for w, z, col in ((2.02,.027,0xCEB577), (1.76,.029,0x74D1BC), (1.4,.032,0x41B9B8),
                          (.96,.035,0x2EA5AE)):
            m.face([(river(v)+s*w,v,z) for v,s in ((y,-1),(y,1),(y+.6,1),(y+.6,-1))], col)
        for _ in range(2):
            m.oval(river(y)+rng.uniform(-1.6,1.6), y+rng.random(), .04, rng.uniform(.08,.38),
                   .036, rng.choice((0x8ED7C7,0x64C9C4,0xC1EDCE)))
        if abs(y) > 2 and rng.random() < .63:
            m.stone(river(y)+rng.choice((-1,1))*rng.uniform(1.35,2.1), y, .01, rng.uniform(.11,.52), rng.choice(ROCKS))
    for j in range(16):
        m.box(4.85+j*.4, 0, .09, .38, 2.16+rng.random()*.15, .16, rng.choice((0xB87540,OAK,0xBA7848)))
    for side in (-1,1):
        for x in (4.9,6.9,8.9,10.9):
            m.box(x, side*1.02, .08, .24, .24, .99, TIMBER)
            m.box(x, side*1.02, .88, .27, .27, .09, DARK)
        m.box(7.9, side*1.02, .68, 6.25, .15, .18, OAK)

    if cfg.GRANARY:
        shadow(shade, -.55, 1.35, 2.8, 2.05)
        building(root, -.55, 1.35, 1.31, 21, 0xD85432, True)
        for x,y in ((1.8,.4),(2.4,.15),(2.25,.91),(-3.04,-.32)):
            barrel(m, x, y)
    if cfg.GOLD_MINE:
        mine(m, shade, rng)
    # Garden beds next to the granary.
    for i in range(4):
        m.box(-5.96+i*.67, 1.85, .035, .56, 2.75, .12, 0x955A34)
    for y in (.22,3.55):
        for i in range(4):
            m.box(-6.49+i*1.08, y, 0, .15, .15, .81, TIMBER)
        for z in (.22,.55):
            m.box(-4.89, y, z, 3.45, .11, .12, OAK)
    # Log pile on the forest fringe.
    for i in range(3):
        for j in range(3-i):
            m.box(-15.9, 4.5+j*.47+i*.22, i*.4, 2.4, .44, .42, TIMBER)
            m.box(-15.9, 4.5+j*.47+i*.22, i*.4+.4, 2, .4, .04, OAK)
    for x, y in [(-15,8),(-12,9),(-10,8),(-9,6),(-16,6),(-14,10),(-11,11)]:
        pine(m, shade, x, y, rng.uniform(3.1,5.1), rng)

    fruit = Mesh()
    for j in range(17):
        angle = tau*j/17
        x,y = -11+4.25*cos(angle), -8.7+3.05*sin(angle)
        if x > -8.8 and y > -9:
            continue
        r = rng.uniform(.68, 1.15)
        shadow(shade,x,y,r,.84*r)
        m.stone(x,y,.04,r,rng.choice((0x467A35,0x5E912F,0x3D813F)))
        for _ in range(9):
            a = rng.random()*tau
            fruit.stone(x+r*.68*cos(a), y+r*.53*sin(a), r*.78, .135, rng.choice((0xDC274A,0xFD4F46)))
    for x,y in ((-7.9,-10.9),(-8.8,-11.6),(-15.9,-8.3),(-14.6,-6.3)):
        m.stone(x,y,.03,rng.uniform(.52,1.04),rng.choice(ROCKS))

    for _ in range(1080):
        x,y = rng.uniform(-41,41),rng.uniform(-36,36)
        if abs(x-river(y)) < 2.45 or (abs(x)<17 and -13 < y < 14):
            continue
        if sin(.6*x)+cos(.48*y) < -.8:
            continue
        pine(m,shade,x,y,rng.uniform(1.65,5.6),rng)
    for x,y in ((-6,9),(-5,8),(-3,10),(2.8,6),(4.5,8),(-16,-1),(-14,-1.8),
                (-15,-3),(12,-4),(14,-3),(16,-5),(10,-7),(12,-8),(1,-12),(2,-13),(-4,-12)):
        pine(m,shade,x,y,rng.uniform(2.4,4.5),rng)
    for _ in range(3000):
        x,y = rng.uniform(-29,29),rng.uniform(-25,25)
        if abs(x-river(y)) < 1.94:
            continue
        if rng.random() < .96:
            m.oval(x,y,.003,rng.uniform(.09,.29),rng.uniform(.055,.16),
                   rng.choice((0xAECA60,0x81AC4F,0xA1C055)),n=6)
        else:
            for j in range(5):
                m.oval(x+rng.uniform(-.4,.4),y+rng.uniform(-.3,.3),.007,.085,.076,
                       rng.choice((0xFFF9BD,0xFFDE51)),n=6)
    m.attach(root,"valley")
    shade.attach(root,"soft shadows",True)
    return fruit.attach(root,"berries")


def villager(root, pid):
    """Separate boots for the walking cycle, with a consistent outfit per person."""
    node = root.attach_new_node("villager")
    m = Mesh()
    coat = COATS[pid % len(COATS)]
    hair = (0x5B3426,0x9E5228,0x492F2B,0xE2A14D)[pid*7 % 4]
    m.taper(0,0,.33,.31,.215,.5,coat,8,.78)
    m.taper(0,0,.46,.305,.296,.074,DARK,8,.8)
    for side in (-1,1):
        m.box(side*.286,0,.51,.137,.22,.28,coat)
        m.box(side*.286,-.025,.42,.13,.17,.13,0xF9BA82)
    m.box(0,0,.83,.5,.46,.5,0xFFCA92)
    m.box(0,0,1.19,.56,.52,.19,hair)
    m.box(0,.19,.94,.54,.16,.34,hair)
    m.box(-.17,-.22,1.12,.17,.09,.16,hair)
    for side in (-1,1):
        m.box(side*.119,-.237,.99,.05,.034,.086,0x382F30)
    m.box(0,-.02,.77,.53,.49,.108,0xFFCF65)
    if pid % 3 == 1:
        m.taper(0,0,1.29,.35,.36,.065,coat)
        m.taper(0,0,1.35,.27,.15,.16,coat)
    m.attach(node,"body")
    legs = []
    for side in (-1,1):
        b = Mesh()
        b.box(side*.13,0,.04,.176,.21,.33,0x4C403A)
        b.box(side*.13,-.04,0,.19,.27,.14,DARK)
        legs.append(b.attach(node,"boot"))
    shade = Mesh()
    shadow(shade,0,0,.51,.37)
    shade.attach(node,"shadow",True)
    return node, legs
