import pytest

from find import preload
from find.notices import NoticeError


class Stop(Exception):
    pass


@pytest.fixture
def store(monkeypatch):
    data = {"notices": [], "time": 0.0, "failed": 0.0}
    monkeypatch.setattr(preload, "data", data)
    return data


def fail():
    raise NoticeError("실패")


def test_failure_is_not_repeated_right_away(store, monkeypatch):
    calls = []
    monkeypatch.setattr(preload, "fetch_notices", lambda: calls.append(1) or fail())
    for _ in range(3):
        with pytest.raises(NoticeError):
            preload.load_notices()
    assert len(calls) == 1


def test_old_list_is_kept_when_refresh_fails(store, monkeypatch):
    store.update(notices=["전에 받은 공고"], time=1.0)
    monkeypatch.setattr(preload, "fetch_notices", fail)
    assert preload.load_notices() == ["전에 받은 공고"]


@pytest.mark.parametrize("error, wait", [(NoticeError("실패"), preload.RETRY), (RuntimeError("예상 못 한 오류"), preload.REFRESH)])
def test_thread_continues_after_error(store, monkeypatch, error, wait):
    waits = []

    def fetch():
        raise error

    def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 2:
            raise Stop
    monkeypatch.setattr(preload, "fetch_notices", fetch)
    monkeypatch.setattr(preload.time, "sleep", sleep)
    with pytest.raises(Stop):
        preload.run()
    assert waits == [wait, wait]


def test_only_dog_and_cat_photos_are_prepared(store, monkeypatch):
    from find import similar
    prepared = []
    monkeypatch.setattr(preload, "fetch_notices", lambda: [{"upKindNm": k} for k in ("개", "기타", "고양이")])
    monkeypatch.setattr(similar, "download_model", lambda: None)
    monkeypatch.setattr(similar, "add_vectors", lambda rows, known: prepared.extend(r["upKindNm"] for r in rows))

    def stop(seconds):
        raise Stop
    monkeypatch.setattr(preload.time, "sleep", stop)
    with pytest.raises(Stop):
        preload.run()
    assert prepared == ["개", "고양이"]
