import os
import json
import requests
from datetime import datetime, timedelta, timezone

# ดึง Key จาก GitHub Secrets
CLIENT_ID = os.environ["CDSE_CLIENT_ID"]
CLIENT_SECRET = os.environ["CDSE_CLIENT_SECRET"]

# พิกัดทั้ง 4 แปลงของมะม่วงสวนคุณสุวรรณ
PLOTS = [
    {
        "id": "banrai",
        "name": "สวนบ้านไร่",
        "rai": 10.6,
        "lat": 13.5852,
        "lon": 99.9051,
        "polygon": [[[99.90428967754599,13.586033343267815],[99.90406057961144,13.585530234199979],[99.9054422132013,13.584434278644878],[99.90600516728881,13.584970083287928],[99.90602862370986,13.585000483515344],[99.90536793453833,13.585794688068361],[99.90498481300631,13.585574287071296],[99.90428967754599,13.586033343267815]]]
    },
    {
        "id": "bankum",
        "name": "สวนบ้านกุ่ม",
        "rai": 11.9,
        "lat": 13.7232,
        "lon": 99.9663,
        "polygon": [[[99.9657437403003,13.723887280403517],[99.96574453835865,13.72386534352215],[99.96572529058523,13.723820935158187],[99.96567717115221,13.723809248745226],[99.9656458935205,13.723853657111448],[99.96553040688116,13.723799899614363],[99.96632918947347,13.72236246631941],[99.96701970334033,13.72248166843957],[99.96702210931107,13.723023920457877],[99.96683605143477,13.72397843437875],[99.9657437403003,13.723887280403517]]]
    },
    {
        "id": "lamnam",
        "name": "สวนมะม่วงลำน้ำ",
        "rai": 21.9,
        "lat": 13.7215,
        "lon": 99.9803,
        "polygon": [[[99.98017904623106,13.723435428331456],[99.97936875501256,13.723250214338563],[99.98056035974565,13.719441719199793],[99.9812395744442,13.720205738378482],[99.98115616211214,13.72035622671089],[99.98107274978173,13.720333074665831],[99.98017904623106,13.723435428331456]]]
    },
    {
        "id": "thamnob",
        "name": "สวนทำนบ",
        "rai": 23.1,
        "lat": 13.6602,
        "lon": 99.9201,
        "polygon": [[[99.91902788134149,13.659151498930655],[99.91973665370381,13.659373668717848],[99.91971379007794,13.659424450354635],[99.92122932176233,13.66005604604183],[99.92186950325055,13.660252824252453],[99.92163433454073,13.660941546695327],[99.92016453010626,13.660341691777319],[99.91991629646714,13.661287494075523],[99.91914873192928,13.661065326090977],[99.91915199816208,13.660582903462313],[99.91902461511057,13.66055433893358],[99.91896908914566,13.660081436789511],[99.91902788134149,13.659151498930655]]]
    }
]

EVALSCRIPT = """
//VERSION=3
function setup() {
  return {
    input: [{ bands: ["B04", "B08", "B11", "SCL", "dataMask"] }],
    output: [
      { id: "indices", bands: 2, sampleType: "FLOAT32" },
      { id: "dataMask", bands: 1 }
    ]
  };
}
function evaluatePixel(s) {
  // กรองเมฆ เงาเมฆ และพื้นที่ไม่มีข้อมูล (SCL 0,1,3,8,9,10,11)
  const badSCL = [0, 1, 3, 8, 9, 10, 11];
  const isValid = s.dataMask === 1 && !badSCL.includes(s.SCL);
  if (!isValid) {
    return { indices: [0, 0], dataMask: [0] };
  }
  const ndvi = (s.B08 - s.B04) / (s.B08 + s.B04 + 1e-6);
  const ndmi = (s.B08 - s.B11) / (s.B08 + s.B11 + 1e-6);
  return { indices: [ndvi, ndmi], dataMask: [1] };
}
"""

def get_cdse_token():
    resp = requests.post(
        "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token",
        data={
            "grant_type": "client_credentials",
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
        },
        timeout=30
    )
    resp.raise_for_status()
    return resp.json()["access_token"]

def get_weather(lat, lon):
    url = (
        f"https://api.open-meteo.com/v1/forecast?"
        f"latitude={lat}&longitude={lon}"
        f"&daily=temperature_2m_max,temperature_2m_min,precipitation_sum"
        f"&timezone=Asia%2FBangkok&past_days=3&forecast_days=4"
    )
    r = requests.get(url, timeout=20).json()
    daily = r.get("daily", {})
    rain_past_3d = round(sum(daily.get("precipitation_sum", [0]*3)[:3]), 1)
    rain_next_3d = round(sum(daily.get("precipitation_sum", [0]*7)[3:6]), 1)
    temp_max = daily.get("temperature_2m_max", [0]*4)[3]
    temp_min = daily.get("temperature_2m_min", [0]*4)[3]
    return {
        "rain_past_3d": rain_past_3d,
        "rain_next_3d": rain_next_3d,
        "temp_max": temp_max,
        "temp_min": temp_min
    }

