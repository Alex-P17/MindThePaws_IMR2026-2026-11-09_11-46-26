"""
Mind the Paws — zâna Lumi și norul ei cu inel de stele, în stilul ceainicului (pastel, mat-satinat, translucid).

Ierarhie (pentru joc și pentru .glb):
  Lumi (gol, pivot la baza norului)
   ├─ Lumi_Fairy            corp + cap + păr + rochie + fața + florea (un mesh, un set de texturi)
   ├─ Lumi_Wing_L / _R      aripile translucide (pivot la rădăcina aripii → se pot „bate” în joc)
   ├─ Lumi_Cloud            norul pufos
   └─ Lumi_StarOrbit        gol înclinat (pivot în centrul inelului → se rotește în joc)
        ├─ Lumi_OrbitalRing inelul translucid, strălucitor
        └─ Star_01..Star_09 stelele mici, calde, emisive
Scara: Lumi are ~8.5 cm (încape în ceainic), norul ~13 cm; aceeași scară reală ca ceainicul, cheile și jurnalul.

Rulare:
  blender --background --factory-startup --python build_lumi.py -- --sheet "C:/.../lumi_turnaround.png"
  blender --background --factory-startup --python build_lumi.py -- --export "C:/.../Assets/Resources/MindThePaws/Models" --glb "C:/.../ReferenceSheets/lumi"
  opțional: --save "C:/.../lumi.blend"  --samples 64  --width 1500
"""

import bpy
import bmesh
import math
import os
import random
import sys
from mathutils import Matrix, Vector, Quaternion
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_fairy_teapot as T                     # noqa: E402

U = 0.085                                          # 1 unitate de modelare = înălțimea lui Lumi (m)
MB_K = 0.574                                       # metaball: semi-axa suprafeței ≈ 0.574 · rază · size


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    o = {"sheet": None, "export": None, "glb": None, "save": None, "samples": 64, "width": 1500}
    i = 0
    while i < len(argv):
        k = argv[i]
        if k in ("--sheet", "--export", "--glb", "--save") and i + 1 < len(argv):
            o[k[2:]] = os.path.abspath(argv[i + 1]); i += 1
        elif k in ("--samples", "--width") and i + 1 < len(argv):
            o[k[2:]] = int(argv[i + 1]); i += 1
        i += 1
    return o

# ============================================================================ materiale


def principled(name, srgb, rough, sss=0.0, coat=0.0, alpha=1.0, emit=None, emit_strength=0.0, transmission=0.0):
    m = T.mat_simple(name, srgb, rough)
    nt, b = T._principled(m)
    if sss > 0 and "Subsurface Weight" in b.inputs:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = (1.0, 0.45, 0.3)
        b.inputs["Subsurface Scale"].default_value = 0.004
    if coat > 0 and "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.2
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
        try:
            m.surface_render_method = "BLENDED"
        except Exception:
            pass
    if transmission > 0 and "Transmission Weight" in b.inputs:
        b.inputs["Transmission Weight"].default_value = transmission
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*T.srgb_to_lin(emit), 1.0)
        b.inputs["Emission Strength"].default_value = emit_strength
    return m


