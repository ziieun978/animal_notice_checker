import json
import random
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

import pandas as pd
import requests
from PIL import Image

IMAGES = Path("data/eval/images")
NOTICES = Path("data/eval/notices.csv")
# 담당자 이름과 연락처는 넣지 않는다
COLUMNS = ["desertionNo", "split", "upKindNm", "careRegNo", "happenDt", "happenPlace",
           "colorCd", "weight", "age", "specialMark", "sfeSoci", "sfeHealth",
           "healthChk", "vaccinationChk", "popfile1", "popfile2"]


def load_items(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    items = data["response"]["body"]["items"]["item"]
    return items


def group_key(item):
    # 보호소, 발견 장소, 구조일이 모두 같으면 함께 구조된 형제로 본다
    return item["careRegNo"], item["happenPlace"].strip(), item["happenDt"]



def pick(items, n_tune, n_test):
    seen = set()
    result = []

    for i in items:
        key = group_key(i)
        if key not in seen:
            seen.add(key)
            result.append(i)

    random.seed(42)
    random.shuffle(result)

    tune = result[:n_tune]
    test = result[n_tune:n_tune + n_test]
    print("전체:", len(items), "형제를 묶은 뒤:", len(result),
          "기준용:", len(tune), "확인용:", len(test))
    return tune, test


def download(item):
    path = IMAGES / (item["desertionNo"] + ".jpg")
    if path.exists():
        return True
    for attempt in range(2):  # 실패하면 한 번 더 요청한다
        try:
            r = requests.get(item["popfile1"], timeout=20)
            r.raise_for_status()
            Image.open(BytesIO(r.content)).load()  # 사진이 열리는지 확인
        except (requests.RequestException, OSError) as e:
            print("사진 실패:", item["desertionNo"], type(e).__name__)
            continue
        path.write_bytes(r.content)
        return True
    return False


if NOTICES.exists():
    raise SystemExit("notices.csv가 이미 있습니다. 정답과 어긋나지 않도록 멈춥니다.")

dogs = load_items("data/response.json") + load_items("data/response_old.json")
dog_tune, dog_test = pick(dogs, 20, 30)

cats = load_items("data/response_cat.json")
cat_tune, cat_test = pick(cats, 10, 20)

rows = []
for split, items in [("tune", dog_tune + cat_tune), ("test", dog_test + cat_test)]:
    for item in items:
        rows.append({**item, "split": split})
random.shuffle(rows)  # 정답을 붙일 때 개와 고양이가 섞여 나오게 한다

IMAGES.mkdir(parents=True, exist_ok=True)
with ThreadPoolExecutor(4) as pool:  # 사진을 4장씩 동시에 받는다
    ok = list(pool.map(download, rows))
print("받은 사진:", ok.count(True), "/", len(rows))

if all(ok):
    pd.DataFrame(rows).reindex(columns=COLUMNS).to_csv(NOTICES, index=False, encoding="utf-8-sig")
    print("저장:", NOTICES)
