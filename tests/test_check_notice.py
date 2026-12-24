import numpy as np
import pytest

from check import check_notice as module
from check.check_notice import check_notice, summarize


def photo(*codes, reason=None):
    return {"status": "unchecked" if reason else "ok", "reason": reason, "measures": {},
            "problems": [{"code": c, "label": c, "advice": ""} for c in codes]}


def text(*codes, status="ok"):
    return {"status": status, "missing": [
        {"code": c, "label": c, "group": "owner", "question": ""} for c in codes]}


def labels(items):
    return [i["label"] for i in items]


def test_complete_notice():
    r = summarize(photo(), text())
    assert r["message"] == "이 서비스가 본 범위에서 부족한 점 없음"
    assert r["first"] == r["unchecked"] == []


def test_first_three_are_photo_then_text():
    r = summarize(photo("small", "dark"), text("color", "feature", "personality"))
    assert labels(r["first"]) == ["small", "color", "feature"]
    assert labels(r["problems"]) == ["small", "color", "feature", "personality", "dark"]
    assert r["message"] == "부족한 점 5개"


def test_no_animal_is_never_complete():
    r = summarize(photo(reason="no_animal"), text())
    assert r["message"] == "확인하지 못한 항목 1개"
    assert labels(r["first"]) == ["사진에서 동물을 찾지 못함"]


def test_multiple_and_open_failed_are_unchecked():
    for reason in ("multiple", "open_failed"):
        r = summarize(photo(reason=reason), text())
        assert r["message"] == "확인하지 못한 항목 1개"
        assert r["first"] == []


def test_both_unchecked_still_shows_known_problems():
    r = summarize(photo(reason="multiple"), text("color", status="unchecked"))
    assert r["message"] == "확인하지 못한 항목 2개"
    assert labels(r["first"]) == ["color"]


@pytest.mark.parametrize("kind, checked", [("개", True), ("고양이", True), (None, True), ("토끼", False), ("", False)])
def test_only_dog_and_cat_photos_are_checked(monkeypatch, kind, checked):
    calls = []
    monkeypatch.setattr(module, "check_photo", lambda image: calls.append(1) or photo() | {"boxes": []})
    monkeypatch.setattr(module, "check_text", lambda notice: text())
    result = check_notice(np.zeros((10, 10, 3), np.uint8), {"upKindNm": kind})
    assert bool(calls) == checked
    assert result["unchecked"] == ([] if checked else ["사진: 개와 고양이가 아니라서 직접 확인 필요"])
