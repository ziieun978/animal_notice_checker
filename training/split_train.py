"""잘라 둔 사진을 학습용, 검증용, 평가용으로 나눈다. 실행: python -m training.split_train
prepare_train.py가 모두 끝난 뒤에 실행한다."""
import random
import shutil
from collections import Counter
from pathlib import Path

CLIP = Path("data/clip")
FOLDERS = {"train": CLIP / "server/train", "val": CLIP / "server/val", "eval": CLIP / "eval"}

ids = sorted({path.stem[:-2] for path in (CLIP / "crops").glob("*.jpg")})
per_region = Counter(i[:6] for i in ids)  # 공고번호 앞 6자리는 지역
regions = sorted(per_region)
random.Random(42).shuffle(regions)

# 지역을 통째로 넣는다. 평가용, 검증용을 10%씩 채우고 나머지는 학습용
part_of, count = {}, Counter()
for region in regions:
    part = next((p for p in ("eval", "val") if count[p] < len(ids) * 0.1), "train")
    part_of[region] = part
    count[part] += per_region[region]

for folder in FOLDERS.values():
    folder.mkdir(parents=True)  # 이미 나눈 적이 있으면 섞이지 않게 여기서 멈춘다
for i in ids:
    for k in (1, 2):
        shutil.copy(CLIP / "crops" / f"{i}_{k}.jpg", FOLDERS[part_of[i[:6]]])
print(dict(count))
