"""지금 공고 중인 개와 고양이를 공공 API에서 받기. 확인: python -m find.notices"""
import os
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

import requests
from dotenv import load_dotenv

from check.intro import PHONE


# 전화번호와 담당자 이름은 받아도 남기지 않는다
FIELDS = ["desertionNo", "noticeNo", "upKindNm", "kindNm", "colorCd", "sexCd", "age", "weight", "happenDt",
          "happenPlace", "specialMark", "noticeEdt", "careNm", "careAddr", "popfile1", "popfile2"]
# 공고마다 옛 이름과 새 이름을 섞어 쓰므로 새 이름으로 맞춘다
NEW_REGION = {
    "강원도": "강원특별자치도",
    "전라북도": "전북특별자치도",
    "전라남도": "전남광주통합특별시",
    "광주광역시": "전남광주통합특별시",
    "충남": "충청남도",
}


# 도로명이나 동 이름 뒤의 번지까지만 남긴다
ADDRESS = re.compile(r"^.*?(?:로|길|동|리|가|읍|면)\s*(?:산\s*)?\d+(?:-\d+)?(?:번?길\s*\d+(?:-\d+)?)?(?=\s|\(|,|$)")

KST = timezone(timedelta(hours=9))
# 배포한 서버의 시계는 한국 시간이 아님

class NoticeError(Exception):
    """공고를 받지 못했다. 문구에 키나 요청 주소를 넣지 않는다."""


def clean_address(text):
    """주소 뒤의 건물 이름을 뺀다. 휴대폰 번호가 적힌 곳도 있어서 받자마자 지운다."""
    found = ADDRESS.match(text or "")
    if found:
        return " ".join(found.group().split())
    return " ".join(re.sub(r"\(.*?\)", "", PHONE.sub("", text or "")).split())


def region_of(address):
    first = address.split(" ")[0]
    return NEW_REGION.get(first, first)


def short_age(age):
    """2026(60일미만)(년생) -> 2026년생 (60일 미만)"""
    year = re.match(r"\d{4}", age or "")
    if not year:
        return "나이 모름"
    return f"{year.group()}년생" + (" (60일 미만)" if "60일미만" in age else "")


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
    end = datetime.now(KST).date()
    
    middle = end - timedelta(days=days // 2)
    # API가 느릴 때가 많아서 기간을 둘로 나눠 동시에 받는다
    with ThreadPoolExecutor(2) as pool:
        older = pool.submit(get_all, end - timedelta(days=days), middle - timedelta(days=1))
        newer = pool.submit(get_all, middle, end)
        rows = older.result() + newer.result()

    # 받는 동안 새 공고가 올라오면 같은 공고가 두 쪽에 나올 수 있어서 번호로 하나만 남긴다
    unique = {row["desertionNo"]: row for row in rows if row["upKindNm"] in ("개", "고양이")}
    notices = []
    for row in unique.values():
        notice = {field: row.get(field) for field in FIELDS}
        notice["careAddr"] = clean_address(notice["careAddr"])
        for field in ("happenPlace", "specialMark", "careNm", "kindNm", "colorCd"):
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
