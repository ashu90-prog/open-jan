"""Building blocks for films in Blender (5.x), all from code. Units are metres, z is up, times are seconds.

    from filmkit import *
    film(8, fps=60, size=(1920, 1080), seed=3)
    sky("dusk"); ground(200, stone())
    p = person((0, 0, 0), robe=cloth("#b3541e")); pose(p, 0, arm_r=(80, 20)); pose(p, 2, arm_r=(130, 60))
    camera([(0, (6, -9, 1.6), (0, 0, 1.2)), (8, (3, -5, 1.4), (0, 0, 1.3))], lens=50, focus=(0, 0, 1.2), fstop=2)
"""
import math
import random

import bpy
import bmesh
from mathutils import Vector, noise as N

S = bpy.context.scene
rnd = random.Random(1)


# -- the film -----------------------------------------------------------------
def film(seconds, fps=60, size=(1920, 1080), seed=1, tone="ACES 2.0", exposure=0.0, render="eevee", quality=48):
    """Empties the file and sets length, size, colour and renderer."""
    global S
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = bpy.context.scene
    rnd.seed(seed)
    S.render.fps, S.frame_start, S.frame_end = fps, 1, round(seconds * fps)
    S.render.resolution_x, S.render.resolution_y = size
    S.world = bpy.data.worlds.new("World")
    v = S.view_settings
    for name in (tone, "ACES 1.3", "AgX"):                        # ACES filmic tone mapping: bright lights roll off instead of burning out
        try: v.view_transform = name; break
        except TypeError: print("KIT not available here:", name)
    v.exposure = exposure
    S.render.use_motion_blur = True
    S.render.motion_blur_shutter = .4
    engine(render); samples(quality)


def engine(name):
    ids = [i.identifier for i in S.render.bl_rna.properties["engine"].enum_items]
    want = "CYCLES" if name == "cycles" else next((i for i in ids if "EEVEE" in i), ids[0])
    S.render.engine = want
    if want == "CYCLES":
        S.cycles.device = "GPU" if device() != "processor" else "CPU"
        S.cycles.use_denoising = True
        S.cycles.max_bounces = 6
        S.render.use_persistent_data = True
    else:
        for k, x in dict(use_raytracing=True, use_shadows=True, volumetric_tile_size="8", volumetric_samples=48, use_volumetric_shadows=True).items():
            if hasattr(S.eevee, k):
                try: setattr(S.eevee, k, x)
                except TypeError: pass


def samples(n):
    S.cycles.samples = n
    if hasattr(S.eevee, "taa_render_samples"): S.eevee.taa_render_samples = n


def device():
    """Switches the graphics card on for Cycles and names it."""
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
            try: pr.compute_device_type = kind
            except TypeError: continue
            pr.get_devices()
            got = [d for d in pr.devices if d.type == kind]
            if got:
                for d in pr.devices: d.use = d.type == kind
                return got[0].name
    except (KeyError, AttributeError):
        pass
    return "processor"


def fr(sec): return sec * S.render.fps + 1


def rgb(c):
    """'#c84' or '#cc8844' or (r, g, b) as linear light."""
    if not isinstance(c, str): return (*c[:3], 1)
    c = c.lstrip("#"); c = "".join(x * 2 for x in c) if len(c) == 3 else c
    f = lambda v: v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
    return (*[f(int(c[i:i + 2], 16) / 255) for i in (0, 2, 4)], 1)


def curves(o):
    """The keyframe curves of an object, in old and new Blender."""
    ad = o.animation_data
    if not ad or not ad.action: return []
    if hasattr(ad.action, "fcurves"): return list(ad.action.fcurves)
    return [c for l in ad.action.layers for st in l.strips for b in st.channelbags for c in b.fcurves]


def ease(o, kind="BEZIER"):
    for c in curves(o):
        for k in c.keyframe_points:
            k.interpolation = kind
            if kind == "BEZIER": k.handle_left_type = k.handle_right_type = "AUTO_CLAMPED"


def move(o, keys, kind="BEZIER"):
    """keys: [(second, location or None, rotation in degrees or None, scale or None)]"""
    for k in keys:
        sec, loc, rot, size = (*k, None, None, None)[:4]
        if loc is not None: o.location = loc; o.keyframe_insert("location", frame=fr(sec))
        if rot is not None: o.rotation_euler = [math.radians(a) for a in rot]; o.keyframe_insert("rotation_euler", frame=fr(sec))
        if size is not None: o.scale = (size,) * 3 if isinstance(size, (int, float)) else size; o.keyframe_insert("scale", frame=fr(sec))
    ease(o, kind)
    return o


# -- camera -------------------------------------------------------------------
def camera(keys, lens=35, focus=None, fstop=None, shake=0.0, name="Camera"):
    """keys: [(second, where, looks at)]. focus: a point or an object. shake: metres, .01 is a calm hand."""
    cam = bpy.data.objects.new(name, bpy.data.cameras.new(name)); S.collection.objects.link(cam)
    aim = bpy.data.objects.new(name + " aim", None); S.collection.objects.link(aim)
    aim.hide_render = True
    for sec, at, to in keys:
        cam.location = at; cam.keyframe_insert("location", frame=fr(sec))
        aim.location = to; aim.keyframe_insert("location", frame=fr(sec))
    ease(cam); ease(aim)
    c = cam.constraints.new("TRACK_TO"); c.target, c.track_axis, c.up_axis = aim, "TRACK_NEGATIVE_Z", "UP_Y"
    cam.data.lens, cam.data.clip_end = lens, 5000
    if fstop:
        cam.data.dof.use_dof, cam.data.dof.aperture_fstop = True, fstop
        if focus is None or not hasattr(focus, "location"):
            e = bpy.data.objects.new(name + " focus", None); S.collection.objects.link(e); e.location = focus or keys[-1][2]; focus = e
        cam.data.dof.focus_object = focus
    if shake:
        for i in range(3):
            d = cam.driver_add("delta_location", i).driver
            d.expression = f"{shake}*(sin(frame*{.071 + .013 * i}+{i * 2})+.5*sin(frame*{.17 + .02 * i}+{i}))"
    if S.camera is None: S.camera = cam
    return cam


def cut(sec, cam):
    """From this second on the film is seen through this camera."""
    m = S.timeline_markers.new(f"cut {sec}", frame=round(fr(sec))); m.camera = cam


# -- light ----------------------------------------------------------------------
def _nodes(tree): tree.nodes.clear(); return tree.nodes, tree.links


SKIES = {"day": ("#4f94de", "#d3e6f5", 1.5, 42, "#fff1dc", 5.5), "golden": ("#4a74b8", "#ffc98a", 1.0, 12, "#ffc080", 5.0), "dusk": ("#1b2f66", "#e8a583", .5, 4, "#ffa070", 1.1),
         "night": ("#03050d", "#101a33", .22, 35, "#8fb0ff", .22), "overcast": ("#8d99a6", "#c9d0d6", .9, 60, "#ffffff", .8), "studio": ("#17181b", "#2a2c31", .5, 50, "#ffffff", 0)}


