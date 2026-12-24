import json
from pathlib import Path

import cv2
from check.photo_check import find_animals, load_image

TRAIN = Path("data/train")
MIN_DIFF = 8
CROPS = Path("data/clip/crops")
MARGIN = 0.05  # 귀나 꼬리가 잘리지 않게 박스보다 조금 넓게 자르기

def shrink(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA)

def is_same(first, second):
    return cv2.absdiff(shrink(first), shrink(second)).mean() < MIN_DIFF


def crop_animal(image):
    """동물이 딱 한 마리일 때만 잘라서 돌려주기. 아니면 None."""
    boxes = find_animals(image)
    if len(boxes) != 1:
        return None
    x1, y1, x2, y2 = boxes[0]
    dx, dy = (x2 - x1) * MARGIN, (y2 - y1) * MARGIN
    return image[max(0, int(y1 - dy)):int(y2 + dy), max(0, int(x1 - dx)):int(x2 + dx)]


def main():
    notices = json.loads((TRAIN / "notices.json").read_text(encoding="utf-8"))
    CROPS.mkdir(parents=True, exist_ok=True)
    missing = same = not_one = saved = 0
    for n in notices:
        images = [load_image(TRAIN / "images" / f"{n['id']}_{k}.jpg") for k in (1, 2)]
        if any(image is None for image in images):
            missing += 1
            continue
        if is_same(*images):
            same += 1
            continue
        crops = [crop_animal(image) for image in images]
        if any(crop is None for crop in crops):
            not_one += 1
            continue
        for k, crop in enumerate(crops, 1):
            cv2.imwrite(str(CROPS / f"{n['id']}_{k}.jpg"), crop)
        saved += 1
    print(f"사진 없음 {missing}건, 같은 사진 {same}건, 한 마리 아님 {not_one}건, 저장 {saved}건")


if __name__ == "__main__":
    main()
