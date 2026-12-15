"""Normalize ATM event geography: country, admin area (state/province/county), coords."""
from __future__ import annotations

import re
from typing import Any

# ISO-ish ATM codes → display name
CODE_TO_COUNTRY = {
    "PHI": "Philippines",
    "MAS": "Malaysia",
    "SIN": "Singapore",
    "SGP": "Singapore",
    "INA": "Indonesia",
    "HKG": "Hong Kong",
    "IND": "India",
    "JPN": "Japan",
    "AUS": "Australia",
    "THA": "Thailand",
    "USA": "United States",
    "CAN": "Canada",
    "VIE": "Vietnam",
    "ITA": "Italy",
    "GBR": "United Kingdom",
    "NOR": "Norway",
    "KOR": "South Korea",
    "BEL": "Belgium",
    "LAO": "Laos",
    "NEP": "Nepal",
    "NPL": "Nepal",
    "MYA": "Myanmar",
    "MGL": "Mongolia",
    "CHN": "China",
    "TPE": "Taiwan",
    "FRA": "France",
    "BAN": "Bangladesh",
    "BRU": "Brunei",
    "SAU": "Saudi Arabia",
    "KSA": "Saudi Arabia",
}

COUNTRY_TO_CODE = {
    "philippines": "PHI",
    "malaysia": "MAS",
    "brunei": "BRU",
    "singapore": "SGP",
    "indonesia": "INA",
    "hong kong": "HKG",
    "india": "IND",
    "japan": "JPN",
    "australia": "AUS",
    "thailand": "THA",
    "united states": "USA",
    "canada": "CAN",
    "vietnam": "VIE",
    "italy": "ITA",
    "united kingdom": "GBR",
    "norway": "NOR",
    "south korea": "KOR",
    "korea": "KOR",
    "belgium": "BEL",
    "laos": "LAO",
    "nepal": "NEP",
    "myanmar": "MYA",
    "mongolia": "MGL",
    "china": "CHN",
    "taiwan": "TPE",
    "france": "FRA",
    "bangladesh": "BAN",
    "saudi arabia": "SAU",
}

# Country centroid (approx) for map pins when admin area unknown
COUNTRY_COORDS: dict[str, tuple[float, float]] = {
    "PHI": (12.9, 121.8),
    "MAS": (4.2, 109.5),
    "SGP": (1.35, 103.82),
    "INA": (-2.5, 118.0),
    "HKG": (22.3, 114.17),
    "IND": (22.0, 79.0),
    "JPN": (36.2, 138.3),
    "AUS": (-25.3, 133.8),
    "THA": (15.9, 100.9),
    "VIE": (16.0, 107.8),
    "KOR": (36.5, 127.9),
    "LAO": (19.9, 102.5),
    "NEP": (28.4, 84.1),
    "MYA": (21.9, 96.0),
    "MGL": (46.9, 103.8),
    "CHN": (35.9, 104.2),
    "TPE": (23.7, 121.0),
    "BAN": (23.7, 90.4),
    "BRU": (4.5, 114.7),
    "SAU": (23.9, 45.1),
    "USA": (39.8, -98.5),
    "CAN": (56.1, -106.3),
    "GBR": (54.0, -2.5),
    "FRA": (46.2, 2.2),
    "ITA": (41.9, 12.6),
    "BEL": (50.5, 4.5),
    "NOR": (60.5, 8.5),
}

