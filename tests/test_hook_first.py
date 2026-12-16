"""The hook-first Short: Coach Tee's hard line opens the video, the couple show
the problem, Coach Tee gives one thing to do, then the ask. Titles are short
statements that never repeat."""

import json
import shutil
import subprocess

import pytest

import generate_content as gc
import scene_voice
import spoken_cta
import youtube_publish
import render_video


# ---------------------------------------------------------------- the hook
def test_a_statement_is_a_valid_hook():
    assert gc.clean_hook("Your apology is a negotiation.") == "Your apology is a negotiation."


def test_a_hook_longer_than_60_characters_is_dropped():
    long_hook = "Stop explaining yourself every single time she tells you how she really feels."
    assert len(long_hook) > 60
    assert gc.clean_hook(long_hook) is None


def test_a_question_hook_is_dropped_on_a_statement_day():
    assert gc.clean_hook("Why does she shut down?", allow_question=False) is None


def test_a_question_hook_is_kept_on_a_question_day():
    assert gc.clean_hook("Why does she shut down?", allow_question=True) == "Why does she shut down?"


def test_no_question_when_one_of_the_last_three_hooks_was_a_question():
    assert gc.question_allowed(["Lead the plan.", "Why does she go quiet?", "Own it first."]) is False


def test_a_question_is_allowed_after_three_statements():
    assert gc.question_allowed(["Why does he hide?", "Lead the plan.", "Own it first.", "Say it plain."]) is True


def test_sides_alternate_from_post_to_post():
    assert [gc.side_for(n) for n in (0, 1, 2, 3)] == ["his", "hers", "his", "hers"]


# -------------------------------------------------------------- the script
def test_a_short_two_sentence_script_is_kept():
    script = "Tonight, say sorry and stop talking. Let her answer before you add one more word."
    assert gc.clean_script(script) == script


def test_a_long_script_is_cut_to_whole_sentences_within_34_words():
    script = ("Tonight, say sorry and then stop talking completely. "
              "Let her answer before you add even one more word to it. "
              "Then ask her what she needs from you right now, and listen to all of it. "
              "After that you can share your side.")
    out = gc.clean_script(script)
    assert len(out.split()) <= 34
    assert out.endswith("it.")
    assert out.startswith("Tonight, say sorry")


def test_a_script_of_a_few_words_is_dropped():
    assert gc.clean_script("Just say sorry.") is None


# ------------------------------------------------- generating with the rules
def _log_with_hooks(tmp_path, hooks):
    log = tmp_path / "post_log.json"
    history = [{"post_number": i + 1, "hook": h, "tip": f"Tip number {i}. More words here."}
               for i, h in enumerate(hooks)]
    log.write_text(json.dumps({"total_posts": len(history), "history": history}))
    return log


def _reply(hook):
    return json.dumps({
        "category": "COMMUNICATION",
        "hook": hook,
        "tip": "Name the feeling first. Facts land after she feels heard by you.",
        "script": "Tonight, name what she feels before you explain. Then ask if you got it right.",
        "scene": [{"speaker": "harmony", "line": "You never listen."},
                  {"speaker": "logic", "line": "I heard every word."}],
        "caption": "caption", "hashtags": "#a",
    })


def test_a_question_reply_on_a_statement_day_is_asked_again(tmp_path, monkeypatch):
    monkeypatch.setattr(gc, "LOG_FILE", _log_with_hooks(tmp_path, ["Why does she go quiet?"]))
    monkeypatch.setattr(gc, "TOPIC_QUEUE", tmp_path / "none.json")
    replies = iter([_reply("Why does she never listen?"), _reply("Heard is not the same as understood.")])
    monkeypatch.setattr(gc.llm, "complete", lambda *a, **k: next(replies))

    content = gc.generate_content(4)

    assert content["hook"] == "Heard is not the same as understood."


def test_the_side_for_the_post_is_recorded_and_sent_to_the_writer(tmp_path, monkeypatch):
    monkeypatch.setattr(gc, "LOG_FILE", _log_with_hooks(tmp_path, []))
    monkeypatch.setattr(gc, "TOPIC_QUEUE", tmp_path / "none.json")
    prompts = []

    def fake(system, user, **kwargs):
        prompts.append(user)
        return _reply("Heard is not the same as understood.")

    monkeypatch.setattr(gc.llm, "complete", fake)

    content = gc.generate_content(1)

    assert content["side"] == "hers"
    assert "her side" in prompts[0].lower()


# --------------------------------------------------------------- the title
def test_the_title_is_the_hook_statement_without_its_full_stop():
    assert youtube_publish.build_title("Name the feeling first. Facts land later.",
                                       "Your apology is a negotiation.") == "Your apology is a negotiation"


def test_with_no_hook_the_title_is_the_first_sentence_of_the_tip():
    assert youtube_publish.build_title("Put down the second screen. Divided attention tells her "
                                       "she is competing.", None) == "Put down the second screen"


def test_a_title_never_runs_past_60_characters():
    tip = ("Stop explaining yourself every single time she tells you how she really feels inside "
           "and just listen")
    title = youtube_publish.build_title(tip, None)
    assert len(title) <= 60
    assert title.startswith("Stop explaining yourself")


def test_a_question_title_keeps_its_question_mark():
    assert youtube_publish.build_title("x. y.", "Why does she go quiet?") == "Why does she go quiet?"


