"""클라우드 서버에서 공공 API와 카카오 API가 되는지 확인하는 시험 앱. 확인이 끝나면 지운다."""
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote

import psutil
import requests
import streamlit as st

KEYS = ["ANIMAL_API_KEY", "URL", "KAKAO_REST_API_KEY"]
KST = timezone(timedelta(hours=9))
PHOTOS = 100
CHUNK = 16  # 본 앱처럼 16장씩 받는다
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # 본 앱의 코드를 그대로 불러온다


def get_animal():
    today = datetime.now(KST)
    params = {"serviceKey": unquote(os.environ["ANIMAL_API_KEY"]), "state": "notice", "_type": "json",
              "bgnde": (today - timedelta(days=7)).strftime("%Y%m%d"), "endde": today.strftime("%Y%m%d"),
              "numOfRows": 1000, "pageNo": 1}
    return requests.get(os.environ["URL"], params=params, timeout=30)


def ask_animal():
    r = get_animal()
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


def memory_limit():
    """서버가 이 앱에 허락한 메모리(MB). 알 수 없으면 None."""
    for path in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        if Path(path).exists():
            text = Path(path).read_text().strip()
            return round(int(text) / 2**20) if text.isdigit() else None
    return None


@st.cache_data(ttl=600, show_spinner=f"사진 {PHOTOS}장을 받고 계산하고 있어요. 몇 분 걸릴 수 있어요")
def run_photo_test():
    rows = []

    def record(step, seconds, detail=""):
        memory = round(psutil.Process().memory_info().rss / 2**20)
        rows.append({"단계": step, "걸린 시간(초)": round(seconds, 1), "메모리(MB)": memory, "내용": detail})
        print(rows[-1], flush=True)  # 메모리가 넘쳐 앱이 꺼져도 어디까지 됐는지 기록에 남는다

    record("시작", 0)
    start = time.time()
    items = get_animal().json()["response"]["body"]["items"]["item"]
    urls = [item["popfile1"] for item in items if item.get("popfile1")][:PHOTOS]
    record("공고 받기", time.time() - start, f"사진 주소 {len(urls)}개")

    start = time.time()
    import similar

    # 우리 모델은 아직 공개하지 않아서, 크기가 같은 기본 CLIP으로 시험한다
    similar.MODEL = "openai/clip-vit-base-patch32"
    similar.get_model()
    record("CLIP 불러오기", time.time() - start)

    downloading = computing = 0.0
    done = failed = 0
    with ThreadPoolExecutor(8) as pool:
        for begin in range(0, len(urls), CHUNK):
            start = time.time()
            photos = list(pool.map(similar.download, urls[begin:begin + CHUNK]))
            downloading += time.time() - start
            start = time.time()
            for photo in photos:
                if photo is None:
                    failed += 1
                else:
                    similar.to_vector(photo)
                    done += 1
            computing += time.time() - start
            record(f"사진 {begin + len(photos)}장까지", downloading + computing,
                   f"받기 {downloading:.1f}초, 계산 {computing:.1f}초, 성공 {done}장, 실패 {failed}장")
    return rows


st.title("클라우드 API 시험")
st.write(f"서버 시각: {datetime.now():%Y-%m-%d %H:%M}, 한국 시각: {datetime.now(KST):%Y-%m-%d %H:%M}")
missing = [name for name in KEYS if not os.getenv(name)]
if missing:
    st.error(f"Secrets에 없는 이름: {', '.join(missing)}")
else:
    if st.button("시험하기", type="primary"):
        st.table(run_test())
    if st.button("사진과 메모리 시험하기", type="primary"):
        st.write(f"서버가 허락한 메모리: {memory_limit() or '모름'}MB")
        st.table(run_photo_test())
