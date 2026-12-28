"""Sung words out of little blocks, and things built from coloured blocks. For Blender, beside filmkit.py:

    import sys; sys.path[:0] = [r"<blender-film>/scripts", r"<song-film>/scripts"]
    from filmkit import *; from songkit import *
    L = letters("voice/letters.json")                 # every sung word: word, start, end, line, rows
    word3d(L[0], (0, 2, 2.4), high=.6, mat=wood("#c23b4a"))       # stands there while it is sung, seen from -y
    cubes({(0, 0, 0): "#d33", (1, 0, 0): "#fff"}, .1, at=(0, 0, 0))      # one mesh, any number of blocks
"""
import json
import random

import bpy



def letters(path="voice/letters.json", begin=0.0, end=1e9):
    """Words sung between two seconds of the film, with their times counted from `begin`."""
    return [{**x, "start": x["start"] - begin, "end": x["end"] - begin} for x in json.load(open(path, encoding="utf-8"))["words"] if x["end"] > begin and x["start"] < end]


def _nodes():
    g = bpy.data.node_groups.get("BlockWord")
    if g:
        return g
    g = bpy.data.node_groups.new("BlockWord", "GeometryNodeTree")
    for name, kind, io in (("Geometry", "NodeSocketGeometry", "INPUT"), ("Start", "NodeSocketFloat", "INPUT"), ("End", "NodeSocketFloat", "INPUT"), ("Block", "NodeSocketFloat", "INPUT"), ("Burst", "NodeSocketFloat", "INPUT"), ("Material", "NodeSocketMaterial", "INPUT"), ("Geometry", "NodeSocketGeometry", "OUTPUT")):
        g.interface.new_socket(name=name, in_out=io, socket_type=kind)
    n, l = g.nodes, g.links
    i, o, sec = n.new("NodeGroupInput"), n.new("NodeGroupOutput"), n.new("GeometryNodeInputSceneTime")

    def attr(name, kind):
        a = n.new("GeometryNodeInputNamedAttribute"); a.data_type = kind; a.inputs["Name"].default_value = name
        return a.outputs["Attribute"]

    def m(op, a, b=None, c=None):
        x = n.new("ShaderNodeMath"); x.operation = op
        for k, v in enumerate((a, b, c)):
            if v is not None:
                x.inputs[k].default_value = v if isinstance(v, (int, float)) else 0
                if not isinstance(v, (int, float)):
                    l.new(v, x.inputs[k])
        return x.outputs[0]

    def soft(v):
        x = n.new("ShaderNodeMapRange"); x.interpolation_type = "SMOOTHSTEP"; l.new(v, x.inputs[0]); return x.outputs[0]
    order, t = attr("order", "FLOAT"), sec.outputs["Seconds"]
    into = soft(m("DIVIDE", m("SUBTRACT", m("SUBTRACT", t, i.outputs["Start"]), m("MULTIPLY", order, .16)), .12))
    out = soft(m("DIVIDE", m("SUBTRACT", m("ADD", i.outputs["End"], m("MULTIPLY", order, .22)), t), .28))
    here = m("MINIMUM", into, out)
    fly = n.new("ShaderNodeVectorMath"); fly.operation = "SCALE"; l.new(attr("fly", "FLOAT_VECTOR"), fly.inputs[0]); l.new(m("MULTIPLY", m("SUBTRACT", 1, here), i.outputs["Burst"]), fly.inputs["Scale"])
    put = n.new("GeometryNodeSetPosition"); l.new(i.outputs["Geometry"], put.inputs["Geometry"]); l.new(fly.outputs[0], put.inputs["Offset"])
    cube, inst = n.new("GeometryNodeMeshCube"), n.new("GeometryNodeInstanceOnPoints")
    size = n.new("ShaderNodeCombineXYZ"); [l.new(i.outputs["Block"], size.inputs[k]) for k in range(3)]; l.new(size.outputs[0], cube.inputs["Size"])
    mat = n.new("GeometryNodeSetMaterial"); l.new(cube.outputs["Mesh"], mat.inputs["Geometry"]); l.new(i.outputs["Material"], mat.inputs["Material"])
    l.new(put.outputs[0], inst.inputs["Points"]); l.new(mat.outputs[0], inst.inputs["Instance"])
    scale = n.new("ShaderNodeCombineXYZ"); [l.new(here, scale.inputs[k]) for k in range(3)]; l.new(scale.outputs[0], inst.inputs["Scale"])
    l.new(inst.outputs[0], o.inputs[0])
    return g


