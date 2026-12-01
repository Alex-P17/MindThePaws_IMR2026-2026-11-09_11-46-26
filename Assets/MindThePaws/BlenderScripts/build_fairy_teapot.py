"""
Mind the Paws — ceainicul-căsuță al zânei Lumi (fairy-house teapot) + planșa de referință (turnaround).

Construiește procedural un ceainic de ceramică crem-fildeș, ușor „îmbătrânit” (pistrui, margini mai închise):
  * corp bombat, gol pe dinăuntru (aici locuiește Lumi), buză cu un prag interior pe care se așază capacul;
  * ușiță de lemn arcuită în față, cu o inimioară decupată, ramă, clanță și prag;
  * fereastră rotundă cu ochiuri în spate;
  * vițe verzi cu frunzulițe, flori roz, ciupercuțe la bază, toartă curbată și cioc;
  * capac-floare roz DETAȘABIL (petale pe două rânduri, sepale și o mlădiță răsucită în vârf),
    cu flanșă de așezare și dedesubt gol.

Planșa (`--sheet`): fundal neutru #C8C6C4, lumină moale de studio, umbre de contact, etichete sub fiecare vedere:
  Front View - Lid On · Back View · Exploded View - Detachable Lid · Lid (Top & Underside) · Perspective View - Lid Off

Rulare:
  blender --background --factory-startup --python build_fairy_teapot.py -- --sheet "C:/.../fairy_teapot_turnaround.png"
  opțional: --samples 64  --width 1500  --save "C:/.../fairy_teapot.blend"
            --export "C:/.../Assets/Resources/MindThePaws/Models/kettle.fbx"   (modelul pentru joc, capacul = obiectul „Lid”;
                     rulează-l separat de --sheet: la export petalele și ușa primesc grosime, iar mesh-ul e decimat pentru Quest)
  Fără argumente (din Blender: Scripting → Run Script) doar construiește ceainicul în scenă.
"""

import bpy
import bmesh
import math
import os
import random
import sys
from mathutils import Matrix, Vector, Euler, Quaternion

BG_SRGB = (0xC8 / 255.0, 0xC6 / 255.0, 0xC4 / 255.0)       # #C8C6C4
GAME_SHEET_THICKNESS = 0.0      # la exportul pentru joc: petalele / ușa primesc grosime (Unity ascunde fața din spate)
GAME_TRIS = {"FairyTeapot_Body": 30000, "Lid": 30000}          # buget de triunghiuri pe Quest

# ============================================================================ argumente

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    o = {"sheet": None, "samples": 64, "width": 1500, "save": None, "export": None}
    i = 0
    while i < len(argv):
        k = argv[i]
        if k in ("--sheet", "--save", "--export") and i + 1 < len(argv):
            o[k[2:]] = argv[i + 1]; i += 1
        elif k in ("--samples", "--width") and i + 1 < len(argv):
            o[k[2:]] = int(argv[i + 1]); i += 1
        i += 1
    return o


def srgb_to_lin(c):
    return tuple((x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)

# ============================================================================ materiale

_mats = {}


def _principled(m):
    if not getattr(m, "node_tree", None):
        m.use_nodes = True
    return m.node_tree, m.node_tree.nodes.get("Principled BSDF")


def mat_simple(name, srgb, rough=0.5, coat=0.0):
    if name in _mats:
        return _mats[name]
    m = bpy.data.materials.new("FT_" + name)
    lin = srgb_to_lin(srgb)
    m.diffuse_color = (*lin, 1.0)
    nt, b = _principled(m)
    b.inputs["Base Color"].default_value = (*lin, 1.0)
    b.inputs["Roughness"].default_value = rough
    if coat > 0 and "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = coat
    _mats[name] = m
    return m


def mat_ceramic():
    """Ceramică bej-fildeș mată-satinată, „veche”: pistrui maronii, pete calde și murdărie în adâncituri (AO)."""
    if "ceramic" in _mats:
        return _mats["ceramic"]
    base = srgb_to_lin((0.88, 0.81, 0.7))
    m = bpy.data.materials.new("FT_Ceramic")
    m.diffuse_color = (*base, 1.0)
    nt, b = _principled(m)
    b.inputs["Base Color"].default_value = (*base, 1.0)
    b.inputs["Roughness"].default_value = 0.5
    if "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = 0.08
    n = nt.nodes
    L = nt.links
    # pistrui fini
    noise = n.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 170.0; noise.inputs["Detail"].default_value = 1.0
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.62; ramp.color_ramp.elements[0].color = (1, 1, 1, 1)
    ramp.color_ramp.elements[1].position = 0.7; ramp.color_ramp.elements[1].color = (*srgb_to_lin((0.62, 0.48, 0.38)), 1)
    L.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    # pete calde, neuniforme (glazură îmbătrânită)
    blot = n.new("ShaderNodeTexNoise"); blot.inputs["Scale"].default_value = 14.0; blot.inputs["Detail"].default_value = 5.0
    blotr = n.new("ShaderNodeValToRGB")
    blotr.color_ramp.elements[0].position = 0.3; blotr.color_ramp.elements[0].color = (*srgb_to_lin((0.86, 0.76, 0.66)), 1)
    blotr.color_ramp.elements[1].position = 0.7; blotr.color_ramp.elements[1].color = (*base, 1)
    L.new(blot.outputs["Fac"], blotr.inputs["Fac"])
    # murdărie în adâncituri
    ao = n.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 0.014; ao.samples = 8
    aor = n.new("ShaderNodeValToRGB")
    aor.color_ramp.elements[0].position = 0.3; aor.color_ramp.elements[0].color = (*srgb_to_lin((0.55, 0.43, 0.35)), 1)
    aor.color_ramp.elements[1].position = 0.95; aor.color_ramp.elements[1].color = (1, 1, 1, 1)
    L.new(ao.outputs["AO"], aor.inputs["Fac"])
    mix1 = n.new("ShaderNodeMix"); mix1.data_type = "RGBA"; mix1.blend_type = "MULTIPLY"; mix1.inputs["Factor"].default_value = 1.0
    L.new(blotr.outputs["Color"], mix1.inputs[6]); L.new(ramp.outputs["Color"], mix1.inputs[7])
    mix2 = n.new("ShaderNodeMix"); mix2.data_type = "RGBA"; mix2.blend_type = "MULTIPLY"; mix2.inputs["Factor"].default_value = 1.0
    L.new(mix1.outputs[2], mix2.inputs[6]); L.new(aor.outputs["Color"], mix2.inputs[7])
    L.new(mix2.outputs[2], b.inputs["Base Color"])
    bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.05; bump.inputs["Distance"].default_value = 0.0004
    L.new(blot.outputs["Fac"], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], b.inputs["Normal"])
    _mats["ceramic"] = m
    return m


def mat_gradient(name, srgb_a, srgb_b, attr="ft_t", rough=0.5):
    """Culoare în gradient după un atribut 0..1 pe vertecși (ex. de la baza petalei spre vârf)."""
    if name in _mats:
        return _mats[name]
    a = srgb_to_lin(srgb_a); bcol = srgb_to_lin(srgb_b)
    m = bpy.data.materials.new("FT_" + name)
    m.diffuse_color = (*a, 1.0)
    nt, b = _principled(m)
    mid = tuple(a[i] + (bcol[i] - a[i]) * 0.45 for i in range(3))
    m.diffuse_color = (*mid, 1.0)
    b.inputs["Base Color"].default_value = (*mid, 1.0)
    b.inputs["Roughness"].default_value = rough
    at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = attr
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*a, 1)
    ramp.color_ramp.elements[1].color = (*bcol, 1)
    nt.links.new(at.outputs["Fac"], ramp.inputs["Fac"])
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 0.004
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs["Factor"].default_value = 0.0
    nt.links.new(ramp.outputs["Color"], mix.inputs[6]); nt.links.new(ao.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    _mats[name] = m
    return m


def mat_emit(name, srgb, strength=1.0):
    if name in _mats:
        return _mats[name]
    m = bpy.data.materials.new("FT_" + name)
    lin = srgb_to_lin(srgb)
    m.diffuse_color = (*lin, 1.0)
    nt = m.node_tree if getattr(m, "node_tree", None) else None
    if nt is None:
        m.use_nodes = True
        nt = m.node_tree
    for nd in list(nt.nodes):
        nt.nodes.remove(nd)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*lin, 1.0)
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    _mats[name] = m
    return m


def mat_wood():
    """Lemn roz-prăfuit cu fibră verticală (zgomot întins pe Z)."""
    if "wood" in _mats:
        return _mats["wood"]
    a, b2 = srgb_to_lin((0.8, 0.55, 0.52)), srgb_to_lin((0.64, 0.41, 0.4))
    m = bpy.data.materials.new("FT_DoorWood")
    m.diffuse_color = (*a, 1.0)
    nt, b = _principled(m)
    b.inputs["Base Color"].default_value = (*a, 1.0)
    b.inputs["Roughness"].default_value = 0.68
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (260.0, 260.0, 18.0)
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Detail"].default_value = 6.0
    rp = nt.nodes.new("ShaderNodeValToRGB")
    rp.color_ramp.elements[0].position = 0.35; rp.color_ramp.elements[0].color = (*b2, 1)
    rp.color_ramp.elements[1].position = 0.7; rp.color_ramp.elements[1].color = (*a, 1)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"]); nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], rp.inputs["Fac"]); nt.links.new(rp.outputs["Color"], b.inputs["Base Color"])
    _mats["wood"] = m
    return m