def sky(kind="day", sun_from=-40, strength=1.0, stars=None, soft=1.5, fill=None, clouds=None):
    """Colours from top to horizon, and a sun or moon. sun_from: degrees around, 0 is behind the scene (+y), 180 behind the camera.
    soft: width of the sun in degrees, so shadows are sharp at the foot and soft far away (.5 hard noon, 1.5 normal, 6 thin cloud).
    fill: how much light the sky gives, 0 to 1, without changing how it looks. Shadows too pale: fill=.4. Never darken the sky itself for that, a dark sky turns morning into evening.
    clouds: 0 to 1, thin drifting clouds (by itself .35 by day and .3 in golden light)."""
    top, low, power, high, tint, sun = SKIES[kind]
    S.world.use_nodes = True
    n, l = _nodes(S.world.node_tree)
    geo, sep, ramp, bg, out = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeSeparateXYZ"), n.new("ShaderNodeValToRGB"), n.new("ShaderNodeBackground"), n.new("ShaderNodeOutputWorld")
    l.new(geo.outputs["Generated"], sep.inputs[0]); l.new(sep.outputs["Z"], ramp.inputs[0]); l.new(ramp.outputs[0], bg.inputs[0]); l.new(bg.outputs[0], out.inputs[0])
    e = ramp.color_ramp.elements
    e[0].position, e[0].color, e[1].position, e[1].color = 0, rgb(low), .55, rgb(top)
    m = ramp.color_ramp.elements.new(.16); a, b = rgb(low), rgb(top); m.color = [x * .45 + y * .55 for x, y in zip(a, b)]
    bg.inputs[1].default_value = power * strength; bg.name = "Seen sky"; seen = ramp.outputs[0]
    clouds = {"day": .35, "golden": .3}.get(kind, 0) if clouds is None else clouds
    if clouds:                                                   # noise on a flat ceiling far above, thinned out towards the horizon
        div, up, com, t, cr, lift, amt, mix = (n.new("ShaderNode" + k) for k in ("VectorMath", "Math", "CombineXYZ", "TexNoise", "MapRange", "MapRange", "Math", "Mix"))
        up.operation, up.inputs[1].default_value = "ADD", .18; l.new(sep.outputs["Z"], up.inputs[0])
        for i in range(3): l.new(up.outputs[0], com.inputs[i])
        div.operation = "DIVIDE"; l.new(geo.outputs["Generated"], div.inputs[0]); l.new(com.outputs[0], div.inputs[1]); l.new(div.outputs[0], t.inputs["Vector"])
        t.noise_dimensions = "4D"; t.inputs["Scale"].default_value, t.inputs["Detail"].default_value, t.inputs["Distortion"].default_value = 1.3, 7, .35
        t.inputs["W"].driver_add("default_value").driver.expression = f"frame*{.024 / S.render.fps:.6f}"
        for q, a_, b_ in ((cr, .62 - .25 * clouds, .80 - .15 * clouds), (lift, .02, .22)):
            q.interpolation_type = "SMOOTHSTEP"; q.inputs["From Min"].default_value, q.inputs["From Max"].default_value = a_, b_
        l.new(t.outputs[0], cr.inputs[0]); l.new(sep.outputs["Z"], lift.inputs[0]); amt.operation = "MULTIPLY"; l.new(cr.outputs[0], amt.inputs[0]); l.new(lift.outputs[0], amt.inputs[1])
        mix.data_type = "RGBA"; C = [i for i in mix.inputs if i.type == "RGBA"]; l.new(amt.outputs[0], mix.inputs["Factor"]); l.new(seen, C[0]); C[1].default_value = [min(1, .35 + .75 * x) for x in rgb(low)[:3]] + [1]
        seen = next(o for o in mix.outputs if o.type == "RGBA"); l.new(seen, bg.inputs[0])
    if fill is not None:                                         # the camera sees one sky, the scene is lit by a weaker one
        path, dim, two = n.new("ShaderNodeLightPath"), n.new("ShaderNodeBackground"), n.new("ShaderNodeMixShader"); dim.name = "Sky light"
        l.new(ramp.outputs[0], dim.inputs[0]); dim.inputs[1].default_value = power * strength * fill
        l.new(path.outputs["Is Camera Ray"], two.inputs[0]); l.new(dim.outputs[0], two.inputs[1]); l.new(bg.outputs[0], two.inputs[2]); l.new(two.outputs[0], out.inputs[0])
    if stars if stars is not None else kind == "night":
        v, c, add = n.new("ShaderNodeTexVoronoi"), n.new("ShaderNodeValToRGB"), n.new("ShaderNodeMix")
        v.inputs["Scale"].default_value = 160; add.data_type, add.blend_type = "RGBA", "ADD"; add.inputs["Factor"].default_value = 1
        l.new(geo.outputs["Generated"], v.inputs["Vector"]); l.new(v.outputs["Distance"], c.inputs[0])
        c.color_ramp.elements[0].color, c.color_ramp.elements[1].position, c.color_ramp.elements[1].color = (3, 3, 3.4, 1), .06, (0, 0, 0, 1)
        A = [i for i in add.inputs if i.type == "RGBA"]; l.new(seen, A[0]); l.new(c.outputs[0], A[1]); l.new(next(o for o in add.outputs if o.type == "RGBA"), bg.inputs[0])
    if sun:
        o = light("SUN", (0, 0, 50), sun * strength, tint, size=math.radians(soft))
        r, h = math.radians(sun_from), math.radians(high)
        d = Vector((math.sin(r) * math.cos(h), math.cos(r) * math.cos(h), math.sin(h)))
        o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        return o


def light(kind, at, power, color="#ffffff", size=1.0, to=None, flicker=0.0):
    """kind: POINT AREA SPOT SUN. Power in watts (sun: 1 to 5). flicker .3 for a flame."""
    d = bpy.data.lights.new(kind.title(), kind); o = bpy.data.objects.new(kind.title(), d); S.collection.objects.link(o)
    o.location, d.energy, d.color = at, power, rgb(color)[:3]
    if kind == "SUN": d.angle = size
    elif kind == "AREA": d.size = size
    else: d.shadow_soft_size = size
    if to is not None: o.rotation_euler = (Vector(at) - Vector(to)).to_track_quat("Z", "Y").to_euler()
    if flicker:
        p = rnd.uniform(0, 99)
        d.driver_add("energy").driver.expression = f"{power}*(1+{flicker}*(.5*sin(frame*.9+{p:.1f})+.3*sin(frame*2.3+{p * 2:.1f})+.2*sin(frame*.31+{p:.1f})))"
    return o


