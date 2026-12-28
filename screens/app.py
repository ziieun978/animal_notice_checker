import json
from datetime import datetime
from pathlib import Path

import streamlit as st

from check.check_notice import check_notice
from check.intro import check_facts, clean, write_intro
from check.photo_check import PROBLEMS, draw_boxes, load_image
from check.photo_read import UNKNOWN, read_kind, read_photo
from find.notices import KST
from screens.look import copy_button, jump_button, mark_parts, show_steps
from screens.plain import plain

# 코드가 판단하지 못해 직원이 눈으로 확인하는 항목: (체크할 말, 체크하지 않았을 때 안내)
PHOTO_CHECKS = [
    ("얼굴이 잘 보여요", "얼굴이 보이게 찍어 주세요"),
    ("몸을 가린 것이 없어요", "담요나 창살에 가려지지 않게 찍어 주세요"),
]
# 개와 고양이가 아니면 사진을 자동으로 점검하지 않아서 직원이 확인하기
OTHER_CHECKS = [
    ("동물이 크게 나왔어요", "한 걸음 가까이에서 찍어 주세요"),
    ("몸 전체가 나왔어요", "몸이 잘리지 않게 찍어 주세요"),
    ("사진이 밝고 또렷해요", "밝은 곳에서 흔들리지 않게 찍어 주세요"),
]
# Groq가 특징 글을 확인하지 못했을 때만 보여 주기
TEXT_CHECKS = [
    ("성격을 적었어요", "사람을 잘 따르는지, 겁이 많은지 적어 주세요"),
    ("건강 상태를 적었어요", "아픈 곳이나 치료 중인 곳을 적어 주세요"),
    ("겉모습 특징을 적었어요", "목줄, 흉터, 무늬를 적어 주세요"),
]

# "칸으로 가기"를 눌렀을 때 옮겨 갈 칸. 성격과 건강은 접혀 있지 않은 특징 칸에 써도 됨. 여기에 없으면 사진 문제
PLACES = {"동물 종류 정보 없음": "otherKind", "털색 정보 없음": "colorCd", "발견 장소 정보 없음": "happenPlace",
          "발견 날짜 정보 없음": "happenDt",
          "몸무게 정보 없음": "weight", "나이 정보 없음": "age", "겉모습 특징 정보 없음": "specialMark",
          "성격 정보 없음": "specialMark", "건강 정보 없음": "specialMark"}

DEMO = Path("data/demo")  # evaluation/make_demo_set.py가 만듦
OPTIONAL = ["sfeSoci", "sfeHealth", "healthChk", "vaccinationChk"]
FIELDS = ["upKindNm", "otherKind", "colorCd", "happenPlace", "happenDt", "weight", "age", "specialMark", *OPTIONAL]
# 지어낸 공고. 점검 결과를 볼 수 있게 건강 정보를 일부러 뺌
EXAMPLE = {"upKindNm": "개", "colorCd": "갈색&흰색", "happenPlace": "행복공원 입구", "happenDt": "20261220",
           "weight": "5.2kg", "age": "2023년생", "specialMark": "빨간 목줄을 하고 있음, 사람을 잘 따름"}

READ_MESSAGES = {
    "no_animal": "사진에서 개나 고양이를 찾지 못해 읽지 않았어요. 다른 동물이면 아래에서 기타를 고르고, 털색과 특징을 직접 써 주세요.",
    "multiple": "동물이 여러 마리로 보여 읽지 않았어요. 털색과 특징을 직접 써 주세요.",
    "failed": "사진을 읽지 못했어요. 1분 뒤 다시 읽거나, 털색과 특징을 직접 써 주세요.",
    "open_failed": "사진을 열 수 없어요. 다른 사진을 올려 주세요.",
}


def clear_result():
    # 이전 동물의 결과와 소개글이 남지 않게 지우기
    for name in ("result", "boxed", "intro", "intro_status", "checked", "editing"):
        st.session_state.pop(name, None)


def new_photo():
    # 번호가 바뀌면 전에 올린 사진이 비워짐
    st.session_state["photo_round"] = st.session_state.get("photo_round", 0) + 1


