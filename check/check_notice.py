"""사진 점검과 글 점검 결과를 합쳐 직원에게 보여 줄 내용을 정한다."""
from check.photo_check import check_photo
from check.text_check import check_text

UNCHECKED_PHOTO = {
    "no_animal": "사진: 동물을 찾지 못해 직접 확인 필요",
    "multiple": "사진: 동물이 여러 마리라 직접 확인 필요",
    "open_failed": "사진: 사진 확인 불가",
}


def summarize(photo, text):
    main, extra = [], []
    if photo["reason"] == "no_animal":
        main.append({"label": "사진에서 동물을 찾지 못함",
                     "advice": "동물이 잘 보이는지 확인하고 다시 찍어 주세요"})
    for p in photo["problems"]:
        # 어두움과 흐림은 보조 점검이라 글에서 빠진 정보보다 뒤에 둔다
        target = main if p["code"] in ("small", "cropped") else extra
        target.append({"label": p["label"], "advice": p["advice"]})

    # text["missing"]은 원래 주인용, 새 가족용 순서로 들어 있다
    questions = [{"label": m["label"], "advice": m["question"]} for m in text["missing"]]
    problems = main + questions + extra

    unchecked = []
    if photo["status"] == "unchecked":
        unchecked.append(UNCHECKED_PHOTO[photo["reason"]])
    if text["status"] == "unchecked":
        unchecked.append("글: 특징 글을 확인하지 못함")

    if unchecked:
        message = f"확인하지 못한 항목 {len(unchecked)}개"
    elif problems:
        message = f"부족한 점 {len(problems)}개"
    else:
        message = "이 서비스가 본 범위에서 부족한 점 없음"
    return {"message": message, "first": problems[:3], "problems": problems,
            "unchecked": unchecked}


def check_notice(image, notice):
    photo = check_photo(image)
    return summarize(photo, check_text(notice)) | {"boxes": photo["boxes"]}
