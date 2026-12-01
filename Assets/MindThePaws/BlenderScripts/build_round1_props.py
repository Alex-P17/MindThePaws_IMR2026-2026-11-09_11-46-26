"""
Mind the Paws — obiectele din prima rundă, în stilul ceainicului lui Lumi:
  * „Cheile”  (Key_PawCharm): cheie antică din alamă (inel, tijă strunjită, bart crenelat) + inel de legătură +
                              breloc-lăbuță roz-pastel cu pernuțe („toe beans”) pe ambele fețe;
  * „Jurnalul” (Diary_Star):  carte cu coperți lila-pastel, cotor lila mai închis, chenar în relief cu volute,
                              stea aurie în cinci colțuri, în relief, pe copertă și pagini crem vizibile pe margini.

Fiecare obiect e un singur mesh (un material), cu UV automat și texturi PBR „coapte” din materialele procedurale:
  <cheie>_basecolor.png (sRGB), <cheie>_normal.png (normal map, tangent space), <cheie>_mask.png
  (R = metalic, A = netezime, ca _MetallicGlossMap din URP) — puse în Resources lângă FBX; jocul le aplică din cod.
Pe lângă FBX-urile pentru joc (keys.fbx, diary.fbx), scrie și .glb-uri cu texturile încorporate (PBR standard).

Rulare (Blender 5.x):
  blender --background --factory-startup --python build_round1_props.py -- --sheet "C:/.../round1_props_turnaround.png"
  blender --background --factory-startup --python build_round1_props.py -- --export "C:/.../Assets/Resources/MindThePaws/Models" --glb "C:/.../ReferenceSheets/props"
  opțional: --icons "C:/.../Assets/Resources/MindThePaws/Icons"  --save "C:/.../round1_props.blend"  --samples 64  --width 1500
"""

import bpy
import bmesh
import math
import os
import random
import sys
from mathutils import Matrix, Vector, Quaternion

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_fairy_teapot as T                     # noqa: E402  (Mesh, materiale, glazură/textură, planșă)

BG_SRGB = T.BG_SRGB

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


def principled(name, srgb, rough, metal=0.0, coat=0.0, coat_rough=0.08):
    m = T.mat_simple(name, srgb, rough)
    nt, b = T._principled(m)
    b.inputs["Metallic"].default_value = metal
    if "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = coat_rough
    return m


def palette():
    p = {
        "brass": principled("Brass", (0.62, 0.5, 0.31), 0.52, metal=1.0),
        "brass_ring": principled("BrassRing", (0.7, 0.56, 0.35), 0.45, metal=1.0),
        "charm": principled("PawCharm", (0.96, 0.74, 0.77), 0.55, coat=0.2, coat_rough=0.25),
        "bean": principled("ToeBean", (0.94, 0.64, 0.69), 0.5, coat=0.2, coat_rough=0.25),
        "cover": principled("Cover", (0.82, 0.73, 0.9), 0.6, coat=0.1, coat_rough=0.35),
        "spine": principled("Spine", (0.66, 0.56, 0.8), 0.6, coat=0.1, coat_rough=0.35),
        "trim": principled("CoverTrim", (0.78, 0.69, 0.87), 0.55),
        "pages": principled("Pages", (0.96, 0.92, 0.82), 0.75),
        "gold": principled("StarGold", (0.82, 0.63, 0.4), 0.4, metal=1.0),
    }
    # textură: (crăpelniță, adâncituri, variație, relief, muchii) — aceeași rețetă ca la ceainic
    tex = {"brass": (0.0, 0.9, 0.7, 0.6, 0.3), "brass_ring": (0.0, 0.8, 0.5, 0.4, 0.3),
           "charm": (0.0, 0.5, 0.35, 0.25, 0.35), "bean": (0.0, 0.4, 0.3, 0.2, 0.3),
           "cover": (0.0, 0.55, 0.45, 0.5, 0.5), "spine": (0.0, 0.6, 0.45, 0.5, 0.5), "trim": (0.0, 0.5, 0.3, 0.3, 0.4),
           "pages": (0.0, 0.6, 0.35, 0.0, 0.0), "gold": (0.0, 0.85, 0.5, 0.4, 0.35)}
    for k, args in tex.items():
        T.enrich(p[k], *args, key=k)
    add_cloth_grain(p["cover"]); add_cloth_grain(p["spine"])
    add_page_lines(p["pages"])
    return p


