import torch

import similar


def test_most_similar_first_and_failed_photo_is_counted(monkeypatch):
    # 사진 대신 벡터를 그대로 넘겨 순서만 확인한다
    photos = {"a": torch.tensor([0.0, 1.0]), "b": torch.tensor([1.0, 0.0]), "실패": None}
    calls = []
    monkeypatch.setattr(similar, "to_vector", lambda image: image)
    monkeypatch.setattr(similar, "download", lambda url: calls.append(url) or photos[url])
    notices = [{"popfile1": url} for url in ("a", "b", "실패", None)]
    known = {}

    found, failed = similar.find_similar(torch.tensor([0.9, 0.1]), notices, known)
    assert [n["popfile1"] for n in found] == ["b", "a"]
    assert failed == 2

    # 두 번째에는 전에 실패한 사진만 다시 받는다
    calls.clear()
    similar.find_similar(torch.tensor([0.9, 0.1]), notices, known)
    assert calls == ["실패"]
