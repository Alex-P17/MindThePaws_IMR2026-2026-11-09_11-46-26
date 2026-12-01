"""
Mind the Paws — obiectele din a doua rundă, după planșele de referință (stil pastel, „cozy”):
  * „Felinarul-lună” (Lantern_Moon): semilună groasă pe un soclu auriu rotund — bandă exterioară lila, bandă interioară
                                     aurie, margini aurii; în interior atârnă de un lănțișor o stea pufoasă care
                                     „luminează”; sus o fundiță lila și un inel de agățat, jos un breloc mic-semilună;
  * „Ochelarii-pisică” (Glasses_Cat): lentile rotunde într-o ramă groasă cu gradient crem → roz, urechiușe de pisică
                                     (interior roz închis), mustăți pe ramă, punte crem, brațe crem cu inimioare roz;
  * „Mănușa-ciupercă” (Glove_Mushroom): mănușă coral pufoasă dintr-o singură bucată (metaballs topite), cu degetul mare
                                     distinct, buline albe de fetru, manșetă crem tricotată (deschisă), etichetă cu
                                     o ciupercuță, frunzuliță brodată pe degetul mare și un breloc-lăbuță roz.

Ca la runda 1: fiecare obiect devine un singur mesh, cu UV automat și texturi PBR „coapte” din materialele procedurale
(<cheie>_basecolor / _normal / _mask) puse în Resources lângă FBX; jocul le aplică singur din cod (AutoAssetLoader).

Rulare (Blender 5.x):
  blender --background --factory-startup --python build_round2_props.py -- --sheet "C:/.../round2_props_turnaround.png"
  blender --background --factory-startup --python build_round2_props.py -- --export "C:/.../Assets/Resources/MindThePaws/Models" --glb "C:/.../ReferenceSheets/props"
  opțional: --icons "C:/.../Assets/Resources/MindThePaws/Icons"  --save "C:/.../round2_props.blend"  --samples 64  --width 1500
"""

import bpy
import bmesh
import math
import os
import sys
from mathutils import Matrix, Vector, Quaternion
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_fairy_teapot as T                     # noqa: E402  (Mesh, materiale, textură, planșă)
import build_round1_props as R1                    # noqa: E402  (merge, coacere + export, iconițe)

BG_SRGB = T.BG_SRGB
X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))

# ============================================================================ argumente


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    o = {"sheet": None, "export": None, "glb": None, "icons": None, "save": None, "samples": 64, "width": 1500}
    i = 0
    while i < len(argv):
        k = argv[i]
        if k in ("--sheet", "--export", "--glb", "--icons", "--save") and i + 1 < len(argv):
            o[k[2:]] = os.path.abspath(argv[i + 1]); i += 1
        elif k in ("--samples", "--width") and i + 1 < len(argv):
            o[k[2:]] = int(argv[i + 1]); i += 1
        i += 1
    return o

# ============================================================================ materiale


def _bump_from(m, height_socket, strength, distance):
    nt, b = T._principled(m)
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = strength
    bp.inputs["Distance"].default_value = distance
    nt.links.new(height_socket, bp.inputs["Height"])
    if b.inputs["Normal"].is_linked:
        nt.links.new(b.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])


def _multiply_color(m, fac_socket, dark_srgb):
    """Întunecă culoarea de bază după un factor 0..1 (0 = culoarea închisă, 1 = neschimbat)."""
    nt, b = T._principled(m)
    n, L = nt.nodes, nt.links
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*T.srgb_to_lin(dark_srgb), 1)
    ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    L.new(fac_socket, ramp.inputs["Fac"])
    mx = n.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs["Factor"].default_value = 1.0
    src = b.inputs["Base Color"].links[0].from_socket if b.inputs["Base Color"].is_linked else None
    if src is not None:
        L.new(src, mx.inputs[6])
    else:
        mx.inputs[6].default_value = b.inputs["Base Color"].default_value
    L.new(ramp.outputs["Color"], mx.inputs[7])
    L.new(mx.outputs[2], b.inputs["Base Color"])


def add_knit(m, ribs=28.0):
    """Manșeta tricotată: coaste verticale (în relief și ușor umbrite) + granulație de lână."""
    nt, b = T._principled(m)
    n, L = nt.nodes, nt.links
    tc = n.new("ShaderNodeTexCoord")
    sep = n.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sep.inputs["Vector"])
    ang = n.new("ShaderNodeMath"); ang.operation = "ARCTAN2"
    L.new(sep.outputs["Y"], ang.inputs[0]); L.new(sep.outputs["X"], ang.inputs[1])
    mul = n.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = ribs
    L.new(ang.outputs[0], mul.inputs[0])
    sn = n.new("ShaderNodeMath"); sn.operation = "SINE"; L.new(mul.outputs[0], sn.inputs[0])
    rng = n.new("ShaderNodeMapRange"); rng.inputs["From Min"].default_value = -1.0; rng.inputs["From Max"].default_value = 1.0
    L.new(sn.outputs[0], rng.inputs["Value"])
    nz = n.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 900.0; nz.inputs["Detail"].default_value = 2.0
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    mix = n.new("ShaderNodeMath"); mix.operation = "MULTIPLY_ADD"; mix.inputs[1].default_value = 0.3
    L.new(nz.outputs["Fac"], mix.inputs[0]); L.new(rng.outputs["Result"], mix.inputs[2])
    _bump_from(m, mix.outputs[0], 0.6, 0.0009)
    _multiply_color(m, rng.outputs["Result"], (0.82, 0.76, 0.66))


def add_felt(m, strength=0.22):
    """Fetru / lână pufoasă: zgomot fin în relief + variație mică de culoare."""
    nt, b = T._principled(m)
    n, L = nt.nodes, nt.links
    tc = n.new("ShaderNodeTexCoord")
    nz = n.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1100.0; nz.inputs["Detail"].default_value = 4.0
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    _bump_from(m, nz.outputs["Fac"], strength, 0.0003)
    nz2 = n.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 160.0
    L.new(tc.outputs["Object"], nz2.inputs["Vector"])
    rng = n.new("ShaderNodeMapRange"); rng.inputs["From Min"].default_value = 0.3; rng.inputs["From Max"].default_value = 0.7
    rng.inputs["To Min"].default_value = 0.6
    L.new(nz2.outputs["Fac"], rng.inputs["Value"])
    _multiply_color(m, rng.outputs["Result"], (0.88, 0.86, 0.86))