def add_cloth_grain(m):
    """Granulație fină de pânză/piele pe coperți (relief foarte mic)."""
    nt, b = T._principled(m)
    n, L = nt.nodes, nt.links
    tc = n.new("ShaderNodeTexCoord")
    nz = n.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 900.0; nz.inputs["Detail"].default_value = 2.0
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    bp = n.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.12; bp.inputs["Distance"].default_value = 0.0002
    L.new(nz.outputs["Fac"], bp.inputs["Height"])
    if b.inputs["Normal"].is_linked:
        L.new(b.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"])
    L.new(bp.outputs["Normal"], b.inputs["Normal"])


def add_page_lines(m):
    """Liniile foilor pe muchiile blocului de pagini (benzi fine paralele cu coperțile)."""
    nt, b = T._principled(m)
    n, L = nt.nodes, nt.links
    tc = n.new("ShaderNodeTexCoord")
    sep = n.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sep.inputs["Vector"])
    mul = n.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 2600.0
    L.new(sep.outputs["Y"], mul.inputs[0])
    wob = n.new("ShaderNodeTexNoise"); wob.inputs["Scale"].default_value = 60.0
    L.new(tc.outputs["Object"], wob.inputs["Vector"])
    add = n.new("ShaderNodeMath"); add.operation = "MULTIPLY_ADD"; add.inputs[2].default_value = 0.0
    L.new(wob.outputs["Fac"], add.inputs[0]); add.inputs[1].default_value = 3.0
    s2 = n.new("ShaderNodeMath"); s2.operation = "ADD"
    L.new(mul.outputs[0], s2.inputs[0]); L.new(add.outputs[0], s2.inputs[1])
    sn = n.new("ShaderNodeMath"); sn.operation = "SINE"; L.new(s2.outputs[0], sn.inputs[0])
    r = n.new("ShaderNodeValToRGB")
    r.color_ramp.elements[0].position = 0.0; r.color_ramp.elements[0].color = (0.8, 0.76, 0.68, 1)
    r.color_ramp.elements[1].position = 1.0; r.color_ramp.elements[1].color = (1, 1, 1, 1)
    mr = n.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -1.0; mr.inputs["From Max"].default_value = 1.0
    L.new(sn.outputs[0], mr.inputs["Value"]); L.new(mr.outputs["Result"], r.inputs["Fac"])
    mx = n.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs["Factor"].default_value = 1.0
    src = b.inputs["Base Color"].links[0].from_socket if b.inputs["Base Color"].is_linked else None
    if src is not None:
        L.new(src, mx.inputs[6])
    else:
        mx.inputs[6].default_value = b.inputs["Base Color"].default_value
    L.new(r.outputs["Color"], mx.inputs[7])
    L.new(mx.outputs[2], b.inputs["Base Color"])

# ============================================================================ geometrie: cheia


def ring_loop(mb, center, ax_u, ax_v, ru, rv, tube, m, steps=40, ring=12):
    pts = [center + ax_u * math.cos(a) * ru + ax_v * math.sin(a) * rv for a in (k / steps * math.tau for k in range(steps))]
    nrm = [ax_u.cross(ax_v).normalized()] * steps
    mb.loft(pts, [tube] * steps, 1.0, m, ring=ring, loop=True, normals=nrm)
    return pts


