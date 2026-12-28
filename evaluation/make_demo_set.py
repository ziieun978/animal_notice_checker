"""시연용 공고를 뽑아 data/demo에 저장하기. 평가용 공고와 그 형제 공고는 뽑지 않기"""
import csv
import json
import random
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image

from check.intro import PHONE

DEMO = Path("data/demo")
COUNTS = {"개": 6, "고양이": 4}
# 화면에 넣을 항목만 저장하기. 담당자 이름과 연락처 항목은 넣지 않기
FIELDS = ["upKindNm", "colorCd", "happenPlace", "happenDt", "weight", "age", "specialMark",
          "sfeSoci", "sfeHealth", "healthChk", "vaccinationChk"]


def group_key(item):
    # 보호소, 발견 장소, 구조일이 모두 같으면 함께 구조된 형제로 보기
    return item["careRegNo"], item["happenPlace"].strip(), item["happenDt"]


def pick(items, eval_ids):
    """평가용과 겹치지 않게, 형제는 1건만 남겨 섞기"""
    seen = {group_key(i) for i in items if i["desertionNo"] in eval_ids}
    result = []
    for item in items:
        if group_key(item) not in seen:
            seen.add(group_key(item))
            result.append(item)
    random.Random(42).shuffle(result)
    return result


def main():
    items = []
    for name in ("response", "response_old", "response_cat"):
        with open(f"data/{name}.json", encoding="utf-8") as f:
            items += json.load(f)["response"]["body"]["items"]["item"]
    with open("data/eval/notices.csv", encoding="utf-8-sig") as f:
        eval_ids = {row["desertionNo"] for row in csv.DictReader(f)}

    DEMO.mkdir(parents=True, exist_ok=True)
    left, saved = dict(COUNTS), []
    for item in pick(items, eval_ids):
        if not left.get(item["upKindNm"]):
            continue
        try:
            r = requests.get(item["popfile1"], timeout=20)
            r.raise_for_status()
            Image.open(BytesIO(r.content)).load()  # 사진이 열리는지 확인
        except (requests.RequestException, OSError) as error:
            print("사진 실패, 다음 공고로:", item["desertionNo"], type(error).__name__)
            continue
        photo = item["desertionNo"] + ".jpg"
        (DEMO / photo).write_bytes(r.content)
        notice = {f: PHONE.sub("", item.get(f) or "").strip() for f in FIELDS}
        saved.append({"photo": photo, "notice": notice})
        left[item["upKindNm"]] -= 1

    with open(DEMO / "notices.json", "w", encoding="utf-8") as f:
        json.dump(saved, f, ensure_ascii=False, indent=1)
    print("저장:", len(saved), "건")


if __name__ == "__main__":
    main()