def haze(density=.01, size=(80, 80, 14), at=(0, 0, 7), color="#ffffff", patchy=0.0):
    """Air one can see: light gets rays and far things get pale. .003 clear evening, .02 smoke. Thickest at the ground, gone at the top and the sides, so the box itself is never seen."""
    o = box(size, at, None); o.name = "Haze"; m = bpy.data.materials.new("Haze"); m.use_nodes = True; n, l = _nodes(m.node_tree)
    v, out = n.new("ShaderNodeVolumePrincipled"), n.new("ShaderNodeOutputMaterial"); l.new(v.outputs[0], out.inputs["Volume"])
    v.inputs["Color"].default_value, v.inputs["Density"].default_value, v.inputs["Anisotropy"].default_value = rgb(color), density, .45
    g, s, up, dens = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeSeparateXYZ"), n.new("ShaderNodeMapRange"), n.new("ShaderNodeMath"); dens.operation = "MULTIPLY"
    l.new(g.outputs["Object"], s.inputs[0]); l.new(s.outputs["Z"], up.inputs[0]); up.interpolation_type = "SMOOTHSTEP"
    for k, x in {"From Min": -size[2] / 2, "From Max": size[2] / 2, "To Min": 1.6, "To Max": 0}.items(): up.inputs[k].default_value = x
    last = up.outputs[0]
    for axis, wide in (("X", size[0]), ("Y", size[1])):
        f, a, w = n.new("ShaderNodeMapRange"), n.new("ShaderNodeMath"), n.new("ShaderNodeMath"); a.operation, w.operation = "ABSOLUTE", "MULTIPLY"; f.interpolation_type = "SMOOTHSTEP"
        for k, x in {"From Min": wide * .3, "From Max": wide * .5, "To Min": 1, "To Max": 0}.items(): f.inputs[k].default_value = x
        l.new(s.outputs[axis], a.inputs[0]); l.new(a.outputs[0], f.inputs[0]); l.new(f.outputs[0], w.inputs[0]); l.new(last, w.inputs[1]); last = w.outputs[0]
    l.new(last, dens.inputs[0]); dens.inputs[1].default_value = density; l.new(dens.outputs[0], v.inputs["Density"])
    if patchy:
        t, r = n.new("ShaderNodeTexNoise"), n.new("ShaderNodeMapRange"); t.inputs["Scale"].default_value = patchy; t.noise_dimensions = "4D"
        t.inputs["W"].driver_add("default_value").driver.expression = f"frame*{.1 / S.render.fps:.5f}"
        r.inputs["From Min"].default_value, r.inputs["To Max"].default_value = .42, density * 3; l.new(g.outputs["Object"], t.inputs["Vector"]); l.new(t.outputs[0], r.inputs[0]); l.new(r.outputs[0], dens.inputs[1])
    o.data.materials.append(m)
    return o


def glow(strength=.5, threshold=1.0, size=.6):
    """Bright things bleed a little light, as in a real lens."""
    try:
        t = bpy.data.node_groups.new("Glow", "CompositorNodeTree")
        t.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        a, g, b = t.nodes.new("CompositorNodeRLayers"), t.nodes.new("CompositorNodeGlare"), t.nodes.new("NodeGroupOutput")
        for k, x in dict(Type="Bloom", Threshold=threshold, Strength=strength, Size=size, Quality="High").items():
            if k in g.inputs:
                try: g.inputs[k].default_value = x
                except (TypeError, ValueError): pass
        t.links.new(a.outputs["Image"], g.inputs["Image"]); t.links.new(g.outputs["Image"], b.inputs[0])
        S.compositing_node_group = t; S.render.use_compositing = True
        return True
    except Exception as e:                      # the film is fine without it
        print("KIT no glow in this Blender:", e); return False