def add_streaks(m, scale=(220.0, 220.0, 22.0), lo=0.86, strength=0.25):
    """Șuvițe fine (zgomot întins pe verticală) — pentru păr; culoare + relief."""
    nt, b = T._principled(m)
    n, L = nt.nodes, nt.links
    tc = n.new("ShaderNodeTexCoord")
    mp = n.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = scale
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = n.new("ShaderNodeTexNoise"); nz.inputs["Detail"].default_value = 6.0
    L.new(mp.outputs["Vector"], nz.inputs["Vector"])
    r = n.new("ShaderNodeValToRGB")
    r.color_ramp.elements[0].position = 0.3; r.color_ramp.elements[0].color = (lo, lo, lo, 1)
    r.color_ramp.elements[1].position = 0.7; r.color_ramp.elements[1].color = (1.06, 1.06, 1.06, 1)
    L.new(nz.outputs["Fac"], r.inputs["Fac"])
    mx = n.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs["Factor"].default_value = 1.0
    bc = b.inputs["Base Color"]
    if bc.is_linked:
        L.new(bc.links[0].from_socket, mx.inputs[6])
    else:
        mx.inputs[6].default_value = bc.default_value
    L.new(r.outputs["Color"], mx.inputs[7]); L.new(mx.outputs[2], bc)
    bp = n.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = strength; bp.inputs["Distance"].default_value = 0.0003
    L.new(nz.outputs["Fac"], bp.inputs["Height"])
    if b.inputs["Normal"].is_linked:
        L.new(b.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"])
    L.new(bp.outputs["Normal"], b.inputs["Normal"])


def add_blush(m, centers, radius, color=(0.97, 0.6, 0.6), amount=0.7):
    """Rumeneală moale, ca pulverizată: amestec roz în culoarea pielii, cu cădere lină în jurul obrajilor."""
    nt, b = T._principled(m)
    n, L = nt.nodes, nt.links
    tc = n.new("ShaderNodeTexCoord")
    dmin = None
    for c in centers:
        d = n.new("ShaderNodeVectorMath"); d.operation = "DISTANCE"
        d.inputs[1].default_value = tuple(c)
        L.new(tc.outputs["Object"], d.inputs[0])
        if dmin is None:
            dmin = d.outputs["Value"]
        else:
            mn = n.new("ShaderNodeMath"); mn.operation = "MINIMUM"
            L.new(dmin, mn.inputs[0]); L.new(d.outputs["Value"], mn.inputs[1])
            dmin = mn.outputs[0]
    mr = n.new("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHSTEP"
    mr.inputs["From Min"].default_value = radius * 0.15; mr.inputs["From Max"].default_value = radius
    mr.inputs["To Min"].default_value = amount; mr.inputs["To Max"].default_value = 0.0
    L.new(dmin, mr.inputs["Value"])
    mx = n.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MIX"
    L.new(mr.outputs["Result"], mx.inputs["Factor"])
    bc = b.inputs["Base Color"]
    if bc.is_linked:
        L.new(bc.links[0].from_socket, mx.inputs[6])
    else:
        mx.inputs[6].default_value = bc.default_value
    mx.inputs[7].default_value = (*T.srgb_to_lin(color), 1.0)
    L.new(mx.outputs[2], bc)


def palette():
    p = {
        "skin": principled("Skin", (0.99, 0.83, 0.75), 0.55, sss=0.12),
        "blush": principled("Blush", (0.97, 0.57, 0.57), 0.6, sss=0.1),
        "ear_in": principled("EarInner", (0.98, 0.7, 0.66), 0.55, sss=0.1),
        "line": principled("EyeLine", (0.36, 0.31, 0.3), 0.6),
        "mouth": principled("Mouth", (0.79, 0.47, 0.45), 0.55),
        "brow": principled("Brow", (0.5, 0.7, 0.67), 0.6),
        "hair": principled("Hair", (0.66, 0.84, 0.8), 0.5, coat=0.15),
        "hair_lock": T.mat_gradient("HairLock", (0.58, 0.78, 0.75), (0.74, 0.9, 0.86), rough=0.45),
        "dress": principled("Dress", (1.0, 0.9, 0.78), 0.62, sss=0.05),
        "flower": principled("Flower", (0.98, 0.56, 0.5), 0.5),
        "flower_c": principled("FlowerCenter", (0.99, 0.76, 0.55), 0.5),
        "wing": T.mat_gradient("WingGrad", (0.97, 0.66, 0.68), (0.99, 0.84, 0.78), rough=0.25),
        "wing_rim": principled("WingRim", (0.97, 0.66, 0.64), 0.3, alpha=0.8, coat=0.4),
        "vein": principled("WingVein", (0.95, 0.6, 0.6), 0.35, alpha=0.75),
        "cloud": principled("Cloud", (0.99, 0.94, 0.87), 0.6, sss=0.2),
        "ring": principled("OrbitRing", (1.0, 0.95, 0.82), 0.3, alpha=0.45, emit=(1.0, 0.92, 0.75), emit_strength=0.6),
        "star": principled("Star", (1.0, 0.88, 0.55), 0.45, emit=(1.0, 0.85, 0.5), emit_strength=0.5),
    }
    for k, args in {"skin": (0.0, 0.25, 0.3, 0.15, 0.2), "dress": (0.0, 0.25, 0.3, 0.3, 0.3),
                    "hair": (0.0, 0.45, 0.45, 0.4, 0.3), "cloud": (0.0, 0.5, 0.3, 0.35, 0.2),
                    "flower": (0.0, 0.5, 0.3, 0.2, 0.3), "star": (0.0, 0.4, 0.3, 0.3, 0.2)}.items():
        T.enrich(p[k], *args, key=k)
    wg = p["wing"]; _nt, _b = T._principled(wg)
    _b.inputs["Alpha"].default_value = 0.55
    if "Coat Weight" in _b.inputs:
        _b.inputs["Coat Weight"].default_value = 0.4
    try:
        wg.surface_render_method = "BLENDED"
    except Exception:
        pass
    add_streaks(p["hair"], scale=(150.0, 150.0, 18.0), lo=0.82, strength=0.55)
    return p

# ============================================================================ utilitare


def metaball_obj(name, elems, mat, resolution, coll, threshold=0.6):
    """elems: (tip, centru, semi-axe (x,y,z) sau rază, rotație, negativ). Întoarce un obiect mesh (metaball convertit)."""
    mb = bpy.data.metaballs.new(name + "MB")
    mb.resolution = resolution
    mb.render_resolution = resolution
    mb.threshold = threshold
    for kind, co, size, rot, neg in elems:
        e = mb.elements.new(type="ELLIPSOID" if kind == "E" else "BALL")
        e.co = co
        if kind == "E":
            e.radius = 1.0 / MB_K
            e.size_x, e.size_y, e.size_z = size
            e.rotation = rot or Quaternion()
        else:
            e.radius = size / MB_K
        e.use_negative = bool(neg)
    tmp = bpy.data.objects.new(name + "MBObj", mb)
    bpy.context.scene.collection.objects.link(tmp)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp, do_unlink=True)
    bpy.data.metaballs.remove(mb)
    me.name = name
    me.materials.append(mat)
    for pl in me.polygons:
        pl.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def bvh_of(ob):
    """BVH din datele mesh-ului (obiectul nu trebuie să fie în scenă)."""
    me = ob.data
    return BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [tuple(pl.vertices) for pl in me.polygons])


def chain(a, b, ra, rb, n):
    return [("B", a.lerp(b, k / (n - 1)), ra + (rb - ra) * k / (n - 1), None, False) for k in range(n)]


FACE_C, FACE_R = Vector((0.0, 0.0, 0.79)), Vector((0.13, 0.118, 0.135))
HAIR_C, HAIR_R = Vector((0.0, 0.016, 0.8)), Vector((0.163, 0.154, 0.158))
FACE_BVH = None                       # suprafața reală a capului (metaball cu obraji plini), pentru trăsături


def face_pt(x, z, off=0.0):
    """Punct pe fața lui Lumi văzută din față (−Y) + decalaj pe normală: pe suprafața reală a capului, dacă există."""
    if FACE_BVH is not None:
        hit = FACE_BVH.ray_cast(Vector((x, -1.0, z)), Vector((0, 1, 0)))
        if hit[0] is not None:
            n = hit[1].normalized()
            if n.y > 0:
                n = -n
            return hit[0] + n * off, n
    a, b, c = FACE_R
    q = 1.0 - (x / a) ** 2 - ((z - FACE_C.z) / c) ** 2
    y = -b * math.sqrt(max(0.0, q))
    p = Vector((x, y, z))
    n = Vector((x / a ** 2, y / b ** 2, (z - FACE_C.z) / c ** 2)).normalized()
    return p + n * off, n

# ============================================================================ Lumi


