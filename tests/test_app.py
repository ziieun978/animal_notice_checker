from datetime import date, datetime
from pathlib import Path

import cv2
import numpy as np
import pytest
import streamlit as st
from streamlit.runtime.scriptrunner import RerunData, get_script_run_ctx
from streamlit.testing.v1 import AppTest

from check import check_notice
from check import intro
from check import photo_read
from check.text_check import ITEMS
from find import preload
from find.notices import KST
from screens.look import mark_parts

GOOD = cv2.imencode(".jpg", np.zeros((50, 50, 3), np.uint8))[1].tobytes()
RESULT = {"message": "부족한 점 1개", "first": [{"label": "건강 정보 없음", "advice": "건강은 어떤가요?"}],
          "problems": [], "unchecked": [], "boxes": []}


class FakePhoto:
    def __init__(self, file_id="1"):
        self.file_id = file_id

    def getvalue(self):
        return GOOD


def upload(monkeypatch, file_id):
    photo = FakePhoto(file_id) if file_id else None
    monkeypatch.setattr(st, "file_uploader", lambda *args, **kwargs: photo)


def read_as(monkeypatch, color, feature, status="ok"):
    monkeypatch.setattr(photo_read, "read_photo",
                        lambda image: {"status": status, "colorCd": color, "specialMark": feature})


@pytest.fixture
def page(monkeypatch, tmp_path):
    received = []
    monkeypatch.setattr(preload, "start_preload", lambda: None)
    monkeypatch.setattr(check_notice, "check_notice", lambda image, notice: received.append(dict(notice)) or RESULT)
    read_as(monkeypatch, "갈색", "빨간 목줄")
    monkeypatch.setattr(st, "image", lambda *args, **kwargs: None)
    upload(monkeypatch, None)
    page = AppTest.from_file("../main.py", default_timeout=30)
    monkeypatch.chdir(tmp_path)  # 배포한 서버처럼 시연용 공고가 없는 곳에서 실행하기
    page.received = received
    return page


def click(page, label):
    next(b for b in page.button if b.label == label).click().run()


def test_example_fills_form_and_is_checked(page, monkeypatch):
    page.run()
    click(page, "예시 글 넣어 보기")
    upload(monkeypatch, "1")
    page.run()  # 예시 글이 있으면 사진에서 읽은 글로 덮어쓰지 않기
    assert page.text_input(key="colorCd").value == "갈색&흰색"
    click(page, "점검하기")
    assert not page.exception
    assert page.received[0]["happenPlace"] == "행복공원 입구"
    assert any("부족한 점 1개" in m.value for m in page.markdown)


def test_optional_fields_are_still_checked(page, monkeypatch):
    upload(monkeypatch, "1")
    page.run()
    page.text_input(key="vaccinationChk").set_value("종합백신")
    click(page, "점검하기")
    assert not page.exception and page.received[0]["vaccinationChk"] == "종합백신"
    assert page.expander[0].proto.expanded


def values(page):
    return page.text_input(key="colorCd").value, page.text_area(key="specialMark").value


def notes(page):
    return sum("AI가 채움" in c.value for c in page.caption)


def test_photo_fills_and_staff_text_wins(page, monkeypatch):
    page.run()
    upload(monkeypatch, "1")
    page.run()
    assert values(page) == ("갈색", "빨간 목줄") and notes(page) == 2

    page.text_input(key="colorCd").set_value("흰색").run()
    assert values(page) == ("흰색", "빨간 목줄") and notes(page) == 1

    # 다른 사진으로 바꾸면 AI가 쓴 칸만 바뀜
    read_as(monkeypatch, "검정", "접힌 귀")
    upload(monkeypatch, "2")
    page.run()
    assert not page.exception and values(page) == ("흰색", "접힌 귀")


def test_text_typed_before_photo_is_kept(page, monkeypatch):
    page.run()
    page.text_area(key="specialMark").set_value("겁이 많음").run()
    upload(monkeypatch, "1")
    page.run()
    assert values(page) == ("갈색", "겁이 많음")


def test_failed_reading_clears_old_ai_text(page, monkeypatch):
    upload(monkeypatch, "1")
    page.run()
    read_as(monkeypatch, "", "", status="failed")
    upload(monkeypatch, "2")
    page.run()
    assert values(page) == ("", "") and any("읽지 못했어요" in i.value for i in page.info)

    read_as(monkeypatch, "검정", "접힌 귀")
    click(page, "사진 다시 읽기")
    assert values(page) == ("검정", "접힌 귀")


