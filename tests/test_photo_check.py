import struct
import zlib

import json

import cv2
import numpy as np
import pytest

from check import photo_check
from check.photo_check import check_photo, load_image

GOOD_BOX = [20, 20, 80, 80]


@pytest.fixture
def boxes(monkeypatch):
    """YOLO 대신 이 목록에 넣은 박스를 돌려준다."""
    found = []
    monkeypatch.setattr(photo_check, "find_animals", lambda image: found)
    return found


def make_photo(animal=150, background=150, box=GOOD_BOX, noise=40, size=100):
    """단색 배경 위에 무늬(noise)가 있는 네모 동물을 그린다."""
    image = np.full((size, size, 3), background, np.uint8)
    x1, y1, x2, y2 = box
    pattern = np.random.default_rng(0).integers(-noise, noise + 1, (y2 - y1, x2 - x1, 1))
    image[y1:y2, x1:x2] = np.clip(animal + pattern, 0, 255)
    return image


def codes(result):
    return [problem["code"] for problem in result["problems"]]


def test_good_photo(boxes):
    boxes.append(GOOD_BOX)
    result = check_photo(make_photo())
    assert result["status"] == "ok"
    assert result["reason"] is None
    assert result["problems"] == []
    assert result["measures"]["area_ratio"] == pytest.approx(0.36)
    assert result["measures"]["edge_gap"] == pytest.approx(0.2)
    assert all(type(value) is float for value in result["measures"].values())
    json.dumps(result)


@pytest.mark.parametrize(
    "image, found, reason",
    [
        (None, [], "open_failed"),
        (make_photo(), [], "no_animal"),
        (make_photo(), [GOOD_BOX, [0, 0, 10, 10]], "multiple"),
    ],
)
def test_unchecked(boxes, image, found, reason):
    boxes.extend(found)
    assert check_photo(image) == {
        "status": "unchecked", "reason": reason, "problems": [], "measures": {}, "boxes": found,
    }


@pytest.mark.parametrize("box, is_small", [([30, 30, 60, 80], False), ([30, 30, 60, 79], True)])
def test_small_boundary(boxes, box, is_small):
    boxes.append(box)  # 정확히 15%는 통과, 14.7%는 작음
    assert ("small" in codes(check_photo(make_photo(box=box)))) is is_small


@pytest.mark.parametrize(
    "box, is_cropped",
    [
        ([1, 20, 80, 80], True),
        ([20, 1, 80, 80], True),
        ([20, 20, 99, 80], True),
        ([20, 20, 80, 99], True),
        ([2, 2, 98, 98], False),
    ],
)
def test_cropped_boundary(boxes, box, is_cropped):
    boxes.append(box)  # 어느 쪽이든 정확히 1%는 잘림, 2%는 통과
    assert ("cropped" in codes(check_photo(make_photo(box=box)))) is is_cropped


def test_edge_gap_uses_width_and_height(boxes):
    boxes.append([40, 10, 160, 90])
    image = np.full((100, 200, 3), 150, np.uint8)
    assert check_photo(image)["measures"]["edge_gap"] == pytest.approx(0.1)


def test_dark_needs_dark_background(boxes):
    boxes.append(GOOD_BOX)
    assert codes(check_photo(make_photo(animal=30, background=20, noise=30))) == ["dark"]
    assert codes(check_photo(make_photo(animal=30, background=200, noise=30))) == []
    assert codes(check_photo(make_photo(animal=150, background=20))) == []


def test_black_animal_filling_photo_is_not_dark(boxes):
    box = [0, 0, 100, 100]
    boxes.append(box)
    assert codes(check_photo(make_photo(animal=30, box=box, noise=30))) == ["cropped"]


def test_blurry(boxes):
    boxes.append(GOOD_BOX)
    sharp = make_photo()
    assert codes(check_photo(sharp)) == []
    assert codes(check_photo(cv2.GaussianBlur(sharp, (15, 15), 0))) == ["blurry"]


def test_sharpness_ignores_resolution(boxes):
    # 같은 장면을 두 해상도로 찍은 것처럼, 1200픽셀 사진을 600픽셀로 줄인다.
    blocks = np.random.default_rng(0).integers(0, 256, (30, 30, 3), np.uint8)
    large = cv2.resize(blocks, (1200, 1200), interpolation=cv2.INTER_NEAREST)
    small = cv2.resize(large, (600, 600), interpolation=cv2.INTER_AREA)
    boxes.append([240, 240, 960, 960])
    large_sharpness = check_photo(large)["measures"]["sharpness"]
    boxes[0] = [120, 120, 480, 480]
    small_sharpness = check_photo(small)["measures"]["sharpness"]
    assert small_sharpness == pytest.approx(large_sharpness, rel=0.1)


def test_problem_order_and_texts(boxes):
    box = [0, 0, 20, 20]
    boxes.append(box)
    result = check_photo(make_photo(animal=20, background=20, box=box, noise=0))
    assert codes(result) == ["small", "cropped", "dark", "blurry"]
    assert [problem["advice"] for problem in result["problems"]] == [
        "한 걸음 가까이에서 찍어 주세요",
        "잘린 곳이 있는지 확인하고, 있으면 몸 전체가 나오게 다시 찍어 주세요",
        "밝은 곳에서 찍어 주세요",
        "움직임이 멈췄을 때 다시 찍어 주세요",
    ]
    assert result["problems"][1]["label"] == "몸이 잘렸을 수 있음"


def test_load_image(tmp_path):
    data = cv2.imencode(".png", make_photo())[1].tobytes()
    path = tmp_path / "한글 폴더" / "강아지.png"
    path.parent.mkdir()
    path.write_bytes(data)
    assert np.array_equal(load_image(path), make_photo())
    assert np.array_equal(load_image(str(path)), make_photo())
    assert np.array_equal(load_image(data), make_photo())


def test_load_image_failures(tmp_path):
    broken = tmp_path / "깨진사진.jpg"
    broken.write_bytes(b"not an image")
    assert load_image(broken) is None
    assert load_image(tmp_path / "없는사진.jpg") is None
    assert load_image(b"") is None


def test_draw_boxes_keeps_original():
    image = make_photo()
    before = image.copy()
    drawn = photo_check.draw_boxes(image, [GOOD_BOX])
    assert (image == before).all() and drawn.shape == image.shape
    assert tuple(drawn[20, 50]) == (255, 228, 92)  # 박스 위쪽 선은 노란색


def test_too_large_photo_is_none():
    # 머리말에만 40000x40000이라고 적은 PNG
    def chunk(name, body):
        return struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))
    size = struct.pack(">IIBBBBB", 40000, 40000, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", size) + chunk(b"IDAT", zlib.compress(b"0")) + chunk(b"IEND", b"")
    assert photo_check.load_image(png) is None