# -- surfaces --------------------------------------------------------------------
def material(color="#888888", rough=.6, metal=0.0, bump=0.0, scale=6.0, vary=.15, emit=0.0, glass=0.0, sheen=0.0, coat=0.0, skin=0.0, rough_map=.12, ao=.6, ao_size=.25, rim=0.0, rim_color="#ffd9b0", weave=0.0, skin_size=.012, name="Material"):
    """One physical surface. bump = depth of small unevenness, vary = how much the colour wanders, scale = size of both (higher is finer).
    Always procedural noise in three octaves of size: colour, height (bump = normal mapping) and a roughness map (rough_map = how much the shine wanders).
    The dents get shallower as the grain gets finer, as in nature. weave = threads per metre / 100 for cloth (4 to 8), only worth it in close shots.
    ao = ambient occlusion, dark where surfaces meet, ao_size metres wide (.05 for small things, .25 people and furniture, 1 houses). rim = Fresnel rim light at the edges. skin = subsurface scattering (skin, wax, leaves, marble, fruit), skin_size = how many metres the light travels inside (.012 a real face, a tenth of the thickness for big blocky heads, wax or leaves)."""
    m = bpy.data.materials.new(name); m.use_nodes = True; n, l = _nodes(m.node_tree)
    b, out = n.new("ShaderNodeBsdfPrincipled"), n.new("ShaderNodeOutputMaterial"); l.new(b.outputs[0], out.inputs[0])
    c = rgb(color)
    put = {"Base Color": c, "Roughness": rough, "Metallic": metal, "Transmission Weight": glass, "Sheen Weight": sheen, "Coat Weight": coat, "Subsurface Weight": skin}
    if skin: put |= {"Subsurface Radius": (1.0, .35, .18), "Subsurface Scale": skin_size}
    if emit: put |= {"Emission Color": c, "Emission Strength": emit}
    for k, x in put.items():
        if k in b.inputs: b.inputs[k].default_value = x
    if vary or bump:
        g, t = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeTexNoise"); t.inputs["Scale"].default_value, t.inputs["Detail"].default_value = scale, 8
        l.new(g.outputs["Object"], t.inputs["Vector"])
        if vary:
            r = n.new("ShaderNodeValToRGB"); e = r.color_ramp.elements; e[0].position, e[1].position = .3, .7
            e[0].color, e[1].color = (*[x * (1 - vary) for x in c[:3]], 1), (*[min(1, x * (1 + vary)) for x in c[:3]], 1); l.new(t.outputs[0], r.inputs[0]); l.new(r.outputs[0], b.inputs["Base Color"])
        if bump:
            fine, two = n.new("ShaderNodeTexNoise"), n.new("ShaderNodeMath"); fine.inputs["Scale"].default_value, fine.inputs["Detail"].default_value = scale * 7, 4; l.new(g.outputs["Object"], fine.inputs["Vector"])
            two.operation = "MULTIPLY_ADD"; two.inputs[1].default_value = .3; l.new(fine.outputs[0], two.inputs[0]); l.new(t.outputs[0], two.inputs[2])
            u = n.new("ShaderNodeBump"); u.inputs["Strength"].default_value, u.inputs["Distance"].default_value = min(1, bump * 2), bump * .5 / max(5, scale); l.new(two.outputs[0], u.inputs["Height"]); l.new(u.outputs[0], b.inputs["Normal"])
        if rough_map and not glass:
            q, a = n.new("ShaderNodeTexNoise"), n.new("ShaderNodeMapRange"); q.inputs["Scale"].default_value, q.inputs["Detail"].default_value = scale * 2.3, 5; l.new(g.outputs["Object"], q.inputs["Vector"])
            a.inputs["From Min"].default_value, a.inputs["From Max"].default_value, a.inputs["To Min"].default_value, a.inputs["To Max"].default_value = .3, .7, max(.02, rough - rough_map), min(1, rough + rough_map); l.new(q.outputs[0], a.inputs[0]); l.new(a.outputs[0], b.inputs["Roughness"])
    if weave:                                                    # two sets of threads crossing
        g, last = n.new("ShaderNodeTexCoord"), None
        for d in "XYZ":
            w = n.new("ShaderNodeTexWave"); w.bands_direction = d; w.inputs["Scale"].default_value, w.inputs["Distortion"].default_value = weave * 100 / 6.283, .6; l.new(g.outputs["Object"], w.inputs["Vector"])
            if last: j = n.new("ShaderNodeMath"); j.operation = "ADD"; l.new(last, j.inputs[0]); l.new(w.outputs["Fac"], j.inputs[1]); last = j.outputs[0]
            else: last = w.outputs["Fac"]
        u = n.new("ShaderNodeBump"); u.inputs["Strength"].default_value, u.inputs["Distance"].default_value = .35, .15 / (weave * 100); l.new(last, u.inputs["Height"])
        if b.inputs["Normal"].links: l.new(b.inputs["Normal"].links[0].from_socket, u.inputs["Normal"])
        l.new(u.outputs[0], b.inputs["Normal"])
    if ao and not glass and not emit:
        o, x = n.new("ShaderNodeAmbientOcclusion"), n.new("ShaderNodeMix"); x.data_type, x.blend_type = "RGBA", "MULTIPLY"; x.inputs["Factor"].default_value = ao; o.inputs["Distance"].default_value = ao_size
        A = [i for i in x.inputs if i.type == "RGBA"]; src = b.inputs["Base Color"].links[0].from_socket if b.inputs["Base Color"].links else None
        if src: l.new(src, A[0])
        else: A[0].default_value = c
        deep = n.new("ShaderNodeMath"); deep.operation, deep.inputs[1].default_value = "POWER", 3; l.new(o.outputs["AO"], deep.inputs[0]); l.new(deep.outputs[0], A[1])       # EEVEE gives only .7 in a corner; the power makes it seen
        l.new(next(i for i in x.outputs if i.type == "RGBA"), b.inputs["Base Color"])
    if rim:
        w, cube, pw = n.new("ShaderNodeLayerWeight"), n.new("ShaderNodeMath"), n.new("ShaderNodeMath"); w.inputs["Blend"].default_value = .5; pw.operation = "MULTIPLY"; pw.inputs[1].default_value = rim
        cube.operation, cube.inputs[1].default_value = "POWER", 3; l.new(w.outputs["Facing"], cube.inputs[0]); l.new(cube.outputs[0], pw.inputs[0])       # (1 - n.v)^3: nothing on faces turned to the camera l.new(pw.outputs[0], b.inputs["Emission Strength"]); b.inputs["Emission Color"].default_value = rgb(rim_color)
    return m


def caustics(o, strength=.35, scale=1.6, color="#dff3ff", speed=1.0, level=None, reach=1.5):
    """Dancing nets of light that water throws on a wall, a hull or the bottom of a pool. o: an object; its material gets the pattern (its own copy).
    level: height of the water; the light fades out within reach metres of it. Always give it, or the net covers the whole object and looks like veins in marble."""
    m = o.data.materials[0].copy(); o.data.materials[0] = m; n, l = m.node_tree.nodes, m.node_tree.links
    b = next(x for x in n if x.type == "BSDF_PRINCIPLED"); geo, last = n.new("ShaderNodeNewGeometry"), None
    for k, v in ((1, .021), (1.37, -.017)):                       # two nets sliding over each other; where both are bright, light gathers
        w, d, t, p = n.new("ShaderNodeTexNoise"), n.new("ShaderNodeMix"), n.new("ShaderNodeTexVoronoi"), n.new("ShaderNodeMath"); d.data_type = "RGBA"; d.blend_type = "ADD"; d.inputs["Factor"].default_value = .35
        w.noise_dimensions = t.voronoi_dimensions = "4D"; w.inputs["Scale"].default_value = 1.1 * scale; t.feature = "DISTANCE_TO_EDGE"; t.inputs["Scale"].default_value = scale * k
        for z in (w, t): z.inputs["W"].driver_add("default_value").driver.expression = f"frame*{v * speed * 24 / S.render.fps:.5f}"
        A = [i for i in d.inputs if i.type == "RGBA"]; l.new(geo.outputs["Position"], w.inputs["Vector"]); l.new(geo.outputs["Position"], A[0]); l.new(w.outputs["Color"], A[1]); l.new(next(i for i in d.outputs if i.type == "RGBA"), t.inputs["Vector"])
        e = n.new("ShaderNodeMapRange"); e.inputs["From Min"].default_value, e.inputs["From Max"].default_value, e.inputs["To Min"].default_value, e.inputs["To Max"].default_value = 0, .3, 1, 0; e.interpolation_type = "SMOOTHERSTEP"; l.new(t.outputs["Distance"], e.inputs[0])
        p.operation = "POWER"; p.inputs[1].default_value = 4; l.new(e.outputs[0], p.inputs[0])
        if last: j = n.new("ShaderNodeMath"); j.operation = "ADD"; l.new(last.outputs[0], j.inputs[0]); l.new(p.outputs[0], j.inputs[1]); last = j
        else: last = p
    pt, pr, gate = n.new("ShaderNodeTexNoise"), n.new("ShaderNodeMapRange"), n.new("ShaderNodeMath"); pt.noise_dimensions = "4D"; pt.inputs["Scale"].default_value = scale * .55; pt.inputs["W"].driver_add("default_value").driver.expression = f"frame*{.3 * speed / S.render.fps:.5f}"
    l.new(geo.outputs["Position"], pt.inputs["Vector"]); pr.interpolation_type = "SMOOTHSTEP"; pr.inputs["From Min"].default_value, pr.inputs["From Max"].default_value, pr.inputs["To Min"].default_value = .42, .62, .08
    l.new(pt.outputs[0], pr.inputs[0]); gate.operation = "MULTIPLY"; l.new(last.outputs[0], gate.inputs[0]); l.new(pr.outputs[0], gate.inputs[1]); last = gate
    f = n.new("ShaderNodeMath"); f.operation = "MULTIPLY"; f.inputs[1].default_value = strength; l.new(last.outputs[0], f.inputs[0]); had = b.inputs["Emission Strength"].links[0].from_socket if b.inputs["Emission Strength"].links else None
    if level is not None:
        s, a, h, k = n.new("ShaderNodeSeparateXYZ"), n.new("ShaderNodeMath"), n.new("ShaderNodeMapRange"), n.new("ShaderNodeMath"); a.operation, a.inputs[1].default_value = "SUBTRACT", level; q = n.new("ShaderNodeMath"); q.operation = "ABSOLUTE"
        l.new(geo.outputs["Position"], s.inputs[0]); l.new(s.outputs["Z"], a.inputs[0]); l.new(a.outputs[0], q.inputs[0]); l.new(q.outputs[0], h.inputs[0]); h.interpolation_type = "SMOOTHSTEP"
        h.inputs["From Max"].default_value, h.inputs["To Min"].default_value, h.inputs["To Max"].default_value = reach, 1, 0; k.operation = "MULTIPLY"; l.new(f.outputs[0], k.inputs[0]); l.new(h.outputs[0], k.inputs[1]); f = k
    if had: j = n.new("ShaderNodeMath"); j.operation = "ADD"; l.new(had, j.inputs[0]); l.new(f.outputs[0], j.inputs[1]); f = j           # a rim light stays
    l.new(f.outputs[0], b.inputs["Emission Strength"]); b.inputs["Emission Color"].default_value = rgb(color)
    return o


