"""나의 나무 정원 — Blender 나무 모델 생성기.

Blender 안에서 실행한다 (Scripting 탭 또는 blender --background --python).
소재 4종 × 6단계 나무를 만들어 GLB로 내보낸다.

    blender --background --python tools/garden/build_trees.py -- --out src/api/static/garden/models
    blender --background --python tools/garden/build_trees.py -- --species citrus --stages 5 6

규격 (정원 페이지가 기대하는 것)
  · 파일 이름: {out}/{species}/stage{1..6}.glb
  · 원점은 줄기 밑동, 위쪽 +Y(glTF), 1 unit = 1 m
  · 이름에 leaves / fruit 가 들어간 메시는 페이지에서 바람에 흔들린다
  · 색은 정점 색(COLOR_0)에 담고 텍스처는 쓰지 않는다
  · Draco 압축으로 내보낸다 (--no-draco 로 끌 수 있다)
"""
import math
import os
import random
import sys

import bpy
from mathutils import Quaternion, Vector, noise

UP = Vector((0, 0, 1))
SUN = Vector((0.45, -0.55, 0.7)).normalized()
TAU = math.tau
GOLDEN = math.radians(137.5)

# 단계별 목표 높이(m). 정원 페이지의 STAGES[].h와 같다.
STAGE_H = {1: 0.25, 2: 0.4, 3: 0.85, 4: 1.75, 5: 4.0, 6: 4.0}


# ───────────────────────── 색 ─────────────────────────
def hexc(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def shade(c, k):
    return tuple(max(0.0, min(1.0, x * k)) for x in c)


def to_linear(c):
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


def jitter(c, rng, amt):
    """밝기와 색조를 살짝 흔든다."""
    k = 1 + rng.uniform(-amt, amt)
    warm = rng.uniform(-amt, amt) * 0.6
    return (min(1, c[0] * k + warm * 0.5), min(1, c[1] * k), max(0, c[2] * k - warm * 0.3))


# ───────────────────────── 메시 누적 ─────────────────────────
class MeshBuf:
    """정점·면·정점 색을 모았다가 Blender 메시 하나로 만든다."""

    def __init__(self):
        self.v, self.f, self.c = [], [], []

    def vert(self, p, col):
        self.v.append((p[0], p[1], p[2]))
        self.c.append(col)
        return len(self.v) - 1

    def face(self, *idx):
        self.f.append(idx)

    def tris(self):
        return sum(len(f) - 2 for f in self.f)

    def build(self, name, mat, coll, smooth=True):
        if not self.f:
            return None
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        me.validate(clean_customdata=False)
        attr = me.color_attributes.new("Col", "BYTE_COLOR", "POINT")
        flat = []
        for c in self.c:
            flat.extend((*to_linear(c), 1.0))
        attr.data.foreach_set("color", flat)
        me.color_attributes.active_color = attr
        me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
        me.materials.append(mat)
        me.update()
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        return ob


# ───────────────────────── 재질 ─────────────────────────
def material(name, rough, double=False, spec=0.5):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    ca = next((n for n in nt.nodes if n.type == "VERTEX_COLOR"), None)
    if ca is None:
        ca = nt.nodes.new("ShaderNodeVertexColor")
        ca.location = (bsdf.location.x - 260, bsdf.location.y)
    ca.layer_name = "Col"
    nt.links.new(ca.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    for key in ("Specular IOR Level", "Specular"):
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = spec
            break
    m.use_backface_culling = not double
    return m


def materials():
    return {
        "bark": material("TG_Bark", 0.9, spec=0.25),
        "leaf": material("TG_Leaf", 0.55, double=True, spec=0.45),
        "flower": material("TG_Flower", 0.7, double=True, spec=0.3),
        "fruit": material("TG_Fruit", 0.38, spec=0.6),
        "soil": material("TG_Soil", 0.95, spec=0.15),
        "wood": material("TG_Wood", 0.8, spec=0.25),
    }


# ───────────────────────── 소재 정의 ─────────────────────────
SPECIES = {
    "citrus": dict(
        name="귤나무",
        bark=("#4a3524", "#8a6a4a"), moss="#5d6b2f",
        leaf=("#0c3317", "#2c6a24", "#9cc94a"), leaf_shape="oval", leaf_len=0.12, leaf_w=0.46,
        crown="round", trunk_clear=0.36, kids=(10, 5, 4, 3), angle=(55, 44, 40, 38),
        ratio=(0.42, 0.55, 0.5, 0.55), photo=0.10, grav=0.02, r0=0.15, leaf_level=2,
        leaves_per_m=20, clump_r=0.34, clump_n=40, fruit="orange", fruit_n=90, fruit_r=0.075,
        blossom=("#ffffff", "#fff6d8", "#f2c94c"), blossom_n=90,
        seed=("#e9c27a", "#a8743a"), seed_shape="tear",
    ),
    "apple": dict(
        name="사과나무",
        bark=("#3f3128", "#7c6656"), moss="#66733a",
        leaf=("#1d4a1c", "#4f8f2e", "#c2df68"), leaf_shape="oval", leaf_len=0.11, leaf_w=0.5,
        crown="spread", trunk_clear=0.36, kids=(8, 5, 4, 3), angle=(55, 46, 42, 38),
        ratio=(0.5, 0.55, 0.5, 0.55), photo=0.05, grav=0.05, r0=0.16, leaf_level=2,
        leaves_per_m=26, clump_r=0.34, clump_n=54, fruit="apple", fruit_n=70, fruit_r=0.068,
        blossom=("#ffffff", "#ffd6de", "#f2c94c"), blossom_n=70,
        seed=("#5a3420", "#8a5532"), seed_shape="tear",
    ),
    "cherry": dict(
        name="벚나무",
        bark=("#3b2a2a", "#7a5a55"), moss="#5f6a3a",
        leaf=("#2e5e24", "#62a03a", "#b8dc6a"), leaf_shape="oval", leaf_len=0.13, leaf_w=0.45,
        crown="vase", trunk_clear=0.4, kids=(8, 5, 4, 3), angle=(46, 44, 40, 38),
        ratio=(0.5, 0.55, 0.52, 0.55), photo=0.08, grav=0.04, r0=0.15, leaf_level=2,
        leaves_per_m=26, clump_r=0.4, clump_n=30, fruit="cherry", fruit_n=70, fruit_r=0.03,
        blossom=("#ffc4d8", "#f28ab0", "#b63c68"), blossom_n=0,
        seed=("#e9d3b3", "#c3a07a"), seed_shape="round",
    ),
    "ginkgo": dict(
        name="은행나무",
        bark=("#433a30", "#8b7b68"), moss="#5d6a35",
        leaf=("#a87a10", "#f0bf1a", "#fff09a"), leaf_shape="fan", leaf_len=0.12, leaf_w=0.9,
        crown="cone", trunk_clear=0.2, kids=(16, 4, 3, 3), angle=(72, 40, 40, 36),
        ratio=(0.36, 0.55, 0.5, 0.55), photo=0.12, grav=0.03, r0=0.14, leaf_level=2,
        leaves_per_m=30, clump_r=0.27, clump_n=26, fruit="ginkgo", fruit_n=60, fruit_r=0.034,
        blossom=None, blossom_n=0,
        seed=("#f3ead0", "#cdbb8c"), seed_shape="oval",
    ),
}


# ───────────────────────── 줄기 뼈대 ─────────────────────────
class Branch:
    def __init__(self, pts, rads, level, parent=None):
        self.pts, self.rads, self.level, self.parent = pts, rads, level, parent
        self.length = sum((pts[i + 1] - pts[i]).length for i in range(len(pts) - 1))

    def at(self, t):
        """길이 비율 t(0~1)의 점, 접선, 반지름."""
        n = len(self.pts) - 1
        x = max(0.0, min(0.9999, t)) * n
        i = int(x)
        f = x - i
        p = self.pts[i].lerp(self.pts[i + 1], f)
        d = (self.pts[i + 1] - self.pts[i]).normalized()
        r = self.rads[i] + (self.rads[i + 1] - self.rads[i]) * f
        return p, d, r


def perp_basis(d):
    a = Vector((1, 0, 0)) if abs(d.x) < 0.9 else Vector((0, 1, 0))
    n = d.cross(a).normalized()
    return n, d.cross(n).normalized()


def grow(rng, start, direction, length, r0, r1, level, sp, step):
    """구불구불하게 자라는 가지 하나."""
    n = max(3, int(length / step))
    seg = length / n
    pts, rads = [start.copy()], [r0]
    d = direction.normalized()
    wob = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1)))
    for i in range(1, n + 1):
        t = i / n
        wob = (wob * 0.6 + Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))) * 0.4)
        amt = (0.05 if sp["crown"] == "cone" else 0.07) if level == 0 else 0.2
        d = (d + wob * amt + UP * sp["photo"] - UP * sp["grav"] * (level > 0) * t).normalized()
        pts.append(pts[-1] + d * seg)
        rads.append(r0 + (r1 - r0) * (t ** 0.8))
    return Branch(pts, rads, level)