def palette():
    """Paleta din referință: crem-bej îmbătrânit, roz-trandafiriu prăfuit, verde salvie-oliv, lemn roz-prăfuit."""
    return {
        "ceramic": mat_ceramic(),
        "petal": mat_gradient("Petal", (0.87, 0.69, 0.69), (0.74, 0.5, 0.53), rough=0.55),
        "vein": mat_simple("PetalVein", (0.74, 0.44, 0.48), 0.6),
        "vine": mat_simple("Vine", (0.47, 0.51, 0.31), 0.6),
        "leaf": mat_gradient("Leaf", (0.6, 0.65, 0.42), (0.44, 0.51, 0.31), rough=0.6),
        "wood": mat_wood(),
        "wood_dark": mat_simple("DoorGroove", (0.6, 0.38, 0.38), 0.65),
        "frame_wood": mat_simple("FrameWood", (0.67, 0.5, 0.4), 0.6),
        "dark": mat_simple("CutOut", (0.34, 0.2, 0.2), 0.75),
        "glass": mat_simple("WindowGlass", (0.36, 0.38, 0.42), 0.2, coat=0.6),
        "gold": mat_simple("Knob", (0.76, 0.6, 0.42), 0.4),
        "blossom": mat_gradient("Blossom", (0.9, 0.7, 0.72), (0.77, 0.48, 0.54), rough=0.55),
        "center": mat_simple("BlossomCenter", (0.86, 0.72, 0.46), 0.6),
        "mush_cap": mat_simple("MushroomCap", (0.84, 0.56, 0.56), 0.6),
        "mush_stem": mat_simple("MushroomStem", (0.9, 0.83, 0.72), 0.6),
    }


# ============================================================================ geometrie

class Mesh:
    """Construiește un mesh din piese; atributul de vertex „ft_t” (0..1) alimentează gradienții."""

    def __init__(self):
        self.bm = bmesh.new()
        self.t = self.bm.verts.layers.float.new("ft_t")
        self.mats = []

    def _mi(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def finish(self, verts, m, t=None, smooth=True):
        mi = self._mi(m)
        faces = set()
        for v in verts:
            if not v.is_valid:
                continue
            if t is not None:
                v[self.t] = t(v) if callable(t) else t
            faces.update(v.link_faces)
        for f in faces:
            f.material_index = mi
            f.smooth = smooth
        return verts

    def lathe(self, profile, m, steps=64):
        """Rotește un profil (r, z) în jurul axei Z → suprafață de revoluție (corp, capac)."""
        vs = [self.bm.verts.new((r, 0.0, z)) for r, z in profile]
        es = [self.bm.edges.new((vs[i], vs[i + 1])) for i in range(len(vs) - 1)]
        res = bmesh.ops.spin(self.bm, geom=vs + es, cent=(0, 0, 0), axis=(0, 0, 1), angle=math.tau, steps=steps, use_merge=True)
        allv = set(vs)
        for g in res["geom_last"] + res.get("geom", []):
            if isinstance(g, bmesh.types.BMVert):
                allv.add(g)
        allv = set(v for v in self.bm.verts)    # (lathe e primul lucru în mesh-ul lui)
        bmesh.ops.remove_doubles(self.bm, verts=list(allv), dist=1e-6)
        return self.finish([v for v in self.bm.verts if v.is_valid], m)

    def loft(self, pts, widths, ratio, m, ring=12, normals=None, front=Vector((0, -1, 0)), t_along=True, caps=True, loop=False):
        n = len(pts)
        rings = []
        for i, p in enumerate(pts):
            if loop:
                tan = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized()
            else:
                tan = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
            if normals is not None:
                side = Vector(normals[i])
                side = (side - tan * side.dot(tan))
                side = side.normalized() if side.length > 1e-6 else tan.orthogonal().normalized()
            else:
                side = tan.cross(front)
                side = side.normalized() if side.length > 1e-6 else tan.orthogonal().normalized()
            fwd = side.cross(tan).normalized()
            row = []
            for k in range(ring):
                a = k / ring * math.tau
                v = self.bm.verts.new(p + side * math.cos(a) * widths[i] + fwd * math.sin(a) * widths[i] * ratio)
                v[self.t] = i / max(1, n - 1) if t_along else 0.0
                row.append(v)
            rings.append(row)
        verts = [v for r in rings for v in r]
        spans = n if loop else n - 1
        for i in range(spans):
            r0, r1 = rings[i], rings[(i + 1) % n]
            for k in range(ring):
                k2 = (k + 1) % ring
                self.bm.faces.new((r0[k], r0[k2], r1[k2], r1[k]))
        if caps and not loop:
            tip = self.bm.verts.new(pts[-1] + (pts[-1] - pts[-2]).normalized() * widths[-1] * 0.6)
            tip[self.t] = 1.0
            base = self.bm.verts.new(pts[0] - (pts[1] - pts[0]).normalized() * widths[0] * 0.3)
            base[self.t] = 0.0
            for k in range(ring):
                k2 = (k + 1) % ring
                self.bm.faces.new((rings[-1][k], rings[-1][k2], tip))
                self.bm.faces.new((rings[0][k2], rings[0][k], base))
            verts += [tip, base]
        return self.finish(verts, m)

    def ellipsoid(self, center, quat, radii, m, segs=14, rings=8, t=None):
        mtx = Matrix.Translation(center) @ quat.to_matrix().to_4x4() @ Matrix.Diagonal((radii[0], radii[1], radii[2], 1))
        r = bmesh.ops.create_uvsphere(self.bm, u_segments=segs, v_segments=rings, radius=1.0, matrix=mtx)
        return self.finish(r["verts"], m, t=t if t is not None else (lambda v: 0.0))

    def sheet(self, grid, thickness, m, t=None):
        rows = [[self.bm.verts.new(p) for p in row] for row in grid]
        faces = []
        for i in range(len(rows) - 1):
            for j in range(len(rows[i]) - 1):
                q = (rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j])
                if len(set(q)) == 4:
                    faces.append(self.bm.faces.new(q))
        verts = [v for r in rows for v in r]
        allv = set(verts)
        thickness = max(thickness, GAME_SHEET_THICKNESS)
        if thickness <= 0:                       # foaie simplă (petale, ușă): umbrire curată, fără coajă subțire
            return self.finish(list(allv), m, t=t if t is not None else 0.0)
        res = bmesh.ops.solidify(self.bm, geom=faces, thickness=thickness)
        for g in res["geom"]:
            if isinstance(g, bmesh.types.BMVert):
                allv.add(g)
        shell = set()
        for v in allv:
            shell.update(v.link_faces)
        bmesh.ops.recalc_face_normals(self.bm, faces=list(shell))     # coaja subțire: normale consecvente, fără pete
        return self.finish(list(allv), m, t=t if t is not None else 0.0)

    def fan(self, ring_pts, center, m, t=0.0):
        c = self.bm.verts.new(center)
        rv = [self.bm.verts.new(p) for p in ring_pts]
        for i in range(len(rv)):
            self.bm.faces.new((c, rv[i], rv[(i + 1) % len(rv)]))
        return self.finish(rv + [c], m, t=t)

    def to_object(self, name, coll, subsurf=1):
        me = bpy.data.meshes.new(name)
        # normale consecvente, spre exterior (lathe-ul le întoarce spre interior; la randare nu se vede,
        # dar la „coacerea” texturii și în Unity — unde fețele din spate sunt ascunse — contează)
        bmesh.ops.recalc_face_normals(self.bm, faces=list(self.bm.faces))
        self.bm.normal_update()
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        if subsurf:
            s = ob.modifiers.new("Subdivision", "SUBSURF")
            s.levels = subsurf
            s.render_levels = subsurf
        return ob

# ============================================================================ ceainicul

# profilul exterior (z, r): ulcior cu inel de bază, burtă joasă, gât larg și buză groasă, rulată
OUTER = [(0.0, 0.06), (0.004, 0.068), (0.0085, 0.0695), (0.0125, 0.0665), (0.018, 0.0705), (0.034, 0.0785),
         (0.053, 0.0805), (0.072, 0.077), (0.092, 0.0695), (0.11, 0.061), (0.123, 0.0555), (0.132, 0.0545),
         (0.139, 0.0565), (0.145, 0.0605), (0.1505, 0.0615), (0.1535, 0.059)]
RIM_Z = 0.1535         # partea de sus a buzei (aici se așază capacul)
RIM_IN = 0.0495        # raza interioară a gâtului (în el intră dopul capacului)
FRONT = -90.0          # ușa (spre -Y, în Unity devine +Z)
BACK = 90.0            # fereastra


def r_out(z):
    if z <= OUTER[0][0]:
        return OUTER[0][1]
    for (z0, r0), (z1, r1) in zip(OUTER, OUTER[1:]):
        if z <= z1:
            k = (z - z0) / (z1 - z0)
            k = k * k * (3 - 2 * k)
            return r0 + (r1 - r0) * k
    return OUTER[-1][1]


def wrap(theta_deg, z, off=0.0):
    """Punct pe suprafața corpului (unghi în jurul axei, înălțime) + decalaj pe normală, și normala."""
    th = math.radians(theta_deg)
    r = r_out(z)
    dr = (r_out(z + 0.001) - r_out(z - 0.001)) / 0.002
    n = Vector((math.cos(th), math.sin(th), -dr)).normalized()
    p = Vector((math.cos(th) * r, math.sin(th) * r, z)) + n * off
    return p, n


def wrap_u(theta0, u, z, off=0.0):
    """Ca wrap, dar cu deplasare pe arc (metri) în loc de unghi: păstrează proporțiile ușii / ferestrei."""
    return wrap(theta0 + math.degrees(u / max(0.02, r_out(z))), z, off)


