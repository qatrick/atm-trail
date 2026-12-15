"""Fix 4-star DUV mappings + rebuild GM race tallies for named runners.

Alfredo Tenajeros Reyes Jr → DUV 1855509
Trevor Lim Jyh Hann → DUV 884965
Yvette Chong Mi Chin → DUV 1100308 (+ alt 1184003)
Cecille Wael → recount qualifying ATM finishes from 2019 onward
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "grandmasters.db"
GM_JSON = ROOT / "data" / "gm_races.json"
CACHE = ROOT / "data" / "duv_matches.json"
UA = "Mozilla/5.0 (compatible; ATM-Grandmaster-Archive/1.0)"

# Manual DUV corrections (primary, alts, display name)
DUV_FIXES = {
    255: {  # Alfredo Tenajeros Reyes Jr
        "primary": "1855509",
        "alts": [],
        "duv_name": "Reyes, Alfredo",
    },
    64: {  # Trevor Lim Jyh Hann
        "primary": "884965",
        "alts": [],
        "duv_name": "Lim, Jyh-Hann (Trevor)",
    },
    216: {  # Yvette Chong Mi Chin
        "primary": "1100308",
        "alts": ["1184003"],
        "duv_name": "Chong, Mi-Chin",
    },
}

FAMILY_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"9\s*dragons|langkawi", re.I), "9dragons"),
    (re.compile(r"sierra\s*madre", re.I), "sierramadre"),
    (re.compile(r"\bpunisher\b", re.I), "punisher"),
    (re.compile(r"\bmt\.?\s*apo\b|\bmount\s*apo\b", re.I), "mtapo"),
    (re.compile(r"\bmantra\b", re.I), "mantra"),
    (re.compile(r"\bmmtf\b|malaysia\s*mountain\s*trail", re.I), "mmtf"),
    (re.compile(r"pacific\s*coast\s*mountain", re.I), "pcmttf"),
    (re.compile(r"chiang\s*rai", re.I), "chiangrai"),
    (re.compile(r"sta\.?\s*ines|santa\s*ines", re.I), "sta ines mountain"),
    (re.compile(r"santa\s*cruz|summits", re.I), "santa cruz summits"),
    (re.compile(r"matanao", re.I), "matanao mountain"),
    (re.compile(r"lam\s*dong", re.I), "lamdong"),
    (re.compile(r"\bvmm\b|vietnam\s*mountain\s*marathon|vietnam\s*trail\s*marathon", re.I), "vmm"),
    (re.compile(r"kadamaian|\bkar\s*ultra\b", re.I), "kadamaian"),
    (re.compile(r"\btmbt\b|most\s*beautiful\s*thing", re.I), "tmbt"),
    (re.compile(r"\bbutm\b|borneo\s*ultra\s*trail", re.I), "butm"),
    (re.compile(r"\bmuspo\b", re.I), "muspo"),
    (re.compile(r"danao", re.I), "danao city international"),
    (re.compile(r"cordillera", re.I), "cordillera mountain"),
    (re.compile(r"penang|utop", re.I), "penang"),
    (re.compile(r"gombak", re.I), "gombak"),
    (re.compile(r"silabur", re.I), "silabur"),
    (re.compile(r"bali\s*ultra", re.I), "baliultra"),
    (re.compile(r"lantau", re.I), "lantau"),
    (re.compile(r"fish\s*n\s*sheep", re.I), "fishnsheep"),
    (re.compile(r"\butsg\b|ultra\s*trail\s*singapore", re.I), "utsg"),
    (re.compile(r"prenn", re.I), "prenn summit"),
    (re.compile(r"deep\s*japan", re.I), "deepjapan"),
    (re.compile(r"\bizu\b", re.I), "izu"),
    (re.compile(r"koh\s*chang", re.I), "koh chang"),
    (re.compile(r"vietnam\s*jungle", re.I), "vietnam jungle"),
    (re.compile(r"merapoh|tmmt", re.I), "merapoh"),
    (re.compile(r"panoramic", re.I), "panoramic"),
    (re.compile(r"cameron", re.I), "cameron"),
    (re.compile(r"pahang\s*eco", re.I), "pahangeco"),
    (re.compile(r"\bbaling\b", re.I), "baling"),
    (re.compile(r"bagtit", re.I), "bagtit"),
    (re.compile(r"hardcore|hut\b", re.I), "hardcore"),
    (re.compile(r"pulag", re.I), "pulag"),
    (re.compile(r"camiguin", re.I), "camiguin"),
    (re.compile(r"marilog", re.I), "marilog"),
    (re.compile(r"siksorogo|lawu", re.I), "siksorogo"),
    (re.compile(r"simpur", re.I), "simpur"),
    (re.compile(r"\bbdutm\b", re.I), "bdutm"),
    (re.compile(r"chiang\s*mai|utcm", re.I), "chiangmai"),
]


def family_of(name: str) -> str:
    for pat, fam in FAMILY_PATTERNS:
        if pat.search(name or ""):
            return fam
    # fallback slug
    s = re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()
    return " ".join(s.split()[:3]) or "unknown"


def parse_km(dist: str) -> float | None:
    text = (dist or "").lower().replace(",", ".")
    if "mi" in text and "km" not in text.split("mi")[0][-3:]:
        m = re.search(r"([\d.]+)\s*mi", text)
        if m:
            return float(m.group(1)) * 1.60934
    # stage races like 142km/2stages
    m = re.search(r"([\d.]+)\s*km", text)
    if m:
        return float(m.group(1))
    m = re.search(r"([\d.]+)", text)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            return None
    return None


def qualifies(km: float | None, name: str = "") -> bool:
    if km is None:
        return False
    # ATM GM ultra threshold ≈ 70 km; keep known 50–69 exceptions when named
    if km >= 70:
        return True
    blob = (name or "").lower()
    if km >= 50 and any(
        k in blob
        for k in ("utsg", "singapore", "9 dragons", "50/50", "50-50", "lantau")
    ):
        return True
    return False


def fetch_duv(duv_id: str) -> list[dict]:
    from scrape_duv_results import fetch, parse_duv_html

    url = f"https://statistik.d-u-v.org/getresultperson.php?runner={duv_id}&language=EN"
    html = fetch(url)
    rows = parse_duv_html(html)
    for r in rows:
        r["duv_runner_id"] = duv_id
        r["url"] = url
    return rows


def load_events(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            """
            SELECT id, season, name, country_code, date_start, distances, results_url
            FROM events
            ORDER BY date_start
            """
        )
    )


def best_event_match(
    duv_row: dict, events: list[sqlite3.Row]
) -> tuple[sqlite3.Row | None, float]:
    name = duv_row.get("name") or ""
    cc = (duv_row.get("country_code") or "").upper()
    raced = duv_row.get("raced_on") or ""
    fam = family_of(name)
    best = None
    best_score = 0.0
    for ev in events:
        ev_cc = (ev["country_code"] or "").upper()
        # Require same country — ATM calendar is country-labeled
        if cc and ev_cc and cc != ev_cc:
            continue
        ev_name = ev["name"] or ""
        score = SequenceMatcher(None, name.lower(), ev_name.lower()).ratio()
        ev_fam = family_of(ev_name)
        same_family = fam != "unknown" and fam == ev_fam
        if same_family:
            score += 0.45
        stop = {
            "the",
            "ultra",
            "trail",
            "km",
            "run",
            "race",
            "and",
            "of",
            "by",
            "a",
            "marathon",
            "challenge",
            "borneo",
        }
        tokens = set(re.findall(r"[a-z0-9]+", name.lower())) - stop
        ev_tokens = set(re.findall(r"[a-z0-9]+", ev_name.lower())) - stop
        overlap = (
            len(tokens & ev_tokens) / max(1, len(tokens)) if tokens and ev_tokens else 0.0
        )
        score += 0.25 * overlap
        # Reject weak name overlap unless family already aligns
        if not same_family:
            if overlap < 0.34 and score < 0.85:
                continue
        # date proximity (same-family matches tolerate older editions)
        if raced and ev["date_start"] and len(raced) >= 4 and len(ev["date_start"]) >= 4:
            if len(raced) >= 7 and len(ev["date_start"]) >= 7 and raced[:7] == ev["date_start"][:7]:
                score += 0.25
            elif raced[:4] == ev["date_start"][:4]:
                score += 0.08
            elif not same_family:
                try:
                    dy = abs(int(raced[:4]) - int(ev["date_start"][:4]))
                    if dy >= 2:
                        score -= 0.45
                    elif dy == 1:
                        score -= 0.15
                except ValueError:
                    pass
        if score > best_score:
            best_score = score
            best = ev
    # Known race-series matches can clear a lower bar
    if best is not None and family_of(name) == family_of(best["name"] or "") and family_of(name) != "unknown":
        if best_score >= 0.55:
            return best, best_score
    if best_score < 0.68:
        return None, best_score
    return best, best_score


def build_gm_rows(duv_rows: list[dict], events: list[sqlite3.Row]) -> list[dict]:
    matched: list[dict] = []
    for d in duv_rows:
        ev, score = best_event_match(d, events)
        if not ev:
            continue
        km = parse_km(d.get("distances") or "") or parse_km(ev["distances"] or "")
        fam = family_of(ev["name"] or d.get("name") or "")
        q = qualifies(km, ev["name"] or d.get("name") or "")
        abroad = (d.get("country_code") or "").upper() not in ("",)
        # abroad vs runner nationality applied later
        matched.append(
            {
                "event_id": ev["id"],
                "date_start": d.get("raced_on") or ev["date_start"] or "",
                "event_name": ev["name"],
                "country_code": (d.get("country_code") or ev["country_code"] or ""),
                "distance_km": km,
                "finish_time": d.get("finish_time") or "",
                "family": fam,
                "qualifies": q,
                "match_score": round(score * 100, 1),
                "results_url": ev["results_url"] or d.get("url") or "",
                "duv_name": d.get("name") or "",
            }
        )
    # de-dupe same event+date
    seen = set()
    uniq = []
    for m in sorted(matched, key=lambda x: x["date_start"] or "9999"):
        key = (m["event_id"], m["date_start"][:10], m["family"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(m)
    return uniq


def apply_counts(rows: list[dict], runner_country: str, quest_from: str | None = None) -> dict:
    """Mark counts / before_quest. Quest starts at first qualifying finish (or quest_from)."""
    rows = sorted(rows, key=lambda x: x.get("date_start") or "9999")
    if quest_from is None:
        first_q = next((r for r in rows if r.get("qualifies")), None)
        quest_from = (first_q or {}).get("date_start") or ""
    used_families: set[str] = set()
    count_idx = 0
    out = []
    for r in rows:
        item = dict(r)
        before = bool(
            quest_from
            and item.get("date_start")
            and item["date_start"][:10] < quest_from[:10]
        )
        item["before_quest"] = before
        item["abroad"] = (item.get("country_code") or "").upper() != (
            runner_country or ""
        ).upper()
        notes = []
        counts = False
        if not item.get("qualifies"):
            notes.append("distance below GM threshold")
        elif before:
            notes.append(f"exception — before quest start ({quest_from[:10]})")
        elif item["family"] in used_families:
            notes.append("repeat event (no 2nd point)")
        else:
            counts = True
            count_idx += 1
            used_families.add(item["family"])
        item["counts"] = counts
        item["count_index"] = count_idx if counts else None
        item["notes"] = "; ".join(notes)
        # drop helper
        item.pop("duv_name", None)
        out.append(item)
    exceptions = sum(1 for r in out if not r["counts"])
    return {
        "quest_started_on": quest_from[:10] if quest_from else "",
        "gm_counted": count_idx,
        "gm_exceptions": exceptions,
        "gm_races": out,
    }


def recount_cecille(item: dict) -> dict:
    """Keep Cecille's matched races; start quest in 2019 at first qualifier."""
    rows = []
    for g in item.get("gm_races") or []:
        rows.append(
            {
                "event_id": g.get("event_id"),
                "date_start": g.get("date_start") or "",
                "event_name": g.get("event_name") or "",
                "country_code": g.get("country_code") or "",
                "distance_km": g.get("distance_km"),
                "finish_time": g.get("finish_time") or "",
                "family": g.get("family") or family_of(g.get("event_name") or ""),
                "qualifies": bool(g.get("qualifies")),
                "match_score": g.get("match_score"),
                "results_url": g.get("results_url") or "",
            }
        )
    # Force qualifies from distance when missing
    for r in rows:
        if r["qualifies"] is False and r.get("distance_km"):
            r["qualifies"] = qualifies(r["distance_km"], r["event_name"])
    first_q = next(
        (
            r
            for r in sorted(rows, key=lambda x: x["date_start"])
            if r["qualifies"] and (r["date_start"] or "") >= "2019-01-01"
        ),
        None,
    )
    quest = (first_q or {}).get("date_start") or "2019-04-13"
    rebuilt = apply_counts(rows, "PHI", quest_from=quest)
    rebuilt["runner_id"] = item["runner_id"]
    return rebuilt