def palette():
    P = R1.principled
    p = {
        # felinarul-lună
        "gold": P("Gold2", (0.9, 0.77, 0.5), 0.32, metal=1.0),
        "lilac": P("MoonLilac", (0.72, 0.6, 0.86), 0.5, coat=0.4, coat_rough=0.2),
        "lilac_in": P("MoonLilacInner", (0.86, 0.76, 0.94), 0.5, coat=0.3, coat_rough=0.2),
        "bow": P("BowLilac", (0.74, 0.6, 0.9), 0.55, coat=0.2, coat_rough=0.3),
        "star": P("StarGlow", (1.0, 0.93, 0.7), 0.6, coat=0.2, coat_rough=0.3),
        # ochelarii-pisică
        "frame": T.mat_gradient("FrameCreamPink", (0.99, 0.94, 0.82), (0.97, 0.7, 0.78), rough=0.38),
        "cream": P("FrameCream", (0.99, 0.94, 0.82), 0.4, coat=0.3, coat_rough=0.2),
        "pink": P("FramePink", (0.97, 0.7, 0.78), 0.38, coat=0.3, coat_rough=0.2),
        "pink_dk": P("EarPinkDeep", (0.9, 0.5, 0.62), 0.45),
        "lens": P("LensPink", (0.82, 0.72, 0.75), 0.05, coat=0.9, coat_rough=0.03),
        # mănușa-ciupercă
        "wool": P("WoolCoral", (0.93, 0.42, 0.38), 0.9),
        "dot": P("FeltWhite", (1.0, 0.97, 0.93), 0.9),
        "cuff": P("CuffCream", (0.95, 0.88, 0.76), 0.92),
        "cuff_in": P("CuffInner", (0.72, 0.62, 0.52), 0.95),
        "tag": P("TagCream", (0.97, 0.94, 0.88), 0.7),
        "leaf": P("LeafStitch", (0.78, 0.3, 0.28), 0.85),
        "mush_cap": P("MushCap", (0.88, 0.32, 0.3), 0.5),
        "mush_stem": P("MushStem", (0.98, 0.94, 0.86), 0.6),
        "charm": P("PawCharm2", (0.97, 0.76, 0.78), 0.5, coat=0.3, coat_rough=0.2),
        "bean": P("ToeBean2", (0.92, 0.6, 0.66), 0.5),
    }
    tex = {"gold": (0.0, 0.7, 0.4, 0.25, 0.35), "lilac": (0.0, 0.45, 0.35, 0.2, 0.3), "lilac_in": (0.0, 0.4, 0.3, 0.15, 0.25),
           "bow": (0.0, 0.4, 0.3, 0.2, 0.3), "star": (0.0, 0.05, 0.12, 0.0, 0.0),
           "cream": (0.0, 0.3, 0.25, 0.1, 0.25), "pink": (0.0, 0.3, 0.25, 0.1, 0.25), "pink_dk": (0.0, 0.3, 0.25, 0.1, 0.2),
           "tag": (0.0, 0.4, 0.3, 0.1, 0.2), "mush_cap": (0.0, 0.4, 0.3, 0.2, 0.25), "mush_stem": (0.0, 0.4, 0.3, 0.2, 0.25),
           "charm": (0.0, 0.4, 0.3, 0.2, 0.3), "bean": (0.0, 0.35, 0.3, 0.15, 0.25)}
    for k, args in tex.items():
        T.enrich(p[k], *args, key=k)
    add_felt(p["wool"]); add_felt(p["dot"], strength=0.16); add_felt(p["leaf"], strength=0.3)
    add_knit(p["cuff"]); add_felt(p["cuff_in"], strength=0.1)
    return p

# ============================================================================ utilitare de geometrie


def new_obj(name, coll, bm, mats, smooth=True):
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    for m in mats:
        me.materials.append(m)
    for pl in me.polygons:
        pl.use_smooth = smooth
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def slab(name, coll, outer, thick, mat, inner=None, bevel=0.0018, segs=3, t_fn=None, plane=("x", "z"), axis=Y, offset=0.0):
    """Formă plată extrudată (contur 2D, opțional cu gaură), cu muchiile rotunjite. Planul implicit e XZ, grosimea pe Y."""
    bm = bmesh.new()
    lay = bm.verts.layers.float.new("ft_t")
    u_ax = X if plane[0] == "x" else (Y if plane[0] == "y" else Z)
    v_ax = Z if plane[1] == "z" else (Y if plane[1] == "y" else X)

    def P(q):
        return u_ax * q[0] + v_ax * q[1] + axis * (offset - thick / 2)
    vo = [bm.verts.new(P(q)) for q in outer]
    if inner:
        vi = [bm.verts.new(P(q)) for q in inner]
        eo = [bm.edges.new((vo[i], vo[(i + 1) % len(vo)])) for i in range(len(vo))]
        ei = [bm.edges.new((vi[i], vi[(i + 1) % len(vi)])) for i in range(len(vi))]
        faces = bmesh.ops.bridge_loops(bm, edges=eo + ei)["faces"]
    else:
        faces = [bm.faces.new(vo)]
    ext = bmesh.ops.extrude_face_region(bm, geom=faces)
    ev = [g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=ev, vec=axis * thick)
    if t_fn:
        for v in bm.verts:
            v[lay] = t_fn(v.co)
    ob = new_obj(name, coll, bm, [mat])
    if bevel > 0:
        bv = ob.modifiers.new("Bevel", "BEVEL"); bv.width = bevel; bv.segments = segs
        bv.limit_method = "ANGLE"; bv.angle_limit = math.radians(30)
    return ob


def circle(c, r, n=64, a0=0.0):
    return [(c[0] + math.cos(a0 + k / n * math.tau) * r, c[1] + math.sin(a0 + k / n * math.tau) * r) for k in range(n)]


