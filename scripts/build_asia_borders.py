"""Build compact Asia country + state/province border GeoJSON for the map UI."""
from __future__ import annotations

import json
import unicodedata
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_COUNTRY = ROOT / "app" / "static" / "asia-borders.json"
OUT_ADMIN = ROOT / "app" / "static" / "asia-admin1.json"
CACHE = Path("/tmp/atm-geo")

COUNTRY_URL = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
    "master/geojson/ne_110m_admin_0_countries.geojson"
)
ADMIN_URL = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
    "master/geojson/ne_10m_admin_1_states_provinces.geojson"
)

COUNTRY_ATM = {
    "IDN": "INA",
    "KHM": "CAM",
    "THA": "THA",
    "LAO": "LAO",
    "MMR": "MYA",
    "VNM": "VIE",
    "KOR": "KOR",
    "MNG": "MGL",
    "IND": "IND",
    "BGD": "BAN",
    "BTN": "BHU",
    "NPL": "NEP",
    "CHN": "CHN",
    "TWN": "TPE",
    "PHL": "PHI",
    "MYS": "MAS",
    "BRN": "BRU",
    "JPN": "JPN",
    "SGP": "SGP",
    "HKG": "HKG",
    "PRK": "PRK",
    "TLS": "TLS",
    "LKA": "SRI",
}

# Admin1 only for countries where ATM races commonly sit
ADMIN_CORE = {
    "Indonesia": "INA",
    "Thailand": "THA",
    "Laos": "LAO",
    "Myanmar": "MYA",
    "Vietnam": "VIE",
    "South Korea": "KOR",
    "Mongolia": "MGL",
    "Nepal": "NEP",
    "Philippines": "PHI",
    "Malaysia": "MAS",
    "Brunei": "BRU",
    "Japan": "JPN",
    "Hong Kong S.A.R.": "HKG",
    "Bangladesh": "BAN",
    "India": "IND",
}

ADMIN_NAME_ALIASES = {
    "Pulau Pinang": "Penang",
    "Lâm Đồng": "Lam Dong",
    "Yên Bái": "Yen Bai",
    "Lào Cai": "Lao Cai",
    "Sơn La": "Son La",
    "Hòa Bình": "Hoa Binh",
    "Ninh Bình": "Ninh Binh",
    "Thanh Hóa": "Thanh Hoa",
    "Hà Giang": "Ha Giang",
    "Quảng Ninh": "Quang Ninh",
    "Hà Nội": "Hanoi",
    "Hồ Chí Minh city": "Ho Chi Minh",
    "Louangphabang": "Luang Prabang",
    "Viangchan": "Vientiane",
    "Vientiane [prefecture]": "Vientiane",
    "Hyōgo": "Hyogo",
    "Hokkaidō": "Hokkaido",
    "Islands": "Lantau",
}


def strip_diacritics(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)
    )


def fetch_json(url: str, cache: Path) -> dict:
    CACHE.mkdir(exist_ok=True)
    if cache.exists() and cache.stat().st_size > 1000:
        print(f"  cache hit {cache.name}")
        return json.loads(cache.read_text(encoding="utf-8"))
    print(f"  download {url}")
    urllib.request.urlretrieve(url, cache)
    return json.loads(cache.read_text(encoding="utf-8"))


def simplify_ring(ring: list, step: int) -> list:
    if len(ring) <= 8:
        return [[round(p[0], 3), round(p[1], 3)] for p in ring]
    out = ring[::step]
    if out[-1] != ring[-1]:
        out.append(ring[-1])
    return [[round(p[0], 3), round(p[1], 3)] for p in out]


def simplify_geom(geom: dict, step: int) -> dict:
    t = geom["type"]
    if t == "Polygon":
        # exterior only
        return {
            "type": "Polygon",
            "coordinates": [simplify_ring(geom["coordinates"][0], step)],
        }
    if t == "MultiPolygon":
        return {
            "type": "MultiPolygon",
            "coordinates": [
                [simplify_ring(poly[0], step)] for poly in geom["coordinates"]
            ],
        }
    return geom


def geom_in_frame(geom: dict) -> bool:
    coords: list = []
    if geom["type"] == "Polygon":
        coords = geom["coordinates"][0]
    elif geom["type"] == "MultiPolygon":
        for poly in geom["coordinates"]:
            coords.extend(poly[0])
    for lon, lat in coords:
        if 72 <= lon <= 146 and -12 <= lat <= 52:
            return True
    return False