def fill_form(values):
    """공고 내용을 입력 칸에 넣기. 값이 없는 칸은 비우기"""
    for field in FIELDS:
        st.session_state[field] = values.get(field) or (None if field == "upKindNm" else "")
    # 달력 칸에는 글자가 아니라 날짜를 넣어야 함. 공공 API는 20261214처럼 줌
    day = values.get("happenDt")
    st.session_state["happenDt"] = datetime.strptime(day, "%Y%m%d").date() if day else None
    new_photo()  # 전에 올린 사진이 공고 사진과 섞이지 않게 비우기
    st.session_state["ai"] = {}
    st.session_state.pop("ai_kind", None)
    clear_result()


def fill_from_photo(photo):
    """사진에서 읽은 털색과 특징을 채우기. 직원이 쓰거나 고친 칸은 그대로 두기"""
    clear_result()
    # 읽는 동안 직원이 다른 칸을 쓰면 화면이 처음부터 다시 실행됨. 읽은 답을 바로 담아 두어 또 읽지 않게 하기
    done = st.session_state.setdefault("reads", {})
    if photo.file_id not in done:
        image = load_image(photo.getvalue())
        done[photo.file_id] = read_photo(image) if image is not None else {"status": "open_failed"}
    read = done[photo.file_id]
    # AI가 고른 이전 동물의 종류가 새 사진에 남지 않게 지우기. 직원이 고친 종류는 그대로 두기
    if st.session_state.get("ai_kind") == picked_kind():
        st.session_state["upKindNm"], st.session_state["otherKind"] = None, ""
    st.session_state.pop("ai_kind", None)
    before, now = st.session_state.get("ai", {}), {}
    for field in ("colorCd", "specialMark"):
        text = st.session_state.get(field) or ""
        if not text.strip() or text == before.get(field):
            now[field] = st.session_state[field] = read.get(field, "")
    st.session_state["ai"] = now
    st.session_state["read_status"] = read["status"]


def picked_kind():
    return st.session_state.get("upKindNm"), st.session_state.get("otherKind") or ""


def want_kind(photo):
    """버튼을 누른 사진과 그때 고른 종류를 적어 두기. 읽는 일은 아래 화면에서 하기"""
    st.session_state.setdefault("kinds", {}).pop(photo.file_id, None)
    st.session_state["kind_wanted"] = photo.file_id, picked_kind()


def fill_kind(photo):
    """AI가 읽은 동물 종류를 칸에 넣기"""
    # 읽는 동안 화면이 다시 실행되어도 답이 사라지지 않게 바로 담아 두기
    kinds = st.session_state["kinds"]
    if photo.file_id not in kinds:
        image = load_image(photo.getvalue())
        kinds[photo.file_id] = read_kind(image) if image is not None else None
    kind = kinds[photo.file_id]
    if kind is None:
        st.session_state["kind_message"] = "종류를 읽지 못했어요. 1분 뒤 다시 누르거나 직접 써 주세요."
        return
    if kind in (UNKNOWN, "그 밖의 동물"):
        st.session_state["kind_message"] = "AI가 종류를 알아보지 못했어요. 정확히 몰라도 '새', '파충류'처럼 아는 만큼 써 주세요."
        return
    clear_result()
    if kind in ("개", "고양이"):
        st.session_state["upKindNm"], st.session_state["otherKind"] = kind, ""
    else:
        st.session_state["upKindNm"] = "기타"
        st.session_state["otherKind"] = "새" if kind == "그 밖의 새" else kind
    st.session_state["ai_kind"] = picked_kind()


def read_again():
    st.session_state["reads"].clear()
    st.session_state.pop("read_id", None)


def ai_note(place, field):
    text = st.session_state.get("ai", {}).get(field)
    if text and text == st.session_state[field]:
        place.caption(":yellow-background[AI가 채움] 맞는지 확인해 주세요")
        place.html(f"<style>.st-key-{field} input, .st-key-{field} textarea {{background: #FFFBE0;}}</style>")


def edit_intro():
    if "intro" not in st.session_state:  # 다시 점검하는 동안 누르면 소개글이 이미 지워져 있음
        return
    st.session_state["editing"] = True
    st.session_state["new_intro"] = st.session_state["intro"]


def stop_editing():
    st.session_state["editing"] = False


def with_guessed_age(notice):
    """유기동물의 나이는 짐작한 값이라, 소개글에 확실한 것처럼 쓰지 않게 "추정"을 붙이기"""
    age = clean("age", notice["age"])
    return notice | {"age": f"{age} 추정"} if age and "추정" not in age else notice