def build_key(p, coll):
    """Cheia + inelul + lăbuța: corpul neted (Subdivision) și bartul crenelat (teșit, separat), apoi un singur obiect."""
    X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
    mb = T.Mesh()
    # tija strunjită (lathe pe Z), cu inele decorative
    prof = [(0.0, 0.0), (0.0044, 0.0), (0.0047, 0.0012), (0.0042, 0.003), (0.004, 0.019), (0.0053, 0.0205),
            (0.0056, 0.0228), (0.0043, 0.0245), (0.004, 0.043), (0.0057, 0.0455), (0.006, 0.0485), (0.0046, 0.0505),
            (0.0048, 0.0555), (0.0058, 0.0575), (0.0, 0.0605)]
    mb.lathe(prof, p["brass"], steps=28)
    # „gâtul” de sub inel și inelul (oval) al cheii
    bow_c, bru, brv = Vector((0, 0, 0.0785)), 0.0148, 0.0168
    mb.ellipsoid(Vector((0, 0, 0.0605)), Quaternion(), (0.0063, 0.0063, 0.0034), p["brass"], segs=20, rings=10)
    ring_loop(mb, bow_c, X, Z, bru, brv, 0.0044, p["brass"], steps=48, ring=14)
    # inelul de legătură, prins de inelul cheii jos-dreapta
    a = math.radians(-32)
    P = bow_c + X * math.cos(a) * bru + Z * math.sin(a) * brv
    nout = (X * math.cos(a) / bru + Z * math.sin(a) / brv).normalized()
    jr_c = P + nout * 0.0034
    ring_loop(mb, jr_c, nout, Y, 0.0062, 0.0062, 0.0011, p["brass_ring"], steps=32, ring=8)
    H = jr_c + nout * 0.0062                                     # punctul de agățare
    # urechiușa lăbuței + lăbuța (roz pastel), puțin rotită
    bail_c = H - Z * 0.0027
    ring_loop(mb, bail_c, Z, X, 0.0027, 0.0027, 0.0009, p["brass_ring"], steps=24, ring=8)
    pc = bail_c - Z * (0.0027 + 0.0118)
    rot = Quaternion(Y, math.radians(-8))

    def at(v):
        return pc + rot @ v
    mb.ellipsoid(at(Vector((0, 0, -0.003))), rot, (0.0097, 0.0043, 0.0086), p["charm"], segs=24, rings=12)
    toes = [(-0.0082, 0.0038), (-0.0031, 0.0082), (0.0031, 0.0082), (0.0082, 0.0038)]
    for tx, tz in toes:
        mb.ellipsoid(at(Vector((tx, 0, tz))), rot @ Quaternion(Y, -tx * 25), (0.0047, 0.004, 0.005), p["charm"], segs=18, rings=10)
    for side in (-1, 1):                                         # pernuțele, pe ambele fețe
        mb.ellipsoid(at(Vector((0, side * 0.0036, -0.0035))), rot, (0.0047, 0.0011, 0.0034), p["bean"], segs=18, rings=8)
        for sx in (-1, 1):
            mb.ellipsoid(at(Vector((sx * 0.0028, side * 0.0035, -0.0062))), rot, (0.0029, 0.001, 0.0027), p["bean"], segs=14, rings=8)
        for tx, tz in toes:
            mb.ellipsoid(at(Vector((tx * 1.02, side * 0.003, tz + 0.0004))), rot, (0.0019, 0.0009, 0.0022), p["bean"], segs=14, rings=8)
    body = mb.to_object("Key_body", coll, subsurf=1)
    # bartul: coloană + trei dinți (cutii teșite), ca un „E” crenelat
    bm = bmesh.new()
    for x0, x1, z0, z1 in ((-0.0108, -0.0025, 0.0012, 0.0212), (-0.0178, -0.0105, 0.0012, 0.0068),
                           (-0.0178, -0.0105, 0.0098, 0.0142), (-0.0145, -0.0105, 0.0172, 0.0212)):
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(((x0 + x1) / 2, 0, (z0 + z1) / 2)) @
                              Matrix.Diagonal((x1 - x0, 0.0052, z1 - z0, 1)))
    me = bpy.data.meshes.new("Key_bit"); bm.to_mesh(me); bm.free()
    me.materials.append(p["brass"])
    bit = bpy.data.objects.new("Key_bit", me); coll.objects.link(bit)
    bv = bit.modifiers.new("Bevel", "BEVEL"); bv.width = 0.0006; bv.segments = 3
    for pl in me.polygons:
        pl.use_smooth = True
    return [body, bit]

# ============================================================================ geometrie: jurnalul


