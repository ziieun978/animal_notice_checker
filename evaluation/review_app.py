"""잘림으로 고른 사진만 다시 보며 '사진 밖으로 나감'과 '가려짐'을 나누는 화면."""
from pathlib import Path

import pandas as pd
import streamlit as st

EVAL = Path("data/eval")
REVIEW = EVAL / "cropped_review.csv"  # labels.csv는 고치지 않고 따로 저장한다
CHOICES = ["사진 밖으로 나감", "가려짐", "둘 다 아님"]


def save(rows):
    pd.DataFrame(rows, columns=["desertionNo", "kind"]).to_csv(
        REVIEW, index=False, encoding="utf-8-sig")


st.title("잘림 사진 다시 보기")

labels = pd.read_csv(EVAL / "labels.csv", dtype={"desertionNo": str})
ids = labels[(labels["animal_count"] == "한 마리") & labels["cropped"]]["desertionNo"].tolist()
rows = []
if REVIEW.exists():
    rows = pd.read_csv(REVIEW, dtype=str).to_dict("records")

done = {r["desertionNo"] for r in rows}
todo = [i for i in ids if i not in done]
st.progress(1 - len(todo) / len(ids), text=f"{len(ids) - len(todo)} / {len(ids)}장 완료")

if rows and st.button("직전 선택 취소"):
    save(rows[:-1])
    st.rerun()

if not todo:
    st.success("모두 나눴습니다.")
    st.stop()

current = todo[0]
st.image(str(EVAL / "images" / f"{current}.jpg"), width=500)
st.markdown(
    "- **사진 밖으로 나감:** 머리·몸통·다리 일부가 사진 끝에서 끊김. 가려진 곳이 함께 있어도 이것을 고름\n"
    "- **가려짐:** 사진 끝에서 끊기지 않았고, 담요·창살·손 등에 가려서 안 보임\n"
    "- **둘 다 아님:** 온몸이 보이거나 꼬리 끝만 나감")

with st.form(f"review_{current}"):
    kind = st.radio("이 사진은?", CHOICES, index=None)
    if st.form_submit_button("저장하고 다음"):
        if kind is None:
            st.error("하나를 골라 주세요.")
        else:
            save(rows + [{"desertionNo": current, "kind": kind}])
            st.rerun()
