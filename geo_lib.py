import json
import os
import re
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
KEYS_FILE = os.path.join(HERE, "geo_keys.json")
UA = "ponb-local-assistant/1.0 (personal non-commercial use)"

GEO_HINTS = (
    "где находится", "где находиться", "адрес", "как доехать", "как добраться",
    "маршрут", "координаты", "на карте", "покажи на карте", "найди на карте",
    "2гис", "2 гис", "2gis", "яндекс карт", "яндекс.карт", "яндекс карты",
    "поблизости", "рядом со мной", "расстояние между", "сколько ехать",
    "сколько идти", "геолокац",
)

ROUTE_RE = re.compile(r"(?:от|из)\s+(.+?)\s+(?:до|в)\s+(.+?)(?:\?|$|\.|!|—| - )", re.I)


def _load_keys():
    try:
        with open(KEYS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _http_json(url, headers=None, timeout=15):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def looks_like_geo(text):
    t = (text or "").lower()
    return any(h in t for h in GEO_HINTS)


def _osm_search(query, limit=5):
    params = {
        "q": query, "format": "jsonv2", "limit": str(limit),
        "accept-language": "ru", "addressdetails": "1",
    }
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(params)
    data = _http_json(url)
    out = []
    for item in data or []:
        out.append({
            "name": item.get("name") or (item.get("display_name") or "").split(",")[0],
            "address": item.get("display_name") or "",
            "lat": float(item["lat"]), "lon": float(item["lon"]),
            "source": "OpenStreetMap",
        })
    return out


def _yandex_geocode(query, key, limit=5):
    params = {"apikey": key, "geocode": query, "format": "json", "lang": "ru_RU", "results": limit}
    url = "https://geocode-maps.yandex.ru/1.x/?" + urllib.parse.urlencode(params)
    data = _http_json(url)
    members = data.get("response", {}).get("GeoObjectCollection", {}).get("featureMember", [])
    out = []
    for m in members or []:
        g = m.get("GeoObject", {})
        pos = (g.get("Point", {}) or {}).get("pos", "").split()
        if len(pos) != 2:
            continue
        meta = g.get("metaDataProperty", {}).get("GeocoderMetaData", {})
        addr = meta.get("Address", {}).get("formatted", "") or g.get("description", "")
        out.append({
            "name": g.get("name", ""), "address": addr,
            "lat": float(pos[1]), "lon": float(pos[0]), "source": "Яндекс Карты",
        })
    return out


def _2gis_search(query, key, limit=5):
    params = {"q": query, "key": key, "page_size": limit, "locale": "ru_RU",
              "fields": "items.point,items.address_name,items.full_name"}
    url = "https://catalog.api.2gis.ru/3.0/items?" + urllib.parse.urlencode(params)
    data = _http_json(url)
    items = (data.get("result") or {}).get("items") or []
    out = []
    for it in items:
        pt = it.get("point") or {}
        if "lat" not in pt or "lon" not in pt:
            continue
        out.append({
            "name": it.get("name", ""), "address": it.get("full_name") or it.get("address_name") or "",
            "lat": float(pt["lat"]), "lon": float(pt["lon"]), "source": "2GIS",
        })
    return out


def search(query, limit=5):
    keys = _load_keys()
    res = []
    if keys.get("2gis_api_key"):
        try:
            res = _2gis_search(query, keys["2gis_api_key"], limit)
        except Exception:
            res = []
    if not res and keys.get("yandex_api_key"):
        try:
            res = _yandex_geocode(query, keys["yandex_api_key"], limit)
        except Exception:
            res = []
    if not res:
        try:
            res = _osm_search(query, limit)
        except Exception:
            res = []
    return res


def map_links(query, lat=None, lon=None):
    q = urllib.parse.quote(query or "")
    links = {
        "yandex": "https://yandex.ru/maps/?text=" + q,
        "2gis": "https://2gis.ru/search/" + q,
        "osm": "https://www.openstreetmap.org/search?query=" + q,
    }
    if lat is not None and lon is not None:
        links["yandex"] = "https://yandex.ru/maps/?ll=%f%%2C%f&z=16&pt=%f,%f" % (lon, lat, lon, lat)
        links["osm"] = "https://www.openstreetmap.org/?mlat=%f&mlon=%f#map=16/%f/%f" % (lat, lon, lat, lon)
    return links


def route(a, b):
    ra = search(a, limit=1)
    rb = search(b, limit=1)
    if not ra or not rb:
        return None
    p1, p2 = ra[0], rb[0]
    url = "https://router.project-osrm.org/route/v1/driving/%f,%f;%f,%f?overview=false" % (
        p1["lon"], p1["lat"], p2["lon"], p2["lat"])
    data = _http_json(url)
    routes = data.get("routes") or []
    if not routes:
        return None
    r = routes[0]
    return {
        "from": p1, "to": p2,
        "distance_km": round(r.get("distance", 0) / 1000.0, 1),
        "duration_min": round(r.get("duration", 0) / 60.0),
    }


def _extract_query(text):
    t = (text or "").strip()
    t = re.sub(r"(?i)^(покажи|найди|расскажи|подскажи)?\s*(на карте|на картах|на карту)?", "", t).strip()
    t = re.sub(r"(?i)(где находится|где находиться|как доехать до|как доехать|как добраться до|"
               r"как добраться|покажи на карте|найди на карте|что находится по адресу|"
               r"координаты|адрес|2гис|2 гис|2gis|яндекс карты|яндекс карт|что такое)[:]?\s*", " ", t)
    t = re.split(r"[?!]", t)[0].strip(" .!,")
    t = re.sub(r"(?i)\b(коротко|кратко|с координатами|пожалуйста|please|поподробнее|подробно)\b", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .,-!")
    return t


def format_results(query, results):
    lines = []
    for i, r in enumerate(results, 1):
        links = map_links(r["name"] or query, r["lat"], r["lon"])
        lines.append("%d. %s — %s [%s]" % (i, r["name"], r["address"], r["source"]))
        lines.append("   координаты: %.6f, %.6f" % (r["lat"], r["lon"]))
        lines.append("   Яндекс Карты: " + links["yandex"])
        lines.append("   2ГИС: " + links["2gis"])
        lines.append("   OSM: " + links["osm"])
    return "\n".join(lines)


def format_text(query):
    q = _extract_query(query) or query
    res = search(q, limit=3)
    lines = ["Поиск: " + q]
    if res:
        lines.append(format_results(q, res))
    else:
        lines.append("Ничего не найдено (или сервис недоступен).")
    links = map_links(q)
    lines.append("Открыть на картах: Яндекс " + links["yandex"] + " | 2ГИС " + links["2gis"] + " | OSM " + links["osm"])
    keys = _load_keys()
    if not keys.get("2gis_api_key") and not keys.get("yandex_api_key"):
        lines.append("(Данные OpenStreetMap. Для 2ГИС/Яндекс Карт API нужны бесплатные ключи в geo_keys.json.)")
    return "\n".join(lines)


def geo_note(text, limit=3):
    if not looks_like_geo(text):
        return ""
    lines = ["[Гео-данные из поиска (используй их в ответе, укажи координаты и ссылки на карты):]"]
    m = ROUTE_RE.search(text or "")
    if m and any(k in (text or "").lower() for k in ("маршрут", "доехать", "добраться", "расстоян", "сколько ехать", "сколько идти")):
        r = route(m.group(1).strip(), m.group(2).strip())
        if r:
            lines.append("Маршрут: %s -> %s" % (r["from"]["name"], r["to"]["name"]))
            lines.append("Расстояние: %.1f км, время в пути на авто: ~%d мин" % (r["distance_km"], r["duration_min"]))
            lines.append("Яндекс Карты маршрут: https://yandex.ru/maps/?rtext=%.6f,%.6f~%.6f,%.6f&rtt=auto" % (
                r["from"]["lat"], r["from"]["lon"], r["to"]["lat"], r["to"]["lon"]))
            return "\n".join(lines)
    q = _extract_query(text)
    if len(q) < 2:
        return ""
    time.sleep(0.2)
    res = search(q, limit=limit)
    if res:
        lines.append(format_results(q, res))
    else:
        links = map_links(q)
        lines.append("Поиск не дал результатов. Ссылки: Яндекс " + links["yandex"] + " | 2ГИС " + links["2gis"])
    return "\n".join(lines)
