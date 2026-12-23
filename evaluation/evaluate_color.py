"""AI가 사진에서 읽은 털색을 직원이 공고에 쓴 털색과 비교한다. 확인용 사진만 쓴다. 사용법: python -m evaluation.evaluate_color

색 묶음과 판정 기준은 결과를 보기 전인 2026-12-23에 정했다. 결과를 본 뒤에 바꾸지 않는다.
"""
import time
from pathlib import Path

import pandas as pd

from check.photo_check import load_image
from check.photo_read import read_photo

EVAL = Path("data/eval")
RESULT = EVAL / "result_color.csv"
WAIT = 30  # Groq 무료 한도 때문에 1분에 2장만 보낸다

SAME = {
    "흰색": ["흰", "하양", "백"],
    "검정": ["검은색", "검", "흑"],
    "갈색": ["갈", "초코", "쵸콜릿", "고동"],
    "황색": ["황갈", "황토", "황", "레몬", "노랑", "금갈", "금", "겨자", "치즈"],
    "크림색": ["크림"],
    "회색": ["연회", "청회", "회", "은색", "블루"],
}
GROUP = {word: color for color, words in SAME.items() for word in words}


def to_colors(text):
    """털색 글을 색 묶음으로 바꾼다. 무늬만 적혀 있으면 빈 집합이다."""
    found = {"흰색", "검정", "황색"} if "삼색" in text else set()
    # "황갈"이 "갈"로 읽히지 않게 긴 말부터 찾고 지운다
    for word in sorted(GROUP, key=len, reverse=True):
        if word in text:
            found.add(GROUP[word])
            text = text.replace(word, " ")
    return found


def judge(truth, answer):
    if truth == answer:
        return "맞음"
    return "부분 맞음" if truth & answer else "틀림"


def main():
    notices = pd.read_csv(EVAL / "notices.csv", dtype=str)
    notices = notices[notices["split"] == "test"]
    # 중간에 멈추면 읽은 사진 다음부터 이어서 한다
    rows = pd.read_csv(RESULT, dtype=str, keep_default_na=False).to_dict("records") if RESULT.exists() else []
    done = {row["desertionNo"] for row in rows}

    for number, truth in zip(notices["desertionNo"], notices["colorCd"]):
        if number in done:
            continue
        image = load_image(EVAL / "images" / f"{number}.jpg")
        for _ in range(3):  # 한도나 시간 초과로 실패하면 기다렸다가 두 번 더 해 본다
            result = read_photo(image)
            if result["status"] != "failed":
                break
            time.sleep(60)
        rows.append({"desertionNo": number, "truth": truth, "status": result["status"], "answer": result["colorCd"]})
        pd.DataFrame(rows).to_csv(RESULT, index=False, encoding="utf-8-sig")
        print(f"{len(rows)}/{len(notices)} {result['status']}", flush=True)
        if result["status"] == "ok":
            time.sleep(WAIT)

    data = pd.DataFrame(rows)
    print("\n읽은 상태:", data["status"].value_counts().to_dict())
    data = data[data["status"] == "ok"]
    known = data[data["truth"].map(lambda text: bool(to_colors(text)))]
    print(f"색 없이 무늬만 적혀 뺀 공고 {len(data) - len(known)}건")
    verdicts = [judge(to_colors(t), to_colors(a)) for t, a in zip(known["truth"], known["answer"])]
    for verdict in ("맞음", "부분 맞음", "틀림"):
        print(f"{verdict}: {len(known)}장 중 {verdicts.count(verdict)}장")


if __name__ == "__main__":
    main()
