"""Runs on the free computer, not on this PC: sings song.json with ACE-Step 1.5 (MIT), or takes the file named in it, listens to it and writes
when each word is sung. Leaves song.mp4: one sound track for each take, the report in its comment."""
import json, os, re, subprocess, sys
os.environ.update(MPLBACKEND="agg", TOKENIZERS_PARALLELISM="false", PYTORCH_ALLOC_CONF="expandable_segments:True")
from pathlib import Path
ACE, HERE = Path("/content/ace") if Path("/content").is_dir() else Path("/tmp/ace"), Path(__file__).resolve().parent
SING = r'''
import json, sys
from pathlib import Path
j = json.load(open(sys.argv[1], encoding="utf-8")); root = sys.argv[2]
# On cards older than 2020, like the free T4, it reckons with half numbers and gets nonsense. Whole numbers fit (13 of 15 GB).
for name, old, new in (("init_service_orchestrator.py", "self.dtype = torch.float16", "self.dtype = torch.float32"), ("memory_utils.py", "                return torch.bfloat16\n            return torch.float16\n", "                return torch.bfloat16\n            return torch.float32\n")):
    f = Path(root) / "acestep/core/generation/handler" / name; f.write_text(f.read_text().replace(old, new))
from acestep.handler import AceStepHandler
from acestep.llm_inference import LLMHandler
from acestep.inference import GenerationParams, GenerationConfig, generate_music
dit, llm = AceStepHandler(), LLMHandler()
think = bool(j.get("think"))
print("DIT", dit.initialize_service(project_root=root, config_path="acestep-v15-turbo", device="cuda", offload_to_cpu=think))
if think:
    try:
        from acestep.model_downloader import ensure_lm_model
        print("LMDL", ensure_lm_model("acestep-5Hz-lm-0.6B"))
        print("LM", llm.initialize(checkpoint_dir=root + "/checkpoints", lm_model_path="acestep-5Hz-lm-0.6B", backend="pt", device="cuda", offload_to_cpu=True))
    except Exception as e: print("no LM", e); think = False
out = []
for n, t in enumerate(j["takes"]):
    p = GenerationParams(caption=j["caption"], lyrics=t["lyrics"], vocal_language=j["lang"], bpm=j["bpm"], duration=j["seconds"], seed=t["seed"], thinking=think, inference_steps=8, shift=3.0)
    r = generate_music(dit, llm, p, GenerationConfig(batch_size=1, use_random_seed=False, seeds=[t["seed"]], audio_format="wav"), save_dir=root + "/takes")
    print("TAKE", n, r.success, r.error)
    if r.success: out.append({"path": r.audios[0]["path"], "take": n})
json.dump(out, open(root + "/takes.json", "w"))
'''
def sh(c, t=1500):
    r = subprocess.run(c, shell=True, capture_output=True, text=True, errors="replace", timeout=t); print(c[:90], r.returncode, (r.stdout + r.stderr)[-900:], flush=True); return r
j = json.loads((HERE / "song.json").read_text("utf-8")); f = HERE / "takes.json"
if j.get("file"):
    sh("pip install -q faster-whisper nvidia-cublas-cu12 \"nvidia-cudnn-cu12==9.*\""); f.write_text(json.dumps([{"path": str(HERE / j["file"]), "take": 0}]))
else:
    f = ACE / "takes.json"; f.unlink(missing_ok=True)
if not j.get("file") and not ACE.is_dir():
    sh(f"git clone --depth 1 https://github.com/ACE-Step/ACE-Step-1.5.git {ACE}"); sh("pip install -q uv faster-whisper nvidia-cublas-cu12 \"nvidia-cudnn-cu12==9.*\""); sh(f"cd {ACE} && uv sync")
if not j.get("file"):
    (ACE / "sing_job.py").write_text(SING); r = sh(f"cd {ACE} && uv run python sing_job.py {HERE}/song.json {ACE}")
if not f.is_file() or not json.loads(f.read_text()): sys.exit("no take was sung: " + (r.stderr + r.stdout)[-400:])
takes = json.loads(f.read_text())
hear = '''
import json, subprocess, sys
import numpy as np
from faster_whisper import WhisperModel
j = json.load(open(sys.argv[1], encoding="utf-8")); takes = json.load(open(sys.argv[2]))
try: m = WhisperModel("large-v3", device="cuda", compute_type="int8_float16")
except Exception: m = WhisperModel("medium", device="cpu", compute_type="int8")
for t in takes:
    x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", t["path"], "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout, np.float32)
    seg, info = m.transcribe(x, language=j.get("lang") or None, word_timestamps=True, vad_filter=False, condition_on_previous_text=False)
    t["words"] = [[w.word.strip(), round(w.start, 2), round(w.end, 2)] for s in seg for w in s.words]
    t["seconds"] = round(info.duration, 2)
json.dump(takes, open(sys.argv[2], "w"), ensure_ascii=False)
'''
(HERE / "hear.py").write_text(hear); import importlib.util
nv = next(iter(getattr(importlib.util.find_spec("nvidia"), "submodule_search_locations", None) or []), "")      # the listener looks for its libraries here
os.environ["LD_LIBRARY_PATH"] = f"{nv}/cublas/lib:{nv}/cudnn/lib:" + os.environ.get("LD_LIBRARY_PATH", "")
h = sh(f"{sys.executable} {HERE}/hear.py {HERE}/song.json {f}"); takes = json.loads(f.read_text())
if not all("words" in t for t in takes): sys.exit("the songs could not be listened to: " + h.stderr[-400:])
rep = json.dumps([{k: t.get(k) for k in ("take", "words", "seconds")} for t in takes], ensure_ascii=False)
(HERE / "meta.txt").write_text(";FFMETADATA1\ncomment=" + re.sub(r"([=;#\\\n])", r"\\\1", rep) + "\n", "utf-8")
cmd = ["ffmpeg", "-v", "error", "-y", *[x for t in takes for x in ("-i", t["path"])], "-i", str(HERE / "meta.txt"), "-map_metadata", str(len(takes)), *[x for n in range(len(takes)) for x in ("-map", f"{n}:a")], "-c:a", "aac", "-b:a", "256k", "-movflags", "use_metadata_tags", "song.mp4"]
r = subprocess.run(cmd, capture_output=True, text=True); print(r.stderr[-500:])
if not Path("song.mp4").is_file(): sys.exit("no song came out")
