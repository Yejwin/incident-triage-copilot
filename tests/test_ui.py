"""Streamlit UI smoke test (Streamlit's AppTest, no browser, replay only)."""
from streamlit.testing.v1 import AppTest


def test_ui_replay_run_is_labelled_replayed():
    at = AppTest.from_file("../app/streamlit_app.py", default_timeout=60).run()
    assert not at.exception
    at.button[0].click().run()
    assert not at.exception
    assert any("REPLAYED RUN" in w.value for w in at.warning)
    assert not any("LIVE RUN" in s.value for s in at.success)
    assert at.radio[0].value == "hosted"  # Gemini is the default model