def chain(mb, top, bottom, mat, link_r=0.0017, tube=0.0005):
    """Lănțișor din zale mici, alternând planul (XZ / YZ), de la `top` în jos până la `bottom`."""
    d = bottom - top
    n = max(2, int(d.length / (link_r * 1.55)))
    for k in range(n):
        c = top + d * ((k + 0.5) / n)
        a, b = (X, Z) if k % 2 == 0 else (Y, Z)
        R1.ring_loop(mb, c, a, b, link_r * 0.62, link_r, tube, mat, steps=14, ring=6)


def puffy_star(name, coll, center, R, r, depth, mat, rings=5):
    """Stea pufoasă (ca o pernuță), cu vârfurile rotunjite (Subdivision)."""
    bm = bmesh.new()
    outline = []
    for k in range(10):
        a = math.radians(90 + 36 * k)
        rad = R if k % 2 == 0 else r
        outline.append(Vector((math.cos(a) * rad, 0.0, math.sin(a) * rad)))
    grid = {}
    for side in (-1, 1):
        for i in range(1, rings):
            f = i / rings
            for k in range(10):
                p = outline[k] * f
                h = depth * math.cos(f * math.pi / 2) ** 0.7
                grid[(side, i, k)] = bm.verts.new(center + p + Y * side * h)
    edge = [bm.verts.new(center + outline[k]) for k in range(10)]
    tips = {side: bm.verts.new(center + Y * side * depth) for side in (-1, 1)}
    for side in (-1, 1):
        for k in range(10):
            k2 = (k + 1) % 10
            bm.faces.new((tips[side], grid[(side, 1, k)], grid[(side, 1, k2)]))
            for i in range(1, rings - 1):
                bm.faces.new((grid[(side, i, k)], grid[(side, i + 1, k)], grid[(side, i + 1, k2)], grid[(side, i, k2)]))
            bm.faces.new((grid[(side, rings - 1, k)], edge[k], edge[k2], grid[(side, rings - 1, k2)]))
    ob = new_obj(name, coll, bm, [mat])
    s = ob.modifiers.new("Subdivision", "SUBSURF"); s.levels = 2; s.render_levels = 2
    return ob


def heart_outline(c, size, n=28):
    pts = []
    for k in range(n):
        t = k / n * math.tau
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((c[0] + x / 32 * size, c[1] + (y + 2) / 32 * size))
    return pts

# ============================================================================ felinarul-lună


MOON_R0 = 0.058                 # cercul exterior
MOON_R1 = 0.046                 # cercul care „mușcă” din lună
BASE_TOP = 0.009


def circle_hits(c0, r0, c1, r1):
    d = (c1 - c0).length
    a = (r0 * r0 - r1 * r1 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, r0 * r0 - a * a))
    m = c0 + (c1 - c0) * (a / d)
    perp = Vector((-(c1 - c0).y, (c1 - c0).x)) / d
    return m + perp * h, m - perp * h


def crescent(name, coll, mats_by_band, thick=0.0095, n=90):
    """Semiluna: suprafață „lentilă” (groasă la mijloc, subțire la vârfuri și pe margini), deschisă spre dreapta.
    Benzile (de la marginea interioară spre cea exterioară): lila deschis, auriu, lila, auriu."""
    c0 = Vector((0.0, BASE_TOP + MOON_R0 - 0.003))
    c1 = c0 + Vector((0.026, 0.009))
    p_a, p_b = circle_hits(c0, MOON_R0, c1, MOON_R1)
    top, bot = (p_a, p_b) if p_a.y > p_b.y else (p_b, p_a)
    th_t = math.atan2(top.y - c0.y, top.x - c0.x)
    th_b = math.atan2(bot.y - c0.y, bot.x - c0.x) + math.tau
    ph_t = math.atan2(top.y - c1.y, top.x - c1.x)
    ph_b = math.atan2(bot.y - c1.y, bot.x - c1.x)
    if ph_b < ph_t:
        ph_b += math.tau
    S = [0.0, 0.05, 0.12, 0.2, 0.3, 0.42, 0.55, 0.68, 0.8, 0.92, 0.97, 1.0]
    band = lambda s: 0 if s < 0.12 else (1 if s < 0.42 else (2 if s < 0.92 else 3))
    bm = bmesh.new()
    wmax = 0.0
    rows = []
    for i in range(n + 1):
        u = 0.006 + 0.988 * i / n
        th = th_t + (th_b - th_t) * u
        ph = ph_t + (ph_b - ph_t) * u
        o = c0 + Vector((math.cos(th), math.sin(th))) * MOON_R0
        q = c1 + Vector((math.cos(ph), math.sin(ph))) * MOON_R1
        rows.append((o, q))
        wmax = max(wmax, (o - q).length)
    grid = []
    for o, q in rows:
        w = (o - q).length
        hw = thick * (w / wmax) ** 0.55
        row = {}
        for j, s in enumerate(S):
            p2 = q + (o - q) * s
            h = hw * math.sin(math.pi * s) ** 0.45
            if j == 0 or j == len(S) - 1:
                row[(0, j)] = bm.verts.new((p2.x, 0.0, p2.y))
            else:
                row[(-1, j)] = bm.verts.new((p2.x, -h, p2.y))
                row[(1, j)] = bm.verts.new((p2.x, h, p2.y))
        grid.append(row)

    def V(row, side, j):
        return row[(0, j)] if (j == 0 or j == len(S) - 1) else row[(side, j)]
    for i in range(n):
        r0, r1 = grid[i], grid[i + 1]
        for side in (-1, 1):
            for j in range(len(S) - 1):
                f = bm.faces.new((V(r0, side, j), V(r0, side, j + 1), V(r1, side, j + 1), V(r1, side, j)))
                f.material_index = band((S[j] + S[j + 1]) / 2)
    # capetele (vârfurile): un evantai spre un punct în prelungire
    for row, nb in ((grid[0], grid[1]), (grid[-1], grid[-2])):
        loop = [V(row, -1, j) for j in range(len(S))] + [V(row, 1, j) for j in range(len(S) - 2, 0, -1)]
        c = sum((v.co for v in loop), Vector()) / len(loop)
        dirv = (c - sum((V(nb, -1, j).co for j in range(len(S))), Vector()) / len(S)).normalized()
        tip = bm.verts.new(c + dirv * 0.0035)
        for k in range(len(loop)):
            f = bm.faces.new((loop[k], loop[(k + 1) % len(loop)], tip))
            f.material_index = 3
    ob = new_obj(name, coll, bm, mats_by_band)
    s = ob.modifiers.new("Subdivision", "SUBSURF"); s.levels = 1; s.render_levels = 1
    return ob, (top.x, top.y), (bot.x, bot.y), c0, c1


