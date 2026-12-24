import json
import os
import re
from urllib.parse import unquote

import requests
from dotenv import load_dotenv


load_dotenv()
url = os.getenv("URL")
key = os.getenv("ANIMAL_API_KEY")
if not key:
    raise SystemExit("ANIMAL_API_KEY를 찾지 못했습니다.")

params = {
    "serviceKey": unquote(key),
    "state": "notice",
    "numOfRows": 1000,
    "pageNo": 1,
    "_type": "json",
    "bgnde":"20261214",
    "endde":"20261221",
    "upkind": 422400,
}

try:
    r = requests.get(url, params=params, timeout=30)
except requests.RequestException as e:
    # 원래 오류 메시지에는 키가 든 주소가 있어서 오류 종류만 보여 주기
    raise SystemExit(f"요청 실패: {type(e).__name__}") from None

found = re.search(r"(?:resultCode|returnReasonCode)\W+(\d+)", r.text)
code = found.group(1) if found else "없음"
if r.status_code != 200 or code != "00":
    raise SystemExit(f"API 오류: HTTP {r.status_code}, resultCode {code}")

data = r.json()
items = data["response"]["body"]["items"]["item"]
print("전체:", data["response"]["body"]["totalCount"], "받은 공고:", len(items))
print("동물 종류:", {i["upKindNm"] for i in items})

with open("data/response_cat.json", "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False)
print("저장: data/response_cat.json")
