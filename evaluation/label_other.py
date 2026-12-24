"""기타 동물 사진에 눈으로 본 종류를 붙이는 화면. 실행: streamlit run evaluation/label_other.py"""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

FOLDER = Path("data/other")
LABELS = FOLDER / "labels.csv"
GOAL = 30
SKIP = "빼기"
# AI에게도 같은 목록에서 고르게 하기. 결과를 본 뒤에는 바꾸지 않기
KINDS = ["토끼", "닭", "오리", "거위", "앵무새", "그 밖의 새", "햄스터", "기니피그", "고슴도치", "페럿", "다람쥐",
         "거북", "도마뱀", "뱀", "염소", "양", "돼지", "소", "말", "너구리", "그 밖의 동물"]


def save(rows):
    pd.DataFrame(rows, columns=["desertionNo", "kind"]).to_csv(LABELS, index=False, encoding="utf-8-sig")


st.title("기타 동물 정답 붙이기")

ids = json.loads((FOLDER / "ids.json").read_text(encoding="utf-8"))
rows = pd.read_csv(LABELS, dtype=str).to_dict("records") if LABELS.exists() else []
used = sum(r["kind"] != SKIP for r in rows)
st.progress(min(used / GOAL, 1.0), text=f"{used} / {GOAL}장 완료 (뺀 사진 {len(rows) - used}장)")

if rows and st.button("직전 정답 취소"):
    save(rows[:-1])
    st.rerun()

if used >= GOAL or len(rows) == len(ids):
    st.success(f"끝났습니다. 정답 {used}장")
    st.table(pd.DataFrame(rows)["kind"].value_counts())
    st.stop()

current = ids[len(rows)]
st.image(str(FOLDER / f"{current}.jpg"), width=500)
with st.form(f"label_{current}"):
    kind = st.radio("어떤 동물인가요?", KINDS, index=None, horizontal=True)
    skip = st.checkbox("빼기: 사람 얼굴이나 연락처가 보임, 종류를 알아볼 수 없음, 서로 다른 동물이 함께 있음")
    if st.form_submit_button("저장하고 다음"):
        if kind is None and not skip:
            st.error("종류를 고르거나 빼기를 체크해 주세요.")
        else:
            save(rows + [{"desertionNo": current, "kind": SKIP if skip else kind}])
            st.rerun()
