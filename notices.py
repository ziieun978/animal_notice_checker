"""지금 공고 중인 개와 고양이를 공공 API에서 받는다. 확인: python notices.py"""
import os
import re
from collections import Counter
from datetime import date, timedelta
from urllib.parse import unquote

import requests
from dotenv import load_dotenv

# 전화번호와 담당자 이름은 받아도 남기지 않는다
FIELDS = ["desertionNo", "upKindNm", "kindNm", "colorCd", "sexCd", "age", "weight", "happenDt",
          "happenPlace", "specialMark", "noticeEdt", "careNm", "careAddr", "popfile1", "popfile2"]


PHONE = re.compile(r"0\d{1,2}[-. ]?\d{3,4}[-. ]?\d{4}")
# 도로명이나 동 이름 뒤의 번지까지만 남긴다
ADDRESS = re.compile(r"^.*?(?:로|길|동|리|가|읍|면)\s*(?:산\s*)?\d+(?:-\d+)?(?:번?길\s*\d+(?:-\d+)?)?(?=\s|\(|,|$)")


class NoticeError(Exception):
    """공고를 받지 못했다. 문구에 키나 요청 주소를 넣지 않는다."""


def clean_address(text):
    """주소 뒤의 건물 이름을 뺀다. 휴대폰 번호가 적힌 곳도 있어서 받자마자 지운다."""
    found = ADDRESS.match(text or "")
    if found:
        return " ".join(found.group().split())
    return " ".join(re.sub(r"\(.*?\)", "", PHONE.sub("", text or "")).split())


def get_page(page, begin, end, only_open=True):
    params = {
        "serviceKey": unquote(os.environ["ANIMAL_API_KEY"]),
        "bgnde": begin.strftime("%Y%m%d"),
        "endde": end.strftime("%Y%m%d"),
        "numOfRows": 1000,
        "pageNo": page,
        "_type": "json",
    }
    if only_open:
        params["state"] = "notice"
    try:
        r = requests.get(os.environ["URL"], params=params, timeout=30)
    except requests.RequestException as e:
        # 원래 오류 메시지에는 키가 든 주소가 있어서 오류 종류만 남긴다
        raise NoticeError(f"요청 실패: {type(e).__name__}") from None
    found = re.search(r"(?:resultCode|returnReasonCode)\W+(\d+)", r.text)
    code = found.group(1) if found else "없음"
    if r.status_code != 200 or code != "00":
        raise NoticeError(f"API 오류: HTTP {r.status_code}, resultCode {code}")
    return r.json()["response"]["body"]


def get_all(begin, end, only_open=True):
    """기간 안의 공고를 모든 쪽에서 받는다."""
    rows, page = [], 1
    while True:
        body = get_page(page, begin, end, only_open)
        items = body["items"]["item"] if body["items"] else []
        rows += items
        if not items or len(rows) >= int(body["totalCount"]):
            return rows
        page += 1


def load_keys():
    load_dotenv()
    if not os.getenv("ANIMAL_API_KEY") or not os.getenv("URL"):
        raise NoticeError("ANIMAL_API_KEY나 URL을 찾지 못함")


def fetch_notices(days=14):
    """최근 days일 동안 구조되어 공고 중인 개와 고양이를 모두 받는다."""
    load_keys()
    end = date.today()
    rows = get_all(end - timedelta(days=days), end)

    # 받는 동안 새 공고가 올라오면 같은 공고가 두 쪽에 나올 수 있어서 번호로 하나만 남긴다
    unique = {row["desertionNo"]: row for row in rows if row["upKindNm"] in ("개", "고양이")}
    notices = []
    for row in unique.values():
        notice = {field: row.get(field) for field in FIELDS}
        notice["careAddr"] = clean_address(notice["careAddr"])
        for field in ("happenPlace", "specialMark"):
            notice[field] = PHONE.sub("", notice[field] or "")
        notices.append(notice)
    return notices


if __name__ == "__main__":
    try:
        notices = fetch_notices()
    except NoticeError as e:
        raise SystemExit(str(e))
    print("받은 공고:", len(notices), dict(Counter(n["upKindNm"] for n in notices)))
    print("사진이 있는 공고:", sum(bool(n["popfile1"]) for n in notices))
    print("보호소 주소:", len({n["careAddr"] for n in notices}), "곳")
