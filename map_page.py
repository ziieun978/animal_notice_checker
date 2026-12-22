"""보호소 위치를 지도에 보여 주고, 핀을 누르면 그곳의 공고를 보여 준다."""
import math
import os
import re

import streamlit as st
from dotenv import load_dotenv

from kakao_map import show_map
from location import LocationError, find_locations
from notices import NoticeError, fetch_notices

PAGE_SIZE = 12
# 공고마다 옛 이름과 새 이름을 섞어 쓰므로 새 이름으로 맞춘다
NEW_REGION = {
    "강원도": "강원특별자치도",
    "전라북도": "전북특별자치도",
    "전라남도": "전남광주통합특별시",
    "광주광역시": "전남광주통합특별시",
}


# 공고와 좌표는 파일로 남기지 않고 1시간만 기억한다
@st.cache_data(ttl=3600, show_spinner="최신 공고를 받고 있어요")
def load_notices():
    return fetch_notices()


@st.cache_data(ttl=3600, show_spinner="보호소 위치를 찾고 있어요")
def load_locations(addresses):
    return find_locations(addresses)


def region_of(address):
    first = address.split(" ")[0]
    return NEW_REGION.get(first, first)


def short_age(age):
    """2026(60일미만)(년생) -> 2026년생 (60일 미만)"""
    year = re.match(r"\d{4}", age or "")
    if not year:
        return "나이 모름"
    return f"{year.group()}년생" + (" (60일 미만)" if "60일미만" in age else "")


def show_notices(rows, per_row):
    rows = sorted(rows, key=lambda n: n["happenDt"], reverse=True)
    address = rows[0]["careAddr"]
    page = 1
    pages = math.ceil(len(rows) / PAGE_SIZE)
    if pages > 1:
        page = st.number_input(f"쪽 (전체 {pages}쪽)", 1, pages, key=f"page-{address}")
    with st.container(key=f"cards-{address}"):
        columns = st.columns(per_row)
    for n, row in enumerate(rows[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]):
        with columns[n % per_row].container(border=True):
            if row["popfile1"]:
                # 배포한 https 화면에서도 보이게 사진 주소를 https로 바꾼다
                st.image(row["popfile1"].replace("http://", "https://", 1), width="stretch")
            st.markdown(f"**{row['upKindNm']}, {row['kindNm']}**")
            st.text(f"{row['colorCd']}, {short_age(row['age'])}\n{row['specialMark']}")
            st.caption(f"발견 장소: {row['happenPlace']}  \n공고 번호: {row['desertionNo']}")


# 카드 사진의 크기를 똑같이 맞춘다. 사진을 크게 보면 잘리지 않은 원본이 나온다
# 위쪽 빈 공간을 줄여 지도를 올린다
st.html("""<style>
[class*='st-key-cards'] img {aspect-ratio: 1; object-fit: cover;}
[data-testid='stMainBlockContainer'] {padding-top: 4.5rem;}
</style>""")
st.title("보호소 지도")
st.write("최근 14일 동안 구조되어 공고 중인 개와 고양이예요. 핀을 누르면 그 보호소의 공고가 나와요.")

load_dotenv()
if not os.getenv("KAKAO_JS_KEY"):
    st.error("지금은 지도를 보여 줄 수 없어요. (KAKAO_JS_KEY를 찾지 못함)")
    st.stop()

try:
    notices = load_notices()
    locations = load_locations(sorted({n["careAddr"] for n in notices}))
except (NoticeError, LocationError) as e:
    st.error(f"지금은 지도를 보여 줄 수 없어요. 잠시 뒤 다시 열어 주세요. ({e})")
    st.stop()

kind_side, region_side = st.columns(2, gap="large")
kind = kind_side.radio("동물 종류", ["전체", "개", "고양이"], horizontal=True)
regions = sorted({region_of(n["careAddr"]) for n in notices if n["careAddr"]})
region = region_side.selectbox("지역", ["전국"] + regions)

shelters = {}
for n in notices:
    if kind in ("전체", n["upKindNm"]) and (region == "전국" or region_of(n["careAddr"]) == region):
        shelters.setdefault(n["careAddr"], []).append(n)

pins, missing = [], []
for address, rows in shelters.items():
    name = ", ".join(sorted({n["careNm"] for n in rows}))
    if locations[address]:
        lat, lon = locations[address]
        pins.append({"address": address, "name": name, "count": len(rows), "lat": lat, "lon": lon,
                     "size": round(16 + 4 * math.sqrt(len(rows)))})
    else:
        missing.append((name, address, rows))

# PC에서는 지도와 공고가 나란히, 휴대폰에서는 위아래로 나온다
map_side, notice_side = st.columns([2, 1], gap="medium")

# 누른 핀을 노란색으로 칠하려고 지도를 그리기 전에 선택을 읽는다
picked = st.session_state.get("shelter_map", {}).get("address")
with map_side:
    # 전국에서는 핀이 많아 숫자가 겹치므로 지역을 골랐을 때만 공고 수를 적는다
    picked = show_map(os.environ["KAKAO_JS_KEY"], pins, picked, view=f"{kind}-{region}",
                      show_count=region != "전국")
    if missing:
        with st.expander(f"위치 확인 불가: 보호소 {len(missing)}곳"):
            for name, address, rows in missing:
                if st.toggle(f"{name} ({len(rows)}건), {address}", key=f"missing-{address}"):
                    show_notices(rows, per_row=2)

with notice_side:
    if picked in shelters:
        rows = shelters[picked]
        st.subheader(f"{', '.join(sorted({n['careNm'] for n in rows}))} ({len(rows)}건)")
        st.write(picked)
        show_notices(rows, per_row=1)
    elif shelters:
        st.info("지도에서 핀을 눌러 주세요. 핀이 클수록 공고가 많아요.")
    else:
        st.info("고른 조건에 맞는 공고가 없어요.")