def phi_island_group(region: str | None, name: str) -> str:
    blob = f"{region or ''} {name or ''}".lower()
    mindanao_keys = (
        "mindanao",
        "davao",
        "soccsksargen",
        "zamboanga",
        "caraga",
        "dinagat",
        "bangsamoro",
        "armm",
    )
    if any(k in blob for k in mindanao_keys):
        return "Mindanao"
    if "visayas" in blob:
        return "Visayas"
    luzon_keys = (
        "luzon",
        "cordillera",
        "ilocos",
        "cagayan",
        "bicol",
        "mimaropa",
        "calabarzon",
        "national capital",
    )
    if any(k in blob for k in luzon_keys):
        return "Luzon"
    return ""


def build_countries(src: dict) -> dict:
    features = []
    want = set(COUNTRY_ATM)
    for f in src["features"]:
        a3 = f["properties"].get("ADM0_A3")
        name = f["properties"].get("NAME")
        if a3 not in want:
            continue
        if a3 in {"AUS", "RUS", "SAU"}:
            continue
        if not geom_in_frame(f["geometry"]):
            continue
        g = simplify_geom(f["geometry"], step=2)
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "name": name,
                    "iso_a3": a3,
                    "atm": COUNTRY_ATM.get(a3, a3),
                    "kind": "country",
                },
                "geometry": g,
            }
        )
    extras = [
        ("Hong Kong", "HKG", "HKG", 114.05, 22.15, 114.30, 22.45),
        ("Singapore", "SGP", "SGP", 103.6, 1.15, 104.05, 1.48),
    ]
    for name, a3, atm, lon0, lat0, lon1, lat1 in extras:
        if any(x["properties"]["atm"] == atm for x in features):
            continue
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "name": name,
                    "iso_a3": a3,
                    "atm": atm,
                    "kind": "country",
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [lon0, lat0],
                            [lon1, lat0],
                            [lon1, lat1],
                            [lon0, lat1],
                            [lon0, lat0],
                        ]
                    ],
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


def build_admin1(src: dict) -> dict:
    phi_groups: dict[str, list] = defaultdict(list)
    features: list[dict] = []
    for f in src["features"]:
        admin = f["properties"].get("admin")
        if admin not in ADMIN_CORE:
            continue
        if not geom_in_frame(f["geometry"]):
            continue
        atm = ADMIN_CORE[admin]
        name = f["properties"].get("name") or ""
        if atm == "HKG" and name not in {
            "Islands",
            "Sai Kung",
            "Tai Po",
            "North",
            "Yuen Long",
        }:
            continue
        if atm == "IND" and name not in {
            "Karnataka",
            "Uttarakhand",
            "Himachal Pradesh",
            "Maharashtra",
        }:
            continue
        if atm == "PHI":
            island = phi_island_group(f["properties"].get("region"), name)
            if island:
                phi_groups[island].append(f["geometry"])
            continue

        alias = ADMIN_NAME_ALIASES.get(name, name)
        ascii_name = strip_diacritics(alias).strip() or alias
        g = simplify_geom(f["geometry"], step=10)
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "name": ascii_name,
                    "name_ne": name,
                    "name_ascii": ascii_name,
                    "atm": atm,
                    "island": "",
                    "kind": "admin1",
                },
                "geometry": g,
            }
        )

    def gather(geom: dict) -> list:
        if geom["type"] == "Polygon":
            return [geom["coordinates"]]
        if geom["type"] == "MultiPolygon":
            return list(geom["coordinates"])
        return []

    for island, geoms in phi_groups.items():
        polys: list = []
        for g in geoms:
            polys.extend(gather(g))
        simp = []
        for poly in polys:
            sg = simplify_geom({"type": "Polygon", "coordinates": [poly[0]]}, step=12)
            simp.append(sg["coordinates"])
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "name": island,
                    "name_ne": island,
                    "name_ascii": island,
                    "atm": "PHI",
                    "island": island,
                    "kind": "admin1",
                },
                "geometry": {"type": "MultiPolygon", "coordinates": simp},
            }
        )
    return {"type": "FeatureCollection", "features": features}


def main() -> None:
    countries = fetch_json(COUNTRY_URL, CACHE / "ne_110m_admin_0_countries.geojson")
    admin = fetch_json(ADMIN_URL, CACHE / "ne_10m_admin_1_states_provinces.geojson")
    country_fc = build_countries(countries)
    admin_fc = build_admin1(admin)
    OUT_COUNTRY.write_text(
        json.dumps(country_fc, separators=(",", ":")), encoding="utf-8"
    )
    OUT_ADMIN.write_text(json.dumps(admin_fc, separators=(",", ":")), encoding="utf-8")
    print(
        f"countries {len(country_fc['features'])} -> {OUT_COUNTRY} "
        f"({OUT_COUNTRY.stat().st_size // 1024} KB)"
    )
    print(
        f"admin1 {len(admin_fc['features'])} -> {OUT_ADMIN} "
        f"({OUT_ADMIN.stat().st_size // 1024} KB)"
    )


if __name__ == "__main__":
    main()
