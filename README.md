<div align="center">

# 🐾 포근 - 유기동물 공고 점검 도우미

보호소 직원이 유기동물 공고를 **올리기 전에** 사진과 글에서 부족한 점을 찾아 주는 웹 앱입니다.<br>
찾기 쉬운 공고가 올라오게 돕고, 잃어버린 동물을 공고에서 찾는 화면도 함께 제공합니다.

[![앱 열기](https://img.shields.io/badge/앱_열기-0F6B57?style=for-the-badge&logo=streamlit&logoColor=white)](https://animalnoticechecker-baekjieun.streamlit.app/)

![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![YOLO11n](https://img.shields.io/badge/YOLO11n-17352E)
![DINOv2](https://img.shields.io/badge/DINOv2_base-17352E)
![Groq](https://img.shields.io/badge/Groq-17352E)
![카카오맵](https://img.shields.io/badge/카카오맵-FFE45C)

[주요 기능](#주요-기능) | [동작 방식](#동작-방식) | [실행 방법](#실행-방법) | [평가 결과](#평가-결과) | [한계](#한계) | [라이선스](#라이선스)

</div>

## 주요 기능

### 📝 공고 점검 (보호소 직원)

| 기능 | 하는 일 |
| --- | --- |
| **사진 보고 채우기** | 사진을 올리면 털색과 겉모습 특징을 읽어 칸에 채웁니다. 직원이 확인하고 고칠 수 있으며, 직원이 쓴 글은 덮어쓰지 않습니다. |
| **부족한 점 찾기** | 동물이 작거나 잘린 사진, 빠진 정보를 알려 주고 먼저 고칠 것을 3개까지 보여 줍니다. AI가 틀린 사진 점검 결과는 직원이 뺄 수 있습니다. |
| **동물 종류 읽기** | 개와 고양이가 아니면 `기타`를 고릅니다. 종류를 모르면 버튼을 눌러 사진에서 읽은 종류를 채울 수 있습니다. |
| **소개글과 사실 검사** | 입력한 사실로 소개글 초안을 쓰고, 입력하지 않은 내용이 있는지 검사합니다. 나이는 추정이라고 씁니다. |

### 🔍 공고 찾기 (동물을 찾는 사람)

| 기능 | 하는 일 |
| --- | --- |
| **조건으로 찾기** | 최근 14일 동안 구조된 개, 고양이, 기타 동물의 공고를 지역과 보호소로 찾습니다. |
| **사진으로 찾기** | 사진을 올리면 사진이 가까운 순서로 공고를 5건까지 보여 줍니다. 개와 고양이만 됩니다. |
| **지도로 보기** | 전국은 시·도 영역, 지역은 보호소 핀으로 지도에 보여 줍니다. |

## 동작 방식

노란색은 AI 모델을 쓰는 곳입니다.

**공고 점검**

```mermaid
flowchart LR
    P["사진"] --> Y["동물 찾기<br>YOLO"]
    Y --> C["사진 점검"]
    Y --> R["털색과 특징 읽기<br>Groq"]
    R --> T["직원이 확인한 글"]
    T --> G["글 점검<br>Groq"]
    C --> F["먼저 고칠 것<br>최대 3개"]
    G --> F
    F --> I["소개글과 사실 검사<br>Groq"]
    classDef default fill:#EAF1EE,stroke:#0F6B57,color:#17352E
    classDef ai fill:#FFE45C,stroke:#17352E,color:#17352E
    class Y,R,G,I ai
```

**공고 찾기**

```mermaid
flowchart LR
    N["구조동물 조회 API"] --> L["최근 14일 공고"]
    L --> M["조건과 지도로 찾기"]
    L --> V["비슷한 사진 찾기<br>YOLO, DINOv2"]
    Q["찾는 동물 사진"] --> V
    V --> K["가까운 공고<br>최대 5건"]
    classDef default fill:#EAF1EE,stroke:#0F6B57,color:#17352E
    classDef ai fill:#FFE45C,stroke:#17352E,color:#17352E
    class V ai
```

## 사용한 기술

| 역할 | 기술 |
| --- | --- |
| 화면 | Streamlit |
| 동물 찾기 | YOLO11n (Ultralytics) |
| 비슷한 사진 찾기 | DINOv2-base, 공고 사진 1,905쌍으로 추가 학습 |
| 글 점검, 소개글, 사실 검사 | Groq `openai/gpt-oss-120b` |
| 사진에서 털색, 특징, 동물 종류 읽기 | Groq `qwen/qwen3.8-27b` |
| 공고 | 국가동물보호정보시스템 구조동물 조회 API |
| 지도와 주소 검색 | 카카오맵 API |

## 폴더 구조

<details>
<summary>폴더 펼쳐 보기</summary>

```text
animal_notice_checker/
├─ main.py        앱 시작, 메뉴
├─ screens/       화면: 공고 점검, 공고 찾기
├─ assets/        앱 이름 그림
├─ check/         공고 점검: 사진·글 점검, 사진에서 털색 읽기, 소개글과 사실 검사
├─ find/          공고 찾기: 공고 받기, 비슷한 사진 찾기, 지도, 시·도 경계
├─ training/      모델 추가 학습: 사진 모으기, 자르기, 나누기, 학습
├─ evaluation/    평가: 정답 붙이기, 사진 점검, 털색, 동물 종류, 사실 검사, 시연용 공고
└─ tests/         테스트
```

`training/`과 `evaluation/`의 파이썬 파일은 프로젝트 폴더에서 `python -m evaluation.evaluate_color`처럼 실행합니다. 사진, 정답, 모델이 있는 `data/` 폴더는 GitHub에 올리지 않습니다.

</details>

## 실행 방법

Python 3.11에서 개발했습니다.

```bash
git clone https://github.com/ziieun978/animal_notice_checker.git
cd animal_notice_checker
pip install -r requirements.txt
streamlit run main.py
```

실행하기 전에 프로젝트 폴더에 `.env` 파일을 만들고 아래 값을 넣습니다. 이 파일은 GitHub에 올리지 않습니다.

| 이름 | 용도 |
| --- | --- |
| `ANIMAL_API_KEY`, `URL` | 구조동물 조회 API 키와 주소 |
| `KAKAO_REST_API_KEY` | 보호소 주소를 좌표로 바꾸기 |
| `KAKAO_JS_KEY` | 지도 보여 주기 |
| `GROQ_API_KEY` | 글 점검, 소개글, 사진 읽기 |

학습한 모델(약 330MB)은 처음 실행할 때 GitHub Release `v2.0`에서 자동으로 받습니다. 테스트는 `python -m pytest`로 실행합니다.

## 평가 결과

### 사진으로 찾기

학습에 쓰지 않은 지역의 공고 256쌍으로 평가했습니다.

| | CLIP, 추가 학습 전 | CLIP, 추가 학습 후 | DINOv2, 추가 학습 후 (지금 앱) |
| --- | :---: | :---: | :---: |
| 1등으로 찾음 | 70.3% | 92.6% (237쌍) | **97.7% (250쌍)** |
| 5등 안에 있음 | 84.4% | 98.8% (253쌍) | **100% (256쌍)** |

### 사진 점검

확인용 사진 50장으로 평가했습니다. 동물 한 마리를 찾은 사진은 40장입니다.

| 문제 | 결과 |
| --- | --- |
| 잘림 | 문제 사진 5장 중 4장을 찾았지만, 표시한 13장 중 4장만 맞음 |
| 어두움 | 5장을 모두 놓침 |
| 흐림 | 4장 중 1장을 찾음 |

### 사진에서 털색 읽기

확인용 사진 50장 중 비교할 수 있는 38장을 직원이 공고에 쓴 색과 비교했습니다.

| 모두 같음 | 일부만 같음 | 같은 색 없음 |
| :---: | :---: | :---: |
| 8장 (21%) | 19장 (50%) | 11장 (29%) |

갈색과 황갈색, 흰색과 크림색을 다르게 부른 경우가 있었습니다. 그래서 털색은 직원이 확인하고 고치는 초안으로만 씁니다. 평가한 뒤 사진 속 글자를 옮겨 쓰지 말라는 지시를 더했고, 다시 평가하지는 않았습니다.

### 동물 종류 읽기

기타 공고는 품종이 모두 `기타축종`으로만 적혀 있어서(최근 90일 461건), 사진에서 종류를 읽는 두 방법을 비교했습니다. 직접 정답을 붙인 기타 사진 27장에 개와 고양이 사진을 10장씩 섞었고, 기타 27장 중 22장 이상을 합격으로 미리 정했습니다.

| | 600가지를 배운 YOLO (`yolov8n-oiv7`) | Groq 이미지 모델 (지금 앱) |
| --- | :---: | :---: |
| 기타 | 9 / 27 | **25 / 27** |
| 기타를 개나 고양이로 봄 | 7장 | 0장 |
| 개 | 9 / 10 | 9 / 10 |
| 고양이 | 9 / 10 | 7 / 10 |

- 기타 사진 45장 중 18장은 사람이 보이거나 종류를 알아볼 수 없어서 뺐습니다.
- Groq 결과에서 개 1장과 고양이 2장은 동물만 잘라 낼 수 없어 보내지 않았고, 못 맞힌 것으로 셌습니다. 나머지 고양이 1장은 햄스터로 답했습니다.
- 토끼 8장, 앵무새 5장 말고는 종류마다 1~3장뿐입니다.

### 소개글 사실 검사

지어낸 동물 10마리로 사실만 쓴 글 10개와 거짓을 하나씩 넣은 글 10개를 만들어 한 번 평가했습니다. 글과 기준은 결과를 보기 전에 정했습니다.

| | 결과 | 기준 |
| --- | :---: | :---: |
| 거짓을 찾은 글 | **10개 중 10개** | 8개 이상 |
| 사실만 쓴 글을 잘못 표시 | 10개 중 1개 | 2개 이하 |

거짓을 넣은 글 3개에서는 거짓이 아닌 문장도 하나씩 표시했습니다.

## 한계

- 사진으로 찾기는 같은 공고의 사진 2장으로 평가했습니다. 주인이 찍은 사진에서는 정확도가 더 낮을 수 있습니다.
- 사진이 가깝다는 것이 같은 동물이라는 뜻은 아닙니다.
- AI가 채운 털색과 특징, 소개글은 틀릴 수 있어 직원이 확인해야 합니다. 소개글의 사실 검사는 20개 글로만 평가해서, 실제로는 거짓을 놓칠 수 있습니다.
- 개와 고양이가 아닌 동물의 사진은 크기, 잘림, 어두움, 흐림을 자동으로 점검하지 않습니다. 직원이 직접 확인합니다.
- 사진 읽기는 Groq 사용 한도 때문에 1분에 2장쯤 할 수 있습니다.
- 시·도 경계는 단순하게 줄인 그림이라 정확한 경계 확인에 쓸 수 없습니다.

## 개인정보

- 공고의 보호소 전화번호와 담당자 이름 항목은 화면에 보여 주지 않고 Groq에도 보내지 않습니다.
- 글에 적힌 전화번호는 숫자 모양으로 찾아 가립니다. 한글로 쓴 번호처럼 찾지 못하는 경우가 있습니다.

> [!WARNING]
> 공고에 적은 글은 점검과 소개글을 위해 Groq로 보냅니다. 사람 이름과 연락처는 쓰지 마세요.
>
> 공고를 점검하려고 올린 사진은 동물이 있는 네모 부분을 잘라 Groq로 보냅니다. `기타`의 `AI로 채우기` 버튼을 누르면 사진 전체를 보낼 수 있습니다. 그 안에 사람이나 글자가 함께 들어갈 수 있으니, 사람이나 연락처가 찍힌 사진은 올리지 마세요.

## 라이선스

- **코드:** 아직 정하지 않았습니다.
- **시·도 경계 데이터** (`find/sido.json`): [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.ko). 코드의 라이선스와 별도로 적용됩니다.

### 경계 데이터 출처

> 본 데이터는 통계청 통계지리정보서비스(SGIS, https://sgis.kostat.go.kr)에서 공공누리 제1유형으로 개방한 행정동 경계를 가공한 것이며(가공: vuski/admdongkor, https://github.com/vuski/admdongkor), CC BY 4.0으로 배포됩니다.

**이 프로젝트에서 바꾼 것:** 2026년 10월 1일 기준 시·도 경계를 JSON으로 바꾸고, 점을 약 500m 간격으로 줄이고, 작은 섬을 빼고, 이름표 위치를 더했습니다.

### 저작권 배경

<details>
<summary>경계 데이터를 다시 쓸 때 지킬 것</summary>

- 원자료인 SGIS 행정동 경계는 [공공누리 제1유형(출처표시)](https://www.kogl.or.kr/info/licenseType1.do)입니다. 출처를 표시하면 상업적 이용, 변형, 재배포가 가능합니다.
- 출처 표시 의무는 가공한 뒤에도 이어집니다. `find/sido.json`을 다시 쓰거나 배포할 때도 SGIS와 `vuski/admdongkor` 표기를 남겨야 합니다.
- 경계 데이터는 "있는 그대로" 제공되며 정확성과 완전성을 보증하지 않습니다.

</details>

### 그 밖에 사용한 것

<details>
<summary>API, 모델, 라이브러리, 글꼴의 조건</summary>

| 대상 | 조건 |
| --- | --- |
| [구조동물 조회 API](https://www.data.go.kr/data/15098931/openapi.do) (농림축산검역본부) | 이용허락범위 제한 없음 |
| [Ultralytics YOLO](https://github.com/ultralytics/ultralytics) | AGPL-3.0 |
| [DINOv2](https://github.com/facebookresearch/dinov2) (`dinov2-base`) | Apache-2.0 |
| [OpenAI CLIP](https://github.com/openai/CLIP) (비교용) | MIT |
| [Transformers](https://github.com/huggingface/transformers), [Streamlit](https://github.com/streamlit/streamlit), [Groq Python](https://github.com/groq/groq-python) | Apache-2.0 |
| [IBM Plex](https://github.com/IBM/plex), [Do Hyeon](https://github.com/google/fonts/tree/main/ofl/dohyeon) 글꼴 | OFL-1.1 |
| 카카오맵 API | 카카오 이용 약관을 따름 |

</details>