def check_intro(text):
    """소개글을 저장하고 입력한 사실과 비교하기"""
    # 검사가 끝난 뒤에 함께 저장해야, 검사하지 않은 글이 검사한 글처럼 보이지 않음
    checked = check_facts(with_guessed_age(st.session_state["facts"]), text)
    st.session_state["intro"], st.session_state["checked"] = text, checked


def make_intro(notice):
    """소개글 초안을 받아 사실 검사까지 하기"""
    # 만드는 도중에 멈추면 초안 버튼부터 다시 나오게 전 소개글을 먼저 지우기
    st.session_state.pop("intro", None)
    draft = write_intro(with_guessed_age(notice))
    st.session_state["intro_status"] = draft["status"]
    check_intro(draft["text"])


def not_a_problem(label):
    """직원이 보고 문제가 아니라고 한 사진 점검 결과를 빼기"""
    result = st.session_state.get("result")
    # 다시 점검하는 동안 누르거나 빠르게 두 번 누르면 아무것도 하지 않기
    if result is None or label in result.get("dismissed", []):
        return
    problems = [p for p in result["problems"] if p["label"] != label]
    st.session_state["result"] = result | {"problems": problems, "first": problems[:3],
                                           "dismissed": result.get("dismissed", []) + [label]}


def step():
    return 3 if "intro" in st.session_state else 2 if "result" in st.session_state else 1


def fill_demo():
    index = st.session_state["demo"]
    fill_form(demos[index]["notice"] if index is not None else {})


has_demo = (DEMO / "notices.json").exists()  # 시연용 공고는 내 PC에만 있음
title_side, example_side = st.columns([3, 1], vertical_alignment="bottom")
title_side.caption("유기동물 공고 점검 도우미, 포근. 우리 근처의 작은 발을 포근하게 살펴요.")
title_side.title("공고 점검")
title_side.write("공고를 올리기 전에 사진과 글에서 부족한 점을 찾아 드려요.")
if not has_demo:
    example_side.button("예시 글 넣어 보기", on_click=fill_form, args=(EXAMPLE,), width="stretch",
                        help="지어낸 공고예요. 사진은 직접 올려 주세요")
# 휴대폰에서는 위쪽 메뉴가 접혀서, 동물을 찾는 사람이 다른 화면을 못 볼 수 있음
st.page_link("screens/find_page.py", label="잃어버린 동물을 찾고 있나요? 여기를 눌러 주세요", icon="🔎")

steps = st.empty()
show_steps(steps, step())

# PC에서는 입력과 결과가 나란히, 휴대폰에서는 위아래로 나옴
input_side, result_side = st.columns(2, gap="large")