def hair_pt(phi_deg, z, lift=0.0):
    """Punct pe „calota” părului (elipsoid în jurul capului), la azimut (−90° = față) și înălțime; sub ecuator
    șuvițele cad drept în jos (raza nu mai scade), ca să încadreze fața până la bărbie."""
    a, b, c = HAIR_R
    zz = max(-0.55, min(1.0, (z - HAIR_C.z) / c))
    r = math.sqrt(max(0.0, 1.0 - zz * zz))
    if z < HAIR_C.z:                                   # sub ecuator: bob-ul se evazează puțin spre vârfuri
        r = max(r, 0.92) + 0.32 * max(0.0, (HAIR_C.z - z) / c - 0.35)
    ph = math.radians(phi_deg)
    out = Vector((math.cos(ph) * a * r, math.sin(ph) * b * r, 0.0))
    p = Vector((HAIR_C.x, HAIR_C.y, z)) + out
    n = (p - Vector((HAIR_C.x, HAIR_C.y, min(z, HAIR_C.z + 0.02)))).normalized()
    return p + n * lift, n


def hair_lock(mb, mat, phi0, z0, phi1, z1, w, rnd, wave=8.0, curl=1.0, n=13, lift0=0.004, lift1=0.012, thick=0.68):
    """O șuviță: panglică turtită, ondulată, care urmează calota și se termină cu o buclă răsucită în afară."""
    pts, nrm = [], []
    ph_w = rnd.uniform(0, math.tau)
    for i in range(n):
        s = i / (n - 1)
        phi = phi0 + (phi1 - phi0) * s + wave * math.sin(s * math.pi * 1.6 + ph_w)
        z = z0 + (z1 - z0) * (s ** 0.9)
        lift = lift0 + (lift1 - lift0) * math.sin(math.pi * min(1.0, s * 1.2)) + 0.012 * math.sin(math.pi * s)
        q, nn = hair_pt(phi, z, lift)
        pts.append(q); nrm.append(nn)
    # bucla de la vârf: se întoarce în afară și puțin în sus
    tip, tn = pts[-1], nrm[-1]
    tang = (pts[-1] - pts[-3]).normalized()
    for k in range(1, 5):
        a = k / 4 * math.pi * 0.95 * curl
        pts.append(tip + tang * math.sin(a) * 0.026 + tn * (1 - math.cos(a)) * 0.026)
        nrm.append(tn)
    m = len(pts)
    widths = []
    for i in range(m):
        s = i / (m - 1)
        widths.append(w * (0.85 + 0.3 * math.sin(math.pi * min(1.0, s * 1.15))) * (1.0 - 0.72 * s ** 2.2) + 0.0025)
    sides = []
    for i in range(m):
        tg = (pts[min(i + 1, m - 1)] - pts[max(i - 1, 0)]).normalized()
        sd = nrm[i].cross(tg)
        sides.append(sd.normalized() if sd.length > 1e-6 else tg.orthogonal())
    vs = mb.loft(pts, widths, thick, mat, ring=8, normals=sides)
    shade = rnd.uniform(0.0, 0.35)
    for v in vs:
        if v.is_valid:
            v[mb.t] = min(1.0, shade + 0.6 * v[mb.t])