def build_body(p):
    mb = Mesh()
    prof = [(0.0, 0.0)] + [(r, z) for z, r in OUTER]
    prof += [(0.056, RIM_Z), (RIM_IN, 0.151), (RIM_IN, 0.136), (0.0505, 0.124), (0.056, 0.11), (0.063, 0.095),
             (0.07, 0.076), (0.073, 0.055), (0.07, 0.035), (0.06, 0.021), (0.047, 0.0165), (0.0, 0.0165)]
    mb.lathe(prof, p["ceramic"], steps=80)
    return mb


def smooth_pts(pts, passes=2):
    for _ in range(passes):
        pts = [pts[0]] + [(pts[i - 1] + pts[i] * 2 + pts[i + 1]) / 4 for i in range(1, len(pts) - 1)] + [pts[-1]]
    return pts


def leaf(mb, p, pos, normal, direction, size, rnd=None):
    """Frunză ascuțită, ușor bombată, lipită de suprafață (foaie curbată)."""
    n = normal.normalized()
    x = (direction - n * direction.dot(n)).normalized()
    y = n.cross(x).normalized()
    grid = []
    for i in range(8):
        t = i / 7
        w = size * 0.42 * math.sin(math.pi * t) ** 0.8 + size * 0.02
        row = []
        for j in range(5):
            s_ = -1.0 + 2.0 * j / 4
            lift = 0.0009 + size * 0.16 * math.sin(math.pi * t) * (1.0 - 0.6 * s_ * s_)
            row.append(pos + x * (t * size * 2.0) + y * (s_ * w) + n * lift)
        grid.append(row)
    tv = (rnd.random() if rnd else 0.5)
    mb.sheet(grid, 0.0, p["leaf"], t=lambda v, k=tv: k)


def blossom(mb, p, pos, normal, size, spin=0.0):
    """Floare cu 5 petale rotunde, în relief, cu mijloc bej-auriu."""
    up = normal.normalized()
    t1 = up.orthogonal().normalized()
    t2 = up.cross(t1).normalized()
    for k in range(5):
        a = spin + k / 5 * math.tau
        d = t1 * math.cos(a) + t2 * math.sin(a)
        c = pos + d * size * 0.6 + up * 0.0016
        x = d; z = up; y = z.cross(x).normalized()
        q = Matrix((x, y, z)).transposed().to_quaternion() @ Quaternion((0, 1, 0), -0.18)
        mb.ellipsoid(c, q, (size * 0.6, size * 0.5, size * 0.17), p["blossom"], segs=12, rings=6, t=lambda v: 0.55)
    mb.ellipsoid(pos + up * 0.0028, up.to_track_quat("Z", "Y"), (size * 0.27, size * 0.27, size * 0.2), p["center"], segs=10, rings=6)


def vine_on_body(mb, p, theta0, uz, rnd, width=0.0025, every=1, leaf_size=0.0084, wiggle=0.0016):
    """Viță groasă, oliv, care urmează suprafața (listă de (u, z) în jurul unghiului theta0), cu frunze alternante."""
    pts, nrm = [], []
    for i, (u, z) in enumerate(uz):
        q, n = wrap_u(theta0, u + wiggle * math.sin(i * 1.7 + theta0), z, 0.0024)
        pts.append(q); nrm.append(n)
    pts = smooth_pts(pts)
    mb.loft(pts, [width] * len(pts), 0.85, p["vine"], ring=8, normals=nrm)
    side = 1
    for i in range(1, len(pts) - 1, every):
        tan = (pts[i + 1] - pts[i - 1]).normalized()
        n = nrm[i]
        a = math.radians(48 + rnd.uniform(-12, 12)) * side
        d = tan * math.cos(a) + n.cross(tan).normalized() * math.sin(a)
        leaf(mb, p, pts[i], n, d, leaf_size * rnd.uniform(0.8, 1.15), rnd)
        side = -side


DOOR_W, DOOR_Z0, DOOR_ZC = 0.056, 0.015, 0.088


def add_door(mb, p):
    """Ușiță înaltă, arcuită, din scânduri roz-prăfuite, cu inimioară decupată, clanță, ramă groasă și prag."""
    R = DOOR_W / 2
    zc, z0 = DOOR_ZC, DOOR_Z0
    rows = []
    for i in range(17):
        z = z0 + (zc + R - z0) * i / 16
        half = R if z <= zc else math.sqrt(max(0.0, R * R - (z - zc) ** 2))
        half = max(half, 0.0006)
        rows.append([wrap_u(FRONT, -half + 2 * half * j / 12, z, 0.0026)[0] for j in range(13)])
    mb.sheet(rows, 0.0, p["wood"])
    for uu in (-0.014, 0.0, 0.014):                           # rosturile dintre scânduri
        zt = zc + math.sqrt(max(0.0, R * R - uu * uu)) - 0.0035
        pts = [wrap_u(FRONT, uu, z0 + 0.002 + (zt - z0 - 0.002) * k / 8, 0.0028)[0] for k in range(9)]
        mb.loft(pts, [0.0008] * 9, 0.6, p["wood_dark"], ring=6, caps=False)
    arch = [(-(R + 0.003), z0 - 0.002)]
    arch += [(-math.cos(math.pi * k / 28) * (R + 0.003), zc + math.sin(math.pi * k / 28) * (R + 0.003)) for k in range(29)]
    arch += [((R + 0.003), z0 - 0.002)]
    pts = [wrap_u(FRONT, u, z, 0.0028)[0] for u, z in arch]
    mb.loft(pts, [0.0036] * len(pts), 1.0, p["ceramic"], ring=10)
    hp = []                                                    # inimioara decupată, sus pe ușă
    for k in range(32):
        t = k / 32 * math.tau
        hx = 16 * math.sin(t) ** 3
        hy = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        hp.append(wrap_u(FRONT, hx * 0.00027, zc + 0.004 + hy * 0.00027, 0.0031)[0])
    mb.fan(hp, wrap_u(FRONT, 0.0, zc + 0.004, 0.0031)[0], p["dark"])
    kp, kn = wrap_u(FRONT, 0.018, 0.05, 0.0045)                # clanța
    mb.ellipsoid(kp, kn.to_track_quat("Z", "Y"), (0.0024, 0.0024, 0.0019), p["gold"])
    step = [wrap_u(FRONT, -0.036 + 0.072 * k / 12, 0.0125, 0.004)[0] for k in range(13)]
    mb.loft(step, [0.0028] * 13, 1.8, p["ceramic"], ring=10)
    return zc + R


WIN_ZC, WIN_R = 0.08, 0.024


def add_window(mb, p):
    """Fereastră rotundă: ramă groasă de lemn, geam închis la culoare, ochiuri în cruce, pervaz."""
    zc, R = WIN_ZC, WIN_R
    ring = [wrap_u(BACK, math.cos(a) * R, zc + math.sin(a) * R, 0.0034)[0] for a in (k / 44 * math.tau for k in range(44))]
    mb.loft(ring, [0.0042] * 44, 1.0, p["frame_wood"], ring=10, loop=True)
    glass = [wrap_u(BACK, math.cos(a) * R, zc + math.sin(a) * R, 0.0012)[0] for a in (k / 44 * math.tau for k in range(44))]
    mb.fan(glass, wrap_u(BACK, 0.0, zc, 0.0012)[0], p["glass"])
    for horiz in (True, False):
        pts = [wrap_u(BACK, (-R + 2 * R * k / 10) if horiz else 0.0, zc if horiz else zc - R + 2 * R * k / 10, 0.0026)[0] for k in range(11)]
        mb.loft(pts, [0.0019] * 11, 1.0, p["frame_wood"], ring=8)
    sill = [wrap_u(BACK, -0.02 + 0.04 * k / 10, zc - R - 0.005, 0.0042)[0] for k in range(11)]
    mb.loft(sill, [0.0024] * 11, 1.7, p["ceramic"], ring=8)


def add_vines_and_flowers(mb, p):
    rnd = random.Random(7)
    R = DOOR_W / 2
    # arcada de viță din jurul ușii (urcă pe stânga, trece peste arc, coboară pe dreapta)
    rv = R + 0.0095
    uz = [(-rv, 0.008 + (DOOR_ZC - 0.008) * k / 9) for k in range(10)]
    uz += [(-math.cos(math.pi * k / 16) * rv, DOOR_ZC + math.sin(math.pi * k / 16) * rv) for k in range(1, 16)]
    uz += [(rv, DOOR_ZC - (DOOR_ZC - 0.008) * k / 9) for k in range(10)]
    vine_on_body(mb, p, FRONT, uz, rnd, every=2)
    # arcada din jurul ferestrei, cu „rădăcini” până la bază
    rw = WIN_R + 0.0095
    a0, a1 = math.radians(215), math.radians(-35)
    start = (math.cos(a0) * rw, WIN_ZC + math.sin(a0) * rw)
    end = (math.cos(a1) * rw, WIN_ZC + math.sin(a1) * rw)
    uz = [(start[0] - 0.01 + 0.01 * k / 6, 0.008 + (start[1] - 0.008) * k / 6) for k in range(6)]
    uz += [(math.cos(a0 + (a1 - a0) * k / 18) * rw, WIN_ZC + math.sin(a0 + (a1 - a0) * k / 18) * rw) for k in range(19)]
    uz += [(end[0] + 0.01 * k / 6, end[1] - (end[1] - 0.008) * k / 6) for k in range(1, 7)]
    vine_on_body(mb, p, BACK, uz, rnd, every=2)
    # vițe care urcă pe laterale, până sub buză
    for th, ph in ((FRONT + 60, 0.3), (FRONT - 60, 1.4), (BACK + 60, 2.2), (BACK - 60, 3.1)):
        uz = [(0.007 * math.sin(k * 0.55 + ph), 0.006 + 0.124 * k / 18) for k in range(19)]
        vine_on_body(mb, p, th, uz, rnd, every=2)
    # cunună de viță sub gât, de jur împrejur
    pts, nrm = [], []
    for k in range(97):
        th = k * 360 / 96
        q, n = wrap(th, 0.128 + 0.0035 * math.sin(k * 0.7), 0.0022)
        pts.append(q); nrm.append(n)
    mb.loft(pts, [0.0022] * len(pts), 0.85, p["vine"], ring=8, normals=nrm)
    side = 1
    for i in range(1, len(pts) - 1, 3):
        tan = (pts[i + 1] - pts[i - 1]).normalized()
        a = math.radians(55) * side
        d = tan * math.cos(a) + nrm[i].cross(tan).normalized() * math.sin(a)
        leaf(mb, p, pts[i], nrm[i], d, 0.0085 * rnd.uniform(0.85, 1.1), rnd)
        side = -side
    # flori mari, roz-prăfuite
    spots = [(FRONT, -0.041, 0.024, 0.0098), (FRONT, -0.03, 0.121, 0.0078), (FRONT, 0.033, 0.114, 0.0082),
             (FRONT, 0.044, 0.052, 0.007), (FRONT, -0.045, 0.074, 0.0072), (FRONT, 0.002, 0.131, 0.0062),
             (BACK, -0.037, 0.03, 0.0092), (BACK, 0.035, 0.104, 0.0078), (BACK, -0.032, 0.108, 0.0072),
             (BACK, 0.042, 0.046, 0.007), (BACK, 0.0, 0.12, 0.0066),
             (FRONT + 60, 0.0, 0.1, 0.0068), (FRONT - 60, 0.004, 0.06, 0.007), (BACK + 60, -0.002, 0.085, 0.0066),
             (BACK - 60, 0.003, 0.03, 0.007), (0.0, -0.016, 0.026, 0.0074), (180.0, 0.014, 0.024, 0.007)]
    for th, u, z, sz in spots:
        q, n = wrap_u(th, u, z, 0.0036)
        blossom(mb, p, q, n, sz * 1.3, spin=rnd.random() * 6)


