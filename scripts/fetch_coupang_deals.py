#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""쿠팡파트너스 핫딜 수집 → data/deals.json 갱신.

- Python 표준 라이브러리만 사용 (pip 의존성 없음)
- 쿠팡파트너스 OpenAPI 공식 HMAC-SHA256 서명 사용
- 수집 소스 2가지
  1) 골드박스 API (/products/goldbox) — 1차 수집, 결과는 항상 우선 포함
  2) 키워드 검색 API (/products/search) — 키워드별 limit=10, 로켓배송 우선
- 환경변수 COUPANG_ACCESS_KEY / COUPANG_SECRET_KEY 가 비어 있으면
  기존 deals.json 을 그대로 두고 exit 0 으로 안전하게 종료한다.

환경변수 (선택):
  DEAL_MIN_PRICE   최소 가격 필터 (원, 기본 5000)
  DEAL_MAX_DEALS   저장할 최대 상품 수 (기본 60)
  DEAL_KEYWORDS    키워드 검색어 (쉼표 구분, 기본 닭가슴살,밀키트,간식,라면,생수,에어프라이어,텀블러,가습기)
  SUB_ID           쿠팡파트너스 추적 subId (기본 mealmaster_hotdeal)

참고: 초기 워크플로(.github/workflows/update-deals.yml)가 env 로 넘기던
      옛 MIN_PRICE=10000 / MAX_DEALS=30 값은 더 이상 사용하지 않는다.
      워크플로를 고치지 않고도 새 기준(5,000원 이상·최대 60개)이 적용되도록
      환경변수 이름을 DEAL_* 로 바꿨다.
