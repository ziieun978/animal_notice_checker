import cv2
import numpy as np
import pytest
import streamlit as st
from streamlit.delta_generator import DeltaGenerator
from streamlit.testing.v1 import AppTest

from find import kakao_map
from find import location
from find import notices
from find import preload
from find import similar

GOOD = cv2.imencode(".jpg", np.zeros((50, 50, 3), np.uint8))[1].tobytes()


class FakePhoto:
    def __init__(self, data, file_id):
        self.data, self.file_id = data, file_id

    def getvalue(self):
        return self.data


@pytest.fixture
def page(monkeypatch, tmp_path):
    row = {field: "" for field in notices.FIELDS} | {
        "upKindNm": "개", "careAddr": "부산광역시 어딘가", "popfile1": "http://fake/a.jpg", "noticeNo": "부산-1", "happenDt": "20261220", "sexCd": "F", "careNm": "[보호소](http://fake)"}
    # 지도가 늘 보이므로, 테스트가 진짜 카카오를 부르지 않게 키를 비우기
    monkeypatch.setenv("KAKAO_JS_KEY", "")
    monkeypatch.setattr(preload, "fetch_notices", lambda: [row])
    monkeypatch.setattr(preload, "data", {"notices": [], "time": 0.0, "failed": 0.0})
    monkeypatch.setattr(similar, "MODEL", tmp_path)
    monkeypatch.setattr(similar, "find_similar", lambda *args: ([row], 0))
    # 사진을 화면에 그리는 일은 확인하지 않기
    monkeypatch.setattr(DeltaGenerator, "image", lambda self, *args, **kwargs: None)
    return AppTest.from_file("../screens/find_page.py", default_timeout=30)


def candidates(page):
    return any("가까운 순서" in s.value for s in page.subheader)


def find_button(page):
    return next((b for b in page.button if b.label == "비슷한 후보 찾기"), None)


def upload(monkeypatch, data, file_id="1"):
    monkeypatch.setattr(DeltaGenerator, "file_uploader", lambda self, *args, **kwargs: FakePhoto(data, file_id))


def test_result_stays_until_new_photo(page, monkeypatch):
    upload(monkeypatch, GOOD)
    page.run().selectbox[0].set_value("부산광역시").run()
    find_button(page).click().run()
    assert candidates(page)
    page.radio[0].set_value("고양이").run()
    assert not page.exception and candidates(page)
    page.radio[0].set_value("기타").run()
    assert not page.exception and not candidates(page)
    page.radio[0].set_value("개").run()
    assert candidates(page)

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
    assert not page.exception and find_button(page) is None
    card = next(c.value for c in page.caption if "부산-1" in c.value)
    assert "12월 20일" in page.text[0].value and any("암컷" in m.value for m in page.markdown)
    assert "](" not in card  # 공고에 적힌 링크가 눌리는 링크로 바뀌지 않음
    page.radio[0].set_value("고양이").run()
    assert "공고가 없어요" in page.info[0].value


def test_no_candidate_shows_message(page, monkeypatch):
    monkeypatch.setattr(similar, "find_similar", lambda *args: ([], 1))
    upload(monkeypatch, GOOD)
    find_button(page.run()).click().run()
    assert not page.exception and not page.warning
    assert "후보를 고르지 못했어요" in page.info[0].value


def test_old_list_is_marked(page, monkeypatch):
    monkeypatch.setattr(DeltaGenerator, "file_uploader", lambda self, *args, **kwargs: None)
    page.run()
    preload.data["time"] -= 3 * 3600

    def fail():
        raise notices.NoticeError("실패")
    monkeypatch.setattr(preload, "fetch_notices", fail)
    page.run()
    assert not page.exception and "3시간 전" in page.warning[0].value


def test_region_picked_on_map_changes_filter(page, monkeypatch):
    seen = []

    def fake_map(key, counts, view, on_region):
        seen.append(counts)
        st.session_state[f"map-{view}"] = {"region": "부산광역시"}
        st.button("지도의 부산", on_click=on_region)

    monkeypatch.setenv("KAKAO_JS_KEY", "fake")
    monkeypatch.setattr(kakao_map, "show_regions", fake_map)
    monkeypatch.setattr(location, "find_locations", lambda addresses: {a: None for a in addresses})
    monkeypatch.setattr(DeltaGenerator, "file_uploader", lambda self, *args, **kwargs: None)
    page.run()
    assert seen[-1] == {"부산광역시": 1} and page.selectbox[0].value == "전국"

    next(b for b in page.button if b.label == "지도의 부산").click().run()
    assert not page.exception and page.selectbox[0].value == "부산광역시"


