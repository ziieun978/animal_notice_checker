"""보호소 주소를 지도 좌표로 바꾼다 (카카오 로컬 API). 확인: python -m find.location"""
import os
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from dotenv import load_dotenv

URL = "https://dapi.kakao.com/v2/local/search/address.json"


class LocationError(Exception):
    """카카오에 물어보지 못했다. 주소를 못 찾은 것과 다르다."""


def ask_kakao(address):
    headers = {"Authorization": f"KakaoAK {os.environ['KAKAO_REST_API_KEY']}"}
    try:
        r = requests.get(URL, params={"query": address}, headers=headers, timeout=10)
    except requests.RequestException as e:
        raise LocationError(f"요청 실패: {type(e).__name__}") from None
    if r.status_code != 200:
        raise LocationError(f"카카오 API 오류: HTTP {r.status_code}")
    return r.json()["documents"]


def find_location(address):
    """(위도, 경도)를 돌려준다. 번지까지 정확히 찾지 못하면 None."""
    if not address:
        return None
    try:
        documents = ask_kakao(address)
    except LocationError:
        # 한 곳만 잠깐 실패해도 지도 전체가 안 나오므로 한 번 더 물어본다
        time.sleep(1)
        documents = ask_kakao(address)
    for found in documents:
        # 동이나 도로까지만 찾은 결과(REGION, ROAD)는 엉뚱한 곳에 핀이 생겨서 쓰지 않는다
        if found["address_type"] in ("REGION_ADDR", "ROAD_ADDR"):
            return float(found["y"]), float(found["x"])
    return None


def find_locations(addresses):
    load_dotenv()
    if not os.getenv("KAKAO_REST_API_KEY"):
        raise LocationError("KAKAO_REST_API_KEY를 찾지 못함")
    addresses = list(addresses)
    with ThreadPoolExecutor(8) as pool:
        return dict(zip(addresses, pool.map(find_location, addresses)))


if __name__ == "__main__":
    from find.notices import NoticeError, fetch_notices

    try:
        found = find_locations({n["careAddr"] for n in fetch_notices()})
    except (NoticeError, LocationError) as e:
        raise SystemExit(str(e))
    missing = [address for address, place in found.items() if place is None]
    print("보호소 주소:", len(found), "찾음:", len(found) - len(missing), "못 찾음:", len(missing))
    print("\n".join(missing))
