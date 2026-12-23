import pytest

from find import location


class FakeResponse:
    def __init__(self, documents, status=200):
        self.status_code = status
        self.documents = documents

    def json(self):
        return {"documents": self.documents}


@pytest.fixture(autouse=True)
def fake_env(monkeypatch):
    monkeypatch.setattr(location, "load_dotenv", lambda: None)
    monkeypatch.setenv("KAKAO_REST_API_KEY", "fake-key")
    monkeypatch.setattr(location.time, "sleep", lambda seconds: None)


def answer(monkeypatch, response):
    monkeypatch.setattr(location.requests, "get", lambda url, params, headers, timeout: response)


def test_exact_address(monkeypatch):
    answer(monkeypatch, FakeResponse([{"address_type": "ROAD_ADDR", "x": "127.1", "y": "36.5"}]))
    assert location.find_locations(["주소"]) == {"주소": (36.5, 127.1)}


@pytest.mark.parametrize("documents", [[], [{"address_type": "REGION", "x": "127.1", "y": "36.5"}]])
def test_not_exact_is_none(monkeypatch, documents):
    answer(monkeypatch, FakeResponse(documents))
    assert location.find_locations(["주소"]) == {"주소": None}


def test_api_error_is_not_missing_address(monkeypatch):
    answer(monkeypatch, FakeResponse([], status=401))
    with pytest.raises(location.LocationError, match="401"):
        location.find_locations(["주소"])


def test_no_key(monkeypatch):
    monkeypatch.delenv("KAKAO_REST_API_KEY")
    with pytest.raises(location.LocationError, match="KAKAO_REST_API_KEY"):
        location.find_locations(["주소"])


def test_empty_address_does_not_stop_others(monkeypatch):
    answer(monkeypatch, FakeResponse([], status=400))
    assert location.find_locations([""]) == {"": None}


def test_one_failure_is_asked_again(monkeypatch):
    good = FakeResponse([{"address_type": "ROAD_ADDR", "x": "127.1", "y": "36.5"}])
    responses = [FakeResponse([], status=500), good]
    monkeypatch.setattr(location.requests, "get", lambda url, params, headers, timeout: responses.pop(0))
    assert location.find_locations(["주소"]) == {"주소": (36.5, 127.1)}
