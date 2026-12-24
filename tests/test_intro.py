import json
from types import SimpleNamespace

import groq
import pytest

from check import intro

HEALTH_LABEL = "검사한 질병 항목(걸린 병이 아님, 결과는 모름)"
FULL = {
    "upKindNm": "개", "colorCd": "흰색", "happenPlace": "가상시 예시로 1", "happenDt": "20261214",
    "weight": "3.50(Kg)", "age": "2024(년생)", "sexCd": "M", "neuterYn": "Y",
    "specialMark": "빨간 목줄, 사람을 좋아함", "sfeSoci": "온순함", "sfeHealth": "양호",
    "healthChk": "사상충,파보", "vaccinationChk": "광견병,종합백신",
    "careNm": "가상보호소", "careTel": "010-1111-2222", "careOwnerNm": "홍길동", "kindNm": "믹스견",
}


@pytest.fixture
def fake_groq(monkeypatch):
    """진짜 Groq 대신 정해 둔 답을 주고, 보낸 요청을 sent에 모으기"""
    fake = SimpleNamespace(answer="", error=None, sent=[])

    def create(**request):
        fake.sent.append(request)
        if fake.error:
            raise fake.error
        message = SimpleNamespace(content=fake.answer)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(intro, "load_dotenv", lambda: None)
    monkeypatch.setattr(intro.groq, "Groq", lambda **options: client)
    return fake


def test_facts_use_only_allowed_fields():
    assert intro.build_facts(FULL) == {
        "동물 종류": "개", "털색": "흰색", "성별": "수컷", "나이": "2024년생", "몸무게": "3.5kg",
        "중성화 수술": "했음", "발견 날짜": "2026년 12월 14일", "발견 장소": "가상시 예시로 1",
        "특징": "빨간 목줄, 사람을 좋아함", "사회성": "온순함", "건강 상태": "양호",
        HEALTH_LABEL: "사상충, 파보", "예방접종한 항목": "광견병, 종합백신",
    }


@pytest.mark.parametrize("blank", [None, "", "  ", "-", ".", "미상", "없음", "특이사항 없음", " 특이사항 없음. "])
def test_blank_values_are_dropped(blank):
    assert intro.build_facts({field: blank for field in intro.LABELS}) == {}


def test_bare_unit_is_dropped():
    assert intro.build_facts({"weight": "(Kg)", "age": "(년생)"}) == {}


def test_codes_become_korean_and_unknown_codes_are_dropped():
    assert intro.build_facts({"sexCd": "F", "neuterYn": "N"}) == {"성별": "암컷", "중성화 수술": "하지 않음"}
    assert intro.build_facts({"sexCd": "Q", "neuterYn": "U"}) == {}


def test_young_age_and_other_color_are_readable():
    facts = intro.build_facts({"age": "2026(60일미만)(년생)", "colorCd": "기타(고등어)"})
    assert facts == {"나이": "2026년생(60일 미만)", "털색": "고등어"}


@pytest.mark.parametrize("phone", [
    "010-1234-5678", "01012345678", "010 1234 5678", "02)123-4567", "(031) 123-4567",
    "0507-1234-5678", "+82-10-1234-5678", "1577-1234", "123-4567",
    "010/1234/5678", "010_1234_5678", "010 · 1234 · 5678", "02/123/4567", "031/123/4567",
])
def test_phone_numbers_are_removed(phone):
    assert intro.build_facts({"specialMark": f"순함 {phone}"}) == {"특징": "순함"}


@pytest.mark.parametrize("value", ["서구2-999", "26-9922호", "접종 완료(2026/12/15)", "2026-12-15 접종", "강변로 629-3", "02/15/2026", "2026/12/15"])
def test_other_numbers_are_kept(value):
    assert intro.build_facts({"specialMark": value}) == {"특징": value}