def get_satellite_stats(token, polygon):
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=20) # ย้อนหลัง 20 วัน เผื่อช่วงเมฆเยอะ
    payload = {
        "input": {
            "bounds": {
                "geometry": {"type": "Polygon", "coordinates": polygon}
            },
            "data": [{"type": "sentinel-2-l2a"}]
        },
        "aggregation": {
            "timeRange": {
                "from": start.strftime("%Y-%m-%dT00:00:00Z"),
                "to": now.strftime("%Y-%m-%dT23:59:59Z")
            },
            "aggregationInterval": {"of": "P1D"},
            "evalscript": EVALSCRIPT,
            "resx": 10,
            "resy": 10
        }
    }
    resp = requests.post(
        "https://sh.dataspace.copernicus.eu/api/v1/statistics",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json=payload,
        timeout=60
    )
    resp.raise_for_status()
    data = resp.json().get("data", [])

    # หาวันล่าสุดที่มีข้อมูลชัดเจน (เมฆบังไม่เกิน 30%)
    for item in reversed(data):
        bands = item.get("outputs", {}).get("indices", {}).get("bands", {})
        b0 = bands.get("B0", {}).get("stats", {})
        b1 = bands.get("B1", {}).get("stats", {})
        total = b0.get("sampleCount", 0)
        nodata = b0.get("noDataCount", 0)
        if total > 0 and (nodata / total) < 0.30 and b0.get("mean") is not None:
            return {
                "date": item["interval"]["from"][:10],
                "ndvi": round(b0["mean"], 2),
                "ndmi": round(b1["mean"], 2),
                "cloud_pct": round((nodata / total) * 100)
            }
    return {"date": "ไม่มีภาพฟ้าโปร่ง", "ndvi": None, "ndmi": None, "cloud_pct": 100}

def evaluate_advice(ndvi, ndmi, weather):
    if ndvi is None or ndmi is None:
        return "yellow", "เมฆบังต่อเนื่อง", "ช่วง 20 วันนี้เมฆบังดาวเทียมหนา รออัปเดตรอบหน้า หรือเดินดูความชื้นดินหน้าแปลงแทนครับ"

    if ndvi >= 0.60 and ndmi >= 0.15:
        status, label = "green", "ต้นสมบูรณ์ดี"
        advice = "ทรงพุ่มเขียวแน่น ความชื้นในใบดีมาก ดูแลระดับน้ำในร่องตามปกติได้เลยครับ"
    elif ndmi < 0.10:
        status, label = "red", "ใบเริ่มแห้ง/ขาดน้ำ"
        advice = "ค่าความชื้นในใบต่ำ แนะนำเช็กระดับน้ำในร่องและรดน้ำช่วย (ยกเว้นกำลังตั้งใจงดน้ำทำดอก)"
    elif ndvi < 0.50:
        status, label = "yellow", "ใบโปร่ง/ควรสังเกต"
        advice = "ความเขียวทรงพุ่มลดลง อาจเพิ่งตัดแต่งกิ่ง แตกใบอ่อน หรือมีแมลง/โรคใบ ลองเดินเช็กโซนที่ใบเหลืองครับ"
    else:
        status, label = "green", "อยู่ในเกณฑ์ปกติ"
        advice = "สุขภาพต้นและความชื้นโดยรวมปกติ ดูแลตามรอบปุ๋ยและน้ำได้เลยครับ"

    if weather["rain_next_3d"] >= 15:
        advice += f" | ⚠️ คาดว่าจะมีฝนตก {weather['rain_next_3d']} มม. ใน 3 วันข้างหน้า เตรียมพร่องน้ำในร่องสวนไว้ด้วยครับ"
    elif weather["temp_min"] <= 21:
        advice += f" | ❄️ ช่วงนี้อากาศเย็น ({weather['temp_min']}°C) เหมาะกับการกระตุ้นตาดอกครับ"

    return status, label, advice

def main():
    token = get_cdse_token()
    bkk_now = datetime.now(timezone(timedelta(hours=7))).strftime("%d/%m/%Y %H:%M น.")
    results = []

    for p in PLOTS:
        weather = get_weather(p["lat"], p["lon"])
        sat = get_satellite_stats(token, p["polygon"])
        status, label, advice = evaluate_advice(sat["ndvi"], sat["ndmi"], weather)
        results.append({
            "id": p["id"],
            "name": p["name"],
            "rai": p["rai"],
            "status": status,
            "label": label,
            "advice": advice,
            "sat": sat,
            "weather": weather
        })

    output = {"updated_at": bkk_now, "plots": results}
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print("อัปเดต data.json เรียบร้อย!")

if __name__ == "__main__":
    main()
