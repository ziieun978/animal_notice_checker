from evaluation.make_demo_set import pick


def item(number, place="가"):
    return {"desertionNo": number, "careRegNo": "1", "happenPlace": place, "happenDt": "20261214"}


def test_eval_notice_and_its_siblings_are_left_out():
    items = [item("1"), item("2", "가 "), item("3", "나")]
    assert [i["desertionNo"] for i in pick(items, {"1"})] == ["3"]


def test_only_one_sibling_is_kept():
    assert len(pick([item("1"), item("2")], set())) == 1
