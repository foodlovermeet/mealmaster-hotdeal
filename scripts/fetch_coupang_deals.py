#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""쿠팡파트너스 핫딜 수집 → data/deals.json 갱신.

- Python 표준 라이브러리만 사용 (pip 의존성 없음)
- 쿠팡파트너스 OpenAPI 공식 HMAC-SHA256 서명 사용
- 수집 소스 2가지
  1) 골드박스 API (/products/goldbox) — 1차 수집, 결과는 항상 우선 포함 (매 실행 호출)
  2) 키워드 검색 API (/products/search) — 키워드별 limit=10, 로켓배송 우선
     · 직전 deals.json 의 searchUpdatedAt(UTC ISO) 기준 50분 이상 지났거나
       값이 없거나 FORCE_SEARCH=1 일 때만 호출하고, 그때 searchUpdatedAt 을 갱신
     · 50분 미만이면 호출을 건너뛰고 직전 deals.json 의 source == "search" 딜을
       그대로 재사용(중복 제거·로켓배송 우선 정렬 유지)
- 환경변수 COUPANG_ACCESS_KEY / COUPANG_SECRET_KEY 가 비어 있으면
  기존 deals.json 을 그대로 두고 exit 0 으로 안전하게 종료한다.
- 30일 가격 추적: data/price_history.json 에 상품별 하루 1개 최저가 포인트를
  최근 30일 보관(60일 미관측 상품 자동 정리)하고, 실제 관측 기록에서만
  prevPrice · priceDropPct · isLowest30d 를 계산해 deals.json·텔레그램에 반영한다.

환경변수 (선택):
  DEAL_MIN_PRICE   최소 가격 필터 (원, 기본 5000)
  DEAL_MAX_DEALS   저장할 최대 상품 수 (기본 60)
  DEAL_KEYWORDS    키워드 검색어 (쉼표 구분, 기본 닭가슴살,밀키트,간식,라면,생수,에어프라이어,텀블러,가습기)
  SUB_ID           쿠팡파트너스 추적 subId (기본 mealmaster_hotdeal)
  FORCE_SEARCH     "1" 이면 직전 실행 시각과 무관하게 키워드 검색을 강제 실행
  TELEGRAM_BOT_TOKEN  텔레그램 봇 토큰 (TELEGRAM_CHAT_ID 와 둘 다 있을 때만 자동 발송)
  TELEGRAM_CHAT_ID    텔레그램 채널/채팅 ID (비어 있으면 발송하지 않음)

참고: 초기 워크플로(.github/workflows/update-deals.yml)가 env 로 넘기던
      옛 MIN_PRICE=10000 / MAX_DEALS=30 값은 더 이상 사용하지 않는다.
      워크플로를 고치지 않고도 새 기준(5,000원 이상·최대 60개)이 적용되도록
      환경변수 이름을 DEAL_* 로 바꿨다.
