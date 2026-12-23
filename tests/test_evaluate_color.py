import pytest

from evaluation.evaluate_color import judge, to_colors


@pytest.mark.parametrize("text, colors", [
    ("검은색흰색황토색조합", {"검정", "흰색", "황색"}),
    ("기타(백황)", {"흰색", "황색"}),
    ("황갈색", {"황색"}),
    ("기타(연갈색흰색)", {"갈색", "흰색"}),
    ("삼색", {"흰색", "검정", "황색"}),
    ("크림색", {"크림색"}),
    ("기타(고등어)", set()),
])
def test_color_words(text, colors):
    assert to_colors(text) == colors


def test_judge():
    truth = {"갈색", "흰색"}
    assert judge(truth, {"흰색", "갈색"}) == "맞음"
    assert judge(truth, {"갈색"}) == "부분 맞음"
    assert judge(truth, {"검정"}) == "틀림"