"""

import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API_HOST = "https://api-gateway.coupang.com"
GOLDBOX_PATH = "/v2/providers/affiliate_open_api/apis/openapi/v1/products/goldbox"
SEARCH_PATH = "/v2/providers/affiliate_open_api/apis/openapi/v1/products/search"
KST = timezone(timedelta(hours=9))

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEALS_PATH = os.path.join(REPO_ROOT, "data", "deals.json")

DEFAULT_MIN_PRICE = 5000
DEFAULT_MAX_DEALS = 60
DEFAULT_SUB_ID = "mealmaster_hotdeal"
DEFAULT_KEYWORDS = (
    "닭가슴살",
    "밀키트",
    "간식",
    "라면",
    "생수",
    "에어프라이어",
    "텀블러",
    "가습기",
)
KEYWORD_LIMIT = 10
KEYWORD_SLEEP_SECONDS = 0.5

SOURCE_GOLDBOX = "goldbox"
SOURCE_SEARCH = "search"

# 카테고리 자동 분류 키워드 (상품명 + 쿠팡 카테고리명 기준, 소문자 비교)
KITCHEN_KEYWORDS = (
    "주방", "에어프라이어", "에어프라이", "전기밥솥", "밥솥", "압력솥", "믹서", "블렌더",
    "커피머신", "커피메이커", "에스프레소", "커피그라인더", "그라인더", "토스터", "전기포트",
    "티포트", "쿠커", "조리기", "식기세척기", "전자레인지", "전기오븐", "오븐", "인덕션",
    "가스레인지", "가스렌지", "레인지", "정수기", "후드", "식품건조기", "와플메이커",
    "전기그릴", "전기팬", "전기냄비", "주전자", "냄비", "프라이팬", "도마", "텀블러",
    "밀폐용기", "식기", "접시", "수저", "주방용품", "조리도구", "제빙기", "로스터",
)

LIVING_KEYWORDS = (
    "청소기", "공기청정기", "가습기", "제습기", "선풍기", "서큘레이터", "드라이어",
    "헤어드라이", "다리미", "스팀", "세탁기", "건조기", "냉장고", "와인셀러", "에어컨",
    "온풍기", "히터", "전기요", "전기장판", "전기매트", "냉풍기", "정수", "tv", "모니터",
    "스피커", "사운드바", "프로젝터", "안마기", "마사지기", "전동칫솔", "칫솔살균",
    "면도기", "비데", "조명", "스탠드", "스마트홈", "로봇청소기", "핸디청소기",
)

FOOD_KEYWORDS = (
    "식품", "신선", "과일", "채소", "야채", "정육", "육류", "소고기", "돼지고기", "닭고기",
    "닭가슴살", "삼겹살", "수산", "해물", "생선", "새우", "오징어", "쌀", "잡곡", "곡물",
    "음료", "커피", "원두", "티백", "녹차", "홍차", "보리차", "생수", "우유", "유제품",
    "치즈", "요거트", "버터", "계란", "달걀", "대란", "간식", "과자", "빵", "베이커리",
    "라면", "통조림", "레토르트", "밀키트", "반찬", "김치", "젓갈", "소스", "오일",
    "조미료", "건강식품", "영양제", "홍삼", "비타민", "단백질", "프로틴", "햄", "소시지",
    "베이컨", "냉동", "만두", "아이스크림", "주류", "와인", "맥주", "전통주", "식재료",
    "샐러드", "도시락", "견과", "떡", "건어물", "조미김", "미역", "장류", "된장", "고추장",
    "간장", "참기름", "식용유", "설탕", "꿀", "잼", "시리얼", "분말", "스프", "카레",
)


def log(message):
    print(message, flush=True)


# 쿠팡파트너스 공식 응답 필드(2026 기준):
#   productId, productName, productPrice, productImage, productUrl,
#   categoryName, isRocket, isFreeShipping
# 공식 스키마에는 정가/할인율 필드가 없다. 다만 API가 향후/변형 응답에서
# 정가·할인율을 함께 줄 경우를 대비해 널리 쓰이는 별칭만 방어적으로 읽고,
# 실제 원가가 없는 딜은 original_price = price, discount_rate = 0 으로 둔다
# (할인율·원가를 지어내지 않는다).
PRICE_FIELDS = ("productPrice", "salePrice", "finalPrice", "discountPrice", "price")
ORIGINAL_PRICE_FIELDS = (
    "originalPrice", "productPriceBeforeDiscount", "basePrice", "listPrice",
    "regularPrice", "normalPrice", "marketPrice", "beforePrice",
    "originPrice", "stdPrice",
)
DISCOUNT_FIELDS = ("discountRate", "discountPercent", "discountPercentage", "discount")


def to_int(value, default=0):
    """'18,900원'·'30%' 같은 문자열도 정수로 방어적 변환."""
    try:
        if value is None:
            return default
        cleaned = str(value).replace(",", "").replace("원", "").replace("%", "").strip()
        if not cleaned:
            return default
        return int(float(cleaned))
    except (TypeError, ValueError):
        return default


def first_positive_int(item, keys):
    """여러 별칭 중 첫 번째 양수 정수값을 읽는다."""
    for key in keys:
        if key in item:
            value = to_int(item.get(key))
            if value > 0:
                return value
    return 0


def calc_discount(original, price):
    """실제 원가(original)와 판매가(price)에서만 할인율을 계산한다."""
    if not original or original <= price:
        return 0
    pct = int(((original - price) * 100.0 / original) + 0.5)
    return max(1, min(99, pct))


def env_int(name, default, minimum=0):
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(float(raw))
    except ValueError:
        log("Invalid %s=%r; using default %d" % (name, raw, default))
        return default
    return max(minimum, value)


def env_keywords():
    """DEAL_KEYWORDS(쉼표 구분) → 키워드 목록. 비어 있으면 기본 키워드."""
    raw = os.environ.get("DEAL_KEYWORDS", "")
    keywords = []
    for part in raw.split(","):
        keyword = part.strip()
        if keyword and keyword not in keywords:
            keywords.append(keyword)
    if keywords:
        return keywords
    return list(DEFAULT_KEYWORDS)


def classify_category(text):
    """상품명+카테고리명 텍스트를 식품/주방가전/생활가전/기타로 분류."""
    lowered = text.lower()
    for keyword in KITCHEN_KEYWORDS:
        if keyword in lowered:
            return "주방가전"
    for keyword in LIVING_KEYWORDS:
        if keyword in lowered:
            return "생활가전"
    for keyword in FOOD_KEYWORDS:
        if keyword in lowered:
            return "식품"
    return "기타"


def is_rocket_fresh(category_name, title=""):
    text = (category_name or "").lower()
    if ("로켓프레시" in text) or ("프레시" in text) or ("신선" in text):
        return True
    # 키워드 검색 응답에는 categoryName 이 없는 경우가 있어 제목의
    # '[로켓프레시]' 표기로 판별한다('프레시지' 같은 브랜드명은 제외).
    lowered_title = (title or "").lower()
    return "[로켓프레시]" in lowered_title


def build_authorization(access_key, secret_key, method, path, query_string, signed_date):
    """쿠팡파트너스 OpenAPI HMAC-SHA256 Authorization 헤더 생성."""
    message = signed_date + method + path + query_string
    signature = hmac.new(
        secret_key.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return (
        "CEA algorithm=HmacSHA256, access-key=%s, signed-date=%s, signature=%s"
        % (access_key, signed_date, signature)
    )


def request_api(access_key, secret_key, path, params=None, timeout=25):
    """쿠팡파트너스 OpenAPI GET 호출(공식 HMAC-SHA256 서명) → 응답 JSON."""
    params = dict(params or {})
    query_string = urllib.parse.urlencode(params) if params else ""
    url = API_HOST + path + (("?" + query_string) if query_string else "")

    signed_date = datetime.now(timezone.utc).strftime("%y%m%dT%H%M%SZ")
    authorization = build_authorization(
        access_key, secret_key, "GET", path, query_string, signed_date
    )
    request = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Authorization": authorization,
            "Content-Type": "application/json;charset=UTF-8",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:400]
        except Exception:  # noqa: BLE001
            pass
        raise RuntimeError("Coupang API HTTP %s: %s" % (exc.code, detail or exc.reason)) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError("Coupang API request failed: %s" % (exc.reason,)) from exc

    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Coupang API returned invalid JSON: %s" % body[:200]) from exc


def request_goldbox(access_key, secret_key, sub_id):
    """골드박스(GET) 상품 목록을 조회해 응답 JSON을 돌려준다."""
    params = {"subId": sub_id} if sub_id else {}
    return request_api(access_key, secret_key, GOLDBOX_PATH, params)


def request_search(access_key, secret_key, sub_id, keyword, limit=KEYWORD_LIMIT):
    """키워드 검색(GET) 상품 목록을 조회해 응답 JSON을 돌려준다."""
    params = {"keyword": keyword, "limit": limit}
    if sub_id:
        params["subId"] = sub_id
    return request_api(access_key, secret_key, SEARCH_PATH, params)


def extract_items(payload):
    """응답에서 상품 배열을 추출하고 rCode 오류를 확인."""
    if not isinstance(payload, dict):
        return []
    code = payload.get("rCode", payload.get("code"))
    if code not in (0, "0", None):
        raise RuntimeError(
            "Coupang API error rCode=%s rMessage=%s"
            % (code, payload.get("rMessage") or payload.get("message"))
        )
    data = payload.get("data")
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("productData", "products", "items"):
            value = data.get(key)
            if isinstance(value, list):
                return value
    return []


def normalize_deal(item, min_price, source=SOURCE_GOLDBOX, keyword=""):
    """API 상품 1건을 사이트 스키마로 정규화. 조건에 안 맞으면 None."""
    if not isinstance(item, dict):
        return None

    title = str(item.get("productName") or item.get("title") or "").strip()
    url = str(item.get("productUrl") or item.get("url") or "").strip()
    if not title or not url.startswith("http"):
        return None

    price = first_positive_int(item, PRICE_FIELDS)
    if price < min_price:
        return None

    original = first_positive_int(item, ORIGINAL_PRICE_FIELDS)
    discount = first_positive_int(item, DISCOUNT_FIELDS)

    if original > price:
        if discount <= 0:
            discount = calc_discount(original, price)
        else:
            discount = max(1, min(100, discount))
    else:
        # 실제 원가가 없으면 할인 정보를 만들지 않는다 (현재 API 응답은 이 경우)
        original = price
        discount = 0

    image = str(item.get("productImage") or "").strip()
    if not image.startswith("http"):
        image = ""

    category_name = str(item.get("categoryName") or "").strip()
    category = classify_category(category_name + " " + title)
    rocket_fresh = is_rocket_fresh(category_name, title)
    if rocket_fresh and category == "기타":
        category = "식품"

    product_id = str(item.get("productId") or item.get("id") or "").strip()
    if not product_id:
        product_id = "cp-" + hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]

    return {
        "id": product_id,
        "title": title,
        "image": image,
        "price": price,
        "original_price": original,
        "discount_rate": discount,
        "category": category,
        "rocket": bool(item.get("isRocket")),
        "rocket_fresh": rocket_fresh,
        "free_shipping": bool(item.get("isFreeShipping")),
        "badge": "골드박스" if source == SOURCE_GOLDBOX else "",
        "is_new": False,
        "url": url,
        "source": source,
        "keyword": keyword,
    }


def load_existing():
    try:
        with open(DEALS_PATH, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None


def write_json_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(temp_path, path)


def collect_goldbox(access_key, secret_key, sub_id, min_price):
    """골드박스 상품 수집 → (정규화 딜 목록, 성공 여부)."""
    try:
        payload = request_goldbox(access_key, secret_key, sub_id)
        items = extract_items(payload)
    except Exception as exc:  # noqa: BLE001
        log("Failed to fetch Coupang goldbox deals: %s" % exc)
        return [], False

    deals = []
    seen = set()
    for item in items:
        deal = normalize_deal(item, min_price, source=SOURCE_GOLDBOX)
        if not deal or deal["id"] in seen:
            continue
        seen.add(deal["id"])
        deals.append(deal)
    deals.sort(key=lambda d: (-d["discount_rate"], d["price"]))
    log("Goldbox: %d items fetched, %d deals after filter (DEAL_MIN_PRICE=%d)"
        % (len(items), len(deals), min_price))
    return deals, True


def collect_keyword_deals(access_key, secret_key, sub_id, min_price, keywords, seen_ids):
    """키워드별 검색 상품 수집 → 키워드별 후보 큐 목록(로켓배송 우선 정렬).

    실패한 키워드는 로그만 남기고 건너뛴다. 골드박스·앞선 키워드에서 이미
    본 productId 는 seen_ids 로 중복 제거한다.
    """
    queues = []
    for index, keyword in enumerate(keywords):
        if index > 0 and KEYWORD_SLEEP_SECONDS > 0:
            time.sleep(KEYWORD_SLEEP_SECONDS)
        try:
            payload = request_search(access_key, secret_key, sub_id, keyword, KEYWORD_LIMIT)
            items = extract_items(payload)
        except Exception as exc:  # noqa: BLE001
            log("Keyword search failed (skipped) [%s]: %s" % (keyword, exc))
            continue

        queue = []
        for item in items:
            deal = normalize_deal(item, min_price, source=SOURCE_SEARCH, keyword=keyword)
            if not deal or deal["id"] in seen_ids:
                continue
            seen_ids.add(deal["id"])
            queue.append(deal)
        # 로켓배송 우선(안정 정렬 → 로켓배송 안에서는 API 순위 그대로)
        queue.sort(key=lambda d: 0 if d.get("rocket") else 1)
        log("Keyword [%s]: %d items fetched, %d usable deals" % (keyword, len(items), len(queue)))
        queues.append(queue)
    return queues


def fill_round_robin(selected, queues, max_deals):
    """남은 슬롯을 키워드별 큐에서 한 개씩 돌아가며 채운다."""
    added = 0
    while len(selected) < max_deals:
        progressed = False
        for queue in queues:
            if len(selected) >= max_deals:
                break
            if queue:
                selected.append(queue.pop(0))
                added += 1
                progressed = True
        if not progressed:
            break
    return added


def main():
    access_key = os.environ.get("COUPANG_ACCESS_KEY", "").strip()
    secret_key = os.environ.get("COUPANG_SECRET_KEY", "").strip()

    if not access_key or not secret_key:
        log("API keys not configured; keeping existing deals.json")
        return 0

    # 옛 워크플로 env(MIN_PRICE=10000 / MAX_DEALS=30)는 의도적으로 무시한다.
    for legacy in ("MIN_PRICE", "MAX_DEALS"):
        if os.environ.get(legacy, "").strip():
            log("Ignoring legacy env %s=%r (use DEAL_MIN_PRICE / DEAL_MAX_DEALS)"
                % (legacy, os.environ.get(legacy)))

    min_price = env_int("DEAL_MIN_PRICE", DEFAULT_MIN_PRICE, minimum=0)
    max_deals = env_int("DEAL_MAX_DEALS", DEFAULT_MAX_DEALS, minimum=1)
    sub_id = os.environ.get("SUB_ID", DEFAULT_SUB_ID).strip()
    keywords = env_keywords()

    # 1) 골드박스 (1차 수집 — 실패해도 키워드 검색은 계속 시도)
    goldbox_deals, goldbox_ok = collect_goldbox(access_key, secret_key, sub_id, min_price)

    # 2) 키워드 검색
    seen_ids = set(deal["id"] for deal in goldbox_deals)
    keyword_queues = collect_keyword_deals(
        access_key, secret_key, sub_id, min_price, keywords, seen_ids
    )

    # 3) 선정: 골드박스 먼저, 남은 슬롯은 키워드별 라운드로빈
    selected = list(goldbox_deals[:max_deals])
    search_added = fill_round_robin(selected, keyword_queues, max_deals)

    if not selected:
        log("No deals after filtering (DEAL_MIN_PRICE=%d, goldbox_ok=%s, keywords=%d); "
            "keeping existing deals.json" % (min_price, goldbox_ok, len(keywords)))
        return 1

    if goldbox_ok and search_added > 0:
        source = "coupang_partners_goldbox+search"
    elif goldbox_ok:
        source = "coupang_partners_goldbox"
    else:
        source = "coupang_partners_search"

    output = {
        "mode": "live",
        "updated_at": datetime.now(KST).replace(microsecond=0).isoformat(),
        "source": source,
        "sub_id": sub_id,
        "min_price": min_price,
        "count": len(selected),
        "deals": selected,
    }
    write_json_atomic(DEALS_PATH, output)
    log("Updated data/deals.json with %d live deals "
        "(goldbox=%d, search=%d, source=%s, DEAL_MIN_PRICE=%d, DEAL_MAX_DEALS=%d)"
        % (len(selected), len(goldbox_deals[:max_deals]), search_added, source,
           min_price, max_deals))
    return 0


if __name__ == "__main__":
    sys.exit(main())