def word3d(word, at=(0, 0, 2), high=.6, mat=None, turn=0.0, deep=3, burst=.45, wide=None, stay=.25, early=.05, seed=1):
    """One sung word out of blocks, its middle at `at`, read from the side of smaller y. It builds itself when it is sung and bursts afterwards.
    high: metres; wide: never wider than this; turn: degrees around the upright axis; stay: seconds it stands longer; burst: metres the blocks fly."""
    rows = word["rows"]
    cell = high / max(12, len(rows))
    if wide:
        cell = min(cell, wide / len(rows[0]))
    rnd, pts, order, fly = random.Random(f"{seed}{word['word']}{word['start']}"), [], [], []
    for y, row in enumerate(rows):
        for x, v in enumerate(row):
            for z in range(deep if v == "1" else 0):
                pts.append(((x - (len(row) - 1) / 2) * cell, (z - (deep - 1) / 2) * cell, ((len(rows) - 1) / 2 - y) * cell))
                order.append(x / len(row) * .7 + rnd.random() * .3)
                fly += [rnd.uniform(-1, 1), rnd.uniform(-1, .2), rnd.uniform(-.3, 1.2)]
    me = bpy.data.meshes.new("Word"); me.from_pydata(pts, [], [])
    me.attributes.new("order", "FLOAT", "POINT").data.foreach_set("value", order)
    me.attributes.new("fly", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", fly)
    o = bpy.data.objects.new("Word " + word["word"], me); bpy.context.scene.collection.objects.link(o)
    o.location, o.rotation_euler[2] = at, turn * 3.14159265 / 180
    mod, g = o.modifiers.new("Blocks", "NODES"), _nodes(); mod.node_group = g
    vals = {"Start": max(-1.0, word["start"] - early), "End": word["end"] + stay, "Block": cell * .97, "Burst": burst, "Material": mat}
    for s in g.interface.items_tree:
        if s.in_out == "INPUT" and s.name in vals:
            if hasattr(mod, "properties"):             # Blender 5.2 and later
                getattr(mod.properties.inputs, s.identifier).value = vals[s.name]
            else:
                mod[s.identifier] = vals[s.name]
    return o


def cubes(cells, size=.1, at=(0, 0, 0), name="Blocks", mats=None, gap=0.0, make=None):
    """{(x, y, z): colour} as ONE mesh, inner faces left out. colour: "#rrggbb" or a material. make: colour -> material (default: matt)."""
    from filmkit import material
    make = make or (lambda c: material(c, rough=.75, bump=0, vary=.12))
    mats, slots, V, F, M, h = dict(mats or {}), [], [], [], [], .5 * (1 - gap)
    sides = (((1, 0, 0), ((1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1))), ((-1, 0, 0), ((-1, 1, -1), (-1, -1, -1), (-1, -1, 1), (-1, 1, 1))), ((0, 1, 0), ((1, 1, -1), (-1, 1, -1), (-1, 1, 1), (1, 1, 1))),
             ((0, -1, 0), ((-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1))), ((0, 0, 1), ((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1))), ((0, 0, -1), ((-1, 1, -1), (1, 1, -1), (1, -1, -1), (-1, -1, -1))))
    for (x, y, z), c in cells.items():
        if c not in slots:
            slots.append(c)
        for (dx, dy, dz), quad in sides:
            if not gap and (x + dx, y + dy, z + dz) in cells:
                continue
            F.append(tuple(range(len(V), len(V) + 4))); M.append(slots.index(c))
            V += [((x + a * h) * size, (y + b * h) * size, (z + d * h) * size) for a, b, d in quad]
    me = bpy.data.meshes.new(name); me.from_pydata(V, [], F)
    for c in slots:
        if c not in mats:
            mats[c] = make(c) if isinstance(c, str) else c
        me.materials.append(mats[c])
    me.polygons.foreach_set("material_index", M); me.update()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); o.location = at
    return o


