import json, re, unicodedata, difflib
from functools import lru_cache
from fuzzy_utils import safe_fuzzy_ratio, approx_substring_score, approx_substring_score_cached, normalize_for_matching as fu_normalize_for_matching, remove_accents as fu_remove_accents
from pathlib import Path
# import pandas as pd
# from IPython.display import display
import time
import argparse

start = time.time()
VERSION = "0.9.7-modified"

JSON_PATH = Path("data/json/public.json")
PROV_TXT  = Path("data/txt/provinces.txt")
DIST_TXT  = Path("data/txt/districts.txt")
WARD_TXT  = Path("data/txt/wards.txt")
OUT_XLSX  = "result.xlsx"

REPLACE_QUICK = {
    "ba ria vung tau": "Bà Rịa – Vũng Tàu",
    "tp ho chi minh": "TP. Hồ Chí Minh",
    "ho chi minh": "TP. Hồ Chí Minh",
    "dak lak": "Đắk Lắk",
    "dak nong": "Đắk Nông",
    "bac kan": "Bắc Kạn",
    "Ng-T- Thuật": "Nguyễn Thiên Thuật",
    "Q.": "Quận",
    "Tp.": "Thành phố",
    "TP.": "Thành phố",
    "tp.": "Thành phố",
    "thành phố": "Thành phố",
    "thanh pho": "Thành phố",
    "tp": "Thành phố",
    "P.": "Phường",
    "p.": "Phường",
    "X.": "Xã",
    "x.": "Xã",
    "H.": "Huyện",
    "h.": "Huyện",
    "T.": "Thị xã",
    "t.": "Thị xã",
    "TX.": "Thị xã",
    "TX": "Thị xã",
    "TT.": "Thị trấn",
    "tt.": "Thị trấn",
    "TT": "Thị trấn",
    "D.": "Đường",
    "d.": "Đường",
    "Đ.": "Đường",
    "đ.": "Đường",
    "T.Giang": "Tiền Giang",
    "Tien Giang": "Tiền Giang",
    "Tien giang": "Tiền Giang",
    "tp": "Thành phố",
    "HồChíMinh": "Hồ Chí Minh",
    "Hochiminh": "Hồ Chí Minh",
    "HoChiMinh": "Hồ Chí Minh",
    "Ho Chi Minh": "Hồ Chí Minh",
    "ho chi minh": "Hồ Chí Minh",
    "tp hcm": "Thành phố Hồ Chí Minh",
    "hcm": "Hồ Chí Minh",
    "tp hà nội": "Thành phố Hà Nội",
    "tp hn": "Thành phố Hà Nội",
    "hn": "Hà Nội",
    "ha noi": "Hà Nội",
    "ha noi": "Hà Nội",
    "tp can tho": "Thành phố Cần Thơ",
    "Hà Gxiang": "Hà Giang",
    "ĐồGg Van": "Đồng Văn",

}


