"""두 화면을 메뉴로 묶는다. 실행: streamlit run main.py"""
import streamlit as st

st.set_page_config(page_title="유기동물 공고 점검 도우미", page_icon="🐾", layout="wide")
st.navigation([
    st.Page("app.py", title="공고 점검", default=True),
    st.Page("map_page.py", title="보호소 지도"),
], position="top").run()
