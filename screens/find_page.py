"""공고 중인 동물을 조건, 사진, 지도로 찾는 화면. main.py가 불러옴"""
import math
import os
import re
import time
from collections import Counter

import streamlit as st

from find.kakao_map import show_map, show_regions
from find.location import LocationError, find_locations
from find.notices import NoticeError, region_of, short_age
from check.photo_check import load_image
from find.preload import MAX_AGE, data, load_notices, vectors
from screens.plain import plain

PER_ROW = 4
PAGE_SIZE = 12
SECONDS_PER_PHOTO = 0.5  # 서버 사진 한 장을 받고 계산하는 데 걸린 시간
SEX = {"M": "수컷", "F": "암컷"}


# 좌표는 파일로 남기지 않고 1시간만 기억
@st.cache_data(ttl=3600, show_spinner="보호소 위치를 찾고 있어요")
def load_locations(addresses):
    return find_locations(addresses)


def rescue_day(day):
    """20261220 -> 12월 20일"""
    return f"{int(day[4:6])}월 {int(day[6:8])}일" if re.fullmatch(r"\d{8}", day or "") else "모름"


def show_cards(rows, per_row):
    # 모바일
    for start in range(0, len(rows), per_row):
        for column, row in zip(st.columns(per_row), rows[start:start + per_row]):
            with column.container(border=True):
                if row["popfile1"]:
                    # 배포한 https 화면에서도 보이게 사진 주소를 https로 바꾸기
                    st.image(row["popfile1"].replace("http://", "https://", 1), width="stretch")
                st.markdown(f"**{plain(row['kindNm'])}**")
                st.text(f"{SEX.get(row['sexCd'], '성별 모름')}, {row['colorCd']}, {short_age(row['age'])}\n{row['specialMark']}")
                st.caption(f"구조한 날: {rescue_day(row['happenDt'])}  \n발견 장소: {plain(row['happenPlace'])}  \n"
                           f"보호소: {plain(row['careNm'])}  \n주소: {plain(row['careAddr'])}  \n"
                           f"공고 번호: {plain(row['noticeNo'])}")


def pick_region(view):
    # 지도에서 누른 시·도를 위쪽의 지역 칸에 넣기
    st.session_state["region"] = st.session_state[f"map-{view}"]["region"]


def show_region_map(rows, view):
    counts = Counter(region_of(n["careAddr"]) for n in rows if n["careAddr"])
    show_regions(os.environ["KAKAO_JS_KEY"], counts, view, lambda: pick_region(view))
    st.caption("숫자는 공고 수이고, 많을수록 색이 진해요. 지역을 누르면 그 지역의 보호소가 나와요.  \n"
               "경계: 통계청 SGIS(공공누리 제1유형), 가공: [vuski/admdongkor](https://github.com/vuski/admdongkor)([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.ko)), "
               "이 앱에서 경계를 단순하게 줄임")


def show_shelter_map(rows, view):
    """보호소를 지도에 보여 주고, 누른 보호소의 주소를 돌려주기"""
    shelters = {}
    for row in rows:
        shelters.setdefault(row["careAddr"], []).append(row)
    try:
        locations = load_locations(sorted(shelters))
    except LocationError as e:
        print(f"공고 찾기: {e}")
        st.error("지금은 지도를 보여 줄 수 없어요. 아래 목록에서 찾아 주세요.")
        return None

    pins = [{"address": address, "name": ", ".join(sorted({n["careNm"] for n in group})), "count": len(group),
             "lat": locations[address][0], "lon": locations[address][1],
             "size": round(16 + 4 * math.sqrt(len(group)))}
            for address, group in shelters.items() if locations[address]]
    # 누른 핀을 노란색으로 칠하려고 지도를 그리기 전에 선택을 읽기
    picked = st.session_state.get(f"map-{view}", {}).get("address")
    picked = show_map(os.environ["KAKAO_JS_KEY"], pins, picked, view=view, show_count=len(pins) <= 40)
    if len(pins) < len(shelters):
        st.caption(f"위치를 찾지 못한 보호소 {len(shelters) - len(pins)}곳은 지도에 없어요. 아래 목록에는 나와요.")
    back = "전국 지도로 돌아가려면 위쪽 '보호소가 있는 지역'에서 '전국'을 골라 주세요."
    if picked in shelters:
        st.caption(f"노란 핀 보호소의 공고만 보고 있어요. 모두 다시 보려면 '지도로 보기'를 꺼 주세요. {back}")
        return picked
    if pins:
        st.caption(f"핀을 누르면 아래 목록에 그 보호소의 공고만 나와요. {back}")
    return None


