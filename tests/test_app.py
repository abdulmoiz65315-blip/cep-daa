from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def test_app_runs_and_reroutes():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    before = at.session_state["tree"].route(at.session_state["dst"])
    at.button[0].click().run()            # "Jam my route"
    assert not at.exception
    ev = at.session_state["event"]
    assert ev["ok"]
    after = at.session_state["tree"].route(at.session_state["dst"])
    assert at.session_state["prev_route"] == before
    assert any("Re-routed" in s.value for s in at.success)
    at.button[1].click().run()            # random traffic
    at.button[2].click().run()            # clear
    assert not at.exception and at.session_state["event"]["ok"]
    g = at.session_state["opt"].g
    assert all(w == g.base[(u, v)] for u, v, w in g.edges())
    _ = after