def before_camera(cam, word, away=4.0, x=0.0, y=.22, share=.62, fps=60, times=None, **k):
    """word3d placed where the camera looks while the word is sung, turned to it and inside the picture. The camera's path must be keyed already.
    away: metres in front of the lens; x, y: -1 to 1, left to right and bottom to top of the picture; share: of the picture's width it fills."""
    from mathutils import Matrix, Vector
    sc = bpy.context.scene
    now = sc.frame_current
    sc.frame_set(max(1, round((word["start"] + min(word["end"], word["start"] + .8)) / 2 * fps) + 1))
    m = cam.matrix_world.copy(); f = cam.data.view_frame(scene=sc)      # the corners of the picture, one metre-ish away
    sc.frame_set(now)
    half_w, half_h, deep = max(abs(v.x) for v in f), max(abs(v.y) for v in f), abs(f[0].z)
    half_w, half_h = half_w / deep * away, half_h / deep * away
    rows, wide = word["rows"], share * 2 * half_w
    high = min(wide / len(rows[0]) * max(12, len(rows)), .2 * 2 * half_h)      # short words do not become giants
    room = max(0.0, half_w * .92 - min(wide, high / max(12, len(rows)) * len(rows[0])) / 2)
    at = m @ Vector((max(-room, min(room, x * half_w)), y * half_h, -away))
    o = word3d({**word, "start": times[0], "end": times[1]} if times else word, (0, 0, 0), high=high, wide=wide, **k)
    o.matrix_world = Matrix.Translation(at) @ m.to_3x3().normalized().to_4x4() @ Matrix.Rotation(-1.5707963, 4, "X")
    return o


# -- the look ------------------------------------------------------------------
def look(kind="day", haze_at=60, sky_top=None, sky_low=None, clouds=9, stars=160, sun_from=-40, seed=4):
    """Clear, warm, saturated colours as in a toy world: day, evening, night or white (nothing but white: for beginnings, ends and changes). After film(); use it instead of sky().
    haze_at: metres after which everything pales into the horizon."""
    import math

    from filmkit import material
    sc, rnd = bpy.context.scene, random.Random(seed)
    top, low, sun, power, fill = {"day": ("#4f8fe0", "#cfe6fb", "#fff0d8", 4.2, .75), "evening": ("#5a55a8", "#ffb27a", "#ffb070", 3.4, .6), "night": ("#070b24", "#23285c", "#a9bcff", .7, .45), "white": ("#ffffff", "#ffffff", "#ffffff", 2.4, 1.0)}[kind]
    top, low = sky_top or top, sky_low or low
    for t in ("Khronos PBR Neutral", "Standard"):
        try:
            sc.view_settings.view_transform = t
            break
        except TypeError:
            continue
    sc.view_settings.look, sc.view_settings.exposure = "None", 0
    from filmkit import rgb
    w = bpy.data.worlds.new("Toy " + kind); sc.world = w; w.use_nodes = True
    n, l = w.node_tree.nodes, w.node_tree.links; n.clear()
    geo, sep, ramp, bg, out = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeSeparateXYZ"), n.new("ShaderNodeValToRGB"), n.new("ShaderNodeBackground"), n.new("ShaderNodeOutputWorld")
    l.new(geo.outputs["Generated"], sep.inputs[0]); l.new(sep.outputs["Z"], ramp.inputs[0]); l.new(ramp.outputs[0], bg.inputs[0]); l.new(bg.outputs[0], out.inputs[0])
    four = lambda c: (*tuple(rgb(c))[:3], 1)      # noqa: E731
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = .02, four(low), .45, four(top)
    path, dim, mix = n.new("ShaderNodeLightPath"), n.new("ShaderNodeBackground"), n.new("ShaderNodeMixShader")      # seen at full strength, lights the shadows a little less
    l.new(ramp.outputs[0], dim.inputs[0]); dim.inputs[1].default_value = fill
    l.new(path.outputs["Is Camera Ray"], mix.inputs[0]); l.new(dim.outputs[0], mix.inputs[1]); l.new(bg.outputs[0], mix.inputs[2]); l.new(mix.outputs[0], out.inputs[0])
    s = bpy.data.lights.new("Sun", "SUN"); s.energy, s.color, s.angle = power, four(sun)[:3], .03
    o = bpy.data.objects.new("Sun", s); sc.collection.objects.link(o); o.rotation_euler = (math.radians(48), 0, math.radians(sun_from))
    if kind in ("day", "evening"):
        for _ in range(clouds):
            c, wide = {}, rnd.randint(5, 9)
            for x in range(wide):
                for y in range(3):
                    for z in range(1 + (1 <= x < wide - 1) + (2 <= x < wide - 3 and y == 1)):
                        c[x, y, z] = "cloud"
            a, r = rnd.uniform(0, 2 * math.pi), rnd.uniform(45, 85)
            cubes(c, rnd.uniform(1.1, 2.0), at=(r * math.sin(a), r * math.cos(a), rnd.uniform(17, 34)), name="Cloud", mats={"cloud": material("#ffffff" if kind == "day" else "#ffd9c4", rough=1, bump=0, vary=0, emit=.35)})
    if kind == "night":
        m = material("#ffffff", emit=3, vary=0)
        for _ in range(stars):
            a, h = rnd.uniform(0, 2 * math.pi), rnd.uniform(.05, 1.4)
            cubes({(0, 0, 0): "star"}, rnd.uniform(.18, .4), at=(80 * math.cos(h) * math.sin(a), 80 * math.cos(h) * math.cos(a), 80 * math.sin(h)), name="Star", mats={"star": m})
    return four(low), haze_at


