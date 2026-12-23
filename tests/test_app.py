import cv2
import numpy as np
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from check import check_notice
from check import photo_read
from find import preload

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
    monkeypatch.chdir(tmp_path)  # 배포한 서버처럼 시연용 공고가 없는 곳에서 실행한다
    page.received = received
    return page


def click(page, label):
    next(b for b in page.button if b.label == label).click().run()


def test_example_fills_form_and_is_checked(page, monkeypatch):
    page.run()
    click(page, "예시 글 넣어 보기")
    upload(monkeypatch, "1")
    page.run()  # 예시 글이 있으면 사진에서 읽은 글로 덮어쓰지 않는다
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

    # 다른 사진으로 바꾸면 AI가 쓴 칸만 바뀐다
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
