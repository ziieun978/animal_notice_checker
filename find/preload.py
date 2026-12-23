"""공고 목록과 공고 사진의 벡터를 뒤에서 미리 준비해, 화면을 연 사람이 기다리지 않게 하기."""
import time
import traceback
from threading import Lock, Thread
import requests
import streamlit as st

from find.notices import NoticeError, fetch_notices

REFRESH = 3600  # 1시간마다 새 공고를 받는다
RETRY = 60  # 공고를 받지 못하면 1분 뒤에 다시 받는다
MAX_AGE = 2 * REFRESH  # 뒤에서 받기가 실패해 이보다 오래되면 화면에서 직접 받는다


@st.cache_resource
def make_store():
    """앱이 켜져 있는 동안만 기억하고 파일로 남기지 않는다. 올린 사진은 넣지 않는다."""
    # 코드를 고쳐 이 파일이 다시 불려도 준비한 것을 이어서 쓰게 cache_resource에 둔다
    return {"notices": [], "time": 0.0, "failed": 0.0}, {}, Lock()


data, vectors, lock = make_store()  # vectors는 {공고 사진 주소: 벡터}


def refresh():
    data["notices"] = fetch_notices()
    data["time"] = time.time()


def load_notices():
    """미리 받아 둔 공고를 돌려준다. 없으면 받고, 새로 받지 못하면 전에 받은 것을 돌려준다."""
    with lock:  # 여러 명이 동시에 열어도 한 번만 받는다
        # 방금 실패했으면 바로 다시 묻지 않는다. 기다리는 사람이 줄을 서게 된다
        if time.time() - data["time"] > MAX_AGE and time.time() - data["failed"] > RETRY:
            try:
                refresh()
            except NoticeError as e:
                data["failed"] = time.time()
                print(f"공고를 받지 못함: {e}", flush=True)
    if not data["time"]:
        raise NoticeError("받아 둔 공고가 없음")
    return data["notices"]


def run():
    load = load_notices
    while True:
        wait = REFRESH
        try:
            load()
            load = refresh
            from find import similar  # 불러오는 데 오래 걸려서 화면을 막지 않게 여기서 부른다

            similar.download_model()
            similar.add_vectors(data["notices"], vectors)
            print(f"미리 준비함: 공고 {len(data['notices'])}건, 사진 {len(vectors)}장", flush=True)
        except (NoticeError, requests.RequestException) as e:
            print(f"공고나 모델을 미리 받지 못함: {e}", flush=True)
            wait = RETRY
        except Exception:  # 여기서 멈추면 앱을 다시 켤 때까지 새 공고를 준비하지 못한다
            traceback.print_exc()
        time.sleep(wait)


@st.cache_resource
def start_preload():
    """앱을 켠 뒤 한 번만 실행된다."""
    Thread(target=run, daemon=True).start()
