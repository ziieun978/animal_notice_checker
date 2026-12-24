"""600가지를 배운 YOLO와 Groq 이미지 모델 중 어느 쪽이 동물 종류를 잘 맞히는지 비교하기.
실행: python -m evaluation.compare_kinds yolo  또는  python -m evaluation.compare_kinds groq

2026-12-24, 결과를 보기 전에 정한 기준
- 합격: 기타 27장 중 22장 이상을 종류까지 맞힘 (45장 중 18장은 알아볼 수 없거나 사람이 보여서 뺌). 둘 다 합격이면 더 많이 맞힌 쪽, 같으면 사진을 밖으로 보내지 않는 YOLO
- 결과를 본 뒤 종류 목록, 신뢰도, 프롬프트를 바꾸지 않기
"""
import base64
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

import cv2
import groq
import pandas as pd
from dotenv import load_dotenv

from check.photo_check import MIN_CONFIDENCE, find_animals, load_image
from check.photo_read import KIND_PROMPT, MODEL, UNKNOWN, crop_animal

OTHER = Path("data/other")
YOLO_PATH = Path("data/yolov8n-oiv7.pt")
GOAL, PASS = 27, 22
PETS = 10  # 섞어 넣을 개와 고양이 수 (각각)
WAIT = 31  # Groq가 1분에 사진 2장쯤만 받음

# 정답 화면의 종류와 YOLO가 배운 이름. 기니피그, 페럿은 YOLO가 배우지 않음
YOLO_NAMES = {
    "개": ["Dog"], "고양이": ["Cat"], "토끼": ["Rabbit"], "닭": ["Chicken"], "오리": ["Duck"], "거위": ["Goose"],
    "앵무새": ["Parrot"], "햄스터": ["Hamster"], "기니피그": [], "고슴도치": ["Hedgehog"], "페럿": [],
    "다람쥐": ["Squirrel"], "거북": ["Tortoise", "Turtle", "Sea turtle"], "도마뱀": ["Lizard"], "뱀": ["Snake"],
    "염소": ["Goat"], "양": ["Sheep"], "돼지": ["Pig"], "소": ["Cattle", "Bull"], "말": ["Horse"], "너구리": ["Raccoon"],
    "그 밖의 새": ["Bird", "Blue jay", "Canary", "Eagle", "Falcon", "Magpie", "Ostrich", "Owl", "Raven", "Sparrow",
               "Swan", "Turkey", "Woodpecker"],
    "그 밖의 동물": ["Alpaca", "Deer", "Fox", "Frog", "Monkey", "Mouse", "Mule", "Otter", "Skunk"],
}


def load_rows():
    """기타 27장과 개, 고양이를 섞은 목록을 [번호, 정답, 사진 경로]로 돌려주기"""
    labels = pd.read_csv(OTHER / "labels.csv", dtype=str)
    labels = labels[labels["kind"] != "빼기"]
    if len(labels) != GOAL:
        raise SystemExit(f"정답이 {len(labels)}장입니다. {GOAL}장이 되면 다시 실행해 주세요.")
    rows = [(i, kind, OTHER / f"{i}.jpg") for i, kind in zip(labels["desertionNo"], labels["kind"])]

    photos = {}
    for path in sorted(Path("data/train").rglob("*.jpg")):
        photos.setdefault(path.stem.split("_")[0], path)
    notices = json.loads(Path("data/train/notices.json").read_text(encoding="utf-8"))
    rng = random.Random(42)
    for kind in ("개", "고양이"):
        ids = sorted(n["id"] for n in notices if n["kind"] == kind and n["id"] in photos)
        rows += [(i, kind, photos[i]) for i in rng.sample(ids, PETS)]
    rng.shuffle(rows)
    return rows


def yolo_reader():
    from ultralytics import YOLO

    model = YOLO(YOLO_PATH)
    kinds = {name: kind for kind, names in YOLO_NAMES.items() for name in names}
    numbers = {number: kinds[name] for number, name in model.names.items() if name in kinds}

    def read(image, _):
        boxes = model.predict(image, classes=list(numbers), conf=MIN_CONFIDENCE, verbose=False)[0].boxes
        return numbers[int(boxes.cls[boxes.conf.argmax()])] if len(boxes) else UNKNOWN
    return read