def add_mushrooms(mb, p):
    """Ciupercuțe bej cu pălării roz-prăfuite, în grupulețe lângă bază."""
    for th, h, cap, lean in ((FRONT + 44, 0.021, 0.0115, 7), (FRONT + 54, 0.012, 0.0078, -8), (BACK + 42, 0.018, 0.0105, -6),
                             (BACK + 52, 0.01, 0.0072, 9), (FRONT - 132, 0.014, 0.0088, 5)):
        base, n = wrap(th, 0.004, cap * 0.75)
        base.z = 0.0
        out = Vector((n.x, n.y, 0)).normalized()
        up = (Vector((0, 0, 1)) + out * math.tan(math.radians(lean))).normalized()
        stem = [base + up * (h * k / 5) for k in range(6)]
        mb.loft(stem, [cap * 0.5, cap * 0.42, cap * 0.38, cap * 0.36, cap * 0.35, cap * 0.35], 1.0, p["mush_stem"], ring=12)
        prof = []
        for k in range(9):                                     # pălărie în formă de clopot
            a = k / 8 * math.pi * 0.5
            prof.append((math.cos(a) * cap, math.sin(a) * cap * 0.7))
        q = up.to_track_quat("Z", "Y")
        ring_pts = []
        top = stem[-1] - up * cap * 0.1
        for r_, z_ in prof:
            ring_pts.append((r_, z_))
        for i in range(len(ring_pts) - 1):
            pass
        mb.ellipsoid(top + up * cap * 0.05, q, (cap, cap, cap * 0.68), p["mush_cap"], segs=18, rings=9)
        mb.ellipsoid(top - up * cap * 0.02, q, (cap * 0.92, cap * 0.92, cap * 0.18), p["mush_stem"], segs=18, rings=6)


def add_handle_and_spout(mb, p):
    rnd = random.Random(3)
    # toarta: buclă groasă, rotundă, pe stânga în vederea din față (-X)
    cx, cz, rx, rz = -0.07, 0.083, 0.058, 0.05
    pts = []
    for k in range(29):
        th = math.radians(68 + 224 * k / 28)
        pts.append(Vector((cx + rx * math.cos(th), 0.0, cz + rz * math.sin(th))))
    widths = [0.0105 + 0.003 * (1 - min(1.0, min(k, 28 - k) / 5)) for k in range(29)]
    mb.loft(pts, widths, 1.0, p["ceramic"], ring=16, normals=[Vector((0, 1, 0))] * len(pts))
    # o viță care se încolăcește pe partea de jos a toartei, cu frunze
    tw, tn = [], []
    for k in range(9, 27):
        c = pts[k]
        tan = (pts[min(k + 1, 28)] - pts[k - 1]).normalized()
        outv = (c - Vector((cx, 0, cz))).normalized()
        side = tan.cross(outv).normalized()
        ang = k * 1.15
        rr = widths[k] + 0.0018
        off = outv * math.cos(ang) * rr + side * math.sin(ang) * rr
        tw.append(c + off); tn.append(off.normalized())
    mb.loft(tw, [0.0019] * len(tw), 1.0, p["vine"], ring=8)
    for i in range(1, len(tw) - 1, 3):
        tan = (tw[i + 1] - tw[i - 1]).normalized()
        leaf(mb, p, tw[i], tn[i], tan * 0.6 + tn[i].cross(tan) * 0.8, 0.0085, rnd)
    # ciocul: pe dreapta (+X), scurt și lat, se ridică dintr-o bază joasă, cu buză evazată
    base, _ = wrap(0, 0.05, -0.012)
    ctrl = [base, Vector((0.084, 0, 0.058)), Vector((0.104, 0, 0.078)), Vector((0.117, 0, 0.102)), Vector((0.126, 0, 0.126))]
    pts = []
    for i in range(len(ctrl) - 1):
        for k in range(6):
            pts.append(ctrl[i].lerp(ctrl[i + 1], k / 6))
    pts.append(ctrl[-1])
    sm = smooth_pts(pts, 3)
    widths = [0.024 - 0.0125 * (i / (len(sm) - 1)) ** 0.7 for i in range(len(sm))]
    mb.loft(sm, widths, 0.92, p["ceramic"], ring=18, caps=False, normals=[Vector((0, 1, 0))] * len(sm))
    tip = sm[-1]
    d = (sm[-1] - sm[-2]).normalized()
    e1 = Vector((0, 1, 0))
    e2 = d.cross(e1).normalized()
    lip = [tip + (e1 * math.cos(a) + e2 * math.sin(a) * 0.92) * (widths[-1] + 0.0012) + d * 0.001
           for a in (k / 24 * math.tau for k in range(24))]
    mb.loft(lip, [0.0019] * 24, 1.0, p["ceramic"], ring=8, loop=True)
    mb.fan([tip + (q - tip) * 0.86 - d * 0.001 for q in lip], tip - d * 0.006, p["dark"])
    # frunze și o floare la baza ciocului
    for k, (zz, yy) in enumerate(((0.052, -0.02), (0.066, -0.021), (0.044, 0.02), (0.06, 0.022))):
        q = Vector((0.082, yy, zz))
        n = Vector((0.2, -1 if yy < 0 else 1, 0.1)).normalized()
        leaf(mb, p, q, n, Vector((1, 0, 0.6 if k % 2 else -0.3)), 0.0095, rnd)
    blossom(mb, p, Vector((0.088, -0.021, 0.06)), Vector((0.25, -1, 0.15)), 0.0092, 0.4)


PETALS = 8


def petal_center(t, layer=0):
    """Profilul petalei (rază, înălțime): capacul e un clopot bombat — petalele pleacă de sus și cad spre margine,
    cu vârful ușor răsfrânt în afară. Rândul interior (layer 1) e mai scurt și stă deasupra."""
    if layer == 0:
        r = 0.004 + 0.071 * t
        z = 0.04 - 0.052 * t ** 1.55 + 0.0035 * max(0.0, t - 0.86) / 0.14
    else:
        r = 0.003 + 0.05 * t
        z = 0.045 - 0.036 * t ** 1.45 + 0.004
    return r, z


def add_petal(mb, p, a, layer, wmax, zoff, rnd):
    """O petală plinuță: foaie bombată (mijloc umflat, margini lăsate), margine groasă rotunjită, nervuri discrete."""
    n_t, n_s = 16, 11
    dirv = Vector((math.cos(a), math.sin(a), 0))
    tang = Vector((-math.sin(a), math.cos(a), 0))
    centers, wid = [], []
    for i in range(n_t):
        t = i / (n_t - 1)
        r, z = petal_center(t, layer)
        centers.append(dirv * r + Vector((0, 0, z + zoff * (0.4 + 0.6 * t))))
        e = (t - 0.6) / 0.56
        wid.append(wmax * math.sqrt(max(0.0, 1.0 - min(1.0, e * e))) * (1.0 - 0.38 * t ** 4) + 0.0014)
    grid, ups, sides = [], [], []
    for i in range(n_t):
        t = i / (n_t - 1)
        along = (centers[min(i + 1, n_t - 1)] - centers[max(i - 1, 0)]).normalized()
        side = (tang - along * tang.dot(along)).normalized()
        up = side.cross(along).normalized()
        if up.z < 0 and layer == 0 and t < 0.3:
            up = -up
        if up.dot(Vector((dirv.x, dirv.y, 1.0)).normalized()) < 0:
            up = -up
        sides.append(side); ups.append(up)
        row = []
        for j in range(n_s):
            s_ = -1.0 + 2.0 * j / (n_s - 1)
            puff = 0.0042 * math.sin(math.pi * min(1.0, t * 1.1)) * (1.0 - s_ * s_)      # mijloc „umflat”
            row.append(centers[i] + side * s_ * wid[i] + up * (-0.2 * wid[i] * s_ * s_ + puff))
        grid.append(row)
    base_c, length = centers[0], (centers[-1] - centers[0]).length
    mb.sheet(grid, 0.0, p["petal"], t=lambda v, b=base_c, L=length: min(1.0, (v.co - b).length / L))
    rim = [row[0] for row in grid[2:]] + [grid[-1][j] for j in range(1, n_s - 1)] + [row[-1] for row in reversed(grid[2:])]
    vs = mb.loft(rim, [0.0024] * len(rim), 1.0, p["petal"], ring=8, caps=False)         # marginea groasă, rulată
    for v in vs:
        if v.is_valid:
            v[mb.t] = min(1.0, (v.co - base_c).length / length)
    for sv, t0, t1 in ((0.0, 0.15, 0.88), (-0.45, 0.32, 0.8), (0.45, 0.32, 0.8)):       # nervuri discrete
        vp = []
        for i in range(n_t):
            t = i / (n_t - 1)
            if t0 <= t <= t1:
                s_ = sv * (t - t0 + 0.15) / (t1 - t0 + 0.15)
                puff = 0.0042 * math.sin(math.pi * min(1.0, t * 1.1)) * (1.0 - s_ * s_)
                vp.append(centers[i] + sides[i] * s_ * wid[i] + ups[i] * (-0.2 * wid[i] * s_ * s_ + puff - 0.0003))
        if len(vp) >= 3:
            mb.loft(vp, [0.0007] * len(vp), 0.5, p["vein"], ring=6)