with input_side:
    st.subheader("1. 사진과 글 넣기")
    demo_photo = None
    if has_demo:
        demos = json.loads((DEMO / "notices.json").read_text(encoding="utf-8"))
        chosen = st.selectbox(
            "시연용 공고 불러오기", range(len(demos)), index=None, key="demo",
            placeholder="고르지 않으면 직접 입력해요", on_change=fill_demo,
            format_func=lambda n: f"{n + 1}. {demos[n]['notice']['upKindNm']}, {demos[n]['notice']['colorCd']}")
        if chosen is not None:
            demo_photo = (DEMO / demos[chosen]["photo"]).read_bytes()
            st.image(demo_photo, width=240, caption="아래에 새 사진을 올리면 그 사진으로 점검해요")

    # st.form을 쓰면 직원이 쓰던 글이 점검하기 전까지 전달되지 않아, AI가 빈칸으로 보고 덮어씀
    with st.container(key="photo-box"):
        photo = st.file_uploader("대표 사진 1장 (JPG, PNG)", type=["jpg", "jpeg", "png"],
                                 key=f"photo-{st.session_state.get('photo_round', 0)}")
        if photo is not None:
            if st.session_state.get("read_id") != photo.file_id:
                with st.spinner("사진에서 털색과 특징을 읽고 있어요"):
                    fill_from_photo(photo)
                st.session_state["read_id"] = photo.file_id
            # 올린 뒤에는 올리는 칸 대신 사진과 "사진 바꾸기"를 보여 주기
            st.html("<style>.st-key-photo-box [data-testid='stFileUploader'] {display: none;}</style>")
            left, right = st.columns([1, 2], vertical_alignment="center")
            if st.session_state["read_status"] != "open_failed":
                with left:
                    st.image(photo.getvalue(), width="stretch")
            with right:
                if st.session_state["read_status"] in READ_MESSAGES:
                    st.info(READ_MESSAGES[st.session_state["read_status"]])
                elif not all(st.session_state.get(field) for field in ("colorCd", "specialMark")):
                    st.info("사진에서 읽지 못한 칸이 있어요. 빈칸은 직접 써 주세요.")
                if st.session_state["read_status"] == "failed":
                    st.button("사진 다시 읽기", on_click=read_again)
                st.button("사진 바꾸기", on_click=new_photo)
        st.caption("사진을 올리면 동물이 있는 네모 부분을 잘라 AI 서비스(Groq)로 보내 털색과 특징을 채워요. "
                   "사람이나 연락처가 함께 찍힌 사진은 올리지 마세요.")

    # 읽는 동안 직원이 종류를 직접 고치면 AI의 답을 넣지 않기
    if photo is not None and st.session_state.get("kind_wanted") == (photo.file_id, picked_kind()):
        with st.spinner("사진에서 동물 종류를 읽고 있어요"):
            fill_kind(photo)
    st.session_state.pop("kind_wanted", None)

    # 처음부터 골라 두면 고양이 소개글에 "개"라고 적힐 수 있어서 비워 두기
    kind = st.radio("동물 종류", ["개", "고양이", "기타"], index=None, horizontal=True, key="upKindNm")
    kind_note = st.container()
    if kind == "기타":
        left, right = st.columns(2, vertical_alignment="bottom")
        kind = left.text_input("어떤 동물인가요?", placeholder="예: 토끼", key="otherKind").strip()
        if photo is not None:
            right.button("AI로 채우기", on_click=want_kind, args=(photo,), width="stretch")
            st.caption("종류를 모르면 버튼을 눌러 보세요. 사진 전체를 AI 서비스(Groq)로 보낼 수 있으니, 사람이나 연락처가 찍혔으면 직접 써 주세요.")
        if "kind_message" in st.session_state:
            st.info(st.session_state.pop("kind_message"))
    if st.session_state.get("ai_kind") == picked_kind():
        kind_note.caption(":yellow-background[AI가 채움] 동물 종류가 맞는지 확인해 주세요")

    with st.container(key="short-fields"):
        left, right = st.columns(2)
        lower_left, lower_middle, lower_right = st.columns([4, 3, 3])
    # 이름을 공공 API와 똑같이 맞춰서 check_notice()에 그대로 넣기
    place = left.text_input("발견 장소", key="happenPlace")
    # 달력에서 고르게 해서 없는 날짜와 미래 날짜를 막기
    date = right.date_input("발견 날짜", value=None, max_value=datetime.now(KST).date(), format="YYYY-MM-DD", key="happenDt")
    color = lower_left.text_input("털색", placeholder="예: 흰색", key="colorCd")
    color_note = lower_left.container()
    notice = {
        "upKindNm": kind,
        "colorCd": color,
        "happenPlace": place,
        "happenDt": str(date) if date else "",
        "weight": lower_middle.text_input("몸무게", placeholder="예: 3.5kg", key="weight"),
        "age": lower_right.text_input("나이 (추정)", placeholder="예: 2024년생", key="age"),
        "specialMark": st.text_area("특징", placeholder="예: 빨간 목줄, 사람을 좋아함", key="specialMark"),
    }
    ai_note(color_note, "colorCd")
    ai_note(st, "specialMark")
    st.caption("사진에 보이지 않는 특징 하나는 공고에 쓰지 말고 따로 적어 두세요. "
               "주인이라고 연락한 사람에게 물어보면 주인인지 확인하는 데 도움이 돼요.")

    # 이미 적힌 내용이 접힌 채로 점검에 들어가지 않게, 값이 있으면 펼쳐 두기
    with st.expander("**더 쓰면 좋아요** 사회성, 건강 상태, 검사, 예방접종", expanded=any(st.session_state.get(f) for f in OPTIONAL)):
        st.caption("성격과 건강은 특징 칸에 적었다면 비워 두어도 돼요.")
        left, right = st.columns(2)
        notice |= {
            "sfeSoci": left.text_input("사회성", placeholder="예: 온순함", key="sfeSoci"),
            "sfeHealth": right.text_input("건강 상태", placeholder="예: 양호", key="sfeHealth"),
            "healthChk": st.text_input("검사한 항목 (결과 말고 항목 이름)", placeholder="예: 사상충, 파보", key="healthChk"),
            "vaccinationChk": st.text_input("예방접종", placeholder="예: 종합백신", key="vaccinationChk"),
        }
    submitted = st.button("점검하기", type="primary", width="stretch")

