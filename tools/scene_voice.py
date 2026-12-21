"""
scene_voice.py
Free voices for Logic and Harmony, the couple in each video's short coaching
session scene, plus the join that places their lines right after Coach Tee's
opening hook: hook, couple, then the rest of what Coach Tee says.

The couple speak with Kokoro (open source, Apache 2.0), which runs on the
GitHub Actions CPU runner with no API key or credits. The two model files are
downloaded once from the kokoro-onnx GitHub release and cached.

Nothing here may block the daily post: every public function returns None on
any failure, and the agent then posts the video without the scene.

Optional env vars:
  LOGIC_VOICE    (default am_michael)
  HARMONY_VOICE  (default af_heart)
  KOKORO_DIR     (default ~/.cache/kokoro)
  KOKORO_PYTHON  Python that has kokoro-onnx installed. Kokoro needs numpy 2
                 and the voice cloning package needs numpy 1, so the daily
                 workflow keeps Kokoro in its own virtual environment and
                 points this at it. Unset = use the current Python.
"""

import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent.parent
OUTPUT_DIR = ROOT / "output"

RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL_FILE = "kokoro-v1.0.int8.onnx"
VOICES_FILE = "voices-v1.0.bin"

DEFAULT_VOICES = {"logic": "am_michael", "harmony": "af_heart"}
LINE_GAP_S = 0.45        # pause between the couple's lines
HOOK_GAP_S = 0.3         # pause between Coach Tee's hook and the couple
AFTER_SCENE_GAP_S = 0.45 # pause before Coach Tee speaks again
SAMPLE_RATE = 24000


def voice_for(speaker: str) -> str:
    return os.getenv(f"{speaker.upper()}_VOICE") or DEFAULT_VOICES[speaker]


def _model_dir() -> Path:
    return Path(os.getenv("KOKORO_DIR") or Path.home() / ".cache" / "kokoro")


