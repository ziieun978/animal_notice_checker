"""CLIP 학습용으로 지난 공고의 사진을 2장씩 모은다. 실행: python -m training.fetch_train
목록을 이미 받았으면 API를 부르지 않고 사진만 이어서 받는다."""
import json
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import cv2
import numpy as np
import requests

from find.notices import NoticeError, get_all, load_keys

OUT = Path("data/train")
DAYS = 90
PER_KIND = 2500  # 개와 고양이를 각각 이만큼까지 고른다
MAX_SIDE = 640  # CLIP은 224로 줄여 보므로 이 정도면 충분하다


def group_key(row):
    """함께 구조된 형제는 같은 값이 된다."""
    return row["careRegNo"], row["happenPlace"].strip(), row["happenDt"]


def pick(rows, used_groups, per_kind=PER_KIND):
    """평가에 쓴 공고와 그 형제를 빼고, 형제 가운데 하나씩만 무작위로 고른다."""
    rows = sorted({row["desertionNo"]: row for row in rows}.values(), key=lambda row: row["desertionNo"])
    random.Random(42).shuffle(rows)
    seen, count, result = set(used_groups), Counter(), []
    for row in rows:
        kind, first, second = row["upKindNm"], row.get("popfile1"), row.get("popfile2")
        if kind not in ("개", "고양이") or not first or not second or first == second:
            continue
        if group_key(row) in seen or count[kind] >= per_kind:
            continue
        seen.add(group_key(row))
        count[kind] += 1
        # 주소와 연락처는 학습에 필요 없으므로 남기지 않는다
        result.append({"id": row["desertionNo"], "kind": kind, "photos": [first, second]})
    return result


def used_groups():
    """평가용 80건과 학습 전 점수를 잰 공고는 모두 이 파일들에서 나왔다."""
    groups = set()
    for name in ("response", "response_old", "response_cat"):
        data = json.loads(Path(f"data/{name}.json").read_text(encoding="utf-8"))
        groups |= {group_key(row) for row in data["response"]["body"]["items"]["item"]}
    return groups


def fetch_list():
    load_keys()
    rows, end = [], date.today()
    for start in range(0, DAYS, 7):
        last = end - timedelta(days=start)
        rows += get_all(last - timedelta(days=min(6, DAYS - start - 1)), last, only_open=False)
        print(f"{last}까지 7일: 누적 {len(rows)}건", flush=True)
    return pick(rows, used_groups())


def save_photo(job):
    url, path = job
    if path.exists():
        return True
    for _ in range(2):
        try:
            r = requests.get(url, timeout=30)
        except requests.RequestException:
            continue
        image = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR) if r.content else None
        if r.status_code == 200 and image is not None:
            scale = MAX_SIDE / max(image.shape[:2])
            if scale < 1:
                image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            path.write_bytes(cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes())
            return True
    return False


def main():
    list_path = OUT / "notices.json"
    if not list_path.exists():
        notices = fetch_list()
        (OUT / "images").mkdir(parents=True, exist_ok=True)
        list_path.write_text(json.dumps(notices, ensure_ascii=False), encoding="utf-8")
    notices = json.loads(list_path.read_text(encoding="utf-8"))
    print("고른 공고:", dict(Counter(n["kind"] for n in notices)))

    jobs = [(url, OUT / "images" / f"{n['id']}_{k}.jpg") for n in notices for k, url in enumerate(n["photos"], 1)]
    done = []
    with ThreadPoolExecutor(4) as pool:
        for ok in pool.map(save_photo, jobs):
            done.append(ok)
            if len(done) % 500 == 0:
                print(f"사진 {len(done)}/{len(jobs)}, 실패 {done.count(False)}", flush=True)
    pairs = sum(done[k] and done[k + 1] for k in range(0, len(done), 2))
    print(f"끝: 사진 2장이 모두 있는 공고 {pairs}건, 실패한 사진 {done.count(False)}장")


if __name__ == "__main__":
    try:
        main()
    except NoticeError as e:
        raise SystemExit(str(e))
