import json
from types import SimpleNamespace

import groq
import pytest

from check import text_check
from check.text_check import check_text

FULL = {
    "colorCd": "흰색", "happenPlace": "가상동 1-1", "happenDt": "20261214",
    "weight": "8(Kg)", "age": "2023(년생)",
    "specialMark": "빨간 목줄, 온순함, 눈곱 있음",
}


class FakeGroq:
    """진짜 Groq 대신 정해 둔 답을 주고, 보낸 내용을 기록하기"""

    def __init__(self):
        self.content = json.dumps({"personality": True, "health": True, "feature": True})
        self.error = None
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **request):
        self.requests.append(request)
        if self.error:
            raise self.error
        message = SimpleNamespace(content=self.content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    def answer(self, personality, health, feature):
        self.content = json.dumps(
            {"personality": personality, "health": health, "feature": feature})


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    fake = FakeGroq()
    # 테스트가 .env의 진짜 키를 읽지 않게 막기
    monkeypatch.setattr(text_check, "load_dotenv", lambda: None)
    monkeypatch.setattr(groq, "Groq", lambda **kwargs: fake)
    return fake


def codes(notice):
    return [item["code"] for item in check_text(notice)["missing"]]


def test_full_notice_has_nothing_missing():
    assert check_text(FULL) == {"status": "ok", "missing": []}


@pytest.mark.parametrize("value", [
    None, "", "  ", "-", ".", "미상", "없음", "특이사항 없음", "특이사항없음", " 특이 사항 없음. "])
def test_blank_values(value):
    assert text_check.is_blank(value)
    assert codes({**FULL, "colorCd": value}) == ["color"]


@pytest.mark.parametrize("value", ["착용품 없음", "이상 없음", "흰색", "교동", "1y"])
def test_real_values_are_not_blank(value):
    assert not text_check.is_blank(value)


@pytest.mark.parametrize("field, code", [
    ("colorCd", "color"), ("happenPlace", "place"), ("weight", "weight"), ("age", "age")])
def test_absent_field(field, code):
    notice = {k: v for k, v in FULL.items() if k != field}
    assert codes(notice) == [code]


@pytest.mark.parametrize("field, value, blank", [
    ("weight", "(Kg)", True), ("weight", " ( kg )", True), ("weight", "미상(Kg)", True),
    ("weight", "0.3(Kg)", False), ("weight", 8, False),
    ("age", "(년생)", True), ("age", "미상(년생)", True),
    ("age", "2026(60일미만)(년생)", False)])
def test_weight_and_age_units(field, value, blank):
    assert codes({**FULL, field: value}) == ([field] if blank else [])


@pytest.mark.parametrize("answer, expected", [
    ((False, True, True), ["personality"]),
    ((True, False, True), ["health"]),
    ((True, True, False), ["feature"])])
def test_groq_decisions(fake, answer, expected):
    fake.answer(*answer)
    assert codes(FULL) == expected


@pytest.mark.parametrize("field, value", [("healthChk", "사상충"), ("vaccinationChk", "종합백신")])
def test_health_is_not_missing_when_checkup_exists(fake, field, value):
    fake.answer(True, False, True)
    assert codes({**FULL, field: value}) == []
    assert codes({**FULL, field: "-"}) == ["health"]


def test_blank_texts_do_not_call_groq_and_order_is_fixed(fake):
    result = check_text({"specialMark": "특이사항 없음", "sfeSoci": None, "sfeHealth": "."})
    assert fake.requests == []
    assert result["status"] == "ok"
    assert [(i["code"], i["group"]) for i in result["missing"]] == [
        ("color", "owner"), ("feature", "owner"), ("place", "owner"), ("date", "owner"),
        ("personality", "family"), ("health", "family"), ("weight", "family"), ("age", "family")]
    assert all(set(i) == {"code", "label", "group", "question"} for i in result["missing"])
    assert result["missing"][4]["label"] == "성격 정보 없음"
    assert result["missing"][5]["question"] == "진료 기록을 확인해 주세요"


def test_groq_error_keeps_only_code_items(fake, caplog):
    fake.error = groq.GroqError("비밀키 gsk_fake")
    result = check_text({**FULL, "colorCd": "-", "weight": "(Kg)"})
    assert result["status"] == "unchecked"
    assert [i["code"] for i in result["missing"]] == ["color", "weight"]
    assert "GroqError" in caplog.text
    assert "gsk_fake" not in caplog.text


def test_missing_key(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(text_check, "load_dotenv", lambda: None)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert check_text(FULL) == {"status": "unchecked", "missing": []}


@pytest.mark.parametrize("content", [
    None, "", "JSON 아님", "[]", "{}",
    '{"personality": true, "health": true}',
    '{"personality": "true", "health": true, "feature": true}'])
def test_invalid_response(fake, content):
    fake.content = content
    assert check_text(FULL) == {"status": "unchecked", "missing": []}


def test_empty_choices(fake, monkeypatch):
    monkeypatch.setattr(fake.chat.completions, "create", lambda **k: SimpleNamespace(choices=[]))
    assert check_text(FULL)["status"] == "unchecked"


def test_request_has_only_masked_free_texts(fake):
    check_text({
        **FULL, "specialMark": "온순함 문의 010-1234-5678", "sfeSoci": "(02)123-4567 연락",
        "sfeHealth": "양호", "careNm": "가상보호소", "careTel": "031-111-2222",
        "careOwnerNm": "가상대표", "careAddr": "가상시 보호로", "orgNm": "가상시청"})
    request = fake.requests[0]
    assert json.loads(request["messages"][1]["content"]) == {
        "specialMark": "온순함 문의 [전화번호]", "sfeSoci": "[전화번호] 연락", "sfeHealth": "양호"}
    sent = json.dumps(request, ensure_ascii=False)
    for secret in ["가상보호소", "031-111-2222", "가상대표", "보호로", "가상시청", "1234", "4567", "가상동"]:
        assert secret not in sent
    assert request["model"] == "openai/gpt-oss-120b"
    assert request["temperature"] == 0
    assert request["response_format"]["json_schema"]["strict"] is True


@pytest.mark.parametrize("phone", [
    "01012345678", "010 1234 5678", "010.1234.5678", "+82-10-1234-5678", "0504-1234-5678", "1588-1234"])
def test_phone_mask(phone):
    assert text_check.PHONE.sub("X", f"문의 {phone}로") == "문의 X로"


@pytest.mark.parametrize("text", ["2026-12-14 구조", "체중 3.5kg", "2023년생 4마리"])
def test_phone_mask_keeps_other_numbers(text):
    assert text_check.PHONE.sub("X", text) == text


def test_other_animal_without_kind_is_missing():
    def codes(kind):
        return [m["code"] for m in check_text({"upKindNm": kind})["missing"]]
    assert codes("")[0] == "kind" and codes("미상")[0] == "kind"
    assert "kind" not in codes("토끼") and "kind" not in codes(None)
