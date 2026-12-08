from pathlib import Path

import pytest

from src.llm.client import CacheMiss, LLMClient, cache_key


def test_cache_hit_skips_provider(tmp_path: Path):
    c = LLMClient("fake", "m", cache_dir=tmp_path)
    a = c.complete("hello", schema={"type": "object"}, fake_response='{"x": 1}')
    b = c.complete("hello", schema={"type": "object"}, fake_response='{"x": 1}')
    assert not a.cached and b.cached and b.data == {"x": 1} and a.key == b.key
    assert c.stats == {"hits": 1, "misses": 1}


def test_key_depends_on_model_prompt_and_params():
    base = cache_key("p", "m", "", "q", None, {"temperature": 0})
    assert base != cache_key("p", "m2", "", "q", None, {"temperature": 0})
    assert base != cache_key("p", "m", "", "q2", None, {"temperature": 0})
    assert base != cache_key("p", "m", "", "q", None, {"temperature": 0.5})
    assert base == cache_key("p", "m", "", "q", None, {"temperature": 0})


def test_offline_mode_never_calls_out(tmp_path: Path):
    LLMClient("fake", "m", cache_dir=tmp_path).complete("cached prompt", fake_response="ok")
    off = LLMClient("gemini", "m", cache_dir=tmp_path, offline=True)
    with pytest.raises(CacheMiss):
        off.complete("not cached")


def test_invalid_json_is_cached_as_invalid_and_replayed(tmp_path: Path):
    c = LLMClient("fake", "m", cache_dir=tmp_path)
    with pytest.raises(ValueError):
        c.complete("q", schema={"type": "object"}, fake_response="not json")
    assert len(list(tmp_path.rglob("*.json"))) == 1
    off = LLMClient("fake", "m", cache_dir=tmp_path, offline=True)  # replay must not need the provider
    with pytest.raises(ValueError):
        off.complete("q", schema={"type": "object"}, fake_response="not json")


def test_complete_json_retries_with_next_seed(tmp_path: Path):
    from src.llm.client import InvalidOutput

    class Flaky(LLMClient):
        def _fake(self, prompt, system, schema, params):
            return ('{"ok": 1}' if params["seed"] == 44 else '{"trunc'), {}, {}

    c = Flaky("fake", "m", cache_dir=tmp_path)
    assert c.complete_json("q", schema={"type": "object"}).data == {"ok": 1}
    with pytest.raises(InvalidOutput):
        c.complete_json("q", schema={"type": "object"}, retries=1)