def test_typing_while_reading_does_not_read_again(page, monkeypatch):
    reads = []

    def read(image):
        reads.append(1)
        # 읽는 동안 직원이 다른 칸을 쓰면 화면이 다시 실행되는 것을 흉내 내기
        get_script_run_ctx().script_requests.request_rerun(RerunData())
        return {"status": "ok", "colorCd": "갈색", "specialMark": "빨간 목줄"}

    monkeypatch.setattr(photo_read, "read_photo", read)
    upload(monkeypatch, "1")
    page.run()
    assert not page.exception and len(reads) == 1 and values(page) == ("갈색", "빨간 목줄")


def test_second_retry_click_does_not_crash(page, monkeypatch):
    read_as(monkeypatch, "", "", status="failed")
    upload(monkeypatch, "1")
    page.run()
    button = next(b for b in page.button if b.label == "사진 다시 읽기")
    del page.session_state["read_id"]  # 첫 번째 누름이 이미 지운 상태
    button.click().run()
    assert not page.exception


def test_changed_text_must_be_checked_again(page, monkeypatch):
    upload(monkeypatch, "1")
    page.run()
    click(page, "점검하기")
    draft = next(b for b in page.button if b.label == "소개글 초안 만들기")
    assert not draft.disabled
    page.text_input(key="happenPlace").set_value("행복공원").run()
    assert next(b for b in page.button if b.label == "소개글 초안 만들기").disabled
    assert any("점검하기를 다시" in i.value for i in page.info)


def test_empty_reading_is_explained(page, monkeypatch):
    read_as(monkeypatch, "갈색", "")
    upload(monkeypatch, "1")
    page.run()
    assert any("읽지 못한 칸" in i.value for i in page.info)


def test_problems_after_third_are_named(page, monkeypatch):
    problems = [{"label": f"문제{n}", "advice": "고쳐 주세요"} for n in range(5)]
    monkeypatch.setattr(check_notice, "check_notice",
                        lambda image, notice: RESULT | {"first": problems[:3], "problems": problems})
    upload(monkeypatch, "1")
    page.run()
    click(page, "점검하기")
    assert any(m.value == "이것도 채워 주세요: 문제3, 문제4" for m in page.markdown)


KIND_BUTTON = "AI로 채우기"


def ask_kind(page, monkeypatch, kind):
    monkeypatch.setattr(photo_read, "read_kind", lambda image: kind)
    upload(monkeypatch, "1")
    page.run()
    assert not any(b.label == KIND_BUTTON for b in page.button)  # 기타를 골라야 버튼이 나옴
    page.radio(key="upKindNm").set_value("기타").run()
    click(page, KIND_BUTTON)
    assert not page.exception


@pytest.mark.parametrize("kind, radio, other", [("고양이", "고양이", None), ("토끼", "기타", "토끼"), ("그 밖의 새", "기타", "새")])
def test_kind_button_fills_kind(page, monkeypatch, kind, radio, other):
    ask_kind(page, monkeypatch, kind)
    assert page.radio(key="upKindNm").value == radio
    if other is not None:
        assert page.text_input(key="otherKind").value == other
    assert any("동물 종류가 맞는지" in c.value for c in page.caption)
    click(page, "점검하기")
    assert not page.exception and page.received[0]["upKindNm"] == (radio if other is None else other)


@pytest.mark.parametrize("kind, message", [(None, "읽지 못했어요"), ("모름", "알아보지 못했어요"), ("그 밖의 동물", "알아보지 못했어요")])
def test_unread_kind_keeps_staff_text(page, monkeypatch, kind, message):
    ask_kind(page, monkeypatch, kind)
    assert any(message in i.value for i in page.info)
    page.text_input(key="otherKind").set_value("친칠라").run()
    assert not any(message in i.value for i in page.info)  # 직접 쓰면 안내가 사라짐
    click(page, KIND_BUTTON)
    assert page.text_input(key="otherKind").value == "친칠라"


