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
from screens.look import jump_button
from screens.plain import plain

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


def short_names(rows):
    """보호소 이름이 여러 개면 공고가 가장 많은 곳만 쓰기: 동부동물보호협회 외 3곳"""
    names = [name for name, count in Counter(n["careNm"] for n in rows).most_common()]
    return names[0] if len(names) == 1 else f"{names[0]} 외 {len(names) - 1}곳"


def show_cards(rows):
    # 한 줄에 몇 개씩 놓을지는 아래 CSS에서 화면 너비에 맞춰 정하기
    for row in rows:
        with st.container():
            if row["popfile1"]:
                # 배포한 https 화면에서도 보이게 사진 주소를 https로 바꾸기
                st.image(row["popfile1"].replace("http://", "https://", 1), width="stretch")
            # 동물 종류의 "기타"와 헷갈리지 않게 품종이라고 적기
            breed = "품종 기타" if row["kindNm"] == "기타" else row["kindNm"]
            st.markdown(f"#### {plain(breed)}, {SEX.get(row['sexCd'], '성별 모름')}")
            st.text(f"{rescue_day(row['happenDt'])} 구조\n{row['happenPlace']}")
            with st.expander("더 보기"):
                st.text(f"{row['colorCd']}, {short_age(row['age'])}\n{row['specialMark']}")
                st.caption(f"보호소: {plain(row['careNm'])}  \n주소: {plain(row['careAddr'])}  \n"
                           f"공고 번호: {plain(row['noticeNo'])}")


def pick_region(view):
    # 지도에서 누른 시·도를 위쪽의 지역 칸에 넣기
    st.session_state["region"] = st.session_state[f"map-{view}"]["region"]


def show_country():
    st.session_state["region"] = "전국"


def clear_pin():
    # 번호가 바뀌면 지도를 새로 그려서 누른 핀이 풀림
    st.session_state["map_round"] = st.session_state.get("map_round", 0) + 1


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
        st.error("지금은 지도를 보여 줄 수 없어요. 목록에서 찾아 주세요.")
        return None

    pins = [{"address": address, "name": short_names(group), "count": len(group),
             "lat": locations[address][0], "lon": locations[address][1],
             "size": round(16 + 4 * math.sqrt(len(group)))}
            for address, group in shelters.items() if locations[address]]
    # 누른 핀을 노란색으로 칠하려고 지도를 그리기 전에 선택을 읽기
    picked = st.session_state.get(f"map-{view}", {}).get("address")
    picked = show_map(os.environ["KAKAO_JS_KEY"], pins, picked, view=view, show_count=len(pins) <= 40)
    if len(pins) < len(shelters):
        st.caption(f"위치를 찾지 못한 보호소 {len(shelters) - len(pins)}곳은 지도에 없어요. 목록에는 나와요.")
    if picked in shelters:
        return picked
    if pins:
        st.caption("핀을 누르면 목록에 그 보호소의 공고만 나와요.")
    return None


