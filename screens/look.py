"""두 화면이 함께 쓰는 모양과 버튼"""
import html
import re

import streamlit as st

STYLE = """<style>
[data-testid='stMainBlockContainer'] {padding-top: 5rem; max-width: 1280px;}
[data-testid='stMain'] :is(p, li, .intro) {word-break: keep-all;}
[data-testid='stMainBlockContainer'] h1 {font-size: 2.6rem;}

/* 3단계 안내 */
.steps {display: flex; gap: 24px; margin: 0; padding: 16px 24px; list-style: none; background: #EAF1EE; border-radius: 8px;}
.steps li {flex: 1 1 0; display: flex; align-items: center; gap: 12px; margin: 0; font-size: 17px; color: #4A635C;}
.steps span {flex: none; width: 36px; line-height: 36px; border-radius: 50%; text-align: center;
  background: #FFFFFF; font-family: 'Do Hyeon', sans-serif; font-size: 20px;}
.steps .done {color: #17352E;}
.steps .done span {background: #0F6B57; color: #FFFFFF;}
.steps .now {color: #17352E; font-weight: 700;}
.steps .now span {background: #FFE45C;}

/* 동물 종류를 큰 버튼처럼 보이게 하기. key가 upKindNm으로 시작하는 라디오에만 */
[class*='st-key-upKindNm'], [class*='st-key-upKindNm'] .stRadio, [class*='st-key-upKindNm'] [role='radiogroup'] {width: 100%;}
[class*='st-key-upKindNm'] [role='radiogroup'] {flex-wrap: nowrap; gap: 8px;}
[class*='st-key-upKindNm'] [role='radiogroup'] > * {flex: 1 1 0;}
[class*='st-key-upKindNm'] [role='radiogroup'] label {display: flex; align-items: center; justify-content: center; width: 100%;
  min-height: 44px; margin: 0; padding: 0; border: 1px solid #86A097; border-radius: 8px; cursor: pointer;}
[class*='st-key-upKindNm'] [role='radiogroup'] label div:has(+ [data-testid='stMarkdownContainer']) {display: none;}
[class*='st-key-upKindNm'] label:has(input:checked) {background: #0F6B57; border-color: #0F6B57;}
[class*='st-key-upKindNm'] label:has(input:checked) p {color: #FFFFFF; font-weight: 700;}
[class*='st-key-upKindNm'] label:has(input:focus-visible) {outline: 3px solid #FFE45C;}

/* 사진을 올리기 전 버튼의 영어를 우리말로 바꾸기 */
[data-testid='stFileUploaderDropzone']:has([data-testid='stFileUploaderDropzoneInstructions']) button, [data-testid='stFileUploaderDropzone']:has([data-testid='stFileUploaderDropzoneInstructions']) button p {font-size: 0;}
[data-testid='stFileUploaderDropzone']:has([data-testid='stFileUploaderDropzoneInstructions']) button::after {content: '사진 올리기'; font-size: 16px;}
[data-testid='stFileUploaderDropzoneInstructions'] {display: none;}

/* 먼저 고칠 것 사이에 줄 긋기 */
[class*='st-key-fix-'] {border-top: 1px solid #C9D8D2; padding-top: 16px;}
[class*='st-key-fix-'] h4 {padding: 0 0 6px;}

/* 위쪽 메뉴에 가려지지 않게, 버튼으로 옮겨 온 제목 위를 비우기 */
.st-key-result-top, .st-key-list-top {scroll-margin-top: 5rem;}

/* 소개글 */
.intro {padding: 18px 20px; border: 1px solid #86A097; border-radius: 8px; font-size: 17px; line-height: 1.75; white-space: pre-line;}
.intro mark {background: #FFE45C; color: #17352E; padding: 2px 4px;}

@media (max-width: 640px) {
  .steps {gap: 4px; padding: 14px 12px;}
  .steps li {flex-direction: column; gap: 4px; font-size: 14px; text-align: center;}
  /* 휴대폰에서도 짧은 칸은 한 줄에 2개씩 놓기 */
  .st-key-photo-box [data-testid='stHorizontalBlock'], .st-key-short-fields [data-testid='stHorizontalBlock'], .st-key-boxed-row [data-testid='stHorizontalBlock'] {flex-wrap: nowrap;}
  .st-key-photo-box [data-testid='stColumn'], .st-key-short-fields [data-testid='stColumn'], .st-key-boxed-row [data-testid='stColumn'] {min-width: 0;}
}
</style>"""

BUTTON_CSS = """
.page-button {width: 100%; min-height: 40px; padding: 4px 12px; border: 1px solid #0F6B57; border-radius: 8px; cursor: pointer;
  background: #FFFFFF; color: #0F6B57; font: 700 16px 'IBM Plex Sans KR', sans-serif;}
.page-button.main {background: #0F6B57; color: #FFFFFF;}
.page-button:hover, .page-button:focus-visible {outline: 3px solid #FFE45C;}
"""

JUMP_JS = """
export default function ({ data, parentElement }) {
  const button = parentElement.querySelector("button");
  button.textContent = data.label;
  button.onclick = () => {
    const place = document.querySelector(`.st-key-${data.place}`);
    if (!place) return;
    place.scrollIntoView({ block: data.block });
    place.querySelector("textarea, input:not([type=file])")?.focus({ preventScroll: true });
  };
}
"""

COPY_JS = """
export default function ({ data, parentElement }) {
  const button = parentElement.querySelector("button");
  button.textContent = "소개글 복사하기";
  button.onclick = () => navigator.clipboard.writeText(data.text).then(
    () => { button.textContent = "복사했어요"; },
    () => { button.textContent = "복사하지 못했어요. 글을 직접 선택해 주세요"; });
}
"""


def show_steps(place, now):
    names = ["사진과 글 넣기", "고칠 점 보기", "소개글 받기"]
    items = ""
    for number, name in enumerate(names, 1):
        kind = "now" if number == now else "done" if number < now else ""
        items += f"<li class='{kind}'><span>{number}</span>{name}</li>"
    place.html(f"<ol class='steps'>{items}</ol>")


def jump_button(label, place, key, block="center"):
    """누르면 그 자리로 화면을 옮기기. place는 그 자리의 key, block은 화면의 가운데(center)나 맨 위(start)"""
    button = st.components.v2.component(
        "jump_button", html="<button type='button' class='page-button'></button>", css=BUTTON_CSS, js=JUMP_JS,
        isolate_styles=False)
    button(key=key, data={"label": label, "place": place, "block": block})


def copy_button(text):
    button = st.components.v2.component(
        "copy_button", html="<button type='button' class='page-button main'></button>", css=BUTTON_CSS, js=COPY_JS,
        isolate_styles=False)
    button(key="copy-intro", data={"text": text})


def mark_parts(text, parts):
    """소개글에서 parts에 든 구절을 노랗게 칠한 HTML을 만들기"""
    # 긴 구절부터 찾아야 짧은 구절이 긴 구절을 쪼개지 않음
    pattern = "|".join(re.escape(part) for part in sorted(parts, key=len, reverse=True))
    pieces = re.split(f"({pattern})", text) if parts else [text]
    return "".join(f"<mark>{html.escape(piece)}</mark>" if piece in parts else html.escape(piece) for piece in pieces)
