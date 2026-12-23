import cv2
import numpy as np
import pytest
from streamlit.delta_generator import DeltaGenerator
from streamlit.testing.v1 import AppTest

import notices
import preload
import similar

GOOD = cv2.imencode(".jpg", np.zeros((50, 50, 3), np.uint8))[1].tobytes()


class FakePhoto:
    def __init__(self, data, file_id):
        self.data, self.file_id = data, file_id

    def getvalue(self):
        return self.data


@pytest.fixture
def page(monkeypatch, tmp_path):
    row = {field: "" for field in notices.FIELDS} | {
        "upKindNm": "개", "careAddr": "부산광역시 어딘가", "popfile1": "http://fake/a.jpg", "noticeNo": "부산-1"}
    monkeypatch.setattr(preload, "fetch_notices", lambda: [row])
    monkeypatch.setattr(preload, "data", {"notices": [], "time": 0.0})
    monkeypatch.setattr(similar, "MODEL", tmp_path)
    monkeypatch.setattr(similar, "find_similar", lambda *args: ([row], 0))
    # 사진을 화면에 그리는 일은 확인하지 않는다
    monkeypatch.setattr(DeltaGenerator, "image", lambda self, *args, **kwargs: None)
    return AppTest.from_file("find_page.py", default_timeout=30)


def candidates(page):
    return any("비슷한 후보" in s.value for s in page.subheader)


def upload(monkeypatch, data, file_id="1"):
    monkeypatch.setattr(DeltaGenerator, "file_uploader", lambda self, *args, **kwargs: FakePhoto(data, file_id))


def test_result_stays_until_new_photo(page, monkeypatch):
    upload(monkeypatch, GOOD)
    page.run().selectbox[0].set_value("부산광역시").run()
    page.button[0].click().run()
    assert candidates(page)
    page.radio[0].set_value("고양이").run()
    assert not page.exception and candidates(page)

    upload(monkeypatch, GOOD, file_id="2")
    page.run()
    assert not candidates(page)


def test_broken_photo_shows_message(page, monkeypatch):
    upload(monkeypatch, b"not an image")
    page.run()
    assert not page.exception and "사진을 열 수 없어요" in page.error[0].value


def test_list_shows_without_photo(page, monkeypatch):
    monkeypatch.setattr(DeltaGenerator, "file_uploader", lambda self, *args, **kwargs: None)
    page.run()
    assert not page.exception and page.button[0].disabled
    assert any("부산-1" in c.value for c in page.caption)
    page.radio[0].set_value("고양이").run()
    assert "공고가 없어요" in page.info[0].value
