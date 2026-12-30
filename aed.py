"""이 건물에서 가까운 자동심장충격기(AED)를 공공데이터에서 찾는다.

국립중앙의료원 "전국 자동심장충격기(AED) 정보 조회 서비스" (data.go.kr 15021103).
.env 에 DATA_GO_KR_KEY, SITE_LAT, SITE_LON 이 있을 때만 쓴다. 없거나 실패하면 빈 목록이다.
등록된 자리는 실제와 다를 수 있다. 화면에도 그렇게 적는다.

자체 검증: python aed.py
"""
import os
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

URL = "https://apis.data.go.kr/B552657/AEDInfoInqireService/getAedLcinfoInqire"


def parse(xml: str, n: int = 3) -> list[dict]:
    """응답의 item 가운데 가까운 n개. 설치 자리 글이 없는 것은 직원에게 쓸모가 없어 뺀다."""
    out = []
    for it in ET.fromstring(xml).iter("item"):
        f = {c.tag: (c.text or "").strip() for c in it}
        if not f.get("buildPlace"):
            continue
        try:
            m = round(float(f.get("distance", "")) * 1000)  # 응답은 km
        except ValueError:
            m = None
        out.append({"org": f.get("org", ""), "place": f["buildPlace"], "m": m})
    return sorted(out, key=lambda a: a["m"] if a["m"] is not None else 10**9)[:n]


def nearest() -> list[dict]:
    key, lat, lon = (os.environ.get(k, "") for k in ("DATA_GO_KR_KEY", "SITE_LAT", "SITE_LON"))
    if not (key and lat and lon):
        return []
    q = urllib.parse.urlencode({"serviceKey": urllib.parse.unquote(key),  # 포털이 주는 인코딩된 키와 원래 키를 모두 받는다
                                "WGS84_LAT": lat, "WGS84_LON": lon, "pageNo": 1, "numOfRows": 10})
    try:
        with urllib.request.urlopen(f"{URL}?{q}", timeout=8) as r:
            return parse(r.read().decode("utf-8", "replace"))
    except Exception as e:  # 시연이 AED 줄 때문에 멈추면 안 된다
        print("AED 정보를 못 받음:", type(e).__name__)
        return []


if __name__ == "__main__":
    sample = """<response><body><items>
      <item><org>B기관</org><buildPlace>2층 복도</buildPlace><distance>0.31</distance></item>
      <item><org>A병원</org><buildPlace>1층 안내데스크</buildPlace><distance>0.02</distance></item>
      <item><org>자리 없음</org><buildPlace></buildPlace><distance>0.01</distance></item>
    </items></body></response>"""
    assert parse(sample) == [{"org": "A병원", "place": "1층 안내데스크", "m": 20}, {"org": "B기관", "place": "2층 복도", "m": 310}]
    assert parse("<OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>SERVICE_KEY_IS_NULL</errMsg></cmmMsgHeader></OpenAPI_ServiceResponse>") == []
    print("OK", nearest() or "(키나 좌표가 없어 실제 조회는 건너뜀)")