def bow(mb, center, mat, size=1.0):
    """Fundiță: două bucle pufoase, nodul din mijloc și două codițe."""
    for side in (-1, 1):
        q = Quaternion(Y, side * math.radians(-12))
        mb.ellipsoid(center + Vector((side * 0.0085, 0.0, 0.0012)) * size, q, (0.0085 * size, 0.0042 * size, 0.0058 * size), mat, segs=20, rings=12)
        tail_q = Quaternion(Y, side * math.radians(28))
        mb.ellipsoid(center + Vector((side * 0.0045, -0.0006, -0.0068)) * size, tail_q, (0.0024 * size, 0.0018 * size, 0.0062 * size), mat, segs=14, rings=8)
    mb.ellipsoid(center + Vector((0.0, -0.0012, 0.0)) * size, Quaternion(), (0.0036 * size, 0.0036 * size, 0.0042 * size), mat, segs=16, rings=10)


def build_lantern(p, coll):
    objs = []
    moon, top, bot, c0, c1 = crescent("Lantern_moon", coll, [p["lilac_in"], p["gold"], p["lilac"], p["gold"]])
    objs.append(moon)
    # soclul auriu, puțin la stânga (sub „burta” semilunii)
    bx = c0.x - 0.006
    b = T.Mesh()
    b.lathe([(0.0, 0.0), (0.04, 0.0), (0.0418, 0.0018), (0.0418, 0.0062), (0.0398, 0.0086), (0.036, BASE_TOP), (0.0, BASE_TOP)],
            p["gold"], steps=56)
    base = b.to_object("Lantern_base", coll, subsurf=1)
    base.location.x = bx
    objs.append(base)
    f = T.Mesh()
    # fundița + inelul de agățat, în vârful cercului exterior
    crown = Vector((c0.x + 0.006, 0.0, c0.y + MOON_R0 - 0.0015))
    bow(f, crown + Vector((0.0, -0.002, 0.004)), p["bow"])
    ring_c = crown + Vector((0.0, 0.0, 0.0175))
    R1.ring_loop(f, ring_c, X, Z, 0.0105, 0.0105, 0.0019, p["gold"], steps=40, ring=10)
    f.ellipsoid(crown + Vector((0.0, 0.0, 0.0072)), Quaternion(), (0.0028, 0.0028, 0.0028), p["gold"], segs=12, rings=8)
    # steaua pufoasă + lănțișorul ei: piesă separată („Lantern_swing”), ca în joc să se legene ca un pendul
    star_c = Vector((c0.x + 0.017, 0.0, c0.y - 0.004))
    pivot = crown + Vector((0.0, 0.0, -0.004))
    sw = T.Mesh()
    chain(sw, pivot, star_c + Vector((0.0, 0.0, 0.0215)), p["gold"])
    sw.ellipsoid(star_c + Vector((0.0, 0.0, 0.0218)), Quaternion(), (0.0016, 0.0016, 0.0016), p["gold"], segs=10, rings=6)
    # brelocul mic-semilună, atârnat de vârful de jos
    bt = Vector((bot[0], 0.0, bot[1]))
    mini_top = bt + Vector((0.0015, 0.0, -0.002))
    mini_c = mini_top + Vector((0.0, 0.0, -0.0135))
    chain(f, mini_top, mini_c + Vector((0.0, 0.0, 0.0055)), p["gold"], link_r=0.0013, tube=0.0004)
    arc, widths = [], []
    for t in range(21):
        u = t / 20
        a = math.radians(-120 + 240 * u)
        arc.append(mini_c + Vector((-math.cos(a) * 0.0052, 0.0, math.sin(a) * 0.0052)))
        widths.append(0.0004 + 0.0017 * math.sin(u * math.pi))
    f.loft(arc, widths, 0.75, p["gold"], ring=8, normals=[Y] * 21)
    objs.append(f.to_object("Lantern_details", coll, subsurf=1))
    swing = [sw.to_object("Lantern_chain", coll, subsurf=1),
             puffy_star("Lantern_star", coll, star_c, 0.0205, 0.0108, 0.0062, p["star"])]
    return objs, swing, pivot

# ============================================================================ ochelarii-pisică


LX, LZ = 0.0385, 0.033          # centrul lentilei (stânga = -LX)
RO, RI = 0.0305, 0.0205         # raza exterioară / interioară a ramei
FT = 0.0072                     # grosimea ramei (Y)


