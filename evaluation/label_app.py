"""평가용 사진에 눈으로 본 정답을 붙이는 화면."""
from pathlib import Path

import pandas as pd
import streamlit as st

EVAL = Path("data/eval")
LABELS = EVAL / "labels.csv"
COLUMNS = ["desertionNo", "animal_count", "small", "cropped", "dark", "blurry"]


def save(rows):
    pd.DataFrame(rows, columns=COLUMNS).to_csv(LABELS, index=False, encoding="utf-8-sig")


st.title("평가용 사진 정답 붙이기")

ids = pd.read_csv(EVAL / "notices.csv", dtype=str)["desertionNo"].tolist()
rows = []
if LABELS.exists():
    rows = pd.read_csv(LABELS, dtype={"desertionNo": str}).to_dict("records")

done = {r["desertionNo"] for r in rows}
todo = [i for i in ids if i not in done]
st.progress(len(done) / len(ids), text=f"{len(done)} / {len(ids)}장 완료")

if rows and st.button("직전 정답 취소"):
    save(rows[:-1])
    st.rerun()

if not todo:
    st.success("정답을 모두 붙였습니다.")
    one = pd.DataFrame(rows).query("animal_count == '한 마리'")
    st.write(f"한 마리 사진 {len(one)}장: 작음 {one['small'].sum()}건, "
             f"잘림 {one['cropped'].sum()}건, 어두움 {one['dark'].sum()}건, "
             f"흐림 {one['blurry'].sum()}건")
    st.stop()

current = todo[0]
st.image(str(EVAL / "images" / f"{current}.jpg"), width=500)

with st.form(f"label_{current}"):
    count = st.radio("동물 수 (다른 동물이 일부라도 보이면 여러 마리)", ["한 마리", "여러 마리", "안 보임"], index=None, horizontal=True)
    small = st.checkbox("작음: 확대하지 않고 봤을 때, 멀거나 작아서 얼굴이나 무늬를 알아보기 어려움")
    cropped = st.checkbox("잘림: 머리·몸통·다리 일부가 사진 밖으로 나감 (꼬리 끝, 담요·창살·손에 가려진 것은 제외)")
    dark = st.checkbox("어두움: 어두워서 동물을 알아보기 어려움")
    blurry = st.checkbox("흐림: 흔들리거나 초점이 안 맞음")
    if st.form_submit_button("저장하고 다음"):
        if count is None:
            st.error("동물 수를 골라 주세요.")
        else:
            save(rows + [dict(zip(COLUMNS, [current, count, small, cropped, dark, blurry]))])
            st.rerun()