# Admin area (state / province / county / island region) centroids
ADMIN_COORDS: dict[str, dict[str, tuple[float, float]]] = {
    "PHI": {
        "Luzon": (15.5, 121.0),
        "Visayas": (11.0, 123.5),
        "Mindanao": (7.5, 125.0),
        "Rizal": (14.6, 121.2),
        "Leyte": (11.0, 124.8),
        "Bukidnon": (8.1, 125.1),
        "Davao": (7.1, 125.6),
        "Cotabato": (7.2, 124.9),
        "Zamboanga": (7.0, 122.1),
        "Benguet": (16.5, 120.7),
        "Ifugao": (16.8, 121.1),
        "Nueva Vizcaya": (16.3, 121.1),
        "Metro Manila": (14.6, 121.0),
        "Cebu": (10.3, 123.9),
        "Negros Oriental": (9.3, 123.3),
        "Camiguin": (9.2, 124.7),
    },
    "MAS": {
        "Sabah": (5.4, 117.0),
        "Sarawak": (2.5, 113.0),
        "Penang": (5.4, 100.3),
        "Perak": (4.8, 101.0),
        "Pahang": (3.8, 102.4),
        "Selangor": (3.3, 101.5),
        "Johor": (1.9, 103.4),
        "Kedah": (6.1, 100.4),
        "Kelantan": (5.3, 102.2),
        "Negeri Sembilan": (2.7, 102.1),
        "Terengganu": (5.0, 103.0),
        "Kuala Lumpur": (3.15, 101.7),
    },
    "INA": {
        "Bali": (-8.4, 115.2),
        "West Java": (-6.9, 107.6),
        "Central Java": (-7.2, 110.1),
        "East Java": (-7.7, 112.7),
        "North Sumatra": (3.6, 98.7),
        "West Sumatra": (-0.9, 100.4),
        "South Sulawesi": (-4.1, 119.9),
        "Yogyakarta": (-7.8, 110.4),
    },
    "VIE": {
        "Lam Dong": (11.9, 108.4),
        "Ha Giang": (22.8, 104.98),
        "Lao Cai": (22.4, 103.9),
        "Son La": (21.3, 103.9),
        "Yen Bai": (21.7, 104.9),
        "Hoa Binh": (20.8, 105.3),
        "Ninh Binh": (20.3, 105.9),
        "Thanh Hoa": (20.0, 105.5),
        "Quang Ninh": (21.3, 107.4),
        "Hanoi": (21.0, 105.85),
        "Ho Chi Minh": (10.8, 106.7),
        "Quang Nam": (15.6, 108.1),
        "Da Nang": (16.05, 108.2),
    },
    "THA": {
        "Chiang Mai": (18.8, 98.98),
        "Tak": (16.9, 99.1),
        "Mae Hong Son": (19.3, 97.97),
        "Chiang Rai": (19.9, 99.8),
        "Kanchanaburi": (14.0, 99.5),
        "Trat": (12.2, 102.5),
        "Bangkok": (13.75, 100.5),
        "Koh Chang": (12.1, 102.3),
        "Pai": (19.36, 98.44),
    },
    "JPN": {
        "Hokkaido": (43.5, 142.7),
        "Niigata": (37.5, 139.0),
        "Shizuoka": (35.0, 138.4),
        "Kumamoto": (32.7, 130.7),
        "Kyushu": (32.5, 131.0),
        "Izu": (34.9, 139.0),
        "Nagano": (36.2, 138.2),
        "Hyogo": (34.7, 134.9),
        "Tokyo": (35.7, 139.7),
        "Fukushima": (37.4, 140.4),
        "Tochigi": (36.7, 139.8),
    },
    "HKG": {
        "Hong Kong Island": (22.27, 114.17),
        "Kowloon": (22.32, 114.18),
        "New Territories": (22.4, 114.1),
        "Lantau": (22.27, 113.95),
    },
    "NEP": {
        "Gandaki": (28.2, 84.0),
        "Bagmati": (27.7, 85.3),
        "Karnali": (29.3, 82.2),
        "Pokhara": (28.2, 83.98),
        "Kathmandu": (27.72, 85.32),
        "Jumla": (29.27, 82.18),
    },
    "LAO": {
        "Luang Prabang": (19.89, 102.14),
        "Vientiane": (17.97, 102.6),
        "Vang Vieng": (18.92, 102.45),
    },
    "MYA": {
        "Shan": (22.0, 98.0),
        "Mandalay": (21.97, 96.08),
        "Yangon": (16.8, 96.15),
        "Kalaw": (20.63, 96.57),
        "Magway": (20.15, 95.05),
    },
    "IND": {
        "Karnataka": (15.3, 75.7),
        "Uttarakhand": (30.1, 79.0),
        "Himachal Pradesh": (31.1, 77.2),
        "Maharashtra": (19.8, 75.7),
    },
    "KOR": {
        "Seoul": (37.57, 126.98),
        "Gangwon": (37.8, 128.2),
        "Gyeonggi": (37.4, 127.3),
        "Ulsan": (35.54, 129.31),
        "Ulleung": (37.48, 130.9),
    },
    "MGL": {
        "Ulaanbaatar": (47.92, 106.92),
    },
    "BAN": {
        "Chittagong": (22.36, 91.8),
    },
    "SAU": {
        "Al Ula": (26.61, 37.92),
    },
    "BRU": {
        "Brunei-Muara": (4.9, 114.9),
        "Tutong": (4.8, 114.65),
        "Belait": (4.5, 114.3),
    },
    "SGP": {
        "Singapore": (1.35, 103.82),
    },
}