W, H_BOOK, D = 0.1, 0.136, 0.028         # lățime (X), înălțime (Z), grosime (Y)
COVER_T = 0.0026
SPINE_X = -W / 2 + D / 2                 # centrul arcului cotorului
FRONT_CX = 0.006                         # centrul panoului copertei (fără cotor)


def cover_profile(steps=14):
    """Profilul (văzut de sus) al coperților + cotorului rotunjit: un „C” gros, închis."""
    ro, ri = D / 2, D / 2 - COVER_T
    xr = W / 2
    outer = [(xr, -ro)] + [(SPINE_X + math.cos(a) * ro, math.sin(a) * ro)
                           for a in (math.radians(-90 - 180 * k / steps) for k in range(steps + 1))] + [(xr, ro)]
    inner = [(xr, ri)] + [(SPINE_X + math.cos(a) * ri, math.sin(a) * ri)
                          for a in (math.radians(90 + 180 * k / steps) for k in range(steps + 1))] + [(xr, -ri)]
    return outer + inner


def build_diary(p, coll):
    objs = []
    # coperțile + cotorul: profil extrudat pe Z, teșit; cotorul (x mic) are materialul mai închis
    prof = cover_profile()
    bm = bmesh.new()
    bot = [bm.verts.new((x, y, 0.0)) for x, y in prof]
    top = [bm.verts.new((x, y, H_BOOK)) for x, y in prof]
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    n = len(prof)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new("Diary_cover"); bm.to_mesh(me); bm.free()
    me.materials.append(p["cover"]); me.materials.append(p["spine"])
    for pl in me.polygons:
        pl.use_smooth = True
        if pl.center.x < SPINE_X + 0.0085:
            pl.material_index = 1
    cover = bpy.data.objects.new("Diary_cover", me); coll.objects.link(cover)
    bv = cover.modifiers.new("Bevel", "BEVEL"); bv.width = 0.0009; bv.segments = 3; bv.limit_method = "ANGLE"
    sb = cover.modifiers.new("Smooth", "SMOOTH_BY_ANGLE") if hasattr(bpy.types, "SmoothByAngleModifier") else None
    objs.append(cover)
    # blocul de pagini (crem), puțin retras față de coperți
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0.0035, 0, H_BOOK / 2)) @
                          Matrix.Diagonal((W - 0.0125, D - 2 * COVER_T - 0.0006, H_BOOK - 0.0055, 1)))
    me = bpy.data.meshes.new("Diary_pages"); bm.to_mesh(me); bm.free()
    me.materials.append(p["pages"])
    pages = bpy.data.objects.new("Diary_pages", me); coll.objects.link(pages)
    bv = pages.modifiers.new("Bevel", "BEVEL"); bv.width = 0.0006; bv.segments = 2
    objs.append(pages)
    # chenarul în relief (două linii cu colțuri rotunjite + volute) pe ambele coperți, steaua pe cea din față
    mb = T.Mesh()
    for side in (-1, 1):
        y0 = side * (D / 2 + 0.00012)
        nrm = Vector((0, side, 0))
        for inset, w in ((0.0075, 0.00075), (0.0102, 0.00055)):
            x0, x1 = SPINE_X + 0.0095 + inset - 0.006, W / 2 - inset
            z0, z1 = inset, H_BOOK - inset
            rc = 0.0035
            pts = []
            for cx, cz, a0 in ((x1 - rc, z1 - rc, 0), (x0 + rc, z1 - rc, 90), (x0 + rc, z0 + rc, 180), (x1 - rc, z0 + rc, 270)):
                for k in range(7):
                    a = math.radians(a0 + 90 * k / 6)
                    pts.append(Vector((cx + math.cos(a) * rc, y0, cz + math.sin(a) * rc)))
            mb.loft(pts, [w] * len(pts), 0.6, p["trim"], ring=6, loop=True, normals=[nrm] * len(pts))
        # volute mici în colțuri (spirale)
        ins = 0.0102
        x0, x1 = SPINE_X + 0.0095 + ins - 0.006, W / 2 - ins
        for cx, cz, sx, sz in ((x0, ins, 1, 1), (x1, ins, -1, 1), (x0, H_BOOK - ins, 1, -1), (x1, H_BOOK - ins, -1, -1)):
            sp = []
            for k in range(22):
                u = k / 21
                ang = u * 1.7 * math.tau
                rr = 0.0042 * (1 - 0.75 * u)
                sp.append(Vector((cx + sx * (0.0036 + math.cos(ang) * rr * 0.9), y0, cz + sz * (0.0036 + math.sin(ang) * rr))))
            mb.loft(sp, [0.0005] * len(sp), 0.6, p["trim"], ring=6, normals=[nrm] * len(sp))
    trim = mb.to_object("Diary_trim", coll, subsurf=1)
    objs.append(trim)
    # steaua aurie, fațetată, în relief
    bm = bmesh.new()
    R, r = 0.0175, 0.0071
    cx, cz, y0 = FRONT_CX, H_BOOK * 0.5, -(D / 2)
    outline = []
    for k in range(10):
        a = math.radians(90 + 36 * k)
        rad = R if k % 2 == 0 else r
        outline.append((cx + math.cos(a) * rad, cz + math.sin(a) * rad))
    base = [bm.verts.new((x, y0 + 0.0003, z)) for x, z in outline]
    rim = [bm.verts.new((x, y0 - 0.0013, z)) for x, z in outline]
    apex = bm.verts.new((cx, y0 - 0.0058, cz))
    for i in range(10):
        j = (i + 1) % 10
        bm.faces.new((base[i], base[j], rim[j], rim[i]))
        bm.faces.new((rim[i], rim[j], apex))
    bm.faces.new(list(reversed(base)))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new("Diary_star"); bm.to_mesh(me); bm.free()
    me.materials.append(p["gold"])
    star = bpy.data.objects.new("Diary_star", me); coll.objects.link(star)
    bv = star.modifiers.new("Bevel", "BEVEL"); bv.width = 0.00045; bv.segments = 2; bv.limit_method = "ANGLE"
    objs.append(star)
    return objs