def test_pin_guide_only_with_pins(page, monkeypatch):
    monkeypatch.setenv("KAKAO_JS_KEY", "fake")
    monkeypatch.setattr(kakao_map, "show_map", lambda *args, **kwargs: None)
    monkeypatch.setattr(DeltaGenerator, "file_uploader", lambda self, *args, **kwargs: None)
    page.run()
    for place, shown in ((None, False), ((35.1, 129.0), True)):
        st.cache_data.clear()
        monkeypatch.setattr(location, "find_locations", lambda addresses: {a: place for a in addresses})
        page.selectbox[0].set_value("전국").run()
        page.selectbox[0].set_value("부산광역시").run()
        assert not page.exception
        assert any("핀을 누르면" in c.value for c in page.caption) == shown


def test_other_animals_are_listed_without_photo_search(page, monkeypatch):
    row = preload.fetch_notices()[0] | {"upKindNm": "기타", "kindNm": "기타축종", "noticeNo": "부산-2"}
    monkeypatch.setattr(preload, "fetch_notices", lambda: [row])
    upload(monkeypatch, GOOD)
    page.run().radio[0].set_value("기타").run()
    assert not page.exception and find_button(page).disabled
    assert any("부산-2" in c.value for c in page.caption)
    assert "개와 고양이만" in page.info[0].value


def test_picked_pin_filters_list_and_can_be_cleared(page, monkeypatch):
    row = preload.fetch_notices()[0]
    here = [row | {"careNm": name, "noticeNo": f"부산-{n}"} for n, name in enumerate(["가", "나", "나", "다"])]
    there = row | {"careAddr": "부산광역시 다른 곳", "careNm": "라", "noticeNo": "부산-9"}
    monkeypatch.setattr(preload, "fetch_notices", lambda: [*here, there])
    pins = []

    def fake_map(key, shelters, picked, view, show_count):
        pins.append(shelters)
        return "부산광역시 어딘가" if view.endswith("-0") else None

    monkeypatch.setenv("KAKAO_JS_KEY", "fake")
    monkeypatch.setattr(kakao_map, "show_regions", lambda *args: None)
    monkeypatch.setattr(kakao_map, "show_map", fake_map)
    monkeypatch.setattr(location, "find_locations", lambda addresses: {a: (35.1, 129.0) for a in addresses})
    monkeypatch.setattr(DeltaGenerator, "file_uploader", lambda self, *args, **kwargs: None)
    st.cache_data.clear()
    page.run().selectbox[0].set_value("부산광역시").run()
    assert not page.exception and {p["name"] for p in pins[-1]} == {"나 외 2곳", "라"}
    assert "나 외 2곳 개 공고 4건" in page.subheader[-1].value

    next(b for b in page.button if b.label == "누른 핀 풀기").click().run()
    assert not page.exception and "공고 5건" in page.subheader[-1].value
    next(b for b in page.button if b.label == "전국 지도 보기").click().run()
    assert not page.exception and page.selectbox[0].value == "전국"


def test_page_number_changes_cards(page, monkeypatch):
    row = preload.fetch_notices()[0]
    many = [row | {"noticeNo": f"부산-{n:02}", "kindNm": "기타"} for n in range(30)]
    monkeypatch.setattr(preload, "fetch_notices", lambda: many)
    monkeypatch.setattr(DeltaGenerator, "file_uploader", lambda self, *args, **kwargs: None)
    page.run()

    def shown():
        return [c.value[-2:] for c in page.caption if "공고 번호" in c.value]
    assert not page.exception and shown() == [f"{n:02}" for n in range(12)]
    assert any("품종 기타, 암컷" in m.value for m in page.markdown)  # 동물 종류의 "기타"와 헷갈리지 않게 적음

    page.session_state["page-개-전국-전국"] = 3
    page.run()
    assert not page.exception and shown() == [f"{n:02}" for n in range(24, 30)]
