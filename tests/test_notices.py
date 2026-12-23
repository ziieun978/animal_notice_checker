import pytest
import requests

from find import notices


class FakeResponse:
    def __init__(self, items, total, code="00", status=200):
        self.status_code = status
        self.text = f'{{"resultCode":"{code}"}}'
        self.body = {"items": {"item": items} if items else "", "totalCount": total}

    def json(self):
        return {"response": {"body": self.body}}


def row(number, kind="개"):
    return {"desertionNo": number, "upKindNm": kind, "careTel": "비밀", "careOwnerNm": "비밀"}


@pytest.fixture(autouse=True)
def fake_env(monkeypatch):
    monkeypatch.setattr(notices, "load_dotenv", lambda: None)
    monkeypatch.setenv("ANIMAL_API_KEY", "fake-key")
    monkeypatch.setenv("URL", "http://fake")


def use_pages(monkeypatch, pages):
    monkeypatch.setattr(notices.requests, "get", lambda url, params, timeout: pages[params["pageNo"]])


def test_all_pages_joined_and_filtered(monkeypatch):
    use_pages(monkeypatch, {1: FakeResponse([row("1"), row("2", "고양이")], 4),
                            2: FakeResponse([row("2", "고양이"), row("3", "기타축종")], 4)})
    result = notices.fetch_notices()
    assert [n["desertionNo"] for n in result] == ["1", "2"]
    assert "careTel" not in result[0] and "careOwnerNm" not in result[0]


def test_no_notices(monkeypatch):
    use_pages(monkeypatch, {1: FakeResponse([], 0)})
    assert notices.fetch_notices() == []


def test_api_error(monkeypatch):
    use_pages(monkeypatch, {1: FakeResponse([], 0, code="22")})
    with pytest.raises(notices.NoticeError, match="22"):
        notices.fetch_notices()


def test_error_hides_key(monkeypatch):
    def fail(url, params, timeout):
        raise requests.ConnectionError("http://fake?serviceKey=fake-key")
    monkeypatch.setattr(notices.requests, "get", fail)
    with pytest.raises(notices.NoticeError) as e:
        notices.fetch_notices()
    assert "fake-key" not in str(e.value)


@pytest.mark.parametrize("text, expected", [
    ("경상남도 함안군 가야읍 함안대로 755 ", "경상남도 함안군 가야읍 함안대로 755"),
    ("충청남도 논산시 계백로665번길 100 (등화동) 논산시 동물보호센터", "충청남도 논산시 계백로665번길 100"),
    ("대구광역시 수성구 수성동2가 명덕로 421 (수성동2가)", "대구광역시 수성구 수성동2가 명덕로 421"),
    ("충청남도 천안시 충절로 577  문의전화 : 입양(010-0000-0000)", "충청남도 천안시 충절로 577"),
    ("번지 없는 곳 010-0000-0000", "번지 없는 곳"),
    (None, ""),
])
def test_clean_address(text, expected):
    assert notices.clean_address(text) == expected


def test_phone_removed_from_text(monkeypatch):
    use_pages(monkeypatch, {1: FakeResponse([row("1") | {"specialMark": "순함 010-0000-0000", "happenPlace": "역 앞"}], 1)})
    result = notices.fetch_notices()[0]
    assert result["specialMark"].strip() == "순함" and result["happenPlace"] == "역 앞"


@pytest.mark.parametrize("phone", ["02)000-0000", "1577-0000", "010)0000-0000", "+82-10-0000-0000"])
def test_other_phone_formats_removed(monkeypatch, phone):
    use_pages(monkeypatch, {1: FakeResponse([row("1") | {"specialMark": f"순함 {phone}"}], 1)})
    assert notices.fetch_notices()[0]["specialMark"].strip() == "순함"


def test_phone_removed_from_shelter_name(monkeypatch):
    use_pages(monkeypatch, {1: FakeResponse([row("1") | {"careNm": "보호소 010-0000-0000", "colorCd": "흰색 1577-0000"}], 1)})
    result = notices.fetch_notices()[0]
    assert result["careNm"].strip() == "보호소" and result["colorCd"].strip() == "흰색"