# Alias → canonical admin name (per country where relevant)
ADMIN_ALIASES: dict[str, str] = {
    "minanao": "Mindanao",
    "mindanao": "Mindanao",
    "luzon": "Luzon",
    "visayas": "Visayas",
    "sabah": "Sabah",
    "sarawak": "Sarawak",
    "penang": "Penang",
    "pulau pinang": "Penang",
    "perak": "Perak",
    "pahang": "Pahang",
    "selangor": "Selangor",
    "negeri sembilan": "Negeri Sembilan",
    "west java": "West Java",
    "central java": "Central Java",
    "east java": "East Java",
    "north sumatra": "North Sumatra",
    "bali": "Bali",
    "izu": "Izu",
    "izu peninsula": "Izu",
    "izu pensinsula": "Izu",
    "kyushu": "Kyushu",
    "hokkaido": "Hokkaido",
    "niigata": "Niigata",
    "kumamoto": "Kumamoto",
    "lantau": "Lantau",
    "hong kong island": "Hong Kong Island",
    "new territories": "New Territories",
    "kowloon": "Kowloon",
    "chiang mai": "Chiang Mai",
    "tak": "Tak",
    "pai": "Pai",
    "koh chang": "Koh Chang",
    "koh chang island": "Koh Chang",
    "dalat": "Lam Dong",
    "dalat city": "Lam Dong",
    "đà lạt": "Lam Dong",
    "lam dong": "Lam Dong",
    "ha giang": "Ha Giang",
    "langkawi": "Kedah",
    "sai kung": "New Territories",
    "sapa": "Lao Cai",
    "sa pa": "Lao Cai",
    "moc chau": "Son La",
    "mộc châu": "Son La",
    "mai chau": "Hoa Binh",
    "hoa binh": "Hoa Binh",
    "mu cang chai": "Yen Bai",
    "mù cang chải": "Yen Bai",
    "cuc phuong": "Ninh Binh",
    "cúc phương": "Ninh Binh",
    "pu luong": "Thanh Hoa",
    "po luong": "Thanh Hoa",
    "pokhara": "Gandaki",
    "kathmandu": "Bagmati",
    "jumla": "Karnali",
    "luang prabang": "Luang Prabang",
    "vang vieng": "Vang Vieng",
    "kalaw": "Shan",
    "ulaanbaatar": "Ulaanbaatar",
    "seoul": "Seoul",
    "karnataka": "Karnataka",
    "rizal": "Rizal",
    "leyte": "Leyte",
    "bukidnon": "Bukidnon",
    "davao": "Davao",
    "santa cruz": "Davao",
    "zamboanga": "Zamboanga",
    "zamboanga city": "Zamboanga",
    "al ula": "Al Ula",
    "chittagong": "Chittagong",
    "chittagong hill": "Chittagong",
    # Locality / venue blobs scraped as "region"
    "century pines resort": "Pahang",
    "cameron": "Pahang",
    "cameron highlands": "Pahang",
    "lenggeng": "Selangor",
    "gombak": "Selangor",
    "sepang": "Selangor",
    "jember": "East Java",
    "malang": "East Java",
    "kintamani": "Bali",
    "babak samal": "Mindanao",
    "samal": "Mindanao",
    "marilog": "Mindanao",
    "cebu": "Cebu",
    "danao": "Cebu",
    "sngapore": "Singapore",
    "singapore": "Singapore",
    "ban pha hee": "Chiang Rai",
    "pha hee": "Chiang Rai",
    "deolsari forest": "Uttarakhand",
    "deolsari": "Uttarakhand",
    "jumla & rara": "Karnali",
    "jumla &amp; rara": "Karnali",
    "rara": "Karnali",
    "ulju": "Ulsan",
    "ulleung": "Ulleung",
    "ulleungdo": "Ulleung",
    "ulleungdon": "Ulleung",
    "tioman": "Pahang",
    "tampin": "Negeri Sembilan",
    "transnaning": "Negeri Sembilan",
    "lombak": "Negeri Sembilan",
    "lawu": "Central Java",
    "siksorogo": "Central Java",
    "mount popa": "Magway",
    "popa": "Magway",
    "pulag": "Luzon",
    "camiguin": "Camiguin",
    "zamboanguita": "Negros Oriental",
    "brah yang": "Quang Nam",
    "deep japan": "Fukushima",
}

