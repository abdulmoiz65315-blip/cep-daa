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


def test_pakistan_page_route_and_closure():
    page = str(Path(__file__).resolve().parents[1] / "app" / "pages" / "Pakistan_Routes.py")
    at = AppTest.from_file(page, default_timeout=60).run()
    assert not at.exception
    assert at.selectbox[0].value == "Quetta" and at.selectbox[1].value == "Karachi"
    md = " ".join(m.value for m in at.markdown)
    assert "Quetta" in md and "Karachi" in md
    first = [o for o in at.multiselect[0].options if "Kalat" in o and "Khuzdar" in o]
    assert first
    at.multiselect[0].set_value(first).run()
    assert not at.exception
    assert any("Same distances: True" in s.value for s in at.success)
    at.selectbox[0].set_value("Peshawar").run()
    at.radio[0].set_value("time").run()
    assert not at.exception