def test_write_intro_success(fake_groq):
    fake_groq.answer = " 하얀 강아지예요. "
    assert intro.write_intro(FULL) == {"status": "ok", "text": "하얀 강아지예요."}
    assert fake_groq.sent[0]["model"] == intro.MODEL


def test_requests_have_no_contact_data(fake_groq):
    notice = {**FULL, "specialMark": "순함, 문의 010-3333-4444"}
    fake_groq.answer = '{"unsupported": []}'
    intro.write_intro(notice)
    intro.check_facts(notice, "순해요. 문의는 010-5555-6666")
    assert len(fake_groq.sent) == 2
    sent = json.dumps(fake_groq.sent, ensure_ascii=False)
    for secret in ("가상보호소", "홍길동", "믹스견", "1111", "3333", "4444", "5555", "6666"):
        assert secret not in sent
    assert HEALTH_LABEL in sent


def test_write_intro_falls_back_on_error(fake_groq):
    fake_groq.error = groq.GroqError("실패")
    result = intro.write_intro(FULL)
    assert result["status"] == "fallback"
    for word in ("흰색", "수컷", "3.5kg", "빨간 목줄", "결과는 보호소에 확인"):
        assert word in result["text"]
    assert "홍길동" not in result["text"]


def test_write_intro_falls_back_on_empty_answer(fake_groq):
    fake_groq.answer = None
    assert intro.write_intro({"upKindNm": "고양이"}) == {
        "status": "fallback",
        "text": "보호소에서 지내고 있는 고양이를 소개해요. 따뜻한 가족을 기다리고 있어요.",
    }


def test_write_intro_without_facts_does_not_call_groq(fake_groq):
    result = intro.write_intro({"specialMark": "."})
    assert result["status"] == "fallback"
    assert "동물을 소개해요" in result["text"]
    assert fake_groq.sent == []


def test_check_facts_finds_unsupported(fake_groq):
    fake_groq.answer = '{"unsupported": ["산책을 좋아해요"]}'
    result = intro.check_facts(FULL, "흰색 개예요. 산책을 좋아해요.")
    assert result == {"status": "ok", "unsupported": ["산책을 좋아해요"]}
    request = fake_groq.sent[0]
    assert request["temperature"] == 0
    assert request["response_format"]["json_schema"]["strict"] is True


def test_check_facts_clean(fake_groq):
    fake_groq.answer = '{"unsupported": []}'
    assert intro.check_facts(FULL, "흰색 개예요.") == {"status": "ok", "unsupported": []}


@pytest.mark.parametrize("bad", ["산책을 매우 좋아함", "", 3])
def test_check_facts_dropped_item_is_not_reported_clean(fake_groq, bad):
    fake_groq.answer = json.dumps({"unsupported": ["건강해요", bad]})
    result = intro.check_facts(FULL, "건강해요. 산책을 좋아해요.")
    assert result == {"status": "unchecked", "unsupported": ["건강해요"]}


def test_check_facts_groq_failure(fake_groq):
    fake_groq.error = groq.GroqError("실패")
    assert intro.check_facts(FULL, "흰색 개예요.") == {"status": "unchecked", "unsupported": []}


@pytest.mark.parametrize("answer", [None, "JSON 아님", "[]", "{}", '{"unsupported": "건강해요"}'])
def test_check_facts_bad_answer(fake_groq, answer):
    fake_groq.answer = answer
    assert intro.check_facts(FULL, "건강해요.") == {"status": "unchecked", "unsupported": []}


@pytest.mark.parametrize("text", [None, "", "  \n"])
def test_check_facts_empty_text(fake_groq, text):
    assert intro.check_facts(FULL, text) == {"status": "ok", "unsupported": []}
    assert fake_groq.sent == []


def test_fallback_names_other_animal():
    assert "동물(토끼)을 소개해요" in intro.fallback_text(intro.build_facts({"upKindNm": "토끼"}))
    assert "동물을 소개해요" in intro.fallback_text(intro.build_facts({"upKindNm": ""}))