"""

import hashlib
import hmac
import html
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API_HOST = "https://api-gateway.coupang.com"
GOLDBOX_PATH = "/v2/providers/affiliate_open_api/apis/openapi/v1/products/goldbox"
SEARCH_PATH = "/v2/providers/affiliate_open_api/apis/openapi/v1/products/search"
KST = timezone(timedelta(hours=9))

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEALS_PATH = os.path.join(REPO_ROOT, "data", "deals.json")
SENT_TELEGRAM_PATH = os.path.join(REPO_ROOT, "data", "sent_telegram.json")
PRICE_HISTORY_PATH = Path(REPO_ROOT) / "data" / "price_history.json"
# G마켓 수동 엄선 특가(읽기 전용) — 이 스크립트는 절대 쓰지 않는다
GMARKET_DEALS_PATH = os.path.join(REPO_ROOT, "data", "gmarket_deals.json")
# v36: 토스쇼핑 쉐어링크 특가(읽기 전용) — 이 스크립트는 절대 쓰지 않는다
TOSS_DEALS_PATH = os.path.join(REPO_ROOT, "data", "toss_deals.json")

# 30일 가격 추적: 하루 1개 최저가 포인트만 보관, 30일 지난 포인트·60일 미관측 상품은 정리
PRICE_HISTORY_DAYS = 30
PRICE_HISTORY_RETENTION_DAYS = 60
PRICE_DROP_MIN_PCT = 3
PRICE_DROP_MIN_AMOUNT = 1000
PRICE_DROP_FIELDS = ("prevPrice", "priceDropPct", "isLowest30d")

TELEGRAM_API_BASE = "https://api.telegram.org"
# 3사 합산 일반 딜 알림 1회 실행 상한 — 쿠팡·G마켓·토스 통틀어 최대 3건(정예 선별)
TELEGRAM_TOTAL_MAX_PER_RUN = 3
# 몰별 상한(기존 유지 · 합산 상한 3건이 항상 우선 적용된다)
TELEGRAM_MAX_PER_RUN = 5
TELEGRAM_CAPTION_LIMIT = 1024
TELEGRAM_TITLE_LIMIT = 160
TELEGRAM_TIMEOUT = 15
DISCLOSURE_LINE = (
    "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
)
# 단건 캡션 맨 아래 (확인 시각 + 와우·쿠폰 추가 할인 안내 + 공정위/쿠팡파트너스 공식 권장 대가성 문구)
TELEGRAM_CAPTION_DISCLOSURE = (
    "※ 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
)
# 향후 G마켓 수동 엄선 특가를 텔레그램으로 보낼 때 쓰는 대가성 문구 (쿠팡 딜과 구분)
GMARKET_CURATOR_DISCLOSURE = (
    "※ 이 게시물은 G마켓 큐레이터 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
)
# G마켓 딜 캡션 하단 혜택 확인 안내 (쿠팡 와우 문구와 분리)
TELEGRAM_GMARKET_HINT = (
    "<blockquote><b>💡 쿠폰·스타배송 등 추가 혜택은 결제 단계에서 꼭 확인해 보세요!</b></blockquote>"
)
# v36: 토스쇼핑 쉐어링크 딜 전용 대가성 문구 (쿠팡·G마켓 문구 0건)
TOSS_SHARELINK_DISCLOSURE = (
    "※ 이 게시물은 토스쇼핑 쉐어링크 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
)
# 토스쇼핑 딜 캡션 하단 안내 (가격은 앱에서 확인)
TELEGRAM_TOSS_HINT = (
    "<blockquote><b>💡 토스쇼핑 특가는 앱에서 최종 가격을 꼭 확인해 보세요!</b></blockquote>"
)
# 토스쇼핑 딜 텔레그램 발송: 몰별 상한 5건(3사 합산 3건 상한이 우선), 발송 이력은 price_history.json _meta.sentTossIds 에 최근 500개 유지
TOSS_TELEGRAM_MAX_PER_RUN = 5
TOSS_SENT_META_KEY = "sentTossIds"
TOSS_SENT_LIMIT = 500
# G마켓 딜 텔레그램 발송: 몰별 상한 5건(3사 합산 3건 상한이 우선), 발송 이력은 price_history.json _meta.sentGmarketIds 에 최근 500개 유지
GMARKET_TELEGRAM_MAX_PER_RUN = 5
# 정예 선별 점수: 몰 기본 가중치(G마켓 수수료 10% 우선) + 특가 신호 가점
TELEGRAM_MALL_BASE_SCORE = {"gmarket": 300, "coupang": 200, "toss": 100}
TELEGRAM_MALL_TIEBREAK = {"gmarket": 0, "coupang": 1, "toss": 2}
GMARKET_SENT_META_KEY = "sentGmarketIds"
GMARKET_SENT_LIMIT = 500
# v31: 단건 캡션·아침 TOP 5 묶음 하단 — 와우·쿠폰 추가 할인 확인 유도 (텔레그램 HTML blockquote 강조 박스)
TELEGRAM_WOW_HINT = (
    "<blockquote><b>💡 와우할인과 쿠폰은 별도로 적용되어 파격적인 가격이 적용될 수 있으니 꼭 확인해 보세요!</b></blockquote>"
)
# 야간 무음 전송: KST 22:00 ~ 07:59 는 disable_notification=true, 08:00 ~ 21:59 는 소리 켜기
TELEGRAM_QUIET_START_HOUR = 22
TELEGRAM_QUIET_END_HOUR = 8
# 아침 8시 '오늘의 특가 TOP 5' 묶음 리포트: KST 08:00 ~ 10:59 사이 하루 1회
TELEGRAM_DIGEST_START_HOUR = 8
TELEGRAM_DIGEST_END_HOUR = 11
TELEGRAM_DIGEST_TOP_N = 5
TELEGRAM_DIGEST_TITLE = "☀️ [식단선생] 오늘의 특가 TOP 5"
TELEGRAM_DIGEST_FOOTER = (
    "🕒 %s KST 기준\n"
    "※ 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
)
MORNING_DIGEST_META_KEY = "morningDigestDate"

DEFAULT_MIN_PRICE = 5000
DEFAULT_MAX_DEALS = 30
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
# 키워드 검색은 30분 크론으로 돌 때 1시간에 최대 1회만 호출되도록 50분 간격을 둔다.
# (키워드 8개 × 1시간 1회 = 최대 8회 호출 → 쿠팡파트너스 10회 제한 안쪽)
SEARCH_MIN_INTERVAL_MINUTES = 50
SEARCH_MIN_INTERVAL_SECONDS = SEARCH_MIN_INTERVAL_MINUTES * 60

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


def parse_utc_timestamp(value):
    """ISO-8601 타임스탬프 문자열 → timezone-aware UTC datetime. 파싱 실패 시 None."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _utc_now(now=None):
    """now(없으면 현재)를 timezone-aware UTC datetime 으로 정규화."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def kst_now(now=None):
    """KST 기준 현재 시각. 테스트에서는 이 함수를 patch 해 시각을 고정한다."""
    if now is None:
        return datetime.now(KST)
    if now.tzinfo is None:
        now = now.replace(tzinfo=KST)
    return now.astimezone(KST)


def _parse_point_date(value):
    """'YYYY-MM-DD' → date. 실패 시 None."""
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def sanitize_price_history(raw_products, today=None):
    """가격 히스토리 products 를 30일 내 포인트만 남기도록 정리.

    - 각 상품: {"lastPrice": int, "lastSeen": ISO-8601 UTC, "points": [[YYYY-MM-DD, price], ...]}
    - 하루 1개(그날 최저가)만 남기고 날짜 오름차순 정렬
    - 오늘 기준 30일을 넘긴 포인트는 제거
    """
    today = today or _utc_now().date()
    cutoff = today - timedelta(days=PRICE_HISTORY_DAYS)
    cleaned = {}
    if not isinstance(raw_products, dict):
        return cleaned
    for pid, entry in raw_products.items():
        if not isinstance(entry, dict):
            continue
        by_day = {}
        for point in entry.get("points") or []:
            if not isinstance(point, (list, tuple)) or len(point) < 2:
                continue
            day = _parse_point_date(point[0])
            price = to_int(point[1])
            if day is None or price <= 0 or day < cutoff:
                continue
            key = day.isoformat()
            if key not in by_day or price < by_day[key]:
                by_day[key] = price
        points = [[key, by_day[key]] for key in sorted(by_day)]
        last_price = to_int(entry.get("lastPrice"))
        if last_price <= 0 and points:
            last_price = points[-1][1]
        last_seen = entry.get("lastSeen")
        cleaned[str(pid)] = {
            "lastPrice": last_price,
            "lastSeen": str(last_seen).strip() if isinstance(last_seen, str) else "",
            "points": points,
        }
    return cleaned


def load_price_history(path=None, today=None):
    """data/price_history.json → products 딕셔너리(30일 지난 포인트 정리됨)."""
    path = path or PRICE_HISTORY_PATH
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}
    products = data.get("products") if isinstance(data, dict) else None
    return sanitize_price_history(products, today=today)


def load_price_history_meta(path=None):
    """data/price_history.json 의 _meta(예: morningDigestDate) 딕셔너리."""
    path = path or PRICE_HISTORY_PATH
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}
    meta = data.get("_meta") if isinstance(data, dict) else None
    return dict(meta) if isinstance(meta, dict) else {}


def save_price_history(products, path=None, now=None, meta=None):
    """가격 히스토리 저장(원자적 쓰기 · 상품당 한 줄로 압축해 초경량 유지)."""
    path = os.fspath(path or PRICE_HISTORY_PATH)
    now = _utc_now(now)
    if meta is None:
        # 기존 파일의 _meta(아침 묶음 발송 날짜 등)는 지우지 않고 유지한다
        meta = load_price_history_meta(path)
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    lines = [
        "{",
        '  "version": 1,',
        '  "updated_at": %s,' % json.dumps(now.replace(microsecond=0).isoformat()),
        '  "window_days": %d,' % PRICE_HISTORY_DAYS,
        '  "count": %d,' % len(products),
        '  "_meta": %s,' % json.dumps(meta or {}, ensure_ascii=False, separators=(",", ":")),
        '  "products": {',
    ]
    items = list(products.items())
    for index, (pid, entry) in enumerate(items):
        body = {
            "lastPrice": to_int(entry.get("lastPrice")),
            "lastSeen": str(entry.get("lastSeen") or ""),
            "points": [[str(day), to_int(price)] for day, price in (entry.get("points") or [])],
        }
        line = "    %s: %s" % (
            json.dumps(str(pid)),
            json.dumps(body, ensure_ascii=False, separators=(",", ":")),
        )
        lines.append(line + ("," if index < len(items) - 1 else ""))
    lines.append("  }")
    lines.append("}")
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    os.replace(temp_path, path)


def prune_price_history(products, now=None):
    """최근 60일 넘게 관측되지 않은 상품 항목을 제거."""
    now = _utc_now(now)
    cutoff = now - timedelta(days=PRICE_HISTORY_RETENTION_DAYS)
    kept = {}
    for pid, entry in products.items():
        seen = parse_utc_timestamp(entry.get("lastSeen"))
        if seen is None or seen < cutoff:
            continue
        kept[str(pid)] = entry
    return kept


def apply_price_history(deals, history, now=None):
    """딜 목록에 30일 가격 히스토리를 반영하고 갱신된 history 를 돌려준다.

    - deals 의 prevPrice / priceDropPct / isLowest30d 는 매번 지우고 실제 관측
      기록만으로 다시 계산한다(캐시 재사용 딜에 남은 옛 배지 제거).
    - 관측일이 2일 이상이거나 직전 lastPrice 와 현재가가 다를 때,
      ref_price(30일 최고가, lastPrice 포함) > price 이면 하락률을 계산해
      drop_pct >= 3% 또는 차액 >= 1,000원일 때만 prevPrice · priceDropPct 기록.
    - 30일 내 관측 중 max_price > price 이고 price <= min_price 이면 isLowest30d.
    - 오늘 관측가를 하루 1개 최저가 포인트로 기록하고 30일 지난 포인트,
      60일 미관측 상품을 정리한다.
    """
    now = _utc_now(now)
    today = now.date()
    today_key = today.isoformat()
    now_iso = now.replace(microsecond=0).isoformat()
    cutoff_day = today - timedelta(days=PRICE_HISTORY_DAYS)
    cutoff_dt = now - timedelta(days=PRICE_HISTORY_DAYS)

    products = prune_price_history(sanitize_price_history(history, today=today), now=now)

    for deal in deals:
        if not isinstance(deal, dict):
            continue
        for key in PRICE_DROP_FIELDS:
            deal.pop(key, None)

        pid = str(deal.get("id") or "").strip()
        price = to_int(deal.get("price"))
        if not pid or price <= 0:
            continue

        entry = products.get(pid) or {}
        points = entry.get("points") or []
        last_price = to_int(entry.get("lastPrice"))
        last_seen = parse_utc_timestamp(entry.get("lastSeen"))
        recent_last = (
            last_price > 0 and last_seen is not None and last_seen >= cutoff_dt
        )

        days = set(day for day, _ in points)
        prices = [value for _, value in points]
        if recent_last:
            prices.append(last_price)
            days.add(last_seen.date().isoformat())

        if prices:
            max_price = max(prices)
            min_price = min(prices)
            multi_day = len(days) >= 2
            price_changed = recent_last and last_price != price
            if (multi_day or price_changed) and max_price > price:
                drop_pct = int(round((max_price - price) * 100.0 / max_price))
                if (drop_pct >= PRICE_DROP_MIN_PCT
                        or (max_price - price) >= PRICE_DROP_MIN_AMOUNT):
                    deal["prevPrice"] = max_price
                    deal["priceDropPct"] = drop_pct
            if max_price > price and price <= min_price:
                deal["isLowest30d"] = True

        # 오늘 포인트: 하루 1개 최저가만 저장
        updated = dict((day, value) for day, value in points)
        if today_key in updated:
            updated[today_key] = min(updated[today_key], price)
        else:
            updated[today_key] = price
        new_points = [
            [day, updated[day]]
            for day in sorted(updated)
            if _parse_point_date(day) is not None and _parse_point_date(day) >= cutoff_day
        ]
        products[pid] = {
            "lastPrice": price,
            "lastSeen": now_iso,
            "points": new_points,
        }

    return prune_price_history(products, now=now)


# G마켓 딜은 쿠팡 상품 ID 와 겹치지 않게 price_history.json 에서 'gmarket:<id>' 키로 추적한다.
GMARKET_HISTORY_PREFIX = "gmarket:"
GMARKET_TRACK_FIELDS = ("prevPrice", "priceDropPct", "isLowest30d")


def gmarket_history_key(deal_id):
    """G마켓 딜 ID → price_history.json 추적 키."""
    return GMARKET_HISTORY_PREFIX + str(deal_id or "").strip()


def update_gmarket_price_history(gmarket_path=None, history_path=None, now=None):
    """data/gmarket_deals.json 의 각 딜을 쿠팡과 같은 30일 가격 추적으로 기록한다.

    - price_history.json 에 'gmarket:<id>' 키로 하루 1개 최저가 포인트를 저장한다.
    - 판정 기준(2일 이상 관측 또는 가격 변동, 30일 최근 관측 대비 하락)과
      isLowest30d · prevPrice · priceDropPct 계산은 쿠팡 apply_price_history 와 동일하다.
    - 추적 결과를 gmarket_deals.json 각 딜의 isLowest30d(및 하락 필드)에 반영한다.
      기존 40개 항목과 다른 필드는 그대로 보존한다.
    - 반환: 추적한 G마켓 딜 수.
    """
    path = os.fspath(gmarket_path or GMARKET_DEALS_PATH)
    history_path = os.fspath(history_path or PRICE_HISTORY_PATH)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return 0
    deals = data.get("deals") if isinstance(data, dict) else None
    if not isinstance(deals, list):
        return 0
    raw_by_key = {}
    tracked = []
    for raw in deals:
        if not isinstance(raw, dict):
            continue
        deal_id = str(raw.get("id") or "").strip()
        price = to_int(raw.get("price"))
        if not deal_id or price <= 0:
            continue
        key = gmarket_history_key(deal_id)
        if key in raw_by_key:
            continue
        raw_by_key[key] = raw
        tracked.append({"id": key, "price": price})
    if not tracked:
        return 0

    history = load_price_history(history_path)
    products = apply_price_history(tracked, history, now=now)
    changed = False
    for item in tracked:
        raw = raw_by_key[item["id"]]
        if raw.get("isLowest30d") is not bool(item.get("isLowest30d")):
            changed = True
        raw["isLowest30d"] = bool(item.get("isLowest30d"))
        for field in ("prevPrice", "priceDropPct"):
            if field in item:
                if raw.get(field) != item[field]:
                    changed = True
                raw[field] = item[field]
            elif field in raw:
                raw.pop(field, None)
                changed = True
    if changed:
        write_json_atomic(path, data)
    save_price_history(products, path=history_path, now=now)
    return len(tracked)


def force_search_env():
    """FORCE_SEARCH=1(또는 true/yes/on) 이면 True."""
    raw = os.environ.get("FORCE_SEARCH", "").strip().lower()
    return raw in ("1", "true", "yes", "on")


def should_run_search(previous, now=None, force=None):
    """직전 deals.json 의 searchUpdatedAt 기준 키워드 검색 실행 여부.

    반환: (run_search, last_search_dt, elapsed_seconds)
      - searchUpdatedAt 이 없거나 파싱 불가 → 실행 (last=None, elapsed=None)
      - FORCE_SEARCH=1 → 실행
      - now - searchUpdatedAt >= 50분 → 실행
      - 그 외(< 50분) → 건너뛰고 캐시 재사용
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    if force is None:
        force = force_search_env()
    previous = previous if isinstance(previous, dict) else {}
    last = parse_utc_timestamp(previous.get("searchUpdatedAt"))
    if force:
        elapsed = (now - last).total_seconds() if last else None
        return True, last, elapsed
    if last is None:
        return True, None, None
    elapsed = (now - last).total_seconds()
    return elapsed >= SEARCH_MIN_INTERVAL_SECONDS, last, elapsed


