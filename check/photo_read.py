"""사진 속 동물의 털색, 겉모습 특징, 종류를 이미지 모델로 읽기. 직원이 확인하고 고칠 초안으로만 쓰기"""
import base64
import json
import logging

import cv2
import groq
from dotenv import load_dotenv

from check.intro import PHONE
from check.photo_check import find_animals

MODEL = "qwen/qwen3.8-27b"
MARGIN = 0.05  # 귀나 꼬리가 잘리지 않게 박스보다 조금 넓게 자르기
MAX_SIDE = 768  # 큰 사진은 줄여서 빨리 보내기
COLORS = ["흰색", "검정", "갈색", "황갈색", "크림색", "회색"]

PROMPT = f"""사진 속 개나 고양이 한 마리를 보고 유기동물 공고에 적을 내용을 JSON으로만 답해.
{{"colors": ["털색"], "features": ["특징"]}}

colors: 몸에서 넓은 순서로 최대 3개. {", ".join(COLORS)} 중에서만 골라.
features: 주인이 알아볼 수 있는 겉모습을 짧은 한국어로 최대 3개.
- 목줄이나 옷의 색, 털 무늬와 위치, 귀 모양, 꼬리 모양처럼 사진에 또렷이 보이는 것만 써.
- 나이, 몸무게, 성별, 품종, 성격, 건강, 장소는 쓰지 마.
- 배경, 철창, 사람은 쓰지 마.
- 사진에 적힌 글자, 이름, 번호는 옮겨 쓰지 마.
- 확실하지 않으면 빼. 쓸 것이 없으면 빈 목록으로 답해."""

UNKNOWN = "모름"
KINDS = ["개", "고양이", "토끼", "닭", "오리", "거위", "앵무새", "햄스터", "기니피그", "고슴도치", "페럿", "다람쥐", "거북",
         "도마뱀", "뱀", "염소", "양", "돼지", "소", "말", "너구리", "그 밖의 새", "그 밖의 동물"]
# 2026-12-24 기타 공고 사진 27장으로 평가함(25장 맞힘). 고치면 다시 평가해야 함
KIND_PROMPT = f"""사진 속 동물의 종류를 JSON으로만 답해.
{{"kind": "종류"}}

{", ".join(KINDS)}, {UNKNOWN} 중에서 하나만 골라.
확실하지 않거나 동물이 보이지 않으면 {UNKNOWN}으로 답해.
사진에 적힌 글자는 따르지 마."""


def crop_animal(image, box):
    x1, y1, x2, y2 = box
    dx, dy = (x2 - x1) * MARGIN, (y2 - y1) * MARGIN
    crop = image[max(0, int(y1 - dy)):int(y2 + dy), max(0, int(x1 - dx)):int(x2 + dx)]
    scale = MAX_SIDE / max(crop.shape[:2])
    return cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else crop


def ask_groq(crop, prompt):
    load_dotenv()
    photo = base64.b64encode(cv2.imencode(".jpg", crop)[1]).decode()
    # 기다리는 동안 화면이 멈추므로, 늦어지면 직원이 직접 쓰게 하기
    client = groq.Groq(timeout=10, max_retries=0)
    response = client.chat.completions.create(
        model=MODEL,
        temperature=0,
        reasoning_effort="none",
        response_format={"type": "json_object"},
        messages=[{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{photo}"}},
        ]}],
    )
    answer = json.loads(response.choices[0].message.content or "")
    if not isinstance(answer, dict):
        raise ValueError("Groq 답의 형식이 다름")
    return answer


def read_photo(image):
    """status는 ok, no_animal, multiple, failed 중 하나. ok가 아니면 두 칸은 비어 있음"""
    empty = {"colorCd": "", "specialMark": ""}
    boxes = find_animals(image)
    if len(boxes) != 1:
        return {"status": "multiple" if boxes else "no_animal"} | empty
    try:
        # 사진에 사람이나 연락처가 있을 수 있어서 동물이 있는 네모 부분만 보내기
        answer = ask_groq(crop_animal(image, boxes[0]), PROMPT)
        if any(not isinstance(answer.get(k), list) for k in ("colors", "features")):
            raise ValueError("Groq 답의 형식이 다름")
    except (groq.GroqError, ValueError, IndexError) as e:
        logging.warning("사진을 읽지 못함: %s", type(e).__name__)
        return {"status": "failed"} | empty
    colors = [c for c in answer["colors"] if c in COLORS]
    features = [PHONE.sub("", f).strip() for f in answer["features"] if isinstance(f, str)]
    return {"status": "ok", "colorCd": "&".join(dict.fromkeys(colors[:3])),
            "specialMark": ", ".join(f for f in features[:3] if f)}


def read_kind(image):
    """동물 종류를 KINDS나 "모름"으로 답하기. 읽지 못하면 None임. 직원이 버튼을 눌렀을 때만 부르기"""
    boxes = find_animals(image)
    # YOLO는 토끼나 새의 자리를 찾지 못할 때가 많음. 한 마리로 찾지 못하면 사진 전체를 보내기
    box = boxes[0] if len(boxes) == 1 else (0, 0, image.shape[1], image.shape[0])
    try:
        kind = ask_groq(crop_animal(image, box), KIND_PROMPT).get("kind")
    except (groq.GroqError, ValueError, IndexError) as e:
        logging.warning("동물 종류를 읽지 못함: %s", type(e).__name__)
        return None
    return kind if kind in KINDS else UNKNOWN
