import re


def plain(text):
    """공고에 적힌 기호가 링크나 꾸미기로 바뀌지 않고 그대로 보이게 한다."""
    return re.sub(r"([!-,./:-@\[-`{-~])", r"\\\1", text or "")
