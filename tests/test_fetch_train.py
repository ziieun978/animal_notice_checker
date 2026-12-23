from training.fetch_train import pick


def row(number, kind="개", place="역 앞", photos=("a", "b")):
    return {"desertionNo": number, "upKindNm": kind, "careRegNo": "1", "happenPlace": place,
            "happenDt": "20261201", "popfile1": photos[0], "popfile2": photos[1], "careTel": "비밀"}


def test_used_groups_and_siblings_are_left_out():
    rows = [row("1", place="평가에 쓴 곳 "), row("2"), row("3"), row("4", place="공원")]
    result = pick(rows, {("1", "평가에 쓴 곳", "20261201")})
    ids = {n["id"] for n in result}
    assert len(ids) == 2 and "1" not in ids and "4" in ids
    assert set(result[0]) == {"id", "kind", "photos"}


def test_unusable_notices_are_left_out():
    rows = [row("1", kind="기타축종"), row("2", photos=("a", "a")), row("3", photos=("a", None))]
    assert pick(rows, set()) == []


def test_limit_and_same_result():
    rows = [row(str(n), place=str(n)) for n in range(20)]
    assert len(pick(rows, set(), per_kind=5)) == 5
    assert pick(rows, set(), per_kind=5) == pick(rows[::-1], set(), per_kind=5)
