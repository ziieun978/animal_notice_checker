"""사실 검사가 지어낸 내용을 찾는지 평가하기. 실행: python -m evaluation.evaluate_facts
글과 기준은 2026-12-24에 결과를 보기 전에 정함. 한 번만 실행하고, 결과를 본 뒤에 바꾸지 않기"""
import csv
import json
import time
from pathlib import Path

import groq

from check import intro

CASES = Path("evaluation/facts_cases.json")  # 지어낸 동물 10마리의 정상 글과 거짓 글
RESULT = Path("data/eval/result_facts.csv")
GOAL_FOUND, GOAL_WRONG = 8, 2  # 거짓 10개 중 8개 이상 찾고, 정상 10개 중 잘못 표시는 2개 이하
WAIT = 15  # Groq 무료 한도를 넘지 않게 쉬는 시간(초)
real_ask = intro.ask_groq


def ask_again(*args, **options):
    """연결 오류나 사용 한도일 때만 다시 묻기. 끝내 안 되면 저장하지 않고 멈추기"""
    for _ in range(3):
        try:
            return real_ask(*args, **options)
        except (groq.RateLimitError, groq.APIConnectionError) as e:
            print(f"  {type(e).__name__}: 1분 뒤 다시 물어봄", flush=True)
            time.sleep(60)
        except (groq.AuthenticationError, groq.NotFoundError) as e:
            raise SystemExit(f"{type(e).__name__}: 키나 모델 이름을 확인하기. 저장하지 않음")
    raise SystemExit("Groq에 연결하지 못함. 저장하지 않음")


def overlaps(text, item, lie):
    """표시한 부분이 거짓말과 겹치는지 보기"""
    a, b = text.index(item), text.index(lie)
    return a < b + len(lie) and b < a + len(item)


def judge(text, lie, checked):
    """(판정, 거짓말이 아닌데 표시한 수)를 돌려주기. 정상 글이면 lie는 None임"""
    if checked["status"] != "ok":
        return "검사 못 함", 0
    hits = [lie is not None and overlaps(text, item, lie) for item in checked["unsupported"]]
    if lie is None:
        return ("잘못 표시" if hits else "맞음"), len(hits)
    return ("찾음" if any(hits) else "놓침"), hits.count(False)


def main():
    if RESULT.exists():
        raise SystemExit(f"{RESULT}가 이미 있음. 평가는 한 번만 한다")
    intro.load_dotenv()
    groq.Groq()  # 키가 없으면 여기서 멈춤
    intro.ask_groq = ask_again

    rows = []
    for number, case in enumerate(json.loads(CASES.read_text(encoding="utf-8")), 1):
        for kind, lie in (("정상", None), ("거짓", case["lie"])):
            text = case["normal"] if lie is None else case["false"]
            checked = intro.check_facts(case["notice"], text)
            verdict, extra = judge(text, lie, checked)
            rows.append({"번호": number, "글": kind, "판정": verdict, "다른 곳 표시": extra,
                         "거짓말": lie or "", "표시한 부분": " / ".join(checked["unsupported"])})
            print(f"{number}번 {kind}: {verdict} | {rows[-1]['표시한 부분']}", flush=True)
            time.sleep(WAIT)

    with open(RESULT, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, rows[0])
        writer.writeheader()
        writer.writerows(rows)

    def count(kind, verdict):
        return sum(r["글"] == kind and r["판정"] == verdict for r in rows)

    found, wrong = count("거짓", "찾음"), count("정상", "잘못 표시")
    skipped = count("거짓", "검사 못 함"), count("정상", "검사 못 함")
    print(f"\n거짓 글 10개 중 찾음 {found}개, 놓침 {count('거짓', '놓침')}개, 검사 못 함 {skipped[0]}개 (목표 {GOAL_FOUND}개 이상)")
    print(f"정상 글 10개 중 잘못 표시 {wrong}개, 검사 못 함 {skipped[1]}개 (목표 {GOAL_WRONG}개 이하)")
    print(f"거짓 글에서 다른 곳까지 표시한 수: {sum(r['다른 곳 표시'] for r in rows if r['글'] == '거짓')}개")


if __name__ == "__main__":
    main()
