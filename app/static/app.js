const els = {
  search: document.getElementById("search"),
  stars: document.getElementById("stars"),
  country: document.getElementById("country"),
  hasProfile: document.getElementById("hasProfile"),
  eventSearch: document.getElementById("eventSearch"),
  eventSource: document.getElementById("eventSource"),
  eventSeason: document.getElementById("eventSeason"),
  eventYear: document.getElementById("eventYear"),
  eventCalendar: document.getElementById("eventCalendar"),
  eventCountry: document.getElementById("eventCountry"),
  eventSeasonWrap: document.getElementById("eventSeasonWrap"),
  eventYearWrap: document.getElementById("eventYearWrap"),
  eventCalendarWrap: document.getElementById("eventCalendarWrap"),
  eventCountryWrap: document.getElementById("eventCountryWrap"),
  mapControls: document.getElementById("mapControls"),
  mapCountry: document.getElementById("mapCountry"),
  mapScoredOnly: document.getElementById("mapScoredOnly"),
  runnerControls: document.getElementById("runnerControls"),
  eventControls: document.getElementById("eventControls"),
  pageTitle: document.getElementById("pageTitle"),
  pageLede: document.getElementById("pageLede"),
  tabRunners: document.getElementById("tabRunners"),
  tabEvents: document.getElementById("tabEvents"),
  tabMaps: document.getElementById("tabMaps"),
  stats: document.getElementById("stats"),
  grid: document.getElementById("grid"),
  drawer: document.getElementById("drawer"),
  drawerBody: document.getElementById("drawerBody"),
};

let debounceTimer = null;
let view = "runners";
let metaCache = null;
let eventRows = [];
let eventSort = { key: "date_sort", dir: "asc" };
let eventMetaFilled = { countries: false, years: false };

/** Static JSON mode: body[data-static="1"], or auto when /api is down (hosted without SQLite). */
function isStaticMode() {
  return document.body?.dataset?.static === "1";
}
const staticCache = {
  runners: null,
  events: null,
  rts: null,
  geoRunners: {},
};

async function preferStaticIfApiDown() {
  if (isStaticMode()) return;
  try {
    const res = await fetch("/api/meta", { cache: "no-store" });
    if (!res.ok) throw new Error(`api ${res.status}`);
  } catch {
    document.body.dataset.static = "1";
  }
}

/** Stable pin colors for runners on nationality maps. */
const RUNNER_PIN_PALETTE = [
  "#c45c3e",
  "#1a7a6d",
  "#2a5f9e",
  "#c4892a",
  "#8b4a6b",
  "#3d8b4f",
  "#b85c38",
  "#4a7c8b",
];

async function loadStaticJson(name) {
  const res = await fetch(`/data/${name}.json`);
  if (!res.ok) throw new Error(`missing /data/${name}.json`);
  return res.json();
}

async function ensureStaticRunners() {
  if (!staticCache.runners) {
    staticCache.runners = await loadStaticJson("runners");
  }
  return staticCache.runners;
}

async function ensureStaticEvents() {
  if (!staticCache.events) {
    staticCache.events = await loadStaticJson("events");
  }
  return staticCache.events;
}

async function ensureStaticRts() {
  if (!staticCache.rts) {
    staticCache.rts = await loadStaticJson("rts-races");
  }
  return staticCache.rts;
}