# Locality / venue phrases → (country_code, admin)
PLACE_HINTS: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\bkokol\b", re.I), "MAS", "Sabah"),
    (re.compile(r"\bbutm\b|\bborneo\b|\btmbt\b|\bkota kinabalu\b|\bkota belud\b", re.I), "MAS", "Sabah"),
    (re.compile(r"\bkar ultra\b|\bkinabalu\b", re.I), "MAS", "Sabah"),
    (re.compile(r"\bjagoi\b|\bsarawak\b", re.I), "MAS", "Sarawak"),
    (re.compile(r"\bpenang\b", re.I), "MAS", "Penang"),
    (re.compile(r"\bgombak\b|\blenggeng\b", re.I), "MAS", "Selangor"),
    (re.compile(r"\bmerapoh\b|\btaman negara\b", re.I), "MAS", "Pahang"),
    (re.compile(r"\bselama\b|\bbaling\b", re.I), "MAS", "Perak"),
    (re.compile(r"\bcameron\b|\bcentury pines\b", re.I), "MAS", "Pahang"),
    (re.compile(r"\bsepang\b|\btunggul melati\b", re.I), "MAS", "Selangor"),
    (re.compile(r"\bperak ultra\b|\bmmtf\b", re.I), "MAS", "Perak"),
    (re.compile(r"\bpahang eco\b|\btioman\b", re.I), "MAS", "Pahang"),
    (re.compile(r"\bsilabur\b", re.I), "MAS", "Sarawak"),
    (re.compile(r"\blangkawi\b", re.I), "MAS", "Kedah"),
    (re.compile(r"\blombak\b|\btampin\b|\btransnaning\b|\bkoboi malaya\b", re.I), "MAS", "Negeri Sembilan"),
    # HK 9 Dragons is Lantau; Langkawi edition matched above as MAS/Kedah
    (re.compile(r"\blantau\b|\bfish n sheep\b|\b9 dragons\b|\bdark 45\b|\bhk168\b|\bhk\s*168\b", re.I), "HKG", "Lantau"),
    (re.compile(r"\bsai kung\b", re.I), "HKG", "New Territories"),
    (re.compile(r"\bkorea\s*50\b", re.I), "KOR", "Seoul"),
    (re.compile(r"\bulju\b", re.I), "KOR", "Ulsan"),
    (re.compile(r"\bulleung", re.I), "KOR", "Ulleung"),
    (re.compile(r"\bvietnam mountain marathon\b|\bvmm\b", re.I), "VIE", "Lao Cai"),
    (re.compile(r"\bvietnam trail marathon\b|\bvtm\b", re.I), "VIE", "Lam Dong"),
    (re.compile(r"\bbrah yang\b", re.I), "VIE", "Quang Nam"),
    (re.compile(r"\bmu cang chai\b|\bmcc\b", re.I), "VIE", "Yen Bai"),
    (re.compile(r"\bizu\b", re.I), "JPN", "Izu"),
    (re.compile(r"\bminamiaso\b|\bcaldera\b", re.I), "JPN", "Kumamoto"),
    (re.compile(r"\bechigo\b|\bniigata\b|\bnagaoka\b", re.I), "JPN", "Niigata"),
    (re.compile(r"\bdaisetsu\b|\bhokkaido\b", re.I), "JPN", "Hokkaido"),
    (re.compile(r"\bshiga kogen\b", re.I), "JPN", "Nagano"),
    (re.compile(r"\bawaji\b", re.I), "JPN", "Hyogo"),
    (re.compile(r"\bdeep japan\b", re.I), "JPN", "Fukushima"),
    (re.compile(r"\bdalat\b|\blam dong\b|\bprenn\b", re.I), "VIE", "Lam Dong"),
    (re.compile(r"\bha giang\b", re.I), "VIE", "Ha Giang"),
    (re.compile(r"\bsapa\b|\bsa pa\b", re.I), "VIE", "Lao Cai"),
    (re.compile(r"\bmoc chau\b", re.I), "VIE", "Son La"),
    (re.compile(r"\bmu cang chai\b", re.I), "VIE", "Yen Bai"),
    (re.compile(r"\bcuc phuong\b", re.I), "VIE", "Ninh Binh"),
    (re.compile(r"\bpu luong\b|\bpo luong\b|\bjungle marathon\b", re.I), "VIE", "Thanh Hoa"),
    (re.compile(r"\bmai chau\b", re.I), "VIE", "Hoa Binh"),
    (re.compile(r"\bsoimalai\b", re.I), "THA", "Tak"),
    (re.compile(r"\bakha\b|\bchiang mai\b", re.I), "THA", "Chiang Mai"),
    (re.compile(r"\b500 thailand\b|\bpai\b", re.I), "THA", "Mae Hong Son"),
    (re.compile(r"\bkoh chang\b|\btulay\b", re.I), "THA", "Trat"),
    (re.compile(r"\butcm\b", re.I), "THA", "Chiang Mai"),
    (re.compile(r"\bdoi nhok\b", re.I), "THA", "Chiang Rai"),
    (re.compile(r"\bapo\b|\bsc 70\b|\bmaco\b|\bbislig\b|\bpangantucan\b|\bharkor\b|\bkibalabag\b|\bhamugaway\b|\bdahilayan\b|\bmuspo\b", re.I), "PHI", "Mindanao"),
    (re.compile(r"\bsierra madre\b|\bpmtf\b|\bphilippine mountain trail\b|\butcp\b|\bcordillera\b|\bbaguio\b|\bbanaue\b|\bpulag\b", re.I), "PHI", "Luzon"),
    (re.compile(r"\bsinirangan\b", re.I), "PHI", "Leyte"),
    (re.compile(r"\bzamboanga\b", re.I), "PHI", "Zamboanga"),
    (re.compile(r"\bzamboanguita\b", re.I), "PHI", "Negros Oriental"),
    (re.compile(r"\bdanao\b|\bcebu\b", re.I), "PHI", "Cebu"),
    (re.compile(r"\bcamiguin\b", re.I), "PHI", "Camiguin"),
    (re.compile(r"\ba1 philippines\b|\bpunisher\b|\bbabak samal\b", re.I), "PHI", "Mindanao"),
    (re.compile(r"\bbali\b", re.I), "INA", "Bali"),
    (re.compile(r"\btahura\b|\bbandung\b", re.I), "INA", "West Java"),
    (re.compile(r"\bdien\b|\bjember\b|\bijen\b|\bmalang\b|\bmantra\s*116\b", re.I), "INA", "East Java"),
    (re.compile(r"\blawu\b|\bsiksorogo\b", re.I), "INA", "Central Java"),
    (re.compile(r"\bbukit lawang\b", re.I), "INA", "North Sumatra"),
    (re.compile(r"\bpokhara\b|\bfishtail\b", re.I), "NEP", "Gandaki"),
    (re.compile(r"\bmanjushree\b|\bkathmandu\b", re.I), "NEP", "Bagmati"),
    (re.compile(r"\bjumla\b|\brara\b", re.I), "NEP", "Karnali"),
    (re.compile(r"\bluang prabang\b", re.I), "LAO", "Luang Prabang"),
    (re.compile(r"\bvang vieng\b|\bv trail\b", re.I), "LAO", "Vang Vieng"),
    (re.compile(r"\bkalaw\b", re.I), "MYA", "Shan"),
    (re.compile(r"\bmount popa\b|\bpopa\b", re.I), "MYA", "Magway"),
    (re.compile(r"\byam trail\b|\bulaanbaatar\b", re.I), "MGL", "Ulaanbaatar"),
    (re.compile(r"\bseoul\b", re.I), "KOR", "Seoul"),
    (re.compile(r"\bal ula\b", re.I), "SAU", "Al Ula"),
    (re.compile(r"\balbatross\b|\bchittagong\b", re.I), "BAN", "Chittagong"),
    (re.compile(r"\blurntsu\b|\bdeolsari\b", re.I), "IND", "Uttarakhand"),
    (re.compile(r"\bmalnad\b", re.I), "IND", "Karnataka"),
    (re.compile(r"\bchiang rai\b", re.I), "THA", "Chiang Rai"),
    (re.compile(r"\bmarilog\b|\bnew corella\b|\bmatanao\b|\bgold rush\b|\bsanta cruz trail\b", re.I), "PHI", "Mindanao"),
    (re.compile(r"\bsanta ines\b", re.I), "PHI", "Luzon"),
    (re.compile(r"\butsg\b", re.I), "SGP", "Singapore"),
    (re.compile(r"\bbdutm\b|\bsimpur\b", re.I), "BRU", "Brunei-Muara"),
]