def crown_len(sp, t):
    """줄기 높이 t(0~1)에서 나는 1차 가지 길이 배율 — 수관 모양을 정한다."""
    c = sp["crown"]
    if c == "round":
        return 0.55 + 0.6 * math.sin(math.pi * min(1, 0.2 + t * 0.85))
    if c == "spread":
        return 1.05 - 0.45 * t
    if c == "vase":
        return 0.8 + 0.35 * math.sin(math.pi * t)
    if c == "cone":
        return 1.15 - 0.95 * t
    return 1.0


def skeleton(rng, sp, height, max_level=3, kid_scale=1.0, r_scale=1.0):
    """줄기와 가지 목록. 첫 번째가 원줄기."""
    r0 = sp["r0"] * height / 4.0 * r_scale
    trunk_len = height * (0.82 if sp["crown"] == "cone" else 0.62)
    trunk = grow(rng, Vector((0, 0, 0)), Vector((rng.uniform(-.05, .05), rng.uniform(-.05, .05), 1)),
                 trunk_len, r0, r0 * 0.28, 0, sp, height * 0.025)
    out = [trunk]
    queue = [trunk]
    while queue:
        par = queue.pop(0)
        lv = par.level
        if lv >= max_level:
            continue
        k = max(1, round(sp["kids"][lv] * (kid_scale if lv == 0 else 1)))
        t0 = sp["trunk_clear"] if lv == 0 else 0.25
        az = rng.uniform(0, TAU)
        for j in range(k):
            t = t0 + (1 - t0) * (j + rng.uniform(0.1, 0.9)) / k
            if lv > 0:
                t = min(0.97, t)
            p, d, r = par.at(t)
            nb, bb = perp_basis(d)
            az += GOLDEN + rng.uniform(-0.3, 0.3)
            th = math.radians(sp["angle"][lv] + rng.uniform(-8, 8))
            if lv == 0:
                # 원줄기 가지는 수평 방향을 세계 기준으로 고르게 펼친다
                side = Vector((math.cos(az), math.sin(az), 0))
                cd = (UP * math.cos(th) + side * math.sin(th)).normalized()
                ln = height * sp["ratio"][0] * crown_len(sp, (t - t0) / (1 - t0 + 1e-6))
            else:
                side = nb * math.cos(az) + bb * math.sin(az)
                cd = (d * math.cos(th) + side * math.sin(th)).normalized()
                ln = par.length * sp["ratio"][lv] * (1.1 - 0.55 * t)
            ln *= rng.uniform(0.82, 1.15)
            cr0 = max(r * (0.62 if lv == 0 else 0.68), 0.004)
            child = grow(rng, p, cd, ln, cr0, max(cr0 * 0.3, 0.003), lv + 1, sp,
                         max(ln / 9, height * 0.02))
            child.parent = par
            out.append(child)
            queue.append(child)
    return out