def build_glasses(p, coll):
    objs = []
    grad = lambda co: max(0.0, min(1.0, (abs(co.x) - 0.014) / 0.046))      # crem spre punte, roz spre exterior
    for side in (-1, 1):
        cx = side * LX
        objs.append(slab("Glasses_rim_%d" % side, coll, circle((cx, LZ), RO), FT, p["frame"],
                         inner=circle((cx, LZ), RI), bevel=0.0024, segs=4, t_fn=grad))
        # urechiușa de pisică (roz) cu interiorul roz închis, în colțul de sus-exterior
        if side < 0:
            a1, a2, am = math.pi - math.radians(78), math.pi - math.radians(32), math.pi - math.radians(55)
        else:
            a1, a2, am = math.radians(78), math.radians(32), math.radians(55)
        b1 = (cx + math.cos(a1) * RO * 0.86, LZ + math.sin(a1) * RO * 0.86)
        b2 = (cx + math.cos(a2) * RO * 0.86, LZ + math.sin(a2) * RO * 0.86)
        tip = (cx + math.cos(am) * (RO + 0.0145), LZ + math.sin(am) * (RO + 0.0145))
        objs.append(slab("Glasses_ear_%d" % side, coll, [b1, tip, b2], FT * 0.86, p["pink"], bevel=0.0028, segs=4))
        cen = ((b1[0] + b2[0] + tip[0]) / 3, (b1[1] + b2[1] + tip[1]) / 3)
        inner = [(cen[0] + (q[0] - cen[0]) * 0.5 + (tip[0] - cen[0]) * 0.18, cen[1] + (q[1] - cen[1]) * 0.5 + (tip[1] - cen[1]) * 0.18)
                 for q in (b1, tip, b2)]
        objs.append(slab("Glasses_earin_%d" % side, coll, inner, 0.0014, p["pink_dk"], bevel=0.0006, segs=2,
                         offset=-FT * 0.43 - 0.0007))
        # mustățile: trei liniuțe pe rama de jos-exterior, pe fața din față
        mb = T.Mesh()
        for k, ang in enumerate((200, 214, 228)):
            a = math.radians(ang if side < 0 else 180 - ang)
            c = Vector((cx + math.cos(a) * (RO + RI) / 2, -FT / 2 - 0.0003, LZ + math.sin(a) * (RO + RI) / 2))
            dirv = Vector((side * 1.0, 0.0, -0.18 + 0.18 * k)).normalized()
            mb.loft([c - dirv * 0.0028, c + dirv * 0.0028], [0.00055, 0.00055], 1.0, p["pink_dk"], ring=6)
        objs.append(mb.to_object("Glasses_whisk_%d" % side, coll, subsurf=0))
        # brațul crem (bandă plată), cu inimioare roz pe fața exterioară; la capăt coboară pe masă
        hx = side * (LX + RO - 0.0025)
        arm = []
        for k in range(26):
            u = k / 25
            yy = FT / 2 - 0.001 + 0.122 * u
            zz = LZ + 0.008
            if u > 0.7:
                t = (u - 0.7) / 0.3
                e = t * t * (3 - 2 * t)
                zz -= (zz - 0.006) * e
                yy += 0.008 * math.sin(t * math.pi / 2)
            arm.append(Vector((hx, yy, zz)))
        am_ = T.Mesh()
        am_.loft(arm, [0.0021] * 26, 2.1, p["cream"], ring=12, normals=[X] * 26, caps=True)
        objs.append(am_.to_object("Glasses_arm_%d" % side, coll, subsurf=1))
        for k in range(4):
            yc = 0.016 + 0.017 * k
            objs.append(slab("Glasses_heart_%d_%d" % (side, k), coll, heart_outline((yc, LZ + 0.0076), 0.0062 if k % 2 == 0 else 0.005),
                             0.0008, p["pink"], bevel=0.0003, segs=2, plane=("y", "z"), axis=X,
                             offset=hx + side * 0.0021 + side * 0.0003))
        # lentila: disc subțire roz-pal, lucios
        lm = T.Mesh()
        ring = [Vector((q[0], 0.0, q[1])) for q in circle((cx, LZ), RI + 0.0006, 48)]
        lm.fan([v + Y * -0.0006 for v in ring], Vector((cx, -0.0009, LZ)), p["lens"])
        lm.fan([v + Y * 0.0006 for v in reversed(ring)], Vector((cx, 0.0009, LZ)), p["lens"])
        objs.append(lm.to_object("Glasses_lens_%d" % side, coll, subsurf=0))
    # puntea crem, ușor arcuită, între rame
    br = [(-0.0105, LZ + 0.0035), (-0.006, LZ + 0.0062), (0.0, LZ + 0.007), (0.006, LZ + 0.0062), (0.0105, LZ + 0.0035),
          (0.0105, LZ + 0.0118), (0.006, LZ + 0.0138), (0.0, LZ + 0.0144), (-0.006, LZ + 0.0138), (-0.0105, LZ + 0.0118)]
    objs.append(slab("Glasses_bridge", coll, br, FT * 0.82, p["cream"], bevel=0.0022, segs=4))
    return objs

# ============================================================================ mănușa-ciupercă


def metaball_mesh(name, coll, elements, res=0.0016):
    mb = bpy.data.metaballs.new(name + "_mb")
    mb.resolution = res; mb.render_resolution = res; mb.threshold = 0.6
    for c, semi, rot in elements:
        e = mb.elements.new(type="ELLIPSOID")
        e.co = c; e.radius = 1.0
        e.size_x, e.size_y, e.size_z = (s / 0.574 for s in semi)
        if rot is not None:
            e.rotation = rot
    ob = bpy.data.objects.new(name + "_tmp", mb)
    bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.metaballs.remove(mb)
    me.name = name
    out = bpy.data.objects.new(name, me)
    coll.objects.link(out)
    for pl in me.polygons:
        pl.use_smooth = True
    return out


def surface_hit(bvh, x, z, side):
    """Punctul de pe suprafața mănușii la (x, z), pe fața din față (side=-1) sau din spate (side=1)."""
    hit = bvh.ray_cast(Vector((x, side * 0.2, z)), Vector((0, -side, 0)))
    if hit[0] is None:
        return None, None
    n = hit[1]
    if n.y * side < 0:
        n = -n
    return hit[0], n