def far_pale(low, haze_at=60, near=8):
    """Everything in the scene pales into the colour of the horizon with distance. Call it LAST, when all things are there: far_pale(*look(...))."""
    for m in bpy.data.materials:
        if not m.use_nodes or m.get("pale") or m.name.startswith(("cloud", "star")):
            continue
        n, l = m.node_tree.nodes, m.node_tree.links
        out = next((x for x in n if x.type == "OUTPUT_MATERIAL" and x.inputs[0].links), None)
        if out is None:
            continue
        cam, far, mix, em = n.new("ShaderNodeCameraData"), n.new("ShaderNodeMapRange"), n.new("ShaderNodeMixShader"), n.new("ShaderNodeEmission")
        far.inputs[1].default_value, far.inputs[2].default_value, far.inputs[4].default_value = near, haze_at, .85
        em.inputs[0].default_value = low
        l.new(cam.outputs["View Distance"], far.inputs[0]); l.new(far.outputs[0], mix.inputs[0]); l.new(out.inputs[0].links[0].from_socket, mix.inputs[1]); l.new(em.outputs[0], mix.inputs[2]); l.new(mix.outputs[0], out.inputs[0])
        m["pale"] = True


# -- the camera: rest, rush, rest ------------------------------------------------
def travel(stops, lens=26, drift=.1, roll=5, shutter=.6, name="Camera"):
    """The one camera of a song film. It RESTS (drifting slowly) while something is sung or happens, then RUSHES to the next place in .4 to 1 s, blurred, and settles softly.
    stops: [(arrive, leave, where the camera is, what it looks at) or (..., via)], seconds of the film in order; via: a point the rush to THIS stop bends through (a doorway, over a roof).
    drift: how far it creeps towards the thing while resting (part of the distance; negative: away). Returns the camera; it is the scene's camera already."""
    import math

    from mathutils import Quaternion, Vector
    sc, V = bpy.context.scene, Vector
    fps = sc.render.fps
    cam = bpy.data.objects.new(name, bpy.data.cameras.new(name)); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.lens, cam.data.clip_start, cam.data.clip_end, cam.rotation_mode = lens, .03, 5000, "QUATERNION"
    sc.render.use_motion_blur, sc.render.motion_blur_shutter = True, shutter
    for a, b in zip(stops, stops[1:]):
        if not .25 <= b[0] - a[1] <= 1.3:
            print(f"travel: the rush from {a[1]:.2f} to {b[0]:.2f} s takes {b[0] - a[1]:.2f} s; .4 to 1 s is right")
    for s in stops:
        if s[1] - s[0] > 2.8 or s[1] < s[0]:
            print(f"travel: the rest from {s[0]:.2f} to {s[1]:.2f} s is {s[1] - s[0]:.2f} s; .5 to 2.2 s is right")
    rest = sum(s[1] - s[0] for s in stops) / max(.01, stops[-1][1] - stops[0][0])
    print(f"travel: {len(stops)} stops, resting {rest * 100:.0f} percent of the time (45 to 65 is right), {len(stops) / max(.01, stops[-1][1]) * 10:.1f} stops in 10 s (5 to 7 is right)")

    def at(s, u):
        a, to = V(s[2]), V(s[3])
        way = to - a; aside = way.cross(V((0, 0, 1)))                          # it creeps closer and swings a little to the side: never quite still
        aside = aside.normalized() * way.length * .045 * math.sin(u * math.pi * .5 + s[0]) if aside.length > .01 else V((0, 0, 0))
        return a + way * drift * u + aside, to
    keys, last = [], None
    for f in range(1, round(stops[-1][1] * fps) + 2):
        t, lean = (f - 1) / fps, 0.0
        n = max((i for i, s in enumerate(stops) if s[0] <= t), default=0)
        s = stops[n]
        if t <= s[1] or n == len(stops) - 1:
            p, to = at(s, max(0, min(1, (t - s[0]) / max(.01, s[1] - s[0]))))
        else:
            z = stops[n + 1]
            u = ((t - s[1]) / max(.01, z[0] - s[1])) ** .85                  # quick away, soft arrival
            e = u * u * u * (u * (u * 6 - 15) + 10)
            (p0, t0), (p1, t1) = at(s, 1), at(z, 0)
            p, to = p0.lerp(p1, e), t0.lerp(t1, e)
            if len(z) > 4 and z[4] is not None:                               # through the point `via`, half way
                p = p + (V(z[4]) - p0.lerp(p1, .5)) * 4 * e * (1 - e)
            side = (t1 - p1).cross(t0 - p0).z
            lean = math.radians(roll) * math.sin(math.pi * e) * (1 if side >= 0 else -1)
        q = (to - p).to_track_quat("-Z", "Y") @ Quaternion((0, 0, 1), lean)
        if last is not None and q.dot(last) < 0:
            q = -q
        last = q
        keys.append((f, p.copy(), q))
    for f, p, q in keys:
        cam.location, cam.rotation_quaternion = p, q
        cam.keyframe_insert("location", frame=f); cam.keyframe_insert("rotation_quaternion", frame=f)
    cam["stops"] = [x for s in stops for x in s[:2]]
    return cam