def test_new_photo_clears_only_ai_kind(page, monkeypatch):
    ask_kind(page, monkeypatch, "토끼")
    upload(monkeypatch, "2")
    page.run()
    assert page.radio(key="upKindNm").value is None
    page.radio(key="upKindNm").set_value("기타").run()
    click(page, KIND_BUTTON)
    page.text_input(key="otherKind").set_value("친칠라").run()
    assert not any("동물 종류가 맞는지" in c.value for c in page.caption)
    upload(monkeypatch, "3")
    page.run()
    assert not page.exception and page.text_input(key="otherKind").value == "친칠라"


def test_other_animal_gets_manual_photo_checks(page, monkeypatch):
    ask_kind(page, monkeypatch, "토끼")
    click(page, "점검하기")
    assert "몸 전체가 나왔어요" in [c.label for c in page.checkbox]
    assert "사진이 밝고 또렷해요" in [c.label for c in page.checkbox]


def busy_reader(page, answer, calls):
    """읽는 동안 직원이 다른 칸을 써서, 브라우저가 지금 화면의 값을 다시 보내는 것을 흉내 내기"""
    states = page._tree.get_widget_states()

    def read(image):
        calls.append(1)
        context = get_script_run_ctx()
        context.script_requests.request_rerun(RerunData(widget_states=states, page_script_hash=context.page_script_hash))
        return answer
    return read


def test_typing_while_reading_new_photo_clears_ai_kind(page, monkeypatch):
    ask_kind(page, monkeypatch, "토끼")
    calls = []
    answer = {"status": "ok", "colorCd": "검정", "specialMark": "접힌 귀"}
    monkeypatch.setattr(photo_read, "read_photo", busy_reader(page, answer, calls))
    upload(monkeypatch, "2")
    page.run()
    assert not page.exception and len(calls) == 1
    assert page.radio(key="upKindNm").value is None and values(page) == ("검정", "접힌 귀")


def test_typing_while_reading_kind_keeps_answer(page, monkeypatch):
    upload(monkeypatch, "1")
    page.run().radio(key="upKindNm").set_value("기타").run()
    calls = []
    monkeypatch.setattr(photo_read, "read_kind", busy_reader(page, "토끼", calls))
    click(page, KIND_BUTTON)
    assert not page.exception and len(calls) == 1
    assert page.text_input(key="otherKind").value == "토끼"


def test_unpicked_kind_is_explained(page, monkeypatch):
    upload(monkeypatch, "1")
    page.run()
    click(page, "점검하기")
    assert any("동물 종류를 고르지 않았어요" in i.value for i in page.info)
    page.radio(key="upKindNm").set_value("개").run()
    click(page, "점검하기")
    assert not any("동물 종류를 고르지 않았어요" in i.value for i in page.info)


def intro_html(page):
    return next((h.proto.body for h in page.get("html") if "class='intro'" in h.proto.body), None)


def steps_now(page):
    body = next(h.proto.body for h in page.get("html") if "class='steps'" in h.proto.body)
    return body.split("class='now'><span>")[1][0]


def test_intro_is_marked_edited_and_checked_again(page, monkeypatch):
    monkeypatch.setattr(intro, "write_intro", lambda notice: {"status": "ok", "text": "갈색 개예요. 산책을 좋아해요."})
    monkeypatch.setattr(intro, "check_facts", lambda notice, text: {
        "status": "ok", "unsupported": ["산책을 좋아해요."] if "산책" in text else []})
    upload(monkeypatch, "1")
    page.run()
    assert steps_now(page) == "1"
    click(page, "점검하기")
    assert steps_now(page) == "2"
    click(page, "소개글 초안 만들기")
    assert not page.exception and steps_now(page) == "3"
    assert "<mark>산책을 좋아해요.</mark>" in intro_html(page)
    assert not any(b.label == "소개글 초안 만들기" for b in page.button)

    click(page, "고치기")
    page.text_area(key="new_intro").set_value("버릴 글")
    click(page, "취소")
    assert "산책" in intro_html(page)

    click(page, "고치기")
    assert page.text_area(key="new_intro").value == "갈색 개예요. 산책을 좋아해요."
    page.text_area(key="new_intro").set_value("갈색 개예요.")
    click(page, "저장하고 사실 검사하기")
    assert not page.exception and "<mark>" not in intro_html(page) and page.success

    click(page, "점검하기")  # 다시 점검하면 전 소개글이 남지 않음
    assert intro_html(page) is None and steps_now(page) == "2"


def test_mark_parts_escapes_and_keeps_longest():
    assert mark_parts("<b>가 나 다", ["가", "가 나"]) == "&lt;b&gt;<mark>가 나</mark> 다"
    assert mark_parts("가 & 나", []) == "가 &amp; 나"


