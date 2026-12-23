"""두 화면을 메뉴로 묶는다. 실행: streamlit run main.py"""
import streamlit as st

from find.preload import start_preload

st.set_page_config(page_title="유기동물 공고 점검 도우미", page_icon="🐾", layout="wide")
start_preload()
st.navigation([
    st.Page("screens/app.py", title="공고 점검", default=True),
    st.Page("screens/find_page.py", title="공고 찾기"),
], position="top").run()