if submitted:
    clear_result()
    if photo is None and demo_photo is None:
        input_side.error("사진을 올려 주세요.")
    else:
        with result_side, st.spinner("사진과 글을 점검하고 있어요"):
            image = load_image(photo.getvalue() if photo else demo_photo)
            # 체크할 때마다 화면이 다시 실행되므로 점검 결과를 저장해 두기
            result = check_notice(image, notice)
            st.session_state["result"] = result
            if image is not None:
                st.session_state["boxed"] = draw_boxes(image, result["boxes"])
        st.session_state["facts"] = notice
        # 번호가 바뀌면 체크가 모두 풀려서 이전 동물의 체크가 남지 않음
        st.session_state["round"] = st.session_state.get("round", 0) + 1

if "result" in st.session_state:
    with input_side:  # PC에서는 결과가 위쪽에 있어서, 점검한 뒤 바로 올라갈 수 있게 하기
        jump_button("결과 보기", "result-top", key="jump-result", block="start")

with result_side:
    with st.container(key="result-top"):
        st.subheader("2. 고칠 점 보기")
    if "result" not in st.session_state:
        st.info("사진과 글을 넣고 점검하기를 누르면 결과가 여기에 나와요.")
    if "result" in st.session_state:
        result = st.session_state["result"]
        if result["problems"]:
            st.markdown(f"**{len(result['problems'])}가지를 고치면 더 찾기 쉬운 공고가 돼요.**")
        elif result.get("dismissed") and not result["unchecked"]:
            # 직원이 문제를 모두 뺐으면 "부족한 점 1개"처럼 전에 센 말이 남지 않게 하기
            st.markdown("**고칠 점을 모두 확인했어요. 아래 '직접 확인해 주세요'도 봐 주세요.**")
        else:
            st.markdown(f"**{result['message']}**")
        saved = st.session_state["facts"]
        if saved["upKindNm"] is None:
            st.info("동물 종류를 고르지 않았어요. 개, 고양이, 기타 중에서 고르고 점검하기를 다시 눌러 주세요.")
        if notice != saved:
            st.info("글을 고쳤어요. 점검하기를 다시 눌러야 결과와 소개글에 반영돼요.")

        for number, problem in enumerate(result["first"], 1):
            with st.container(key=f"fix-{number}"):
                text_side, button_side = st.columns([3, 1], vertical_alignment="center")
            text_side.markdown(f"#### :yellow-background[{number}. {problem['label']}]")
            text_side.write(problem["advice"])
            place = PLACES.get(problem["label"], "photo-box")
            with button_side:
                jump_button("사진으로 가기" if place == "photo-box" else "칸으로 가기", place, key=f"jump-{number}")
        rest = result["problems"][len(result["first"]):]
        if rest:
            st.write("이것도 채워 주세요: " + ", ".join(problem["label"] for problem in rest))

        # 확인하지 못한 것은 "문제 없음"과 헷갈리지 않게 따로 보여 주기
        for name in result["unchecked"]:
            st.info(name)

        with st.container(key="boxed-row"):
            photo_side, check_side = st.columns([2, 3])
        if "boxed" in st.session_state:
            count = len(result["boxes"])
            if saved["upKindNm"] not in (None, "개", "고양이"):
                caption = "개와 고양이가 아니면 사진을 자동으로 점검하지 않아요."
            elif count == 0:
                caption = "AI가 이 사진에서 개나 고양이를 찾지 못했어요."
            elif count == 1:
                caption = "노란 박스가 AI가 찾은 동물이에요. 박스가 맞지 않으면 사진 점검 결과도 틀릴 수 있어요."
            else:
                caption = f"AI가 동물을 {count}마리로 봤어요. 사진 점검은 한 마리일 때만 해요."
            with photo_side:
                st.image(st.session_state["boxed"], width="stretch")
            check_side.write(caption)

        checks = list(PHOTO_CHECKS)
        if saved["upKindNm"] not in (None, "개", "고양이"):
            checks += OTHER_CHECKS
        if any(name.startswith("글:") for name in result["unchecked"]):
            checks += TEXT_CHECKS
        # 검은 털을 어두운 사진으로 보는 것처럼 점검이 틀리면 직원이 결과를 고치기
        photo_labels = [label for label, _ in PROBLEMS.values()]
        for problem in result["problems"]:
            if problem["label"] in photo_labels:
                check_side.button(f"괜찮아요: {problem['label']}", key=f"no-{problem['label']}",
                                  on_click=not_a_problem, args=(problem["label"],))
        if result.get("dismissed"):
            check_side.caption(f"내가 뺀 항목: {', '.join(result['dismissed'])}. 다시 점검하면 또 나와요.")
        check_side.write("**직접 확인해 주세요**")
        for label, advice in checks:
            if not check_side.checkbox(label, key=f"{st.session_state['round']}-{label}"):
                check_side.caption(advice)

        st.subheader("3. 소개글 받기")
        if "intro" not in st.session_state:
            # 자리를 비워 두어야 초안을 만든 뒤에 버튼이 사라짐
            place = st.empty()
            if place.button("소개글 초안 만들기", type="primary", width="stretch", disabled=notice != saved):
                with place, st.spinner("소개글을 쓰고 있어요"):
                    make_intro(saved)
                place.empty()

        # 다른 화면에 다녀오면 고치던 글이 지워지므로, 그때는 저장해 둔 소개글을 보여 주기
        if st.session_state.get("editing") and "new_intro" in st.session_state:
            parts = st.session_state["checked"]["unsupported"]
            if parts:
                st.write("**입력하지 않은 내용이에요. 사실이 아니면 지워 주세요.**")
                for part in parts:
                    st.markdown(f":yellow-background[{plain(part)}]")
            text = st.text_area("소개글 고치기", key="new_intro", height=200)
            left, right = st.columns([2, 1])
            if left.button("저장하고 사실 검사하기", type="primary", width="stretch"):
                if not text.strip():
                    st.error("소개글이 비어 있어요. 글을 쓰거나 취소를 눌러 주세요.")
                else:
                    with st.spinner("입력한 사실과 비교하고 있어요"):
                        check_intro(text)
                    stop_editing()
                    st.rerun()
            right.button("취소", on_click=stop_editing, width="stretch")
        elif "intro" in st.session_state:
            if st.session_state["intro_status"] == "fallback":
                st.info("AI가 쓴 글이 아니라 입력한 내용으로 만든 기본 문구예요.")
                if st.button("AI로 다시 만들기", disabled=notice != saved):
                    with st.spinner("소개글을 쓰고 있어요"):
                        make_intro(saved)
                    st.rerun()
            intro_place, message_place = st.empty(), st.container()
            copy_side, edit_side, check_again_side = st.columns([3, 2, 3])
            edit_side.button("고치기", on_click=edit_intro, width="stretch")
            if check_again_side.button("사실 검사 다시 하기", width="stretch"):
                with st.spinner("입력한 사실과 비교하고 있어요"):
                    check_intro(st.session_state["intro"])

            text, checked = st.session_state["intro"], st.session_state["checked"]
            with copy_side:
                copy_button(text)
            intro_place.html(f"<div class='intro'>{mark_parts(text, checked['unsupported'])}</div>")
            if checked["unsupported"]:
                message_place.write(f"**입력하지 않은 내용이 {len(checked['unsupported'])}곳 있어요.** "
                                    "노란 부분이 사실이 아니면 '고치기'를 눌러 지워 주세요.")
            if checked["status"] == "unchecked":
                message_place.info("사실 검사를 하지 못함: 입력한 내용과 같은지 직접 확인해 주세요.")
            elif not checked["unsupported"]:
                message_place.success("입력하지 않은 내용을 찾지 못했어요. AI가 놓칠 수 있으니 끝까지 읽어 주세요.")

show_steps(steps, step())  # 이번에 점검했거나 소개글을 받았으면 단계 표시를 바꾸기