def test_new_photo_button_empties_uploader(page, monkeypatch):
    keys = []
    monkeypatch.setattr(st, "file_uploader", lambda *args, **kwargs: keys.append(kwargs["key"]) or FakePhoto("1"))
    page.run()
    click(page, "사진 바꾸기")
    assert not page.exception and keys[-1] != keys[0]


def test_places_match_labels():
    # app.py를 import하면 화면이 실행되므로 코드에 적힌 글자로 확인하기
    code = Path(__file__).parent.parent.joinpath("screens", "app.py").read_text(encoding="utf-8")
    for item in ITEMS:
        assert f'"{item["label"]}": ' in code


def draft_intro(page, monkeypatch, *drafts):
    """점검하고 소개글까지 받기. 만들 때마다 drafts에서 하나씩 나옴"""
    drafts = list(drafts)
    monkeypatch.setattr(intro, "write_intro", lambda notice: drafts.pop(0))
    monkeypatch.setattr(intro, "check_facts", lambda notice, text: {
        "status": "ok", "unsupported": ["산책을 좋아해요."] if "산책" in text else []})
    upload(monkeypatch, "1")
    page.run()
    click(page, "점검하기")
    click(page, "소개글 초안 만들기")


def test_empty_intro_is_not_saved(page, monkeypatch):
    draft_intro(page, monkeypatch, {"status": "ok", "text": "갈색 개예요."})
    click(page, "고치기")
    page.text_area(key="new_intro").set_value("  ")
    click(page, "저장하고 사실 검사하기")
    assert not page.exception and any("비어 있어요" in e.value for e in page.error)
    click(page, "취소")
    assert "갈색 개예요." in intro_html(page)


def test_intro_stays_after_visiting_other_page(page, monkeypatch):
    monkeypatch.setattr(preload, "load_notices", lambda: [])
    draft_intro(page, monkeypatch, {"status": "ok", "text": "갈색 개예요."})
    click(page, "고치기")
    page.switch_page("screens/find_page.py").run()
    page.switch_page("screens/app.py").run()
    assert not page.exception and "갈색 개예요." in intro_html(page)


def test_fallback_intro_can_be_made_again(page, monkeypatch):
    draft_intro(page, monkeypatch, {"status": "fallback", "text": "기본 문구"}, {"status": "ok", "text": "갈색 개예요."})
    assert "기본 문구" in intro_html(page)
    click(page, "AI로 다시 만들기")
    assert not page.exception and "갈색 개예요." in intro_html(page)
    assert not any(b.label == "AI로 다시 만들기" for b in page.button)


def test_unsupported_parts_are_shown_while_editing(page, monkeypatch):
    draft_intro(page, monkeypatch, {"status": "ok", "text": "갈색 개예요. 산책을 좋아해요."})
    click(page, "고치기")
    assert any("산책을 좋아해요" in m.value and "yellow-background" in m.value for m in page.markdown)


def test_headline_counts_problems_even_with_unchecked(page, monkeypatch):
    problem = {"label": "털색 정보 없음", "advice": "털색은 어떤가요?"}
    monkeypatch.setattr(check_notice, "check_notice", lambda image, notice: {
        "message": "확인하지 못한 항목 1개", "first": [problem], "problems": [problem], "unchecked": ["사진: 확인 못 함"], "boxes": []})
    upload(monkeypatch, "1")
    page.run()
    click(page, "점검하기")
    assert any("1가지를 고치면" in m.value for m in page.markdown)
    assert any("사진: 확인 못 함" in i.value for i in page.info)


def test_kind_problem_jumps_to_name_field():
    code = Path(__file__).parent.parent.joinpath("screens", "app.py").read_text(encoding="utf-8")
    assert '"동물 종류 정보 없음": "otherKind"' in code


def test_staff_can_dismiss_wrong_photo_problem(page, monkeypatch):
    problems = [{"label": "털색 정보 없음", "advice": "털색은 어떤가요?"}, {"label": "어두움", "advice": "밝은 곳에서 찍어 주세요"}]
    monkeypatch.setattr(check_notice, "check_notice",
                        lambda image, notice: RESULT | {"first": problems, "problems": problems})
    upload(monkeypatch, "1")
    page.run()
    click(page, "점검하기")
    assert not any(b.label == "괜찮아요: 털색 정보 없음" for b in page.button)  # 글은 칸을 채워서 고치기
    click(page, "괜찮아요: 어두움")
    assert not page.exception
    assert any("1가지를 고치면" in m.value for m in page.markdown)
    assert any("내가 뺀 항목: 어두움" in c.value for c in page.caption)
    click(page, "점검하기")
    assert any("2가지를 고치면" in m.value for m in page.markdown)