def build_lid(p):
    """Capacul-floare detașabil: un clopot bombat din două rânduri de petale plinuțe (8 + 8), cu un caliciu verde
    de frunze, un nod și o mlădiță-spirală în vârf; dedesubt, un dop adânc și gol care intră în gâtul ceainicului.
    Originea = baza capacului (stă pe buză)."""
    mb = Mesh()
    prof = [(0.0, 0.038), (0.014, 0.037), (0.03, 0.029), (0.044, 0.017), (0.054, 0.006), (0.0575, 0.0),
            (0.048, 0.0), (0.0475, -0.0145), (0.0465, -0.0168), (0.0428, -0.0168), (0.0415, -0.015), (0.0415, -0.0025),
            (0.0, -0.0025)]
    mb.lathe(prof, p["ceramic"], steps=72)
    rnd = random.Random(11)
    for k in range(PETALS):                                            # rândul exterior: 8 petale late, căzute
        add_petal(mb, p, k / PETALS * math.tau + 0.2 + rnd.uniform(-0.04, 0.04), 0, 0.033, (k % 2) * 0.003, rnd)
    for k in range(PETALS):                                            # rândul interior, decalat, deasupra
        add_petal(mb, p, (k + 0.5) / PETALS * math.tau + 0.2 + rnd.uniform(-0.05, 0.05), 1, 0.022, 0.006 + (k % 2) * 0.002, rnd)
    for k in range(7):                                                 # caliciul: frunze verzi întinse peste petale
        a = k / 7 * math.tau + 0.4
        dirv = Vector((math.cos(a), math.sin(a), 0))
        pos = dirv * 0.006 + Vector((0, 0, 0.0635))
        n = (Vector((0, 0, 1)) + dirv * 0.75).normalized()
        leaf(mb, p, pos, n, (dirv - Vector((0, 0, 0.4))).normalized(), 0.0135 + rnd.uniform(-0.001, 0.0015), rnd)
    mb.ellipsoid(Vector((0, 0, 0.066)), Quaternion(), (0.0105, 0.0105, 0.0085), p["vine"], segs=16, rings=8)
    c = Vector((0.0, 0.0, 0.096))                                      # mlădița-spirală
    sw = [Vector((0, 0, 0.064 + (0.0815 - 0.064) * k / 5)) for k in range(6)]
    for i in range(1, 36):
        u = i / 35
        ph = -math.pi / 2 + u * 2.25 * math.pi
        rr = 0.0145 * (1 - 0.64 * u)
        sw.append(c + Vector((math.cos(ph) * rr, 0.0, math.sin(ph) * rr)))
    sw = smooth_pts(sw, 1)
    mb.loft(sw, [0.0068 - 0.0036 * (i / (len(sw) - 1)) for i in range(len(sw))], 1.0, p["vine"], ring=12)
    return mb


# intensitatea texturii pe fiecare material: (crăpelniță, adâncituri, variație, umflături, muchii)
TEXTURE = {
    "ceramic": (0.9, 1.0, 0.85, 1.0, 0.35), "petal": (0.7, 1.0, 0.85, 0.8, 0.45), "vein": (0.0, 0.5, 0.3, 0.4, 0.2),
    "vine": (0.15, 0.8, 0.6, 1.0, 0.5), "leaf": (0.2, 0.8, 0.7, 0.8, 0.5), "wood": (0.25, 0.8, 0.5, 0.9, 0.35),
    "wood_dark": (0.0, 0.6, 0.2, 0.4, 0.0), "frame_wood": (0.3, 0.7, 0.5, 0.8, 0.35), "blossom": (0.3, 0.7, 0.5, 0.7, 0.45),
    "center": (0.0, 0.5, 0.6, 1.2, 0.3), "mush_cap": (0.35, 0.7, 0.6, 0.9, 0.4), "mush_stem": (0.4, 0.6, 0.4, 0.8, 0.3),
    "gold": (0.0, 0.4, 0.3, 0.5, 0.2),
}