# ============================================================================ un singur mesh per obiect


def merge(objs, name, coll):
    """Toate piesele (cu modificatorii aplicați) într-un singur mesh, cu materialele păstrate."""
    dg = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    mats = []
    for o in objs:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        me.transform(o.matrix_world)
        remap = []
        for m in me.materials:
            if m not in mats:
                mats.append(m)
            remap.append(mats.index(m))
        before = len(bm.faces)
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        for f in bm.faces[before:]:
            if remap:
                f.material_index = remap[min(f.material_index, len(remap) - 1)]
        bpy.data.meshes.remove(me)
    out = bpy.data.meshes.new(name)
    bm.to_mesh(out); bm.free()
    for m in mats:
        out.materials.append(m)
    ob = bpy.data.objects.new(name, out)
    coll.objects.link(ob)
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
    return ob


def build_props():
    p = palette()
    ck = bpy.data.collections.new("Key_PawCharm")
    cd = bpy.data.collections.new("Diary_Star")
    key = merge(build_key(p, ck), "Key_PawCharm", ck)
    diary = merge(build_diary(p, cd), "Diary_Star", cd)
    return key, diary, ck, cd

# ============================================================================ planșa


def build_sheet(ck, cd, out_path, samples, width):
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
    # cheia: scalată ×1.7 pe planșă (e mică), jurnalul ×1.0
    for row, (coll, z, sc, title) in enumerate(((ck, 0.17, 1.75, "The Keys (\u201cCheile\u201d) Turnaround"),
                                                (cd, -0.12, 1.0, "The Diary (\u201cJurnalul\u201d) Turnaround"))):
        label(title, 0.0, z + (0.205 if row == 0 else 0.178), size=0.0125, gap=0.012, ln=0.17)
        for (name, rot), x in zip(views, cols):
            em = T.instance(sheet, coll, coll.name + name, (x, 0, z), rot)
            em.scale = (sc, sc, sc)
            T.ground_shadow(shadows, (x, 0, z), (0.05 * (0.55 if row == 0 else 1.0), 0, 0), (0, 0.025, 0), 0.28)
            label(name, x, z - 0.016)

    cam = bpy.data.objects.new("SheetCam", bpy.data.cameras.new("SheetCam"))
    sheet.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 0.64
    center = Vector((0.0, 0.0, 0.085))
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
    scene.render.resolution_x = width; scene.render.resolution_y = int(width * 1.06); scene.render.resolution_percentage = 100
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