def build_glove(p, coll):
    objs = []
    thumb_q = Quaternion(Y, math.radians(-30))
    hand = metaball_mesh("Glove_hand", coll, [
        (Vector((0.0, 0.0, 0.074)), (0.032, 0.0175, 0.036), None),         # palma
        (Vector((-0.002, 0.0, 0.104)), (0.0305, 0.0168, 0.03), None),      # degetele (vârf rotund)
        (Vector((0.0, 0.0, 0.044)), (0.0272, 0.0158, 0.02), None),         # încheietura (intră în manșetă)
        (Vector((0.0405, 0.0, 0.088)), (0.0102, 0.0112, 0.0255), thumb_q),  # degetul mare: lung, înclinat în afară
        (Vector((0.027, 0.0, 0.064)), (0.0085, 0.0115, 0.011), None),        # baza degetului mare (racord moale)
    ])
    hand.data.materials.append(p["wool"])
    dec = hand.modifiers.new("Decimate", "DECIMATE"); dec.ratio = 0.35
    objs.append(hand)
    me = hand.data                                   # (colecția nu e încă în scenă: arbore direct din mesh)
    bvh = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [tuple(pl.vertices) for pl in me.polygons])
    mb = T.Mesh()
    spots = [(-0.017, 0.104, 0.0074), (0.012, 0.11, 0.0072), (-0.003, 0.088, 0.0078), (-0.019, 0.07, 0.0072),
             (0.014, 0.076, 0.007), (-0.006, 0.054, 0.0068), (0.016, 0.053, 0.0062), (0.0, 0.124, 0.006)]
    for side in (-1, 1):
        for x, z, s in spots:
            xs = x if side < 0 else -x
            pt, nrm = surface_hit(bvh, xs, z, side)
            if pt is None:
                continue
            q = Y.rotation_difference(nrm)
            mb.ellipsoid(pt + nrm * 0.0004, q, (s, 0.0016, s), p["dot"], segs=18, rings=8)
    # frunzulița brodată pe degetul mare (fața din față)
    pt, nrm = surface_hit(bvh, 0.042, 0.09, -1)
    if pt is not None:
        q = Y.rotation_difference(nrm) @ Quaternion(Y, math.radians(-40))
        mb.ellipsoid(pt + nrm * 0.0003, q, (0.0034, 0.0008, 0.0072), p["leaf"], segs=14, rings=6)
        for k in (-1, 1):
            qq = q @ Quaternion(Y, math.radians(k * 45))
            mb.ellipsoid(pt + nrm * 0.0006 + (q @ Vector((k * 0.0016, 0, 0.0012))), qq, (0.0005, 0.0005, 0.0018), p["leaf"], segs=8, rings=4)
    objs.append(mb.to_object("Glove_dots", coll, subsurf=1))
    # manșeta tricotată: tub deschis (pereți groși, buze rotunjite), turtit pe Y
    cm = T.Mesh()
    prof = [(0.0262, 0.0035), (0.0272, 0.0008), (0.0296, 0.0), (0.0318, 0.0012), (0.0326, 0.004), (0.0326, 0.028),
            (0.0318, 0.0312), (0.0296, 0.0326), (0.0272, 0.0318), (0.0262, 0.029), (0.0262, 0.0035)]
    cm.lathe(prof, p["cuff"], steps=64)
    cuff = cm.to_object("Glove_cuff", coll, subsurf=1)
    cuff.data.materials.append(p["cuff_in"])
    for pl in cuff.data.polygons:                    # peretele interior, mai închis
        cpos = pl.center
        if math.hypot(cpos.x, cpos.y) < 0.0268 and 0.002 < cpos.z < 0.031:
            pl.material_index = 1
    cuff.scale = (1.0, 0.6, 1.0)
    objs.append(cuff)
    # fundul manșetei (în interior, puțin retras): fără el, manșeta deschisă se vedea ca un inel gol
    cap = T.Mesh()
    cap.lathe([(0.0, 0.0045), (0.0264, 0.0045), (0.0264, 0.0065), (0.0, 0.0065)], p["cuff_in"], steps=48)
    capo = cap.to_object("Glove_cuff_cap", coll, subsurf=0)
    capo.scale = (1.0, 0.6, 1.0)
    objs.append(capo)
    # eticheta cu ciupercuță, cusută pe manșetă (față-dreapta)
    ang = math.radians(-62)
    ex, ey = math.cos(ang) * 0.0326, math.sin(ang) * 0.0326 * 0.6
    nrm = Vector((math.cos(ang) / 0.0326, math.sin(ang) / (0.0326 * 0.6), 0.0)).normalized()
    tag_c = Vector((ex, ey, 0.0165)) + nrm * 0.0009
    rot = Vector((0, -1, 0)).rotation_difference(nrm)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(tag_c) @ rot.to_matrix().to_4x4() @ Matrix.Diagonal((0.0115, 0.0014, 0.0135, 1)))
    tag = new_obj("Glove_tag", coll, bm, [p["tag"]], smooth=False)
    bv = tag.modifiers.new("Bevel", "BEVEL"); bv.width = 0.0005; bv.segments = 2
    objs.append(tag)
    mm = T.Mesh()
    front = tag_c + nrm * 0.0008
    mm.ellipsoid(front + Vector((0, 0, -0.0016)), rot, (0.0012, 0.0006, 0.0022), p["mush_stem"], segs=10, rings=6)
    mm.ellipsoid(front + Vector((0, 0, 0.0014)) + nrm * 0.0002, rot, (0.0034, 0.0007, 0.0022), p["mush_cap"], segs=14, rings=6)
    # brelocul-lăbuță, agățat în stânga manșetei
    loop_c = Vector((-0.0335, -0.004, 0.012))
    R1.ring_loop(mm, loop_c, Y, Z, 0.0026, 0.0026, 0.0007, p["charm"], steps=18, ring=6)
    pc = loop_c + Vector((-0.0012, -0.001, -0.0085))
    pq = Quaternion(Z, math.radians(20))
    mm.ellipsoid(pc, pq, (0.0048, 0.0021, 0.0044), p["charm"], segs=18, rings=10)
    for tx, tz in ((-0.0038, 0.0042), (0.0, 0.0056), (0.0038, 0.0042)):
        mm.ellipsoid(pc + pq @ Vector((tx, 0, tz)), pq, (0.0019, 0.0018, 0.0019), p["charm"], segs=12, rings=8)
        mm.ellipsoid(pc + pq @ Vector((tx * 0.95, -0.0017, tz)), pq, (0.0011, 0.0006, 0.0011), p["bean"], segs=10, rings=6)
    mm.ellipsoid(pc + pq @ Vector((0, -0.0019, -0.0005)), pq, (0.0024, 0.0006, 0.0019), p["bean"], segs=12, rings=6)
    objs.append(mm.to_object("Glove_charms", coll, subsurf=1))
    return objs

# ============================================================================ toate trei


def build_props():
    p = palette()
    cg = bpy.data.collections.new("Glasses_Cat")
    cv = bpy.data.collections.new("Glove_Mushroom")
    cl = bpy.data.collections.new("Lantern_Moon")
    glasses = R1.merge(build_glasses(p, cg), "Glasses_Cat", cg)
    glove = R1.merge(build_glove(p, cv), "Glove_Mushroom", cv)
    body, swing_parts, pivot = build_lantern(p, cl)
    lantern = R1.merge(body, "Lantern_Moon", cl)
    swing = R1.merge(swing_parts, "Lantern_swing", cl)
    global LANTERN_SWING, LANTERN_PIVOT
    LANTERN_SWING, LANTERN_PIVOT = swing, pivot
    return (glasses, glove, lantern), (cg, cv, cl)


