"""클라우드 서버에서 공공 API와 카카오 API가 되는지 확인하는 시험 앱. 확인이 끝나면 지운다."""
import os
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

import requests
import streamlit as st

KEYS = ["ANIMAL_API_KEY", "URL", "KAKAO_REST_API_KEY"]
KST = timezone(timedelta(hours=9))


def ask_animal():
    today = datetime.now(KST)
    params = {"serviceKey": unquote(os.environ["ANIMAL_API_KEY"]), "state": "notice", "_type": "json",
              "bgnde": (today - timedelta(days=7)).strftime("%Y%m%d"), "endde": today.strftime("%Y%m%d"),
              "numOfRows": 1000, "pageNo": 1}
    r = requests.get(os.environ["URL"], params=params, timeout=30)
    code = re.search(r"(?:resultCode|returnReasonCode)\W+(\d+)", r.text)
    code = code.group(1) if code else "없음"
    count = re.search(r'"totalCount"\W+(\d+)', r.text)
    return r.status_code == 200 and code == "00", f"HTTP {r.status_code}, 코드 {code}, 공고 {count.group(1) if count else 0}건"


def ask_kakao():
    r = requests.get("https://dapi.kakao.com/v2/local/search/address.json", params={"query": "서울특별시 중구 세종대로 110"},
                     headers={"Authorization": f"KakaoAK {os.environ['KAKAO_REST_API_KEY']}"}, timeout=10)
    return r.status_code == 200, f"HTTP {r.status_code}"


# 누가 여러 번 눌러도 API를 많이 부르지 않게 5분 동안은 같은 결과를 보여 준다
@st.cache_data(ttl=300, show_spinner="API를 5번씩 불러 보고 있어요")
def run_test():
    rows = []
    for name, ask in [("공공 API", ask_animal), ("카카오 주소 검색", ask_kakao)]:
        for number in range(1, 6):
            start = time.time()
            try:
                ok, detail = ask()
            except requests.RequestException as e:
                # 오류 메시지에는 키가 든 주소가 있어서 오류 종류만 남긴다
                ok, detail = False, type(e).__name__
            rows.append({"API": name, "번째": number, "결과": "성공" if ok else "실패",
                         "걸린 시간(초)": round(time.time() - start, 1), "내용": detail})
    return rows


st.title("클라우드 API 시험")
st.write(f"서버 시각: {datetime.now():%Y-%m-%d %H:%M}, 한국 시각: {datetime.now(KST):%Y-%m-%d %H:%M}")
missing = [name for name in KEYS if not os.getenv(name)]
if missing:
    st.error(f"Secrets에 없는 이름: {', '.join(missing)}")
elif st.button("시험하기", type="primary"):
    st.table(run_test())