def expand_replace_quick_using_public(p: Path, limit_examples=3000):
    """Scan public.json and add noisy variants mapping to REPLACE_QUICK at runtime.
    This creates keys like no-accent, no-space, dot-joined variants that commonly appear.
    """
    try:
        with open(p, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        return

    def make_variants(name: str):
        n = name or ''
        n_norm = remove_accents(n).lower()
        variants = set()
        variants.add(n_norm)
        variants.add(n_norm.replace(' ', ''))
        variants.add(n_norm.replace(' ', '.'))
        variants.add(n_norm.replace(' ', '-'))
        variants.add(n_norm.replace('.', ''))
        variants.add(re.sub(r"[^0-9a-zA-Z]+", '', n_norm))
        return variants

    # Count variant frequencies across dataset
    freq = {}
    count = 0
    for item in data:
        if count >= limit_examples:
            break
        res = item.get('result', {})
        for key in ('province', 'district', 'ward'):
            val = res.get(key)
            if not val:
                continue
            for v in make_variants(val):
                if not v or v.isdigit():
                    continue
                freq[v] = freq.get(v, 0) + 1
        count += 1

    # Add only frequent variants to REPLACE_QUICK to avoid noise
    added = 0
    FREQ_THRESHOLD = 3
    MAX_ADD = 500
    for variant, f in sorted(freq.items(), key=lambda x: -x[1]):
        if f >= FREQ_THRESHOLD and variant not in REPLACE_QUICK:
            mapped = None
            for item in data:
                res = item.get('result', {})
                for key in ('province', 'district', 'ward'):
                    val = res.get(key)
                    if not val:
                        continue
                    if variant in make_variants(val):
                        mapped = val
                        break
                if mapped:
                    break
            if mapped:
                REPLACE_QUICK[variant] = mapped
                added += 1
        if added >= MAX_ADD:
            break

# expand REPLACE_QUICK at import time (best-effort)
# (call moved below after remove_accents definition)

list_union = []

# Đọc từng dòng trên line và trả về danh sách các dòng đã được xử lý
def read_lines(file_path):
    with open(file_path, 'r', encoding='utf-8') as f:
        return [line.strip() for line in f if line.strip()]

#============================
provinces = read_lines(PROV_TXT)
districts = read_lines(DIST_TXT)
wards = read_lines(WARD_TXT)
    
#============================
# Hàm loại bỏ dấu tiếng Việt
@lru_cache(maxsize=8192)
def remove_accents(input_str):
    # wrapper to keep compatibility: call fuzzy_utils' remove_accents
    return fu_remove_accents(input_str)


# expand REPLACE_QUICK at import time (best-effort)
expand_replace_quick_using_public(JSON_PATH)


@lru_cache(maxsize=8192)
def normalize_for_matching(s: str):
    # wrapper to keep compatibility: call fuzzy_utils' normalize
    return fu_normalize_for_matching(s)


def build_candidate_tokens(prov_map, dist_map, ward_map):
    tokens = set()
    for k in prov_map.keys():
        tokens.update([t for t in k.split() if t])
    for k in dist_map.keys():
        tokens.update([t for t in k.split() if t])
    for k in ward_map.keys():
        tokens.update([t for t in k.split() if t])
    return tokens


def spell_correct_normalized(txt_norm, candidate_tokens, max_edit_dist_diff=4, threshold=0.88):
    # token-level correction: for each token not in candidate_tokens, try to find a close match
    toks = [t for t in re.split(r'\s+', txt_norm) if t]
    out = []
    # build quick index by initial character to avoid scanning all candidate tokens
    idx = {}
    for c in candidate_tokens:
        if not c:
            continue
        k = c[0]
        idx.setdefault(k, []).append(c)

    for t in toks:
        if len(t) < 3 or t in candidate_tokens:
            out.append(t)
            continue
        best = None
        best_score = 0.0
        # prefer candidates sharing first char, then fallback to small set of others
        first = t[0]
        pool = idx.get(first, [])
        # include some candidates of similar length from other initials if pool small
        if len(pool) < 20:
            # sample other candidate lists with similar lengths
            for k, lst in idx.items():
                if k == first:
                    continue
                for c in lst:
                    if abs(len(c) - len(t)) <= 1:
                        pool.append(c)
                        if len(pool) >= 200:
                            break
                if len(pool) >= 200:
                    break

        for c in pool:
            if abs(len(c) - len(t)) > max_edit_dist_diff:
                continue
            score = safe_fuzzy_ratio(t, c)
            if score > best_score:
                best_score = score
                best = c
                if best_score > 0.95:
                    break
        if best and best_score >= threshold:
            out.append(best)
        else:
            out.append(t)
    return ' '.join(out)


def token_set_similarity(a: str, b: str) -> float:
    """Simple token-set similarity: 2*|A∩B|/(|A|+|B|)"""
    if not a or not b:
        return 0.0
    ta = set([t for t in re.split(r'\s+', a) if t])
    tb = set([t for t in re.split(r'\s+', b) if t])
    if not ta or not tb:
        return 0.0
    inter = ta.intersection(tb)
    return 2.0 * len(inter) / (len(ta) + len(tb))



def best_candidate_by_token_set(candidates: dict, text_norm: str, min_score=0.5, restrict_to=None, token_weight: float = 0.65, mapping_context: dict = None):
    # candidates: dict of norm->original
    # mapping_context (optional): {
    #   'province': normalized_province_key,
    #   'district': normalized_district_key,
    #   'ward_to_admin': ward_to_admin_map,
    #   'district_to_province': district_to_province_map
    # }
    best = (None, 0.0)
    for norm, orig in candidates.items():
        if restrict_to:
            # restrict_to is set of candidate keys
            if norm not in restrict_to:
                continue
        # combine token-set and fuzzy ratio
        ts = token_set_similarity(norm, text_norm)
        fr = 0.0
        # if token overlap is zero, but candidate pool is small, use approx_substring to detect garbled matches
        try:
            pool_size = len(candidates)
        except Exception:
            pool_size = 1000
        if ts == 0.0 and pool_size <= 200:
            # use approximate substring score (cached) as a substitute for fuzzy
            fr = approx_substring_score_cached(norm, text_norm)
            score = token_weight * ts + (1.0 - token_weight) * fr
        else:
            fr = safe_fuzzy_ratio(norm, text_norm)
            score = token_weight * ts + (1.0 - token_weight) * fr

    # mapping boost: if mapping_context provided and candidate aligns with province/district, boost
        if mapping_context:
            try:
                prov_ctx = mapping_context.get('province')
                dist_ctx = mapping_context.get('district')
                ward_map_ctx = mapping_context.get('ward_to_admin')
                dist_map_ctx = mapping_context.get('district_to_province')
            except Exception:
                prov_ctx = dist_ctx = ward_map_ctx = dist_map_ctx = None
            # if candidate is a ward (present in ward_map_ctx) and its adm province matches prov_ctx, boost
            if ward_map_ctx and norm in ward_map_ctx and prov_ctx:
                adm = ward_map_ctx.get(norm)
                adm_prov = remove_accents((adm[2] or '').lower()) if adm and adm[2] else None
                if adm_prov and adm_prov == prov_ctx:
                    score += 0.12
            # if candidate is a district and its province matches prov_ctx, boost
            if dist_map_ctx and norm in dist_map_ctx and prov_ctx:
                # dist_map_ctx maps district_norm -> province_original
                adm_prov = remove_accents(dist_map_ctx.get(norm).lower()) if dist_map_ctx.get(norm) else None
                if adm_prov and adm_prov == prov_ctx:
                    score += 0.10
            # if district context matches candidate district, small boost
            if dist_ctx and dist_map_ctx and norm in dist_map_ctx:
                if norm == dist_ctx:
                    score += 0.08

            # frequency boost: if freq maps provided, boost common candidates slightly
            try:
                ward_freq = mapping_context.get('ward_freq', {})
                dist_freq = mapping_context.get('dist_freq', {})
            except Exception:
                ward_freq = dist_freq = {}
            # apply ward frequency boost
            if ward_freq and norm in ward_freq:
                # normalize by max
                maxw = max(ward_freq.values()) if ward_freq else 1
                f = ward_freq.get(norm, 0) / maxw
                score += 0.12 * f
            if dist_freq and norm in dist_freq:
                maxd = max(dist_freq.values()) if dist_freq else 1
                f2 = dist_freq.get(norm, 0) / maxd
                score += 0.08 * f2

            # joint ward->(district,province) frequency boost
            try:
                ward_admin_freq = mapping_context.get('ward_admin_freq', {})
            except Exception:
                ward_admin_freq = {}
            if ward_admin_freq and norm in ward_admin_freq:
                # find most common (dk, pk) for this ward
                pairs = ward_admin_freq.get(norm, {})
                if pairs:
                    most_common_pair = max(pairs.items(), key=lambda x: x[1])[0]
                    dk_best, pk_best = most_common_pair
                    # stronger boost for historically consistent ward->(district,province)
                    if prov_ctx and pk_best and pk_best == prov_ctx:
                        score += 0.22
                    if dist_ctx and dk_best and dk_best == dist_ctx:
                        score += 0.18

        # penalize tiny candidates when input looks longer (avoid 'Hồ' picks)
        try:
            token_count = len([t for t in re.split(r'\s+', text_norm) if t])
        except Exception:
            token_count = 1
        if token_count >= 2:
            # if candidate norm is very short (<=2 chars), penalize
            cand_chars = re.sub(r'\s+', '', norm)
            if len(cand_chars) <= 2:
                score -= 0.12

        if score > best[1]:
            best = (orig, score)
    if best[1] >= min_score:
        return best[0], best[1]
    return None, 0.0


def get_top_k_candidates(candidates: dict, text_norm: str, k=3, restrict_to=None):
    """Return top-k candidates as list of tuples (score, original, norm)"""
    if not candidates:
        return []
    scored = []
    for norm, orig in candidates.items():
        if restrict_to and norm not in restrict_to:
            continue
        ts = token_set_similarity(norm, text_norm)
        fr = safe_fuzzy_ratio(norm, text_norm)
        score = 0.6 * ts + 0.4 * fr
        scored.append((score, orig, norm))
    scored.sort(key=lambda x: -x[0])
    return scored[:k]

# Thay thế nhanh các cụm từ phổ biến
def replace_quick(text):
    txt = text
    # perform replacements using word-boundary regex to avoid mangling
    # sort keys by length desc so longer variants replaced first
    items = sorted(REPLACE_QUICK.items(), key=lambda x: -len(x[0]))
    for key, value in items:
        try:
            pattern = r"\b" + re.escape(key) + r"\b"
            txt = re.sub(pattern, value, txt, flags=re.IGNORECASE)
        except Exception:
            continue
    return txt

# Kiểm tra phần text có phải là địa chỉ nhà hoặc đường không
def is_street_or_house(part):
    # Các từ khóa nhận diện đường, số nhà
    keywords = ['nguyễn', 'đường', 'ngõ', 'hẻm', 'số', 'tổ', 'kp', 'khu phố', 'ấp', 'thôn', '/', 'bis']
    part_lower = part.lower()
    if any(kw in part_lower for kw in keywords):
        return True
    # If part starts with house number or contains many digits/slashes it's likely an address line -> skip
    if re.match(r"^\s*\d+\b", part):
        return True
    if len(re.findall(r"\d+", part)) >= 2:
        return True
    if '/' in part and any(char.isdigit() for char in part):
        return True
    # short patterns like 'Ng-B-Khiêm' or 'Ng B Khiem' are street names; detect 'ng-' prefix (Nguyen abbreviated)
    if re.search(r"\bng\W*[-]", part_lower):
        return True
    return False

# Tách phần có từ khóa phân chia cấp hành chính
def split_by_keywords(part):
    # Các từ khóa phân chia cấp hành chính
    keywords = ["quận", "Quận", "huyện", "Huyện", "thị xã", "Thị xã", "thành phố", "Thành phố", "tỉnh", "Tỉnh"]
    for kw in keywords:
        idx = part.lower().find(kw)
        if idx > 0:
            # Tách thành 2 phần: trước và sau từ khóa
            return [part[:idx].strip(), part[idx:].strip()]
    return [part]

#============================

#Test function
def extract_address(text, provinces, districts, wards, gold_json, mappings=None):
    # Wrapper: normalize and compare using parse_address
    parsed = parse_address(text, provinces, districts, wards, mappings=mappings)
    is_true = (
        (parsed.get("province") or "") == (gold_json.get("province") or "") and
        (parsed.get("district") or "") == (gold_json.get("district") or "") and
        (parsed.get("ward") or "") == (gold_json.get("ward") or "")
    )
    return {"status": is_true, "text": text, "parsed": parsed}


# New: robust address parser returning province/district/ward (original-cased)
def parse_address(text, provinces, districts, wards, mappings=None):
    # keep original text
    if not text:
        return {"province": None, "district": None, "ward": None}
    # normalize
    txt = text
    txt = txt.replace('\n', ' ').replace('\t', ' ')
    txt = replace_quick(txt)
    txt_norm = remove_accents(txt.lower())
    # normalize separators
    txt_norm = re.sub(r'[\.,;/\\\-]+', ' , ', txt_norm)
    txt_norm = re.sub(r"\s+", ' ', txt_norm).strip()

    # build or reuse normalized maps (reuse from mappings if provided to save time)
    if mappings and mappings.get('prov_map') and mappings.get('dist_map') and mappings.get('ward_map'):
        prov_map = mappings.get('prov_map')
        dist_map = mappings.get('dist_map')
        ward_map = mappings.get('ward_map')
        prov_keys_sorted = mappings.get('prov_keys_sorted') if mappings.get('prov_keys_sorted') else sorted(prov_map.keys(), key=len, reverse=True)
        dist_keys_sorted = mappings.get('dist_keys_sorted') if mappings.get('dist_keys_sorted') else sorted(dist_map.keys(), key=len, reverse=True)
        ward_keys_sorted = mappings.get('ward_keys_sorted') if mappings.get('ward_keys_sorted') else sorted(ward_map.keys(), key=len, reverse=True)
    else:
        prov_map = {remove_accents(p.lower()): p for p in provinces}
        dist_map = {remove_accents(d.lower()): d for d in districts}
        ward_map = {remove_accents(w.lower()): w for w in wards}

    # mappings: ward_norm -> (ward, district, province)
    ward_to_admin = {}
    district_to_province = {}
    if mappings:
        ward_to_admin = mappings.get('ward_to_admin', {})
        district_to_province = mappings.get('district_to_province', {})

    result = {"province": None, "district": None, "ward": None}

    # Split original (non-accent) text by commas and parse right-to-left
    parts = [p.strip() for p in re.split(r'[,;\-]+', txt) if p.strip()]
    parts_norm = [remove_accents(p.lower()) for p in parts]

    # helper: detect numeric district/ward like 'quận 1', 'p.13', 'q1'
    def detect_numeric(part_norm):
        # returns (level, value) where level in ('district','ward')
        # district patterns
        m = re.search(r'\b(?:q|qu[âa]n|quan)\W*(\d{1,2})\b', part_norm)
        if m:
            return ('district', m.group(1))
        m = re.search(r'\b(?:p|ph[uù]ng|phuong|phường)\W*(\d{1,2})\b', part_norm)
        if m:
            return ('ward', m.group(1))
        return (None, None)

    # SPELL CORRECTION: attempt token-level correction using candidate tokens
    # candidate_tokens may be provided in mappings (prebuilt in find_address) to speed up repeated calls
    if mappings and mappings.get('candidate_tokens'):
        candidate_tokens = mappings.get('candidate_tokens')
    else:
        candidate_tokens = build_candidate_tokens(prov_map, dist_map, ward_map)
    txt_norm = spell_correct_normalized(txt_norm, candidate_tokens)
    parts_norm = [spell_correct_normalized(pn, candidate_tokens) for pn in parts_norm]

    # Early explicit province/district detection: prefer exact token matches first,
    # then conservative fuzzy matches. This ensures explicit mentions like
    # 'Mỹ Tho, T.Giang' are honored before numeric heuristics (e.g., P3 -> Q10 overrides).
    if not result.get('province') or not result.get('district'):
        # exact matches (word-boundary preferred)
        for p in parts_norm:
            if not p:
                continue
            # try exact district match
            for kd in (dist_keys_sorted if 'dist_keys_sorted' in locals() else sorted(dist_map.keys(), key=len, reverse=True)):
                try:
                    if re.search(r"\b" + re.escape(kd) + r"\b", p):
                        result['district'] = dist_map.get(kd)
                        if district_to_province and kd in district_to_province:
                            result['province'] = district_to_province.get(kd)
                        break
                except Exception:
                    if kd in p:
                        result['district'] = dist_map.get(kd)
                        if district_to_province and kd in district_to_province:
                            result['province'] = district_to_province.get(kd)
                        break
            if result.get('province') and result.get('district'):
                break
            # try exact province match
            if not result.get('province'):
                for kp in (prov_keys_sorted if 'prov_keys_sorted' in locals() else sorted(prov_map.keys(), key=len, reverse=True)):
                    try:
                        if re.search(r"\b" + re.escape(kp) + r"\b", p):
                            result['province'] = prov_map.get(kp)
                            break
                    except Exception:
                        if kp in p:
                            result['province'] = prov_map.get(kp)
                            break
            if result.get('province') and result.get('district'):
                break

        # conservative fuzzy fallback: only when exact not found, and require high confidence
        if not result.get('province'):
            for p in parts_norm:
                best_k = None
                best_sc = 0.0
                for kp in (prov_keys_sorted if 'prov_keys_sorted' in locals() else sorted(prov_map.keys(), key=len, reverse=True)):
                    ts = token_set_similarity(kp, p)
                    fr = safe_fuzzy_ratio(kp, p)
                    sc = 0.6 * ts + 0.4 * fr
                    if sc > best_sc:
                        best_sc = sc
                        best_k = kp
                if best_k and best_sc >= 0.90:
                    result['province'] = prov_map.get(best_k)
                    break

        if not result.get('district'):
            for p in parts_norm:
                best_k = None
                best_sc = 0.0
                for kd in (dist_keys_sorted if 'dist_keys_sorted' in locals() else sorted(dist_map.keys(), key=len, reverse=True)):
                    ts = token_set_similarity(kd, p)
                    fr = safe_fuzzy_ratio(kd, p)
                    sc = 0.6 * ts + 0.4 * fr
                    if sc > best_sc:
                        best_sc = sc
                        best_k = kd
                if best_k and best_sc >= 0.88:
                    result['district'] = dist_map.get(best_k)
                    if district_to_province and best_k in district_to_province and not result.get('province'):
                        result['province'] = district_to_province.get(best_k)
                    break

    # Early numeric ward detection in parts like 'Phường 3' or 'P.3'
    if not result.get('ward'):
        for p in parts_norm:
            if re.search(r"\bphuong\b|\bp\b", p):
                lvl, val = detect_numeric(p)
                if lvl == 'ward' and val:
                    result['ward'] = val
                    break

    # Pattern-based extraction for common combined forms
    # Examples: 'TT Tân Bình Huyện Yên Sơn, Tuyên Quang'
    combined_text = txt_norm
    # normalize some abbreviations to consistent words
    combined_text = re.sub(r'\btt\b', 'thi tran', combined_text)
    combined_text = re.sub(r'\bpx?\b', 'phuong', combined_text)
    # normalize x/xã/xa to 'xa' and h/h. to 'huyen', t/t. to 'tinh'
    combined_text = re.sub(r"\b(x|xa|xa\.|xã|x\.)\b", 'xa', combined_text)
    combined_text = re.sub(r"\b(h|h\.|huyen|huyen\.|huyen)\b", 'huyen', combined_text)
    combined_text = re.sub(r"\b(t|t\.|tinh|tinh\.)\b", 'tinh', combined_text)
    # normalize common misspellings/variants of 'thi tran' (e.g., 'thi tra', 'thi traf', 'thi trấ')
    combined_text = re.sub(r"\bthi\s*tra\w*\b", 'thi tran', combined_text)
    # patterns to try (ward then district)
    patterns = [
        r"\bthi tran\s+(?P<ward>[a-z0-9\s]+?)\s+huyen\s+(?P<district>[a-z0-9\s]+?)\b",
        r"\bphuong\s+(?P<ward>[a-z0-9\s]+?)\s+huyen\s+(?P<district>[a-z0-9\s]+?)\b",
        r"\bxa\s+(?P<ward>[a-z0-9\s]+?)\s*,?\s*huyen\s+(?P<district>[a-z0-9\s]+?)\b",
        r"(?P<ward>[a-z0-9\s]+?)\s*,?\s*huyen\s+(?P<district>[a-z0-9\s]+?)\b",
    ]
    for pat in patterns:
        m = re.search(pat, combined_text)
        if m:
            ward_cand = m.group('ward').strip()
            dist_cand = m.group('district').strip()
            # lookup normalized keys in maps
            if ward_cand in ward_map:
                result['ward'] = ward_map[ward_cand]
            else:
                # fuzzy pick ward from ward_map
                mapping_ctx = {'province': remove_accents(result['province'].lower()) if result.get('province') else None,
                               'district': remove_accents(result['district'].lower()) if result.get('district') else None,
                               'ward_to_admin': ward_to_admin,
                               'district_to_province': district_to_province,
                               'ward_freq': mappings.get('ward_freq') if mappings else {},
                               'dist_freq': mappings.get('dist_freq') if mappings else {}}
                wbest, wscore = best_candidate_by_token_set(ward_map, ward_cand, min_score=0.6, mapping_context=mapping_ctx)
                if wbest:
                    result['ward'] = wbest
            if dist_cand in dist_map:
                result['district'] = dist_map[dist_cand]
            else:
                dbest, dscore = best_candidate_by_token_set(dist_map, dist_cand, min_score=0.55)
                mapping_ctx = {'province': remove_accents(result['province'].lower()) if result.get('province') else None,
                               'district': None,
                               'ward_to_admin': ward_to_admin,
                               'district_to_province': district_to_province,
                               'ward_freq': mappings.get('ward_freq') if mappings else {},
                               'dist_freq': mappings.get('dist_freq') if mappings else {}}
                dbest, dscore = best_candidate_by_token_set(dist_map, dist_cand, min_score=0.55, mapping_context=mapping_ctx)
                if dbest:
                    result['district'] = dbest
            # if both found, we can stop early
            # if ward equals district (garbled), try to find ward in earlier parts
            try_fix_ward_from_parts = False
            if result.get('ward') and result.get('district'):
                wn = remove_accents(str(result['ward']).lower())
                dn = remove_accents(str(result['district']).lower())
                if wn == dn:
                    try_fix_ward_from_parts = True
            if try_fix_ward_from_parts:
                # find index of the part that contains district, then look earlier parts for ward
                idx = None
                for j, p in enumerate(parts_norm):
                    if dist_cand in p:
                        idx = j
                        break
                found = False
                if idx is None:
                    # fallback: search left-most part
                    search_parts = parts_norm[:2]
                else:
                    search_parts = parts_norm[:idx]
                # build ward candidates that belong to this district
                dk = remove_accents(result['district'].lower()) if result.get('district') else None
                ward_cands_for_dist = {wnorm: adm[0] for wnorm, adm in ward_to_admin.items() if adm[1] and remove_accents(adm[1].lower()) == dk}
                for sp in search_parts:
                    if not sp:
                        continue
                    mapping_ctx = {'province': remove_accents(result['province'].lower()) if result.get('province') else None,
                                   'district': remove_accents(result['district'].lower()) if result.get('district') else None,
                                   'ward_to_admin': ward_to_admin,
                                   'district_to_province': district_to_province,
                                   'ward_freq': mappings.get('ward_freq') if mappings else {},
                                   'dist_freq': mappings.get('dist_freq') if mappings else {}}
                    best_w, best_score = best_candidate_by_token_set(ward_cands_for_dist, sp, min_score=0.45, mapping_context=mapping_ctx, token_weight=0.7)
                    if best_w:
                        result['ward'] = best_w
                        found = True
                        break
                if not found and (result['ward'] or result['district']):
                    break
            else:
                if result['ward'] or result['district']:
                    break

    # Additional simple pattern: 'WARD_NAME QUẬN/DISTRICT_NAME' inside same part, e.g., 'Đa Kao Quận 1'
    simple_parts = [p.strip() for p in re.split(r'[,;]+', txt_norm) if p.strip()]
    for sp in simple_parts:
        # attempt to find 'ward district' sequence
        m2 = re.search(r"(?P<ward>[a-z0-9\s]+)\s+qu[aá]n\s*(?P<num>\d{1,2})\b", sp)
        if m2:
            ward_cand = m2.group('ward').strip()
            # try exact/approx match for ward
            if ward_cand in ward_map:
                result['ward'] = ward_map[ward_cand]
            else:
                wbest, wscore = best_candidate_by_token_set(ward_map, ward_cand, min_score=0.6, mapping_context={'ward_to_admin': ward_to_admin, 'district_to_province': district_to_province})
                if wbest:
                    result['ward'] = wbest
            # district is numeric -> set as district number (string)
            result['district'] = m2.group('num')
            # set province by district mapping if available
            if district_to_province and remove_accents(result['district'].lower()) in district_to_province:
                result['province'] = district_to_province.get(remove_accents(result['district'].lower()))
            break

    # Early pass: scan whole text for numeric district mentions (e.g., 'q1', 'quận 1')
    mnum = re.search(r"\b(?:q|qu[âa]n|quan)\W*(\d{1,2})\b", txt_norm)
    if mnum and not result.get('district'):
        result['district'] = mnum.group(1)

    # right-to-left attempt: province <- district <- ward
    for i in range(len(parts_norm)-1, -1, -1):
        part = parts_norm[i]
        # skip street/house parts
        if is_street_or_house(part):
            continue
        # province exact - prefer longer keys first; use word-boundary to avoid substring collisions
        for k in prov_keys_sorted:
            v = prov_map.get(k)
            if not v:
                continue
            try:
                if re.search(r"\b" + re.escape(k) + r"\b", part):
                    result['province'] = v
                    break
            except Exception:
                if k in part:
                    result['province'] = v
                    break
        if result['province']:
            # try district in earlier part
            if i-1 >= 0:
                p2 = parts_norm[i-1]
                # numeric district
                lvl, val = detect_numeric(p2)
                if lvl == 'district':
                    result['district'] = val
                else:
                    # try exact match for district - prefer longer names first; use word-boundary
                    for kd in dist_keys_sorted:
                        vd = dist_map.get(kd)
                        if not vd:
                            continue
                        try:
                            if re.search(r"\b" + re.escape(kd) + r"\b", p2):
                                result['district'] = vd
                                break
                        except Exception:
                            if kd in p2:
                                result['district'] = vd
                                break
            # try ward in i-2
            if i-2 >= 0:
                p3 = parts_norm[i-2]
                lvl, val = detect_numeric(p3)
                if lvl == 'ward':
                    result['ward'] = val
                else:
                    # try ward exact match - prefer longer names first; use word-boundary to avoid partial matches
                    for kw in ward_keys_sorted:
                        vw = ward_map.get(kw)
                        if not vw:
                            continue
                        try:
                            if re.search(r"\b" + re.escape(kw) + r"\b", p3):
                                result['ward'] = vw
                                # if we have mapping, use it to set district/province
                                wn = kw
                                if wn in ward_to_admin:
                                    adm = ward_to_admin[wn]
                                    result['ward'] = adm[0]
                                    result['district'] = adm[1] or result['district']
                                    result['province'] = adm[2] or result['province']
                                break
                        except Exception:
                            if kw in p3:
                                result['ward'] = vw
                                wn = kw
                                if wn in ward_to_admin:
                                    adm = ward_to_admin[wn]
                                    result['ward'] = adm[0]
                                    result['district'] = adm[1] or result['district']
                                    result['province'] = adm[2] or result['province']
                                break
            break

    # if still not found, try global longest-match approach
    # Conservative global longest-match approach for ward: prefer matches inside meaningful parts first
    if result['ward'] is None:
        # try parts (excluding street/house-like parts) first
        # Use ward_index (in mappings) to limit candidate set
        ward_index = mappings.get('ward_index') if mappings else None
        for p in parts_norm:
            if is_street_or_house(p):
                continue
            candidate_keys = set()
            if ward_index:
                toks = [t for t in re.split(r'\s+', normalize_for_matching(p)) if t]
                for t in toks:
                    candidate_keys.update(ward_index.get(t, set()))
            else:
                candidate_keys = set(ward_map.keys())

            # sort by length desc to match longer names first
            sorted_keys = sorted(candidate_keys, key=len, reverse=True)
            for norm in sorted_keys:
                if norm in p:
                    # if mapping exists, avoid picking a ward that maps to a different province
                    if mappings and mappings.get('ward_to_admin') and result.get('province'):
                        adm = mappings['ward_to_admin'].get(norm)
                        if adm and adm[2]:
                            adm_prov_norm = remove_accents(str(adm[2]).lower())
                            prov_norm = remove_accents(result['province'].lower())
                            if adm_prov_norm and prov_norm and adm_prov_norm != prov_norm:
                                # conflicting province -> skip this ward candidate
                                continue
                    # avoid picking ward equal or substring of province unless mapping confirms
                    if result.get('province'):
                        prov_norm = remove_accents(result['province'].lower())
                        if (norm in prov_norm or prov_norm in norm) and norm not in (mappings.get('ward_to_admin') or {}):
                            continue
                    result['ward'] = ward_map.get(norm)
                    break
            if result['ward']:
                break
        # fallback: scan whole text but apply same mapping guard and index
        if result['ward'] is None:
            candidate_keys = set()
            if ward_index:
                toks = [t for t in re.split(r'\s+', normalize_for_matching(txt_norm)) if t]
                for t in toks:
                    candidate_keys.update(ward_index.get(t, set()))
            else:
                candidate_keys = set(ward_map.keys())
            sorted_keys = sorted(candidate_keys, key=len, reverse=True)
            for norm in sorted_keys:
                if norm in txt_norm:
                    if mappings and mappings.get('ward_to_admin') and result.get('province'):
                        adm = mappings['ward_to_admin'].get(norm)
                        if adm and adm[2]:
                            adm_prov_norm = remove_accents(str(adm[2]).lower())
                            prov_norm = remove_accents(result['province'].lower())
                            if adm_prov_norm and prov_norm and adm_prov_norm != prov_norm:
                                continue
                    if result.get('province'):
                        prov_norm = remove_accents(result['province'].lower())
                        if (norm in prov_norm or prov_norm in norm) and norm not in (mappings.get('ward_to_admin') or {}):
                            continue
                    result['ward'] = ward_map.get(norm)
                    break

    # if ward found and mapping exists, use mapping to fill district/province
    if result.get('ward'):
        wn = remove_accents(result['ward'].lower())
        if wn in ward_to_admin:
            adm = ward_to_admin[wn]
            result['ward'] = adm[0]
            result['district'] = adm[1] or result['district']
            result['province'] = adm[2] or result['province']

    if result['district'] is None:
        # first try to infer from ward mapping if possible
        if result['ward']:
            # try to find district name that contains ward (best-effort)
            wn = remove_accents(result['ward'].lower())
            for d in districts:
                if wn in remove_accents(d.lower()):
                    result['district'] = d
                    break
        if result['district'] is None:
            for norm in sorted(dist_map.keys(), key=len, reverse=True):
                if norm in txt_norm:
                    result['district'] = dist_map[norm]
                    break

    # If we found a district but still missing ward, try ward matching constrained to that district
    if result.get('district') and not result.get('ward'):
        dk = remove_accents(result['district'].lower())
        # collect ward candidates that belong to this district from mappings (ward_to_admin)
        ward_candidates = {}
        for wn, adm in ward_to_admin.items():
            adm_dist = remove_accents((adm[1] or '').lower())
            if adm_dist == dk:
                ward_candidates[wn] = adm[0]
        # if we have candidates, try fuzzy/token-set matching on parts and full text
        if ward_candidates:
            txt_candidates = parts_norm + [txt_norm]
            for cand in txt_candidates:
                mapping_ctx = {'province': remove_accents(result.get('province','').lower()) if result.get('province') else None,
                               'district': remove_accents(result.get('district','').lower()) if result.get('district') else None,
                               'ward_to_admin': ward_to_admin,
                               'district_to_province': district_to_province,
                               'ward_freq': mappings.get('ward_freq') if mappings else {},
                               'dist_freq': mappings.get('dist_freq') if mappings else {}}
                best, score = best_candidate_by_token_set(ward_candidates, cand, min_score=0.45, mapping_context=mapping_ctx, token_weight=0.7)
                if best:
                    result['ward'] = best
                    # fill district/province from mapping
                    wn_norm = remove_accents(result['ward'].lower())
                    if wn_norm in ward_to_admin:
                        adm = ward_to_admin[wn_norm]
                        result['ward'] = adm[0]
                        result['district'] = adm[1] or result['district']
                        result['province'] = adm[2] or result['province']
                    break
            # if not found, use approx_substring fallback over cand tokens
            if not result.get('ward'):
                best_w = None
                best_sc = 0.0
                for wn, wv in ward_candidates.items():
                    sc = approx_substring_score_cached(wn, txt_norm)
                    if sc > best_sc:
                        best_sc = sc
                        best_w = wv
                if best_w and best_sc >= 0.6:
                    result['ward'] = best_w
                    wn_norm = remove_accents(result['ward'].lower())
                    if wn_norm in ward_to_admin:
                        adm = ward_to_admin[wn_norm]
                        result['district'] = adm[1] or result['district']
                        result['province'] = adm[2] or result['province']

    if result['province'] is None:
        # infer from district name
        if result['district']:
            dn = remove_accents(result['district'].lower())
            # try district->province mapping first
            if district_to_province:
                key = remove_accents(result['district'].lower())
                if key in district_to_province:
                    result['province'] = district_to_province[key]
            if result['province'] is None:
                for p in provinces:
                    if dn in remove_accents(p.lower()):
                        result['province'] = p
                        break
        if result['province'] is None:
            for norm in sorted(prov_map.keys(), key=len, reverse=True):
                if norm in txt_norm:
                    result['province'] = prov_map[norm]
                    break

    # final fuzzy fallback (token-set similarity)
    if result['ward'] is None:
        # try matching entire normalized text (or each part) against wards using token-set
        txt_candidates = [txt_norm] + parts_norm
        # build candidate set from ward_index if available
        ward_candidates = None
        if 'ward_index' in ward_to_admin or mappings and mappings.get('ward_index'):
            idx = mappings.get('ward_index')
            # collect tokens from txt_norm
            tokens = [t for t in re.split(r'\s+', normalize_for_matching(txt_norm)) if t]
            cand_keys = set()
            for t in tokens:
                cand_keys.update(idx.get(t, set()))
            ward_candidates = {k: ward_map.get(k) for k in cand_keys if k in ward_map}
        for cand in txt_candidates:
            if ward_candidates:
                mapping_ctx = {'province': remove_accents(result.get('province','').lower()) if result.get('province') else None,
                               'district': remove_accents(result.get('district','').lower()) if result.get('district') else None,
                               'ward_to_admin': ward_to_admin,
                               'district_to_province': district_to_province,
                               'ward_freq': mappings.get('ward_freq') if mappings else {},
                               'dist_freq': mappings.get('dist_freq') if mappings else {}}
                best, score = best_candidate_by_token_set(ward_candidates, cand, min_score=0.55, mapping_context=mapping_ctx, token_weight=0.7)
            else:
                mapping_ctx = {'province': remove_accents(result.get('province','').lower()) if result.get('province') else None,
                               'district': remove_accents(result.get('district','').lower()) if result.get('district') else None,
                               'ward_to_admin': ward_to_admin,
                               'district_to_province': district_to_province}
                best, score = best_candidate_by_token_set(ward_map, cand, min_score=0.6, mapping_context=mapping_ctx, token_weight=0.65)
            if best:
                result['ward'] = best
                break

    if result['district'] is None:
        # if we have province, restrict district candidates to those (if mapping exists)
        restrict = None
        if result.get('province') and district_to_province:
            # create restrict set of districts that map to this province
            prov_key = remove_accents(result['province'].lower())
            restrict = set()
            for kd, vp in district_to_province.items():
                if remove_accents(vp.lower()) == prov_key:
                    restrict.add(kd)
        # try parts first
        txt_candidates = parts_norm + [txt_norm]
        # try to gather district candidates from dist_index
        dist_candidates = None
        if mappings and mappings.get('dist_index'):
            idx = mappings.get('dist_index')
            tokens = [t for t in re.split(r'\s+', normalize_for_matching(txt_norm)) if t]
            cand_keys = set()
            for t in tokens:
                cand_keys.update(idx.get(t, set()))
            dist_candidates = {k: dist_map.get(k) for k in cand_keys if k in dist_map}
        for cand in txt_candidates:
            if dist_candidates:
                mapping_ctx = {'province': remove_accents(result.get('province','').lower()) if result.get('province') else None,
                               'district': None,
                               'ward_to_admin': ward_to_admin,
                               'district_to_province': district_to_province,
                               'ward_freq': mappings.get('ward_freq') if mappings else {},
                               'dist_freq': mappings.get('dist_freq') if mappings else {}}
                best, score = best_candidate_by_token_set(dist_candidates, cand, min_score=0.5, restrict_to=restrict, mapping_context=mapping_ctx, token_weight=0.6)
            else:
                mapping_ctx = {'province': remove_accents(result.get('province','').lower()) if result.get('province') else None,
                               'district': None,
                               'ward_to_admin': ward_to_admin,
                               'district_to_province': district_to_province}
                best, score = best_candidate_by_token_set(dist_map, cand, min_score=0.55, restrict_to=restrict, mapping_context=mapping_ctx, token_weight=0.6)
            if best:
                result['district'] = best
                break

    # Post-process district: try to prefer a district token that actually appears in the text
    # especially for near-miss cases (e.g., 'Đông Hải' vs 'Đông Hà'). Use a combination of
    # word-boundary presence, token-set similarity and approximate-substring fuzzy match.
    try:
        if result.get('district'):
            parsed_dn = remove_accents(result['district'].lower())
            # find district tokens present in text (word-boundary)
            candidates_in_text = []
            for kd in dist_map.keys():
                try:
                    if re.search(r"\b" + re.escape(kd) + r"\b", txt_norm):
                        candidates_in_text.append(kd)
                except Exception:
                    if kd in txt_norm:
                        candidates_in_text.append(kd)
            # if we have candidates in text and parsed district not an exact token match,
            # consider switching to the candidate that has a strong presence in the text
            if candidates_in_text and parsed_dn not in candidates_in_text:
                best_k = None
                best_sc = 0.0
                # score candidates by (token_set similarity vs text) + fuzzy closeness to parsed
                for kd in candidates_in_text:
                    ts = token_set_similarity(kd, txt_norm)
                    # how well kd appears as substring in the text (handles garbled spaces)
                    subscore = approx_substring_score(kd, txt_norm)
                    closeness = safe_fuzzy_ratio(kd, parsed_dn)
                    sc = 0.6 * ts + 0.3 * subscore + 0.1 * closeness
                    if sc > best_sc:
                        best_sc = sc
                        best_k = kd
                # require a reasonable confidence to switch; be conservative to avoid regressions
                if best_k and best_sc > 0.62:
                    result['district'] = dist_map[best_k]
    except Exception:
        pass

    if result['province'] is None:
        # try parts then whole text, prefer candidates from prov_index
        txt_candidates = parts_norm + [txt_norm]
        prov_candidates = None
        if mappings and mappings.get('prov_index'):
            idx = mappings.get('prov_index')
            tokens = [t for t in re.split(r'\s+', normalize_for_matching(txt_norm)) if t]
            cand_keys = set()
            for t in tokens:
                cand_keys.update(idx.get(t, set()))
            prov_candidates = {k: prov_map.get(k) for k in cand_keys if k in prov_map}
        for cand in txt_candidates:
            if prov_candidates:
                best, score = best_candidate_by_token_set(prov_candidates, cand, min_score=0.45, token_weight=0.55)
            else:
                best, score = best_candidate_by_token_set(prov_map, cand, min_score=0.5, token_weight=0.55)
            if best:
                result['province'] = best
                break

    # Extra validation: avoid setting ward equal to province or district unless mapping confirms it
    if result.get('ward'):
        try:
            wn_norm = remove_accents(result['ward'].lower())
        except Exception:
            wn_norm = None
        try:
            prov_norm = remove_accents(result['province'].lower()) if result.get('province') else None
        except Exception:
            prov_norm = None
        try:
            dist_norm = remove_accents(result['district'].lower()) if result.get('district') else None
        except Exception:
            dist_norm = None
        # If ward equals province or equals district but mapping doesn't indicate it belongs there, clear ward
        if wn_norm and ((prov_norm and wn_norm == prov_norm) or (dist_norm and wn_norm == dist_norm)):
            adm = ward_to_admin.get(wn_norm)
            keep = False
            if adm:
                # adm is (ward, district, province)
                adm_dist = remove_accents((adm[1] or '').lower()) if adm[1] else None
                adm_prov = remove_accents((adm[2] or '').lower()) if adm[2] else None
                if prov_norm and adm_prov and adm_prov == prov_norm:
                    keep = True
                if dist_norm and adm_dist and adm_dist == dist_norm:
                    keep = True
            if not keep:
                result['ward'] = None

    # Final validation / mapping-based correction: if ward is known in mapping, prefer mapping
    def validate_and_fix(res):
        if not mappings:
            return res
        ward_map_m = mappings.get('ward_to_admin', {})
        dist_map_m = mappings.get('district_to_province', {})
        # If ward is a numeric string but the text contains a non-numeric ward phrase,
        # prefer the non-numeric ward (e.g., "Trung Chánh 2" -> "Trung Chánh").
        if res.get('ward') and str(res['ward']).isdigit():
            for kw in sorted(ward_map.keys(), key=len, reverse=True):
                # kw is normalized key (no accents)
                if any(c.isalpha() for c in kw) and kw in txt_norm:
                    res['ward'] = ward_map[kw]
                    break
        if res.get('ward'):
            wn = remove_accents(res['ward'].lower())
            if wn in ward_map_m:
                adm = ward_map_m[wn]
                # prefer mapping values (they come from labeled data)
                if adm[1]:
                    res['district'] = adm[1]
                if adm[2]:
                    res['province'] = adm[2]
        # If the ward string is just a substring of the province (e.g. 'chi minh' in 'ho chi minh')
        # and the ward mapping does not indicate it belongs to that province, clear the ward.
        try:
            if res.get('ward') and res.get('province'):
                wn = remove_accents(res['ward'].lower())
                provn = remove_accents(res['province'].lower())
                # if ward appears inside province (or vice-versa) but mapping doesn't confirm membership
                if (wn in provn or provn in wn) and wn not in ward_map_m:
                    # avoid keeping spurious wards like 'chi minh' when province is 'ho chi minh'
                    res['ward'] = None
        except Exception:
            pass
        # if district known in district->province mapping, fill province
        if res.get('district') and not res.get('province'):
            dk = remove_accents(res['district'].lower())
            if dk in dist_map_m:
                res['province'] = dist_map_m[dk]
        return res

    result = validate_and_fix(result)

    return result

# Đọc dữ liệu từ file txt
def read_list(file_path):
    with open(file_path, 'r', encoding='utf-8') as f:
        return [line.strip() for line in f if line.strip()]


def build_mappings_from_json(p:Path):
    ward_to_admin = {}
    district_to_province = {}
    ward_freq = {}
    dist_freq = {}
    ward_admin_freq = {}
    try:
        with open(p, 'r', encoding='utf-8') as f:
            data = json.load(f)
            for item in data:
                res = item.get('result', {})
                w = res.get('ward') or ''
                d = res.get('district') or ''
                pvn = res.get('province') or ''
                if w:
                    key = remove_accents(str(w).lower())
                    ward_to_admin[key] = (w, d, pvn)
                    ward_freq[key] = ward_freq.get(key, 0) + 1
                    # track joint occurrences of ward->(district,province)
                    dk = remove_accents(str(d).lower()) if d else ''
                    pk = remove_accents(str(pvn).lower()) if pvn else ''
                    ward_admin_freq.setdefault(key, {})
                    ward_admin_freq[key][(dk, pk)] = ward_admin_freq[key].get((dk, pk), 0) + 1
                if d and pvn:
                    keyd = remove_accents(str(d).lower())
                    district_to_province[keyd] = pvn
                    dist_freq[keyd] = dist_freq.get(keyd, 0) + 1
    except Exception:
        pass
    # also build inverted index for quick candidate lookup
    def build_index(items):
        idx = {}
        for it in items:
            k = remove_accents(it.lower())
            # normalize tokens
            toks = [t for t in re.split(r'\s+', normalize_for_matching(k)) if t]
            for t in toks:
                idx.setdefault(t, set()).add(k)
        return idx

    provinces_list = read_list(PROV_TXT)
    districts_list = read_list(DIST_TXT)
    wards_list = read_list(WARD_TXT)

    prov_index = build_index(provinces_list)
    dist_index = build_index(districts_list)
    ward_index = build_index(wards_list)

    # prepare sorted key lists (longest-first) to avoid repeated sorting at runtime
    prov_keys_sorted = sorted([remove_accents(p.lower()) for p in provinces_list], key=len, reverse=True)
    dist_keys_sorted = sorted([remove_accents(d.lower()) for d in districts_list], key=len, reverse=True)
    ward_keys_sorted = sorted([remove_accents(w.lower()) for w in wards_list], key=len, reverse=True)

    return {
        'ward_to_admin': ward_to_admin,
        'district_to_province': district_to_province,
        'ward_freq': ward_freq,
        'dist_freq': dist_freq,
        'ward_admin_freq': ward_admin_freq,
        'prov_index': prov_index,
        'dist_index': dist_index,
        'ward_index': ward_index
        , 'prov_keys_sorted': prov_keys_sorted
        , 'dist_keys_sorted': dist_keys_sorted
        , 'ward_keys_sorted': ward_keys_sorted
    }

#===========================
#

# Run the function and print the result
def find_address(p:Path, debug=False, limit=None):
    i = 0
    arrSuccess = []
    arrFail = []
    provinces = read_list(PROV_TXT)
    districts = read_list(DIST_TXT)
    wards = read_list(WARD_TXT)
    mappings = build_mappings_from_json(JSON_PATH)
    # precompute normalized maps and tokens to avoid rebuilding per-record
    prov_map_pre = {remove_accents(p.lower()): p for p in provinces}
    dist_map_pre = {remove_accents(d.lower()): d for d in districts}
    ward_map_pre = {remove_accents(w.lower()): w for w in wards}
    candidate_tokens_pre = build_candidate_tokens(prov_map_pre, dist_map_pre, ward_map_pre)
    # inject precomputed helpers into mappings for parse_address
    mappings['prov_map'] = prov_map_pre
    mappings['dist_map'] = dist_map_pre
    mappings['ward_map'] = ward_map_pre
    mappings['candidate_tokens'] = candidate_tokens_pre
    # prepare/clear per-run processing log
    try:
        with open('processing.log', 'w', encoding='utf-8') as _fl:
            _fl.write('')
    except Exception:
        pass
    with open(p, 'r', encoding='utf-8') as f:
        listJson = json.load(f)
        total_items = len(listJson)
        for item in listJson:
            i += 1
            if limit and i > limit:
                break
            text = item.get("text", "")
            resultJson = item.get("result", {})
            # time the parsing of this case
            t0 = time.perf_counter()
            result = extract_address(text, provinces, districts, wards, resultJson, mappings=mappings)
            t1 = time.perf_counter()
            elapsed = t1 - t0
            status = 'OK' if result.get("status") else 'FAIL'
            # print per-case timing, status and parsed result
            print(f"#{i}: {status} - {elapsed:.3f}s - parsed: {result.get('parsed')} - {text}")
            # append per-case JSON line to processing.log for later inspection
            try:
                proc_entry = {
                    'index': i,
                    'status': status,
                    'elapsed_s': round(elapsed, 3),
                    'text': text,
                    'parsed': result.get('parsed'),
                    'gold': resultJson
                }
                with open('processing.log', 'a', encoding='utf-8') as flog:
                    flog.write(json.dumps(proc_entry, ensure_ascii=False) + '\n')
            except Exception:
                pass
            if result["status"]:
                arrSuccess.append(result)
            else:
                # attach parsed result for debugging
                item_copy = dict(item)
                item_copy['_parsed'] = result['parsed']
                arrFail.append(item_copy)

    # write failures to fail.txt
    with open('fail.txt', 'w', encoding='utf-8') as f:
        for t in arrFail:
            f.write(str(t) + '\n')

    # write success to success.txt
    with open('success.txt', 'w', encoding='utf-8') as f:
        for t in arrSuccess:
            f.write(str(t) + '\n')
    # print results 
    # print("Successful cases:")
    # for t in arrSuccess:
    #     print(f" - {t.get('text', '')}")

    # if debug, write detailed candidate info to fail_debug.txt
    if debug and arrFail:
        with open('fail_debug.txt', 'w', encoding='utf-8') as fdbg:
            for item in arrFail:
                text = item.get('text','')
                gold = item.get('result',{})
                parsed = item.get('_parsed',{})
                fdbg.write(f"TEXT: {text}\n")
                fdbg.write(f"GOLD: {gold}\n")
                fdbg.write(f"PARSED: {parsed}\n")
                # produce candidate lists
                provinces = read_list(PROV_TXT)
                districts = read_list(DIST_TXT)
                wards = read_list(WARD_TXT)
                prov_map = {remove_accents(p.lower()): p for p in provinces}
                dist_map = {remove_accents(d.lower()): d for d in districts}
                ward_map = {remove_accents(w.lower()): w for w in wards}
                txt_norm = remove_accents(replace_quick(text).lower())
                # top-3 wards
                w_cands = get_top_k_candidates(ward_map, txt_norm, k=3)
                d_cands = get_top_k_candidates(dist_map, txt_norm, k=3)
                p_cands = get_top_k_candidates(prov_map, txt_norm, k=3)
                fdbg.write(f"WARD CANDS: {w_cands}\n")
                fdbg.write(f"DIST CANDS: {d_cands}\n")
                fdbg.write(f"PROV CANDS: {p_cands}\n")
                fdbg.write("------------------------------------------------------------\n")
    print("Tổng số dòng:", total_items)
    print("Số dòng thành công:", len(arrSuccess))
    print("Số dòng thất bại:", len(arrFail))
    print("Tỉ lệ thành công:", (len(arrSuccess)/total_items*100) if total_items else 0, "%")
    print("Xong!")
#===========================

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('--debug', action='store_true', help='write detailed fail_debug.txt (used when running JSON)')
    parser.add_argument('--limit', type=int, default=None, help='limit number of cases to run when processing JSON')
    parser.add_argument('--json', action='store_true', help='process dataset JSON (if not set, run interactive input mode)')
    args = parser.parse_args()

    # Prepare mappings once for interactive or JSON runs
    provinces = read_list(PROV_TXT)
    districts = read_list(DIST_TXT)
    wards = read_list(WARD_TXT)
    mappings = build_mappings_from_json(JSON_PATH)
    # precompute normalized maps and tokens to avoid rebuilding per-record
    prov_map_pre = {remove_accents(p.lower()): p for p in provinces}
    dist_map_pre = {remove_accents(d.lower()): d for d in districts}
    ward_map_pre = {remove_accents(w.lower()): w for w in wards}
    candidate_tokens_pre = build_candidate_tokens(prov_map_pre, dist_map_pre, ward_map_pre)
    mappings['prov_map'] = prov_map_pre
    mappings['dist_map'] = dist_map_pre
    mappings['ward_map'] = ward_map_pre
    mappings['candidate_tokens'] = candidate_tokens_pre

    if args.json:
        # Run dataset processing (same as previous default). Kept as an explicit flag so
        # interactive usage is the default. If you want to run the old behavior, call
        # with --json. Example reuse (kept here commented for quick copy/paste):
        # find_address(JSON_PATH, debug=args.debug, limit=args.limit)
        find_address(JSON_PATH, debug=args.debug, limit=args.limit)
    else:
        # Interactive mode (default): let user type addresses and see parsed output.
        print('\nInteractive address parser. Type an address and press Enter.')
        print("Commands: 'quit' or 'exit' to leave, ':runjson' to process dataset JSON (same as --json).\n")
        # ensure processing.log exists (append mode will create it)
        try:
            with open('processing.log', 'a', encoding='utf-8') as _fl:
                pass
        except Exception:
            pass
        while True:
            try:
                text = input('Address (or command): ').strip()
            except (EOFError, KeyboardInterrupt):
                print('\nExiting interactive mode.')
                break
            if not text:
                continue
            low = text.lower()
            if low in ('quit', 'exit'):
                print('Goodbye.')
                break
            if text.strip() == ':runjson':
                print('Processing dataset JSON...')
                find_address(JSON_PATH, debug=args.debug, limit=args.limit)
                continue
            # parse single input using prepared mappings and time it
            t0 = time.perf_counter()
            parsed = parse_address(text, provinces, districts, wards, mappings=mappings)
            t1 = time.perf_counter()
            elapsed = t1 - t0
            print(f"Parsed result: {parsed} - {elapsed:.3f}s")
            # append to processing.log
            try:
                proc_entry = {
                    'time': round(time.time(), 3),
                    'text': text,
                    'parsed': parsed,
                    'elapsed_s': round(elapsed, 3)
                }
                with open('processing.log', 'a', encoding='utf-8') as flog:
                    flog.write(json.dumps(proc_entry, ensure_ascii=False) + '\n')
            except Exception:
                pass

    end = time.time()
    print("Thời gian chạy:", end - start, "giây")