def enrich(m, crackle, pool, vary, lumps, edges, key=""):
    """Textură de ceramică lucrată de mână, sub stratul de glazură:
    crăpelniță fină (craquelure), glazură adunată în adâncituri, variație de culoare, mici denivelări, muchii mai deschise."""
    nt, b = _principled(m)
    if b is None:
        return
    n, L = nt.nodes, nt.links
    bc = b.inputs["Base Color"]
    if bc.is_linked:
        src = bc.links[0].from_socket
    else:
        rgb = n.new("ShaderNodeRGB"); rgb.outputs[0].default_value = bc.default_value
        src = rgb.outputs[0]
    tc = n.new("ShaderNodeTexCoord")

    def multiply(color_socket, fac_socket_or_val, other_socket):
        mx = n.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"
        if isinstance(fac_socket_or_val, float):
            mx.inputs["Factor"].default_value = fac_socket_or_val
        else:
            L.new(fac_socket_or_val, mx.inputs["Factor"])
        L.new(color_socket, mx.inputs[6]); L.new(other_socket, mx.inputs[7])
        return mx.outputs[2]

    def gray_ramp(fac_socket, lo, hi, p0=0.0, p1=1.0):
        r = n.new("ShaderNodeValToRGB")
        r.color_ramp.elements[0].position = p0; r.color_ramp.elements[0].color = (lo, lo, lo, 1)
        r.color_ramp.elements[1].position = p1; r.color_ramp.elements[1].color = (hi, hi, hi, 1)
        L.new(fac_socket, r.inputs["Fac"])
        return r.outputs["Color"]

    col = src
    # 1. variație de culoare (pete mari, moi, ca la smalțul pus cu mâna)
    if vary > 0:
        vn = n.new("ShaderNodeTexNoise"); vn.inputs["Scale"].default_value = 38.0; vn.inputs["Detail"].default_value = 4.0
        L.new(tc.outputs["Object"], vn.inputs["Vector"])
        col = multiply(col, vary, gray_ramp(vn.outputs["Fac"], 0.62, 1.1, 0.28, 0.72))
        fn = n.new("ShaderNodeTexNoise"); fn.inputs["Scale"].default_value = 170.0; fn.inputs["Detail"].default_value = 3.0
        L.new(tc.outputs["Object"], fn.inputs["Vector"])
        col = multiply(col, vary, gray_ramp(fn.outputs["Fac"], 0.8, 1.05, 0.35, 0.68))      # pătat fin, ca smalțul
        if key in ("petal", "blossom"):
            # tușe de pensulă de-a lungul petalelor (dungi radiale în jurul axei capacului / florii)
            gr = n.new("ShaderNodeTexGradient"); gr.gradient_type = "RADIAL"
            L.new(tc.outputs["Object"], gr.inputs["Vector"])
            sep = n.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sep.inputs["Vector"])
            cmb = n.new("ShaderNodeCombineXYZ")
            am = n.new("ShaderNodeMath"); am.operation = "MULTIPLY"; am.inputs[1].default_value = 90.0
            L.new(gr.outputs["Fac"], am.inputs[0]); L.new(am.outputs[0], cmb.inputs["X"])
            zm = n.new("ShaderNodeMath"); zm.operation = "MULTIPLY"; zm.inputs[1].default_value = 8.0
            L.new(sep.outputs["Z"], zm.inputs[0]); L.new(zm.outputs[0], cmb.inputs["Y"])
            st = n.new("ShaderNodeTexNoise"); st.inputs["Scale"].default_value = 1.6; st.inputs["Detail"].default_value = 5.0
            L.new(cmb.outputs["Vector"], st.inputs["Vector"])
            col = multiply(col, 1.0, gray_ramp(st.outputs["Fac"], 0.74, 1.08, 0.3, 0.7))
        if key in ("ceramic", "mush_stem", "frame_wood", "mush_cap"):
            # pistrui maronii vizibili (puncte rotunde, mărimi diferite)
            vs_ = n.new("ShaderNodeTexVoronoi"); vs_.inputs["Scale"].default_value = 150.0; vs_.inputs["Randomness"].default_value = 1.0
            L.new(tc.outputs["Object"], vs_.inputs["Vector"])
            rnd_ = n.new("ShaderNodeSeparateColor"); L.new(vs_.outputs["Color"], rnd_.inputs["Color"])
            rad = n.new("ShaderNodeMapRange"); rad.inputs["From Min"].default_value = 0.0; rad.inputs["From Max"].default_value = 1.0
            rad.inputs["To Min"].default_value = 0.05; rad.inputs["To Max"].default_value = 0.2
            L.new(rnd_.outputs["Green"], rad.inputs["Value"])
            dot = n.new("ShaderNodeMath"); dot.operation = "LESS_THAN"
            L.new(vs_.outputs["Distance"], dot.inputs[0]); L.new(rad.outputs["Result"], dot.inputs[1])
            keep = n.new("ShaderNodeMath"); keep.operation = "GREATER_THAN"; keep.inputs[1].default_value = 0.45
            L.new(rnd_.outputs["Red"], keep.inputs[0])
            dk = n.new("ShaderNodeMath"); dk.operation = "MULTIPLY"
            L.new(dot.outputs[0], dk.inputs[0]); L.new(keep.outputs[0], dk.inputs[1])
            dkf = n.new("ShaderNodeMath"); dkf.operation = "MULTIPLY"; dkf.inputs[1].default_value = 0.75
            L.new(dk.outputs[0], dkf.inputs[0])
            speck = n.new("ShaderNodeRGB"); speck.outputs[0].default_value = (0.2, 0.12, 0.08, 1)
            mxs = n.new("ShaderNodeMix"); mxs.data_type = "RGBA"; mxs.blend_type = "MIX"
            L.new(dkf.outputs[0], mxs.inputs["Factor"]); L.new(col, mxs.inputs[6]); L.new(speck.outputs[0], mxs.inputs[7])
            col = mxs.outputs[2]
    # 2. glazură adunată în adâncituri (mai închisă, ușor caldă)
    if pool > 0:
        ao = n.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 0.02; ao.samples = 12
        r = n.new("ShaderNodeValToRGB")
        r.color_ramp.elements[0].position = 0.4; r.color_ramp.elements[0].color = (0.2, 0.13, 0.1, 1)
        r.color_ramp.elements[1].position = 0.95; r.color_ramp.elements[1].color = (1, 1, 1, 1)
        L.new(ao.outputs["AO"], r.inputs["Fac"])
        col = multiply(col, pool, r.outputs["Color"])
    # 3. crăpelniță (craquelure): linii foarte fine, maro-gri, sub glazură
    crack_h = None
    if crackle > 0:
        mp = n.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.0, 1.0, 1.35)
        L.new(tc.outputs["Object"], mp.inputs["Vector"])
        wv = n.new("ShaderNodeTexNoise"); wv.inputs["Scale"].default_value = 90.0
        L.new(mp.outputs["Vector"], wv.inputs["Vector"])
        warp = n.new("ShaderNodeMix"); warp.data_type = "VECTOR"; warp.inputs["Factor"].default_value = 0.08
        L.new(mp.outputs["Vector"], warp.inputs[4]); L.new(wv.outputs["Color"], warp.inputs[5])
        vo = n.new("ShaderNodeTexVoronoi"); vo.feature = "DISTANCE_TO_EDGE"; vo.inputs["Scale"].default_value = 70.0
        L.new(warp.outputs[1], vo.inputs["Vector"])
        mr = n.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 0.0; mr.inputs["From Max"].default_value = 0.06
        mr.inputs["To Min"].default_value = 1.0; mr.inputs["To Max"].default_value = 0.0
        L.new(vo.outputs["Distance"], mr.inputs["Value"])
        line = n.new("ShaderNodeMath"); line.operation = "POWER"; line.inputs[1].default_value = 2.0
        L.new(mr.outputs["Result"], line.inputs[0])
        # crăpăturile apar doar pe unele zone (nu uniform peste tot)
        mask_n = n.new("ShaderNodeTexNoise"); mask_n.inputs["Scale"].default_value = 22.0
        L.new(tc.outputs["Object"], mask_n.inputs["Vector"])
        mask = n.new("ShaderNodeMapRange"); mask.inputs["From Min"].default_value = 0.3; mask.inputs["From Max"].default_value = 0.45
        L.new(mask_n.outputs["Fac"], mask.inputs["Value"])
        cm = n.new("ShaderNodeMath"); cm.operation = "MULTIPLY"
        L.new(line.outputs[0], cm.inputs[0]); L.new(mask.outputs["Result"], cm.inputs[1])
        cs = n.new("ShaderNodeMath"); cs.operation = "MULTIPLY"; cs.inputs[1].default_value = crackle
        L.new(cm.outputs[0], cs.inputs[0])
        tint = n.new("ShaderNodeRGB"); tint.outputs[0].default_value = (0.18, 0.12, 0.1, 1)
        col = multiply(col, cs.outputs[0], tint.outputs[0])
        crack_h = cm.outputs[0]
    # 4. muchii mai deschise (glazura e mai subțire pe creste)
    if edges > 0:
        geo = n.new("ShaderNodeNewGeometry")
        er = n.new("ShaderNodeMapRange"); er.inputs["From Min"].default_value = 0.6; er.inputs["From Max"].default_value = 0.78
        L.new(geo.outputs["Pointiness"], er.inputs["Value"])
        ef = n.new("ShaderNodeMath"); ef.operation = "MULTIPLY"; ef.inputs[1].default_value = edges * 0.5
        L.new(er.outputs["Result"], ef.inputs[0])
        sc = n.new("ShaderNodeMix"); sc.data_type = "RGBA"; sc.blend_type = "SCREEN"
        L.new(ef.outputs[0], sc.inputs["Factor"]); L.new(col, sc.inputs[6])
        sc.inputs[7].default_value = (1.0, 0.96, 0.9, 1.0)
        col = sc.outputs[2]
    L.new(col, bc)
    # relief: mici denivelări „de mână” + șanțurile fine ale crăpelniței (sub stratul lucios, care rămâne neted)
    nrm = b.inputs["Normal"].links[0].from_socket if b.inputs["Normal"].is_linked else None
    if lumps > 0:
        ln = n.new("ShaderNodeTexNoise"); ln.inputs["Scale"].default_value = 30.0; ln.inputs["Detail"].default_value = 6.0
        ln.inputs["Roughness"].default_value = 0.6
        L.new(tc.outputs["Object"], ln.inputs["Vector"])
        bp = n.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.75 * lumps; bp.inputs["Distance"].default_value = 0.002
        L.new(ln.outputs["Fac"], bp.inputs["Height"])
        if nrm is not None:
            L.new(nrm, bp.inputs["Normal"])
        nrm = bp.outputs["Normal"]
    if crack_h is not None:
        inv = n.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
        L.new(crack_h, inv.inputs[1])
        bp2 = n.new("ShaderNodeBump"); bp2.inputs["Strength"].default_value = 0.5 * crackle; bp2.inputs["Distance"].default_value = 0.00015
        L.new(inv.outputs[0], bp2.inputs["Height"])
        if nrm is not None:
            L.new(nrm, bp2.inputs["Normal"])
        nrm = bp2.outputs["Normal"]
    if nrm is not None:
        L.new(nrm, b.inputs["Normal"])
        if "Coat Normal" in b.inputs and lumps > 0:
            cb = n.new("ShaderNodeBump"); cb.inputs["Strength"].default_value = 0.35 * lumps; cb.inputs["Distance"].default_value = 0.002
            L.new(ln.outputs["Fac"], cb.inputs["Height"])
            L.new(cb.outputs["Normal"], b.inputs["Coat Normal"])


def glaze(p):
    """Glazură de porțelan peste tot: strat lucios (coat) foarte neted, peste culoarea satinată de dedesubt,
    plus o urmă de translucență pe ceramică — reflexii curate, ca la porțelanul pictat."""
    for key, m in p.items():
        nt, b = _principled(m)
        if b is None:
            continue
        b.inputs["Roughness"].default_value = 0.3 if key in ("glass",) else 0.34
        if "Coat Weight" in b.inputs:
            b.inputs["Coat Weight"].default_value = 0.85
            b.inputs["Coat Roughness"].default_value = 0.045 if key != "wood" else 0.16
            if key == "wood":
                b.inputs["Coat Weight"].default_value = 0.5
            b.inputs["Coat IOR"].default_value = 1.52
        if "Specular IOR Level" in b.inputs:
            b.inputs["Specular IOR Level"].default_value = 0.55
        if key in TEXTURE:
            enrich(m, *TEXTURE[key], key=key)
        if key in ("ceramic", "mush_stem") and "Subsurface Weight" in b.inputs:
            b.inputs["Subsurface Weight"].default_value = 0.08
            b.inputs["Subsurface Radius"].default_value = (0.004, 0.003, 0.002)
            b.inputs["Subsurface Scale"].default_value = 1.0


def build_teapot(coll_pot, coll_lid):
    p = palette()
    glaze(p)
    body = build_body(p)
    add_door(body, p)
    add_window(body, p)
    add_vines_and_flowers(body, p)
    add_mushrooms(body, p)
    add_handle_and_spout(body, p)
    sub = 0 if GAME_SHEET_THICKNESS > 0 else 1        # pentru joc: fără Subdivision (mesh-ul de bază e destul de dens)
    pot = body.to_object("FairyTeapot_Body", coll_pot, subsurf=sub)
    lid = build_lid(p).to_object("Lid", coll_lid, subsurf=sub)
    return pot, lid


# ============================================================================ planșa de referință

def make_text(coll, text, loc, size, font, mat, rot_x):
    cu = bpy.data.curves.new("Label", "FONT")
    cu.body = text
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    cu.size = size
    if font:
        cu.font = font
    ob = bpy.data.objects.new("Label", cu)
    ob.data.materials.append(mat)
    coll.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (math.radians(rot_x), 0, 0)
    return ob