def mirror(size, at=(0, 0, 0), turn=(0, 0, 0)):
    """Planar reflection: a flat floor, lake or mirror shows the true scene, also what is outside the picture. EEVEE needs it, Cycles does it anyway."""
    p = bpy.data.lightprobes.new("Mirror", "PLANE"); o = bpy.data.objects.new("Mirror", p); S.collection.objects.link(o); o.location = at; o.rotation_euler = [math.radians(a) for a in turn]
    o.scale = (size / 2, size / 2, 1); p.influence_distance = .5
    return o


def picture(m, color=None, normal=None, roughness=None, scale=1.0):
    """Image files as colour, normal map and roughness map of a material (free ones: ambientCG, Poly Haven, both CC0)."""
    n, l = m.node_tree.nodes, m.node_tree.links; b = next(x for x in n if x.type == "BSDF_PRINCIPLED"); g, mp = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (scale,) * 3; l.new(g.outputs["Object"], mp.inputs[0])
    for file, slot in ((color, "Base Color"), (roughness, "Roughness"), (normal, "Normal")):
        if not file: continue
        t = n.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(str(file)); t.projection, t.projection_blend = "BOX", .3; l.new(mp.outputs[0], t.inputs[0])
        if slot != "Base Color": t.image.colorspace_settings.name = "Non-Color"
        if slot == "Normal": k = n.new("ShaderNodeNormalMap"); l.new(t.outputs[0], k.inputs["Color"]); l.new(k.outputs[0], b.inputs["Normal"])
        else: l.new(t.outputs[0], b.inputs[slot])
    return m


def stone(color="#8a7f70", **k): return material(color, **{"rough": .85, "bump": .35, "scale": 5, "vary": .3, "name": "Stone", **k})
def cloth(color="#b3541e", **k): return material(color, **{"rough": .9, "bump": .15, "scale": 14, "vary": .12, "sheen": .4, "weave": 3, "name": "Cloth", **k})
def brass(color="#c8963c", **k): return material(color, **{"rough": .28, "metal": 1, "bump": .05, "scale": 14, "name": "Brass", **k})
def steel(color="#b8bcc2", **k): return material(color, **{"rough": .3, "metal": 1, "vary": .05, "name": "Steel", **k})
def wood(color="#6b4426", **k): return material(color, **{"rough": .65, "bump": .2, "scale": 9, "vary": .35, "name": "Wood", **k})
def skin(color="#9a6a4a", **k): return material(color, **{"rough": .5, "skin": .35, "ao": .3, "vary": .06, "name": "Skin", **k})
def glass(color="#ffffff", **k): return material(color, **{"rough": .03, "glass": 1, "vary": 0, "name": "Glass", **k})
def shine(color="#ffb347", power=12, **k): return material(color, **{"emit": power, "vary": 0, "name": "Light", **k})
def plastic(color="#d33", **k): return material(color, **{"rough": .35, "coat": .3, "vary": 0, "name": "Plastic", **k})


def fire_mat(power=30):
    """A flame: white-yellow at the bottom, orange to clear at the top. For flame()."""
    m = bpy.data.materials.new("Flame"); m.use_nodes = True; n, l = _nodes(m.node_tree)
    g, s, r, e, tr, mix, out = (n.new("ShaderNode" + k) for k in ("TexCoord", "SeparateXYZ", "ValToRGB", "Emission", "BsdfTransparent", "MixShader", "OutputMaterial"))
    l.new(g.outputs["Generated"], s.inputs[0]); l.new(s.outputs["Z"], r.inputs[0]); l.new(r.outputs[0], e.inputs[0]); e.inputs[1].default_value = power
    q = r.color_ramp.elements; q[0].color, q[1].color = rgb("#ffd9a0"), rgb("#ff5a10"); q[1].position = .9
    f = n.new("ShaderNodeMapRange"); f.inputs["From Min"].default_value = .55; f.inputs["To Max"].default_value = .95; l.new(s.outputs["Z"], f.inputs[0])
    l.new(f.outputs[0], mix.inputs[0]); l.new(e.outputs[0], mix.inputs[1]); l.new(tr.outputs[0], mix.inputs[2]); l.new(mix.outputs[0], out.inputs[0])
    return m


# -- shapes ------------------------------------------------------------------------
def _add(name, bm, mat, at=(0, 0, 0), smooth=True, bevel=0.0, sub=0):
    me = bpy.data.meshes.new(name); bm.normal_update(); bm.to_mesh(me); bm.free()
    if smooth:
        for p in me.polygons: p.use_smooth = True
    o = bpy.data.objects.new(name, me); S.collection.objects.link(o); o.location = at
    if mat: me.materials.append(mat)
    if bevel: b = o.modifiers.new("Bevel", "BEVEL"); b.width, b.segments, b.limit_method = bevel, 3, "ANGLE"
    if sub: d = o.modifiers.new("Round", "SUBSURF"); d.levels = d.render_levels = sub
    return o


def box(size=(1, 1, 1), at=(0, 0, 0), mat=None, bevel=0.0, turn=0):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    o = _add("Box", bm, mat, at, bool(bevel), bevel); o.rotation_euler.z = math.radians(turn); return o


def ball(r=.5, at=(0, 0, 0), mat=None, squash=1.0):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=20, radius=r); bmesh.ops.scale(bm, vec=(1, 1, squash), verts=bm.verts); return _add("Ball", bm, mat, at)