# 카드 사진의 크기를 똑같이 맞추기. 사진을 크게 보면 잘리지 않은 원본이 나옴
st.html("""<style>
[class*='st-key-cards'] img {aspect-ratio: 1; object-fit: cover;}
[data-testid='stMainBlockContainer'] {padding-top: 4.5rem;}
</style>""")
st.title("공고 찾기")
st.write("최근 14일 동안 구조되어 공고 중인 동물이에요. 지역을 고르거나 사진을 올려 찾아보세요. "
         "더 일찍 구조됐거나 공고가 끝난 동물은 여기에 나오지 않으니, 보호소에 전화로도 물어봐 주세요.")

try:
    with st.spinner("최신 공고를 받고 있어요"):
        notices = load_notices()
except NoticeError as e:
    print(f"공고 찾기: {e}")
    st.error("지금은 공고를 받을 수 없어요. 잠시 뒤 다시 열어 주세요.")
    st.stop()
if time.time() - data["time"] > MAX_AGE:
    st.warning(f"새 공고를 받지 못해서 {int((time.time() - data['time']) / 3600)}시간 전에 받은 목록을 보여 주고 있어요.")

kind_side, region_side, shelter_side = st.columns(3)
kind = kind_side.radio("동물 종류", ["개", "고양이", "기타"], horizontal=True)
regions = ["전국"] + sorted({region_of(n["careAddr"]) for n in notices if n["careAddr"]})
if st.session_state.get("region") not in regions:  # 새 공고 목록에서 사라진 지역이면 전국으로 돌아가기
    st.session_state["region"] = "전국"
region = region_side.selectbox("보호소가 있는 지역", regions, key="region")
rows = [n for n in notices if n["upKindNm"] == kind and region in ("전국", region_of(n["careAddr"]))]
# 조건이 바뀌면 보호소 선택이 처음으로 돌아가게 key를 바꾸기
shelter = shelter_side.selectbox("보호소", ["전체"] + sorted({n["careNm"] for n in rows}), key=f"shelter-{kind}-{region}")
if shelter != "전체":
    rows = [n for n in rows if n["careNm"] == shelter]
place = region if shelter == "전체" else shelter

if kind == "기타":
    st.info("토끼, 새처럼 개와 고양이가 아닌 동물이에요. 공고에 종류가 적혀 있지 않은 때가 많아서 사진을 보고 찾아 주세요. "
            "사진으로 찾기는 개와 고양이만 할 수 있어요.")
with st.container(border=True):
    photo_side, button_side = st.columns(2, gap="large")
    photo = photo_side.file_uploader("찾는 동물의 사진이 있으면 올려 주세요 (선택)", type=["jpg", "jpeg", "png"])
    image = load_image(photo.getvalue()) if photo else None
    if image is not None:
        button_side.image(photo, width=160)
        left = sum(bool(n["popfile1"]) and n["popfile1"] not in vectors for n in rows)
        if left and kind != "기타":
            button_side.caption(f"처음 보는 사진이 {left}장 있어서 {math.ceil(left * SECONDS_PER_PHOTO / 10) * 10}초쯤 "
                                "걸려요. 지역을 고르면 빨라져요. 찾는 동안 다른 곳을 누르면 멈춰요.")
    elif photo:
        photo_side.error("사진을 열 수 없어요. 다른 사진을 올려 주세요.")
    search = button_side.button("비슷한 후보 찾기", type="primary", width="stretch", disabled=image is None or not rows or kind == "기타")