def update_duv_ids(conn: sqlite3.Connection) -> None:
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    for rid, fix in DUV_FIXES.items():
        primary = fix["primary"]
        url = f"https://statistik.d-u-v.org/getresultperson.php?runner={primary}"
        alts = fix.get("alts") or []
        conn.execute(
            """
            UPDATE runners
            SET duv_runner_id=?, duv_url=?, duv_match_status=?, duv_match_score=?,
                duv_name=?, duv_alt_runner_ids=?
            WHERE id=?
            """,
            (
                primary,
                url,
                "manual",
                999,
                fix.get("duv_name") or "",
                json.dumps(alts) if alts else None,
                rid,
            ),
        )
        row = conn.execute(
            "SELECT name, country FROM runners WHERE id=?", (rid,)
        ).fetchone()
        cache[str(rid)] = {
            **(cache.get(str(rid)) or {}),
            "atm_name": row["name"] if row else "",
            "duv_runner_id": primary,
            "duv_url": url,
            "duv_name": fix.get("duv_name"),
            "duv_alt_runner_ids": alts,
            "status": "manual",
            "score": 999,
        }
        print(f"DUV {rid} {row['name'] if row else '?'} -> {primary} alts={alts}")
    conn.commit()
    CACHE.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))

    conn = sqlite3.connect(DB, timeout=120)
    conn.row_factory = sqlite3.Row
    update_duv_ids(conn)
    events = load_events(conn)

    payload = json.loads(GM_JSON.read_text(encoding="utf-8"))
    by_id = {item["runner_id"]: item for item in payload}

    # Cecille recount
    if 164 in by_id:
        by_id[164] = recount_cecille(by_id[164])
        print(
            f"Cecille recount: quest={by_id[164]['quest_started_on']} "
            f"counted={by_id[164]['gm_counted']} exc={by_id[164]['gm_exceptions']}"
        )

    # Snapshot prior rows (e.g. Hall of Fame) before rebuild
    prior = {rid: json.loads(json.dumps(by_id[rid])) for rid in DUV_FIXES if rid in by_id}

    # Rebuild Alfredo / Trevor / Yvette from DUV
    for rid, fix in DUV_FIXES.items():
        row = conn.execute(
            "SELECT id, name, country FROM runners WHERE id=?", (rid,)
        ).fetchone()
        if not row:
            print("missing runner", rid)
            continue
        all_duv: list[dict] = []
        ids = [fix["primary"], *(fix.get("alts") or [])]
        for did in ids:
            print(f"scrape DUV {did} for {row['name']}…")
            try:
                all_duv.extend(fetch_duv(did))
                time.sleep(0.4)
            except Exception as exc:
                print(f"  FAIL {did}: {exc}")
        # de-dupe by duv_event_id
        seen = set()
        uniq_duv = []
        for d in all_duv:
            key = d.get("duv_event_id") or (d.get("name"), d.get("raced_on"))
            if key in seen:
                continue
            seen.add(key)
            uniq_duv.append(d)
        matched = build_gm_rows(uniq_duv, events)

        # Keep prior Hall-of-Fame / manual rows when DUV couldn't map that family
        prior_item = prior.get(rid) or {}
        matched_fams = {m["family"] for m in matched}
        for g in prior_item.get("gm_races") or []:
            fam = g.get("family") or family_of(g.get("event_name") or "")
            if fam in matched_fams:
                continue
            if not (g.get("notes") or "").startswith("from ATM Hall of Fame"):
                # still keep unique qualifying prior rows missing from DUV match
                if not g.get("qualifies") and not g.get("counts"):
                    continue
            matched.append(
                {
                    "event_id": g.get("event_id"),
                    "date_start": g.get("date_start") or "",
                    "event_name": g.get("event_name") or "",
                    "country_code": g.get("country_code") or "",
                    "distance_km": g.get("distance_km"),
                    "finish_time": g.get("finish_time") or "",
                    "family": fam,
                    "qualifies": bool(g.get("qualifies", True)),
                    "match_score": g.get("match_score") or 200,
                    "results_url": g.get("results_url") or "",
                }
            )

        rebuilt = apply_counts(matched, row["country"])
        rebuilt["runner_id"] = rid
        rebuilt["duv_alt_runner_ids"] = fix.get("alts") or []
        rebuilt["duv_runner_ids"] = [fix["primary"], *(fix.get("alts") or [])]
        by_id[rid] = rebuilt
        print(
            f"{row['name']}: duv={len(uniq_duv)} matched={len(matched)} "
            f"quest={rebuilt['quest_started_on']} counted={rebuilt['gm_counted']} "
            f"exc={rebuilt['gm_exceptions']}"
        )
        for g in rebuilt["gm_races"]:
            flag = "✓" if g["counts"] else "·"
            print(
                f"  {flag} {g['date_start']} {g['event_name'][:42]:42} "
                f"{g.get('distance_km')} {g.get('notes','')[:40]}"
            )

    # write back preserving other runners order
    out = []
    seen_ids = set()
    for item in payload:
        rid = item["runner_id"]
        out.append(by_id.get(rid, item))
        seen_ids.add(rid)
    for rid, item in by_id.items():
        if rid not in seen_ids:
            out.append(item)
    GM_JSON.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {GM_JSON}")
    conn.close()


if __name__ == "__main__":
    main()