def turned(profile, at=(0, 0, 0), mat=None, sides=48, lobes=0, deep=.12):
    """A shape turned on a lathe: vases, domes, towers, lamps, bowls. profile: [(radius, height)]. lobes: ribs around it, as on a temple tower or a pumpkin."""
    bm = bmesh.new(); rings = []
    for r, z in profile:
        rings.append([bm.verts.new((r * (1 + (deep * (abs(math.cos(lobes * a / 2)) - .5) if lobes else 0)) * math.cos(a), r * (1 + (deep * (abs(math.cos(lobes * a / 2)) - .5) if lobes else 0)) * math.sin(a), z)) for a in (2 * math.pi * i / sides for i in range(sides))])
    for a, b in zip(rings, rings[1:]):
        for i in range(sides): bm.faces.new((a[i], a[(i + 1) % sides], b[(i + 1) % sides], b[i]))
    for ring, flip in ((rings[0], True), (rings[-1], False)):
        bm.faces.new(ring[::-1] if flip else ring)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = _add("Turned", bm, mat, at)
    e = o.modifiers.new("Edges", "EDGE_SPLIT"); e.split_angle = math.radians(38)
    return o


def ground(size=100, mat=None, rough=0.0, at=(0, 0, 0), cells=120):
    """A floor or land; rough = height of the hills."""
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=cells if rough else 1, y_segments=cells if rough else 1, size=size / 2)
    for v in bm.verts:
        if rough: v.co.z = rough * N.fractal(v.co * (6 / size), 1.0, 2.0, 5)
    return _add("Ground", bm, mat or stone(), at)


def water(size=200, at=(0, 0, 0), color="#0b1f2a", waves=.5, speed=1.0, shallow=None):
    """Moving water that mirrors lights. waves: .2 a pond, .5 a river, 1.2 the sea. shallow: colour seen when looking down into it ("#3f8f8c" for a pond or fountain); without it small water looks like a black hole."""
    o = ground(size, None, at=at); m = bpy.data.materials.new("Water"); m.use_nodes = True; n, l = _nodes(m.node_tree); o.data.materials.clear(); o.data.materials.append(m)
    b, out, g = n.new("ShaderNodeBsdfPrincipled"), n.new("ShaderNodeOutputMaterial"), n.new("ShaderNodeTexCoord"); l.new(b.outputs[0], out.inputs[0])
    b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value, b.inputs["IOR"].default_value = rgb(color), .06, 1.33
    if shallow:
        w, x = n.new("ShaderNodeLayerWeight"), n.new("ShaderNodeMix"); w.inputs["Blend"].default_value = .5; x.data_type = "RGBA"; A = [i for i in x.inputs if i.type == "RGBA"]; A[0].default_value, A[1].default_value = rgb(shallow), rgb(color)
        l.new(w.outputs["Facing"], x.inputs["Factor"]); l.new(next(i for i in x.outputs if i.type == "RGBA"), b.inputs["Base Color"])
    last = None
    for scale, deep, v in ((.35, .5, .012), (1.6, .3, .02), (7, .1, .035)):
        mp, t, u = n.new("ShaderNodeMapping"), n.new("ShaderNodeTexNoise"), n.new("ShaderNodeBump"); mp.inputs["Scale"].default_value = (1, 1.9, 1)
        t.noise_dimensions = "4D"; t.inputs["Scale"].default_value, t.inputs["Detail"].default_value = scale, 3
        t.inputs["W"].driver_add("default_value").driver.expression = f"frame*{v * speed * 24 / S.render.fps:.6f}"
        l.new(g.outputs["Object"], mp.inputs[0]); l.new(mp.outputs[0], t.inputs["Vector"]); l.new(t.outputs[0], u.inputs["Height"])
        u.inputs["Strength"].default_value, u.inputs["Distance"].default_value = min(1, .6 * waves), deep * waves
        if last: l.new(last.outputs[0], u.inputs["Normal"])
        last = u
    l.new(last.outputs[0], b.inputs["Normal"])
    mirror(size, (at[0], at[1], at[2] + .001))
    return o


def flame(at, high=.09, mat=None, lamp=0.0, parent=None):
    """A living flame, with a light when lamp (watts) is given. Share one fire_mat() between many."""
    o = turned([(.001, 0), (.30, .12), (.36, .28), (.28, .5), (.14, .76), (.001, 1)], at, mat or fire_mat(), 12); o.name = "Flame"; o.scale = (high * .62, high * .62, high)
    o.modifiers.clear(); p = rnd.uniform(0, 99)
    o.driver_add("scale", 2).driver.expression = f"{high}*(1+.16*sin(frame*.8+{p:.1f})+.1*sin(frame*2.1+{p * 3:.1f}))"
    for i in (0, 1): o.driver_add("rotation_euler", i).driver.expression = f".13*sin(frame*.33+{p + i:.1f})+.06*sin(frame*1.3+{p:.1f})"
    if hasattr(o, "visible_shadow"): o.visible_shadow = False
    if parent: o.parent = parent
    if lamp:
        q = light("POINT", (at[0], at[1], at[2] + high * .6), lamp, "#ff9a3c", .03, flicker=.3); q.parent = parent
    return o


def copy(o, at, turn=0, size=1.0):
    """Another one of the same (with what hangs on it), sharing its mesh: thousands cost little."""
    new = o.copy(); S.collection.objects.link(new)
    if at is not None: new.location = at; new.rotation_euler.z = o.rotation_euler.z + math.radians(turn); new.scale = [x * size for x in o.scale]
    for c in o.children:
        k = copy(c, None); k.parent = new; k.matrix_parent_inverse = c.matrix_parent_inverse
    return new


def scatter(o, how_many, area, gap=0.0, size=(.8, 1.25), avoid=()):
    """Copies strewn over area ((x0, y0), (x1, y1)). avoid: [((x, y), radius)]."""
    (x0, y0), (x1, y1) = area; put, tries = [], 0
    while len(put) < how_many and tries < how_many * 30:
        tries += 1; p = Vector((rnd.uniform(x0, x1), rnd.uniform(y0, y1)))
        if any((p - Vector(q.location[:2])).length < gap for q in put[-400:]) or any((p - Vector(c)).length < r for c, r in avoid): continue
        put.append(copy(o, (p.x, p.y, o.location.z), rnd.uniform(0, 360), rnd.uniform(*size)))
    return put


def drift(o, speed=(.1, 0, 0), bob=.02):
    """Floats along and rocks, as on water."""
    p, base = rnd.uniform(0, 99), o.location.copy()
    for i in range(3):
        o.driver_add("location", i).driver.expression = f"{base[i]:.4f}+{speed[i] / S.render.fps:.6f}*frame" + (f"+{bob}*sin(frame*.07+{p:.1f})" if i == 2 else "")
    for i in (0, 1): o.driver_add("rotation_euler", i).driver.expression = f"{bob * 2.5:.3f}*sin(frame*.06+{p + i * 2:.1f})"
    return o