def stand(cam, words, mat, until=None, **k):
    """All sung words, each where the camera looks when it is sung. It stands until the camera has left (as in the reference), then bursts. mat: a material or a function (word) -> material."""
    st, out, sc = list(cam["stops"]), [], bpy.context.scene
    fps = sc.render.fps
    for n, w in enumerate(words):
        rest = next(((a, b) for a, b in zip(st[::2], st[1::2]) if a - .7 <= w["start"] < b), None)
        w = dict(w)
        see = w["start"]
        if rest:
            see = max(w["start"], rest[0]) + .02                              # sung in a rush: it stands ready where the camera arrives
            w["end"] = max(w["end"], rest[1])
        after = [x["start"] for x in words[n + 1:n + 2]]
        if after and after[0] < w["end"] and not k.get("x"):
            w["end"] = max(w["start"] + .35, after[0] - .05)                   # one place, one word at a time; give x and y yourself to pile words up
        out.append(before_camera(cam, {**w, "start": see, "end": see + .02}, fps=fps, mat=mat(w) if callable(mat) else mat, times=(w["start"], until or w["end"]), **k))
    return out


# -- things that build up and burst, block by block --------------------------------
def build(cells, size=.1, at=(0, 0, 0), start=-1.0, end=1e6, burst=.6, slow=1.0, wave="z", make=None, name="Build"):
    """{(x, y, z): colour} that flies together block by block from `start` and bursts at `end`: a nest into a house, a house into a cage. Two of them at one spot (end of one = start of the other) are a change.
    wave: x, y, z (from one side) or "out" (from the middle). slow: 1 = about .3 s, 3 = about 1 s. At most some 20,000 blocks; what never changes is cheaper with cubes()."""
    from filmkit import material
    make, by, rnd = make or (lambda c: material(c, rough=.75, bump=0, vary=.12)), {}, random.Random(7)
    for p, c in cells.items():
        if all((p[0] + a, p[1] + b, p[2] + d) in cells for a, b, d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))):
            continue                                                          # never seen
        by.setdefault(c, []).append(p)
    mid = [sum(p[k] for p in cells) / len(cells) for k in range(3)]
    far = lambda p: sum((p[k] - mid[k]) ** 2 for k in range(3)) ** .5 if wave == "out" else p["xyz".index(wave)]      # noqa: E731
    lo, hi = min(map(far, cells)), max(map(far, cells))
    root = bpy.data.objects.new(name, None); bpy.context.scene.collection.objects.link(root); root.location = at
    for c, ps in by.items():
        me = bpy.data.meshes.new(name); me.from_pydata([(x * size, y * size, z * size) for x, y, z in ps], [], [])
        me.attributes.new("order", "FLOAT", "POINT").data.foreach_set("value", [((far(p) - lo) / max(.001, hi - lo) * .75 + rnd.random() * .25) * slow * 2 for p in ps])
        me.attributes.new("fly", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", [v for p in ps for v in ((p[0] - mid[0]) * size + rnd.uniform(-.6, .6), (p[1] - mid[1]) * size + rnd.uniform(-.6, .6), (p[2] - mid[2]) * size + rnd.uniform(-.2, 1))])
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); o.parent = root
        _on(o, start, end, size * .98, burst, make(c) if isinstance(c, str) else c)
    return root