def _ensure_models() -> tuple[Path, Path]:
    d = _model_dir()
    d.mkdir(parents=True, exist_ok=True)
    for name in (MODEL_FILE, VOICES_FILE):
        target = d / name
        if not target.exists() or target.stat().st_size == 0:
            print(f"[scene] Downloading {name}...")
            tmp = target.with_suffix(target.suffix + ".part")
            with urllib.request.urlopen(RELEASE + name, timeout=180) as r, open(tmp, "wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
            tmp.replace(target)
    return d / MODEL_FILE, d / VOICES_FILE


def speak_scene(scene: list[dict], filename: str = "scene.wav"):
    """Speak the couple's lines. scene is [{"speaker": "logic"|"harmony", "line": str}].
    Returns (wav_path, duration_s, captions) or None. Each caption is
    {"text", "start", "end", "speaker"} and covers one whole line."""
    if not scene:
        return None
    other_python = os.getenv("KOKORO_PYTHON")
    # Compare the paths as written: a virtual environment's python is a link to
    # the same program, so resolving the links would hide the difference.
    if other_python and os.path.abspath(other_python) != os.path.abspath(sys.executable):
        return _speak_scene_in(other_python, scene, filename)
    try:
        import numpy as np
        import soundfile as sf
        from kokoro_onnx import Kokoro
    except ImportError as e:
        print(f"[scene] Kokoro not installed ({e}) - skipping the scene.")
        return None
    try:
        model, voices = _ensure_models()
        kokoro = Kokoro(str(model), str(voices))
        gap = np.zeros(int(LINE_GAP_S * SAMPLE_RATE), dtype=np.float32)
        clips, captions, t = [], [], 0.0
        for i, item in enumerate(scene):
            samples, sr = kokoro.create(item["line"], voice=voice_for(item["speaker"]),
                                        speed=1.0, lang="en-us")
            if sr != SAMPLE_RATE:
                raise RuntimeError(f"unexpected sample rate {sr}")
            samples = np.asarray(samples, dtype=np.float32)
            seconds = len(samples) / sr
            captions.append({"text": item["line"], "start": round(t, 3),
                             "end": round(t + seconds, 3), "speaker": item["speaker"]})
            clips.append(samples)
            t += seconds
            if i < len(scene) - 1:
                clips.append(gap)
                t += LINE_GAP_S
            print(f"[scene]   {item['speaker']} ({seconds:.1f}s): {item['line']}")
        OUTPUT_DIR.mkdir(exist_ok=True)
        wav_path = OUTPUT_DIR / filename
        sf.write(str(wav_path), np.concatenate(clips), SAMPLE_RATE)
        return str(wav_path), round(t, 3), captions
    except Exception as e:
        print(f"[scene] Scene voices failed ({type(e).__name__}: {e}).")
        return None


def _speak_scene_in(python: str, scene: list[dict], filename: str):
    """Run speak_scene under another Python and read its result back."""
    try:
        env = {**os.environ, "KOKORO_PYTHON": ""}
        done = subprocess.run([python, __file__, "--speak", json.dumps(scene), filename],
                              capture_output=True, text=True, timeout=600, env=env)
        for line in done.stdout.splitlines():
            if line.startswith("RESULT "):
                result = json.loads(line[len("RESULT "):])
                return (result[0], result[1], result[2]) if result else None
            print(line)
        print(f"[scene] Kokoro run gave no result (exit {done.returncode}): {done.stderr[-400:]}")
        return None
    except Exception as e:
        print(f"[scene] Kokoro run failed ({type(e).__name__}: {e}).")
        return None


def hook_cut(coach_captions: list[dict] | None, hook_words: int):
    """Where Coach Tee's opening hook ends inside his voiceover.
    Returns (k, cut_s): the first k captions are the hook and cut_s is the
    middle of the pause after it. None when the hook does not end exactly on a
    caption edge, or when nothing is said after it."""
    seen = 0
    for k, cap in enumerate(coach_captions or [], start=1):
        seen += len(cap["text"].split())
        if seen == hook_words:
            if k == len(coach_captions):
                return None
            return k, round((cap["end"] + coach_captions[k]["start"]) / 2, 3)
        if seen > hook_words:
            return None
    return None


def hook_first_captions(scene_captions: list[dict], coach_captions: list[dict],
                        k: int, cut: float, scene_duration: float):
    """Captions for hook, couple, rest of Coach Tee, in that order.
    Returns (captions, scene_start_s, scene_end_s)."""
    scene_start = round(cut + HOOK_GAP_S, 3)
    scene_end = round(scene_start + scene_duration + AFTER_SCENE_GAP_S, 3)
    captions = [{**c, "speaker": "coach"} for c in coach_captions[:k]]
    for c in scene_captions:
        captions.append({**c, "start": round(c["start"] + scene_start, 3),
                         "end": round(c["end"] + scene_start, 3)})
    for c in coach_captions[k:]:
        captions.append({**c, "start": round(c["start"] - cut + scene_end, 3),
                         "end": round(c["end"] - cut + scene_end, 3), "speaker": "coach"})
    return captions, scene_start, scene_end


def join_hook_scene_coach(scene_wav: str, scene_duration: float, scene_captions: list[dict],
                          coach_audio: str, coach_duration: float, coach_captions: list[dict] | None,
                          hook_words: int, filename: str = "voiceover_scene.mp3"):
    """Place the couple's lines right after Coach Tee's opening hook.
    Returns (mp3_path, duration_s, captions, scene_start_s, scene_end_s) or
    None, in which case the agent makes the video without the scene."""
    try:
        found = hook_cut(coach_captions, hook_words)
        if not found:
            print("[scene] Could not find the end of the hook in the voiceover.")
            return None
        k, cut = found
        captions, scene_start, scene_end = hook_first_captions(
            scene_captions, coach_captions, k, cut, scene_duration)
        out_path = OUTPUT_DIR / filename
        graph = (
            f"[1:a]aresample=44100,asplit=2[c1][c2];"
            f"[c1]atrim=end={cut},asetpts=PTS-STARTPTS,apad=pad_dur={HOOK_GAP_S}[hook];"
            f"[0:a]loudnorm=I=-16:TP=-1.5,aresample=44100,apad=pad_dur={AFTER_SCENE_GAP_S}[s];"
            f"[c2]atrim=start={cut},asetpts=PTS-STARTPTS[rest];"
            f"[hook][s][rest]concat=n=3:v=0:a=1[out]"
        )
        OUTPUT_DIR.mkdir(exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", scene_wav, "-i", coach_audio,
                        "-filter_complex", graph, "-map", "[out]", "-ac", "1",
                        "-b:a", "128k", str(out_path)],
                       check=True, timeout=120)
        duration = round(coach_duration + HOOK_GAP_S + scene_duration + AFTER_SCENE_GAP_S, 3)
        print(f"[scene] Hook, scene and Coach Tee voiceover ready: {out_path} ({duration:.1f}s)")
        return str(out_path), duration, captions, scene_start, scene_end
    except Exception as e:
        print(f"[scene] Could not join the scene to the voiceover ({type(e).__name__}: {e}).")
        return None


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--speak":
        print("RESULT " + json.dumps(speak_scene(json.loads(sys.argv[2]), sys.argv[3])))
        sys.exit(0)
    demo = [
        {"speaker": "harmony", "line": "I'm done."},
        {"speaker": "logic", "line": "Why? What did I do?"},
    ]
    print(speak_scene(demo, "scene_test.wav"))
