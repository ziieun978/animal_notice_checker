import math
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np

# 실행 위치가 달라도 항상 이 프로젝트의 data/ 폴더에 가중치를 저장한다.
# yolo26은 NMS를 쓰지 않아 agnostic_nms가 듣지 않으므로 yolo11을 쓴다.
MODEL_PATH = Path(__file__).resolve().parent.parent / "data" / "yolo11n.pt"
CAT_AND_DOG = [15, 16]  # COCO 번호: 15=고양이, 16=개
# 2026-12-22 기준용 30장으로 확정: 신뢰도 0.5 -> 0.25, 가장자리 2% -> 1%
MIN_CONFIDENCE = 0.25

MIN_AREA_RATIO = 0.15
MAX_EDGE_GAP = 0.01

# 2026-12-23 기준용 30장으로 확정: 흐림 100 -> 80 (멀쩡한 사진을 흐림으로 표시해서)
# 탐지된 사진에 어두움·흐림 정답이 없어, 잘못 표시하지 않는 값으로만 정했다.
DARK_ANIMAL = 60  # 평균 밝기 0~255
DARK_BACKGROUND = 60
MIN_SHARPNESS = 80  # 라플라시안 분산, 작을수록 흐림

SHARPNESS_SIZE = (256, 256)

PROBLEMS = {
    "small": ("동물이 작음", "한 걸음 가까이에서 찍어 주세요"),
    "cropped": ("몸이 잘렸을 수 있음", "잘린 곳이 있는지 확인하고, 있으면 몸 전체가 나오게 다시 찍어 주세요"),
    "dark": ("어두움", "밝은 곳에서 찍어 주세요"),
    "blurry": ("흐림", "움직임이 멈췄을 때 다시 찍어 주세요"),
}


def load_image(source):
    """사진 경로나 bytes를 BGR 배열로 바꾼다. 열 수 없으면 None."""
    if not isinstance(source, bytes):
        path = Path(source)
        if not path.is_file():
            return None
        # cv2.imread는 윈도우 한글 경로를 못 읽어서 bytes로 읽어 넘긴다.
        source = path.read_bytes()
    if not source:
        return None
    try:
        return cv2.imdecode(np.frombuffer(source, np.uint8), cv2.IMREAD_COLOR)
    except cv2.error:  # 가로세로가 너무 큰 사진은 None 대신 오류가 난다
        return None


@lru_cache(maxsize=1)
def get_model():
    # ultralytics는 불러오는 데 오래 걸려서 실제로 쓸 때만 import한다.
    from ultralytics import YOLO

    return YOLO(MODEL_PATH)


def find_animals(image):
    """개·고양이 박스를 [x1, y1, x2, y2] 목록으로 돌려준다."""
    result = get_model().predict(
        image,
        classes=CAT_AND_DOG,
        conf=MIN_CONFIDENCE,
        agnostic_nms=True,  # 한 마리가 개와 고양이로 두 번 잡히는 것을 막는다.
        verbose=False,
    )[0]
    return result.boxes.xyxy.tolist()


def draw_boxes(image, boxes):
    """찾은 동물에 노란 박스를 그린 RGB 사진을 돌려준다."""
    drawn = image.copy()
    thickness = max(2, round(max(image.shape[:2]) / 150))
    for x1, y1, x2, y2 in boxes:
        corners = (int(x1), int(y1)), (int(x2), int(y2))
        # 밝은 사진에서도 보이게 어두운 테두리를 먼저 그린다
        cv2.rectangle(drawn, *corners, (46, 53, 23), thickness * 2)
        cv2.rectangle(drawn, *corners, (92, 228, 255), thickness)
    return cv2.cvtColor(drawn, cv2.COLOR_BGR2RGB)


def unchecked(reason, boxes=()):
    return {"status": "unchecked", "reason": reason, "problems": [], "measures": {}, "boxes": list(boxes)}


def check_photo(image):
    if image is None:
        return unchecked("open_failed")

    boxes = find_animals(image)
    if len(boxes) == 0:
        return unchecked("no_animal")
    if len(boxes) > 1:
        return unchecked("multiple", boxes)

    x1, y1, x2, y2 = boxes[0]
    height, width = image.shape[:2]
    area_ratio = (x2 - x1) * (y2 - y1) / (width * height)
    edge_gap = min(x1 / width, y1 / height, (width - x2) / width, (height - y2) / height)

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    left, top, right, bottom = int(x1), int(y1), math.ceil(x2), math.ceil(y2)
    animal = gray[top:bottom, left:right]
    is_background = np.ones(gray.shape, dtype=bool)
    is_background[top:bottom, left:right] = False

    brightness = animal.mean()
    # 동물이 사진을 꽉 채우면 배경이 없다. 이때는 털이 검은 것인지
    # 사진이 어두운 것인지 구분할 수 없으므로 어두움으로 표시하지 않는다.
    has_background = is_background.any()
    background = gray[is_background].mean() if has_background else brightness

    # 사진 해상도에 따라 값이 달라지지 않게 같은 크기로 맞춘 뒤 잰다.
    resized = cv2.resize(animal, SHARPNESS_SIZE, interpolation=cv2.INTER_AREA)
    sharpness = cv2.Laplacian(resized, cv2.CV_64F).var()

    codes = []
    if area_ratio < MIN_AREA_RATIO:
        codes.append("small")
    if edge_gap <= MAX_EDGE_GAP:
        codes.append("cropped")
    # 밝은 곳에서 찍은 검은 털 동물을 빼려고 배경도 어두운지 함께 본다.
    if has_background and brightness < DARK_ANIMAL and background < DARK_BACKGROUND:
        codes.append("dark")
    if sharpness < MIN_SHARPNESS:
        codes.append("blurry")

    return {
        "status": "ok",
        "reason": None,
        "problems": [
            {"code": code, "label": PROBLEMS[code][0], "advice": PROBLEMS[code][1]}
            for code in codes
        ],
        "measures": {
            "area_ratio": float(area_ratio),
            "edge_gap": float(edge_gap),
            "brightness": float(brightness),
            "background": float(background),
            "sharpness": float(sharpness),
        },
        "boxes": boxes,
    }