if search:
    with st.spinner("찾을 준비를 하고 있어요"):
        from find import similar  # 불러오는 데 오래 걸려서 찾을 때만 부르기
    if not similar.MODEL.exists():
        print("공고 찾기: 학습한 모델을 찾지 못함")
        st.error("지금은 비슷한 후보를 찾을 수 없어요. 아래 목록에서 직접 찾아 주세요.")
    else:
        bar = st.progress(0.0, "공고 사진을 살펴보고 있어요")
        found, failed = similar.find_similar(
            image, rows, vectors,
            lambda done, total: bar.progress(done / total, f"공고 사진을 살펴보고 있어요 ({done}/{total})"))
        bar.empty()
        # 다른 것을 누르거나 메뉴를 옮겨도 남게 결과를 저장해 두기. 올린 사진은 저장하지 않기
        st.session_state["similar"] = {"photo": photo.file_id, "title": f"{place} {kind} 공고, 사진이 가까운 순서",
                                       "found": found, "failed": failed}

result = st.session_state.get("similar")
# 새 사진을 올렸거나 기타를 골랐으면 이전 후보를 보여 주지 않기
if result and kind != "기타" and (photo is None or photo.file_id == result["photo"]):
    st.subheader(plain(result["title"]))
    if result["found"]:
        st.warning("닮은 동물이 없어도 사진이 가까운 순서로 5건까지 보여 줘요. 같은 동물이라는 뜻이 아니에요. "
                   "여기에 없어도 보호소에 있을 수 있으니, 아래 목록과 가까운 다른 지역도 찾아봐 주세요. "
                   "닮은 동물이 있으면 보호소 전화번호를 검색해 공고 번호를 알려 주세요.")
        with st.container(key="cards-similar"):
            show_cards(result["found"], per_row=5)
    else:
        st.info("공고 사진을 확인하지 못해 후보를 고르지 못했어요. 잠시 뒤 다시 눌러 주세요.")
    if result["failed"]:
        st.info(f"사진을 확인하지 못한 공고가 {result['failed']}건 있어요. 아래 목록에서 직접 확인해 주세요.")

if st.toggle("지도로 보기") and rows:
    view, picked = f"{kind}-{region}-{shelter}", None
    if not os.getenv("KAKAO_JS_KEY"):
        print("공고 찾기: KAKAO_JS_KEY를 찾지 못함")  # 원인은 화면 대신 서버 기록에 남기기
        st.error("지금은 지도를 보여 줄 수 없어요. 아래 목록에서 찾아 주세요.")
    elif place == "전국":
        show_region_map(rows, view)
    else:
        picked = show_shelter_map(rows, view)
    if picked:
        rows = [n for n in rows if n["careAddr"] == picked]
        place = ", ".join(sorted({n["careNm"] for n in rows}))

st.subheader(plain(f"{place} {kind} 공고 {len(rows)}건"))
if not rows:
    st.info(f"이 조건으로 지금 공고 중인 {kind} 공고가 없어요. 가까운 다른 지역도 골라 보고, 보호소에 전화로도 물어봐 주세요.")
rows = sorted(rows, key=lambda n: n["happenDt"], reverse=True)
pages = math.ceil(len(rows) / PAGE_SIZE)
page = 1
if pages > 1:
    page = st.number_input(f"쪽 (전체 {pages}쪽, 최근에 구조된 순서)", 1, pages, key=f"page-{kind}-{region}-{place}")
with st.container(key="cards-list"):
    show_cards(rows[(page - 1) * PAGE_SIZE:page * PAGE_SIZE], PER_ROW)