st.html("""<style>
/* 카드 사진의 크기를 똑같이 맞추기. 사진을 크게 보면 잘리지 않은 원본이 나옴 */
[class*='st-key-cards'] img {aspect-ratio: 1; object-fit: cover; border-radius: 8px;}
[class*='st-key-cards'] h4 {padding: 0 0 6px;}
[class*='st-key-cards'] {display: grid; gap: 24px 20px; align-items: start;}
[class*='st-key-cards'] > * {min-width: 0;}
.st-key-cards-list {grid-template-columns: repeat(3, minmax(0, 1fr));}
.st-key-cards-similar {grid-template-columns: repeat(5, minmax(0, 1fr));}
[class*='st-key-cards'] [data-testid='stVerticalBlock'] {gap: 8px;}
/* "더 보기"를 상자 대신 글자 버튼처럼 보이게 하기 */
[class*='st-key-cards'] [data-testid='stExpander'] details {border: 0;}
[class*='st-key-cards'] [data-testid='stExpander'] summary {padding: 4px 0; min-height: 44px; color: #0F6B57; font-weight: 700; background: none;}
[class*='st-key-cards'] [data-testid='stExpanderDetails'] {padding: 0 0 8px;}
/* 사진 올리는 칸을 한 줄로 줄이고 버튼만 남기기 */
.st-key-photo-strip {background: #EAF1EE; border-radius: 8px; padding: 14px 18px;}
.st-key-photo-strip [data-testid='stFileUploaderDropzone'] {padding: 0; min-height: 0; border: 0; background: none; justify-content: flex-end;}
.st-key-photo-strip [data-testid='stFileUploaderDropzone']:has([data-testid='stFileUploaderDropzoneInstructions']) button::after {content: '사진 올려서 찾기';}
/* PC에서는 목록을 내려도 지도가 따라오게 하고, 휴대폰에서만 쓰는 버튼은 숨기기. 지도 아래 버튼이 가려지지 않게 화면 아래에 맞추기 */
@media (min-width: 641px) {
  [data-testid='stColumn']:has(.st-key-map-box) {position: sticky; bottom: 1rem; align-self: flex-end;}
  .st-key-to-list {display: none;}
}
@media (max-width: 640px) {
  .st-key-photo-strip [data-testid='stFileUploaderDropzone'] {justify-content: flex-start;}
  /* 휴대폰에서는 카드를 한 줄에 2개씩 */
  [class*='st-key-cards'] {grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px 16px;}
}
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

kind_side, region_side, shelter_side = st.columns([4, 3, 3])
kind = kind_side.radio("동물 종류", ["개", "고양이", "기타"], horizontal=True, key="upKindNm-find")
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
search = False
with st.container(key="photo-strip"):
    text_side, photo_side = st.columns([3, 2], vertical_alignment="center")
    text_side.markdown("**찾는 동물의 사진이 있나요?**  \n사진이 가까운 순서로 공고를 5건까지 보여 줘요. 같은 동물이라는 뜻은 아니에요.")
    photo = photo_side.file_uploader("찾는 동물의 사진", type=["jpg", "jpeg", "png"], label_visibility="collapsed")
    image = load_image(photo.getvalue()) if photo else None
    if image is not None:
        text_side.image(photo, width=120)
        left = sum(bool(n["popfile1"]) and n["popfile1"] not in vectors for n in rows)
        if left and kind != "기타":
            photo_side.caption(f"처음 보는 사진이 {left}장 있어서 {math.ceil(left * SECONDS_PER_PHOTO / 10) * 10}초쯤 "
                               "걸려요. 지역을 고르면 빨라져요. 찾는 동안 다른 곳을 누르면 멈춰요.")
        search = photo_side.button("비슷한 후보 찾기", type="primary", width="stretch", disabled=not rows or kind == "기타")
    elif photo:
        photo_side.error("사진을 열 수 없어요. 다른 사진을 올려 주세요.")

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
                   "닮은 동물이 있으면 보호소 전화번호를 검색해 '더 보기'에 있는 공고 번호를 알려 주세요.")
        with st.container(key="cards-similar"):
            show_cards(result["found"])
    else:
        st.info("공고 사진을 확인하지 못해 후보를 고르지 못했어요. 잠시 뒤 다시 눌러 주세요.")
    if result["failed"]:
        st.info(f"사진을 확인하지 못한 공고가 {result['failed']}건 있어요. 아래 목록에서 직접 확인해 주세요.")

# PC에서는 지도와 목록이 나란히, 휴대폰에서는 위아래로 나옴
map_side, list_side = st.columns([2, 3], gap="large")
with map_side, st.container(key="map-box"):
    with st.container(key="to-list"):
        jump_button("지도 건너뛰고 목록 보기", "list-top", key="jump-list", block="start")
    view, picked = f"{kind}-{region}-{shelter}-{st.session_state.get('map_round', 0)}", None
    if not os.getenv("KAKAO_JS_KEY"):
        print("공고 찾기: KAKAO_JS_KEY를 찾지 못함")  # 원인은 화면 대신 서버 기록에 남기기
        st.error("지금은 지도를 보여 줄 수 없어요. 목록에서 찾아 주세요.")
    elif rows and place == "전국":
        show_region_map(rows, view)
    elif rows:
        picked = show_shelter_map(rows, view)
    if picked:
        rows = [n for n in rows if n["careAddr"] == picked]
        place = short_names(rows)
        with st.container(border=True):
            st.markdown(f"**{plain(place)}**  \n{kind} 공고 {len(rows)}건을 보고 있어요")
        st.button("누른 핀 풀기", on_click=clear_pin, width="stretch")
    if region != "전국":
        st.button("전국 지도 보기", on_click=show_country, width="stretch")

with list_side:
    with st.container(key="list-top"):
        st.subheader(plain(f"{place} {kind} 공고 {len(rows)}건"))
    if not rows:
        st.info(f"이 조건으로 지금 공고 중인 {kind} 공고가 없어요. 가까운 다른 지역도 골라 보고, 보호소에 전화로도 물어봐 주세요.")
    rows = sorted(rows, key=lambda n: n["happenDt"], reverse=True)
    pages = math.ceil(len(rows) / PAGE_SIZE)
    page = 1
    if rows:
        st.caption("최근에 구조된 순서")
    cards = st.container(key="cards-list")  # 쪽 번호를 카드 아래에 두려고 카드 자리를 먼저 잡기
    if pages > 1:
        page = st.pagination(pages, key=f"page-{kind}-{region}-{place}")
        jump_button("목록 위로", "list-top", key="jump-top", block="start")
    with cards:
        show_cards(rows[(page - 1) * PAGE_SIZE:page * PAGE_SIZE])