def label_width(ob):
    bpy.context.view_layer.update()
    xs = [(ob.matrix_world @ Vector(c)).x for c in ob.bound_box]
    return max(xs) - min(xs)


def add_rule(coll, x0, x1, z, y, mat, rot_x):
    me = bpy.data.meshes.new("Rule")
    bm = bmesh.new()
    t = 0.00045
    vs = [bm.verts.new((x0, 0, -t)), bm.verts.new((x1, 0, -t)), bm.verts.new((x1, 0, t)), bm.verts.new((x0, 0, t))]
    bm.faces.new(vs)
    bm.to_mesh(me); bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new("Rule", me)
    coll.objects.link(ob)
    ob.location = (0, y, z)
    ob.rotation_euler = (math.radians(rot_x - 90), 0, 0)
    return ob


def instance(coll_target, coll_src, name, loc, rot, parent=None):
    em = bpy.data.objects.new(name, None)
    em.instance_type = "COLLECTION"
    em.instance_collection = coll_src
    coll_target.objects.link(em)
    em.location = loc
    em.rotation_euler = [math.radians(a) for a in rot]
    if parent:
        em.parent = parent
    return em


def ground_shadow(shadows, center, ax1, ax2, strength=0.42):
    """Umbră de contact moale (elipsă gaussiană pe „podea”), compusă peste fundal după randare."""
    shadows.append((Vector(center), Vector(ax1), Vector(ax2), strength))


def dotted_arrow(coll, mat, pts, parent=None):
    for d in pts[:-1]:
        bmv = bmesh.new()
        bmesh.ops.create_uvsphere(bmv, u_segments=8, v_segments=6, radius=0.0017, matrix=Matrix.Translation(d))
        me = bpy.data.meshes.new("Dash"); bmv.to_mesh(me); bmv.free(); me.materials.append(mat)
        ob = bpy.data.objects.new("Dash", me); coll.objects.link(ob)
        if parent:
            ob.parent = parent
    bmc = bmesh.new()
    tipd = (pts[-1] - pts[-3]).normalized()
    bmesh.ops.create_cone(bmc, cap_ends=True, cap_tris=True, segments=12, radius1=0.005, radius2=0.0, depth=0.011,
                          matrix=Matrix.Translation(pts[-1]) @ tipd.to_track_quat("Z", "Y").to_matrix().to_4x4())
    me = bpy.data.meshes.new("ArrowHead"); bmc.to_mesh(me); bmc.free(); me.materials.append(mat)
    ob = bpy.data.objects.new("ArrowHead", me); coll.objects.link(ob)
    if parent:
        ob.parent = parent


def build_sheet(coll_pot, coll_lid, out_path, samples, width):
    scene = bpy.context.scene
    sheet = bpy.data.collections.new("ReferenceSheet")
    scene.collection.children.link(sheet)
    tilt = 11.0                                     # camera privește puțin de sus
    rot_x = 90.0 - tilt
    font = None
    for fp in ("C:/Windows/Fonts/georgia.ttf", "C:/Windows/Fonts/times.ttf", "/System/Library/Fonts/Supplemental/Georgia.ttf"):
        if os.path.exists(fp):
            font = bpy.data.fonts.load(fp)
            break
    ink = mat_emit("Ink", (0.24, 0.23, 0.23))
    rule_m = mat_emit("Rule", (0.45, 0.44, 0.43))
    arrow_m = mat_emit("Arrow", (0.36, 0.35, 0.34))
    shadows = []

    col_x = (-0.235, 0.235)
    row_z = (0.41, 0.045, -0.29)
    lid_up = RIM_Z
    R0 = 0.072                                       # raza umbrei de contact (baza ceainicului ~0.06)

    def label(text, x, z):
        t = make_text(sheet, text, (x, -0.1, z), 0.0165, font, ink, rot_x)
        w = label_width(t)
        gap, ln = 0.014, 0.075
        add_rule(sheet, x - w / 2 - gap - ln, x - w / 2 - gap, z, -0.1, rule_m, rot_x)
        add_rule(sheet, x + w / 2 + gap, x + w / 2 + gap + ln, z, -0.1, rule_m, rot_x)

    def pivot_at(name, loc, tilt_deg):
        pv = bpy.data.objects.new(name, None)
        sheet.objects.link(pv)
        pv.location = loc
        pv.rotation_euler = (math.radians(tilt_deg), 0, 0)
        return pv

    # 1. Front View - Lid On
    x, z = col_x[0], row_z[0]
    instance(sheet, coll_pot, "FrontPot", (x, 0, z), (0, 0, 0))
    instance(sheet, coll_lid, "FrontLid", (x, 0, z + lid_up), (0, 0, 8))
    ground_shadow(shadows, (x, 0, z), (R0 * 1.25, 0, 0), (0, R0, 0))
    label("Front View - Lid On", x, z - 0.045)
    # 2. Exploded View - capacul ridicat deasupra buzei; vedere puțin de sus ca să se vadă pragul interior
    x, z = col_x[1], row_z[0]
    ex_tilt = 17.0
    pv = pivot_at("ExplPivot", (x, 0, z), ex_tilt)
    instance(sheet, coll_pot, "ExplPot", (0, 0, 0), (0, 0, -20), parent=pv)
    lift = 0.085
    instance(sheet, coll_lid, "ExplLid", (0, 0, lid_up + lift), (-24, 0, -8), parent=pv)
    for sgn in (-1, 1):
        pts = [Vector((sgn * (0.083 + 0.012 * math.sin(t * math.pi)), -0.02, lid_up + lift + 0.004 - (lift - 0.008) * t))
               for t in (k / 9 for k in range(10))]
        dotted_arrow(sheet, arrow_m, pts, parent=pv)
    bpy.context.view_layer.update()
    mw = pv.matrix_world
    ground_shadow(shadows, mw @ Vector((0, 0, 0)), mw.to_3x3() @ Vector((R0 * 1.25, 0, 0)), mw.to_3x3() @ Vector((0, R0, 0)))
    label("Exploded View - Detachable Lid", x, z - 0.045)
    # 3. Back View
    x, z = col_x[0], row_z[1]
    instance(sheet, coll_pot, "BackPot", (x, 0, z), (0, 0, 180))
    instance(sheet, coll_lid, "BackLid", (x, 0, z + lid_up), (0, 0, 190))
    ground_shadow(shadows, (x, 0, z), (R0 * 1.25, 0, 0), (0, R0, 0))
    label("Back View", x, z - 0.045)
    # 4. Lid (Top & Underside)
    x, z = col_x[1], row_z[1]
    instance(sheet, coll_lid, "LidTop", (x - 0.097, 0, z + 0.1), (rot_x, 0, 0))
    instance(sheet, coll_lid, "LidUnder", (x + 0.097, 0, z + 0.1), (rot_x - 180, 0, 0))
    label("Lid (Top & Underside)", x, z - 0.045)
    # 5. Perspective View - Lid Off: ceainic deschis (se vede interiorul), capacul așezat alături pe podea
    x, z = 0.0, row_z[2]
    pv = pivot_at("PerspPivot", (x, 0, z), 27)
    instance(sheet, coll_pot, "PerspPot", (-0.065, 0.0, 0), (0, 0, -30), parent=pv)
    instance(sheet, coll_lid, "PerspLid", (0.128, -0.01, 0.0168), (0, 0, 24), parent=pv)
    bpy.context.view_layer.update()
    mw = pv.matrix_world
    m3 = mw.to_3x3()
    ground_shadow(shadows, mw @ Vector((-0.065, 0, 0)), m3 @ Vector((R0 * 1.2, 0, 0)), m3 @ Vector((0, R0 * 1.2, 0)))
    ground_shadow(shadows, mw @ Vector((0.125, -0.01, 0)), m3 @ Vector((0.08, 0, 0)), m3 @ Vector((0, 0.08, 0)), 0.3)
    label("Perspective View - Lid Off", x, z - 0.068)

    # cameră ortografică ușor de sus
    aspect = 1.2
    cam = bpy.data.objects.new("SheetCam", bpy.data.cameras.new("SheetCam"))
    sheet.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 1.17
    center = Vector((0.0, 0.0, 0.165))
    d = Vector((0, math.cos(math.radians(tilt)), -math.sin(math.radians(tilt))))
    cam.location = center - d * 3.0
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_end = 10
    scene.camera = cam

    # lumini moi de studio
    for name, loc, energy, size, color in (("Key", (-1.2, -1.6, 1.8), 110, 1.8, (1.0, 0.97, 0.93)),
                                          ("Fill", (1.5, -1.3, 0.9), 45, 2.2, (0.93, 0.96, 1.0)),
                                          ("Top", (0.0, 0.2, 2.2), 55, 2.5, (1.0, 1.0, 1.0)),
                                          ("Rim", (0.6, 1.8, 1.2), 50, 1.5, (1.0, 0.96, 0.94)),
                                          ("Glint", (-0.7, -2.2, 1.6), 18, 1.0, (1.0, 1.0, 1.0))):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy
        ld.size = size
        ld.color = color
        lo = bpy.data.objects.new(name, ld)
        sheet.objects.link(lo)
        lo.location = loc
        lo.rotation_euler = (Vector((0, 0, 0.1)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()

    world = scene.world or bpy.data.worlds.new("SheetWorld")
    scene.world = world
    if not getattr(world, "node_tree", None):
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (*srgb_to_lin(BG_SRGB), 1.0)
    bg.inputs["Strength"].default_value = 0.6

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    try:
        scene.cycles.use_denoising = True
    except Exception:
        pass
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = -0.3
    scene.render.resolution_x = width
    scene.render.resolution_y = int(width * aspect)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    tmp = os.path.splitext(out_path)[0] + "_rgba.png"
    scene.render.filepath = tmp
    bpy.ops.render.render(write_still=True)
    composite_on_bg(tmp, out_path, project_shadows(scene, cam, shadows))
    try:
        os.remove(tmp)
    except OSError:
        pass
    print("[MindThePaws] planșa:", out_path)


def project_shadows(scene, cam, shadows):
    """Proiectează elipsele de umbră în pixeli: (centru, matricea 2x2 a axelor, intensitate)."""
    from bpy_extras.object_utils import world_to_camera_view
    W, H = scene.render.resolution_x, scene.render.resolution_y

    def px(p):
        v = world_to_camera_view(scene, cam, p)
        return (v.x * W, v.y * H)

    out = []
    for c, a1, a2, s in shadows:
        c2 = px(c)
        p1 = px(c + a1)
        p2 = px(c + a2)
        out.append((c2, ((p1[0] - c2[0], p2[0] - c2[0]), (p1[1] - c2[1], p2[1] - c2[1])), s))
    return out


def composite_on_bg(src, dst, shadows=()):
    """Fundal neutru #C8C6C4 + umbre de contact moi (gaussiene, două straturi) + randarea deasupra."""
    import numpy as np
    img = bpy.data.images.load(src)
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)     # rândul 0 = jos
    rgb, a = px[..., :3], px[..., 3:4]
    bg = np.ones((h, w, 3), dtype=np.float32) * np.array(BG_SRGB, dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    shade = np.zeros((h, w), dtype=np.float32)
    for (cx, cy), M, s in shadows:
        Mi = np.linalg.inv(np.array(M, dtype=np.float64))
        dx, dy = xx - cx, yy - cy
        u = Mi[0, 0] * dx + Mi[0, 1] * dy
        v = Mi[1, 0] * dx + Mi[1, 1] * dy
        q = u * u + v * v
        soft = np.exp(-q / (2 * 0.55 ** 2)) * 0.55
        core = np.exp(-q / (2 * 0.32 ** 2)) * 0.6
        shade = np.maximum(shade, s * (soft + core))
    shade = np.clip(shade, 0, 0.6)[..., None]
    bg = bg * (1.0 - shade * np.array((0.62, 0.64, 0.68), dtype=np.float32))
    out = rgb * a + bg * (1.0 - a)
    res = np.concatenate([out, np.ones((h, w, 1), dtype=np.float32)], axis=2)
    o = bpy.data.images.new("Sheet", w, h, alpha=False)
    o.pixels = res.ravel().tolist()
    o.filepath_raw = dst
    o.file_format = "PNG"
    o.save()


def _select_only(objs, active):
    for o in list(bpy.data.objects):
        try:
            o.select_set(False)
        except (RuntimeError, AttributeError):
            pass
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active


def _tris(me):
    return sum(len(pl.vertices) - 2 for pl in me.polygons)


def _make_low(high, name, budget):
    """Copia „de joc”: mesh-ul evaluat, decimat la buget, cu aceeași poziție în lume ca originalul."""
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(high.evaluated_get(dg))
    me.name = name
    low = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(low)
    low.matrix_world = high.matrix_world.copy()
    n = _tris(me)
    if n > budget:
        mod = low.modifiers.new("Decimate", "DECIMATE")
        mod.ratio = budget / n
        mod.use_collapse_triangulate = True
        dg = bpy.context.evaluated_depsgraph_get()
        new_me = bpy.data.meshes.new_from_object(low.evaluated_get(dg))
        low.modifiers.remove(mod)
        old = low.data
        low.data = new_me
        bpy.data.meshes.remove(old)
        new_me.name = name
    for pl in low.data.polygons:
        pl.use_smooth = True
    print("[MindThePaws]", name, "triunghiuri:", n, "→", _tris(low.data))
    return low


def _unwrap(low):
    _select_only([low], low)
    for uv in list(low.data.uv_layers):
        low.data.uv_layers.remove(uv)
    low.data.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(55), island_margin=0.003, area_weight=0.0, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode="OBJECT")


def _bake_color(high, low, size, png_path, cage=0.0015, ray=0.003, ao=True):
    """Coace culoarea finală a materialelor procedurale (pistrui, crăpelniță, murdărie, pete, tușe) pe o textură."""
    img = bpy.data.images.new(os.path.splitext(os.path.basename(png_path))[0], size, size, alpha=False)
    img.generated_color = (0.85, 0.8, 0.72, 1.0)
    mat = bpy.data.materials.new("M_" + low.name)
    if not getattr(mat, "node_tree", None):
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.22              # glazură
    nt.nodes.active = tex
    low.data.materials.clear()
    low.data.materials.append(mat)
    # copia de joc stă exact peste original: AO-ul („murdăria din adâncituri”) trebuie să vadă doar originalul,
    # altfel totul pare „adâncitură” și textura iese maro
    for slot in high.material_slots:
        if slot.material and slot.material.node_tree:
            pb = slot.material.node_tree.nodes.get("Principled BSDF")
            if pb is not None:                     # culoarea „curată”, fără glazură/translucență (jocul pune luciul separat)
                for inp, val in (("Coat Weight", 0.0), ("Subsurface Weight", 0.0), ("Specular IOR Level", 0.5)):
                    if inp in pb.inputs:
                        pb.inputs[inp].default_value = val
            for nd in slot.material.node_tree.nodes:
                if nd.type == "AMBIENT_OCCLUSION":
                    nd.only_local = True
                    # în modelul de joc petalele au grosime și se suprapun: AO doar pe adâncituri reale
                    nd.inputs["Distance"].default_value = min(nd.inputs["Distance"].default_value, 0.005) if ao else 1e-6
    for attr in ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_shadow", "visible_volume_scatter"):
        if hasattr(low, attr):
            setattr(low, attr, False)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    bk = scene.render.bake
    bk.use_pass_direct = False
    bk.use_pass_indirect = False
    bk.use_pass_color = True
    bk.margin = 8
    _select_only([high, low], low)
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, use_selected_to_active=True,
                        cage_extrusion=cage, max_ray_distance=ray, margin=8)
    os.makedirs(os.path.dirname(png_path), exist_ok=True)
    img.filepath_raw = png_path
    img.file_format = "PNG"
    img.save()
    print("[MindThePaws] textură:", png_path)
    return img