def words(text, at=(0, 0, 0), size=1.0, mat=None, deep=.04, font=None, face_camera=True):
    """Solid 3D letters, centred."""
    c = bpy.data.curves.new("Words", "FONT"); c.body, c.size, c.extrude, c.bevel_depth, c.align_x, c.align_y = text, size, deep, deep * .15, "CENTER", "CENTER"
    if font: c.font = bpy.data.fonts.load(font)
    o = bpy.data.objects.new("Words", c); S.collection.objects.link(o); o.location = at; c.materials.append(mat or brass())
    if face_camera: o.rotation_euler.x = math.pi / 2
    return o


# -- people ---------------------------------------------------------------------------
BONES = {"pelvis": (None, (0, 0, .53), (0, 0, .60)), "chest": ("pelvis", (0, 0, .60), (0, 0, .82)), "neck": ("chest", (0, 0, .82), (0, 0, .88)), "head": ("neck", (0, 0, .88), (0, 0, 1.0))}
for _s, _x in (("r", -1), ("l", 1)):
    BONES |= {f"arm_{_s}": ("chest", (.105 * _x, 0, .81), (.125 * _x, 0, .635)), f"fore_{_s}": (f"arm_{_s}", (.125 * _x, 0, .635), (.135 * _x, 0, .485)), f"hand_{_s}": (f"fore_{_s}", (.135 * _x, 0, .485), (.138 * _x, 0, .42)),
              f"leg_{_s}": ("pelvis", (.052 * _x, 0, .53), (.055 * _x, 0, .285)), f"shin_{_s}": (f"leg_{_s}", (.055 * _x, 0, .285), (.055 * _x, 0, .045)), f"foot_{_s}": (f"shin_{_s}", (.055 * _x, 0, .045), (.055 * _x, -.10, .012))}
THICK = {"pelvis": (.078, .083), "chest": (.080, .096), "neck": (.030, .030), "head": (.0, .0), "arm": (.034, .027), "fore": (.027, .019), "hand": (.020, .016), "leg": (.053, .038), "shin": (.037, .023), "foot": (.024, .020)}


def _limb(bm, a, b, r0, r1, flat=1.0, n=14, steps=6):
    """A rounded tapered limb between two points."""
    a, b = Vector(a), Vector(b); d = (b - a); L = d.length; q = d.to_track_quat("Z", "Y"); rings = []
    for i in range(steps + 5):
        if i < 3: t, k = -r0 * math.cos(i * math.pi / 6) / L * .9, math.sin(i * math.pi / 6 + .12)
        elif i > steps + 1: j = steps + 4 - i; t, k = 1 + r1 * math.cos(j * math.pi / 6) / L * .9, math.sin(j * math.pi / 6 + .12)
        else: t, k = (i - 2) / steps, 1
        r = (r0 + (r1 - r0) * min(1, max(0, t))) * k * (1 + .10 * math.sin(math.pi * min(1, max(0, t))))
        rings.append([bm.verts.new(a + d * t + q @ Vector((r * math.cos(x), r * flat * math.sin(x), 0))) for x in (2 * math.pi * m / n for m in range(n))])
    for u, v in zip(rings, rings[1:]):
        for m in range(n): bm.faces.new((u[m], u[(m + 1) % n], v[(m + 1) % n], v[m]))
    bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])


def person(at=(0, 0, 0), high=1.72, facing=0, robe=None, top=None, legs=None, body=None, hair=None, shoes=None, wide=1.0):
    """A jointed person facing the camera side (-y) at 0 degrees. Give robe (long skirt or dhoti, with bare or covered chest), or top and legs.
    Returns the root; move and turn it, and bend the joints with pose()."""
    body, hair = body or skin(), hair or material("#14100d", .5, vary=.2, scale=40, bump=.2, name="Hair")
    root = bpy.data.objects.new("Person", None); S.collection.objects.link(root); root.location = at; root.rotation_euler.z = math.radians(facing); root.hide_render = True
    root["joints"] = {}; made = {}; shoes = shoes or (body if robe else material("#241c18", .45, name="Shoes"))
    for name, (up, a, b) in BONES.items():
        kind = name.split("_")[0]; r0, r1 = THICK[kind]; bm = bmesh.new(); A, B = Vector(a) * high, Vector(b) * high; rel = B - A
        if kind == "head":
            bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=20, radius=1)
            for v in bm.verts:
                x, y, z = v.co; jaw = 1 - .28 * max(0, -z) ** 1.3
                v.co = Vector((x * .047 * jaw, y * .056 * (1 - .10 * max(0, -z)) - .004, z * .067 + .062)) * high
            nose = bmesh.ops.create_cone(bm, segments=8, radius1=.010 * high, radius2=.004 * high, depth=.03 * high, cap_ends=True)["verts"]
            for v in nose: v.co += Vector((0, -.057, .057)) * high
            for sx in (-1, 1):
                for v in bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=8, radius=.012 * high)["verts"]: v.co = Vector((v.co.x * .45 + sx * .047 * high, v.co.y * .8, v.co.z * 1.3 + .058 * high))
        elif kind == "hand":
            _limb(bm, (0, 0, 0), rel * .55, r0 * high * .95, r1 * high * 1.1, .5, 10, 3)
            sx = 1 if name.endswith("r") else -1
            for f in range(4): _limb(bm, rel * .5 + Vector((0, (f - 1.5) * .0085, 0)) * high, rel * (1.12 - .08 * abs(f - 1.4)) + Vector((0, (f - 1.5) * .010, 0)) * high, .0052 * high, .0042 * high, 1, 7, 3)
            _limb(bm, rel * .15 + Vector((0, -.012, 0)) * high, rel * .7 + Vector((sx * .004, -.030, 0)) * high, .0062 * high, .0045 * high, 1, 7, 3)
        else:
            _limb(bm, (0, 0, 0), rel, r0 * high * wide, r1 * high * wide, .68 if kind in ("chest", "pelvis") else .55 if kind == "foot" else 1)
        mat = {"chest": top or (body if robe else cloth("#d8d2c4")), "arm": top or body, "fore": body, "pelvis": robe or legs or cloth("#33404f"), "leg": robe or legs or cloth("#33404f"), "shin": legs or (body if robe else cloth("#33404f")), "foot": shoes}.get(kind, body)
        o = _add(name, bm, mat, sub=1); o.rotation_mode = "XYZ"
        o.parent = made.get(up, root); o.location = A - (Vector(BONES[up][1]) * high if up else Vector((0, 0, 0)))
        made[name] = o; root["joints"][name] = o.name
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=18, radius=1)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -.35 or (v.co.y < -.35 and v.co.z < .42)], context="VERTS")
    for v in bm.verts: v.co = Vector((v.co.x * .052, v.co.y * .061 + .002, v.co.z * .069 + .066)) * high * (1 + .02 * N.noise(v.co * 5))
    h = _add("hair", bm, hair, sub=1); h.parent = made["head"]
    white, dark, lip = material("#e8e2d8", .25, vary=0, name="Eye"), material("#1a100a", .2, vary=0, name="Pupil"), material("#7a3a30", .5, vary=0, name="Lips")
    for sx in (-1, 1):                                            # eyes that can blink, brows, a mouth: joints "eyes" for blink()
        for q, rad, at_, flat in ((white, .0078, (.0175 * sx, -.0475, .068), .62), (dark, .0044, (.0172 * sx, -.0535, .068), .8)):
            e = ball(rad * high, [c * high for c in at_], q, flat); e.parent = made["head"]; e.name = "eye"
        bm = bmesh.new(); _limb(bm, Vector((.0085 * sx, -.0555, .0805)) * high, Vector((.0275 * sx, -.0485, .081)) * high, .0021 * high, .0013 * high, 1, 8, 3); _add("brow", bm, hair).parent = made["head"]
    bm = bmesh.new()
    for sx in (-1, 1): _limb(bm, Vector((0, -.0555, .0315)) * high, Vector((.0135 * sx, -.0495, .0335)) * high, .0026 * high, .0016 * high, .8, 8, 3)
    _add("mouth", bm, lip).parent = made["head"]
    if robe:                                                      # a skirt with folds, from the waist to the ankles
        bm = bmesh.new(); n, rows = 72, 16; rings = []; ph = rnd.uniform(0, 6)
        for i in range(rows):
            t = i / (rows - 1); r = (.083 + .045 * t ** .8) * high * wide
            rings.append([bm.verts.new((r * 1.12 * math.cos(a) * (1 + (.02 + .07 * t) * math.sin(13 * a + ph + 1.5 * t)), r * .80 * math.sin(a) * (1 + (.02 + .07 * t) * math.sin(13 * a + ph + 1.5 * t)), (.07 - t * .525) * high)) for a in (2 * math.pi * k / n for k in range(n))])
        for u, v in zip(rings, rings[1:]):
            for k in range(n): bm.faces.new((u[k], v[k], v[(k + 1) % n], u[(k + 1) % n]))
        d = _add("robe", bm, robe); d.parent = made["pelvis"]; d.modifiers.new("Thick", "SOLIDIFY").thickness = .006
        bm = bmesh.new(); prev = None                              # a sash from the shoulder to the hip
        for i in range(33):
            a = 2 * math.pi * i / 32; c, s_ = math.cos(a), math.sin(a); z = (.115 + .105 * c) * high; rx, ry = .103 * high * wide, .076 * high * wide
            row = [bm.verts.new((c * rx * .98, s_ * ry, z + k * .034 * high)) for k in (-1, 1)]
            if prev: bm.faces.new((prev[0], row[0], row[1], prev[1]))
            prev = row
        w = _add("sash", bm, robe); w.parent = made["chest"]; w.modifiers.new("Thick", "SOLIDIFY").thickness = .012
    pose(root, None, arm_r=(4, 7), arm_l=(4, 7), fore_r=(12, 0), fore_l=(12, 0))
    return root