def build_fairy(p, coll):
    objs = []
    # corpul (metaball): picioare lungi și subțiri, tălpi mici, trunchi zvelt, gât subțire, brațe fine depărtate
    E = []
    for sx in (-1, 1):
        E += chain(Vector((sx * 0.047, 0, 0.43)), Vector((sx * 0.04, -0.004, 0.235)), 0.047, 0.034, 6)   # coapsa
        E += chain(Vector((sx * 0.04, -0.004, 0.235)), Vector((sx * 0.04, 0, 0.06)), 0.034, 0.024, 6)   # gamba
        E.append(("E", Vector((sx * 0.042, -0.024, 0.026)), (0.027, 0.052, 0.021), None, False))      # laba piciorului
        E += chain(Vector((sx * 0.066, 0, 0.578)), Vector((sx * 0.19, -0.014, 0.432)), 0.022, 0.016, 8)  # brațul
        E.append(("E", Vector((sx * 0.212, -0.02, 0.41)), (0.024, 0.011, 0.031),
                  Quaternion(Vector((0, 1, 0)), sx * 0.75), False))                                   # palma
    E.append(("E", Vector((0, 0, 0.52)), (0.071, 0.052, 0.095), None, False))                       # trunchiul
    E.append(("E", Vector((0, 0, 0.45)), (0.074, 0.055, 0.05), None, False))                        # șoldurile
    E += chain(Vector((0, 0, 0.595)), Vector((0, 0, 0.665)), 0.027, 0.026, 4)                      # gâtul
    body = metaball_obj("Lumi_Body", E, p["skin"], 0.0085, coll)
    objs.append(body)

    global FACE_BVH
    HE = [("E", FACE_C, tuple(FACE_R), None, False),
          ("E", Vector((0, -0.035, 0.735)), (0.104, 0.082, 0.07), None, False),       # obrajii plini
          ("E", Vector((0, -0.04, 0.7)), (0.06, 0.06, 0.042), None, False)]           # bărbia moale
    head_skin = metaball_obj("Lumi_HeadSkin", HE, p["skin"], 0.0065, coll)
    objs.append(head_skin)
    FACE_BVH = bvh_of(head_skin)
    mb = T.Mesh()
    for sx in (-1, 1):                                             # urechi mici, ascuțite, ieșind printre șuvițe
        pts = [Vector((sx * (0.118 + 0.06 * t), 0.012 + 0.008 * t, 0.785 + 0.06 * t ** 1.3)) for t in (k / 7 for k in range(8))]
        w = [0.022 * (1 - k / 7) ** 0.9 + 0.0015 for k in range(8)]
        mb.loft(pts, w, 0.42, p["skin"], ring=12, normals=[Vector((0, 1, 0))] * 8)
        pin = [q + Vector((0, -0.004, 0)) for q in pts[1:-1]]
        mb.loft(pin, [x * 0.55 for x in w[1:-1]], 0.25, p["ear_in"], ring=10, normals=[Vector((0, 1, 0))] * len(pin))
    np_, nn = face_pt(0.0, 0.737, -0.002)                          # nasul-nasture
    mb.ellipsoid(np_, nn.to_track_quat("Z", "Y"), (0.0105, 0.0085, 0.008), p["skin"], segs=14, rings=8)
    cheeks = [face_pt(sx * 0.07, 0.734, 0.0)[0] for sx in (-1, 1)]
    add_blush(p["skin"], [c * U for c in cheeks], 0.042 * U)
    for sx in (-1, 1):                                             # ochii închiși + gene
        pts, nrm = [], []
        for k in range(11):
            t = k / 10
            q, n = face_pt(sx * (0.03 + 0.042 * t), 0.764 - 0.011 * math.sin(math.pi * t), 0.0022)
            pts.append(q); nrm.append(n)
        mb.loft(pts, [0.0042 + 0.0022 * math.sin(math.pi * k / 10) for k in range(11)], 0.5, p["line"], ring=8, normals=nrm)
        for t, ang in ((0.7, -0.35), (0.85, -0.15), (1.0, 0.1)):
            base = pts[min(10, int(round(t * 10)))]
            out = Vector((sx * math.cos(ang), 0, -math.sin(0.9 - ang * 0.5))).normalized()
            q2, n2 = face_pt(base.x + out.x * 0.013, base.z + out.z * 0.013, 0.0018)
            mb.loft([base, base.lerp(q2, 0.5), q2], [0.0028, 0.0021, 0.0009], 0.55, p["line"], ring=6, normals=[n2] * 3)
        bpts, bn = [], []                                          # sprâncene groase, arcuite (ca în referință)
        for k in range(9):
            t = k / 8
            q, n = face_pt(sx * (0.032 + 0.048 * t), 0.828 + 0.01 * math.sin(math.pi * t) - 0.006 * t, 0.003)
            bpts.append(q); bn.append(n)
        mb.loft(bpts, [0.0085 * math.sin(math.pi * (0.12 + 0.76 * k / 8)) + 0.0025 for k in range(9)], 0.55, p["brow"], ring=8, normals=bn)
    mpts, mn = [], []                                              # zâmbetul
    for k in range(9):
        t = k / 8
        q, n = face_pt(-0.019 + 0.038 * t, 0.712 - 0.007 * math.sin(math.pi * t) + 0.003 * (2 * t - 1) ** 4, 0.0022)
        mpts.append(q); mn.append(n)
    mb.loft(mpts, [0.0028 + 0.0012 * math.sin(math.pi * k / 8) for k in range(9)], 0.55, p["mouth"], ring=8, normals=mn)
    # rochia: corsaj mulat cu decolteu ondulat, bretele subțiri, fusta-clopot din petale mari
    mb.ellipsoid(Vector((0, 0, 0.525)), Quaternion(), (0.079, 0.059, 0.074), p["dress"], segs=28, rings=14)
    neck = []
    for k in range(41):
        a = k / 40 * math.tau
        rr = 1.0
        neck.append(Vector((math.cos(a) * 0.073 * rr, math.sin(a) * 0.055 * rr, 0.572 + 0.006 * math.cos(a * 4) ** 2)))
    mb.loft(neck, [0.006] * 41, 0.6, p["dress"], ring=8, loop=True)
    for sx in (-1, 1):
        st = [Vector((sx * 0.04, -0.05, 0.57)), Vector((sx * 0.05, -0.03, 0.6)), Vector((sx * 0.055, 0.0, 0.608)),
              Vector((sx * 0.05, 0.03, 0.6)), Vector((sx * 0.04, 0.05, 0.57))]
        mb.loft(T.smooth_pts(st), [0.0045] * 5, 0.5, p["dress"], ring=8)
    skirt(mb, p)
    head = mb.to_object("Lumi_Head", coll, subsurf=1)
    objs.append(head)
    # părul: un singur volum moale, ca la figurinele de vinil — bob rotund și pufos, bucle ondulate pe margine,
    # breton în valuri mari peste frunte; șuvițele se văd doar ca șanțuri fine în material (fără fire subțiri)
    rnd = random.Random(21)
    H = [("E", Vector((0, 0.022, 0.8)), (0.162, 0.154, 0.148), None, False)]
    for k in range(15):                                            # volumul lateral/spate (ondulat)
        ph = math.radians(-40 + 260 * k / 14)
        H.append(("B", Vector((math.cos(ph) * 0.142, math.sin(ph) * 0.136 + 0.02, 0.745 + 0.012 * math.sin(k * 2.1))),
                  0.066 + rnd.uniform(-0.004, 0.006), None, False))
    for k in range(17):                                            # marginea de jos: bucle mari, întoarse în afară
        ph = math.radians(-38 + 256 * k / 16)
        r = 0.165 + 0.012 * (k % 2)
        z = 0.668 + 0.018 * (k % 2) + rnd.uniform(-0.006, 0.006)
        H.append(("E", Vector((math.cos(ph) * r, math.sin(ph) * r * 0.95 + 0.02, z)), (0.042, 0.042, 0.036),
                  Quaternion(Vector((0, 0, 1)), ph), False))
    for x, y, z, rr in ((-0.08, 0.0, 0.895, 0.06), (0.076, 0.03, 0.9, 0.058), (0.0, 0.085, 0.89, 0.06),
                        (-0.02, -0.06, 0.905, 0.05)):            # creștet pufos, rotunjit
        H.append(("B", Vector((x, y, z)), rr, None, False))
    # bretonul: trei valuri mari, măturate dinspre cărare spre dreapta, + câte o buclă la tâmple
    for co, semi, rz in (((-0.072, -0.112, 0.872), (0.068, 0.034, 0.036), 0.35), ((0.004, -0.128, 0.888), (0.07, 0.034, 0.034), 0.2),
                         ((0.074, -0.114, 0.866), (0.06, 0.032, 0.034), -0.1)):
        H.append(("E", Vector(co), semi, Quaternion(Vector((0, 1, 0)), rz), False))
    for sx in (-1, 1):
        H.append(("E", Vector((sx * 0.128, -0.085, 0.79)), (0.034, 0.034, 0.066), None, False))
    H.append(("E", Vector((0, -0.2, 0.725)), (0.122, 0.1, 0.118), None, True))       # fața liberă
    hair = metaball_obj("Lumi_Hair", H, p["hair"], 0.0075, coll)
    objs.append(hair)
    # bucla de pe creștet + florea de corai (pe păr, sus în stânga feței)
    mb2 = T.Mesh()
    lock = [Vector((0.0, 0.03, 0.9)), Vector((0.0, 0.028, 0.95)), Vector((0.0, 0.01, 0.985)), Vector((0.0, -0.02, 1.0)),
            Vector((0.0, -0.046, 0.987)), Vector((0.0, -0.052, 0.962)), Vector((0.0, -0.04, 0.95))]
    mb2.loft(T.smooth_pts(lock, 1), [0.022, 0.02, 0.017, 0.014, 0.011, 0.008, 0.005], 0.85, p["hair"], ring=12)
    fq, fn = hair_pt(-124, 0.89, 0.05)
    flower(mb2, p, fq, (fn + Vector((0, -1.2, 0.25))).normalized(), 0.056)
    extra = mb2.to_object("Lumi_Extras", coll, subsurf=1)
    objs.append(extra)
    wl = wing(p, coll, -1)
    wr = wing(p, coll, 1)
    return objs, wl, wr


