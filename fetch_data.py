import os
import math
import json
import requests
from datetime import datetime, timedelta, timezone

CLIENT_ID = os.environ["CDSE_CLIENT_ID"]
CLIENT_SECRET = os.environ["CDSE_CLIENT_SECRET"]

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
    },
    {
        "id": "suanpaan",
        "name": "สวนบ้านสวนป่าน",
        "owner": "พ่อ-แม่",
        "rai": 8.75,
        "crops": ["มะม่วง"],
        "lat": 13.7380,
        "lon": 99.9571,
        "polygon": [[[99.957459, 13.737142], [99.957494, 13.737419], [99.957465, 13.737982], [99.956918, 13.739221], [99.956595, 13.739138], [99.956768, 13.737953], [99.95681, 13.737219], [99.957459, 13.737142]]],
    },
    {
        "id": "thamai",
        "name": "สวนท่าไม้ (สวนตายิ่ง)",
        "owner": "พี่อั้ม-พี่เฟิร์น",
        "rai": 7.5,
        "crops": ["มะม่วง", "ฝรั่ง"],
        "lat": 13.6705,
        "lon": 100.2490,
        "polygon": [[[100.248912, 13.671331], [100.248342, 13.671047], [100.249106, 13.669652], [100.249682, 13.669944], [100.248912, 13.671331]]],
    }
]

STATS_EVALSCRIPT = """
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
  const badSCL = [0, 1, 3, 8, 9, 10, 11];
  const isValid = s.dataMask === 1 && !badSCL.includes(s.SCL);
  if (!isValid) return { indices: [0, 0], dataMask: [0] };
  const ndvi = (s.B08 - s.B04) / (s.B08 + s.B04 + 1e-6);
  const ndmi = (s.B08 - s.B11) / (s.B08 + s.B11 + 1e-6);
  return { indices: [ndvi, ndmi], dataMask: [1] };
}
"""

NDVI_IMG_SCRIPT = """
//VERSION=3
function setup() {
  return { input: ["B04", "B08", "dataMask"], output: { bands: 4 } };
}
function evaluatePixel(s) {
  if (s.dataMask === 0) return [0, 0, 0, 0];
  let v = (s.B08 - s.B04) / (s.B08 + s.B04 + 1e-6);
  if (v < 0.2) return [0.85, 0.2, 0.2, 1];
  if (v < 0.45) return [0.95, 0.65, 0.15, 1];
  if (v < 0.60) return [0.92, 0.88, 0.25, 1];
  if (v < 0.75) return [0.45, 0.78, 0.30, 1];
  return [0.08, 0.50, 0.22, 1];
}
"""

NDMI_IMG_SCRIPT = """
//VERSION=3
function setup() {
  return { input: ["B08", "B11", "dataMask"], output: { bands: 4 } };
}
function evaluatePixel(s) {
  if (s.dataMask === 0) return [0, 0, 0, 0];
  let v = (s.B08 - s.B11) / (s.B08 + s.B11 + 1e-6);
  if (v < 0.0) return [0.85, 0.22, 0.18, 1];
  if (v < 0.10) return [0.96, 0.65, 0.20, 1];
  if (v < 0.20) return [0.55, 0.85, 0.88, 1];
  if (v < 0.30) return [0.18, 0.60, 0.88, 1];
  return [0.05, 0.28, 0.68, 1];
}
"""
def extract_ring(polygon):
    """ดึงลิสต์คู่พิกัด [[lon, lat], ...] ออกมาให้เป็นชั้นเดียวเสมอ"""
    if not polygon:
        return []
    ring = polygon[0] if (isinstance(polygon[0], list) and polygon[0] and isinstance(polygon[0][0], list)) else polygon
    cleaned = [
        [float(pt[0]), float(pt[1])]
        for pt in ring
        if isinstance(pt, (list, tuple)) and len(pt) >= 2
    ]
    if len(cleaned) >= 3 and cleaned[0] != cleaned[-1]:
        cleaned.append(cleaned[0])
    return cleaned


