"""매일 쇼핑몰에서 내 사이즈 재고가 있는 남성 옷을 모아 data/items.json 으로 저장한다.

사이즈 기준은 config.json 에서 바꿀 수 있다.
외부 라이브러리 없이 파이썬 표준 라이브러리만 사용한다.
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = json.load(open(os.path.join(ROOT, "collector", "config.json"), encoding="utf-8"))
OUT = os.path.join(ROOT, "data", "items.json")
HIST = os.path.join(ROOT, "data", "history.json")
KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"


def http_json(url, data=None, headers=None, retries=3):
    h = {"User-Agent": UA, "Accept": "application/json", "Accept-Language": "ko-KR,ko;q=0.9"}
    h.update(headers or {})
    body = json.dumps(data).encode() if data is not None else None
    if body is not None:
        h["Content-Type"] = "application/json"
    for i in range(retries):
        try:
            req = urllib.request.Request(url, data=body, headers=h)
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            if i == retries - 1:
                raise
            print(f"  retry {i + 1}: {e}", file=sys.stderr)
            time.sleep(3 * (i + 1))


# ---------------------------------------------------------------- 분류 / 사이즈

CATS = [
    ("팬츠", r"pants|trouser|jeans|slacks|chino|jogger|shorts|팬츠|바지|청바지|슬랙스|치노|조거|쇼츠|트라우저"),
    ("아우터", r"jacket|coat|parka|blouson|bomber|down (?:jacket|parka|vest|coat)|padding|puffer|vest|gilet|trucker|windbreaker|anorak|zip[- ]?up|track top|자켓|재킷|코트|파카|점퍼|블루종|패딩|덕다운|구스다운|베스트|조끼|아우터|블레이저|blazer|바람막이|윈드브레이커|아노락|집업"),
    ("니트", r"knit|cardigan|sweater|pullover|slipover|니트|가디건|카디건|스웨터|슬립오버|풀오버"),
    ("셔츠", r"shirt|셔츠|폴로|polo"),
    ("티셔츠", r"tee|hoodie|hoody|sweat|crewneck|long sleeve|thermal|jersey|맨투맨|후드|티셔츠|스웨트|긴팔|반팔|롱슬리브|후리스|fleece|저지|져지"),
    ("팬츠", r"denim|cargo|데님|카고"),
]


def classify(name, hint=""):
    text = f"{name} {hint}".lower()
    # 티셔츠/스웨트셔츠는 '셔츠'보다 먼저 확인
    if re.search(r"t-shirt|티셔츠|sweatshirt|스웨트셔츠|tee\b", text):
        return "티셔츠"
    for cat, pat in CATS:
        if re.search(pat, text):
            return cat
    return hint or "기타"


TOP_OK = {s.upper() for s in CONFIG["size"]["top"]}
BOTTOM_OK = {s.upper() for s in CONFIG["size"]["bottom"]}


def size_ok(label, cat):
    """사이즈 라벨이 내 사이즈인지. 예: 'L', '3 (L)', '100', '33', '34(86cm)'."""
    s = label.upper().replace(" ", "")
    tokens = set(re.findall(r"[0-9]+|X*[SML]|XL|XXL", s))
    ok = BOTTOM_OK | TOP_OK if cat in ("팬츠", "기타") else TOP_OK
    return bool(tokens & ok)


# ---------------------------------------------------------------- 유니클로

UQ = "https://www.uniqlo.com/kr/api/commerce/v5/ko"
UQ_CLASSES = {  # 남성 카테고리 id → 분류
    "57966": "아우터",
    "95355": "니트",
    "57967": "티셔츠",
    "95356": "셔츠",
    "57968": "팬츠",
}


def collect_uniqlo():
    items = []
    for cls, hint in UQ_CLASSES.items():
        offset = 0
        while True:
            d = http_json(f"{UQ}/products?path=57893,{cls}&limit=100&offset={offset}")["result"]
            batch = d["items"]
            for p in batch:
                cat = classify(p["name"], hint) if hint != "팬츠" else "팬츠"
                sizes = [s["name"] for s in p.get("sizes", [])]
                if not any(size_ok(s, cat) for s in sizes):
                    continue
                items.append((p, cat))
            offset += len(batch)
            if not batch or offset >= d["pagination"]["total"]:
                break
            time.sleep(0.5)
    print(f"uniqlo: {len(items)} candidates, checking stock...")

    out, seen = [], set()
    for p, cat in items:
        pid = p["productId"]
        if pid in seen:
            continue
        seen.add(pid)
        try:
            d = http_json(f"{UQ}/products/{pid}/price-groups/{p['priceGroup']}/l2s?withPrices=true&withStocks=true")["result"]
        except Exception as e:  # noqa: BLE001
            print(f"  uniqlo stock fail {pid}: {e}", file=sys.stderr)
            continue
        size_names = {s["code"]: s["name"] for s in p.get("sizes", [])}
        ok_sizes = set()
        for l2 in d["l2s"]:
            st = d["stocks"].get(l2["l2Id"], {})
            if st.get("statusCode") in ("IN_STOCK", "LOW_STOCK") and l2.get("sales"):
                name = size_names.get(l2["size"]["code"], l2["size"]["displayCode"])
                if size_ok(name, cat):
                    ok_sizes.add(name)
        if not ok_sizes:
            continue
        price = p["prices"]
        now = (price.get("promo") or {}).get("value") or price["base"]["value"]
        base = price["base"]["value"]
        color = p.get("representativeColorDisplayCode") or next(iter(p["images"]["main"]), "")
        img = (p["images"]["main"].get(color) or next(iter(p["images"]["main"].values()), {})).get("image", "")
        out.append({
            "id": f"uq-{pid}",
            "shop": "유니클로",
            "brand": "GU" if p["name"].startswith("GU") else "UNIQLO",
            "name": p["name"],
            "price": now,
            "orig": base,
            "img": img,
            "url": f"https://www.uniqlo.com/kr/ko/products/{pid}/{p['priceGroup']}",
            "cat": cat,
            "sizes": sorted(ok_sizes),
        })
        time.sleep(0.25)
    print(f"uniqlo: {len(out)} in stock")
    return out


# ---------------------------------------------------------------- 코오롱몰 (포터리, 시리즈, 코오롱스포츠 등)

def is_accessory(name, cat):
    return cat == "기타" and bool(re.search(
        r"\bcap\b|\bhat\b|beanie|bag|belt|wallet|sock|scarf|muffler|glove|shoe|sneaker|loafer|boot|"
        r"모자|비니|가방|벨트|지갑|양말|머플러|목도리|장갑|신발|스니커즈|로퍼|부츠", name.lower()))


def kolon_img(p):
    # 목록 기본 이미지(300px)는 폰에서 흐려서 중간 크기(LM1)로 바꾼다
    return (p.get("representationImage") or "").replace("/LS1/", "/LM1/").replace("_LS1.", "_LM1.")


KOLON_GQL = "https://www.kolonmall.com/graphql"
KOLON_Q = """query s($categoryId:String$inStock:String$sizeSearches:String$page:Int$pageSize:Int$sort:String){
productSearchCodes(where:{categoryId:$categoryId inStock:$inStock sizeSearches:$sizeSearches page:$page pageSize:$pageSize sort:$sort}){
results{code name supplierBrandName representationImage soldOutYn price{discountRate price wishPrice}}
page{totalCount currentPage}}}"""
KOLON_MEN = "133010010000"
KOLON_SIZES = {  # 코오롱몰 사이즈 필터 코드
    "top": {"XS": "CA2_1", "S": "CA2_2", "M": "CA2_3", "L": "CA2_4", "XL": "CA2_5", "XXL": "CA2_6"},
    "bottom": {str(n): f"CA1_{n - 24}" for n in range(25, 42)},  # 25 → CA1_1 ... 34 → CA1_10
}


def collect_kolon():
    codes = [KOLON_SIZES["top"][s] for s in CONFIG["size"]["top"] if s in KOLON_SIZES["top"]]
    codes += [KOLON_SIZES["bottom"][s] for s in CONFIG["size"]["bottom"] if s in KOLON_SIZES["bottom"]]
    hdr = {"Origin": "https://www.kolonmall.com", "Referer": "https://www.kolonmall.com/"}
    brands = {b.lower() for b in CONFIG.get("kolon_brands", [])}
    out, page = [], 1
    while True:
        v = {"categoryId": KOLON_MEN, "inStock": "TRUE", "sizeSearches": ",".join(codes),
             "page": page, "pageSize": 100, "sort": "newProduct-desc"}
        r = http_json(KOLON_GQL, {"query": KOLON_Q, "variables": v}, hdr)["data"]["productSearchCodes"]
        for p in r["results"]:
            if p.get("soldOutYn") == "Y":
                continue
            brand = p.get("supplierBrandName") or ""
            if brands and brand.lower() not in brands:
                continue
            cat = classify(p["name"])
            if is_accessory(p["name"], cat):
                continue
            pr = p["price"] or {}
            out.append({
                "id": f"kl-{p['code']}",
                "shop": "코오롱몰",
                "brand": brand,
                "name": p["name"],
                "price": pr.get("price"),
                "orig": pr.get("wishPrice") or pr.get("price"),
                "img": kolon_img(p),
                "url": f"https://www.kolonmall.com/Product/{p['code']}",
                "cat": cat,
                "sizes": [],
            })
        total = r["page"]["totalCount"]
        if page * 100 >= total or not r["results"]:
            break
        page += 1
        time.sleep(0.5)
    # 사이즈 필터에 안 잡히는 브랜드(포터리처럼 '3 (L)', '4 (34)' 표기)는 상품별로 사이즈 재고를 직접 확인
    have = {i["id"] for i in out}
    for brand, cat_id in CONFIG.get("kolon_brand_categories", {}).items():
        n = 0
        for p in kolon_list(cat_id, hdr):
            if f"kl-{p['code']}" in have or p.get("soldOutYn") == "Y":
                continue
            cat = classify(p["name"])
            if is_accessory(p["name"], cat):
                continue
            try:
                d = http_json(KOLON_GQL, {"query": KOLON_DETAIL, "variables": {"productCode": p["code"]}}, hdr)
                opts = d["data"]["productDetail"]["product"]["variantOptions"] or []
            except Exception as e:  # noqa: BLE001
                print(f"  kolon detail fail {p['code']}: {e}", file=sys.stderr)
                continue
            ok_sizes = []
            for o in opts:
                if (o.get("stock") or {}).get("stockLevelStatus") not in ("inStock", "lowStock"):
                    continue
                for q in o.get("variantOptionQualifiers") or []:
                    if q.get("qualifier") == "size" and size_ok(q["value"], cat):
                        ok_sizes.append(q["value"])
            time.sleep(0.25)
            if not ok_sizes:
                continue
            pr = p["price"] or {}
            out.append({
                "id": f"kl-{p['code']}", "shop": "코오롱몰", "brand": p.get("supplierBrandName") or brand,
                "name": p["name"], "price": pr.get("price"), "orig": pr.get("wishPrice") or pr.get("price"),
                "img": kolon_img(p), "url": f"https://www.kolonmall.com/Product/{p['code']}",
                "cat": cat, "sizes": ok_sizes,
            })
            n += 1
        print(f"kolon/{brand}: {n} items")
    print(f"kolon: {len(out)} items")
    return out


KOLON_DETAIL = """query d($productCode:String!){productDetail(where:{productCode:$productCode}){product{code
variantOptions{code variantOptionQualifiers{qualifier value} stock{stockLevelStatus stockLevel}}}}}"""


def kolon_list(cat_id, hdr):
    page = 1
    while True:
        v = {"categoryId": cat_id, "inStock": "TRUE", "page": page, "pageSize": 100, "sort": "newProduct-desc"}
        r = http_json(KOLON_GQL, {"query": KOLON_Q, "variables": v}, hdr)["data"]["productSearchCodes"]
        yield from r["results"]
        if page * 100 >= r["page"]["totalCount"] or not r["results"]:
            return
        page += 1
        time.sleep(0.5)


# ---------------------------------------------------------------- 출근룩 판정

OFFICE = CONFIG.get("office", {})
OFFICE_BRANDS = {b.lower() for b in OFFICE.get("brands", [])}
OFFICE_EXCLUDE = re.compile(OFFICE.get("exclude", r"$^"), re.I)
OFFICE_TEE_OK = re.compile(OFFICE.get("tee_ok", r"$^"), re.I)


def is_office(it):
    """30대 회사원 출근룩에 맞는지. 기준은 config.json 의 office 항목."""
    if it["brand"].lower() not in OFFICE_BRANDS:
        return False
    name = it["name"]
    if OFFICE_EXCLUDE.search(name):
        return False
    if it["cat"] == "기타":
        return False
    if it["cat"] == "티셔츠" and not OFFICE_TEE_OK.search(name):
        return False
    return True


# ---------------------------------------------------------------- main

SOURCES = {"uniqlo": collect_uniqlo, "kolon": collect_kolon}


def main():
    prev = {}
    if os.path.exists(OUT):
        try:
            prev = {i["id"]: i for i in json.load(open(OUT, encoding="utf-8"))["items"]}
        except Exception:  # noqa: BLE001
            prev = {}
    today = datetime.now(KST).strftime("%Y-%m-%d")

    items, status = [], {}
    only = sys.argv[1:]
    for name, fn in SOURCES.items():
        if only and name not in only:
            continue
        try:
            got = fn()
            status[name] = len(got)
            items += got
        except Exception as e:  # noqa: BLE001
            # 한 쇼핑몰이 실패해도 나머지는 계속. 실패한 곳은 어제 데이터를 유지한다.
            print(f"!! {name} failed: {e}", file=sys.stderr)
            status[name] = f"실패: {e}"[:120]
            prefix = {"uniqlo": "uq-", "kolon": "kl-"}[name]
            items += [i for i in prev.values() if i["id"].startswith(prefix)]

    for it in items:
        old = prev.get(it["id"])
        it["firstSeen"] = old["firstSeen"] if old and old.get("firstSeen") else today
        if old and old.get("price") and it["price"] and it["price"] < old["price"]:
            it["priceDrop"] = old["price"]
        it["office"] = is_office(it)

    # 가격 기록: 가격이 바뀐 날만 [날짜, 가격] 으로 쌓는다. (data/history.json)
    hist = {}
    os.makedirs(os.path.dirname(HIST), exist_ok=True)
    if os.path.exists(HIST):
        try:
            hist = json.load(open(HIST, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            hist = {}
    for it in items:
        if not it.get("price"):
            continue
        h = hist.setdefault(it["id"], {"p": []})
        if not h["p"] or h["p"][-1][1] != it["price"]:
            h["p"].append([today, it["price"]])
        h["seen"] = today
        prices = [p for _, p in h["p"]]
        it["low"], it["high"] = min(prices), max(prices)
        it["since"] = h["p"][0][0]
        it["changes"] = len(h["p"]) - 1
    # 180일 넘게 안 보인 상품 기록은 정리
    cutoff = (datetime.now(KST) - timedelta(days=180)).strftime("%Y-%m-%d")
    hist = {k: v for k, v in hist.items() if v.get("seen", "") >= cutoff}
    with open(HIST, "w", encoding="utf-8") as f:
        json.dump(hist, f, ensure_ascii=False, separators=(",", ":"))

    items.sort(key=lambda i: (i["firstSeen"], i["id"]), reverse=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    data = {"updated": datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "status": status,
            "size": CONFIG["size"], "items": items}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"saved {len(items)} items -> {OUT}")


if __name__ == "__main__":
    main()