function safeHttpUrl(url) {
  const raw = String(url || "").trim();
  if (!/^https?:\/\//i.test(raw)) return "";
  return raw;
}

function starText(n) {
  return "★".repeat(n);
}

function genderLabel(g) {
  if (!g) return "";
  return g.toUpperCase() === "F" ? "female" : "male";
}

function stBadge(status) {
  const st = String(status || "");
  if (st === "suspect") return "DUV!";
  if (st.startsWith("guess") || st === "review" || st === "ambiguous_close") return "DUV?";
  return "DUV";
}

function escapeHtml(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function cardHtml(r, index) {
  const delay = Math.min(index * 18, 240);
  const profileBadge = r.has_profile
    ? `<span class="badge profile">Race profile</span>`
    : "";
  const rtsBadge =
    r.rts_url && String(r.rts_match_status || "").match(/^(seed|auto)/)
      ? `<span class="badge profile">RTS</span>`
      : "";
  const duvBadge = r.duv_url
    ? `<span class="badge profile">${stBadge(r.duv_match_status)}</span>`
    : "";
  const last = r.last_race
    ? `<span class="badge">LKR ${escapeHtml(r.last_race)}</span>`
    : "";
  return `
    <button class="card" type="button" data-kind="runner" data-id="${r.id}" style="animation-delay:${delay}ms">
      <div class="card-top">
        <h2 class="name">${escapeHtml(r.name)}</h2>
        <div class="stars s${r.stars}" aria-label="${r.stars} star">${starText(r.stars)}</div>
      </div>
      <p class="meta">${r.flag || ""} ${escapeHtml(r.country)} · ${genderLabel(r.gender)}</p>
      <p class="details">${r.points} GM points<br>Graduation: ${escapeHtml(r.graduated_label || "—")}</p>
      <div class="badges">${rtsBadge}${duvBadge}${profileBadge}${last}</div>
    </button>
  `;
}

function calendarLabel(cal) {
  if (cal === "championship") return "Champ";
  if (cal === "grandmaster") return "GM";
  if (cal === "candidate") return "Candidate";
  if (cal === "rts") return "RTS";
  return cal || "";
}

function placeLabel(e) {
  const country = e.country || e.country_code || "";
  const admin = e.region || "";
  const locality = e.locality || "";
  if (admin && locality) return `${country} · ${admin} · ${locality}`;
  if (admin) return `${country} · ${admin}`;
  if (locality) return `${country} · ${locality}`;
  return country || "—";
}

function atmToRow(e) {
  const links = [];
  if (e.announcement_url) links.push({ label: "A", url: e.announcement_url });
  if (e.report_url) links.push({ label: "R", url: e.report_url });
  if (e.results_url) links.push({ label: "Res", url: e.results_url });
  return {
    source: "atm",
    id: e.id,
    date_label: e.date_label || e.date_start || "TBC",
    date_sort: e.date_start || e.date_label || "",
    season: e.season ?? "",
    season_label: e.season != null ? `S${e.season}` : "—",
    name: e.name || "",
    place: placeLabel(e),
    country: e.country || "",
    country_code: e.country_code || "",
    region: e.region || "",
    locality: e.locality || "",
    lat: e.lat,
    lng: e.lng,
    distances: e.distances || "",
    calendar: e.calendar || "",
    status: e.status || "",
    finisher_count: null,
    links,
  };
}

function rtsToRow(r) {
  const years = r.years?.length ? r.years : r.year != null ? [r.year] : [];
  const year = years.length ? Math.max(...years) : null;
  const links = [];
  if (r.url) links.push({ label: "Results", url: r.url });
  if (r.export_url) links.push({ label: "XLS", url: r.export_url });
  return {
    source: "rts",
    id: r.rts_result_id,
    date_label: years.length ? years.join(", ") : "—",
    date_sort: year != null ? `${year}-12-31` : "",
    season: year ?? "",
    season_label: r.rts_result_id != null ? `#${r.rts_result_id}` : "—",
    name: r.name || r.title || "",
    place: "—",
    country: "",
    country_code: "",
    region: "",
    locality: "",
    lat: null,
    lng: null,
    distances: r.distances || "",
    calendar: "rts",
    status: "",
    finisher_count: r.finisher_count ?? 0,
    links,
  };
}

/** Equirectangular project lon/lat into SVG viewBox for the ATM Asia frame. */
const MAP = {
  w: 960,
  h: 520,
  lon0: 72,
  lon1: 146,
  lat0: -12,
  lat1: 52,
};

let asiaBorders = null;
let asiaAdmin1 = null;
let asiaBordersPromise = null;

/** Map ATM region labels onto Natural Earth admin1 names when they differ. */
const REGION_ADMIN_ALIASES = {
  Izu: ["Shizuoka"],
  Kyushu: ["Fukuoka", "Kumamoto", "Kagoshima", "Nagasaki", "Oita", "Saga", "Miyazaki"],
  Penang: ["Penang", "Pulau Pinang"],
  Lantau: ["Lantau", "Islands"],
  "New Territories": ["North", "Tai Po", "Sai Kung", "Yuen Long"],
  Seoul: ["Seoul"],
  Gangwon: ["Gangwon", "Gangwon-do"],
  Ulsan: ["Ulsan"],
  Ulleung: ["Ulleung", "Ulleung-gun", "Ulleungdo"],
  Gandaki: ["Gandaki"],
  Bagmati: ["Bagmati"],
  Karnali: ["Karnali"],
  "Luang Prabang": ["Luang Prabang", "Louangphabang"],
  "Vang Vieng": ["Vientiane", "Viangchan"],
  Shan: ["Shan"],
  Magway: ["Magway", "Magway Region"],
  Ulaanbaatar: ["Ulaanbaatar", "Ulan Bator"],
  "Negeri Sembilan": ["Negeri Sembilan"],
  Camiguin: ["Camiguin"],
  "Negros Oriental": ["Negros Oriental"],
  Cebu: ["Cebu"],
  "Quang Nam": ["Quảng Nam", "Quang Nam"],
  Fukushima: ["Fukushima"],
};

async function ensureAsiaBorders() {
  if (asiaBorders && asiaAdmin1) return asiaBorders;
  if (!asiaBordersPromise) {
    asiaBordersPromise = Promise.all([
      fetch("/static/asia-borders.json").then((r) => {
        if (!r.ok) throw new Error("asia borders missing");
        return r.json();
      }),
      fetch("/static/asia-admin1.json").then((r) => {
        if (!r.ok) throw new Error("asia admin1 missing");
        return r.json();
      }),
    ])
      .then(([countries, admin1]) => {
        asiaBorders = countries;
        asiaAdmin1 = admin1;
        return countries;
      })
      .catch(() => {
        asiaBorders = asiaBorders || { type: "FeatureCollection", features: [] };
        asiaAdmin1 = asiaAdmin1 || { type: "FeatureCollection", features: [] };
        return asiaBorders;
      });
  }
  return asiaBordersPromise;
}

function project(lat, lng, frame = MAP) {
  const x = ((lng - frame.lon0) / (frame.lon1 - frame.lon0)) * frame.w;
  const y = ((frame.lat1 - lat) / (frame.lat1 - frame.lat0)) * frame.h;
  return { x, y };
}

function frameForPoints(points) {
  if (!points?.length) return { ...MAP };
  const lats = points.map((p) => p.lat);
  const lngs = points.map((p) => p.lng);
  let lat0 = Math.min(...lats);
  let lat1 = Math.max(...lats);
  let lon0 = Math.min(...lngs);
  let lon1 = Math.max(...lngs);
  // pad so borders / pins aren't clipped (keep tight for province readability)
  const latPad = Math.max(1.6, (lat1 - lat0) * 0.22);
  const lonPad = Math.max(2.2, (lon1 - lon0) * 0.22);
  lat0 = Math.max(MAP.lat0, lat0 - latPad);
  lat1 = Math.min(MAP.lat1, lat1 + latPad);
  lon0 = Math.max(MAP.lon0, lon0 - lonPad);
  lon1 = Math.min(MAP.lon1, lon1 + lonPad);
  // keep a readable aspect
  const lonSpan = lon1 - lon0;
  const latSpan = lat1 - lat0;
  const targetAspect = MAP.w / MAP.h;
  const aspect = lonSpan / Math.max(latSpan, 0.01);
  if (aspect > targetAspect * 1.15) {
    const need = lonSpan / targetAspect - latSpan;
    lat0 = Math.max(MAP.lat0, lat0 - need / 2);
    lat1 = Math.min(MAP.lat1, lat1 + need / 2);
  } else if (aspect < targetAspect / 1.15) {
    const need = latSpan * targetAspect - lonSpan;
    lon0 = Math.max(MAP.lon0, lon0 - need / 2);
    lon1 = Math.min(MAP.lon1, lon1 + need / 2);
  }
  return { ...MAP, lon0, lon1, lat0, lat1 };
}

function ringToPath(ring, frame = MAP) {
  if (!ring?.length) return "";
  const parts = ring.map((pt, i) => {
    const [lng, lat] = pt;
    const { x, y } = project(lat, lng, frame);
    return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
  });
  return `${parts.join("")}Z`;
}

function geomToPath(geom, frame = MAP) {
  if (!geom) return "";
  if (geom.type === "Polygon") {
    return (geom.coordinates || []).map((r) => ringToPath(r, frame)).join("");
  }
  if (geom.type === "MultiPolygon") {
    return (geom.coordinates || [])
      .map((poly) => (poly || []).map((r) => ringToPath(r, frame)).join(""))
      .join("");
  }
  return "";
}

/** Distinct fills for raced countries (trail / earth palette — not mono green). */
const COUNTRY_PALETTE = {
  HKG: { fill: "#c45c3e", soft: "rgba(196, 92, 62, 0.38)", province: "rgba(196, 92, 62, 0.55)", pin: "#c45c3e", label: "Hong Kong" },
  MAS: { fill: "#1a7a6d", soft: "rgba(26, 122, 109, 0.36)", province: "rgba(26, 122, 109, 0.52)", pin: "#1a7a6d", label: "Malaysia" },
  PHI: { fill: "#2a5f9e", soft: "rgba(42, 95, 158, 0.36)", province: "rgba(42, 95, 158, 0.52)", pin: "#2a5f9e", label: "Philippines" },
  VIE: { fill: "#3d8b4f", soft: "rgba(61, 139, 79, 0.38)", province: "rgba(61, 139, 79, 0.55)", pin: "#3d8b4f", label: "Vietnam" },
  INA: { fill: "#c4892a", soft: "rgba(196, 137, 42, 0.38)", province: "rgba(196, 137, 42, 0.55)", pin: "#c4892a", label: "Indonesia" },
  MYA: { fill: "#8b4a6b", soft: "rgba(139, 74, 107, 0.34)", province: "rgba(139, 74, 107, 0.50)", pin: "#8b4a6b", label: "Myanmar" },
  THA: { fill: "#b85c38", soft: "rgba(184, 92, 56, 0.36)", province: "rgba(184, 92, 56, 0.52)", pin: "#b85c38", label: "Thailand" },
  KOR: { fill: "#3a6ea5", soft: "rgba(58, 110, 165, 0.34)", province: "rgba(58, 110, 165, 0.50)", pin: "#3a6ea5", label: "South Korea" },
  JPN: { fill: "#9a4a4a", soft: "rgba(154, 74, 74, 0.34)", province: "rgba(154, 74, 74, 0.50)", pin: "#9a4a4a", label: "Japan" },
  CHN: { fill: "#6b5a3e", soft: "rgba(107, 90, 62, 0.34)", province: "rgba(107, 90, 62, 0.50)", pin: "#6b5a3e", label: "China" },
  TPE: { fill: "#4a7c8b", soft: "rgba(74, 124, 139, 0.34)", province: "rgba(74, 124, 139, 0.50)", pin: "#4a7c8b", label: "Taiwan" },
  CAM: { fill: "#5a7a4a", soft: "rgba(90, 122, 74, 0.34)", province: "rgba(90, 122, 74, 0.50)", pin: "#5a7a4a", label: "Cambodia" },
  NEP: { fill: "#7a5a3a", soft: "rgba(122, 90, 58, 0.34)", province: "rgba(122, 90, 58, 0.50)", pin: "#7a5a3a", label: "Nepal" },
  IND: { fill: "#a06830", soft: "rgba(160, 104, 48, 0.34)", province: "rgba(160, 104, 48, 0.50)", pin: "#a06830", label: "India" },
  SGP: { fill: "#c06a4a", soft: "rgba(192, 106, 74, 0.34)", province: "rgba(192, 106, 74, 0.50)", pin: "#c06a4a", label: "Singapore" },
  LAO: { fill: "#5c8a3a", soft: "rgba(92, 138, 58, 0.36)", province: "rgba(92, 138, 58, 0.52)", pin: "#5c8a3a", label: "Laos" },
  MGL: { fill: "#6a5a7a", soft: "rgba(106, 90, 122, 0.32)", province: "rgba(106, 90, 122, 0.48)", pin: "#6a5a7a", label: "Mongolia" },
  BRU: { fill: "#2a6b5a", soft: "rgba(42, 107, 90, 0.34)", province: "rgba(42, 107, 90, 0.50)", pin: "#2a6b5a", label: "Brunei" },
};

function countryStyle(code) {
  return COUNTRY_PALETTE[String(code || "").toUpperCase()] || {
    fill: "#2a6b4a",
    soft: "rgba(42, 107, 74, 0.28)",
    province: "rgba(42, 107, 74, 0.45)",
    pin: "#1a4d7a",
    label: code || "—",
  };
}

function countryBorderPaths(activeCodes = [], frame = MAP) {
  const active = new Set((activeCodes || []).map((c) => String(c).toUpperCase()));
  const features = asiaBorders?.features || [];
  return features
    .map((f) => {
      const code = String(f.properties?.atm || "").toUpperCase();
      const d = geomToPath(f.geometry, frame);
      if (!d) return "";
      const on = active.has(code);
      const style = on
        ? ` style="fill:${countryStyle(code).soft};stroke:${countryStyle(code).fill};stroke-width:1.45"`
        : "";
      return `<path class="country-path${on ? " is-active" : ""}" data-country="${escapeHtml(code)}"${style} d="${d}"><title>${escapeHtml(f.properties?.name || code)}</title></path>`;
    })
    .join("");
}

function normLabel(s) {
  return String(s || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

function adminRegionKeys(region) {
  const raw = String(region || "").trim();
  if (!raw) return [];
  const keys = new Set([raw, ...((REGION_ADMIN_ALIASES[raw] || []))]);
  return [...keys].map(normLabel);
}

function adminFeatureActive(f, activePairs) {
  const atm = String(f.properties?.atm || "").toUpperCase();
  const names = [
    f.properties?.name,
    f.properties?.name_ascii,
    f.properties?.name_ne,
    f.properties?.island,
  ]
    .filter(Boolean)
    .map(normLabel);
  for (const [code, region] of activePairs) {
    if (code !== atm || !region) continue;
    const keys = adminRegionKeys(region);
    if (keys.some((k) => names.some((n) => n === k || n.includes(k) || k.includes(n)))) {
      return true;
    }
  }
  return false;
}

function admin1BorderPaths(activePairs = [], frame = MAP) {
  const features = asiaAdmin1?.features || [];
  return features
    .map((f) => {
      const d = geomToPath(f.geometry, frame);
      if (!d) return "";
      const on = adminFeatureActive(f, activePairs);
      const label = f.properties?.name || "";
      const atm = f.properties?.atm || "";
      let style = "";
      if (on) {
        const c = countryStyle(atm);
        style = ` style="fill:${c.province};stroke:${c.fill};stroke-width:1.55"`;
      }
      return `<path class="admin-path${on ? " is-active" : ""}" data-admin="${escapeHtml(label)}" data-country="${escapeHtml(atm)}"${style} d="${d}"><title>${escapeHtml(`${label} (${atm})`)}</title></path>`;
    })
    .join("");
}

function mapPinClass(calendar) {
  if (calendar === "championship") return "pin-champ";
  if (calendar === "candidate") return "pin-candidate";
  if (calendar === "runner") return "pin-runner";
  return "pin-gm";
}

function runnerPinColor(runnerId, runnerIndexMap) {
  const idx = runnerIndexMap.get(Number(runnerId)) ?? 0;
  return RUNNER_PIN_PALETTE[idx % RUNNER_PIN_PALETTE.length];
}

function buildGeoMap({
  rows,
  title,
  eyebrow = "Geographic calendar",
  legend = true,
  foot = "",
  pinKind = "calendar",
  fitPoints = false,
  colorBy = "country",
  showRaceNames = null,
  roster = null,
} = {}) {
  const points = rows.filter((r) => Number.isFinite(r.lat) && Number.isFinite(r.lng));
  if (!points.length) return "";
  const frame = fitPoints ? frameForPoints(points) : { ...MAP };
  const labelNames = showRaceNames ?? pinKind === "runner";

  const runnerIndexMap = new Map();
  if (colorBy === "runner") {
    const order = roster?.length
      ? roster.map((r) => Number(r.id))
      : [...new Set(points.map((p) => Number(p.runner_id)).filter(Boolean))];
    order.forEach((id, i) => runnerIndexMap.set(id, i));
  }

  const buckets = new Map();
  for (const r of points) {
    const key = `${Number(r.lat).toFixed(2)},${Number(r.lng).toFixed(2)}`;
    if (!buckets.has(key)) buckets.set(key, []);
    buckets.get(key).push(r);
  }

  const pins = [];
  let delay = 0;
  for (const group of buckets.values()) {
    group.forEach((r, i) => {
      const { x, y } = project(r.lat, r.lng, frame);
      const jitter = i === 0 ? 0 : (i % 2 === 0 ? 1 : -1) * Math.ceil(i / 2) * 7;
      const px = x + jitter;
      const py = y - jitter * 0.35;
      const cal =
        pinKind === "runner" || pinKind === "nation" ? "runner" : r.calendar;
      const counts = r.counts !== false && r.source !== "gm_other";
      const who = r.runner_name ? `${r.runner_name} · ` : "";
      const titleText = `${who}${r.name} — ${r.place || ""}`;
      let pinColor = null;
      if (colorBy === "runner" && r.runner_id != null) {
        pinColor = runnerPinColor(r.runner_id, runnerIndexMap);
      } else if (pinKind === "runner" || pinKind === "nation") {
        pinColor = countryStyle(r.country_code).pin;
      }
      const pinStyle = pinColor
        ? `--pin-delay:${delay}ms;--pin-color:${pinColor}`
        : `--pin-delay:${delay}ms`;
      const shortName = escapeHtml(r.short_label || r.name || "");
      const labelSide = px > frame.w * 0.62 ? "end" : "start";
      const labelX = labelSide === "end" ? px - 9 : px + 9;
      const idxNote =
        counts && r.count_index != null ? `#${r.count_index} ` : "";
      const nameLabel =
        labelNames && shortName
          ? `<text class="pin-name${counts ? "" : " is-other"}" x="${labelX.toFixed(1)}" y="${(py + 3.5).toFixed(1)}" text-anchor="${labelSide}">${idxNote}${shortName}</text>`
          : "";
      pins.push(`
        <g class="map-pin ${mapPinClass(cal)}${pinColor ? " pin-country" : ""}${counts ? "" : " pin-other"}" style="${pinStyle}" data-race="${escapeHtml(r.name)}" data-runner="${escapeHtml(String(r.runner_id || ""))}" data-country="${escapeHtml(String(r.country_code || "").toUpperCase())}">
          <title>${escapeHtml(titleText)}</title>
          <circle class="pin-halo" cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="11" />
          <circle class="pin-dot" cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="${counts ? 5.5 : 4.2}" ${pinColor ? `fill="${counts ? pinColor : "#fff"}" stroke="${pinColor || "#1a4d7a"}"` : ""}/>
          ${nameLabel}
        </g>
      `);
      delay = Math.min(delay + 28, 900);
    });
  }

  const byCountry = new Map();
  const activePairs = [];
  for (const r of points) {
    const code = String(r.country_code || "").toUpperCase();
    if (!code) continue;
    if (!byCountry.has(code)) byCountry.set(code, { sumLat: 0, sumLng: 0, n: 0 });
    const b = byCountry.get(code);
    b.sumLat += r.lat;
    b.sumLng += r.lng;
    b.n += 1;
    if (r.region) activePairs.push([code, r.region]);
  }
  const labels = [...byCountry.entries()].map(([code, b]) => {
    const { x, y } = project(b.sumLat / b.n, b.sumLng / b.n, frame);
    return `<text class="map-label" x="${x.toFixed(1)}" y="${(y + 20).toFixed(1)}">${escapeHtml(code)}</text>`;
  });

  const activeCodes = [...byCountry.keys()].sort();
  let legendHtml = "";
  if (legend === true) {
    legendHtml = `<ul class="map-legend" aria-label="Calendar legend">
          <li><span class="swatch gm"></span> Grandmaster</li>
          <li><span class="swatch champ"></span> Championship</li>
          <li><span class="swatch candidate"></span> Candidate</li>
          <li><span class="swatch admin"></span> State / province</li>
        </ul>`;
  } else if (legend === "runners" && roster?.length) {
    legendHtml = `<ul class="map-legend map-legend-countries" aria-label="Runners">
          ${roster
            .map((r, i) => {
              const color = RUNNER_PIN_PALETTE[i % RUNNER_PIN_PALETTE.length];
              const short = String(r.name || "")
                .split(/\s+/)
                .slice(0, 2)
                .join(" ");
              return `<li><span class="swatch" style="background:${color}"></span>${escapeHtml(short)} <em>${r.points ?? "—"}pt</em></li>`;
            })
            .join("")}
        </ul>`;
  } else if (legend === false || legend === "countries") {
    const hasOther = points.some((r) => r.counts === false || r.source === "gm_other");
    legendHtml = `<ul class="map-legend map-legend-countries" aria-label="Countries raced">
          ${activeCodes
            .map((code) => {
              const c = countryStyle(code);
              return `<li><span class="swatch" style="background:${c.pin}"></span>${escapeHtml(c.label)}</li>`;
            })
            .join("")}
          ${hasOther ? `<li><span class="swatch other-atm"></span> Other ATM</li>` : ""}
        </ul>`;
  }

  const seaId = `mapSea-${Math.random().toString(36).slice(2, 8)}`;
  return `
    <section class="season-map" aria-label="${escapeHtml(eyebrow)}">
      <div class="season-map-head">
        <div>
          <p class="map-eyebrow">${escapeHtml(eyebrow)}</p>
          <h2 class="map-title">${escapeHtml(title)}</h2>
        </div>
        ${legendHtml}
      </div>
      <div class="map-frame">
        <svg class="asia-map" viewBox="0 0 ${frame.w} ${frame.h}" role="img" aria-label="${escapeHtml(title)}">
          <defs>
            <linearGradient id="${seaId}" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#e4ebe4"/>
              <stop offset="100%" stop-color="#d2ddd6"/>
            </linearGradient>
          </defs>
          <rect width="${frame.w}" height="${frame.h}" fill="url(#${seaId})"/>
          <g class="country-borders">${countryBorderPaths(activeCodes, frame)}</g>
          <g class="admin-borders">${admin1BorderPaths(activePairs, frame)}</g>
          <g class="country-labels">${labels.join("")}</g>
          <g class="pins">${pins.join("")}</g>
        </svg>
      </div>
      <p class="map-foot">${foot || `${points.length} mapped race${points.length === 1 ? "" : "s"}`}</p>
    </section>
  `;
}

function buildSeasonMap(rows) {
  const atm = rows.filter((r) => r.source === "atm");
  if (!atm.length) return "";
  const seasons = [...new Set(atm.map((r) => r.season).filter((s) => s !== ""))].sort(
    (a, b) => b - a
  );
  const seasonNote =
    seasons.length === 1
      ? `Season ${seasons[0]}`
      : seasons.length > 1
        ? `${seasons.length} seasons`
        : "ATM races";
  return buildGeoMap({
    rows: atm,
    title: `${seasonNote} across Asia`,
    eyebrow: "Geographic calendar",
    legend: true,
    foot: `${atm.filter((r) => Number.isFinite(r.lat)).length} mapped races · country + state/province borders`,
  });
}

function buildRunnerRaceMap(runner, mapped) {
  if (!mapped?.length) return "";
  const rows = mapped.map((r) => ({
    ...r,
    calendar: "runner",
    place: r.place || [r.country, r.region].filter(Boolean).join(" · "),
  }));
  const scored = rows.filter((r) => r.counts && Number.isFinite(r.lat)).length;
  const other = rows.filter((r) => !r.counts && Number.isFinite(r.lat)).length;
  const footBits = [
    `${scored || rows.filter((r) => Number.isFinite(r.lat)).length} scored`,
    other ? `${other} other ATM` : null,
    "country + state/province",
  ].filter(Boolean);
  return buildGeoMap({
    rows,
    title: `${runner.name}'s race map`,
    eyebrow: "Grandmaster geography",
    legend: "countries",
    foot: footBits.join(" · "),
    pinKind: "runner",
    fitPoints: true,
    colorBy: "country",
    showRaceNames: true,
  });
}

function buildNationRaceMap(payload) {
  const pins = payload.pins || [];
  if (!pins.length) {
    return `<p class="empty">No scored GM races mapped for ${escapeHtml(
      payload.country_name || payload.country || "this country"
    )} yet.</p>`;
  }
  const rows = pins.map((r) => ({
    ...r,
    calendar: "runner",
    place: r.place || [r.country, r.region].filter(Boolean).join(" · "),
  }));
  const mapHtml = buildGeoMap({
    rows,
    title: `${payload.flag || ""} ${payload.country_name || payload.country} grandmasters`.trim(),
    eyebrow: "Nationality geography",
    legend: "runners",
    foot: `${payload.pin_count} scored races · ${payload.runner_count} runners · pins colored by athlete`,
    pinKind: "nation",
    fitPoints: true,
    colorBy: "runner",
    showRaceNames: true,
    roster: payload.runners,
  });
  const roster = (payload.runners || [])
    .map(
      (r, i) => `
      <button type="button" class="nation-runner" data-id="${r.id}" style="--runner-swatch:${RUNNER_PIN_PALETTE[i % RUNNER_PIN_PALETTE.length]}">
        <span class="nation-swatch" aria-hidden="true"></span>
        <span class="nation-runner-name">${escapeHtml(r.name)}</span>
        <span class="nation-runner-meta">${r.stars}★ · ${r.points} pts · ${r.mapped_count} races</span>
      </button>`
    )
    .join("");
  return `${mapHtml}<div class="nation-roster" aria-label="Runners on this map">${roster}</div>`;
}

async function ensureStaticGeoRunners(country, scoredOnly) {
  const key = `${country}|${scoredOnly ? 1 : 0}`;
  if (!staticCache.geoRunners[key]) {
    try {
      staticCache.geoRunners[key] = await loadStaticJson(
        `geo-runners-${country.toLowerCase()}${scoredOnly ? "" : "-all"}`
      );
    } catch {
      // Fall back: build client-side from runners.json
      const bundle = await ensureStaticRunners();
      const runners = (bundle.runners || []).filter(
        (r) => String(r.country || "").toUpperCase() === country.toUpperCase()
      );
      const pins = [];
      const roster = [];
      for (const r of runners) {
        let mapped = Array.isArray(r.mapped_races) ? r.mapped_races : [];
        if (scoredOnly) mapped = mapped.filter((m) => m.counts);
        else mapped = mapped.filter((m) => String(m.source || "").startsWith("gm_"));
        roster.push({
          id: r.id,
          name: r.name,
          stars: r.stars,
          points: r.points,
          gm_counted: r.gm_counted,
          mapped_count: mapped.length,
        });
        for (const m of mapped) {
          pins.push({
            ...m,
            runner_id: r.id,
            runner_name: r.name,
            runner_stars: r.stars,
            runner_points: r.points,
          });
        }
      }
      staticCache.geoRunners[key] = {
        country: country.toUpperCase(),
        country_name: runners[0]?.country_name || country,
        flag: runners[0]?.flag || "",
        scored_only: scoredOnly,
        runner_count: roster.length,
        pin_count: pins.length,
        runners: roster,
        pins,
      };
    }
  }
  return staticCache.geoRunners[key];
}

async function loadMaps() {
  els.grid.classList.remove("events-mode");
  await ensureAsiaBorders();
  const country = (els.mapCountry?.value || "HKG").toUpperCase();
  const scoredOnly = els.mapScoredOnly?.checked !== false;
  let data;
  if (isStaticMode()) {
    data = await ensureStaticGeoRunners(country, scoredOnly);
  } else {
    const params = new URLSearchParams({
      country,
      scored_only: scoredOnly ? "true" : "false",
    });
    const res = await fetch(`/api/geo/runners?${params}`);
    if (!res.ok) {
      els.grid.innerHTML = `<p class="empty">Could not load geography for ${escapeHtml(country)}.</p>`;
      els.stats.textContent = "Geography unavailable";
      return;
    }
    data = await res.json();
  }
  els.stats.textContent = `${data.flag || ""} ${data.country_name || data.country}: ${data.runner_count} runners · ${data.pin_count} mapped races`;
  els.grid.innerHTML = buildNationRaceMap(data);
}

function sortIndicator(key) {
  if (eventSort.key !== key) return "";
  return eventSort.dir === "asc" ? " ↑" : " ↓";
}

function compareRows(a, b, key) {
  const av = a[key];
  const bv = b[key];
  const aEmpty = av == null || av === "";
  const bEmpty = bv == null || bv === "";
  if (aEmpty && bEmpty) return 0;
  if (aEmpty) return 1;
  if (bEmpty) return -1;
  if (typeof av === "number" && typeof bv === "number") return av - bv;
  return String(av).localeCompare(String(bv), undefined, {
    numeric: true,
    sensitivity: "base",
  });
}

function sortedEventRows() {
  const rows = [...eventRows];
  const { key, dir } = eventSort;
  rows.sort((a, b) => {
    const cmp = compareRows(a, b, key);
    return dir === "asc" ? cmp : -cmp;
  });
  return rows;
}

function eventRowHtml(e) {
  const status =
    e.status && e.status !== "scheduled"
      ? `<span class="status-pill">${escapeHtml(e.status)}</span>`
      : "";
  const links =
    e.links
      .map(
        (l) =>
          `<a href="${escapeHtml(safeHttpUrl(l.url))}" target="_blank" rel="noopener">${escapeHtml(l.label)}</a>`
      )
      .join(" ") || "—";
  const fin =
    e.source === "rts"
      ? `<span class="muted-count">${e.finisher_count ?? 0} fin</span>`
      : "";
  return `
    <tr data-race="${escapeHtml(e.name)}">
      <td class="col-date">${escapeHtml(e.date_label)}</td>
      <td class="col-season">${escapeHtml(e.season_label)}</td>
      <td class="col-name">${escapeHtml(e.name)}${status}</td>
      <td class="col-place">${escapeHtml(e.place || "—")}</td>
      <td class="col-dist">${escapeHtml(e.distances || "—")}</td>
      <td class="col-cal"><span class="cal-tag cal-${escapeHtml(e.calendar)}">${escapeHtml(calendarLabel(e.calendar))}</span></td>
      <td class="col-links">${links} ${fin}</td>
    </tr>
  `;
}

async function renderEventsTable() {
  await ensureAsiaBorders();
  const rows = sortedEventRows();
  const th = (key, label) =>
    `<th class="sortable ${eventSort.key === key ? "sorted" : ""}" data-sort="${key}" scope="col">${label}${sortIndicator(key)}</th>`;
  const mapHtml = buildSeasonMap(rows);
  els.grid.innerHTML = `
    ${mapHtml}
    <div class="table-wrap">
      <table class="events-table">
        <thead>
          <tr>
            ${th("date_sort", "Date / Year")}
            ${th("season_label", "S / ID")}
            ${th("name", "Race")}
            ${th("place", "Country / region")}
            ${th("distances", "Distance")}
            ${th("calendar", "Source")}
            <th>Links</th>
          </tr>
        </thead>
        <tbody>
          ${rows.map(eventRowHtml).join("")}
        </tbody>
      </table>
    </div>
  `;
}

function syncEventSourceControls() {
  const src = els.eventSource.value;
  const atm = src === "atm" || src === "both";
  const rts = src === "rts" || src === "both";
  els.eventSeasonWrap.classList.toggle("hidden", !atm);
  els.eventCalendarWrap.classList.toggle("hidden", !atm);
  els.eventCountryWrap.classList.toggle("hidden", !atm);
  els.eventYearWrap.classList.toggle("hidden", !rts);
}

async function loadMeta() {
  const meta = isStaticMode()
    ? await loadStaticJson("meta")
    : await (await fetch("/api/meta")).json();
  metaCache = meta;
  if (els.mapCountry) els.mapCountry.innerHTML = "";
  for (const c of meta.countries) {
    const opt = document.createElement("option");
    opt.value = c.code;
    opt.textContent = `${c.flag || ""} ${c.name}`.trim();
    els.country.appendChild(opt);
    if (els.mapCountry) {
      const mapOpt = document.createElement("option");
      mapOpt.value = c.code;
      mapOpt.textContent = `${c.flag || ""} ${c.name}`.trim();
      els.mapCountry.appendChild(mapOpt);
    }
  }
  if (els.mapCountry) {
    els.mapCountry.value = [...els.mapCountry.options].some((o) => o.value === "HKG")
      ? "HKG"
      : els.mapCountry.options[0]?.value || "";
  }
  const seasons = meta.event_seasons || [];
  for (const s of seasons) {
    const opt = document.createElement("option");
    opt.value = String(s);
    opt.textContent = `Season ${s}`;
    els.eventSeason.appendChild(opt);
  }
  // Default Events view to latest season so the map reads as one calendar
  if (seasons.length && !els.eventSeason.value) {
    els.eventSeason.value = String(seasons[0]);
  }
  return meta;
}

function queryParams() {
  const params = new URLSearchParams();
  const q = els.search.value.trim();
  if (q) params.set("q", q);
  if (els.stars.value) params.set("stars", els.stars.value);
  if (els.country.value) params.set("country", els.country.value);
  if (els.hasProfile.checked) params.set("has_profile", "true");
  return params;
}

function eventQueryParams() {
  const params = new URLSearchParams();
  const q = els.eventSearch.value.trim();
  if (q) params.set("q", q);
  if (els.eventSeason.value) params.set("season", els.eventSeason.value);
  if (els.eventCalendar.value) params.set("calendar", els.eventCalendar.value);
  if (els.eventCountry.value) params.set("country", els.eventCountry.value);
  return params;
}

function rtsQueryParams() {
  const params = new URLSearchParams();
  const q = els.eventSearch.value.trim();
  if (q) params.set("q", q);
  if (els.eventYear.value) params.set("year", els.eventYear.value);
  return params;
}

function filterRunnersLocal(all, params) {
  const q = (params.get("q") || "").toLowerCase();
  const stars = params.get("stars");
  const country = params.get("country");
  const hasProfile = params.get("has_profile");
  return all.filter((r) => {
    if (q && !String(r.name || "").toLowerCase().includes(q)) return false;
    if (stars && String(r.stars) !== stars) return false;
    if (country && String(r.country || "").toUpperCase() !== country.toUpperCase())
      return false;
    if (hasProfile === "true" && !r.has_profile) return false;
    return true;
  });
}

async function loadRunners() {
  els.grid.classList.remove("events-mode");
  const params = queryParams();
  let data;
  if (isStaticMode()) {
    const bundle = await ensureStaticRunners();
    const runners = filterRunnersLocal(bundle.runners, params);
    data = { total: bundle.total, count: runners.length, runners };
  } else {
    const res = await fetch(`/api/runners?${params}`);
    data = await res.json();
  }
  els.stats.textContent = `Showing ${data.count} of ${data.total} Grandmasters`;
  if (!data.runners.length) {
    els.grid.innerHTML = `<p class="empty">No runners match those filters.</p>`;
    return;
  }
  els.grid.innerHTML = data.runners.map(cardHtml).join("");
}

function filterAtmEventsLocal(bundle, params) {
  const q = (params.get("q") || "").toLowerCase();
  const season = params.get("season");
  const calendar = params.get("calendar");
  const country = params.get("country");
  const events = bundle.events.filter((e) => {
    if (q) {
      const blob = `${e.name || ""} ${e.region || ""} ${e.locality || ""} ${e.country || ""}`.toLowerCase();
      if (!blob.includes(q)) return false;
    }
    if (season && String(e.season) !== season) return false;
    if (calendar && String(e.calendar || "").toLowerCase() !== calendar.toLowerCase())
      return false;
    if (
      country &&
      String(e.country_code || "").toUpperCase() !== country.toUpperCase()
    )
      return false;
    return true;
  });
  return {
    total: bundle.total,
    count: events.length,
    countries: bundle.countries,
    seasons: bundle.seasons,
    events,
  };
}

function filterRtsLocal(bundle, params) {
  const q = (params.get("q") || "").toLowerCase();
  const year = params.get("year");
  const races = bundle.races.filter((r) => {
    if (q) {
      const blob = `${r.name || ""} ${r.title || ""} ${r.distances || ""}`.toLowerCase();
      if (!blob.includes(q)) return false;
    }
    if (year && String(r.year) !== year) return false;
    return true;
  });
  return {
    total: bundle.total,
    count: races.length,
    years: bundle.years,
    races,
  };
}

async function fetchAtmEvents() {
  if (isStaticMode()) {
    return filterAtmEventsLocal(await ensureStaticEvents(), eventQueryParams());
  }
  return (await fetch(`/api/events?${eventQueryParams()}`)).json();
}

async function fetchRtsRaces() {
  if (isStaticMode()) {
    return filterRtsLocal(await ensureStaticRts(), rtsQueryParams());
  }
  return (await fetch(`/api/rts-races?${rtsQueryParams()}`)).json();
}

async function loadEvents() {
  els.grid.classList.add("events-mode");
  syncEventSourceControls();
  const src = els.eventSource.value;
  const rows = [];
  let atmCount = 0;
  let rtsCount = 0;
  let atmTotal = 0;
  let rtsTotal = 0;

  if (src === "atm" || src === "both") {
    const data = await fetchAtmEvents();
    atmCount = data.count;
    atmTotal = data.total;
    if (!eventMetaFilled.countries && data.countries?.length) {
      for (const c of data.countries) {
        const opt = document.createElement("option");
        opt.value = c.code;
        opt.textContent = `${c.name} (${c.count})`;
        els.eventCountry.appendChild(opt);
      }
      eventMetaFilled.countries = true;
    }
    rows.push(...data.events.map(atmToRow));
  }

  if (src === "rts" || src === "both") {
    const data = await fetchRtsRaces();
    rtsCount = data.count;
    rtsTotal = data.total;
    if (!eventMetaFilled.years && data.years?.length) {
      for (const y of data.years) {
        const opt = document.createElement("option");
        opt.value = String(y);
        opt.textContent = String(y);
        els.eventYear.appendChild(opt);
      }
      eventMetaFilled.years = true;
    }
    rows.push(...data.races.map(rtsToRow));
  }

  eventRows = rows;
  if (src === "both") {
    els.stats.textContent = `Showing ${atmCount} ATM (GM focus) + ${rtsCount} RTS = ${rows.length} rows`;
  } else if (src === "rts") {
    els.stats.textContent = `Showing ${rtsCount} of ${rtsTotal} RTS result races`;
  } else {
    els.stats.textContent = `Showing ${atmCount} of ${atmTotal} ATM events`;
  }

  if (!rows.length) {
    els.grid.innerHTML = `<p class="empty">No events match those filters.</p>`;
    return;
  }
  renderEventsTable();
}

function gmRacesHtml(r) {
  const all = Array.isArray(r.gm_races) ? r.gm_races : [];
  if (!all.length) {
    return `<p class="sub" style="margin-top:1.1rem">No scored GM races reconstructed yet (needs DUV ∩ ATM calendar).</p>`;
  }
  const questOn = (r.quest_started_on || "").trim();
  const isException = (g) =>
    g.before_quest === true ||
    (questOn && g.date_start && g.date_start < questOn) ||
    /exception\s*—\s*before quest/i.test(g.notes || "");
  const counted = all.filter((g) => g.counts);
  const exceptions = all.filter((g) => !g.counts && isException(g));
  const other = all.filter((g) => !g.counts && !isException(g));
  const cardPts = r.points ?? "—";
  const recon = r.gm_counted ?? counted.length;
  const fromProfile = all.some((g) => /hall of fame profile/i.test(g.notes || ""));
  const sourceNote = fromProfile
    ? "from <b>ATM race profile</b>"
    : "DUV ∩ ATM calendar";
  const rows = (list) =>
    list
      .map((g) => {
        const dist =
          g.distance_km != null && g.distance_km !== ""
            ? `${Number(g.distance_km)} km`
            : "—";
        const n = g.count_index;
        const star =
          g.counts && (n === 6 || n === 10 || n === 15 || n === 20)
            ? `<span class="gm-tag star" title="${n === 6 ? "1★" : n === 10 ? "2★" : n === 15 ? "3★" : "4★"}">${n === 6 ? "1★" : n === 10 ? "2★" : n === 15 ? "3★" : "4★"}</span>`
            : "";
        const idx = g.counts && n != null ? `#${n}` : "·";
        const abroad = g.abroad ? `<span class="gm-tag abroad" title="Abroad">✈</span>` : "";
        const name = g.results_url
          ? `<a href="${escapeHtml(safeHttpUrl(g.results_url))}" target="_blank" rel="noopener">${escapeHtml(g.event_name)}</a>`
          : escapeHtml(g.event_name);
        const note = g.notes
          ? `<div class="gm-note">${escapeHtml(g.notes)}</div>`
          : "";
        const rowClass = g.counts ? "counts" : isException(g) ? "exception" : "nocount";
        return `<tr class="${rowClass}">
          <td class="gm-idx">${idx}</td>
          <td class="gm-date">${escapeHtml(g.date_start || "—")}</td>
          <td class="gm-name">${name}${abroad}${star}${note}</td>
          <td class="gm-ccy">${escapeHtml(g.country_code || "")}</td>
          <td class="gm-dist">${escapeHtml(dist)}</td>
          <td class="gm-time">${escapeHtml(g.finish_time || "")}</td>
        </tr>`;
      })
      .join("");

  const questLine = questOn
    ? `<p class="gm-quest">GM quest started <b>${escapeHtml(questOn)}</b> · ${sourceNote} · reconstructed <b>${recon}</b> / ATM card <b>${escapeHtml(String(cardPts))}</b></p>`
    : `<p class="sub">Scored GM races · ${sourceNote} · reconstructed <b>${recon}</b> / ATM card <b>${escapeHtml(String(cardPts))}</b> · <i>quest start not set</i></p>`;

  let extras = "";
  if (exceptions.length) {
    extras += `
      <details class="gm-other gm-exceptions" open>
        <summary>Exceptions before quest start (${exceptions.length}) — not counted</summary>
        <table class="gm-table compact">
          <tbody>${rows(exceptions)}</tbody>
        </table>
      </details>`;
  }
  if (other.length) {
    extras += `
      <details class="gm-other">
        <summary>Also matched (${other.length}) — repeats / borderline / review</summary>
        <table class="gm-table compact">
          <tbody>${rows(other)}</tbody>
        </table>
      </details>`;
  }

  return `
    <div class="gm-block">
      <h3>Scored GM races</h3>
      ${questLine}
      <table class="gm-table">
        <thead>
          <tr>
            <th>#</th><th>Date</th><th>Event</th><th></th><th>Dist</th><th>Time</th>
          </tr>
        </thead>
        <tbody>${rows(counted)}</tbody>
      </table>
      ${extras}
    </div>`;
}

async function openRunner(id) {
  let r;
  if (isStaticMode()) {
    const bundle = await ensureStaticRunners();
    r = bundle.runners.find((x) => String(x.id) === String(id));
    if (!r) return;
  } else {
    const res = await fetch(`/api/runners/${id}`);
    if (!res.ok) return;
    r = await res.json();
  }
  await ensureAsiaBorders();
  const mapped = r.mapped_races || [];
  const raceMap = buildRunnerRaceMap(r, mapped);
  const raceList = gmRacesHtml(r);

  const links = (r.links || [])
    .map(
      (l) =>
        `<a href="${escapeHtml(safeHttpUrl(l.url))}" target="_blank" rel="noopener">${escapeHtml(l.label)}</a>`
    )
    .join("");
  const source = r.profile_url
    ? `<a class="secondary" href="${escapeHtml(safeHttpUrl(r.profile_url))}" target="_blank" rel="noopener">ATM profile</a>`
    : "";
  const rts =
    r.rts_url && String(r.rts_match_status || "").match(/^(seed|auto)/)
      ? `<a href="${escapeHtml(safeHttpUrl(r.rts_url))}" target="_blank" rel="noopener">Stone Age / RTS${r.rts_runner_id ? ` #${escapeHtml(r.rts_runner_id)}` : ""}</a>`
      : "";
  const duvLabel = (() => {
    const profiles = Array.isArray(r.duv_profiles) && r.duv_profiles.length
      ? r.duv_profiles
      : r.duv_url
        ? [{ duv_url: r.duv_url, duv_runner_id: r.duv_runner_id, primary: true }]
        : [];
    if (!profiles.length) return "";
    const st = String(r.duv_match_status || "");
    let base = "DUV";
    if (st === "suspect") base = "DUV check";
    else if (st.startsWith("guess") || st === "review" || st === "ambiguous_close") base = "DUV guess";
    else if (st.startsWith("verified") || st === "manual") base = "DUV ✓";
    return profiles
      .map((p, i) => {
        const rid = p.duv_runner_id ? ` #${escapeHtml(String(p.duv_runner_id))}` : "";
        const label = i === 0 ? `${base}${rid}` : `DUV alt${rid}`;
        return `<a class="secondary" href="${escapeHtml(safeHttpUrl(p.duv_url))}" target="_blank" rel="noopener">${label}</a>`;
      })
      .join("");
  })();

  els.drawerBody.innerHTML = `
    <h2>${escapeHtml(r.name)}</h2>
    <p class="sub">${r.flag || ""} ${escapeHtml(r.country_name || r.country)} · ${genderLabel(r.gender)} · ${starText(r.stars)}</p>
    <div class="metrics">
      <div class="metric"><b>${r.points}</b><span>GM points</span></div>
      <div class="metric"><b>${r.stars}★</b><span>Stars</span></div>
      <div class="metric"><b>${escapeHtml(r.last_race || "—")}</b><span>Last known race</span></div>
    </div>
    <p class="sub">Graduation: ${escapeHtml(r.graduated_label || "—")}</p>
    <div class="actions">${rts}${duvLabel}${links}${source}</div>
    ${raceMap}
    ${raceList}
  `;
  els.drawer.showModal();
}

function setView(next) {
  view = next;
  const isRunners = view === "runners";
  const isEvents = view === "events";
  const isMaps = view === "maps";
  els.tabRunners.classList.toggle("active", isRunners);
  els.tabEvents.classList.toggle("active", isEvents);
  els.tabMaps?.classList.toggle("active", isMaps);
  els.runnerControls.classList.toggle("hidden", !isRunners);
  els.eventControls.classList.toggle("hidden", !isEvents);
  els.mapControls?.classList.toggle("hidden", !isMaps);
  els.pageTitle.textContent = isRunners
    ? "Grandmasters"
    : isMaps
      ? "Runner maps"
      : "Events";
  els.pageLede.textContent = isRunners
    ? "Hall of Fame — search the quest by name, stars, or country."
    : isMaps
      ? "Where a nationality’s Grandmasters scored their quest races."
      : "Season races on the map — filter by season to see the geographic calendar.";
  if (isRunners) loadRunners();
  else if (isMaps) loadMaps();
  else loadEvents();
}

els.grid.addEventListener("click", (e) => {
  const sortTh = e.target.closest("th.sortable");
  if (sortTh && view === "events") {
    const key = sortTh.dataset.sort;
    if (eventSort.key === key) {
      eventSort.dir = eventSort.dir === "asc" ? "desc" : "asc";
    } else {
      eventSort = { key, dir: key === "date_sort" || key === "season_label" ? "asc" : "asc" };
    }
    renderEventsTable();
    return;
  }
  const pin = e.target.closest(".map-pin");
  if (pin && view === "events") {
    const race = pin.dataset.race || "";
    els.grid.querySelectorAll(".map-pin.is-active").forEach((p) => p.classList.remove("is-active"));
    els.grid.querySelectorAll("tr.is-map-hit").forEach((tr) => tr.classList.remove("is-map-hit"));
    pin.classList.add("is-active");
    const hits = [...els.grid.querySelectorAll(`tr[data-race="${CSS.escape(race)}"]`)];
    hits.forEach((tr) => tr.classList.add("is-map-hit"));
    hits[0]?.scrollIntoView({ behavior: "smooth", block: "center" });
    return;
  }
  const nationRunner = e.target.closest(".nation-runner[data-id]");
  if (nationRunner) {
    openRunner(nationRunner.dataset.id);
    return;
  }
  const card = e.target.closest(".card[data-kind='runner']");
  if (!card) return;
  openRunner(card.dataset.id);
});

function scheduleReload() {
  clearTimeout(debounceTimer);
  debounceTimer = setTimeout(() => {
    if (view === "runners") loadRunners();
    else if (view === "maps") loadMaps();
    else loadEvents();
  }, 120);
}

els.search.addEventListener("input", scheduleReload);
els.stars.addEventListener("change", loadRunners);
els.country.addEventListener("change", loadRunners);
els.hasProfile.addEventListener("change", loadRunners);

els.eventSearch.addEventListener("input", scheduleReload);
els.eventSource.addEventListener("change", loadEvents);
els.eventSeason.addEventListener("change", loadEvents);
els.eventYear.addEventListener("change", loadEvents);
els.eventCalendar.addEventListener("change", loadEvents);
els.eventCountry.addEventListener("change", loadEvents);

els.mapCountry?.addEventListener("change", loadMaps);
els.mapScoredOnly?.addEventListener("change", loadMaps);

els.tabRunners.addEventListener("click", () => setView("runners"));
els.tabEvents.addEventListener("click", () => setView("events"));
els.tabMaps?.addEventListener("click", () => setView("maps"));

await preferStaticIfApiDown();
await loadMeta();
await loadRunners();