def skirt(mb, p, n_petals=8):
    """Fusta-clopot: suprafață de revoluție cu tivul în petale mari, rotunjite, și cute fine între ele, cu grosime."""
    bm = mb.bm
    cols, rows = n_petals * 14, 14
    z_w, r_w, r_h, zb, dep = 0.47, 0.08, 0.19, 0.305, 0.05
    grid = []
    for i in range(rows):
        v = i / (rows - 1)
        row = []
        for j in range(cols):
            th = j / cols * math.tau
            s = (th / math.tau * n_petals) % 1.0
            lobe = math.sqrt(max(0.0, 1.0 - (2 * s - 1) ** 2))
            z_hem = zb - dep * lobe
            r = r_w + (r_h - r_w) * v ** 1.15 + 0.01 * math.sin(math.pi * v)
            r *= 1.0 - 0.035 * (1.0 - lobe) * v
            r += 0.006 * lobe * v
            z = z_w + (z_hem - z_w) * v
            row.append(bm.verts.new((math.cos(th) * r, math.sin(th) * r, z)))
        grid.append(row)
    faces = []
    for i in range(rows - 1):
        for j in range(cols):
            j2 = (j + 1) % cols
            faces.append(bm.faces.new((grid[i][j], grid[i][j2], grid[i + 1][j2], grid[i + 1][j])))
    res = bmesh.ops.solidify(bm, geom=faces, thickness=0.01)
    allv = set(v for r in grid for v in r)
    for g in res["geom"]:
        if isinstance(g, bmesh.types.BMVert):
            allv.add(g)
    shell = set()
    for v in allv:
        shell.update(v.link_faces)
    bmesh.ops.recalc_face_normals(bm, faces=list(shell))
    mb.finish(list(allv), p["dress"], t=0.0)


def flower(mb, p, pos, normal, size):
    up = normal.normalized()
    t1 = up.orthogonal().normalized()
    t2 = up.cross(t1).normalized()
    for k in range(5):
        a = 0.3 + k / 5 * math.tau
        d = t1 * math.cos(a) + t2 * math.sin(a)
        x = d; z = up; y = z.cross(x).normalized()
        q = Matrix((x, y, z)).transposed().to_quaternion() @ Quaternion((0, 1, 0), -0.2)
        mb.ellipsoid(pos + d * size * 0.62 + up * 0.002, q, (size * 0.62, size * 0.52, size * 0.16), p["flower"], segs=14, rings=7)
    mb.ellipsoid(pos + up * 0.007, up.to_track_quat("Z", "Y"), (size * 0.28, size * 0.28, size * 0.2), p["flower_c"], segs=12, rings=6)


def wing(p, coll, sx):
    """Aripă de fluture (sus mare + jos mică), translucidă, cu margine și nervuri; originea = rădăcina aripii."""
    root = Vector((sx * 0.03, 0.055, 0.53))
    u = Vector((sx * 1.0, 0.3, 0.0)).normalized()                # spre lateral și puțin în spate
    v = Vector((0.0, 0.18, 1.0)).normalized()                    # în sus
    n = u.cross(v).normalized()
    mb = T.Mesh()
    lobes = ((math.radians(4), math.radians(96), 0.46, 0.5), (math.radians(-78), math.radians(-2), 0.3, 0.55))
    for a0, a1, rmax, pw in lobes:
        K, R = 26, 6
        outline = []
        for k in range(K + 1):
            a = a0 + (a1 - a0) * k / K
            rho = rmax * max(0.0, math.sin(math.pi * k / K)) ** pw + 0.004
            outline.append((math.cos(a) * rho, math.sin(a) * rho))
        rings = []
        for rr in range(1, R + 1):
            f = rr / R
            row = []
            for (cu, cv) in outline:
                cup = 0.018 * f * f
                row.append(mb.bm.verts.new(u * cu * f + v * cv * f + n * cup))
            rings.append(row)
        c = mb.bm.verts.new((0, 0, 0))
        allv = [c] + [x for r in rings for x in r]
        for k in range(K):
            mb.bm.faces.new((c, rings[0][k], rings[0][k + 1]))
        for rr in range(R - 1):
            for k in range(K):
                mb.bm.faces.new((rings[rr][k], rings[rr][k + 1], rings[rr + 1][k + 1], rings[rr + 1][k]))
        mb.finish(allv, p["wing"], t=lambda vv, rm=rmax: min(1.0, vv.co.length / rm))
        edge = [Vector(x.co) for x in rings[-1]]
        mb.loft(edge, [0.006] * len(edge), 0.6, p["wing_rim"], ring=8, normals=[n] * len(edge))
        for k in range(3, K - 2, 4):                               # nervuri radiale, ușor curbate
            tip = Vector(rings[-1][k].co) * 0.93
            vp = [tip * (s / 6) + n * 0.0015 for s in range(1, 7)]
            mb.loft(vp, [0.0028 * (1 - s / 9) for s in range(1, 7)], 0.6, p["vein"], ring=6, normals=[n] * 6)
    ob = mb.to_object("Lumi_Wing_" + ("L" if sx < 0 else "R"), coll, subsurf=1)
    ob.location = root
    return ob

# ============================================================================ norul, inelul, stelele


