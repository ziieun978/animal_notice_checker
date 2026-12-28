"""카카오맵에 시·도 영역이나 보호소 핀을 그리기. 누르면 그 지역 이름이나 보호소 주소를 알려 주기"""
import json
from pathlib import Path

import streamlit as st

# 통계청 SGIS 행정동 경계(공공누리 제1유형)를 vuski/admdongkor가 가공한 2026-10-01 시·도 경계(CC BY 4.0).
# 점을 약 500m 간격으로 줄이고 작은 섬을 뺌. label은 서로 겹치지 않게 옮김. {지역 이름: {short, label: [위도, 경도], paths}}
SIDO = json.loads((Path(__file__).parent / "sido.json").read_text(encoding="utf-8"))

CSS = """
.shelter-map { width: 100%; height: 560px; border-radius: 8px; overflow: hidden; }
.shelter-map img { max-width: none; }
.shelter-map .notice { padding: 24px; line-height: 1.6; }
.shelter-pin {
  display: flex; align-items: center; justify-content: center; padding: 0; cursor: pointer;
  border: 2px solid #FFFFFF; border-radius: 50%; background: #0F6B57; color: #FFFFFF;
  font: 700 14px 'IBM Plex Sans KR', sans-serif;
}
.shelter-pin:hover, .shelter-pin:focus-visible { outline: 3px solid #17352E; }
.shelter-pin.picked { background: #FFE45C; color: #17352E; border-color: #17352E; }
.region-label {
  padding: 2px 8px; cursor: pointer; border: 1px solid #0F6B57; border-radius: 12px;
  background: #FFFFFF; color: #17352E; white-space: nowrap; font: 600 13px 'IBM Plex Sans KR', sans-serif;
}
.region-label:hover, .region-label:focus-visible { background: #FFE45C; }
@media (max-width: 640px) { .shelter-map { height: 520px; } }  /* 더 낮으면 서울과 제주가 잘림 */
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

export default function ({ data, parentElement, setStateValue, setTriggerValue }) {
  const box = parentElement.querySelector(".shelter-map");
  // 불러오는 동안 조건이 바뀌면 마지막 조건으로만 그린다
  box.latest = data;

  loadKakao(data.key).then(() => {
    if (box.latest !== data) return;
    const maps = window.kakao.maps;
    if (!box.map) {
      box.replaceChildren();
      box.map = new maps.Map(box, { center: new maps.LatLng(35.55, 127.8), level: 13 });
      box.map.addControl(new maps.ZoomControl(), maps.ControlPosition.RIGHT);
      box.shapes = [];
    }

    box.shapes.forEach((shape) => shape.setMap(null));
    const pins = data.pins.map((shelter) => {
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

    // 전국에서는 핀 대신 시·도 영역을 칠한다. 공고가 많을수록 진하다
    const most = Math.max(...data.regions.map((region) => region.count));
    const areas = data.regions.flatMap((region) => {
      const choose = () => setTriggerValue("region", region.name);
      const polygons = region.paths.map((rings) => new maps.Polygon({
        map: box.map,
        path: rings.map((ring) => ring.map(([lat, lon]) => new maps.LatLng(lat, lon))),
        strokeWeight: 1, strokeColor: "#0F6B57", strokeOpacity: 0.9,
        fillColor: "#0F6B57", fillOpacity: 0.08 + 0.6 * region.count / most,
      }));
      const outline = (weight) => polygons.forEach((polygon) => polygon.setOptions({ strokeWeight: weight }));
      polygons.forEach((polygon) => {
        maps.event.addListener(polygon, "click", choose);
        maps.event.addListener(polygon, "mouseover", () => outline(3));
        maps.event.addListener(polygon, "mouseout", () => outline(1));
      });
      const button = document.createElement("button");
      button.type = "button";
      button.className = "region-label";
      button.textContent = `${region.short} ${region.count}`;
      button.setAttribute("aria-label", `${region.name}, 공고 ${region.count}건`);
      button.onclick = choose;
      const label = new maps.CustomOverlay({
        map: box.map, position: new maps.LatLng(...region.label), content: button, clickable: true,
        xAnchor: 0.5, yAnchor: 0.5,
      });
      return [...polygons, label];
    });
    box.shapes = [...pins, ...areas];

    // 핀을 누를 때마다 지도가 움직이지 않게, 조건이 바뀌었을 때만 위치를 맞춘다
    if (box.view !== data.view && data.regions.length) {
      box.map.setLevel(13);
      box.map.setCenter(new maps.LatLng(35.55, 127.8));
    } else if (box.view !== data.view && data.pins.length) {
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


def draw(key, view, pins=(), picked=None, show_count=False, regions=(), on_region=lambda: None):
    component = st.components.v2.component(
        "shelter_map", html='<div class="shelter-map"></div>', css=CSS, js=JS, isolate_styles=False)
    return component(
        # 조건마다 key를 다르게 해서, 다른 지역에 다녀오면 전에 누른 핀이 남지 않게 하기
        key=f"map-{view}", on_address_change=lambda: None, on_region_change=on_region,
        data={"key": key, "view": view, "pins": list(pins), "picked": picked, "show_count": show_count,
              "regions": list(regions)})


def show_map(key, pins, picked, view, show_count):
    """누른 핀의 주소를 돌려주기. 아직 누르지 않았으면 None."""
    return draw(key, view, pins=pins, picked=picked, show_count=show_count).address


def show_regions(key, counts, view, on_region):
    """시·도마다 공고 수를 보여 주기. 누르면 on_region을 부르고, 이름은 session_state에 들어 있음"""
    regions = [{"name": name, "count": counts[name], **SIDO[name]} for name in SIDO if counts.get(name)]
    draw(key, view, regions=regions, on_region=on_region)