COUNTRY_NAME_RE = re.compile(
    r"^(philippines|malaysia|brunei|singapore|indonesia|hong kong|india|japan|"
    r"australia|thailand|united states|canada|vietnam|italy|united kingdom|"
    r"norway|south korea|korea|belgium|laos|nepal|myanmar|mongolia|china|"
    r"taiwan|france|bangladesh|saudi arabia)\b",
    re.I,
)


def canonical_code(code: str | None) -> str:
    c = (code or "").strip().upper()
    if c == "SIN":
        return "SGP"
    if c == "NPL":
        return "NEP"
    if c == "KSA":
        return "SAU"
    return c


def country_name_for_code(code: str) -> str:
    return CODE_TO_COUNTRY.get(canonical_code(code), code or "")


def code_for_country_name(name: str) -> str:
    key = (name or "").strip().lower()
    if key in COUNTRY_TO_CODE:
        return COUNTRY_TO_CODE[key]
    first = key.split(",")[0].split("-")[0].strip()
    return COUNTRY_TO_CODE.get(first, "")


def _canon_admin(token: str) -> str:
    t = re.sub(r"\s+", " ", (token or "").strip())
    if not t:
        return ""
    alias = ADMIN_ALIASES.get(t.lower())
    if alias:
        return alias
    # Title-case unknown admin labels
    return t