def cached_search_deals(previous, keywords, min_price, exclude_ids=None):
    """직전 deals.json 의 source == "search" 딜을 키워드별 큐로 복원.

    - 골드박스·앞선 딜의 ID 는 exclude_ids 로 중복 제거
    - 현재 키워드 순서를 우선하고, 목록에 없는 과거 키워드는 뒤에 붙인다
    - 각 큐는 로켓배송 우선(안정 정렬) 유지
    """
    seen = set(str(x) for x in (exclude_ids or ()))
    by_keyword = {}
    appearance = []
    deals = previous.get("deals") if isinstance(previous, dict) else None
    for item in deals or []:
        if not isinstance(item, dict) or item.get("source") != SOURCE_SEARCH:
            continue
        deal_id = str(item.get("id") or "").strip()
        if not deal_id or deal_id in seen:
            continue
        if to_int(item.get("price")) < min_price:
            continue
        seen.add(deal_id)
        keyword = str(item.get("keyword") or "")
        if keyword not in by_keyword:
            by_keyword[keyword] = []
            appearance.append(keyword)
        by_keyword[keyword].append(item)
    ordered = [kw for kw in keywords if kw in by_keyword]
    ordered += [kw for kw in appearance if kw not in ordered]
    queues = []
    for kw in ordered:
        queues.append(sorted(by_keyword[kw], key=lambda d: 0 if d.get("rocket") else 1))
    return queues, seen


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