def build_cloud(p, coll):
    E = [("E", Vector((0, 0, -0.2)), (0.56, 0.4, 0.17), None, False)]
    rnd = random.Random(3)
    for k in range(10):
        a = k / 10 * math.tau + 0.2
        E.append(("B", Vector((math.cos(a) * 0.5, math.sin(a) * 0.34, -0.2 + rnd.uniform(-0.02, 0.04))), 0.2 + rnd.uniform(-0.02, 0.03), None, False))
    for x, y, z, r in ((-0.26, 0.02, -0.07, 0.21), (0.24, -0.02, -0.08, 0.2), (0.0, 0.08, -0.04, 0.22), (0.0, -0.12, -0.1, 0.2),
                       (-0.1, -0.05, -0.03, 0.18), (0.12, 0.1, -0.05, 0.17)):
        E.append(("B", Vector((x, y, z)), r, None, False))
    E.append(("E", Vector((0, 0, -0.43)), (0.5, 0.33, 0.07), None, True))     # baza mai plată
    cloud = metaball_obj("Lumi_Cloud", E, p["cloud"], 0.02, coll)
    # Lumi stă pe nor: vârful norului (la centru) e la z = 0
    bvh = bvh_of(cloud)
    hit = bvh.ray_cast(Vector((0, 0, 1)), Vector((0, 0, -1)))
    top = hit[0].z if hit[0] is not None else 0.0
    cloud.data.transform(Matrix.Translation((0, 0, -top)))
    return cloud


def star_mesh(name, p, coll, R=0.062, r=0.03, thick=0.032):
    """Stea pufoasă cu cinci colțuri rotunjite (pernuță), pentru inel."""
    bm = bmesh.new()
    outline = []
    for k in range(10):
        a = math.radians(90 + 36 * k)
        rad = R if k % 2 == 0 else r
        outline.append(bm.verts.new((math.cos(a) * rad, 0.0, math.sin(a) * rad)))
    front = bm.verts.new((0, -thick * 0.5, 0))
    back = bm.verts.new((0, thick * 0.5, 0))
    for k in range(10):
        j = (k + 1) % 10
        bm.faces.new((front, outline[j], outline[k]))
        bm.faces.new((back, outline[k], outline[j]))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.materials.append(p["star"])
    for pl in me.polygons:
        pl.use_smooth = True
    ob = bpy.data.objects.new(name, me); coll.objects.link(ob)
    s = ob.modifiers.new("Subdivision", "SUBSURF"); s.levels = 2; s.render_levels = 2
    return ob


def build_orbit(p, coll, n_stars=9):
    orbit = bpy.data.objects.new("Lumi_StarOrbit", None)
    coll.objects.link(orbit)
    orbit.location = (0, 0, -0.2)
    orbit.rotation_euler = (math.radians(9), math.radians(-4), 0)
    mb = T.Mesh()
    R = 0.88
    pts = [Vector((math.cos(a) * R, math.sin(a) * R, 0)) for a in (k / 96 * math.tau for k in range(96))]
    mb.loft(pts, [0.022] * 96, 1.0, p["ring"], ring=12, loop=True, normals=[Vector((0, 0, 1))] * 96)
    ring = mb.to_object("Lumi_OrbitalRing", coll, subsurf=0)
    ring.parent = orbit
    stars = []
    rnd = random.Random(8)
    for k in range(n_stars):
        a = k / n_stars * math.tau + rnd.uniform(-0.12, 0.12)
        st = star_mesh("Star_%02d" % (k + 1), p, coll, R=0.1 + rnd.uniform(-0.01, 0.015), r=0.05, thick=0.05)
        st.parent = orbit
        st.location = (math.cos(a) * R, math.sin(a) * R, 0.0)
        st.rotation_euler = (math.radians(-9), 0, a + math.pi / 2 + rnd.uniform(-0.3, 0.3))
        stars.append(st)
    return orbit, ring, stars

# ============================================================================ asamblare la scară reală


def to_meters(objs):
    """Modelăm în unități „Lumi = 1”; trecem totul în metri (scara reală), aplicată în mesh."""
    S = Matrix.Scale(U, 4)
    for o in objs:
        if o.type == "MESH":
            o.data.transform(S)
        o.location = o.location * U


def merge(objs, name, coll):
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


def build_all():
    p = palette()
    cf = bpy.data.collections.new("Lumi_Fairy_Set")
    cc = bpy.data.collections.new("Lumi_Cloud_Set")
    parts, wl, wr = build_fairy(p, cf)
    cloud = build_cloud(p, cc)
    orbit, ring, stars = build_orbit(p, cc)
    to_meters(parts + [wl, wr, cloud, orbit, ring] + stars)
    bpy.context.view_layer.update()
    fairy = merge(parts, "Lumi_Fairy", cf)
    return {"fairy": fairy, "wing_l": wl, "wing_r": wr, "cloud": cloud, "orbit": orbit, "ring": ring, "stars": stars,
            "coll_fairy": cf, "coll_cloud": cc}

# ============================================================================ planșa