def _is_country_token(token: str) -> bool:
    """True only for bare country names, not admin labels like Brunei-Muara."""
    t = (token or "").strip().lower()
    if not t:
        return False
    return t in COUNTRY_TO_CODE


def _split_place_blob(blob: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"\s*,\s*", blob or "") if p.strip()]
    return parts


def parse_country_blob(blob: str) -> tuple[str, str, str]:
    """Parse scraped 'country' field that may embed admin/locality.

    Returns (country_name, country_code, leftover_place_blob).
    """
    raw = (blob or "").strip()
    if not raw:
        return "", "", ""
    # Already a code
    if re.fullmatch(r"[A-Z]{3}", raw.upper()) and canonical_code(raw) in CODE_TO_COUNTRY:
        code = canonical_code(raw)
        return country_name_for_code(code), code, ""

    parts = _split_place_blob(raw)
    if not parts:
        return "", "", ""

    first = parts[0]
    code = code_for_country_name(first)
    if code:
        return country_name_for_code(code), code, ", ".join(parts[1:])

    # "Malaysia Sabah" without comma
    m = COUNTRY_NAME_RE.match(raw)
    if m:
        name = m.group(1)
        code = code_for_country_name(name)
        rest = raw[m.end() :].strip(" ,-")
        return country_name_for_code(code), code, rest

    return raw, "", ""