def test_dismissing_last_problem_changes_headline(page, monkeypatch):
    problems = [{"label": "흐림", "advice": "다시 찍어 주세요"}]
    monkeypatch.setattr(check_notice, "check_notice",
                        lambda image, notice: RESULT | {"first": problems, "problems": problems})
    upload(monkeypatch, "1")
    page.run()
    click(page, "점검하기")
    click(page, "괜찮아요: 흐림")
    assert any("고칠 점을 모두 확인했어요" in m.value for m in page.markdown)


def test_dismissing_keeps_unchecked_headline(page, monkeypatch):
    problems = [{"label": "흐림", "advice": "다시 찍어 주세요"}]
    monkeypatch.setattr(check_notice, "check_notice", lambda image, notice: RESULT | {
        "message": "확인하지 못한 항목 1개", "first": problems, "problems": problems,
        "unchecked": ["글: 특징 글을 확인하지 못함"]})
    upload(monkeypatch, "1")
    page.run()
    click(page, "점검하기")
    click(page, "괜찮아요: 흐림")
    assert any("확인하지 못한 항목 1개" in m.value for m in page.markdown)
    assert not any("고칠 점을 모두 확인했어요" in m.value for m in page.markdown)


def test_buttons_pressed_while_checking_again_do_not_break(page, monkeypatch):
    problems = [{"label": "흐림", "advice": "다시 찍어 주세요"}]
    monkeypatch.setattr(check_notice, "check_notice",
                        lambda image, notice: RESULT | {"first": problems, "problems": problems})
    monkeypatch.setattr(intro, "write_intro", lambda notice: {"status": "ok", "text": "개예요."})
    monkeypatch.setattr(intro, "check_facts", lambda notice, text: {"status": "ok", "unsupported": []})
    upload(monkeypatch, "1")
    page.run()
    page.radio(key="upKindNm").set_value("개").run()
    click(page, "점검하기")
    click(page, "소개글 초안 만들기")
    no = next(b for b in page.button if b.label == "괜찮아요: 흐림")
    edit = next(b for b in page.button if b.label == "고치기")
    # 다시 점검하면 결과와 소개글이 먼저 지워지는데, 그때도 전 버튼은 화면에 남아 있음
    del page.session_state["result"], page.session_state["intro"]
    no.click()
    edit.click().run()
    assert not page.exception


@pytest.mark.parametrize("age,sent", [
    ("2024년생", "2024년생 추정"), ("2026(60일미만)(년생)", "2026년생(60일 미만) 추정"),
    ("3살 추정", "3살 추정"), ("", ""), ("미상", "미상")])
def test_age_is_written_as_guess_in_intro(page, monkeypatch, age, sent):
    used = []
    monkeypatch.setattr(intro, "write_intro", lambda notice: used.append(notice["age"]) or {"status": "ok", "text": "개예요."})
    monkeypatch.setattr(intro, "check_facts", lambda notice, text: used.append(notice["age"]) or {"status": "ok", "unsupported": []})
    upload(monkeypatch, "1")
    page.run()
    page.text_input(key="age").set_value(age).run()
    click(page, "점검하기")
    assert page.received[-1]["age"] == age  # 점검은 직원이 쓴 그대로 하기
    click(page, "소개글 초안 만들기")
    assert not page.exception
    assert used == [sent, sent]


def test_date_is_sent_and_owner_tip_is_shown(page, monkeypatch):
    upload(monkeypatch, "1")
    page.run()
    click(page, "점검하기")
    assert page.received[-1]["happenDt"] == ""
    page.date_input(key="happenDt").set_value(date(2026, 12, 20)).run()
    click(page, "점검하기")
    assert not page.exception
    assert page.received[-1]["happenDt"] == "2026-12-20"
    assert page.date_input(key="happenDt").max == datetime.now(KST).date()  # 미래 날짜는 고를 수 없음
    assert any("특징 하나는 공고에 쓰지 말고" in c.value for c in page.caption)
