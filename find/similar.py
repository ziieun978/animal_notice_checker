"""올린 사진과 비슷한 공고를 추가 학습한 CLIP으로 찾기."""
import hashlib
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from threading import Lock

import cv2
import requests
import torch
import torch.nn.functional as F
from PIL import Image
from transformers import CLIPVisionModelWithProjection

from check.photo_check import load_image
from training.prepare_train import crop_animal
from training.train_clip import test_view

MODEL = Path(__file__).resolve().parent.parent / "data/clip/clip_best"
MODEL_URL = "https://github.com/ziieun978/animal_notice_checker/releases/download/v1.0"
MODEL_SHA256 = "00aff3ef92248e00b2bd34488a93d18a4b2c916602810ec9fbccc973e0f3185c"
MAX_SIDE = 640  # 학습 사진과 같은 크기로 줄인다
CHUNK = 16  # 한 번에 받아 두는 사진 수
chunk_lock = Lock()

def download_model():
    """학습한 모델이 없으면 GitHub Release에서 받기."""
    if MODEL.exists():
        return
    # 받다가 끊긴 모델을 쓰지 않게, 다 받아 확인한 뒤에 폴더 이름을 바꾼다
    part = MODEL.with_name("clip_best_part")
    part.mkdir(parents=True, exist_ok=True)
    for name in ("config.json", "model.safetensors"):
        with requests.get(f"{MODEL_URL}/{name}", stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(part / name, "wb") as f:
                for block in r.iter_content(2**20):
                    f.write(block)
    with open(part / "model.safetensors", "rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != MODEL_SHA256:
            raise RuntimeError("받은 모델이 올린 모델과 다름")
    part.rename(MODEL)

@lru_cache(maxsize=1)
def get_model():
    return CLIPVisionModelWithProjection.from_pretrained(MODEL).eval()


def shrink(image):
    scale = MAX_SIDE / max(image.shape[:2])
    if scale >= 1:
        return image
    return cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)


def download(url):
    """공고 사진을 받는다. 받지 못하거나 열 수 없으면 None."""
    try:
        r = requests.get(url.replace("http://", "https://", 1), timeout=15)
    except requests.RequestException:
        return None
    image = load_image(r.content) if r.status_code == 200 else None
    return None if image is None else shrink(image)


@torch.no_grad()
def to_vector(image):
    """동물만 잘라 숫자 벡터로 바꾼다. 한 마리로 잡히지 않으면 사진 전체를 쓴다."""
    image = shrink(image)
    crop = crop_animal(image)
    crop = image if crop is None else crop
    pixels = test_view(Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)))
    return F.normalize(get_model()(pixel_values=pixels[None]).image_embeds[0], dim=0)


def add_vectors(notices, known, on_progress=lambda done, total: None):
    """아직 계산하지 않은 공고 사진의 벡터를 known({사진 주소: 벡터})에 더한다."""
    new = [n["popfile1"] for n in notices if n["popfile1"] and n["popfile1"] not in known]
    with ThreadPoolExecutor(8) as pool:
        # 사진을 모두 받아 두면 메모리가 모자랄 수 있어서 조금씩 나눠 받는다
        for start in range(0, len(new), CHUNK):
            with chunk_lock:  # 여러 명이 동시에 찾아도 같은 사진을 두 번 계산하지 않는다
                urls = [url for url in new[start:start + CHUNK] if url not in known]
                for url, photo in zip(urls, pool.map(download, urls)):
                    if photo is not None:  # 실패한 사진은 다음에 다시 받아 본다
                        known[url] = to_vector(photo)
            on_progress(min(start + CHUNK, len(new)), len(new))


def find_similar(image, notices, known, on_progress=lambda done, total: None, top=5):
    """비슷한 순서로 공고를 top건까지, 그리고 사진을 확인하지 못한 공고 수를 돌려준다."""
    query = to_vector(image)
    add_vectors(notices, known, on_progress)
    ready = [n for n in notices if n["popfile1"] in known]
    ready.sort(key=lambda n: float(query @ known[n["popfile1"]]), reverse=True)
    return ready[:top], len(notices) - len(ready)