# ------------------------------------------------------ what Coach Tee says
def test_the_ask_is_the_same_on_every_post_and_names_subscribing():
    assert spoken_cta.spoken_cta(0) == spoken_cta.spoken_cta(1)
    assert "subscribe" in spoken_cta.spoken_cta(0).lower()


def test_the_coach_opens_with_the_hook_then_the_script_then_the_ask():
    content = {"hook": "Your apology is a negotiation", "tip": "Name it. Then stop.",
               "script": "Tonight, say sorry and stop talking."}
    text, hook_words = spoken_cta.hook_first_script(content, 0)
    assert text == ("Your apology is a negotiation. ... " + spoken_cta.BRAND_INTRO
                    + " ... Tonight, say sorry and stop talking. ... " + spoken_cta.spoken_cta(0))
    assert hook_words == 5


def test_with_no_hook_the_tips_first_sentence_opens_and_is_not_said_twice():
    content = {"hook": None, "tip": "Put down the second screen. She is competing with it.",
               "script": None}
    text, hook_words = spoken_cta.hook_first_script(content, 0)
    assert text == ("Put down the second screen. ... " + spoken_cta.BRAND_INTRO
                    + " ... She is competing with it. ... " + spoken_cta.spoken_cta(0))
    assert hook_words == 5


# ------------------------------------------- putting the scene after the hook
COACH = [
    {"text": "Your apology is", "start": 0.0, "end": 1.0},
    {"text": "a negotiation.", "start": 1.0, "end": 1.8},
    {"text": "Tonight, say sorry", "start": 2.05, "end": 3.0},
    {"text": "and stop talking.", "start": 3.0, "end": 4.0},
]
SCENE = [
    {"text": "You never listen.", "start": 0.0, "end": 1.2, "speaker": "harmony"},
    {"text": "I heard every word.", "start": 1.65, "end": 3.0, "speaker": "logic"},
]


def test_the_cut_falls_in_the_pause_after_the_hooks_last_word():
    k, cut = scene_voice.hook_cut(COACH, 5)
    assert k == 2
    assert cut == pytest.approx(1.925)


def test_no_cut_when_the_hook_does_not_end_on_a_caption_edge():
    assert scene_voice.hook_cut(COACH, 4) is None


def test_no_cut_when_the_hook_is_all_the_coach_says():
    assert scene_voice.hook_cut(COACH[:2], 5) is None


def test_captions_run_hook_then_couple_then_the_rest_of_the_coach():
    captions, scene_start, scene_end = scene_voice.hook_first_captions(SCENE, COACH, 2, 1.925, 3.0)

    assert scene_start == pytest.approx(1.925 + scene_voice.HOOK_GAP_S)
    assert scene_end == pytest.approx(scene_start + 3.0 + scene_voice.AFTER_SCENE_GAP_S)
    assert [c["speaker"] for c in captions] == ["coach", "coach", "harmony", "logic", "coach", "coach"]
    assert captions[0]["start"] == 0.0
    assert captions[2]["start"] == pytest.approx(scene_start)
    assert captions[3]["start"] == pytest.approx(scene_start + 1.65)
    # "Tonight, say sorry" began 0.125s after the cut, so it begins 0.125s after the scene
    assert captions[4]["start"] == pytest.approx(scene_end + 0.125)
    assert captions[5]["end"] == pytest.approx(scene_end + 4.0 - 1.925)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_the_joined_audio_is_as_long_as_its_three_parts(tmp_path, monkeypatch):
    monkeypatch.setattr(scene_voice, "OUTPUT_DIR", tmp_path)
    scene_wav, coach_mp3 = tmp_path / "scene.wav", tmp_path / "coach.mp3"
    for path, seconds in ((scene_wav, 3.0), (coach_mp3, 4.0)):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                        "-i", f"sine=frequency=330:duration={seconds}", str(path)], check=True)

    out = scene_voice.join_hook_scene_coach(str(scene_wav), 3.0, SCENE, str(coach_mp3), 4.0, COACH, 5)

    path, duration, captions, scene_start, scene_end = out
    expected = 4.0 + scene_voice.HOOK_GAP_S + 3.0 + scene_voice.AFTER_SCENE_GAP_S
    assert duration == pytest.approx(expected, abs=0.01)
    probed = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True).stdout)
    assert probed == pytest.approx(expected, abs=0.15)
    assert len(captions) == 6


# ---------------------------------------------------------- what Remotion gets
def test_the_video_is_told_when_the_scene_starts_and_ends():
    content = {"category": "COMMUNICATION", "tip": "t", "hook": "h", "scene": SCENE}
    props = render_video.build_props(content, "voiceover.mp3", COACH, 600, scene_start=2.2, scene_end=5.7)
    assert props["sceneStart"] == 2.2
    assert props["sceneEnd"] == 5.7


def test_a_video_with_no_scene_gets_no_scene_times():
    content = {"category": "COMMUNICATION", "tip": "t", "hook": "h", "scene": None}
    props = render_video.build_props(content, "voiceover.mp3", COACH, 600, scene_start=2.2, scene_end=5.7)
    assert props["sceneStart"] is None
    assert props["sceneEnd"] is None


def test_hook_first_voiceover_says_the_brand_name_after_the_hook():
    content = {"hook": "Your apology is a negotiation.", "tip": "Say sorry, then stop.",
               "script": "Tonight, say sorry and stop talking."}
    text, hook_words = spoken_cta.hook_first_script(content, 0)
    assert text.startswith("Your apology is a negotiation. ... " + spoken_cta.BRAND_INTRO + " ... Tonight")
    assert hook_words == 5