def get_cdse_token():
    """ขอ Access Token จาก Copernicus Data Space Ecosystem (CDSE)"""
    token_url = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
    payload = {
        "grant_type": "client_credentials",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
    }
    resp = requests.post(token_url, data=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()["access_token"]


def get_polygon_bbox(polygon):
    """คำนวณกรอบ Bounding Box [min_lon, min_lat, max_lon, max_lat] แบบกระชับรอบแปลง"""
    ring = extract_ring(polygon)
    lons = [pt[0] for pt in ring]
    lats = [pt[1] for pt in ring]
    pad = 0.0004
    return [min(lons) - pad, min(lats) - pad, max(lons) + pad, max(lats) + pad]


def fetch_statistics(token, plot, date_from, date_to):
    """ดึงค่าสถิติ NDVI และ NDMI ย้อนหลังด้วย CDSE Statistical API"""
    url = "https://sh.dataspace.copernicus.eu/api/v1/statistics"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    ring = extract_ring(plot["polygon"])
    evalscript_lenient = STATS_EVALSCRIPT.replace(
        "const badSCL = [0, 1, 3, 8, 9, 10, 11];",
        "const badSCL = [0, 1, 8, 9, 10];",
    )
    body = {
        "input": {
            "bounds": {
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [ring],
                }
            },
            "data": [
                {
                    "type": "sentinel-2-l2a",
                    "dataFilter": {
                        "maxCloudCoverage": 100,
                        "mosaickingOrder": "mostRecent",
                    },
                }
            ],
        },
        "aggregation": {
            "timeRange": {
                "from": f"{date_from}T00:00:00Z",
                "to": f"{date_to}T23:59:59Z",
            },
            "aggregationInterval": {"of": "P5D"},
            "evalscript": evalscript_lenient,
            "resx": 10,
            "resy": 10,
        },
    }
    resp = requests.post(url, headers=headers, json=body, timeout=60)
    if not resp.ok:
        raise RuntimeError(f"{resp.status_code} {resp.reason}: {resp.text[:300]}")
    data = resp.json()

    series = []
    for item in data.get("data", []):
        interval_start = item.get("interval", {}).get("from", "")[:10]
        outputs = item.get("outputs", {})
        indices_stats = outputs.get("indices", {}).get("bands", {})

        ndvi_mean = indices_stats.get("B0", {}).get("stats", {}).get("mean")
        ndmi_mean = indices_stats.get("B1", {}).get("stats", {}).get("mean")

        if ndvi_mean is not None and ndmi_mean is not None:
            ndvi_f = float(ndvi_mean)
            ndmi_f = float(ndmi_mean)
            if math.isfinite(ndvi_f) and math.isfinite(ndmi_f):
                ndvi_val = round(ndvi_f, 3)
                ndmi_val = round(ndmi_f, 3)
                if ndvi_val != 0.0 or ndmi_val != 0.0:
                    series.append({
                        "date": interval_start,
                        "ndvi": ndvi_val,
                        "ndmi": ndmi_val,
                    })

    return series


def fetch_map_image(token, plot, evalscript, date_from, date_to, out_path):
    """ดึงภาพแผนที่ดาวเทียม (.png) เฉพาะขอบเขตแปลง (mask พื้นที่นอกแปลง)"""
    url = "https://sh.dataspace.copernicus.eu/api/v1/process"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    ring = extract_ring(plot["polygon"])
    body = {
        "input": {
            "bounds": {
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [ring],
                },
                "properties": {"crs": "http://www.opengis.net/def/crs/EPSG/0/4326"},
            },
            "data": [
                {
                    "type": "sentinel-2-l2a",
                    "dataFilter": {
                        "timeRange": {
                            "from": f"{date_from}T00:00:00Z",
                            "to": f"{date_to}T23:59:59Z",
                        },
                        "maxCloudCoverage": 90,
                        "mosaickingOrder": "mostRecent",
                    },
                }
            ],
        },
        "output": {
            "width": 512,
            "height": 512,
            "responses": [
                {
                    "identifier": "default",
                    "format": {"type": "image/png"},
                }
            ],
        },
        "evalscript": evalscript,
    }
    resp = requests.post(url, headers=headers, json=body, timeout=60)
    if resp.status_code == 200 and resp.content:
        with open(out_path, "wb") as f:
            f.write(resp.content)
        return True
    raise RuntimeError(f"{resp.status_code} {resp.reason}: {resp.text[:200]}")

def fetch_weather(lat, lon):
    """ดึงข้อมูลสภาพอากาศและพยากรณ์ 7 วันจาก Open-Meteo"""
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max",
        "timezone": "Asia/Bangkok",
        "forecast_days": 7,
    }
    resp = requests.get(url, params=params, timeout=30)
    resp.raise_for_status()
    return resp.json()


def main():
    bkk_tz = timezone(timedelta(hours=7))
    now_bkk = datetime.now(bkk_tz)
    date_to = now_bkk.strftime("%Y-%m-%d")
    date_from = (now_bkk - timedelta(days=90)).strftime("%Y-%m-%d")

    os.makedirs("images", exist_ok=True)
    token = get_cdse_token()

    result = {
        "updated_at": now_bkk.strftime("%Y-%m-%d %H:%M:%S"),
        "date_range": {"from": date_from, "to": date_to},
        "plots": [],
    }

    for plot in PLOTS:
        plot_id = plot["id"]
        series = []
        try:
            series = fetch_statistics(token, plot, date_from, date_to)
        except Exception as e:
            print(f"[{plot_id}] statistics error: {e}")

        ndvi_img_rel = f"images/{plot_id}_ndvi.png"
        ndmi_img_rel = f"images/{plot_id}_ndmi.png"

        try:
            fetch_map_image(token, plot, NDVI_IMG_SCRIPT, date_from, date_to, ndvi_img_rel)
        except Exception as e:
            print(f"[{plot_id}] NDVI image error: {e}")

        try:
            fetch_map_image(token, plot, NDMI_IMG_SCRIPT, date_from, date_to, ndmi_img_rel)
        except Exception as e:
            print(f"[{plot_id}] NDMI image error: {e}")

        weather = None
        try:
            weather = fetch_weather(plot["lat"], plot["lon"])
        except Exception as e:
            print(f"[{plot_id}] weather error: {e}")

        latest = series[-1] if series else {"date": None, "ndvi": None, "ndmi": None}
        result["plots"].append({
            "id": plot_id,
            "name": plot["name"],
            "rai": plot["rai"],
            "lat": plot["lat"],
            "lon": plot["lon"],
            "latest": latest,
            "series": series,
            "images": {
                "ndvi": ndvi_img_rel,
                "ndmi": ndmi_img_rel,
            },
            "weather": weather,
        })

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print("Done! Saved data.json")


if __name__ == "__main__":
    main()
