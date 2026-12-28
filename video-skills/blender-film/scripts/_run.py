"""Started by blend.py inside Blender: runs the scene script, then renders."""
import argparse
import runpy
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bpy                      # noqa: E402
import filmkit as K             # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("scene")
for k, t in dict(stills=str, movie=str, scale=int, samples=int, engine=str, start=float, end=float).items():
    p.add_argument("--" + k, type=t)
o = p.parse_args(sys.argv[sys.argv.index("--") + 1:])
scene = Path(o.scene)
sys.path.insert(0, str(scene.parent))
t0 = time.time()
runpy.run_path(str(scene), run_name="__main__")
s = bpy.context.scene
if s.camera is None:
    raise SystemExit("the scene has no camera: call camera(...)")
if o.engine:
    K.engine(o.engine)
if o.samples:
    K.samples(o.samples)
s.render.resolution_percentage = o.scale or (50 if o.stills else 100)
s.render.image_settings.file_format = "PNG"
s.render.use_overwrite, s.render.use_placeholder = False, False
print(f"KIT scene built in {time.time() - t0:.1f} s, {len(bpy.data.objects)} objects, engine {s.render.engine}, {K.device()}", flush=True)
fps = s.render.fps
if o.stills:
    out = scene.parent / "stills"; out.mkdir(exist_ok=True)
    s.render.use_overwrite = True
    for sec in map(float, o.stills.split(",")):
        t = time.time(); s.frame_set(max(1, round(sec * fps) + 1))
        f = out / f"{scene.stem}_{sec:06.2f}.png"; s.render.filepath = str(f)
        bpy.ops.render.render(write_still=True)
        print(f"KIT still {f} in {time.time() - t:.1f} s", flush=True)
else:
    out = scene.parent / "frames"; out.mkdir(exist_ok=True)
    a, b = s.frame_start if o.start is None else round(o.start * fps) + 1, s.frame_end if o.end is None else round(o.end * fps)
    t, made = time.time(), 0
    for f in range(a, b + 1):
        file = out / f"{f:05d}.png"
        if file.is_file() and file.stat().st_size > 1000:
            continue
        s.frame_set(f); tmp = out / f"_{f:05d}.png"; s.render.filepath = str(tmp); s.render.use_overwrite = True
        bpy.ops.render.render(write_still=True); tmp.replace(file); made += 1
        if made in (1, 5) or made % 24 == 0:
            each = (time.time() - t) / made
            print(f"KIT frame {f} of {b}, {each:.1f} s each, about {each * (b - f) / 60:.0f} min left", flush=True)
print(f"KIT fps={fps}", flush=True)
