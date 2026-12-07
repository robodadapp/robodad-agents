"""The tools are plain functions, so they get plain unit tests."""

import pytest

from robodad_agents.agents import fact_shorts as fs
from robodad_agents.agents import growth_analyst as ga
from robodad_agents.agents import puzzle_smith as ps
from robodad_agents.core import ToolError


@pytest.fixture(autouse=True)
def tmp_output(tmp_path, monkeypatch):
    monkeypatch.setenv("ROBODAD_OUTPUT", str(tmp_path))


# ---------------------------------------------------------------- puzzle smith
def test_caesar_round_trip():
    enc = ps.caesar("Pancakes!", 3)["output"]
    assert enc == "Sdqfdnhv!"
    assert ps.caesar(enc, 3, "decode")["output"] == "Pancakes!"


@pytest.mark.parametrize("text,ok", [("O.T.T.O", True), ("Never odd or even", True), ("Otto Bot", False), ("", False)])
def test_palindrome(text, ok):
    assert ps.check_palindrome(text)["is_palindrome"] is ok


def test_anagram():
    assert ps.check_anagram("listen", "SILENT")["is_anagram"]
    assert ps.check_anagram("otto", "toot!")["is_anagram"]  # punctuation ignored
    assert not ps.check_anagram("otto", "tot")["is_anagram"]


def _card(**kw):
    base = dict(title="t", mechanic="caesar", story_setup="s", puzzle_text="SDQFDNHV", shift=3,
                answer="PANCAKES", hints=["count blinks", "same move for every letter", "back three: S is P"],
                difficulty="easy")
    return {**base, **kw}


def test_publish_accepts_a_correct_puzzle():
    assert ps.publish_puzzle(**_card())["verified"]


def test_publish_rejects_wrong_shift():
    with pytest.raises(ToolError, match="decoded with shift 4"):
        ps.publish_puzzle(**_card(shift=4))


def test_publish_rejects_hints_that_spoil():
    with pytest.raises(ToolError, match="give the answer away"):
        ps.publish_puzzle(**_card(hints=["it's PANCAKES", "b", "c"]))


def test_story_bible_is_spoiler_free_lookup():
    assert ps.story_bible("Otto")["found"]
    miss = ps.story_bible("secret ending")
    assert not miss["found"] and "otto" in miss["known_terms"]


# ---------------------------------------------------------------- fact shorts
def test_runtime_estimate():
    r = fs.estimate_runtime(["one two three four five"])
    assert r == {"words": 5, "seconds": 2.0, "limit": 45, "fits": True}


def test_save_episode_requires_sources_and_the_call():
    ep = dict(title="x", category="animals", host_dad="Gamer Dad", claim="c", verdict="FACT",
              lines=[{"speaker": "Dad", "line": "hi"}] * 4, description="d", hashtags=["#a"], sources=[])
    with pytest.raises(ToolError) as e:
        fs.save_episode(**ep)
    assert "source URL" in str(e.value) and "Nova must call" in str(e.value)


def test_pick_dad_falls_back_to_influencer_dad():
    assert fs.pick_dad("space")["dad"] == "Influencer Dad"
    assert fs.pick_dad("Environment")["dad"] == "Bucket-Hat Dad"


# ---------------------------------------------------------------- growth analyst
def test_group_stats_computes_real_numbers():
    tools = {t.name: t.fn for t in ga.make_tools(ga.DEFAULT_CSV)}
    out = tools["group_stats"](group_by="format", metric="views")
    assert sum(g["posts"] for g in out["ranked"]) == 28
    vals = [g["views"] for g in out["ranked"]]
    assert vals == sorted(vals, reverse=True)


def test_brief_must_hold_things_fixed():
    tools = {t.name: t.fn for t in ga.make_tools(ga.DEFAULT_CSV)}
    with pytest.raises(ToolError, match="at least 2 things kept fixed"):
        tools["save_brief"](title="t", finding="f", hypothesis="h", change="c", keep_fixed=["time"],
                            success_metric="views", target="1", schedule=list("abcde"))