def joint(p, name): return bpy.data.objects[p["joints"][name]]


def pose(p, sec=0, **bend):
    """Bend joints at a second (None: for good). name=(forward, sideways, twist) in degrees: forward lifts an arm or leg to the front, sideways lifts it away from
    the body. Elbows (fore_) bend forward 0 to 145, knees (shin_) bend back 0 to 140, head=(nod, tilt, turn), chest=(lean forward, lean aside, turn)."""
    for name, v in bend.items():
        f, side, twist = (*((v,) if isinstance(v, (int, float)) else v), 0, 0)[:3]
        o = joint(p, name); k = name.split("_")[0]; sx = 1 if name.endswith("_r") else -1 if name.endswith("_l") else 1
        x = -f if k in ("arm", "fore", "hand", "leg", "foot") else f
        o.rotation_euler = (math.radians(x), math.radians(side * sx), math.radians(twist))
        if sec is not None: o.keyframe_insert("rotation_euler", frame=fr(sec))
    if sec is not None:
        for name in bend: ease(joint(p, name))
    return p


def blink(p, *seconds):
    """Closes the eyes for a moment at each of these seconds."""
    for e in [c for c in joint(p, "head").children if c.name.startswith("eye")]:
        for s_ in seconds:
            for d, z in ((-.08, 1), (0, .08), (.09, 1)): e.scale.z = z; e.keyframe_insert("scale", index=2, frame=fr(s_ + d))
    return p


def hold(p, thing, hand="r", at=(0, 0, -.05), turn=(0, 0, 0), upright=False):
    """Put a thing into a hand; it follows the arm. upright: it stays level, as a lamp or a glass does."""
    if upright:
        c = thing.constraints.new("LIMIT_ROTATION"); c.use_limit_x = c.use_limit_y = c.use_limit_z = True; c.owner_space = "WORLD"
    thing.parent = joint(p, f"hand_{hand}"); thing.location = at; thing.rotation_euler = [math.radians(a) for a in turn]
    return thing


def breathe(p, amount=1.0):
    """Small life: chest, head and weight are never quite still."""
    k = rnd.uniform(0, 99)
    for name, i, a, w in (("chest", 0, .012, .11), ("head", 0, .03, .05), ("head", 2, .05, .031), ("pelvis", 1, .012, .027)):
        o = joint(p, name); base = o.rotation_euler[i]
        if not any(c.data_path == "rotation_euler" and c.array_index == i for c in curves(o)):
            o.driver_add("rotation_euler", i).driver.expression = f"{base:.4f}+{a * amount}*sin(frame*{w}+{k:.1f})"
    return p


def walk(p, start, end, begin=0.0, step=.68, pace=1.75):
    """Walks in a straight line from start to end. pace: steps a second. Returns the second of arrival."""
    a, b = Vector(start), Vector(end); d = b - a; n = max(1, round(d.length / step)); p.rotation_euler.z = math.atan2(d.x, -d.y)
    for sec, at in ((begin, a), (begin + n / pace, b)): p.location = at; p.keyframe_insert("location", frame=fr(sec))
    ease(p, "LINEAR")
    for i in range(2 * n + 1):
        t, s_ = begin + i / 2 / pace, 1 if (i // 2) % 2 else -1
        if i % 2 == 0: pose(p, t, leg_r=24 * s_, leg_l=-24 * s_, shin_r=6, shin_l=6, arm_r=(-20 * s_, 6), arm_l=(20 * s_, 6), fore_r=(22, 0), fore_l=(22, 0), chest=(3, 0, 5 * s_))
        else: pose(p, t, leg_r=8 if s_ < 0 else 2, leg_l=8 if s_ > 0 else 2, shin_r=48 if s_ < 0 else 4, shin_l=48 if s_ > 0 else 4)
    return begin + n / pace