def telegram_config():
    """TELEGRAM_BOT_TOKEN·TELEGRAM_CHAT_ID 가 둘 다 있을 때만 (token, chat_id) 반환."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return "", ""
    return token, chat_id


def load_sent_ids(path=None):
    """data/sent_telegram.json 에 기록된 발송(확인) 완료 상품 ID 집합."""
    path = path or SENT_TELEGRAM_PATH
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return set()
    ids = data.get("sent_ids") if isinstance(data, dict) else data
    if not isinstance(ids, list):
        return set()
    return set(str(value) for value in ids if str(value).strip())


def save_sent_ids(ids, path=None):
    path = path or SENT_TELEGRAM_PATH
    write_json_atomic(path, {
        "updated_at": datetime.now(KST).replace(microsecond=0).isoformat(),
        "sent_ids": sorted(str(value) for value in ids if str(value).strip()),
    })


def telegram_priority(deal):
    """쿠팡 딜 정렬 보조 키: 골드박스 → 로켓배송 → 높은 가격 → ID."""
    return (
        0 if str(deal.get("badge") or "") == "골드박스" else 1,
        0 if deal.get("rocket") else 1,
        -to_int(deal.get("price")),
        str(deal.get("id") or ""),
    )


def telegram_mall(deal):
    """딜의 몰 구분 — gmarket / toss / coupang(기본)."""
    mall = str((deal or {}).get("mall") or "").strip().lower()
    return mall if mall in ("gmarket", "toss") else "coupang"


def telegram_discount_pct(deal):
    """할인율·하락률 중 가장 큰 값(0~50으로 상한 — 점수 가점용)."""
    raw = max(
        to_int(deal.get("discountRate")),
        to_int(deal.get("discount_rate")),
        to_int(deal.get("priceDropPct")),
        0,
    )
    return min(50, raw)


def telegram_pick_score(deal):
    """3사 통합 정예 선별 점수(높을수록 우선).

    - 몰 기본 가중치: G마켓(수수료 10%) 300 > 쿠팡 200 > 토스 100
    - 할인·하락률: 최대 50%까지 1%당 2점(최대 100점)
    - G마켓: onlineLowest +100 · flashSale +60 · 스타배송 +10
    - 쿠팡: isLowest30d +100 · 골드박스 +30 · 로켓배송 +10
    - 토스: flashSale +60 · isLowest30d +50 · 내일도착 +20 · 평점(최대 +30)
    """
    mall = telegram_mall(deal)
    score = TELEGRAM_MALL_BASE_SCORE[mall] + telegram_discount_pct(deal) * 2
    if mall == "gmarket":
        if deal.get("onlineLowest"):
            score += 100
        if deal.get("flashSale"):
            score += 60
        if deal.get("isStarDelivery"):
            score += 10
    elif mall == "coupang":
        if deal.get("isLowest30d"):
            score += 100
        if str(deal.get("badge") or "") == "골드박스":
            score += 30
        if deal.get("rocket"):
            score += 10
    else:
        if deal.get("flashSale"):
            score += 60
        if deal.get("isLowest30d") or deal.get("lowest30d"):
            score += 50
        if deal.get("isNextDay"):
            score += 20
        try:
            rating = float(deal.get("rating") or 0)
        except (TypeError, ValueError):
            rating = 0.0
        score += min(30, max(0, int(round(rating * 6))))
    return score


def telegram_pick_priority(deal):
    """3사 통합 정렬 키: 점수 내림차순 → 몰 순위 → 몰별 기존 우선순위."""
    mall = telegram_mall(deal)
    if mall == "gmarket":
        tie = gmarket_priority(deal)
    elif mall == "toss":
        tie = toss_priority(deal)
    else:
        tie = telegram_priority(deal)
    return (-telegram_pick_score(deal), TELEGRAM_MALL_TIEBREAK[mall], tie)


def pick_telegram_top_deals(candidates, limit=None):
    """3사 합산 후보 중 정예 상위 N건(기본·최대 TELEGRAM_TOTAL_MAX_PER_RUN = 3)."""
    if limit is None:
        limit = TELEGRAM_TOTAL_MAX_PER_RUN
    limit = max(0, min(int(limit), TELEGRAM_TOTAL_MAX_PER_RUN))
    items = [d for d in (candidates or []) if isinstance(d, dict)]
    return sorted(items, key=telegram_pick_priority)[:limit]


def pick_telegram_deals(candidates, limit=None):
    """쿠팡 새 딜 중 3사 합산 상한(최대 3건) 안에서 우선순위 상위 N개만 고른다."""
    cap = TELEGRAM_MAX_PER_RUN if limit is None else max(0, int(limit))
    return pick_telegram_top_deals(candidates, min(cap, TELEGRAM_TOTAL_MAX_PER_RUN))


def is_quiet_hours_kst(now=None):
    """KST 22:00 ~ 07:59 이면 True — 텔레그램 무음 전송(disable_notification)."""
    hour = kst_now(now).hour
    return hour >= TELEGRAM_QUIET_START_HOUR or hour < TELEGRAM_QUIET_END_HOUR


def is_morning_digest_window(now=None):
    """KST 08:00 ~ 10:59 이면 True — 아침 '오늘의 특가 TOP 5' 묶음 발송 시간대."""
    hour = kst_now(now).hour
    return TELEGRAM_DIGEST_START_HOUR <= hour < TELEGRAM_DIGEST_END_HOUR


def fit_escaped_text(text, limit):
    """html.escape 후 길이가 limit 이하가 되도록 뒤를 '…' 로 줄인 문자열을 반환."""
    if limit <= 0:
        return ""
    if len(html.escape(text)) <= limit:
        return text
    kept = ""
    for char in text:
        if len(html.escape(kept + char + "…")) > limit:
            break
        kept += char
    return (kept + "…") if kept else ""


def telegram_disclosure_for(deal):
    """딜 출처(mall)에 맞는 텔레그램 대가성 문구.

    쿠팡 딜은 TELEGRAM_CAPTION_DISCLOSURE, G마켓 딜(mall == "gmarket")은
    GMARKET_CURATOR_DISCLOSURE, 토스쇼핑 딜(mall == "toss")은
    TOSS_SHARELINK_DISCLOSURE 를 돌려준다.
    """
    mall = str((deal or {}).get("mall") or "").strip().lower()
    if mall == "gmarket":
        return GMARKET_CURATOR_DISCLOSURE
    if mall == "toss":
        return TOSS_SHARELINK_DISCLOSURE
    return TELEGRAM_CAPTION_DISCLOSURE


def format_gmarket_expiry(value):
    """expiresAt(ISO 8601) → 'YYYY-MM-DD HH:MM' (KST). 비었거나 파싱 실패 시 ''. """
    expires = parse_utc_timestamp(str(value or "").strip())
    if expires is None:
        return ""
    return expires.astimezone(KST).strftime("%Y-%m-%d %H:%M")


def build_telegram_caption(deal, now=None):
    """텔레그램 HTML 캡션: 제목·가격 + 맨 아래 평문 URL·확인 시각·혜택 안내·대가성 문구.

    숨긴 링크(<a href>) 없이 제휴 URL 을 본문 평문으로 노출한다.
    쿠팡 딜은 쿠팡 파트너스 문구를, G마켓 딜(mall == "gmarket")은 G마켓 큐레이터 문구를 쓴다.
    길이 한도(TELEGRAM_CAPTION_LIMIT)를 넘으면 제목·본문 쪽만 줄이고 URL 과 footer 는 남긴다.
    """
    title = str(deal.get("title") or "").strip()
    url = str(deal.get("url") or "").strip()
    price = to_int(deal.get("price"))
    if len(title) > TELEGRAM_TITLE_LIMIT:
        title = title[:TELEGRAM_TITLE_LIMIT - 1] + "…"
    stamp = kst_now(now).strftime("%H:%M")

    if str(deal.get("mall") or "").strip().lower() == "toss":
        # v36: 토스쇼핑 쉐어링크 특가 — 가격이 없으면(앱에서 특가 확인) 지어내지 않고 그대로 표기한다.
        # 쿠팡·G마켓 문구는 일절 넣지 않고, 토스 전용 대가성 문구만 붙인다.
        tags = ["토스"]
        if deal.get("flashSale"):
            tags.append("선착순특가")
        if deal.get("isNextDay"):
            tags.append("내일도착")
        header = "🔥 식단선생 핫딜 · " + " · ".join(tags)

        top_lines = []
        if deal.get("flashSale"):
            top_lines.append("⚡ <b>선착순특가!</b>")
        if deal.get("isLowest30d"):
            top_lines.append("📉 <b>30일 최저가!</b>")
        if price > 0:
            price_line = "💰 <b><u>%s</u></b>" % "{:,}원".format(price)
        else:
            price_line = "💰 <b>앱에서 특가 확인</b>"
        try:
            rating = float(deal.get("rating") or 0)
        except (TypeError, ValueError):
            rating = 0.0
        review_count = to_int(deal.get("reviewCount"))
        rating_line = ""
        if rating > 0:
            rating_line = "⭐ %s" % ("%g" % rating)
            if review_count > 0:
                rating_line += " (%s)" % "{:,}".format(review_count)

        footer_lines = ["🕒 %s KST 확인" % stamp]
        expires_text = format_gmarket_expiry(deal.get("expiresAt"))
        if expires_text:
            footer_lines.append("⏰ 마감 %s KST" % expires_text)
        footer_lines.append(TELEGRAM_TOSS_HINT)
        footer_lines.append(telegram_disclosure_for(deal))
        footer = "\n".join(footer_lines)
        tail = footer
        if url.startswith("http"):
            tail = "👇 토스쇼핑에서 바로 보기\n%s\n%s" % (html.escape(url), footer)

        def compose_toss(title_text, header_text):
            body = list(top_lines)
            body.append("<b>%s</b>" % html.escape(header_text))
            if title_text:
                body.append(html.escape(title_text))
            body.append(price_line)
            if rating_line:
                body.append(rating_line)
            return "\n".join(body) + "\n" + tail

        caption = compose_toss(title, header)
        if len(caption) > TELEGRAM_CAPTION_LIMIT:
            # 제목·본문 쪽만 줄인다: 제목 → 헤더 순. URL 블록과 footer(대가성 문구)는 남긴다.
            title = fit_escaped_text(title, TELEGRAM_CAPTION_LIMIT - len(compose_toss("", header)))
            caption = compose_toss(title, header)
            if len(caption) > TELEGRAM_CAPTION_LIMIT:
                header = fit_escaped_text(header, TELEGRAM_CAPTION_LIMIT - len(compose_toss("", "")))
                caption = compose_toss("", header)
        return caption

    is_gmarket = str(deal.get("mall") or "").strip().lower() == "gmarket"

    if is_gmarket:
        # G마켓 엄선 특가: 온라인 최저가·플래시세일 배지 강조, 쿠폰가·스타배송 표시,
        # 마감 시각(expiresAt) 안내. 쿠팡 관련 문구는 일절 넣지 않는다.
        tags = ["G마켓"]
        badge = str(deal.get("badge") or "").strip()
        if badge:
            tags.append(badge)
        if deal.get("isStarDelivery"):
            tags.append("스타배송")
        header = "🔥 식단선생 핫딜 · " + " · ".join(tags)

        top_lines = []
        if deal.get("onlineLowest"):
            top_lines.append("🏆 <b>온라인 최저가!</b>")
        if deal.get("flashSale"):
            top_lines.append("⚡ <b>플래시세일!</b>")

        original_price = to_int(deal.get("originalPrice"))
        discount_rate = to_int(deal.get("discountRate"))
        if original_price > price and discount_rate <= 0:
            discount_rate = calc_discount(original_price, price)
        price_line = "💰 <b><u>%s</u></b>" % "{:,}원".format(price)
        if discount_rate > 0:
            price_line += " <b>-%d%%</b>" % discount_rate
        if original_price > price:
            price_line += " <s>%s</s>" % "{:,}원".format(original_price)

        footer_lines = ["🕒 %s KST 확인" % stamp]
        expires_text = format_gmarket_expiry(deal.get("expiresAt"))
        if expires_text:
            footer_lines.append("⏰ 마감 %s KST" % expires_text)
        footer_lines.append(TELEGRAM_GMARKET_HINT)
        footer_lines.append(telegram_disclosure_for(deal))
        footer = "\n".join(footer_lines)
        tail = footer
        if url.startswith("http"):
            tail = "👇 G마켓에서 바로 보기\n%s\n%s" % (html.escape(url), footer)

        def compose_gmarket(title_text, header_text):
            body = list(top_lines)
            body.append("<b>%s</b>" % html.escape(header_text))
            if title_text:
                body.append(html.escape(title_text))
            body.append(price_line)
            return "\n".join(body) + "\n" + tail

        caption = compose_gmarket(title, header)
        if len(caption) > TELEGRAM_CAPTION_LIMIT:
            # 제목·본문 쪽만 줄인다: 제목 → 헤더 순. URL 블록과 footer(대가성 문구)는 남긴다.
            title = fit_escaped_text(title, TELEGRAM_CAPTION_LIMIT - len(compose_gmarket("", header)))
            caption = compose_gmarket(title, header)
            if len(caption) > TELEGRAM_CAPTION_LIMIT:
                header = fit_escaped_text(header, TELEGRAM_CAPTION_LIMIT - len(compose_gmarket("", "")))
                caption = compose_gmarket("", header)
        return caption

    tags = []
    badge = str(deal.get("badge") or "").strip()
    if badge:
        tags.append(badge)
    if deal.get("rocket"):
        tags.append("로켓배송")
    if deal.get("rocket_fresh"):
        tags.append("로켓프레시")
    header = "🔥 식단선생 핫딜"
    if tags:
        header += " · " + " · ".join(tags)

    # 진짜 30일 가격 기록에서 나온 하락 정보만 표시한다 (지어낸 할인 금지)
    drop_pct = to_int(deal.get("priceDropPct"))
    prev_price = to_int(deal.get("prevPrice"))
    top_lines = []
    if deal.get("isLowest30d"):
        lowest = "📉 <b>30일 최저가!"
        if drop_pct > 0:
            lowest += " (-%d%%)" % drop_pct
        top_lines.append(lowest + "</b>")
    elif drop_pct > 0:
        top_lines.append("📉 <b>이전가 대비 -%d%% 하락!</b>" % drop_pct)
    # 가격 줄: 가격 숫자를 굵게+밑줄로 강조하고, 로켓배송이면 와우가·아니면 쿠폰가 안내를 붙인다
    price_hint = "와우가? ↓" if deal.get("rocket") else "쿠폰가? ↓"
    price_line = "💰 <b><u>%s</u> (%s)</b>" % ("{:,}원".format(price), price_hint)
    if prev_price > price:
        price_line += " <s>%s</s>" % "{:,}원".format(prev_price)

    # 캡션 맨 아래: 평문 쿠팡 URL + 확인 시각 + 와우·쿠폰 안내 + 공식 제휴 대가성 문구 (잘려도 이 줄들은 남긴다)
    footer = "🕒 %s KST 확인\n%s\n%s" % (stamp, TELEGRAM_WOW_HINT, telegram_disclosure_for(deal))
    tail = footer
    if url.startswith("http"):
        tail = "👇 쿠팡에서 바로 보기\n%s\n%s" % (html.escape(url), footer)

    def compose(title_text, header_text):
        body = list(top_lines)
        body.append("<b>%s</b>" % html.escape(header_text))
        if title_text:
            body.append(html.escape(title_text))
        body.append(price_line)
        return "\n".join(body) + "\n" + tail

    caption = compose(title, header)
    if len(caption) > TELEGRAM_CAPTION_LIMIT:
        # 제목·본문 쪽만 줄인다: 제목 → 헤더 순. URL 블록과 footer 는 그대로 남긴다.
        title = fit_escaped_text(title, TELEGRAM_CAPTION_LIMIT - len(compose("", header)))
        caption = compose(title, header)
        if len(caption) > TELEGRAM_CAPTION_LIMIT:
            header = fit_escaped_text(header, TELEGRAM_CAPTION_LIMIT - len(compose("", "")))
            caption = compose("", header)
    return caption


def digest_rank(deal):
    """아침 묶음 정렬: ① 30일 최저가 ② 할인율(하락률) 높은 순 ③ 높은 가격 ④ ID."""
    drop_pct = max(to_int(deal.get("priceDropPct")), to_int(deal.get("discount_rate")))
    return (
        0 if deal.get("isLowest30d") else 1,
        -drop_pct,
        -to_int(deal.get("price")),
        str(deal.get("id") or ""),
    )


def pick_digest_deals(deals, limit=TELEGRAM_DIGEST_TOP_N):
    """아침 묶음 상위 N개: 골드박스 딜 우선(없으면 전체) → digest_rank 순."""
    items = [d for d in (deals or []) if isinstance(d, dict) and str(d.get("url") or "").startswith("http")]
    goldbox = [
        d for d in items
        if d.get("source") == SOURCE_GOLDBOX or str(d.get("badge") or "") == "골드박스"
    ]
    pool = goldbox or items
    return sorted(pool, key=digest_rank)[:max(0, int(limit))]


def build_morning_digest(deals, now=None):
    """아침 8시 묶음 리포트 HTML 텍스트(오늘의 특가 TOP 5). 대상이 없으면 빈 문자열."""
    top = pick_digest_deals(deals)
    if not top:
        return ""
    stamp = kst_now(now).strftime("%H:%M")
    lines = [TELEGRAM_DIGEST_TITLE, ""]
    for index, deal in enumerate(top, 1):
        title = str(deal.get("title") or "").strip()
        if len(title) > TELEGRAM_TITLE_LIMIT:
            title = title[:TELEGRAM_TITLE_LIMIT - 1] + "…"
        url = str(deal.get("url") or "").strip()
        price = "{:,}원".format(to_int(deal.get("price")))
        lines.append("%d. %s — <b><u>%s</u></b>" % (index, html.escape(title), price))
        if url.startswith("http"):
            lines.append(html.escape(url))
    lines.append("")
    lines.append(TELEGRAM_WOW_HINT)
    lines.append(TELEGRAM_DIGEST_FOOTER % stamp)
    return "\n".join(lines)


def notify_morning_digest(deals, now=None, history_path=None):
    """아침 8~11시(KST) '오늘의 특가 TOP 5' 1건을 하루 1번만 발송하고 날짜를 기록.

    - data/price_history.json 의 `_meta.morningDigestDate` 에 오늘 KST 날짜를 남긴다.
    - 발송 성공 시에만 날짜를 기록하므로 실패하면 다음 실행(30분 뒤)에서 다시 시도한다.
    반환: 발송했으면 1, 아니면 0. (예외는 밖으로 던지지 않는다)
    """
    token, chat_id = telegram_config()
    if not token or not chat_id:
        return 0
    now = kst_now(now)
    if not is_morning_digest_window(now):
        return 0

    path = os.fspath(history_path or PRICE_HISTORY_PATH)
    today_key = now.strftime("%Y-%m-%d")
    meta = load_price_history_meta(path)
    if str(meta.get(MORNING_DIGEST_META_KEY) or "") == today_key:
        log("Morning digest already sent for %s" % today_key)
        return 0

    text = build_morning_digest(deals, now=now)
    if not text:
        return 0
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
        "disable_notification": is_quiet_hours_kst(now),
    }
    try:
        telegram_api_call(token, "sendMessage", payload)
    except Exception as exc:  # noqa: BLE001
        log("Morning digest send failed: %s" % exc)
        return 0

    meta = dict(meta)
    meta[MORNING_DIGEST_META_KEY] = today_key
    try:
        products = load_price_history(path, today=_utc_now(now).date())
        save_price_history(products, path=path, now=now, meta=meta)
    except OSError as exc:
        log("Morning digest sent but could not record date: %s" % exc)
    log("Morning digest sent (%s, TOP %d)" % (today_key, len(pick_digest_deals(deals))))
    return 1


def telegram_api_call(token, method, payload, timeout=TELEGRAM_TIMEOUT):
    """텔레그램 Bot API 호출(JSON POST). 실패 시 토큰을 노출하지 않는 예외를 던진다."""
    url = "%s/bot%s/%s" % (TELEGRAM_API_BASE, token, method)
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            text = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]
        except Exception:  # noqa: BLE001
            pass
        raise RuntimeError("Telegram API HTTP %s: %s" % (exc.code, detail or exc.reason)) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError("Telegram API request failed: %s" % (exc.reason,)) from exc

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Telegram API returned invalid JSON: %s" % text[:200]) from exc
    if not isinstance(data, dict) or not data.get("ok"):
        description = data.get("description") if isinstance(data, dict) else text[:200]
        raise RuntimeError("Telegram API error: %s" % description)
    return data


def send_telegram_deal(token, chat_id, deal, now=None):
    """딜 1건을 텔레그램으로 전송. 이미지가 있으면 sendPhoto, 실패/이미지 없음이면 sendMessage.

    KST 22:00~07:59 이면 payload 에 disable_notification=true (야간 무음), 낮에는 false.
    """
    caption = build_telegram_caption(deal, now=now)
    image = str(deal.get("image") or "").strip()
    silent = is_quiet_hours_kst(now)

    # 인라인 버튼(reply_markup) 없이 캡션 본문의 평문 URL 로만 쿠팡 링크를 안내한다.
    if image.startswith("http"):
        payload = {
            "chat_id": chat_id,
            "photo": image,
            "caption": caption,
            "parse_mode": "HTML",
            "disable_notification": silent,
        }
        try:
            return telegram_api_call(token, "sendPhoto", payload)
        except Exception as exc:  # noqa: BLE001
            log("Telegram sendPhoto failed [%s]; falling back to sendMessage: %s"
                % (deal.get("id"), exc))

    payload = {
        "chat_id": chat_id,
        "text": caption,
        "parse_mode": "HTML",
        "disable_notification": silent,
    }
    return telegram_api_call(token, "sendMessage", payload)


def collect_coupang_telegram_candidates(deals, previous_ids=None, sent_path=None):
    """쿠팡 후보: 직전 deals.json ID·sent_telegram.json 기록을 뺀 새 딜."""
    already = load_sent_ids(sent_path) | set(str(x) for x in (previous_ids or ()))
    candidates = []
    seen = set()
    for deal in deals or []:
        if not isinstance(deal, dict):
            continue
        deal_id = str(deal.get("id") or "")
        if not deal_id or deal_id in seen or deal_id in already:
            continue
        seen.add(deal_id)
        item = dict(deal)
        item["mall"] = "coupang"
        candidates.append(item)
    return candidates


def send_telegram_targets(token, chat_id, targets, now=None):
    """선정된 딜 목록을 차례로 전송하고, 실제 발송에 성공한 딜만 반환한다."""
    sent = []
    for deal in targets:
        try:
            send_telegram_deal(token, chat_id, deal, now=now)
            sent.append(deal)
        except Exception as exc:  # noqa: BLE001
            log("Telegram send failed [%s]: %s" % (deal.get("id"), exc))
    return sent


def notify_telegram(deals, previous_ids=None, sent_path=None):
    """쿠팡 새 딜 중 3사 합산 상한(최대 3건) 안에서 정예 상위만 텔레그램으로 알린다.

    - TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID 가 둘 다 없으면 아무것도 하지 않는다.
    - 직전 deals.json 에 있던 ID 와 data/sent_telegram.json 에 기록된 ID 는 건너뛴다.
    - 실제 발송에 성공한 딜만 sent_telegram.json 에 기록한다.
    - 어떤 실패가 나도 예외를 밖으로 던지지 않는다 (deals.json 갱신 보호).
    """
    token, chat_id = telegram_config()
    if not token or not chat_id:
        return 0

    path = sent_path or SENT_TELEGRAM_PATH
    try:
        candidates = collect_coupang_telegram_candidates(deals, previous_ids, path)
        if not candidates:
            log("Telegram: no new deals to notify")
            return 0

        targets = pick_telegram_top_deals(candidates, TELEGRAM_TOTAL_MAX_PER_RUN)
        sent_deals = send_telegram_targets(token, chat_id, targets)
        log("Telegram: %d new deals, sent %d" % (len(candidates), len(sent_deals)))

        if sent_deals:
            try:
                record = load_sent_ids(path) | set(str(d.get("id") or "") for d in sent_deals)
                save_sent_ids(record, path)
            except OSError as exc:
                log("Telegram: could not save sent state: %s" % exc)
        return len(sent_deals)
    except Exception as exc:  # noqa: BLE001
        log("Telegram notification skipped after error: %s" % exc)
        return 0


def load_gmarket_deals(path=None):
    """data/gmarket_deals.json → 딜 원본 목록(읽기 전용). 파일이 없거나 잘못되면 []. """
    path = os.fspath(path or GMARKET_DEALS_PATH)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return []
    deals = data.get("deals") if isinstance(data, dict) else data
    if not isinstance(deals, list):
        return []
    return [item for item in deals if isinstance(item, dict)]


def normalize_gmarket_deal(raw):
    """gmarket_deals.json 항목 1건을 텔레그램 캡션/전송용 딜로 정규화. 부적합하면 None."""
    if not isinstance(raw, dict):
        return None
    title = str(raw.get("title") or "").strip()
    url = str(raw.get("affiliateUrl") or raw.get("url") or "").strip()
    price = to_int(raw.get("price"))
    if not title or not url.startswith("http") or price <= 0:
        return None
    deal_id = str(raw.get("id") or "").strip()
    if not deal_id:
        deal_id = "gm-" + hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
    image = str(raw.get("imageUrl") or raw.get("image") or "").strip()
    if not image.startswith("http"):
        image = ""
    original_price = to_int(raw.get("originalPrice"))
    discount_rate = to_int(raw.get("discountRate"))
    if original_price > price:
        if discount_rate <= 0:
            discount_rate = calc_discount(original_price, price)
        discount_rate = max(1, min(100, discount_rate))
    else:
        original_price = 0
        discount_rate = 0
    expires = raw.get("expiresAt")
    return {
        "id": deal_id,
        "mall": "gmarket",
        "title": title,
        "price": price,
        "originalPrice": original_price,
        "discountRate": discount_rate,
        "image": image,
        "imageUrl": image,
        "url": url,
        "affiliateUrl": url,
        "badge": str(raw.get("badge") or "").strip(),
        "isStarDelivery": bool(raw.get("isStarDelivery")),
        "isFreeShipping": bool(raw.get("isFreeShipping")),
        "onlineLowest": bool(raw.get("onlineLowest")),
        "flashSale": bool(raw.get("flashSale")),
        "expiresAt": expires.strip() if isinstance(expires, str) else "",
        "category": str(raw.get("category") or "").strip(),
    }


def is_gmarket_deal_expired(deal, now=None):
    """expiresAt <= now 이면 True. expiresAt 이 없거나 파싱 불가면 만료로 보지 않는다."""
    expires = parse_utc_timestamp(str((deal or {}).get("expiresAt") or "").strip())
    if expires is None:
        return False
    return expires <= _utc_now(now)


def gmarket_priority(deal):
    """G마켓 발송 우선순위: 플래시세일 → 온라인 최저가 → 할인율 → 높은 가격 → ID."""
    return (
        0 if deal.get("flashSale") else 1,
        0 if deal.get("onlineLowest") else 1,
        -to_int(deal.get("discountRate")),
        -to_int(deal.get("price")),
        str(deal.get("id") or ""),
    )


def pick_gmarket_deals(candidates, limit=None):
    """신규 G마켓 딜 중 3사 합산 상한(최대 3건) 안에서 우선순위 상위 N개만 고른다."""
    cap = GMARKET_TELEGRAM_MAX_PER_RUN if limit is None else max(0, int(limit))
    return pick_telegram_top_deals(candidates, min(cap, TELEGRAM_TOTAL_MAX_PER_RUN))


def load_sent_gmarket_ids(path=None):
    """price_history.json `_meta.sentGmarketIds` 에 기록된 G마켓 발송 ID 목록."""
    meta = load_price_history_meta(os.fspath(path) if path else None)
    ids = meta.get(GMARKET_SENT_META_KEY)
    if not isinstance(ids, list):
        return []
    result = []
    seen = set()
    for value in ids:
        text = str(value).strip()
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


def save_sent_gmarket_ids(ids, path=None, now=None):
    """G마켓 발송 ID 를 price_history.json `_meta.sentGmarketIds` 에 최근 500개만 저장.

    워크플로(update-deals.yml)가 커밋하는 파일이라 CI 실행 사이에도 발송 상태가 유지된다.
    기존 _meta(예: morningDigestDate)는 보존한다.
    """
    path = os.fspath(path or PRICE_HISTORY_PATH)
    now = _utc_now(now)
    meta = load_price_history_meta(path)
    cleaned = []
    seen = set()
    for value in ids:
        text = str(value).strip()
        if text and text not in seen:
            seen.add(text)
            cleaned.append(text)
    meta[GMARKET_SENT_META_KEY] = cleaned[-GMARKET_SENT_LIMIT:]
    products = load_price_history(path, today=now.date())
    save_price_history(products, path=path, now=now, meta=meta)


def collect_gmarket_telegram_candidates(gmarket_path=None, history_path=None, now=None):
    """G마켓 텔레그램 후보: 유효·미만료·미발송 딜과 기존 발송 ID 목록."""
    history_path = os.fspath(history_path or PRICE_HISTORY_PATH)
    now_kst = kst_now(now)
    sent_ids = load_sent_gmarket_ids(history_path)
    sent_set = set(sent_ids)
    candidates = []
    seen = set()
    for raw in load_gmarket_deals(gmarket_path):
        deal = normalize_gmarket_deal(raw)
        if not deal or deal["id"] in seen:
            continue
        seen.add(deal["id"])
        if is_gmarket_deal_expired(deal, now=now_kst):
            continue
        if deal["id"] in sent_set:
            continue
        candidates.append(deal)
    return candidates, sent_ids


def notify_gmarket_telegram(gmarket_path=None, history_path=None, now=None):
    """data/gmarket_deals.json 의 유효한 신규 G마켓 딜을 텔레그램으로 최대 3건 전송.

    - TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID 가 없으면 조용히 0 반환.
    - expiresAt <= now 인 만료 딜은 보내지 않는다.
    - 발송 이력은 price_history.json `_meta.sentGmarketIds`(최근 500개)로 관리해
      중복 발송 0건을 보장한다. 실제 발송된 딜만 기록해 탈락 후보는 다음 회차 기회를 갖는다.
    - gmarket_deals.json 은 읽기만 한다. 어떤 실패도 예외를 밖으로 던지지 않는다.
    """
    token, chat_id = telegram_config()
    if not token or not chat_id:
        return 0
    now_kst = kst_now(now)
    history_path = os.fspath(history_path or PRICE_HISTORY_PATH)
    try:
        candidates, sent_ids = collect_gmarket_telegram_candidates(
            gmarket_path, history_path, now_kst)
        if not candidates:
            log("G마켓 텔레그램: 발송할 신규 딜 없음")
            return 0

        targets = pick_telegram_top_deals(candidates, TELEGRAM_TOTAL_MAX_PER_RUN)
        sent_deals = send_telegram_targets(token, chat_id, targets, now=now_kst)
        newly_sent = [deal["id"] for deal in sent_deals]
        log("G마켓 텔레그램: 신규 %d건 중 %d건 발송" % (len(candidates), len(newly_sent)))

        if newly_sent:
            try:
                save_sent_gmarket_ids(sent_ids + newly_sent, path=history_path, now=now_kst)
            except OSError as exc:
                log("G마켓 텔레그램: 발송 기록 저장 실패: %s" % exc)
        return len(newly_sent)
    except Exception as exc:  # noqa: BLE001
        log("G마켓 텔레그램 알림 건너뜀: %s" % exc)
        return 0


def load_toss_deals(path=None):
    """data/toss_deals.json → 딜 원본 목록(읽기 전용). 파일이 없거나 잘못되면 []. """
    path = os.fspath(path or TOSS_DEALS_PATH)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return []
    deals = data.get("deals") if isinstance(data, dict) else data
    if not isinstance(deals, list):
        return []
    return [item for item in deals if isinstance(item, dict)]


def normalize_toss_deal(raw):
    """toss_deals.json 항목 1건을 텔레그램 캡션/전송용 딜로 정규화. 부적합하면 None.

    토스쇼핑은 웹에 가격이 없으면 price 가 null(앱에서 특가 확인)이므로 가격 0 을 허용하고
    지어내지 않는다. 제목·링크가 없으면 None.
    """
    if not isinstance(raw, dict):
        return None
    title = str(raw.get("title") or "").strip()
    url = str(raw.get("affiliateUrl") or raw.get("url") or "").strip()
    if not title or not url.startswith("http"):
        return None
    price = to_int(raw.get("price"))
    if price < 0:
        price = 0
    deal_id = str(raw.get("id") or "").strip()
    if not deal_id:
        deal_id = "toss-" + hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
    image = str(raw.get("imageUrl") or raw.get("image") or "").strip()
    if not image.startswith("http"):
        image = ""
    expires = raw.get("expiresAt")
    try:
        rating = float(raw.get("rating") or 0)
    except (TypeError, ValueError):
        rating = 0.0
    return {
        "id": deal_id,
        "mall": "toss",
        "title": title,
        "price": price,
        "image": image,
        "imageUrl": image,
        "url": url,
        "affiliateUrl": url,
        "flashSale": bool(raw.get("flashSale")),
        "isLowest30d": bool(raw.get("lowest30d") if raw.get("lowest30d") is not None else raw.get("isLowest30d")),
        "isNextDay": bool(raw.get("isNextDay")),
        "rating": rating,
        "reviewCount": to_int(raw.get("reviewCount")),
        "expiresAt": expires.strip() if isinstance(expires, str) else "",
        "category": str(raw.get("category") or "").strip(),
    }


def is_toss_deal_expired(deal, now=None):
    """expiresAt <= now 이면 True. expiresAt 이 없거나 파싱 불가면 만료로 보지 않는다."""
    expires = parse_utc_timestamp(str((deal or {}).get("expiresAt") or "").strip())
    if expires is None:
        return False
    return expires <= _utc_now(now)


def toss_priority(deal):
    """토스 발송 우선순위: 선착순특가 → 30일 최저가 → 내일도착 → 평점 → 상품평 수 → ID."""
    return (
        0 if deal.get("flashSale") else 1,
        0 if deal.get("isLowest30d") else 1,
        0 if deal.get("isNextDay") else 1,
        -(float(deal.get("rating") or 0)),
        -to_int(deal.get("reviewCount")),
        str(deal.get("id") or ""),
    )


def pick_toss_deals(candidates, limit=None):
    """신규 토스 딜 중 3사 합산 상한(최대 3건) 안에서 우선순위 상위 N개만 고른다."""
    cap = TOSS_TELEGRAM_MAX_PER_RUN if limit is None else max(0, int(limit))
    return pick_telegram_top_deals(candidates, min(cap, TELEGRAM_TOTAL_MAX_PER_RUN))


def load_sent_toss_ids(path=None):
    """price_history.json `_meta.sentTossIds` 에 기록된 토스 발송 ID 목록."""
    meta = load_price_history_meta(os.fspath(path) if path else None)
    ids = meta.get(TOSS_SENT_META_KEY)
    if not isinstance(ids, list):
        return []
    result = []
    seen = set()
    for value in ids:
        text = str(value).strip()
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


def save_sent_toss_ids(ids, path=None, now=None):
    """토스 발송 ID 를 price_history.json `_meta.sentTossIds` 에 최근 500개만 저장.

    기존 _meta(예: morningDigestDate · sentGmarketIds)는 보존한다.
    """
    path = os.fspath(path or PRICE_HISTORY_PATH)
    now = _utc_now(now)
    meta = load_price_history_meta(path)
    cleaned = []
    seen = set()
    for value in ids:
        text = str(value).strip()
        if text and text not in seen:
            seen.add(text)
            cleaned.append(text)
    meta[TOSS_SENT_META_KEY] = cleaned[-TOSS_SENT_LIMIT:]
    products = load_price_history(path, today=now.date())
    save_price_history(products, path=path, now=now, meta=meta)


def collect_toss_telegram_candidates(toss_path=None, history_path=None, now=None):
    """토스 텔레그램 후보: 유효·미만료·미발송 딜과 기존 발송 ID 목록."""
    history_path = os.fspath(history_path or PRICE_HISTORY_PATH)
    now_kst = kst_now(now)
    sent_ids = load_sent_toss_ids(history_path)
    sent_set = set(sent_ids)
    candidates = []
    seen = set()
    for raw in load_toss_deals(toss_path):
        deal = normalize_toss_deal(raw)
        if not deal or deal["id"] in seen:
            continue
        seen.add(deal["id"])
        if is_toss_deal_expired(deal, now=now_kst):
            continue
        if deal["id"] in sent_set:
            continue
        candidates.append(deal)
    return candidates, sent_ids


def notify_toss_telegram(toss_path=None, history_path=None, now=None):
    """data/toss_deals.json 의 유효한 신규 토스쇼핑 딜을 텔레그램으로 최대 3건 전송.

    - TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID 가 없으면 조용히 0 반환.
    - expiresAt <= now 인 만료 딜은 보내지 않는다.
    - 발송 이력은 price_history.json `_meta.sentTossIds`(최근 500개)로 관리해
      중복 발송 0건을 보장한다. 실제 발송된 딜만 기록해 탈락 후보는 다음 회차 기회를 갖는다.
    - toss_deals.json 은 읽기만 한다. 어떤 실패도 예외를 밖으로 던지지 않는다.
    """
    token, chat_id = telegram_config()
    if not token or not chat_id:
        return 0
    now_kst = kst_now(now)
    history_path = os.fspath(history_path or PRICE_HISTORY_PATH)
    try:
        candidates, sent_ids = collect_toss_telegram_candidates(
            toss_path, history_path, now_kst)
        if not candidates:
            log("토스 텔레그램: 발송할 신규 딜 없음")
            return 0

        targets = pick_telegram_top_deals(candidates, TELEGRAM_TOTAL_MAX_PER_RUN)
        sent_deals = send_telegram_targets(token, chat_id, targets, now=now_kst)
        newly_sent = [deal["id"] for deal in sent_deals]
        log("토스 텔레그램: 신규 %d건 중 %d건 발송" % (len(candidates), len(newly_sent)))

        if newly_sent:
            try:
                save_sent_toss_ids(sent_ids + newly_sent, path=history_path, now=now_kst)
            except OSError as exc:
                log("토스 텔레그램: 발송 기록 저장 실패: %s" % exc)
        return len(newly_sent)
    except Exception as exc:  # noqa: BLE001
        log("토스 텔레그램 알림 건너뜀: %s" % exc)
        return 0


def notify_telegram_all(coupang_deals, previous_ids=None, sent_path=None,
                        gmarket_path=None, toss_path=None, history_path=None, now=None):
    """3사(쿠팡·G마켓·토스) 신규 딜을 합쳐 정예 상위 최대 3건만 한 번에 발송한다.

    - 쿠팡·G마켓·토스를 통틀어 1회 실행 sent_count <= TELEGRAM_TOTAL_MAX_PER_RUN(3) 보장.
    - 점수: G마켓(onlineLowest/flashSale/할인율) → 쿠팡(isLowest30d/할인율) → 토스 특가.
    - 실제 발송에 성공한 딜만 해당 몰의 발송 이력(sent_telegram.json,
      _meta.sentGmarketIds, _meta.sentTossIds)에 기록 → 탈락 후보는 다음 회차 재도전.
    - TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID 가 없으면 아무것도 하지 않는다.
    - 어떤 실패도 예외를 밖으로 던지지 않는다.
    """
    token, chat_id = telegram_config()
    if not token or not chat_id:
        return 0
    now_kst = kst_now(now)
    sent_path = sent_path or SENT_TELEGRAM_PATH
    history_path = os.fspath(history_path or PRICE_HISTORY_PATH)
    try:
        coupang_candidates = collect_coupang_telegram_candidates(
            coupang_deals, previous_ids, sent_path)
        gmarket_candidates, gmarket_sent_ids = collect_gmarket_telegram_candidates(
            gmarket_path, history_path, now_kst)
        toss_candidates, toss_sent_ids = collect_toss_telegram_candidates(
            toss_path, history_path, now_kst)
        candidates = coupang_candidates + gmarket_candidates + toss_candidates
        if not candidates:
            log("텔레그램 통합: 발송할 신규 딜 없음")
            return 0

        targets = pick_telegram_top_deals(candidates, TELEGRAM_TOTAL_MAX_PER_RUN)
        sent_deals = send_telegram_targets(token, chat_id, targets, now=now_kst)
        coupang_new = [d["id"] for d in sent_deals if telegram_mall(d) == "coupang"]
        gmarket_new = [d["id"] for d in sent_deals if telegram_mall(d) == "gmarket"]
        toss_new = [d["id"] for d in sent_deals if telegram_mall(d) == "toss"]

        if coupang_new:
            try:
                save_sent_ids(load_sent_ids(sent_path) | set(coupang_new), sent_path)
            except OSError as exc:
                log("텔레그램: could not save coupang sent state: %s" % exc)
        if gmarket_new:
            try:
                save_sent_gmarket_ids(gmarket_sent_ids + gmarket_new,
                                      path=history_path, now=now_kst)
            except OSError as exc:
                log("G마켓 텔레그램: 발송 기록 저장 실패: %s" % exc)
        if toss_new:
            try:
                save_sent_toss_ids(toss_sent_ids + toss_new,
                                   path=history_path, now=now_kst)
            except OSError as exc:
                log("토스 텔레그램: 발송 기록 저장 실패: %s" % exc)

        log("텔레그램 통합: 신규 %d건 중 %d건 발송 (G마켓 %d · 쿠팡 %d · 토스 %d)"
            % (len(candidates), len(sent_deals),
               len(gmarket_new), len(coupang_new), len(toss_new)))
        return len(sent_deals)
    except Exception as exc:  # noqa: BLE001
        log("텔레그램 통합 알림 건너뜀: %s" % exc)
        return 0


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

    # 직전 deals.json — searchUpdatedAt 판단과 텔레그램 중복 발송 방지에 함께 쓴다.
    previous = load_existing()
    previous_search_updated_at = (
        previous.get("searchUpdatedAt") if isinstance(previous, dict) else None
    )
    previous_ids = set()
    if isinstance(previous, dict) and isinstance(previous.get("deals"), list):
        for item in previous["deals"]:
            if isinstance(item, dict) and str(item.get("id") or "").strip():
                previous_ids.add(str(item.get("id")))

    # 1) 골드박스 (매 실행 호출 — 실패해도 키워드 검색은 계속 시도)
    goldbox_deals, goldbox_ok = collect_goldbox(access_key, secret_key, sub_id, min_price)

    # 2) 키워드 검색: 50분 이상 지났을 때만 호출, 아니면 캐시 재사용
    seen_ids = set(deal["id"] for deal in goldbox_deals)
    run_search, _, elapsed = should_run_search(previous)
    if run_search:
        log("Search executed (%d keywords)" % len(keywords))
        keyword_queues = collect_keyword_deals(
            access_key, secret_key, sub_id, min_price, keywords, seen_ids
        )
        search_updated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    else:
        keyword_queues, _ = cached_search_deals(
            previous, keywords, min_price, exclude_ids=seen_ids
        )
        cached_count = sum(len(queue) for queue in keyword_queues)
        log("Search skipped (last run %dm ago); reused %d cached search deals"
            % (int(elapsed // 60), cached_count))
        search_updated_at = previous_search_updated_at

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

    # 4) 30일 가격 히스토리 반영 (실제 관측 기록 기반 하락률·30일 최저가 배지)
    history = None
    try:
        history = apply_price_history(selected, load_price_history())
    except Exception as exc:  # noqa: BLE001
        log("Price history skipped after error: %s" % exc)

    output = {
        "mode": "live",
        "updated_at": datetime.now(KST).replace(microsecond=0).isoformat(),
        "searchUpdatedAt": search_updated_at,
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
    log("searchUpdatedAt=%s" % search_updated_at)

    if history is not None:
        try:
            save_price_history(history)
            log("Updated data/price_history.json (%d products, window=%d days)"
                % (len(history), PRICE_HISTORY_DAYS))
        except OSError as exc:
            log("Could not save price history: %s" % exc)

    # G마켓 30일 최저가 추적 (gmarket:<id> 키 · gmarket_deals.json 에 isLowest30d 반영)
    try:
        gmarket_tracked = update_gmarket_price_history()
        log("Updated gmarket price history (%d deals)" % gmarket_tracked)
    except Exception as exc:  # noqa: BLE001
        log("Gmarket price history skipped after error: %s" % exc)

    # 텔레그램 자동 알림 — 3사 합산 정예 상위 최대 3건 (실패해도 deals.json 갱신에는 영향 없음)
    try:
        notify_telegram_all(selected, previous_ids)
    except Exception as exc:  # noqa: BLE001
        log("Telegram notification skipped after error: %s" % exc)

    # 아침 8~11시(KST) '오늘의 특가 TOP 5' 묶음 리포트 (하루 1회 · price_history.json _meta 기록)
    try:
        notify_morning_digest(selected)
    except Exception as exc:  # noqa: BLE001
        log("Morning digest skipped after error: %s" % exc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
