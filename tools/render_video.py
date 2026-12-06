"""
render_video.py
Triggers Remotion CLI to render a branded coaching tip video.
Output: MP4 file at the specified path (1080x1920, 30fps; at least 7 seconds,
longer when a voiceover sets the length)
"""

import os
import json
import subprocess
import sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(override=True)

REMOTION_DIR = Path(__file__).parent.parent / "remotion"
OUTPUT_DIR   = Path(__file__).parent.parent / "output"


def build_props(content: dict, audio_src: str | None, captions: list | None,
                duration_frames: int, scene_start: float | None = None,
                scene_end: float | None = None) -> dict:
    """What the Remotion video is given. The scene times are passed only when
    there is a voiceover with captions and the content has a scene."""
    has_scene = bool(audio_src and captions and content.get("scene"))
    return {
        "audioSrc":         audio_src,
        "captions":         captions if audio_src else None,
        "durationInFrames": duration_frames,
        "sceneStart":       scene_start if has_scene else None,
        "sceneEnd":         scene_end if has_scene else None,
        "category":     content.get("category", "COACHING TIP"),
        "tip":          content.get("tip", ""),
        "hook":         content.get("hook") or "",
        "website":      os.getenv("COACHING_WEBSITE", "travisdixoncoaching.com"),
        "coachName":    os.getenv("COACHING_NAME", "Travis Dixon Coaching"),
        "bookLink":     os.getenv("BOOK_LINK", "https://www.amazon.com/dp/B0GPSNXGY8"),
        "calendlyLink": os.getenv("CALENDLY_LINK", "https://calendly.com/travd40/15-minute-strategy-call"),
    }


def render_video(content: dict, output_filename: str = None, audio_path: str = None,
                 audio_duration: float = None, captions: list | None = None,
                 scene_start: float | None = None, scene_end: float | None = None) -> str:
    """
    Renders a coaching tip video using Remotion.

    Args:
        content: dict with keys: category, tip (website/coachName pulled from env)
        output_filename: optional filename; auto-generated if not provided
        captions: optional [{"text", "start", "end"}] phrases (seconds) shown in
            sync with the voiceover; without them the video shows the tip
        scene_start, scene_end: seconds at which Logic and Harmony's scene
            starts (right after Coach Tee's opening hook) and ends; None for
            the classic video with no scene

    Returns:
        Absolute path to the rendered MP4 file
    """
    OUTPUT_DIR.mkdir(exist_ok=True)

    if not output_filename:
        from datetime import datetime
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_filename = f"coaching_tip_{ts}.mp4"

    output_path = OUTPUT_DIR / output_filename

    # Voiceover: Remotion can only load audio from its public/ dir.
    # Video length follows the voiceover (+1.2s tail), minimum the classic 7s.
    audio_src = None
    duration_frames = 210
    if audio_path and audio_duration:
        import shutil, math
        public_dir = REMOTION_DIR / "public"
        public_dir.mkdir(exist_ok=True)
        shutil.copy(audio_path, public_dir / "voiceover.mp3")
        audio_src = "voiceover.mp3"
        duration_frames = max(210, math.ceil((audio_duration + 1.2) * 30))
        print(f"[render] Voiceover: {audio_duration:.1f}s -> video {duration_frames/30:.1f}s")

    props = build_props(content, audio_src, captions, duration_frames, scene_start, scene_end)

    props_path = REMOTION_DIR / "props.json"
    with open(props_path, "w", encoding="utf-8") as f:
        json.dump(props, f, ensure_ascii=False)

    print(f"[render] Rendering: {props['category']} — \"{props['tip']}\"")
    print(f"[render] Output: {output_path}")

    # Ensure Node.js is on PATH for subprocess
    env = os.environ.copy()
    node_dir = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "nodejs")
    if os.path.isdir(node_dir) and node_dir not in env.get("PATH", ""):
        env["PATH"] = node_dir + os.pathsep + env.get("PATH", "")

    cmd = [
        "npx", "remotion", "render",
        "src/index.jsx",
        "CoachingTip",
        str(output_path),
        f"--props={props_path}",
        "--log=verbose",
    ]

    result = subprocess.run(
        cmd,
        cwd=str(REMOTION_DIR),
        capture_output=False,   # stream output so user can see progress
        shell=(os.name == "nt"),             # required on Windows for npx
        env=env,
    )

    if result.returncode != 0:
        raise RuntimeError(f"Remotion render failed (exit code {result.returncode})")

    print(f"[render] Done: {output_path}")
    return str(output_path)


if __name__ == "__main__":
    test_content = {
        "category": "COUPLES COACHING",
        "tip": "A trained partner speaks with intention, not just emotion.",
    }
    path = render_video(test_content)
    print(f"Video saved to: {path}")