# ============================================================================ coacerea texturilor PBR + export


def _bake(high, low, img, kind, pass_filter=None):
    nt = low.active_material.node_tree
    tex = next(nd for nd in nt.nodes if nd.type == "TEX_IMAGE" and nd.image == img)
    nt.nodes.active = tex
    T._select_only([high, low], low)
    kw = dict(type=kind, use_selected_to_active=True, cage_extrusion=0.0003, max_ray_distance=0.0006, margin=8)
    if pass_filter:
        kw["pass_filter"] = pass_filter
    bpy.ops.object.bake(**kw)


def bake_and_export(high, key, size, models_dir, glb_dir):
    """UV automat + coacere (culoare, rugozitate, metalic, normal) → PNG-uri în Resources + FBX (+ GLB)."""
    import numpy as np
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.samples = 8
    bk = scene.render.bake
    bk.use_pass_direct = False; bk.use_pass_indirect = False; bk.use_pass_color = True; bk.margin = 8
    # copia „de joc” (aceeași geometrie, deja ușoară) cu UV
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
    # pregătirea materialelor originale: AO doar local, fără glazură/translucență în culoare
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
    # 1. culoarea (cu metalicul la 0, altfel pasul „diffuse” iese negru pe alamă/aur)
    for b, metal, coat in saved:
        b.inputs["Metallic"].default_value = 0.0
    _bake(high, low, imgs["basecolor"], "DIFFUSE", {"COLOR"})
    # 2. rugozitatea și 3. normalele (cu reliefurile din materiale)
    for b, metal, coat in saved:
        b.inputs["Metallic"].default_value = metal
    _bake(high, low, imgs["roughness"], "ROUGHNESS")
    _bake(high, low, imgs["normal"], "NORMAL")
    # 4. metalicul: emisie = valoarea metalică a fiecărui material
    for b, metal, coat in saved:
        b.inputs["Emission Color"].default_value = (metal, metal, metal, 1.0)
        b.inputs["Emission Strength"].default_value = 1.0
    _bake(high, low, imgs["metallic"], "EMIT")
    for b, metal, coat in saved:
        b.inputs["Emission Strength"].default_value = 0.0
        b.inputs["Coat Weight"].default_value = coat
    os.makedirs(models_dir, exist_ok=True)

    def save(im, path):
        im.filepath_raw = path; im.file_format = "PNG"; im.save()
    save(imgs["basecolor"], os.path.join(models_dir, key + "_basecolor.png"))
    save(imgs["normal"], os.path.join(models_dir, key + "_normal.png"))
    # mască URP (_MetallicGlossMap): R = metalic, G = 0, B = 0, A = netezime (1 - rugozitate)
    px_r = np.array(imgs["roughness"].pixels[:], dtype=np.float32).reshape(-1, 4)
    px_m = np.array(imgs["metallic"].pixels[:], dtype=np.float32).reshape(-1, 4)
    mask = np.zeros_like(px_r)
    mask[:, 0] = px_m[:, 0]; mask[:, 3] = 1.0 - px_r[:, 0]
    mimg = bpy.data.images.new(key + "_mask", size, size, alpha=True)
    mimg.colorspace_settings.name = "Non-Color"
    mimg.pixels = mask.ravel().tolist()
    save(mimg, os.path.join(models_dir, key + "_mask.png"))
    print("[MindThePaws] texturi:", key, "→", models_dir)
    # modelul rămâne ÎN PICIOARE (fața spre +Z în Unity): așa apare în mână / ca previzualizare;
    # jocul îl culcă singur pe suprafață când e lăsat jos (Graybox.SetLying)
    me = low.data
    # mesh-ul de joc: originea la bază (centrat), un singur material, numele cerut
    xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]; zs = [v.co.z for v in me.vertices]
    off = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(zs)))
    me.transform(Matrix.Translation(-off))
    low.matrix_world = Matrix.Identity(4)
    high.hide_set(True); high.hide_render = True
    final_name = high.name
    high.name = high.name + "_high"
    low.name = final_name
    T._select_only([low], low)
    fbx = os.path.join(models_dir, key + ".fbx")
    bpy.ops.export_scene.fbx(filepath=fbx, use_selection=True, object_types={"MESH"},
                             apply_unit_scale=True, apply_scale_options="FBX_SCALE_ALL",
                             axis_forward="-Z", axis_up="Y", bake_space_transform=True,
                             mesh_smooth_type="FACE", bake_anim=False, path_mode="STRIP", embed_textures=False)
    tris = sum(len(pl.vertices) - 2 for pl in me.polygons)
    print("[MindThePaws] exportat:", fbx, "triunghiuri:", tris)
    if glb_dir:
        os.makedirs(glb_dir, exist_ok=True)
        glb = os.path.join(glb_dir, final_name + ".glb")
        bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", use_selection=True, export_apply=True)
        print("[MindThePaws] glb:", glb)
    return low

