"""Geocode a grandmaster's race history for map illustration."""
from __future__ import annotations

import re
import sys
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from event_geo import locate_race_name  # noqa: E402

DUV_TO_ATM = {
    "HKG": "HKG",
    "MAS": "MAS",
    "PHI": "PHI",
    "VIE": "VIE",
    "INA": "INA",
    "THA": "THA",
    "CHN": "CHN",
    "TPE": "TPE",
    "MYA": "MYA",
    "CAM": "CAM",
    "JPN": "JPN",
    "KOR": "KOR",
    "NEP": "NEP",
    "LAO": "LAO",
    "SGP": "SGP",
    "IND": "IND",
    "MGL": "MGL",
    "BAN": "BAN",
    "BRU": "BRU",
}

# Strong ATM race aliases (DUV label → search boost)
ATM_ALIASES: list[tuple[str, str]] = [
    (r"\bbutm\b|borneo ultra trail marathon", "BUTM"),
    (r"\btmbt\b|most beautiful thing", "Borneo TMBT"),
    (r"fish\s*n\s*sheep", "Ultra Fish n Sheep"),
    (r"\b9 dragons\b", "The 9 Dragons"),
    (r"\bhk168\b|\bhk\s*168\b", "HK168"),
    (r"\bkorea\s*50", "Korea 50"),
    (r"chiang rai", "Ultra Trail Chiang Rai"),
    (r"vietnam mountain marathon|\bvmm\b", "Vietnam Mountain Marathon"),
    (r"trail des gombak", "Trail des Gombak"),
    (r"\bpunisher\b", "The Punisher"),
    (r"ultimate trails of penang|buff epic.*penang", "Ultimate Trails of Penang"),
    (r"\bbtr\b", "BTR Challenge"),
    (r"\bsilabur\b", "Silabur Ultra Trail"),
    (r"dalat ultra", "Dalat Ultra Trail"),
    (r"sierra madre", "Sierra Madre Trail Ultra"),
    (r"lantau\s*(70|trail race)", "Lantau 70"),
    (r"\bkalaw\b", "Kalaw Ultra Trail Run"),
    (r"mu cang chai|\bmcc\b", "Mu Cang Chai Ultra Trail"),
    (r"\bbagtit\b", "Bagtit Ultra"),
    (r"bali ultra", "Bali Ultra Trail"),
    (r"kadamaian|\bkar\b", "KAR Ultra"),
    (r"dark 45", "Ferei Dark 45"),
    (r"sai kung", "UM de Sai Kung"),
    (r"angkor", "Angkor"),
]


def _col(row: Any, key: str, default: Any = None) -> Any:
    try:
        return row[key]
    except (KeyError, IndexError):
        return default