def groq_reader():
    load_dotenv()
    client = groq.Groq(timeout=30, max_retries=0)

    def read(image, answer):
        boxes = find_animals(image)
        if len(boxes) == 1:
            image = crop_animal(image, boxes[0])
        elif answer in ("개", "고양이"):
            # 이 사진들은 사람이 찍혔는지 확인하지 않아서, 동물만 잘라 낼 수 없으면 보내지 않기
            return UNKNOWN
        else:
            image = crop_animal(image, (0, 0, image.shape[1], image.shape[0]))  # 자르지 않고 크기만 줄이기
        photo = base64.b64encode(cv2.imencode(".jpg", image)[1]).decode()
        for attempt in range(3):
            time.sleep(WAIT)
            try:
                response = client.chat.completions.create(
                    model=MODEL, temperature=0, reasoning_effort="none", response_format={"type": "json_object"},
                    messages=[{"role": "user", "content": [
                        {"type": "text", "text": KIND_PROMPT},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{photo}"}}]}])
                kind = json.loads(response.choices[0].message.content or "").get("kind")
                return kind if kind in YOLO_NAMES else UNKNOWN
            except (ValueError, AttributeError, groq.BadRequestError) as e:
                if isinstance(e, groq.BadRequestError) and "json_validate_failed" not in str(e):
                    raise SystemExit("Groq가 요청을 거절했습니다. 요청 형식이나 모델 이름을 확인해 주세요.")
                return UNKNOWN  # AI가 형식에 맞지 않게 답한 것은 못 맞힌 것으로 세기
            except (groq.RateLimitError, groq.APIConnectionError, groq.InternalServerError) as e:
                print("  다시 시도:", type(e).__name__)
                time.sleep(30)
            except groq.APIStatusError as e:
                raise SystemExit(f"Groq 오류: {type(e).__name__}")
        raise SystemExit("Groq가 계속 답하지 않아 멈춥니다. 다시 실행하면 이어서 합니다.")
    return read


def report(name, table):
    other = table[~table["kind"].isin(["개", "고양이"])]
    right = int((other["kind"] == other["answer"]).sum())
    print(f"\n[{name}] 기타 {right}/{len(other)}장 맞힘 → {'합격' if right >= PASS else '불합격'} (기준 {PASS}장)")
    print(f"  기타를 개나 고양이로 봄: {int(other['answer'].isin(['개', '고양이']).sum())}장, 모름: {int((other['answer'] == UNKNOWN).sum())}장")
    for kind in ("개", "고양이"):
        part = table[table["kind"] == kind]
        print(f"  {kind}: {int((part['answer'] == kind).sum())}/{len(part)}장 맞힘")
    print("  종류별:", ", ".join(f"{k} {int((g['kind'] == g['answer']).sum())}/{len(g)}" for k, g in other.groupby("kind")))
    wrong = Counter(zip(*[table.loc[table["kind"] != table["answer"], c] for c in ("kind", "answer")]))
    print("  틀린 것:", ", ".join(f"{k}→{a} {n}장" for (k, a), n in wrong.most_common()) or "없음")


def main(name):
    rows = load_rows()
    path = OTHER / f"result_{name}.csv"
    done = pd.read_csv(path, dtype=str).to_dict("records") if path.exists() else []
    finished = {r["id"] for r in done}
    todo = [r for r in rows if r[0] not in finished]
    read = {"yolo": yolo_reader, "groq": groq_reader}[name]() if todo else None
    for number, kind, photo in todo:
        done.append({"id": number, "kind": kind, "answer": read(load_image(photo), kind)})
        pd.DataFrame(done).to_csv(path, index=False, encoding="utf-8-sig")  # 중간에 멈춰도 이어서 할 수 있게
        print(f"{len(done)}/{len(rows)}", flush=True)
    report(name, pd.DataFrame(done))


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("yolo", "groq"):
        raise SystemExit("뒤에 yolo나 groq를 써 주세요.")
    main(sys.argv[1])