def _on(o, start, end, block, burst, mat):
    mod, g = o.modifiers.new("Blocks", "NODES"), _nodes(); mod.node_group = g
    vals = {"Start": start, "End": end, "Block": block, "Burst": burst, "Material": mat}
    for s in g.interface.items_tree:
        if s.in_out == "INPUT" and s.name in vals:
            if hasattr(mod, "properties"):
                getattr(mod.properties.inputs, s.identifier).value = vals[s.name]
            else:
                mod[s.identifier] = vals[s.name]


# -- people out of blocks ------------------------------------------------------------
def blockman(at=(0, 0, 0), high=1.7, facing=0, skin="#b87a55", hair="#2a1a14", top="#a8283a", sleeves=None, legs="#8a7f74", shoes="#3a2a22", long_hair=False, dress=None, glasses=False, name="Person"):
    """A person with a big block head and a face in pixels, looking towards smaller y. Everything hangs together and turns at its joint.
    p["parts"]: head, body, arm_l, arm_r, leg_l, leg_r. See act, step, face. dress: colour, a long skirt instead of trousers."""
    c = high / 34                                                             # the size of one block
    part = lambda n: bpy.data.objects[root["parts"][n]]      # noqa: E731
    root = bpy.data.objects.new(name, None); bpy.context.scene.collection.objects.link(root)
    root.location, root.rotation_euler[2], root["parts"] = at, facing * 3.14159265 / 180, {}
    box = lambda x, y, z, col: {(a, b, d): col for a in range(*x) for b in range(*y) for d in range(*z)}      # noqa: E731

    def add(n, cells, pivot, to=None):
        o = cubes(cells, c, name=f"{name} {n}"); o.parent = part(to) if to else root; o.location = [v * c for v in pivot]
        root["parts"] = {**dict(root["parts"]), n: o.name}
        return o
    sleeves = sleeves or top
    add("body", box((-4, 4), (-2, 3), (0, 10), top), (.5, 0, 10))
    head = box((-6, 6), (-5, 6), (0, 12), skin)
    for x, y, z in list(head):
        if z > 9 or y > 1 and z > 1 or (x in (-6, 5) and z > 4 and y > -3) or (z > 7 and x in (-6, 5)):
            head[x, y, z] = hair
    if long_hair:
        head.update(box((-6, 6), (5, 7), (-6, 10), hair))
    add("head", head, (0, 0, 10.4), "body")
    for s, n in ((-1, "l"), (1, "r")):
        arm = box((-1, 2), (-1, 2), (-9, 1), sleeves); arm.update(box((-1, 2), (-1, 2), (-11, -8), skin))
        add("arm_" + n, arm, (s * 5.6 - .5, 0, 9), "body")
        leg = box((-1, 2), (-1, 2), (-9, 1), dress or legs); leg.update(box((-1, 2), (-2, 2), (-10, -8), shoes))
        add("leg_" + n, leg, (s * 2 - .5 + .5, 0, 10))
    if dress:
        skirt = {}
        for z in range(-9, 1):
            r = 4 + (-z) // 4
            skirt.update(box((-r, r), (-2 - (-z) // 5, 3 + (-z) // 5), (z, z + 1), dress if z != -8 else "#e8c060"))
        add("skirt", skirt, (0, 0, 0), "body")

    def pixels(n, cells, y=-5.6):
        o = cubes({(x, 0, z): col for (x, z), col in cells.items()}, c, name=f"{name} {n}"); o.parent = part("head"); o.location = (0, y * c, 0); o.scale[1] = .35
        root["parts"] = {**dict(root["parts"]), n: o.name}
        return o
    dark, white, red = "#1c1412", "#f6f1ea", "#a8323a"
    eyes = {}
    for x0 in (-4, 2):
        eyes.update({(x0, 5): white, (x0 + 1, 5): dark, (x0, 6): white, (x0 + 1, 6): dark})
    pixels("eyes", eyes)
    pixels("shut", {(x, 5): dark for x in (-4, -3, 2, 3)})
    pixels("smile", {(-2, 3): red, (-1, 2): red, (0, 2): red, (1, 3): red})
    pixels("laugh", {**{(x, 3): white for x in range(-3, 3)}, **{(x, 2): red for x in range(-2, 2)}})
    pixels("sad", {(-2, 2): red, (-1, 3): red, (0, 3): red, (1, 2): red})
    pixels("open", {(-1, 2): red, (0, 2): red, (-1, 3): red, (0, 3): red})
    if glasses:
        g = {(x, z): dark for x0 in (-5, 1) for x in range(x0, x0 + 4) for z in range(4, 8) if x in (x0, x0 + 3) or z in (4, 7)}; g[-1, 6] = g[0, 6] = dark
        pixels("glasses", g, -6)
    face(root, 0, "smile")
    return root


def _part(p, n): return bpy.data.objects[p["parts"][n]]


def _keys(o, path, frame, kind=None):
    o.keyframe_insert(path, frame=frame)
    if kind and o.animation_data and o.animation_data.action:
        from filmkit import curves
        for cu in curves(o):
            for k in cu.keyframe_points:
                if abs(k.co[0] - frame) < .01 and cu.data_path == path:
                    k.interpolation = kind


def face(p, sec, mood="smile", eyes=True):
    """smile, laugh, sad or open (sings, is amazed) from this second on; eyes=False: shut."""
    f = sec * bpy.context.scene.render.fps + 1
    for n in ("smile", "laugh", "sad", "open", "eyes", "shut"):
        o, on = _part(p, n), n == mood or n == "eyes" and eyes or n == "shut" and not eyes
        o.scale = (1, .35, 1) if on else (0, 0, 0)
        _keys(o, "scale", f, "CONSTANT")


def blinks(p, *seconds):
    """Shuts the eyes for a moment. Call it after all face() of this person."""
    fps = bpy.context.scene.render.fps
    for s in seconds:
        for d, on in ((0, False), (.12, True)):
            for n, yes in (("eyes", on), ("shut", not on)):
                o = _part(p, n); o.scale = (1, .35, 1) if yes else (0, 0, 0); _keys(o, "scale", (s + d) * fps + 1, "CONSTANT")


def act(p, sec, quick=.22, **turn):
    """Take a pose, quickly and with a small swing over it: act(p, 3.2, arm_r=(-150, 0, 20), head=(0, 0, 25), body=(8, 0, 0)). Degrees around x (forward and back: an arm at -90 points ahead), y (aside), z (turn).
    It stands in the old pose until `sec`. Give each arm, head and body something every second or so."""
    import math
    fps = bpy.context.scene.render.fps
    for n, deg in turn.items():
        o = _part(p, n)
        old, new = tuple(o.rotation_euler), [math.radians(v) for v in deg]
        for t, v in ((sec, old), (sec + quick, [b + (b - a) * .12 for a, b in zip(old, new)]), (sec + quick * 1.7, new)):
            o.rotation_euler = v; o.keyframe_insert("rotation_euler", frame=t * fps + 1)


def step(p, path, begin, end, hop=.05, pace=5.0):
    """Walk (hop=.05) or run and jump (hop=.2) along [(x, y, z), ...] between two seconds, legs and arms swinging, looking where it goes."""
    import math

    from mathutils import Vector
    fps, pts = bpy.context.scene.render.fps, [Vector(q) for q in path]
    p.keyframe_insert("rotation_euler", frame=max(0, begin - .15) * fps + 1); p.keyframe_insert("location", frame=max(0, begin - .15) * fps + 1)
    for f in range(round(begin * fps), round(end * fps) + 1, 3):
        u = (f / fps - begin) / max(.01, end - begin); e = u * u * (3 - 2 * u) * (len(pts) - 1); k = min(int(e), len(pts) - 2)
        a, b = pts[k], pts[k + 1]; w = (f / fps - begin) * pace * 2
        still = min(1, u * 8, (1 - u) * 8)
        p.location = a.lerp(b, e - k) + Vector((0, 0, abs(math.sin(w)) * hop * still))
        p.rotation_euler[2] = math.atan2((b - a).x, -(b - a).y)
        p.keyframe_insert("location", frame=f + 1); p.keyframe_insert("rotation_euler", frame=f + 1)
        for n, s in (("leg_l", 1), ("leg_r", -1), ("arm_l", -1), ("arm_r", 1)):
            o = _part(p, n); o.rotation_euler[0] = math.sin(w) * .7 * s * still; o.keyframe_insert("rotation_euler", frame=f + 1)


def confetti(at, sec, colours=("#e8559a", "#f7a8c8", "#4f9a3a"), many=250, size=.06, far=4.0, last=1.4, seed=3):
    """A burst of petals or blocks that also flies past the camera: for the big beat, and to hide a change of place."""
    rnd, fps = random.Random(seed), bpy.context.scene.render.fps
    from filmkit import material
    for c in colours:
        o = cubes({(0, 0, 0): c}, size, name="Petal", mats={c: material(c, rough=.7, bump=0)})
        for _ in range(many // len(colours)):
            q = bpy.data.objects.new("Petal", o.data); bpy.context.scene.collection.objects.link(q)
            d = [rnd.gauss(0, 1) for _ in range(3)]; r = far * rnd.uniform(.4, 1) / max(.2, sum(v * v for v in d) ** .5)
            for t, k, z in ((sec, 0, 0), (sec + last * .35, .75, 1), (sec + last, 1, 0)):
                q.location = [at[i] + d[i] * r * k - (.5 * k if i == 2 else 0) for i in range(3)]; q.scale = (z or (.01 if k else 1),) * 3; q.rotation_euler = [v * k * 5 for v in d]
                for w in ("location", "scale", "rotation_euler"):
                    q.keyframe_insert(w, frame=t * fps + 1)
            q.scale = (0, 0, 0); q.keyframe_insert("scale", frame=max(0, sec * fps))
        o.hide_render = True