def _clean_finish_time(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    m = re.match(r"^(\d{1,2}:\d{2}:\d{2})(?:\.(\d+))?$", text)
    if m:
        frac = m.group(2) or ""
        if not frac or set(frac) <= {"0"} or float(f"0.{frac}") < 1e-3:
            return m.group(1)
        return f"{m.group(1)}.{frac.rstrip('0')}"
    if "." in text:
        head, frac = text.split(".", 1)
        if not frac or set(frac) <= {"0"}:
            return head
    return text


def _norm(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"\d+(?:\.\d+)?\s*(?:km|mi|miles?|k)\b", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(
        r"\b(km|ultra|trail|race|marathon|by|utmb|atm|the|of|and|run)\b",
        " ",
        s,
    )
    return re.sub(r"\s+", " ", s).strip()


def _tokens(s: str) -> set[str]:
    return set(_norm(s).split())


def _alias_boost(name: str) -> str:
    for pat, label in ATM_ALIASES:
        if re.search(pat, name or "", re.I):
            return f"{label} {name}"
    return name or ""


_GENERIC_TOKENS = {
    "100",
    "50",
    "70",
    "75",
    "80",
    "85",
    "110",
    "122",
    "168",
    "45",
    "hong",
    "kong",
    "malaysia",
    "philippines",
    "vietnam",
    "thailand",
    "indonesia",
    "japan",
    "korea",
    "nepal",
    "laos",
    "myanmar",
    "china",
    "taiwan",
    "singapore",
    "india",
    "mongolia",
    "borneo",
}


def match_score(duv_name: str, event_name: str, duv_cc: str, event_cc: str) -> float:
    atm = DUV_TO_ATM.get((duv_cc or "").upper(), (duv_cc or "").upper())
    if atm and event_cc and atm != event_cc:
        return 0.0
    left = _alias_boost(duv_name)
    nt, et = _tokens(left), _tokens(event_name)
    if not nt or not et:
        return 0.0
    inter = nt & et
    if not inter:
        return 0.0
    distinctive = inter - _GENERIC_TOKENS
    if not distinctive:
        return 0.0
    jacc = len(inter) / len(nt | et)
    ratio = SequenceMatcher(None, _norm(left), _norm(event_name)).ratio()
    score = 0.6 * ratio + 0.4 * jacc
    # Require at least one distinctive shared token and a real overlap signal
    if len(distinctive) == 1 and score < 0.72 and ratio < 0.7:
        return score * 0.85
    return score


def mapped_race(
    *,
    name: str,
    raced_on: str | None = None,
    distances: str = "",
    source: str = "",
    finish_time: str = "",
    total_points: str = "",
    url: str = "",
    country: str = "",
    country_code: str = "",
    region: str = "",
    locality: str = "",
    lat: float | None = None,
    lng: float | None = None,
    atm_event_id: int | None = None,
    season: int | None = None,
    calendar: str = "",
) -> dict:
    geo = locate_race_name(name, country_code)
    # Prefer explicit ATM event geography when present
    if country_code:
        geo["country_code"] = country_code
    if country:
        geo["country"] = country
    if region:
        geo["region"] = region
    if locality:
        geo["locality"] = locality
    # Always resolve coords from the best country/region we have
    resolved = locate_race_name(
        " ".join(filter(None, [name, geo.get("region") or region])),
        geo.get("country_code") or country_code,
    )
    if resolved.get("country"):
        geo["country"] = geo.get("country") or resolved["country"]
    if resolved.get("country_code"):
        geo["country_code"] = geo.get("country_code") or resolved["country_code"]
    if resolved.get("region"):
        # Prefer normalized admin name when locate improved it
        geo["region"] = resolved["region"]
    if lat is not None and lng is not None and not resolved.get("region"):
        geo["lat"], geo["lng"] = lat, lng
    else:
        geo["lat"] = resolved.get("lat") if resolved.get("lat") is not None else lat
        geo["lng"] = resolved.get("lng") if resolved.get("lng") is not None else lng

    place_bits = [geo.get("country") or "", geo.get("region") or ""]
    place = " · ".join(b for b in place_bits if b) or "—"
    return {
        "name": name,
        "label": name,
        "raced_on": raced_on,
        "distances": distances,
        "source": source,
        "finish_time": _clean_finish_time(finish_time),
        "total_points": total_points,
        "url": url,
        "place": place,
        "country": geo.get("country") or "",
        "country_code": geo.get("country_code") or "",
        "region": geo.get("region") or "",
        "locality": geo.get("locality") or "",
        "lat": geo.get("lat"),
        "lng": geo.get("lng"),
        "atm_event_id": atm_event_id,
        "season": season,
        "calendar": calendar,
    }


def _load_events(conn: Any) -> list[Any]:
    try:
        return list(conn.execute("SELECT * FROM events"))
    except Exception:
        return []


def _best_event(events: list[Any], name: str, country_code: str = "") -> tuple[Any | None, float]:
    best = None
    best_s = 0.0
    alias_labels = [label for pat, label in ATM_ALIASES if re.search(pat, name or "", re.I)]
    for e in events:
        s = match_score(name, e["name"], country_code, e["country_code"] or "")
        # Alias bridge: require distinctive alias tokens to appear on the ATM event
        ev_toks = _tokens(e["name"] or "")
        for label in alias_labels:
            label_toks = _tokens(label) - _GENERIC_TOKENS
            if not label_toks:
                continue
            hit = label_toks & ev_toks
            if label_toks <= ev_toks:
                s = max(s, 0.78)
            elif hit and len(hit) >= max(1, len(label_toks) - 1):
                s = max(s, 0.7)
        if s > best_s:
            best_s = s
            best = e
    return best, best_s


def _dedupe_key(name: str, raced_on: str | None) -> str:
    year = (raced_on or "")[:4]
    base = _norm(name)
    base = re.sub(r"\b\d+(?:\.\d+)?\b", " ", base)
    base = re.sub(r"\s+", " ", base).strip()
    return f"{base[:48]}|{year}"


def runner_mapped_races(conn: Any, row: Any) -> list[dict]:
    """Build geocoded ATM race list from profile, DUV↔events, RTS, last race."""
    mapped: list[dict] = []
    seen: set[str] = set()
    events = _load_events(conn)

    def add(item: dict) -> None:
        key = _dedupe_key(item.get("name") or "", item.get("raced_on"))
        if key in seen:
            return
        seen.add(key)
        mapped.append(item)

    # 1) Hall of Fame profile race lines (authoritative when present)
    for r in conn.execute(
        "SELECT raced_on, label FROM races WHERE runner_id = ? ORDER BY sort_key",
        (row["id"],),
    ):
        label = r["label"] or ""
        name = label.split(" - ", 1)[1].strip() if " - " in label else label
        ev, score = _best_event(events, name)
        if ev and score >= 0.5:
            add(
                mapped_race(
                    name=name or label,
                    raced_on=r["raced_on"],
                    source="profile",
                    country=ev["country"] or "",
                    country_code=ev["country_code"] or "",
                    region=ev["region"] or "",
                    locality=_col(ev, "locality") or "",
                    lat=_col(ev, "lat"),
                    lng=_col(ev, "lng"),
                    atm_event_id=ev["id"],
                    season=_col(ev, "season"),
                    calendar=ev["calendar"] or "",
                )
            )
        else:
            add(mapped_race(name=name or label, raced_on=r["raced_on"], source="profile"))

    # 2) DUV results matched to ATM calendar events (= GM-quest races)
    try:
        duv_rows = list(
            conn.execute(
                """
                SELECT duv_event_id, date_label, raced_on, name, country_code,
                       distances, finish_time
                FROM duv_results
                WHERE runner_id = ?
                ORDER BY raced_on, name
                """,
                (row["id"],),
            )
        )
    except Exception:
        duv_rows = []

    for r in duv_rows:
        name = r["name"] or ""
        cc = r["country_code"] or ""
        ev, score = _best_event(events, name, cc)
        alias_hit = any(re.search(p, name, re.I) for p, _ in ATM_ALIASES)
        atm_mark = bool(re.search(r"\bATM\b", name, re.I))
        # Prefer solid name+country matches; aliases need a real event hit
        ok = (
            score >= 0.62
            or (alias_hit and score >= 0.55)
            or (atm_mark and score >= 0.5)
        )
        if not ok or not ev:
            continue
        add(
            mapped_race(
                name=name,
                raced_on=r["raced_on"] or (str(r["date_label"]) if r["date_label"] else None),
                distances=r["distances"] or "",
                source="duv_atm",
                finish_time=r["finish_time"] or "",
                country=ev["country"] or "",
                country_code=ev["country_code"] or "",
                region=ev["region"] or "",
                locality=_col(ev, "locality") or "",
                lat=_col(ev, "lat"),
                lng=_col(ev, "lng"),
                atm_event_id=ev["id"],
                season=_col(ev, "season"),
                calendar=ev["calendar"] or "",
            )
        )

    # 3) RTS Asia Trail Master Series results
    rts_id = _col(row, "rts_runner_id")
    if rts_id:
        try:
            for r in conn.execute(
                """
                SELECT rr.finish_time, rr.total_points,
                       race.name AS race_name, race.year, race.distances, race.url
                FROM rts_results rr
                JOIN rts_races race ON race.rts_result_id = rr.rts_result_id
                WHERE rr.rts_runner_id = ?
                ORDER BY race.year, race.name
                """,
                (str(rts_id),),
            ):
                year = r["year"]
                name = r["race_name"] or ""
                ev, score = _best_event(events, name)
                if ev and score >= 0.45:
                    add(
                        mapped_race(
                            name=name,
                            raced_on=str(year) if year else None,
                            distances=r["distances"] or "",
                            source="rts",
                            finish_time=r["finish_time"] or "",
                            total_points=str(r["total_points"] or ""),
                            url=r["url"] or "",
                            country=ev["country"] or "",
                            country_code=ev["country_code"] or "",
                            region=ev["region"] or "",
                            locality=_col(ev, "locality") or "",
                            lat=_col(ev, "lat"),
                            lng=_col(ev, "lng"),
                            atm_event_id=ev["id"],
                            season=_col(ev, "season"),
                            calendar=ev["calendar"] or "",
                        )
                    )
                else:
                    add(
                        mapped_race(
                            name=name,
                            raced_on=str(year) if year else None,
                            distances=r["distances"] or "",
                            source="rts",
                            finish_time=r["finish_time"] or "",
                            total_points=str(r["total_points"] or ""),
                            url=r["url"] or "",
                        )
                    )
        except Exception:
            pass

    # 4) Last known race / graduation race
    last = (_col(row, "last_race") or "").strip()
    if last:
        last_name = {
            "MCC": "Mu Cang Chai Ultra Trail",
            "VMM": "Vietnam Mountain Marathon",
        }.get(last.upper(), last)
        ev, score = _best_event(events, last_name)
        if ev and score >= 0.45:
            add(
                mapped_race(
                    name=last_name,
                    raced_on=(_col(row, "graduated_on") or "")[:10] or None,
                    source="last_race",
                    country=ev["country"] or "",
                    country_code=ev["country_code"] or "",
                    region=ev["region"] or "",
                    locality=_col(ev, "locality") or "",
                    lat=_col(ev, "lat"),
                    lng=_col(ev, "lng"),
                    atm_event_id=ev["id"],
                    season=_col(ev, "season"),
                    calendar=ev["calendar"] or "",
                )
            )
        else:
            add(
                mapped_race(
                    name=last_name,
                    raced_on=(_col(row, "graduated_on") or "")[:10] or None,
                    source="last_race",
                )
            )

    mapped.sort(
        key=lambda x: (
            x.get("raced_on") or "9999",
            (x.get("name") or "").lower(),
        )
    )
    return mapped