def build_sheet(A, out_path, samples, width):
    scene = bpy.context.scene
    sheet = bpy.data.collections.new("Sheet")
    scene.collection.children.link(sheet)
    tilt = 4.0
    rot_x = 90.0 - tilt
    font = None
    for fp in ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/georgia.ttf"):
        if os.path.exists(fp):
            font = bpy.data.fonts.load(fp)
            break
    ink = T.mat_emit("Ink", (0.38, 0.37, 0.37))
    shadows = []

    def label(text, x, z, size=0.011):
        T.make_text(sheet, text, (x, -0.3, z), size, font, ink, rot_x)

    cf, cc = A["coll_fairy"], A["coll_cloud"]
    sc = 2.3                                                     # Lumi singură, mărită pe planșă
    for name, rot, x in (("FRONT", 0, -0.2), ("SIDE", 90, 0.0), ("BACK", 180, 0.2)):
        em = T.instance(sheet, cf, "L" + name, (x, 0, 0.09), (0, 0, rot))
        em.scale = (sc, sc, sc)
        T.ground_shadow(shadows, (x, 0, 0.09), (0.035, 0, 0), (0, 0.02, 0), 0.3)
        label(name, x, 0.072)
    # Lumi pe norul ei, cu inelul de stele (3/4)
    z2 = -0.15
    sc2 = 1.35
    for coll in (cf, cc):
        em = T.instance(sheet, coll, "On" + coll.name, (0, 0, z2), (8, 0, -24))
        em.scale = (sc2, sc2, sc2)
    T.ground_shadow(shadows, (0, 0, z2 - 0.06), (0.11, 0, 0), (0, 0.05, 0), 0.22)
    label("ON HER CLOUD", 0, z2 - 0.105)
    cam = bpy.data.objects.new("SheetCam", bpy.data.cameras.new("SheetCam"))
    sheet.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 0.62
    center = Vector((0.0, 0.0, 0.03))
    d = Vector((0, math.cos(math.radians(tilt)), -math.sin(math.radians(tilt))))
    cam.location = center - d * 3.0
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_end = 10
    scene.camera = cam
    for name, loc, energy, size, color in (("Key", (-1.2, -1.6, 1.8), 95, 1.8, (1.0, 0.97, 0.94)),
                                          ("Fill", (1.5, -1.3, 0.9), 45, 2.2, (0.94, 0.96, 1.0)),
                                          ("Top", (0.0, 0.2, 2.2), 45, 2.5, (1.0, 1.0, 1.0)),
                                          ("Rim", (0.6, 1.8, 1.2), 60, 1.5, (1.0, 0.95, 0.95))):
        ld = bpy.data.lights.new(name, "AREA"); ld.energy = energy; ld.size = size; ld.color = color
        lo = bpy.data.objects.new(name, ld); sheet.objects.link(lo); lo.location = loc
        lo.rotation_euler = (Vector((0, 0, 0.05)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    if not getattr(world, "node_tree", None):
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (*T.srgb_to_lin(T.BG_SRGB), 1.0)
    bg.inputs["Strength"].default_value = 0.6
    scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.samples = samples
    try:
        scene.cycles.use_denoising = True
    except Exception:
        pass
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"; scene.view_settings.look = "None"; scene.view_settings.exposure = -0.15
    scene.render.resolution_x = width; scene.render.resolution_y = int(width * 1.05); scene.render.resolution_percentage = 100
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

# ============================================================================ coacere PBR + export


BUDGET = {"Lumi_Fairy": 62000, "Lumi_Wing_L": 2500, "Lumi_Wing_R": 2500, "Lumi_Cloud": 9000}
TEX = {"Lumi_Fairy": 2048, "Lumi_Wing_L": 512, "Lumi_Wing_R": 512, "Lumi_Cloud": 1024}


def bake_object(high, size, models_dir, key):
    """Copie ușoară (decimată) cu UV + texturi coapte (culoare, normal, mască URP metalic/netezime)."""
    import numpy as np
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.samples = 8
    bk = scene.render.bake
    bk.use_pass_direct = False; bk.use_pass_indirect = False; bk.use_pass_color = True; bk.margin = 8
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(high.evaluated_get(dg))
    low = bpy.data.objects.new(high.name + "_game", me)
    scene.collection.objects.link(low)
    low.matrix_world = high.matrix_world.copy()
    n = sum(len(pl.vertices) - 2 for pl in me.polygons)
    budget = BUDGET.get(high.name, 4000)
    same = n <= budget
    if not same:
        mod = low.modifiers.new("Decimate", "DECIMATE"); mod.ratio = budget / n; mod.use_collapse_triangulate = True
        dg = bpy.context.evaluated_depsgraph_get()
        new_me = bpy.data.meshes.new_from_object(low.evaluated_get(dg))
        low.modifiers.remove(mod)
        low.data = new_me
    for pl in low.data.polygons:
        pl.use_smooth = True
    T._unwrap(low)
    for attr in ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_shadow", "visible_volume_scatter"):
        setattr(low, attr, False)
    imgs = {}
    for kind, cs in (("basecolor", "sRGB"), ("roughness", "Non-Color"), ("normal", "Non-Color")):
        im = bpy.data.images.new(key + "_" + kind, size, size, alpha=False)
        im.colorspace_settings.name = cs
        imgs[kind] = im
    mat = bpy.data.materials.new("M_" + high.name)
    if not getattr(mat, "node_tree", None):
        mat.use_nodes = True
    nt = mat.node_tree
    b = nt.nodes.get("Principled BSDF")
    tn = {}
    for kind, im in imgs.items():
        x = nt.nodes.new("ShaderNodeTexImage"); x.image = im; tn[kind] = x
    nt.links.new(tn["basecolor"].outputs["Color"], b.inputs["Base Color"])
    nt.links.new(tn["roughness"].outputs["Color"], b.inputs["Roughness"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tn["normal"].outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    if "Wing" in high.name:
        b.inputs["Alpha"].default_value = 0.55
    low.data.materials.clear(); low.data.materials.append(mat)
    saved = []
    for slot in high.material_slots:
        m = slot.material
        if not (m and m.node_tree):
            continue
        pb = m.node_tree.nodes.get("Principled BSDF")
        for nd in m.node_tree.nodes:
            if nd.type == "AMBIENT_OCCLUSION":
                nd.only_local = True
                # pe piesele subțiri, stratificate (fusta peste corsaj, aripi) AO-ul „vede” interiorul → pete; doar norul îl păstrează
                nd.inputs["Distance"].default_value = min(nd.inputs["Distance"].default_value, 0.003) if high.name == "Lumi_Cloud" else 1e-6
        if pb is not None:
            saved.append((pb, pb.inputs["Coat Weight"].default_value, pb.inputs["Subsurface Weight"].default_value,
                          pb.inputs["Alpha"].default_value))
            pb.inputs["Coat Weight"].default_value = 0.0
            pb.inputs["Subsurface Weight"].default_value = 0.0
            pb.inputs["Alpha"].default_value = 1.0
    cage, ray = (0.0002, 0.0005) if same else (0.0008, 0.002)

    def bake(kind_img, kind, pf=None):
        x = tn[kind_img]
        nt.nodes.active = x
        T._select_only([high, low], low)
        kw = dict(type=kind, use_selected_to_active=True, cage_extrusion=cage, max_ray_distance=ray, margin=8)
        if pf:
            kw["pass_filter"] = pf
        bpy.ops.object.bake(**kw)
    bake("basecolor", "DIFFUSE", {"COLOR"})
    bake("roughness", "ROUGHNESS")
    want_normal = high.name == "Lumi_Cloud"     # fusta / aripile sunt coji subțiri: harta de normale iese pătată
    if want_normal:
        bake("normal", "NORMAL")
    for pb, coat, sss, alpha in saved:
        pb.inputs["Coat Weight"].default_value = coat
        pb.inputs["Subsurface Weight"].default_value = sss
        pb.inputs["Alpha"].default_value = alpha
    os.makedirs(models_dir, exist_ok=True)
    base = key + "_" + high.name
    for kind in (("basecolor", "normal") if want_normal else ("basecolor",)):
        im = imgs[kind]; im.filepath_raw = os.path.join(models_dir, base + "_" + kind + ".png"); im.file_format = "PNG"; im.save()
    if not want_normal:
        stale = os.path.join(models_dir, base + "_normal.png")
        for pth in (stale, stale + ".meta"):
            if os.path.exists(pth):
                os.remove(pth)
        nt.nodes.remove(tn["normal"]); nt.nodes.remove(nm)
    px = np.array(imgs["roughness"].pixels[:], dtype=np.float32).reshape(-1, 4)
    mask = np.zeros_like(px); mask[:, 3] = 1.0 - px[:, 0]
    mimg = bpy.data.images.new(base + "_mask", size, size, alpha=True)
    mimg.colorspace_settings.name = "Non-Color"
    mimg.pixels = mask.ravel().tolist()
    mimg.filepath_raw = os.path.join(models_dir, base + "_mask.png"); mimg.file_format = "PNG"; mimg.save()
    print("[MindThePaws]", high.name, "triunghiuri:", n, "→", sum(len(pl.vertices) - 2 for pl in low.data.polygons))
    return low


def export_all(A, models_dir, glb_dir):
    scene = bpy.context.scene
    for c in (A["coll_fairy"], A["coll_cloud"]):
        if c.name not in scene.collection.children:
            scene.collection.children.link(c)
    bpy.context.view_layer.update()
    lows = {}
    for k in ("fairy", "wing_l", "wing_r", "cloud"):
        high = A[k]
        lows[k] = bake_object(high, TEX.get(high.name, 1024), models_dir, "fairy_lumi")
    # ierarhia finală: obiectele „de joc” iau numele cerute; originalele devin *_high (ascunse)
    root = bpy.data.objects.new("Lumi", None)
    scene.collection.objects.link(root)
    for k, low in lows.items():
        high = A[k]
        nm = high.name
        high.name = nm + "_high"
        high.hide_set(True); high.hide_render = True
        low.name = nm
        mw = low.matrix_world.copy()
        if k.startswith("wing"):
            # pivotul aripii la rădăcină (unde stă obiectul original)
            pass
        low.parent = root
        low.matrix_world = mw
    orbit = A["orbit"]
    orbit.parent = root
    # exportul FBX strică rotațiile copiilor unui gol rotit → în FBX nimic nu e rotit: orientarea stelelor intră în
    # geometrie, iar inelul stă orizontal; înclinarea (9°) o pune jocul (LumiRig) când rotește stelele pe orbită
    for st in A["stars"]:
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(st.evaluated_get(dg))       # subdiviziunea aplicată
        me.transform(st.rotation_euler.to_matrix().to_4x4())
        st.modifiers.clear()
        st.data = me
        st.rotation_euler = (0, 0, 0)
    orbit.rotation_euler = (0, 0, 0)
    bpy.context.view_layer.update()
    # ierarhie plată (golurile imbricate se exportă greșit în FBX): inelul și stelele direct sub „Lumi";
    # jocul își face singur pivotul orbitei (Lumi_StarOrbit) în centrul inelului
    for ob in [A["ring"]] + A["stars"]:
        mw = ob.matrix_world.copy()
        ob.parent = root
        ob.matrix_world = mw
    bpy.data.objects.remove(orbit, do_unlink=True)
    bpy.context.view_layer.update()
    # pivotul întregului ansamblu: baza norului (cel mai de jos punct), centrat
    bpy.context.view_layer.update()
    sel = [root, A["ring"]] + A["stars"] + list(lows.values())
    T._select_only(sel, root)
    path = os.path.join(models_dir, "fairy_lumi.fbx")
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"EMPTY", "MESH"},
                             apply_unit_scale=True, apply_scale_options="FBX_SCALE_ALL",
                             axis_forward="-Z", axis_up="Y", bake_space_transform=True,
                             use_mesh_modifiers=True, mesh_smooth_type="FACE", bake_anim=False,
                             path_mode="STRIP", embed_textures=False)
    print("[MindThePaws] exportat:", path)
    if glb_dir:
        os.makedirs(glb_dir, exist_ok=True)
        T._select_only([lows["fairy"], lows["wing_l"], lows["wing_r"]], lows["fairy"])
        bpy.ops.export_scene.gltf(filepath=os.path.join(glb_dir, "Lumi_Fairy.glb"), export_format="GLB", use_selection=True)
        T._select_only([lows["cloud"], A["ring"]] + A["stars"], lows["cloud"])
        bpy.ops.export_scene.gltf(filepath=os.path.join(glb_dir, "Lumi_Cloud_Stars.glb"), export_format="GLB", use_selection=True)
        T._select_only(sel, root)
        bpy.ops.export_scene.gltf(filepath=os.path.join(glb_dir, "Lumi_OnCloud.glb"), export_format="GLB", use_selection=True)
        print("[MindThePaws] glb:", glb_dir)


def main():
    o = parse_args()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    A = build_all()
    if o["sheet"]:
        os.makedirs(os.path.dirname(o["sheet"]), exist_ok=True)
        build_sheet(A, o["sheet"], o["samples"], o["width"])
    elif not o["export"]:
        for c in (A["coll_fairy"], A["coll_cloud"]):
            bpy.context.scene.collection.children.link(c)
    if o["export"]:
        export_all(A, o["export"], o["glb"])
    if o["save"]:
        bpy.ops.wm.save_as_mainfile(filepath=o["save"])
    print("[MindThePaws] gata: Lumi")


if __name__ == "__main__":
    main()
