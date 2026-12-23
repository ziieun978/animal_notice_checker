from find import kakao_map


def test_every_region_has_label_and_closed_border():
    assert len(kakao_map.SIDO) == 16  # 2026년 7월에 전남과 광주가 하나로 합쳐졌다
    for region in kakao_map.SIDO.values():
        lat, lon = region["label"]
        assert 33 < lat < 39 and 124 < lon < 132
        assert all(ring[0] == ring[-1] for path in region["paths"] for ring in path)


def test_draws_only_regions_with_notices(monkeypatch):
    drawn = []
    monkeypatch.setattr(kakao_map, "draw", lambda key, view, **options: drawn.extend(options["regions"]))
    kakao_map.show_regions("key", {"부산광역시": 3, "없는 지역": 1}, "view", None)
    assert [(r["short"], r["count"]) for r in drawn] == [("부산", 3)]
