"""Entry point: Pakistan city-to-city routes opens first; the synthetic smart-city demo is the second page.

Run:  streamlit run app/streamlit_app.py
"""
from pathlib import Path

import streamlit as st

HERE = Path(__file__).resolve().parent

nav = st.navigation([
    st.Page(str(HERE / "pakistan_routes.py"), title="Pakistan Routes", icon="🗺️",
            url_path="Pakistan_Routes", default=True),
    st.Page(str(HERE / "city_demo.py"), title="Smart City Demo", icon="🏙️", url_path="City_Demo"),
])
nav.run()