def export_game_model(pot, lid, path, tex_dir=None):
    """Modelul pentru joc (cheia „kettle”): corpul + capacul separat („Lid”), decimate pentru Quest, cu textura
    procedurală „coaptă” într-o imagine (UV automat) și încorporată în FBX — se vede la fel ca în randări."""
    for coll in (pot.users_collection[0], lid.users_collection[0]):
        if coll.name not in bpy.context.scene.collection.children:
            bpy.context.scene.collection.children.link(coll)
    lid.location = (0, 0, RIM_Z)
    bpy.context.view_layer.update()
    tex_dir = tex_dir or os.path.dirname(os.path.abspath(path))     # lângă model, în Resources: jocul le pune din cod
    tex_dir = os.path.abspath(tex_dir)
    pot.name, lid.name = "FairyTeapot_Body_high", "Lid_high"
    lows = []
    for high, name, size, key in ((pot, "FairyTeapot_Body", 2048, "body"), (lid, "Lid", 1024, "lid")):
        low = _make_low(high, name, GAME_TRIS.get(name, 20000))
        _unwrap(low)
        same = len(low.data.polygons) == len(high.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.polygons)
        # piesele subțiri și suprapuse (petale, ușa): razele de „coacere” trebuie să fie foarte scurte,
        # altfel nimeresc petala vecină sau spatele ușii
        _bake_color(high, low, size, os.path.join(tex_dir, "kettle_" + key + "_basecolor.png"),
                    cage=0.0003 if same else 0.0012, ray=0.0006 if same else 0.0025, ao=(key != "lid"))
        lows.append(low)
    root = bpy.data.objects.new("Kettle", None)
    bpy.context.scene.collection.objects.link(root)
    for low in lows:
        mw = low.matrix_world.copy()
        low.parent = root
        low.matrix_world = mw
    for o in (pot, lid):
        o.hide_render = True
        o.hide_set(True)
    bpy.context.view_layer.update()
    _select_only([root] + lows, root)
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"EMPTY", "MESH"},
                             apply_unit_scale=True, apply_scale_options="FBX_SCALE_ALL",
                             axis_forward="-Z", axis_up="Y", bake_space_transform=True,
                             use_mesh_modifiers=True, mesh_smooth_type="FACE", bake_anim=False,
                             path_mode="STRIP", embed_textures=False)
    print("[MindThePaws] exportat:", path)


def main():
    o = parse_args()
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    coll_pot = bpy.data.collections.new("FairyTeapot")
    coll_lid = bpy.data.collections.new("FairyTeapot_Lid")
    if o["export"] and not o["sheet"]:
        global GAME_SHEET_THICKNESS
        GAME_SHEET_THICKNESS = 0.0014
    pot, lid = build_teapot(coll_pot, coll_lid)
    for k in ("sheet", "save", "export"):
        if o[k]:
            o[k] = os.path.abspath(o[k])
    if o["sheet"]:
        os.makedirs(os.path.dirname(os.path.abspath(o["sheet"])), exist_ok=True)
        build_sheet(coll_pot, coll_lid, o["sheet"], o["samples"], o["width"])
    else:
        bpy.context.scene.collection.children.link(coll_pot)
        bpy.context.scene.collection.children.link(coll_lid)
        lid.location = (0, 0, RIM_Z)
    if o["export"]:
        export_game_model(pot, lid, o["export"])
    if o["save"]:
        bpy.ops.wm.save_as_mainfile(filepath=o["save"])
    print("[MindThePaws] gata: ceainicul-căsuță al lui Lumi")


if __name__ == "__main__":
    main()