LANTERN_SWING = None
LANTERN_PIVOT = None


def bake_textures(high, key, size, models_dir):
    """Ca R1.bake_and_export, dar doar coacerea (copia de joc rămâne pe loc, nemutată și neexportată)."""
    import numpy as np
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.samples = 8
    bk = scene.render.bake
    bk.use_pass_direct = False; bk.use_pass_indirect = False; bk.use_pass_color = True; bk.margin = 8
    low = bpy.data.objects.new(high.name + "_game", high.data.copy())
    scene.collection.objects.link(low)
    low.matrix_world = high.matrix_world.copy()
    T._unwrap(low)
    for attr in ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_shadow", "visible_volume_scatter"):
        setattr(low, attr, False)
    imgs = {}
    for kind, cs in (("basecolor", "sRGB"), ("roughness", "Non-Color"), ("metallic", "Non-Color"), ("normal", "Non-Color")):
        im = bpy.data.images.new(key + "_" + kind, size, size, alpha=False)
        im.colorspace_settings.name = cs
        imgs[kind] = im
    mat = bpy.data.materials.new("M_" + key)
    if not getattr(mat, "node_tree", None):
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tnodes = {}
    for kind, im in imgs.items():
        tnd = nt.nodes.new("ShaderNodeTexImage"); tnd.image = im; tnodes[kind] = tnd
    nt.links.new(tnodes["basecolor"].outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tnodes["roughness"].outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(tnodes["metallic"].outputs["Color"], bsdf.inputs["Metallic"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tnodes["normal"].outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    low.data.materials.clear(); low.data.materials.append(mat)
    saved = []
    for slot in high.material_slots:
        m = slot.material
        if not (m and m.node_tree):
            continue
        b = m.node_tree.nodes.get("Principled BSDF")
        for nd in m.node_tree.nodes:
            if nd.type == "AMBIENT_OCCLUSION":
                nd.only_local = True
                nd.inputs["Distance"].default_value = min(nd.inputs["Distance"].default_value, 0.004)
        if b is not None:
            saved.append((b, b.inputs["Metallic"].default_value, b.inputs["Coat Weight"].default_value))
            b.inputs["Coat Weight"].default_value = 0.0
    for b, metal, coat in saved:
        b.inputs["Metallic"].default_value = 0.0
    R1._bake(high, low, imgs["basecolor"], "DIFFUSE", {"COLOR"})
    for b, metal, coat in saved:
        b.inputs["Metallic"].default_value = metal
    R1._bake(high, low, imgs["roughness"], "ROUGHNESS")
    R1._bake(high, low, imgs["normal"], "NORMAL")
    for b, metal, coat in saved:
        b.inputs["Emission Color"].default_value = (metal, metal, metal, 1.0)
        b.inputs["Emission Strength"].default_value = 1.0
    R1._bake(high, low, imgs["metallic"], "EMIT")
    for b, metal, coat in saved:
        b.inputs["Emission Strength"].default_value = 0.0
        b.inputs["Coat Weight"].default_value = coat
    os.makedirs(models_dir, exist_ok=True)

    def save(im, path):
        im.filepath_raw = path; im.file_format = "PNG"; im.save()
    save(imgs["basecolor"], os.path.join(models_dir, key + "_basecolor.png"))
    save(imgs["normal"], os.path.join(models_dir, key + "_normal.png"))
    px_r = np.array(imgs["roughness"].pixels[:], dtype=np.float32).reshape(-1, 4)
    px_m = np.array(imgs["metallic"].pixels[:], dtype=np.float32).reshape(-1, 4)
    mask = np.zeros_like(px_r)
    mask[:, 0] = px_m[:, 0]; mask[:, 3] = 1.0 - px_r[:, 0]
    mimg = bpy.data.images.new(key + "_mask", size, size, alpha=True)
    mimg.colorspace_settings.name = "Non-Color"
    mimg.pixels = mask.ravel().tolist()
    save(mimg, os.path.join(models_dir, key + "_mask.png"))
    print("[MindThePaws] texturi:", key)
    return low


def export_lantern(body, swing, pivot, models_dir, glb_dir):
    """Felinarul = corpul + steaua cu lănțișor (pivot sus, la prindere), în același FBX. În joc steaua se leagănă."""
    low_b = bake_textures(body, "lantern", 1024, models_dir)
    low_s = bake_textures(swing, "lantern_Lantern_swing", 512, models_dir)
    me = low_b.data
    xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]; zs = [v.co.z for v in me.vertices]
    off = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(zs)))
    me.transform(Matrix.Translation(-off)); low_b.matrix_world = Matrix.Identity(4)
    pv = pivot - off
    low_s.data.transform(Matrix.Translation(-off - pv))
    low_s.matrix_world = Matrix.Translation(pv)
    for h in (body, swing):
        h.hide_set(True); h.hide_render = True
    body.name += "_high"; swing.name += "_high"
    low_b.name = "Lantern_Moon"; low_s.name = "Lantern_swing"
    T._select_only([low_b, low_s], low_b)
    fbx = os.path.join(models_dir, "lantern.fbx")
    bpy.ops.export_scene.fbx(filepath=fbx, use_selection=True, object_types={"MESH"},
                             apply_unit_scale=True, apply_scale_options="FBX_SCALE_ALL",
                             axis_forward="-Z", axis_up="Y", bake_space_transform=True,
                             mesh_smooth_type="FACE", bake_anim=False, path_mode="STRIP", embed_textures=False)
    print("[MindThePaws] exportat:", fbx)
    if glb_dir:
        os.makedirs(glb_dir, exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=os.path.join(glb_dir, "Lantern_Moon.glb"), export_format="GLB", use_selection=True, export_apply=True)
    return low_b

# ============================================================================ planșa


