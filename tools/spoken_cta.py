"""
spoken_cta.py: what Coach Tee says, in the order he says it.

Viewers decide in the first two seconds, so every video opens with the hook:
one hard line. The script follows, and one short ask ends it. The ask is the
same on every post because the same video goes to YouTube, Instagram and
Facebook. Set VOICEOVER_CTA to use a different line.
"""

import os
import re

BRAND_INTRO = "Coach Tee here from Travis Dixon Coaching."

SPOKEN_CTA = "Subscribe and follow for the next one."


def spoken_cta(post_number: int) -> str:
    return os.getenv("VOICEOVER_CTA") or SPOKEN_CTA


def headline(tip: str) -> str:
    """First sentence of a tip, without its full stop."""
    return re.split(r"(?<=[.!?])\s", (tip or "").strip(), maxsplit=1)[0].rstrip(".")


def _sentence(text: str) -> str:
    text = " ".join(text.split())
    return text if text[-1:] in ".!?" else text + "."


def voiceover_script(content: dict, post_number: int) -> str:
    """Hook first (the first ~2 seconds), then the spoken script (or the short
    tip when there is none), then the ask."""
    body = content.get("script") or content["tip"]
    # The name is spoken in the first seconds so Reels transcription indexes it.
    parts = [content.get("hook"), BRAND_INTRO, body, spoken_cta(post_number)]
    return " ... ".join(p for p in parts if p)


def hook_first_script(content: dict, post_number: int) -> tuple[str, int]:
    """Coach Tee's whole voiceover for a video with a scene, plus how many
    words the opening hook has. The couple's lines are placed after those
    words, so the video runs hook, couple, script, ask. With no hook the tip's
    first sentence opens and the rest of the tip stands in for a missing
    script, so nothing is said twice."""
    hook = content.get("hook")
    opening = _sentence(hook or headline(content["tip"]))
    body = content.get("script")
    if not body:
        tip = " ".join(content["tip"].split())
        body = tip if hook else tip[len(headline(tip)):].lstrip(". ")
    # The name comes right after the couple, so the hook still opens the video
    # and Reels transcription still hears who is speaking.
    parts = [opening, BRAND_INTRO, body, spoken_cta(post_number)]
    return " ... ".join(p for p in parts if p), len(opening.split())


if __name__ == "__main__":
    sample = {
        "hook": "Your apology is a negotiation.",
        "tip": "Say sorry, then stop. An apology with an explanation is a negotiation.",
        "script": "Tonight, say sorry and stop talking. Let her answer before you add a word.",
    }
    print(voiceover_script(sample, 0))
    print(hook_first_script(sample, 0))