# ───────────────────────── 메시 조각 ─────────────────────────
def tube(buf, pts, rads, sides, colfn, bark=None, cap=True):
    """평행 이동 좌표계로 만든 테이퍼 튜브."""
    n = len(pts)
    tans = [(pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized() for i in range(n)]
    nrm, _ = perp_basis(tans[0])
    rings = []
    for i in range(n):
        if i:
            ax = tans[i - 1].cross(tans[i])
            if ax.length > 1e-7:
                nrm = Quaternion(ax.normalized(), tans[i - 1].angle(tans[i])) @ nrm
        bin_ = tans[i].cross(nrm)
        ring = []
        for k in range(sides):
            th = TAU * k / sides
            dv = nrm * math.cos(th) + bin_ * math.sin(th)
            r = rads[i] * (bark(i, th, pts[i]) if bark else 1.0)
            p = pts[i] + dv * r
            ring.append(buf.vert(p, colfn(i / (n - 1), th, p)))
        rings.append(ring)
    for i in range(n - 1):
        a, b = rings[i], rings[i + 1]
        for k in range(sides):
            k2 = (k + 1) % sides
            buf.face(a[k], a[k2], b[k2], b[k])
    if cap:
        tip = buf.vert(pts[-1] + tans[-1] * rads[-1] * 0.6, colfn(1.0, 0, pts[-1]))
        last = rings[-1]
        for k in range(sides):
            buf.face(last[k], last[(k + 1) % sides], tip)


def frame_from(direction, normal_hint):
    """잎 좌표계: x=잎 방향, z=잎 앞면, y=옆."""
    x = direction.normalized()
    z = normal_hint - x * normal_hint.dot(x)
    if z.length < 1e-4:
        z, _ = perp_basis(x)
    z.normalize()
    return x, x.cross(z) * -1, z


def leaf(buf, base, direction, normal_hint, length, width, cols, shape="oval", fold=0.25, droop=0.18):
    """잎 한 장 (8정점 8삼각형). cols = (밑동, 가운데, 끝) 색."""
    x, y, z = frame_from(direction, normal_hint)
    L = length
    if shape == "fan":
        w = L * width
        pts = [
            (0.0, 0.0, 0.0),                                   # 0 잎자루 밑
            (0.34 * L, -0.012 * L, 0.02 * L),                  # 1
            (0.34 * L, 0.012 * L, 0.02 * L),                   # 2
        ]
        apex = Vector((0.34 * L, 0, 0.02 * L))
        arc = []
        for i, a in enumerate((-56, -28, 0, 28, 56)):
            rr = 0.66 * L * (0.78 if i == 2 else 1.0)
            ar = math.radians(a)
            arc.append((apex.x + math.cos(ar) * rr, math.sin(ar) * rr * (w / L) * 1.05, apex.z + 0.06 * L * (abs(a) / 56)))
        loc = pts + [tuple(apex)] + arc
        faces = [(0, 1, 2), (3, 4, 5), (3, 5, 6), (3, 6, 7), (3, 7, 8)]
        ccol = [cols[0], cols[0], cols[0], cols[1], cols[2], cols[2], cols[1], cols[2], cols[2]]
    else:
        hw = L * width * 0.5
        f = fold * hw
        loc = [
            (0, 0, 0),
            (0.3 * L, -0.86 * hw, -f), (0.3 * L, 0, 0), (0.3 * L, 0.86 * hw, -f),
            (0.68 * L, -0.8 * hw, -f - droop * 0.3 * L), (0.68 * L, 0, -droop * 0.35 * L),
            (0.68 * L, 0.8 * hw, -f - droop * 0.3 * L),
            (L, 0, -droop * L),
        ]
        faces = [(0, 1, 2), (0, 2, 3), (1, 4, 5), (1, 5, 2), (2, 5, 6), (2, 6, 3), (4, 7, 5), (5, 7, 6)]
        ccol = [cols[0], cols[1], cols[1], cols[1], cols[2], cols[1], cols[2], cols[2]]
    idx = []
    for (a, b, c), col in zip(loc, ccol):
        p = base + x * a + y * b + z * c
        idx.append(buf.vert(p, col))
    for fc in faces:
        buf.face(*[idx[i] for i in fc])


def flower(buf, center, normal, radius, cols, rng, petals=5):
    """꽃잎 5장 꽃 (16정점 10삼각형). cols = (꽃잎 끝, 꽃잎 밑, 꽃술)."""
    nrm = normal.normalized()
    a, b = perp_basis(nrm)
    c = buf.vert(center + nrm * radius * 0.12, cols[2])
    rot = rng.uniform(0, TAU)
    for i in range(petals):
        ang = rot + TAU * i / petals
        dv = a * math.cos(ang) + b * math.sin(ang)
        sv = a * math.cos(ang + math.pi / 2) + b * math.sin(ang + math.pi / 2)
        pl = buf.vert(center + dv * radius * 0.45 + sv * radius * 0.32 + nrm * radius * 0.12, cols[1])
        pt = buf.vert(center + dv * radius + nrm * radius * 0.32, cols[0])
        pr = buf.vert(center + dv * radius * 0.45 - sv * radius * 0.32 + nrm * radius * 0.12, cols[1])
        buf.face(c, pr, pt)
        buf.face(c, pt, pl)


def ellipsoid(buf, center, rx, ry, rz, colfn, seg=12, rings=8, axis=None, dimple=0.0, bump=None):
    """구(타원체). colfn(v): v는 -1(아래)~1(위) 높이. axis가 있으면 그 방향이 위."""
    up = axis.normalized() if axis else UP
    a, b = perp_basis(up)
    top = buf.vert(center + up * rz * (1 - dimple), colfn(1.0))
    rows = []
    for j in range(1, rings):
        phi = math.pi * j / rings
        h = math.cos(phi)
        s = math.sin(phi)
        row = []
        for i in range(seg):
            th = TAU * i / seg
            k = 1.0
            if bump:
                k = bump(th, h)
            hz = h
            if dimple and h > 0.6:
                hz = h - dimple * (h - 0.6) * 2.2
            p = center + (a * math.cos(th) * rx * s + b * math.sin(th) * ry * s) * k + up * rz * hz
            row.append(buf.vert(p, colfn(h)))
        rows.append(row)
    bot = buf.vert(center - up * rz, colfn(-1.0))
    for i in range(seg):
        buf.face(top, rows[0][(i + 1) % seg], rows[0][i])
    for j in range(len(rows) - 1):
        r1, r2 = rows[j], rows[j + 1]
        for i in range(seg):
            i2 = (i + 1) % seg
            buf.face(r1[i], r1[i2], r2[i2], r2[i])
    last = rows[-1]
    for i in range(seg):
        buf.face(bot, last[i], last[(i + 1) % seg])


def soil_mound(buf, rng, radius, height, cols, pebbles=6, seed_off=0.0):
    """흙더미. 가운데가 볼록하고 가장자리가 풀밭에 묻힌다."""
    rings, seg = 7, 28
    center = buf.vert((0, 0, height), cols[1])
    rows = []
    for j in range(1, rings + 1):
        t = j / rings
        row = []
        for i in range(seg):
            th = TAU * i / seg
            n = noise.noise(Vector((math.cos(th) * 1.7 + seed_off, math.sin(th) * 1.7, t * 2)))
            r = radius * t * (1 + 0.12 * n)
            z = height * (1 - t * t) ** 1.4 + 0.25 * height * n * (1 - t) - 0.012 * t
            col = mix(cols[1], cols[0], t * 0.8 + 0.25 * n)
            row.append(buf.vert((math.cos(th) * r, math.sin(th) * r, z), col))
        rows.append(row)
    for i in range(seg):
        buf.face(center, rows[0][i], rows[0][(i + 1) % seg])
    for j in range(rings - 1):
        r1, r2 = rows[j], rows[j + 1]
        for i in range(seg):
            i2 = (i + 1) % seg
            buf.face(r1[i], r2[i], r2[i2], r1[i2])
    for _ in range(pebbles):
        a = rng.uniform(0, TAU)
        d = radius * rng.uniform(0.35, 0.85)
        t = d / radius
        z = height * (1 - t * t) ** 1.4
        s = radius * rng.uniform(0.04, 0.08)
        g = rng.uniform(0.55, 0.75)
        ellipsoid(buf, Vector((math.cos(a) * d, math.sin(a) * d, z)), s, s * rng.uniform(.7, 1), s * 0.6,
                  lambda h, g=g: (g, g * 0.97, g * 0.92), seg=6, rings=4)


# ───────────────────────── 나무 조립 ─────────────────────────
class Tree:
    def __init__(self, sp, rng):
        self.sp, self.rng = sp, rng
        self.bark, self.leaves, self.flowers, self.fruit = MeshBuf(), MeshBuf(), MeshBuf(), MeshBuf()
        self.soil, self.wood, self.seed = MeshBuf(), MeshBuf(), MeshBuf()
        self.leaf_spots = []   # (위치, 가지 방향) 열매·꽃 자리 후보

    # 줄기 ------------------------------------------------------------
    def bark_mesh(self, branches, height):
        sp = self.sp
        dark, light = hexc(sp["bark"][0]), hexc(sp["bark"][1])
        moss = hexc(sp["moss"])
        phase = self.rng.uniform(0, TAU)
        for br in branches:
            lv = br.level
            sides = (16, 10, 7, 5, 4)[min(lv, 4)]

            def bark(i, th, p, lv=lv):
                k = 1.0 + 0.035 * math.sin(th * 7 + p.z * 9) + 0.04 * noise.noise(p * 7)
                if lv == 0:
                    h = max(0.0, p.z)
                    flare = math.exp(-h / (0.07 * height + 0.02))
                    lobes = 0.55 + 0.45 * max(0.0, math.cos(5 * th + phase)) ** 2
                    k += (0.9 if height > 3 else 0.35) * flare * lobes
                return k

            def col(t, th, p, lv=lv):
                g = 0.5 + 0.5 * math.sin(th * 7 + p.z * 9)
                c = mix(shade(dark, 0.8), light, 0.25 + 0.5 * g + 0.25 * noise.noise(p * 3))
                c = mix(c, shade(dark, 0.75), 0.4 * math.exp(-max(0, p.z) / (0.12 * height)))
                if lv == 0 and p.z < height * 0.35:
                    m = max(0.0, math.sin(th + 0.6)) * (1 - p.z / (height * 0.35))
                    c = mix(c, moss, 0.45 * m * (0.6 + 0.4 * noise.noise(p * 11)))
                if lv >= 3:
                    c = mix(c, light, 0.3)
                return c

            tube(self.bark, br.pts, br.rads, sides, col, bark=bark)

    def roots(self, height, n=5):
        sp = self.sp
        dark, light = hexc(sp["bark"][0]), hexc(sp["bark"][1])
        rng = self.rng
        r0 = sp["r0"] * height / 4.0
        a0 = rng.uniform(0, TAU)
        for i in range(n):
            a = a0 + TAU * i / n + rng.uniform(-0.3, 0.3)
            d = Vector((math.cos(a), math.sin(a), 0))
            pts, rads = [], []
            m = 7
            ln = r0 * rng.uniform(2.4, 3.4)
            for j in range(m + 1):
                t = j / m
                p = d * (r0 * 0.4 + ln * t) + Vector((0, 0, r0 * 1.1 * (1 - t) ** 1.8 - r0 * 0.35 * t))
                p += Vector((-d.y, d.x, 0)) * math.sin(t * 3 + i) * r0 * 0.3
                pts.append(p)
                rads.append(r0 * 0.55 * (1 - t) ** 0.9 + 0.006)
            tube(self.bark, pts, rads, 7, lambda t, th, p: mix(shade(dark, 0.85), light, 0.35 + 0.3 * noise.noise(p * 6)))

    # 잎 --------------------------------------------------------------
    def leaf_cols(self, p, crown, rng, palette=None, local=None):
        dark, mid, light = palette or [hexc(c) for c in self.sp["leaf"]]
        c, rad, zmin, zmax = crown
        depth = 1 - min(1.0, (p - c).length / rad)          # 0 바깥 ~ 1 안쪽
        hgt = (p.z - zmin) / max(1e-6, zmax - zmin)
        sun = max(0.0, (p - c).normalized().dot(SUN))
        k = 0.05 + 0.45 * hgt + 0.3 * sun - 0.6 * depth
        if local is not None:                                 # 뭉치 안쪽 그늘
            k += 0.9 * (local - 0.55)
        base = mix(dark, mid, k + 0.3) if k < 0.5 else mix(mid, light, (k - 0.5) * 1.6)
        base = jitter(base, rng, 0.09)
        return (shade(base, 0.72), base, mix(base, light, 0.25))

    def leaves_on(self, branches, crown, leaf_len, per_m, min_level, t0=0.35, palette=None,
                  flowers=0.0, flower_cols=None, flower_r=0.03, leaf_scale=1.0):
        sp, rng = self.sp, self.rng
        for br in branches:
            if br.level < min_level:
                continue
            twig = br.level == max(b.level for b in branches) or not any(b.parent is br for b in branches)
            span = br.length * (1 - t0)
            n = max(3, int(span * per_m * (1.3 if twig else 0.7)))
            az = rng.uniform(0, TAU)
            for i in range(n):
                t = t0 + (1 - t0) * (i + rng.uniform(0, 1)) / n
                p, d, r = br.at(t)
                nb, bb = perp_basis(d)
                az += GOLDEN
                side = nb * math.cos(az) + bb * math.sin(az)
                ld = (d * 0.55 + side * 0.85 + UP * 0.25 + Vector((rng.gauss(0, .2), rng.gauss(0, .2), rng.gauss(0, .2)))).normalized()
                nh = (UP * 0.9 + (p - crown[0]).normalized() * 0.6 + Vector((rng.gauss(0, .35), rng.gauss(0, .35), 0)))
                ln = leaf_len * rng.uniform(0.75, 1.2) * leaf_scale * (0.75 + 0.35 * t)
                base = p + side * r
                if flowers and rng.random() < flowers:
                    fc = jitter(flower_cols[0], rng, 0.05), flower_cols[1], flower_cols[2]
                    flower(self.flowers, base + ld * flower_r * 1.4, (ld + nh.normalized()).normalized(),
                           flower_r * rng.uniform(.8, 1.2), fc, rng)
                else:
                    leaf(self.leaves, base, ld, nh, ln, sp["leaf_w"], self.leaf_cols(base, crown, rng, palette),
                         shape=sp["leaf_shape"], droop=rng.uniform(0.08, 0.25))
                self.leaf_spots.append((base, d, br.level))
            # 가지 끝 잎 뭉치
            p, d, r = br.at(1.0)
            for j in range(3 if twig else 2):
                a = az + TAU * j / 3
                nb, bb = perp_basis(d)
                side = nb * math.cos(a) + bb * math.sin(a)
                ld = (d + side * 0.55).normalized()
                if flowers and rng.random() < flowers:
                    fc = jitter(flower_cols[0], rng, 0.05), flower_cols[1], flower_cols[2]
                    flower(self.flowers, p + ld * flower_r, (ld + UP).normalized(), flower_r, fc, rng)
                else:
                    leaf(self.leaves, p, ld, UP + side * 0.3, leaf_len * 0.9 * leaf_scale, sp["leaf_w"],
                         self.leaf_cols(p, crown, rng, palette), shape=sp["leaf_shape"])
            self.leaf_spots.append((p, d, br.level))

    def clumps(self, branches, crown, leaf_len, radius, per_clump, palette=None, flowers=0.0,
               flower_cols=None, flower_r=0.03):
        """가지 끝마다 둥근 잎 뭉치를 얹어 풍성한 수관을 만든다."""
        sp, rng = self.sp, self.rng
        top = max(b.level for b in branches)
        c0 = crown[0]
        for br in branches:
            if br.level < top - (1 if top >= 3 else 0):
                continue
            ends = (1.0,) if br.level < top else (0.55, 1.0)
            for te in ends:
                p, d, r = br.at(te)
                out = (p - c0)
                out = out.normalized() if out.length > 1e-4 else UP
                cr = radius * rng.uniform(0.75, 1.2) * (0.8 if br.level < top else 1.0)
                cc = p + (out * 0.5 + UP * 0.35).normalized() * cr * 0.45
                n = int(per_clump * (cr / radius) ** 2)
                tint = rng.uniform(-0.18, 0.18)          # 뭉치마다 다른 색
                for _ in range(n):
                    v = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1)))
                    v.normalize()
                    v.z = v.z * 0.8 + 0.1
                    depth = rng.random() ** 0.35          # 겉면 쪽에 몰리게
                    q = cc + v * cr * depth
                    nh = (v * 0.7 + UP * 0.6 + out * 0.3)
                    tang = v.cross(UP)
                    if tang.length < 1e-3:
                        tang = Vector((1, 0, 0))
                    ld = (tang.normalized() * rng.choice((-1, 1)) + v * 0.6 - UP * 0.15 +
                          Vector((rng.gauss(0, .3), rng.gauss(0, .3), rng.gauss(0, .3)))).normalized()
                    if flowers and rng.random() < flowers:
                        fc = jitter(flower_cols[0], rng, 0.06), flower_cols[1], flower_cols[2]
                        flower(self.flowers, q, nh.normalized(), flower_r * rng.uniform(.8, 1.2), fc, rng)
                    else:
                        local = depth ** 2 * 0.6 + 0.45 * max(0.0, v.dot(SUN)) + 0.15 * max(0.0, v.z) + tint
                        leaf(self.leaves, q - ld * leaf_len * 0.4, ld, nh, leaf_len * rng.uniform(0.8, 1.15),
                             sp["leaf_w"], self.leaf_cols(q, crown, rng, palette, local), shape=sp["leaf_shape"],
                             droop=rng.uniform(0.08, 0.25))
                    if depth > 0.8:
                        self.leaf_spots.append((q, -UP, 3))

    # 열매 ------------------------------------------------------------
    def fruits(self, crown, kind, n, r):
        rng = self.rng
        c, rad, zmin, zmax = crown
        spots = [s for s in self.leaf_spots if s[2] >= 2 and (s[0] - c).length > rad * 0.55
                 and zmin + (zmax - zmin) * 0.12 < s[0].z < zmin + (zmax - zmin) * 0.88]
        rng.shuffle(spots)
        placed = []
        stem_col = hexc("#5b4a2a")
        for p, d, lv in spots:
            if len(placed) >= n:
                break
            if any((p - q).length < r * 3.2 for q in placed):
                continue
            placed.append(p)
            rr = r * rng.uniform(0.85, 1.15)
            stem = r * (0.5 if kind in ("orange", "apple") else 2.6)
            out = (p - c)
            out.z = 0
            out = out.normalized() if out.length > 1e-4 else Vector((1, 0, 0))
            if kind == "orange":
                ripe = rng.random()
                body = mix(hexc("#ff6400"), hexc("#ff9c0a"), ripe)
                if rng.random() < 0.15:
                    body = mix(body, hexc("#b7c24a"), 0.45)
                fc = p + out * rr * 0.9 + Vector((0, 0, -stem - rr * 0.6))
                ellipsoid(self.fruit, fc, rr, rr, rr * 0.9,
                          lambda h, b=body: mix(shade(b, 0.88), mix(b, hexc("#ffc04a"), 0.35), 0.5 + 0.5 * h) if h < 0.93 else hexc("#4a6b1f"),
                          seg=14, rings=9,
                          bump=lambda th, h: 1 + 0.012 * noise.noise(Vector((math.cos(th) * 9, math.sin(th) * 9, h * 9))))
                tube(self.fruit, [p, fc + Vector((0, 0, rr * 0.85))], [r * 0.07, r * 0.06], 4, lambda t, th, q: stem_col)
            elif kind == "apple":
                red = mix(hexc("#b3141f"), hexc("#e2372b"), rng.random())
                blush = hexc("#f2c14a") if rng.random() < 0.5 else hexc("#ef8a2f")
                fc = p + out * r * 0.3 + Vector((0, 0, -stem - rr))
                ph = rng.uniform(0, TAU)

                def acol(h, red=red, blush=blush):
                    c = mix(shade(red, 0.75), red, 0.5 + 0.5 * h)
                    return mix(c, blush, max(0.0, h - 0.55) * 1.4)

                ellipsoid(self.fruit, fc, rr, rr, rr * 0.92, acol, seg=14, rings=10, dimple=0.08,
                          bump=lambda th, h, ph=ph: 1 + 0.05 * math.cos(5 * th + ph) * (1 - abs(h)) - 0.08 * max(0, -h - 0.5))
                tube(self.fruit, [fc + Vector((0, 0, rr * 0.7)), p], [r * 0.08, r * 0.05], 4, lambda t, th, q: stem_col)
            else:
                # 버찌·은행: 긴 꼭지에 두 알씩
                if kind == "cherry":
                    body, hi = hexc("#7a0e1c"), hexc("#d3283a")
                else:
                    body, hi = hexc("#d9a521"), hexc("#f6d86a")
                for s in (-1, 1):
                    side = Vector((-out.y, out.x, 0)) * s
                    tip = p + side * r * 1.4 + out * r * 0.5 + Vector((0, 0, -stem))
                    mid = p.lerp(tip, 0.5) + side * r * 0.4 + Vector((0, 0, r * 0.3))
                    tube(self.fruit, [p, mid, tip], [r * 0.12, r * 0.1, r * 0.09], 3,
                         lambda t, th, q: mix(hexc("#5f7a2a"), stem_col, t) if kind == "cherry" else stem_col)
                    rz = rr * (1.0 if kind == "cherry" else 1.15)
                    ellipsoid(self.fruit, tip + Vector((0, 0, -rz * 0.9)), rr, rr, rz,
                              lambda h, b=body, hi=hi: mix(shade(b, 0.8), hi, 0.25 + 0.45 * max(0, h)),
                              seg=10, rings=7, dimple=0.15 if kind == "cherry" else 0)
        return len(placed)

    def blossoms(self, crown, n, cols, r):
        rng = self.rng
        c, rad, _, _ = crown
        spots = [s for s in self.leaf_spots if (s[0] - c).length > rad * 0.6]
        rng.shuffle(spots)
        cols = [hexc(x) for x in cols]
        for p, d, lv in spots[:n]:
            nh = ((p - c).normalized() + UP * 0.5).normalized()
            flower(self.flowers, p + nh * r * 0.6, nh, r * rng.uniform(0.85, 1.15), (jitter(cols[0], rng, 0.04), cols[1], cols[2]), rng)

    # 만들기 ------------------------------------------------------------
    def build(self, coll, mats, target_h):
        objs = []
        for buf, name, mat, smooth in (
            (self.soil, "soil", mats["soil"], True),
            (self.wood, "stake", mats["wood"], True),
            (self.seed, "seed", mats["fruit"], True),
            (self.bark, "trunk", mats["bark"], True),
            (self.leaves, "leaves", mats["leaf"], True),
            (self.flowers, "leaves_blossom", mats["flower"], True),
            (self.fruit, "fruit", mats["fruit"], True),
        ):
            ob = buf.build(name, mat, coll, smooth)
            if ob:
                objs.append(ob)
        # 목표 높이에 맞춘다 (흙더미는 빼고 식물 기준)
        zmax = 0.0
        for ob in objs:
            for v in ob.data.vertices:
                zmax = max(zmax, v.co.z)
        k = target_h / zmax if zmax > 0 else 1.0
        for ob in objs:
            ob.scale = (k, k, k)
        bpy.context.view_layer.update()
        for ob in objs:
            ob.data.transform(ob.matrix_basis)
            ob.matrix_basis.identity()
        return objs