def build_sheet(colls, out_path, samples, width):
    scene = bpy.context.scene
    sheet = bpy.data.collections.new("Sheet")
    scene.collection.children.link(sheet)
    tilt = 6.0
    rot_x = 90.0 - tilt
    font = None
    for fp in ("C:/Windows/Fonts/georgia.ttf", "C:/Windows/Fonts/times.ttf"):
        if os.path.exists(fp):
            font = bpy.data.fonts.load(fp)
            break
    ink = T.mat_emit("Ink", (0.24, 0.23, 0.23))
    rule_m = T.mat_emit("Rule", (0.45, 0.44, 0.43))
    shadows = []

    def label(text, x, z, size=0.0085, gap=0.008, ln=0.032):
        t = T.make_text(sheet, text, (x, -0.2, z), size, font, ink, rot_x)
        w = T.label_width(t)
        T.add_rule(sheet, x - w / 2 - gap - ln, x - w / 2 - gap, z, -0.2, rule_m, rot_x)
        T.add_rule(sheet, x + w / 2 + gap, x + w / 2 + gap + ln, z, -0.2, rule_m, rot_x)

    cols = [-0.24, -0.08, 0.08, 0.24]
    views = (("Front View", (0, 0, 0)), ("Back View", (0, 0, 180)), ("Side View", (0, 0, -90)), ("3/4 Perspective View", (12, 0, -34)))
    rows = ((colls[0], 0.29, 1.0, "The Cat Glasses (\u201cOchelarii-pisică\u201d) Turnaround"),
            (colls[1], 0.05, 1.0, "The Mushroom Mitten (\u201cMănușa-ciupercă\u201d) Turnaround"),
            (colls[2], -0.21, 0.95, "The Moon Lantern (\u201cFelinarul-lună\u201d) Turnaround"))
    for coll, z, sc, title in rows:
        label(title, 0.0, z + 0.175, size=0.011, gap=0.012, ln=0.14)
        for (name, rot), x in zip(views, cols):
            em = T.instance(sheet, coll, coll.name + name, (x, 0, z), rot)
            em.scale = (sc, sc, sc)
            T.ground_shadow(shadows, (x, 0, z), (0.05, 0, 0), (0, 0.025, 0), 0.28)
            label(name, x, z - 0.016)

    cam = bpy.data.objects.new("SheetCam", bpy.data.cameras.new("SheetCam"))
    sheet.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 0.72
    center = Vector((0.0, 0.0, 0.1))
    d = Vector((0, math.cos(math.radians(tilt)), -math.sin(math.radians(tilt))))
    cam.location = center - d * 3.0
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_end = 10
    scene.camera = cam
    for name, loc, energy, size, color in (("Key", (-1.2, -1.6, 1.8), 110, 1.8, (1.0, 0.97, 0.93)),
                                          ("Fill", (1.5, -1.3, 0.9), 45, 2.2, (0.93, 0.96, 1.0)),
                                          ("Top", (0.0, 0.2, 2.2), 55, 2.5, (1.0, 1.0, 1.0)),
                                          ("Rim", (0.6, 1.8, 1.2), 50, 1.5, (1.0, 0.96, 0.94))):
        ld = bpy.data.lights.new(name, "AREA"); ld.energy = energy; ld.size = size; ld.color = color
        lo = bpy.data.objects.new(name, ld); sheet.objects.link(lo); lo.location = loc
        lo.rotation_euler = (Vector((0, 0, 0.1)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    if not getattr(world, "node_tree", None):
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (*T.srgb_to_lin(BG_SRGB), 1.0)
    bg.inputs["Strength"].default_value = 0.6
    scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.samples = samples
    try:
        scene.cycles.use_denoising = True
    except Exception:
        pass
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"; scene.view_settings.look = "None"; scene.view_settings.exposure = -0.2
    scene.render.resolution_x = width; scene.render.resolution_y = int(width * 1.18); scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"; scene.render.image_settings.color_mode = "RGBA"
    tmp = os.path.splitext(out_path)[0] + "_rgba.png"
    scene.render.filepath = tmp
    bpy.ops.render.render(write_still=True)
    T.composite_on_bg(tmp, out_path, T.project_shadows(scene, cam, shadows))
    try:
        os.remove(tmp)
    except OSError:
        pass
    print("[MindThePaws] planșa:", out_path)

# ============================================================================ main


def main():
    o = parse_args()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    if o["export"]:
        T.GAME_SHEET_THICKNESS = 0.0
    objs, colls = build_props()
    if o["sheet"]:
        os.makedirs(os.path.dirname(o["sheet"]), exist_ok=True)
        build_sheet(colls, o["sheet"], o["samples"], o["width"])
    else:
        for i, c in enumerate(colls):
            bpy.context.scene.collection.children.link(c)
            objs[i].location = (i * 0.16, 0, 0)
    if o["export"]:
        for ob in objs:
            ob.location = (0, 0, 0)
        bpy.context.view_layer.update()
        lows = [R1.bake_and_export(objs[0], "glasses", 1024, o["export"], o["glb"]),
                R1.bake_and_export(objs[1], "glove", 1024, o["export"], o["glb"]),
                export_lantern(objs[2], LANTERN_SWING, LANTERN_PIVOT, o["export"], o["glb"])]
        if o["icons"]:
            for low, key, d in zip(lows, ("glasses", "glove", "lantern"),
                                   ((0.45, -1.0, 0.25), (0.35, -1.0, 0.2), (0.3, -1.0, 0.15))):
                target = low
                if key == "lantern":
                    # iconița: corpul + steaua, într-o copie temporară
                    sw = bpy.data.objects.get("Lantern_swing")
                    copies = []
                    for ob in (low, sw):
                        if ob is None:
                            continue
                        c = bpy.data.objects.new(ob.name + "_icon", ob.data.copy())
                        c.matrix_world = ob.matrix_world.copy()
                        bpy.context.scene.collection.objects.link(c)
                        copies.append(c)
                    target = R1.merge(copies, "LanternIcon", bpy.context.scene.collection)
                R1.render_icon(target, os.path.join(o["icons"], key + ".png"), d)
    if o["save"]:
        bpy.ops.wm.save_as_mainfile(filepath=o["save"])
    print("[MindThePaws] gata: obiectele din a doua rundă")


if __name__ == "__main__":
    main()
