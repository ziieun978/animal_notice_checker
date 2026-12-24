# CLAUDE.md

유기동물 공고 점검 도우미. 보호소 직원이 공고를 점검하고(`screens/app.py`), 잃어버린 동물을 공고에서 찾는(`screens/find_page.py`) Streamlit 앱이다. 전역 지침서의 규칙에 더해 아래를 지킨다.

## 실행

```powershell
conda activate animal-notice
streamlit run main.py    # 앱 실행
python -m pytest         # 테스트
```

`base` 환경에는 `ultralytics`가 없어서 사진 점검이 되지 않는다.

## 바꾸지 않는 것

- `check/photo_check.py`의 기준값: 확인용 50장 평가가 끝났다.
- `check/photo_read.py`의 `KINDS`와 `KIND_PROMPT`: 기타 사진 27장 평가가 끝났다.
- `check/intro.py`의 `CHECK_PROMPT`와 `evaluation/facts_cases.json`: 사실 검사 평가가 끝났다.

결과를 보고 고치면 공정한 평가가 아니다. 꼭 바꿔야 하면 새 자료로 다시 평가한다.

## 데이터와 개인정보

- `data/`와 `.env`는 GitHub에 올리지 않는다. 이 저장소는 공개되어 있다.
- 보호소 전화번호와 담당자 이름은 화면에 보여 주지 않고 Groq에도 보내지 않는다.
- `data/other/labels.csv`에서 `빼기`로 표시한 사진은 사람이나 연락처가 보일 수 있어서 Groq에 보내지 않는다.

## 모델과 배포

- 학습한 DINOv2 모델은 GitHub Release `v2.0`에 있다 (`v1.0`은 전에 쓰던 CLIP). 모델을 새로 올리면 `find/similar.py`의 `MODEL_URL`과 `MODEL_SHA256`도 바꾼다.
- 사진으로 찾기는 개와 고양이만 된다. DINOv2를 다른 동물로는 학습하거나 평가하지 않았다.
- `main`에 합치면 배포한 앱(Streamlit Community Cloud)도 바뀐다. 발표 당일(2026-12-29)에는 합치지 않는다.