def parse_location_parts(
    location: str,
    country_code: str = "",
) -> tuple[str, str]:
    """From a location string return (admin_area, locality)."""
    parts = _split_place_blob(location)
    if not parts:
        return "", ""

    # Drop trailing country duplicates ("Sabah, Malaysia")
    while parts and _is_country_token(parts[-1]):
        parts.pop()
    if not parts:
        return "", ""

    admins_for = ADMIN_COORDS.get(canonical_code(country_code), {})
    admin = ""
    locality_parts: list[str] = []

    for i, part in enumerate(parts):
        canon = _canon_admin(part)
        low = part.lower().strip()
        if low in ADMIN_ALIASES or canon in admins_for or low in {a.lower() for a in admins_for}:
            admin = _canon_admin(part) if low in ADMIN_ALIASES else (
                next((a for a in admins_for if a.lower() == low), canon)
            )
            locality_parts = parts[:i]
            # Also keep trailing non-admin bits after? usually admin is last
            if i < len(parts) - 1:
                # admin in middle — prefer last matching admin
                continue
            break
    else:
        # No known admin: last token as admin if short, else whole as locality
        if len(parts) == 1:
            token = parts[0]
            if len(token.split()) <= 3:
                admin = _canon_admin(token)
            else:
                locality_parts = parts
        else:
            admin = _canon_admin(parts[-1])
            locality_parts = parts[:-1]

    locality = ", ".join(locality_parts).strip()
    # Avoid admin == locality when identical
    if locality and admin and locality.lower() == admin.lower():
        locality = ""
    # Drop admin that is just the country name
    if admin and _is_country_token(admin):
        admin = ""
    return admin, locality


def infer_from_text(text: str, country_code: str = "") -> tuple[str, str]:
    """Infer (country_code, admin) from race name / location text."""
    blob = text or ""
    for pat, code, admin in PLACE_HINTS:
        if pat.search(blob):
            if country_code and canonical_code(country_code) != code:
                # Prefer matching country when known
                continue
            return code, admin
    if country_code:
        for pat, code, admin in PLACE_HINTS:
            if code == canonical_code(country_code) and pat.search(blob):
                return code, admin
    return canonical_code(country_code), ""


def coords_for(country_code: str, admin: str = "") -> tuple[float | None, float | None]:
    code = canonical_code(country_code)
    if not code:
        return None, None
    if admin:
        admin_map = ADMIN_COORDS.get(code, {})
        key = admin
        if key not in admin_map:
            # try alias
            key = ADMIN_ALIASES.get(admin.lower(), admin)
        if key in admin_map:
            lat, lng = admin_map[key]
            return lat, lng
        # case-insensitive
        for k, v in admin_map.items():
            if k.lower() == admin.lower():
                return v
    if code in COUNTRY_COORDS:
        return COUNTRY_COORDS[code]
    return None, None


def _admin_known(country_code: str, admin: str) -> bool:
    code = canonical_code(country_code)
    if not code or not admin:
        return False
    amap = ADMIN_COORDS.get(code, {})
    if admin in amap:
        return True
    return any(k.lower() == admin.lower() for k in amap)


