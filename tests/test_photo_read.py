from types import SimpleNamespace

import groq
import numpy as np
import pytest

from check import photo_read

IMAGE = np.zeros((1000, 2000, 3), np.uint8)
BOX = [500, 200, 1500, 800]


def answer(monkeypatch, content):
    sent = []

    def create(**options):
        sent.append(options)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(photo_read, "load_dotenv", lambda: None)
    monkeypatch.setattr(photo_read.groq, "Groq", lambda **options: client)
    monkeypatch.setattr(photo_read, "find_animals", lambda image: [BOX])
    return sent


def test_reads_known_colors_and_removes_phone(monkeypatch):
    answer(monkeypatch, '{"colors": ["갈색", "무지개색", "흰색", "갈색"], "features": ["빨간 목줄", "문의 010-1111-2222", 3]}')
    result = photo_read.read_photo(IMAGE)
    assert result["status"] == "ok" and result["colorCd"] == "갈색&흰색"
    assert "빨간 목줄" in result["specialMark"] and "1111" not in result["specialMark"]


def test_sends_only_small_animal_crop():
    crop = photo_read.crop_animal(IMAGE, BOX)
    assert max(crop.shape[:2]) == photo_read.MAX_SIDE
    assert crop.shape[1] / crop.shape[0] == pytest.approx(1100 / 660, abs=0.01)


@pytest.mark.parametrize("boxes, status", [([], "no_animal"), ([BOX, BOX], "multiple")])
def test_does_not_send_photo_without_one_animal(monkeypatch, boxes, status):
    sent = answer(monkeypatch, "{}")
    monkeypatch.setattr(photo_read, "find_animals", lambda image: boxes)
    assert photo_read.read_photo(IMAGE)["status"] == status and not sent


@pytest.mark.parametrize("content", ["", "글", "[]", '{"colors": "갈색"}'])
def test_strange_answer_leaves_fields_empty(monkeypatch, content):
    answer(monkeypatch, content)
    assert photo_read.read_photo(IMAGE) == {"status": "failed", "colorCd": "", "specialMark": ""}


def test_groq_error_leaves_fields_empty(monkeypatch):
    answer(monkeypatch, "{}")

    def fail(crop, prompt):
        raise groq.GroqError("실패")

    monkeypatch.setattr(photo_read, "ask_groq", fail)
    assert photo_read.read_photo(IMAGE)["status"] == "failed"


@pytest.mark.parametrize("content, kind", [('{"kind": "토끼"}', "토끼"), ('{"kind": "용"}', "모름"), ("{}", "모름"), ("글", None)])
def test_read_kind_keeps_only_known_kinds(monkeypatch, content, kind):
    answer(monkeypatch, content)
    assert photo_read.read_kind(IMAGE) == kind


@pytest.mark.parametrize("boxes, ratio", [([BOX], 1100 / 660), ([], 2), ([BOX, BOX], 2)])
def test_kind_uses_whole_photo_without_one_animal(monkeypatch, boxes, ratio):
    crops = []
    monkeypatch.setattr(photo_read, "find_animals", lambda image: boxes)
    monkeypatch.setattr(photo_read, "ask_groq", lambda crop, prompt: crops.append(crop) or {"kind": "닭"})
    assert photo_read.read_kind(IMAGE) == "닭"
    assert crops[0].shape[1] / crops[0].shape[0] == pytest.approx(ratio, abs=0.01)
