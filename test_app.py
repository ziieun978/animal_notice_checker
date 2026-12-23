import cv2
import numpy as np
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import check_notice
import preload

GOOD = cv2.imencode(".jpg", np.zeros((50, 50, 3), np.uint8))[1].tobytes()
RESULT = {"message": "부족한 점 1개", "first": [{"label": "건강 정보 없음", "advice": "건강은 어떤가요?"}],
          "problems": [], "unchecked": [], "boxes": []}


class FakePhoto:
    def getvalue(self):
        return GOOD


@pytest.fixture
def page(monkeypatch, tmp_path):
    received = []
    monkeypatch.setattr(preload, "start_preload", lambda: None)
    monkeypatch.setattr(check_notice, "check_notice", lambda image, notice: received.append(dict(notice)) or RESULT)
    monkeypatch.setattr(st, "image", lambda *args, **kwargs: None)
    monkeypatch.setattr(st, "file_uploader", lambda *args, **kwargs: FakePhoto())
    page = AppTest.from_file("main.py", default_timeout=30)
    monkeypatch.chdir(tmp_path)  # 배포한 서버처럼 시연용 공고가 없는 곳에서 실행한다
    page.received = received
    return page


def click(page, label):
    next(b for b in page.button if b.label == label).click().run()


def test_example_fills_form_and_is_checked(page):
    page.run()
    click(page, "예시 글 넣어 보기")
    assert page.text_input(key="colorCd").value == "갈색&흰색"
    click(page, "점검하기")
    assert not page.exception
    assert page.received[0]["happenPlace"] == "행복공원 입구"
    assert any("부족한 점 1개" in m.value for m in page.markdown)


def test_optional_fields_are_still_checked(page):
    page.run()
    page.text_input(key="vaccinationChk").set_value("종합백신")
    click(page, "점검하기")
    assert not page.exception and page.received[0]["vaccinationChk"] == "종합백신"
    assert page.expander[0].proto.expanded