def normalize_event_geo(event: dict[str, Any]) -> dict[str, Any]:
    """Return a shallow-copied event with cleaned country/region/locality/lat/lng."""
    import html
    import json

    e = dict(event)
    code = canonical_code(e.get("country_code") or "")
    country = (e.get("country") or "").strip()
    region = html.unescape((e.get("region") or "").strip())
    locality = html.unescape((e.get("locality") or "").strip())

    # Clean country field that embeds places
    if country and ("," in country or not code):
        cname, ccode, rest = parse_country_blob(country)
        if ccode:
            country = cname
            code = ccode
            if rest and not region:
                # Use rest as location material
                admin, loc = parse_location_parts(rest, code)
                region = region or admin
                locality = locality or loc
            elif rest and region:
                admin, loc = parse_location_parts(rest, code)
                locality = locality or loc or (rest if rest.lower() != region.lower() else "")

    if code and (not country or "," in country):
        country = country_name_for_code(code)

    # Existing region may be "Sabah, Malaysia" or a locality
    if region:
        admin, loc = parse_location_parts(region, code)
        if admin:
            region = admin
        if loc and not locality:
            locality = loc
        if region and _is_country_token(region):
            region = ""

    # Pull richer location from calendar-db raw JSON when present
    raw = e.get("raw")
    if isinstance(raw, str) and raw.strip().startswith("{"):
        try:
            payload = json.loads(raw)
            loc_blob = (payload.get("location") or "").strip()
            if loc_blob:
                admin, loc = parse_location_parts(loc_blob, code)
                if admin and (not region or region.lower() == country.lower()):
                    region = admin
                if loc and not locality:
                    locality = loc
                # If location is a single known admin, region is set; if single unknown, use as locality
                if not admin and not loc and loc_blob and not _is_country_token(loc_blob):
                    if not locality:
                        locality = loc_blob
        except Exception:
            pass

    # Map scraped venue blobs onto canonical state/province names
    region = _canon_admin(region)

    # Race-name / notes hints
    hint_blob = " ".join(
        filter(
            None,
            [
                e.get("name"),
                region,
                locality,
                e.get("notes"),
                country,
            ],
        )
    )
    hint_code, hint_admin = infer_from_text(hint_blob, code)
    if hint_code and not code:
        code = hint_code
        country = country_name_for_code(code)
    if hint_admin:
        if not region:
            region = hint_admin
        elif not _admin_known(code, region) and _admin_known(code or hint_code, hint_admin):
            if region and region.lower() != hint_admin.lower() and not locality:
                locality = region
            region = hint_admin
        else:
            # HK 9 Dragons series is on Lantau (not New Territories / generic HKG)
            name_l = (e.get("name") or "").lower()
            if (
                "9 dragons" in name_l
                and "langkawi" not in name_l
                and canonical_code(code) == "HKG"
                and hint_admin == "Lantau"
            ):
                region = "Lantau"

    # Final tidy
    region = _canon_admin(region)
    # Drop bare country names used as region, unless that label is also a
    # known admin centroid for this country (e.g. SGP → Singapore).
    if region and _is_country_token(region) and not _admin_known(code, region):
        region = ""
    if locality and region and locality.lower() == region.lower():
        locality = ""
    if locality and _is_country_token(locality) and not _admin_known(code, locality):
        locality = ""

    lat, lng = coords_for(code, region)
    e["country"] = country
    e["country_code"] = code
    e["region"] = region
    e["locality"] = locality
    e["lat"] = lat
    e["lng"] = lng
    return e


def enrich_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [normalize_event_geo(e) for e in events]


def locate_race_name(name: str, fallback_code: str = "") -> dict[str, Any]:
    """Resolve a race name to country / admin / coords for map pins."""
    code, admin = infer_from_text(name or "", fallback_code)
    if not code and fallback_code:
        code = canonical_code(fallback_code)
    if not admin and code:
        # second pass without country filter
        _, admin = infer_from_text(name or "")
        if not admin:
            code2, admin2 = infer_from_text(name or "")
            if code2 == code:
                admin = admin2
    lat, lng = coords_for(code, admin)
    return {
        "country": country_name_for_code(code) if code else "",
        "country_code": code,
        "region": admin,
        "locality": "",
        "lat": lat,
        "lng": lng,
    }
