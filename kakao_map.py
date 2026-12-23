"""카카오맵에 보호소 핀을 그린다. 핀을 누르면 그 보호소의 주소를 돌려준다."""
import streamlit as st

CSS = """
.shelter-map { width: 100%; height: 650px; border-radius: 8px; overflow: hidden; }
.shelter-map img { max-width: none; }
.shelter-map .notice { padding: 24px; line-height: 1.6; }
.shelter-pin {
  display: flex; align-items: center; justify-content: center; padding: 0; cursor: pointer;
  border: 2px solid #FFFFFF; border-radius: 50%; background: #0F6B57; color: #FFFFFF;
  font: 700 14px 'IBM Plex Sans KR', sans-serif;
}
.shelter-pin:hover, .shelter-pin:focus-visible { outline: 3px solid #17352E; }
.shelter-pin.picked { background: #FFE45C; color: #17352E; border-color: #17352E; }
@media (max-width: 640px) { .shelter-map { height: 500px; } }
"""

JS = """
function loadKakao(key) {
  if (!window.kakaoReady) {
    window.kakaoReady = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = `https://dapi.kakao.com/v2/maps/sdk.js?autoload=false&appkey=${encodeURIComponent(key)}`;
      script.onload = () => window.kakao.maps.load(resolve);
      script.onerror = () => { window.kakaoReady = null; reject(); };
      document.head.appendChild(script);
    });
  }
  return window.kakaoReady;
}

export default function ({ data, parentElement, setStateValue }) {
  const box = parentElement.querySelector(".shelter-map");
  // 불러오는 동안 조건이 바뀌면 마지막 조건으로만 그린다
  box.latest = data;

  loadKakao(data.key).then(() => {
    if (box.latest !== data) return;
    const maps = window.kakao.maps;
    if (!box.map) {
      box.replaceChildren();
      box.map = new maps.Map(box, { center: new maps.LatLng(35.9, 127.8), level: 13 });
      box.map.addControl(new maps.ZoomControl(), maps.ControlPosition.RIGHT);
      box.pins = [];
    }

    box.pins.forEach((pin) => pin.setMap(null));
    box.pins = data.pins.map((shelter) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "shelter-pin" + (shelter.address === data.picked ? " picked" : "");
      button.style.width = button.style.height = `${shelter.size}px`;
      button.textContent = data.show_count ? shelter.count : "";
      button.title = `${shelter.name}\\n공고 ${shelter.count}건`;
      button.setAttribute("aria-label", `${shelter.name}, 공고 ${shelter.count}건`);
      button.onclick = () => setStateValue("address", shelter.address);
      return new maps.CustomOverlay({
        map: box.map,
        position: new maps.LatLng(shelter.lat, shelter.lon),
        content: button,
        clickable: true,
        xAnchor: 0.5,
        yAnchor: 0.5,
        // 작은 핀이 큰 핀에 가려지지 않게 위에 놓고, 누른 핀은 맨 위에 놓는다
        zIndex: shelter.address === data.picked ? 1000 : 500 - shelter.size,
      });
    });

    // 핀을 누를 때마다 지도가 움직이지 않게, 조건이 바뀌었을 때만 위치를 맞춘다
    if (box.view !== data.view && data.pins.length) {
      const bounds = new maps.LatLngBounds();
      data.pins.forEach((shelter) => bounds.extend(new maps.LatLng(shelter.lat, shelter.lon)));
      box.map.setBounds(bounds);
      if (box.map.getLevel() < 7) box.map.setLevel(7);
    }
    box.view = data.view;
  }, () => {
    const notice = document.createElement("div");
    notice.className = "notice";
    notice.textContent = "지도를 불러오지 못했어요. 새로고침해 보고, 계속 안 되면 잠시 뒤 다시 열어 주세요.";
    box.replaceChildren(notice);
  });
}
"""


def show_map(key, pins, picked, view, show_count):
    """누른 핀의 주소를 돌려준다. 아직 누르지 않았으면 None."""
    component = st.components.v2.component(
        "shelter_map", html='<div class="shelter-map"></div>', css=CSS, js=JS, isolate_styles=False)
    result = component(
        key="shelter_map", on_address_change=lambda: None,
        data={"key": key, "pins": pins, "picked": picked, "view": view, "show_count": show_count})
    return result.address
