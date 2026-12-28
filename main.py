"""두 화면을 메뉴로 묶기. 실행: streamlit run main.py"""
from pathlib import Path

import streamlit as st

from find.preload import start_preload
from screens.look import STYLE

st.set_page_config(page_title="포근 - 유기동물 공고 점검 도우미", page_icon="🐾", layout="wide")
st.logo(Path(__file__).parent / "assets" / "logo.svg", size="large")  # 담요를 덮은 동물과 앱 이름
st.html(STYLE)
start_preload()
st.navigation([
    st.Page("screens/app.py", title="공고 점검", default=True),
    st.Page("screens/find_page.py", title="공고 찾기"),
], position="top").run()