# ============================================================================ iconițe pentru inventar


def render_icon(obj, path, cam_dir):
    scene = bpy.context.scene
    for o in scene.objects:
        if o.type in ("MESH", "LIGHT") and o is not obj:
            o.hide_render = True
    obj.hide_render = False
    scene.render.engine = "CYCLES"; scene.cycles.samples = 48
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = 512
    scene.view_settings.view_transform = "Standard"; scene.view_settings.exposure = -0.6
    if scene.world and scene.world.node_tree and scene.world.node_tree.nodes.get("Background"):
        scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
    dims = obj.dimensions
    s = max(dims)
    target = obj.matrix_world.translation + Vector((0, 0, dims.z * 0.5))
    made = []
    for name, off, e in (("IK", (-1.2, -1.6, 1.6), 260), ("IF", (1.6, -1.2, 0.8), 120), ("IR", (0.4, 1.6, 1.4), 160)):
        ld = bpy.data.lights.new(name, "AREA"); ld.energy = e * 0.35 * (s * 2) ** 2; ld.size = 1.4 * s * 2
        lo = bpy.data.objects.new(name, ld); scene.collection.objects.link(lo)
        lo.location = target + Vector(off) * s * 2
        lo.rotation_euler = (target - lo.location).to_track_quat("-Z", "Y").to_euler()
        made.append(lo)
    cam = bpy.data.objects.new("IC", bpy.data.cameras.new("IC")); scene.collection.objects.link(cam)
    cam.data.type = "ORTHO"; cam.data.ortho_scale = s * 1.25
    cam.location = target + Vector(cam_dir).normalized() * 1.0
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    os.makedirs(os.path.dirname(path), exist_ok=True)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    for o in made + [cam]:
        bpy.data.objects.remove(o, do_unlink=True)
    print("[MindThePaws] iconiță:", path)


def main():
    o = parse_args()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    if o["export"]:
        T.GAME_SHEET_THICKNESS = 0.0
    key, diary, ck, cd = build_props()
    if o["sheet"]:
        os.makedirs(os.path.dirname(o["sheet"]), exist_ok=True)
        build_sheet(ck, cd, o["sheet"], o["samples"], o["width"])
    else:
        bpy.context.scene.collection.children.link(ck)
        bpy.context.scene.collection.children.link(cd)
        diary.location = (0.12, 0, 0)
    if o["export"]:
        diary.location = (0, 0, 0)
        bpy.context.view_layer.update()
        k_low = bake_and_export(key, "keys", 1024, o["export"], o["glb"])
        d_low = bake_and_export(diary, "diary", 1024, o["export"], o["glb"])
        if o["icons"]:
            render_icon(k_low, os.path.join(o["icons"], "keys.png"), (0.55, -1.0, 0.35))
            render_icon(d_low, os.path.join(o["icons"], "diary.png"), (0.6, -1.0, 0.3))
    if o["save"]:
        bpy.ops.wm.save_as_mainfile(filepath=o["save"])
    print("[MindThePaws] gata: obiectele din prima rundă")


if __name__ == "__main__":
    main()