def crown_of(branches):
    pts = [p for b in branches if b.level >= 1 for p in b.pts[len(b.pts) // 3:]]
    if not pts:
        pts = branches[0].pts
    c = sum(pts, Vector()) / len(pts)
    rad = max((p - c).length for p in pts)
    return c, rad, min(p.z for p in pts), max(p.z for p in pts)


# ───────────────────────── 단계별 ─────────────────────────
def seed_body(buf, sp, center, length, axis, rng):
    dark, light = hexc(sp["seed"][1]), hexc(sp["seed"][0])
    shape = sp["seed_shape"]
    rx = length * (0.36 if shape == "tear" else 0.42 if shape == "oval" else 0.5)

    def col(h):
        return mix(dark, light, 0.35 + 0.5 * (h * 0.5 + 0.5))

    def bump(th, h):
        k = 1.0
        if shape == "tear":
            k = 0.7 + 0.3 * (1 - h) ** 0.6 if h > 0 else 1.0
        k *= 1 + 0.03 * math.cos(th * 2)
        if abs(math.sin(th)) < 0.12:
            k *= 0.96   # 씨앗 가운데 골
        return k

    ellipsoid(buf, center, rx, rx * 0.95, length * 0.5, col, seg=16, rings=10, axis=axis, bump=bump)


def stage_seed(t, sp):
    rng = t.rng
    soil = (hexc("#4b3021"), hexc("#6e4b2f"))
    soil_mound(t.soil, rng, 0.18, 0.045, soil, pebbles=5)
    axis = Vector((0.55, 0.15, 1)).normalized()
    seed_body(t.seed, sp, Vector((0.0, 0.0, 0.1)), 0.15, axis, rng)
    # 틈으로 나온 어린뿌리와 새순 고리
    root = [Vector((0.02, 0.0, 0.07)), Vector((0.05, -0.02, 0.05)), Vector((0.075, -0.03, 0.03)), Vector((0.09, -0.02, 0.0))]
    tube(t.seed, root, [0.008, 0.007, 0.005, 0.002], 6, lambda a, th, p: mix(hexc("#f4ecd2"), hexc("#d9c9a0"), a))
    hook = [Vector((-0.02, 0.0, 0.14)), Vector((-0.025, 0.0, 0.18)), Vector((-0.015, 0.0, 0.215)),
            Vector((0.005, 0.0, 0.23)), Vector((0.022, 0.0, 0.22))]
    tube(t.leaves, hook, [0.011, 0.01, 0.01, 0.009, 0.006], 8,
         lambda a, th, p: mix(hexc("#b9d77a"), hexc("#6fae36"), a))
    leaf(t.leaves, hook[-1], Vector((0.4, 0.2, -1)), Vector((1, 0, 0.2)), 0.045, 0.6,
         (hexc("#8cc04a"), hexc("#a8d45a"), hexc("#c8e67a")), droop=0.1)


def stem_cols(a, top="#7fb23d", base="#6b5a3a"):
    return mix(hexc(base), hexc(top), min(1, a * 1.4))


def stage_sprout(t, sp):
    rng = t.rng
    soil_mound(t.soil, rng, 0.2, 0.05, (hexc("#4b3021"), hexc("#6e4b2f")), pebbles=5)
    pts = [Vector((0, 0, 0.03)), Vector((0.01, 0, 0.12)), Vector((0.0, 0.01, 0.21)), Vector((-0.012, 0.0, 0.28)), Vector((-0.01, -0.005, 0.32))]
    tube(t.bark, pts, [0.016, 0.014, 0.013, 0.012, 0.01], 9, lambda a, th, p: stem_cols(a, "#7fb53c", "#a8c070"))
    top = pts[-1]
    pale = (hexc("#5f9a2e"), hexc("#86c043"), hexc("#b4dc6a"))
    for s in (-1, 1):
        leaf(t.leaves, top, Vector((s, 0.1 * s, 0.4)), UP, 0.14, 0.72, pale, fold=0.15, droop=0.1)
    young = [hexc(c) for c in sp["leaf"]]
    yc = (young[1], mix(young[1], young[2], 0.5), young[2]) if sp["leaf_shape"] != "fan" else (hexc("#6f9a2a"), hexc("#94c043"), hexc("#b5d65e"))
    for s in (-1, 1):
        leaf(t.leaves, top + Vector((0, 0, 0.012)), Vector((0.15 * s, s, 1.6)), Vector((0, -s, 0.4)), 0.09,
             sp["leaf_w"], yc, shape=sp["leaf_shape"], droop=0.05)
    # 벗겨진 씨앗 껍질
    seed_body(t.seed, sp, Vector((0.07, 0.04, 0.045)), 0.06, Vector((0.8, 0.2, 0.3)), rng)


def stage_leaflet(t, sp):
    rng = t.rng
    soil_mound(t.soil, rng, 0.24, 0.055, (hexc("#4b3021"), hexc("#6e4b2f")), pebbles=6)
    br = grow(rng, Vector((0, 0, 0.0)), Vector((0.05, 0, 1)), 0.6, 0.014, 0.005, 0, dict(sp, photo=0.25, grav=0), 0.04)
    tube(t.bark, br.pts, br.rads, 9, lambda a, th, p: stem_cols(a))
    pal = [hexc(c) for c in sp["leaf"]]
    if sp["leaf_shape"] == "fan":
        pal = [hexc("#5c7d1f"), hexc("#86b33a"), hexc("#b9d65c")]
    n = 16
    az = 0.0
    for i in range(n):
        tt = 0.28 + 0.72 * i / (n - 1)
        p, d, r = br.at(tt)
        az += GOLDEN
        side = Vector((math.cos(az), math.sin(az), 0))
        ld = (side * 0.9 + UP * (0.35 + 0.5 * tt)).normalized()
        size = 0.13 * (0.8 + 0.5 * math.sin(math.pi * min(1, tt * 0.95)))
        k = 0.3 + 0.6 * tt
        cols = (shade(mix(pal[0], pal[1], k), 0.8), mix(pal[0], pal[1], k + 0.3), mix(pal[1], pal[2], k))
        # 짧은 잎자루
        pe = p + side * 0.02 + UP * 0.006
        tube(t.bark, [p, pe], [0.004, 0.003], 4, lambda a, th, q: hexc("#7fa040"), cap=False)
        leaf(t.leaves, pe, ld, UP + side * 0.25, size, sp["leaf_w"] * (1.25 if sp["leaf_shape"] != "fan" else 1), cols, shape=sp["leaf_shape"],
             droop=0.2 + 0.1 * (1 - tt))
    p, d, r = br.at(1.0)
    ellipsoid(t.leaves, p + d * 0.01, 0.009, 0.009, 0.018, lambda h: mix(pal[1], pal[2], 0.5 + h * 0.5), seg=6, rings=4, axis=d)


def stage_tree(t, sp, height, max_level, kid_scale, leaf_scale, per_m, stake=False, roots=True, mound=False,
               fruit=False, bloom=False, clump_k=1.0, r_scale=1.0):
    rng = t.rng
    br = skeleton(rng, sp, height, max_level=max_level, kid_scale=kid_scale, r_scale=r_scale)
    t.bark_mesh(br, height)
    if roots:
        t.roots(height)
    if mound:
        soil_mound(t.soil, rng, height * 0.2, height * 0.03, (hexc("#4b3021"), hexc("#6e4b2f")), pebbles=7)
    crown = crown_of(br)
    lcols = None
    flowers_frac, fcols, fr = 0.0, None, 0.0
    if sp is SPECIES["cherry"] and bloom:
        flowers_frac = 0.88
        fcols = [hexc(c) for c in sp["blossom"]]
        fr = 0.075 * height / 4
    if sp is SPECIES["cherry"] and fruit:
        flowers_frac = 0.35
        fcols = [hexc(c) for c in sp["blossom"]]
        fr = 0.065 * height / 4
    t.leaves_on(br, crown, sp["leaf_len"] * leaf_scale, per_m, sp["leaf_level"] if max_level >= 3 else 1,
                palette=lcols, flowers=flowers_frac, flower_cols=fcols, flower_r=fr)
    t.clumps(br, crown, sp["leaf_len"] * leaf_scale, sp["clump_r"] * height / 4, sp["clump_n"] * clump_k,
             palette=lcols, flowers=flowers_frac, flower_cols=fcols, flower_r=fr)
    if stake:
        top = height * 0.62
        tube(t.wood, [Vector((0.09, 0.03, -0.1)), Vector((0.09, 0.03, top))], [0.016, 0.014], 6,
             lambda a, th, p: mix(hexc("#a07a4c"), hexc("#c9a576"), 0.5 + 0.3 * math.sin(th * 3)))
        for z in (top * 0.55, top * 0.92):
            p, d, r = br[0].at(z / br[0].length)
            ring = [Vector((0.09 + math.cos(a) * 0.02, 0.03 + math.sin(a) * 0.02, z)) for a in (0, 1.5, 3.1)]
            ring += [p + Vector((math.cos(a) * (r + 0.01), math.sin(a) * (r + 0.01), 0)) for a in (3.4, 4.8, 6.0)]
            ring.append(ring[0])
            tube(t.wood, ring, [0.006] * len(ring), 4, lambda a, th, q: hexc("#6f8f3a"), cap=False)
    if fruit:
        t.fruits(crown, sp["fruit"], sp["fruit_n"], sp["fruit_r"] * height / 4)
        if sp["blossom"] and sp["blossom_n"]:
            t.blossoms(crown, sp["blossom_n"], sp["blossom"], 0.035 * height / 4)
    return br


def build_stage(species, stage, coll, mats, seed=7):
    sp = SPECIES[species]
    rng = random.Random(f"{species}-{seed}-{min(stage, 5)}")
    t = Tree(sp, rng)
    if stage == 1:
        stage_seed(t, sp)
    elif stage == 2:
        stage_sprout(t, sp)
    elif stage == 3:
        stage_leaflet(t, sp)
    elif stage == 4:
        stage_tree(t, sp, 1.6, max_level=2, kid_scale=0.55, leaf_scale=0.8, per_m=sp["leaves_per_m"] * 1.3,
                   stake=True, roots=False, mound=True, clump_k=0.18, r_scale=0.55)
    elif stage == 5:
        stage_tree(t, sp, 4.0, max_level=3, kid_scale=1.0, leaf_scale=1.0, per_m=sp["leaves_per_m"], bloom=True)
    else:
        stage_tree(t, sp, 4.0, max_level=3, kid_scale=1.0, leaf_scale=1.0, per_m=sp["leaves_per_m"], fruit=True)
    objs = t.build(coll, mats, STAGE_H[stage])
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs)
    return objs, tris


# ───────────────────────── 내보내기 ─────────────────────────
def fresh_collection(name):
    old = bpy.data.collections.get(name)
    if old:
        for ob in list(old.objects):
            me = ob.data
            bpy.data.objects.remove(ob, do_unlink=True)
            if me and me.users == 0:
                bpy.data.meshes.remove(me)
        bpy.data.collections.remove(old)
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    return coll


def export_glb(objs, path, draco=True):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for ob in objs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    kw = dict(filepath=path, export_format="GLB", use_selection=True, export_apply=True, export_yup=True,
              export_materials="EXPORT", export_texcoords=False, export_animations=False)
    props = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    if "export_vertex_color" in props:
        kw["export_vertex_color"] = "MATERIAL"
    if draco:
        # 웹에서 받는 크기를 1/8 정도로 줄인다. 페이지는 DRACOLoader로 연다.
        kw.update(export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
                  export_draco_position_quantization=14, export_draco_normal_quantization=8,
                  export_draco_color_quantization=8)
    kw = {k: v for k, v in kw.items() if k in props}
    bpy.ops.export_scene.gltf(**kw)


STAGE_X = {1: 0.0, 2: 0.7, 3: 1.5, 4: 2.8, 5: 6.0, 6: 11.0}   # 진열할 때 단계별 x 위치


def build_all(out_dir, species=None, stages=None, keep=True, row=7.0, draco=True):
    mats = materials()
    report = []
    for si, s in enumerate(species or list(SPECIES)):
        for st in stages or range(1, 7):
            coll = fresh_collection(f"TG_{s}_{st}")
            objs, tris = build_stage(s, st, coll, mats)
            if out_dir:
                export_glb(objs, os.path.join(out_dir, s, f"stage{st}.glb"), draco)
            for ob in objs:
                ob.location = (STAGE_X[st], si * row, 0)
            if not keep:
                fresh_collection(f"TG_{s}_{st}")
                bpy.data.collections.remove(bpy.data.collections[f"TG_{s}_{st}"])
            report.append((s, st, tris))
    return report


def _cli():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out, species, stages, draco = None, None, None, "--no-draco" not in argv
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--out":
            out = argv[i + 1]
            i += 2
        elif a == "--species":
            species = []
            i += 1
            while i < len(argv) and not argv[i].startswith("--"):
                species.append(argv[i])
                i += 1
        elif a == "--stages":
            stages = []
            i += 1
            while i < len(argv) and not argv[i].startswith("--"):
                stages.append(int(argv[i]))
                i += 1
        else:
            i += 1
    for s, st, tris in build_all(out or os.path.join(os.getcwd(), "src/api/static/garden/models"), species, stages,
                                 draco=draco):
        print(f"{s} stage{st}: {tris:,} tris")


if __name__ == "__main__" and not globals().get("TG_NO_CLI"):
    _cli()
