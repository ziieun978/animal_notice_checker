"""붙여 둔 정답과 사진 점검 결과를 비교한다. 사용법: python -m evaluation.evaluate tune"""
import sys
from pathlib import Path

import pandas as pd

from check.photo_check import check_photo, load_image

EVAL = Path("data/eval")
CODES = ["small", "cropped", "dark", "blurry"]

split = sys.argv[1] if len(sys.argv) > 1 else ""
if split not in ("tune", "test"):
    raise SystemExit("기준용은 tune, 확인용은 test를 붙여 실행하세요.")

notices = pd.read_csv(EVAL / "notices.csv", dtype=str)[["desertionNo", "split", "upKindNm"]]
labels = pd.read_csv(EVAL / "labels.csv", dtype={"desertionNo": str})

# 잘림은 다시 나눈 결과에서 "사진 밖으로 나감"만 인정한다
review = pd.read_csv(EVAL / "cropped_review.csv", dtype=str)
cropped_one = labels[(labels["animal_count"] == "한 마리") & labels["cropped"]]
if set(cropped_one["desertionNo"]) != set(review["desertionNo"]):
    raise SystemExit("review_app.py에서 잘림 사진을 모두 나눈 뒤 실행하세요.")
labels["cropped"] = labels["desertionNo"].isin(
    review[review["kind"] == "사진 밖으로 나감"]["desertionNo"])

data = labels.merge(notices[notices["split"] == split], on="desertionNo")

rows = []
for no in data["desertionNo"]:
    result = check_photo(load_image(EVAL / "images" / f"{no}.jpg"))
    found = [p["code"] for p in result["problems"]]
    rows.append({"desertionNo": no, "found": result["reason"] or "one", **result["measures"],
                 **{f"pred_{c}": c in found for c in CODES}})
data = data.merge(pd.DataFrame(rows), on="desertionNo")
data.to_csv(EVAL / f"result_{split}.csv", index=False, encoding="utf-8-sig")

print(f"[{split}] 사진 {len(data)}장, YOLO가 한 마리를 찾음 {(data['found'] == 'one').sum()}장")
print(pd.crosstab(data["animal_count"], data["found"]))

# 작음·잘림 등은 사람이 "한 마리"로 본 사진에서만 비교한다
one = data[data["animal_count"] == "한 마리"]
print(f"\n한 마리 사진 {len(one)}장에서 비교")
for c in CODES:
    truth, pred = one[c], one[f"pred_{c}"]
    hit = (truth & pred).sum()
    print(f"{c}: 문제 사진 {truth.sum()}장 중 {hit}장 찾음 / 표시한 {pred.sum()}장 중 {hit}장이 맞음")
