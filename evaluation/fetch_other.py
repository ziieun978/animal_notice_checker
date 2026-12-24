"""개와 고양이가 아닌 공고 사진 45장을 받기. 정답은 label_other.py로 붙이기. 실행: python -m evaluation.fetch_other"""
import json
import random
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import cv2
import requests

from check.photo_check import load_image
from find.notices import KST, NoticeError, get_all, load_keys

FOLDER = Path("data/other")
COUNT = 45  # 알아볼 수 없거나 사람이 찍힌 사진을 빼고도 30장이 남게 넉넉히 받기
DAYS, STEP = 90, 15


def pick(rows, count):
    """함께 구조된 형제는 한 마리만 남기고 count건을 고르기"""
    groups = {}
    for row in sorted(rows, key=lambda r: r["desertionNo"]):
        key = row.get("careRegNo"), (row.get("happenPlace") or "").strip(), row.get("happenDt")
        groups.setdefault(key, row)
    result = list(groups.values())
    random.Random(42).shuffle(result)
    print(f"기타 공고 {len(rows)}건, 형제를 묶은 뒤 {len(result)}건")
    return result[:count]


def download(row):
    try:
        r = requests.get(row["popfile1"], timeout=20)
        r.raise_for_status()
    except requests.RequestException as e:
        print("사진 실패:", row["desertionNo"], type(e).__name__)
        return False
    image = load_image(r.content)
    if image is None:
        print("사진을 열 수 없음:", row["desertionNo"])
        return False
    # 다시 저장해서 사진 파일에 든 촬영 위치 같은 정보를 지우기
    (FOLDER / f"{row['desertionNo']}.jpg").write_bytes(cv2.imencode(".jpg", image)[1].tobytes())
    return True


def main():
    if (FOLDER / "ids.json").exists():
        raise SystemExit("이미 받았습니다. 정답과 어긋나지 않게 멈춥니다.")
    load_keys()
    end = datetime.now(KST).date()
    periods = [(end - timedelta(days=d + STEP - 1), end - timedelta(days=d)) for d in range(0, DAYS, STEP)]
    with ThreadPoolExecutor(2) as pool:
        parts = list(pool.map(lambda p: get_all(*p, only_open=False), periods))
    rows = {r["desertionNo"]: r for part in parts for r in part if r.get("upKindNm") not in ("개", "고양이")}
    chosen = pick(list(rows.values()), COUNT)

    FOLDER.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        ok = list(pool.map(download, chosen))
    ids = [r["desertionNo"] for r, done in zip(chosen, ok) if done]
    if len(ids) < 40:
        raise SystemExit(f"사진을 {len(ids)}장만 받았습니다. 잠시 뒤 다시 실행해 주세요.")
    (FOLDER / "ids.json").write_text(json.dumps(ids), encoding="utf-8")
    print(f"받은 사진: {len(ids)}장")


if __name__ == "__main__":
    try:
        main()
    except NoticeError as e:
        raise SystemExit(f"받지 못함: {e}")
