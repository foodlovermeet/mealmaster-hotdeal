# 🔥 식단선생 핫딜 (`mealmaster-hotdeal`)

쿠팡·G마켓·토스 **3사 실시간 특가**를 한곳에서 보여 주는 정적 핫딜 페이지입니다. 쿠팡파트너스 **골드박스 + 키워드 검색** 핫딜은 GitHub Actions로 30분마다 자동 수집·갱신하고, 식단선생이 직접 고른 G마켓 엄선 특가와 토스쇼핑 쉐어링크 특가를 함께 모아 GitHub Pages로 제공합니다.

- 라이브 페이지: https://mealmaster-hotdeal.allmasterkor.workers.dev/
- 저장소: https://github.com/foodlovermeet/mealmaster-hotdeal

> 이 페이지는 쿠팡 파트너스 · G마켓 큐레이터 · 토스쇼핑 쉐어링크 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.

## 저장소 구조

```
.
├── index.html                       # 페이지 마크업 (B안 · 2열 핫딜 앱 스타일)
├── mealmaster-app.html              # 식단선생 월간 식단표 앱 HTML 보존본 (2026-12-31 업로드분)
├── style.css                        # 코랄·오렌지 커머스 UI 스타일
├── app.js                           # deals.json · gmarket_deals.json · toss_deals.json · seasonal_deals.json 로드 · 필터/정렬/검색 · 모달 · 탭바
├── manifest.json                    # PWA 매니페스트
├── sw.js                            # 서비스 워커 (오프라인 셸 + deals.json·gmarket_deals.json·toss_deals.json·seasonal_deals.json 최신 우선)
├── icons/                           # PWA 아이콘 (192·512·maskable·apple-touch)
├── data/deals.json                  # 쿠팡 핫딜 데이터 (mode: sample → live, 30분 자동 갱신)
├── data/gmarket_deals.json          # G마켓 수동 엄선 특가 (v34 · v40부터 isLowest30d 자동 추적)
├── data/toss_deals.json             # 토스쇼핑 쉐어링크 특가 + 지면 링크 (v36 · 쿠팡 자동 갱신과 분리)
├── data/seasonal_deals.json         # 🍊 1월 제철음식 20개 · G마켓 10 + 쿠팡 5 + 토스 5 (v57 · month/seasonLabel/badge/updatedAt · 매월 교체)
├── data/price_history.json          # 상품별 30일 가격 추적 기록 (하루 1개 최저가 포인트)
├── data/config.json                 # 알림 채널·추천상품 링크 설정 (텔레그램·뮤즈)
├── data/sent_telegram.json          # 텔레그램 알림 발송 기록 (TELEGRAM_* 설정 시 자동 생성)
├── scripts/fetch_coupang_deals.py   # 쿠팡파트너스 OpenAPI 수집 스크립트 (표준 라이브러리만)
├── tests/test_fetch_coupang_deals.py # fetch 스크립트 단위 테스트 (mock 응답)
├── tests/test_gmarket_integration.py # G마켓 연동(v34) 테스트 (데이터 스키마·분리·sw/앱 확인)
├── tests/test_gmarket_telegram.py   # G마켓 딜 텔레그램 자동 발송 테스트 (mock)
├── tests/test_toss_integration.py   # 토스쇼핑 연동(v36) 테스트 (데이터 스키마·분리·sw/앱 확인)
├── tests/test_toss_telegram.py      # 토스쇼핑 딜 텔레그램 자동 발송 테스트 (mock)
├── tests/test_seasonal_deals.py     # 제철음식 섹션(v57 · 3사 20개) 데이터·프론트엔드 연결 테스트
├── .github/workflows/update-deals.yml  # 30분마다 자동 갱신 워크플로
└── .nojekyll                        # GitHub Pages Jekyll 처리 비활성화
```

## 동작 방식

1. `.github/workflows/update-deals.yml` 이 **30분마다** (`*/30 * * * *`)와 수동 실행(`workflow_dispatch`)으로 돌아갑니다.
2. `scripts/fetch_coupang_deals.py` 가 쿠팡파트너스 OpenAPI를 HMAC-SHA256 서명으로 호출합니다.
   - **골드박스** (`GET /v2/providers/affiliate_open_api/apis/openapi/v1/products/goldbox`) — 1차 수집, 항상 우선 포함
   - **키워드 검색** (`GET /v2/providers/affiliate_open_api/apis/openapi/v1/products/search?keyword=…&limit=10&subId=…`) — 기본 키워드 8개(닭가슴살·밀키트·간식·라면·생수·에어프라이어·텀블러·가습기)를 0.5초 간격으로 호출. 실패한 키워드(429·5xx·타임아웃 등)는 로그만 남기고 건너뛰며, 골드박스 결과는 유지됩니다. **키워드 검색은 직전 `deals.json` 의 `searchUpdatedAt`(UTC ISO) 기준 50분 이상 지났을 때만 호출**하고(없거나 `FORCE_SEARCH=1` 이면 실행), 그 사이 실행(30분 크론)에서는 호출을 건너뛰고 직전 `source == "search"` 딜을 그대로 재사용합니다. 그래서 골드박스는 매 실행(30분), 키워드 검색은 1시간에 최대 1회(키워드 8개 → 최대 8회)만 호출됩니다.
3. **5,000원 이상** 상품만 골라 `식품` / `주방가전` / `생활가전` / `기타` 로 분류합니다. `productId` 중복은 골드박스 우선으로 제거하고, 골드박스를 먼저 담은 뒤 남은 슬롯을 키워드별로 골고루(round-robin, 로켓배송 우선) 채워 **최대 60개**까지 구성합니다. API가 돌려준 **본인 제휴 링크(`productUrl`)** 그대로 `data/deals.json` 에 기록합니다 (`mode: "live"`, `updated_at` KST ISO). 정가·할인율은 API가 실제로 줄 때만 쓰고 지어내지 않습니다.
4. `scripts/fetch_coupang_deals.py` 는 실행할 때마다 `data/price_history.json` 에 상품별 오늘 관측가를 **하루 1개 최저가 포인트**로 기록하고(최근 30일만 보관, 60일 넘게 안 보인 상품 항목은 자동 삭제), 그 실제 기록만으로 딜의 `prevPrice` · `priceDropPct` · `isLowest30d` 를 계산해 넣습니다. 자세한 기준은 아래 **30일 가격 추적·하락 배지**를 보세요.
5. `data/deals.json` 또는 `data/price_history.json` 이 바뀌면 워크플로가 `git add data/deals.json data/price_history.json` 으로 두 파일을 함께 `github-actions[bot]` 이름으로 자동 커밋·push → GitHub Pages에 바로 반영됩니다. (G마켓 `isLowest30d` 추적 결과는 `data/gmarket_deals.json` 에도 기록되지만, 워크플로 권한 제한으로 현재 자동 커밋 대상에는 포함되지 않습니다.)
6. **API 키가 아직 없으면** 스크립트가 `API keys not configured; keeping existing deals.json` 을 출력하고 **exit 0** 으로 끝납니다. 기존 `deals.json`(샘플)이 그대로 유지됩니다.

### 조정 가능한 환경변수

| 이름 | 기본값 | 설명 |
| --- | --- | --- |
| `DEAL_MIN_PRICE` | `5000` | 이 가격 미만 상품 제외 |
| `DEAL_MAX_DEALS` | `60` | 저장할 최대 상품 수 |
| `DEAL_KEYWORDS` | 닭가슴살,밀키트,간식,라면,생수,에어프라이어,텀블러,가습기 | 키워드 검색어 (쉼표 구분) |
| `SUB_ID` | `mealmaster_hotdeal` | 쿠팡파트너스 추적용 subId |
| `FORCE_SEARCH` | (없음) | `1` 이면 직전 실행 시각과 무관하게 키워드 검색을 강제 실행 |
| `TELEGRAM_BOT_TOKEN` | (없음) | 텔레그램 봇 토큰. `TELEGRAM_CHAT_ID` 와 둘 다 있을 때만 자동 발송 |
| `TELEGRAM_CHAT_ID` | (없음) | 텔레그램 채널/채팅 ID (`-100...`). 비어 있으면 발송하지 않음 |

워크플로 `.github/workflows/update-deals.yml` 의 옛 `MIN_PRICE`/`MAX_DEALS` env는 더 이상 사용하지 않습니다(스크립트가 무시하고 로그만 남김). 값을 바꾸려면 같은 `env:` 블록에 `DEAL_MIN_PRICE` · `DEAL_MAX_DEALS` · `DEAL_KEYWORDS` 를 추가하세요.

## 30일 가격 추적·하락 배지 (`data/price_history.json`)

지어낸 원가·할인율 없이 **실제로 관측한 가격 기록**에서만 하락률과 30일 최저가를 계산합니다.

```json
{
  "version": 1,
  "updated_at": "2026-12-31T11:59:27+00:00",
  "window_days": 30,
  "count": 60,
  "_meta": {"morningDigestDate": "2026-12-31"},
  "products": {
    "8515149154": {"lastPrice":8900,"lastSeen":"2026-12-31T11:59:27+00:00","points":[["2026-12-31",8900]]}
  }
}
```

- `_meta.morningDigestDate` — 아침 `오늘의 특가 TOP 5` 묶음을 보낸 KST 날짜(`YYYY-MM-DD`). 같은 날짜면 다시 보내지 않습니다.
- 상품 ID별로 `lastPrice`(직전 관측가) · `lastSeen`(ISO-8601 UTC) · `points`(`[[YYYY-MM-DD, price], ...]`, 그날 최저가 1개)를 보관합니다. 쿠팡 상품은 원래 ID 그대로, G마켓 상품은 `gmarket:<id>` 네임스페이스 키로 같은 기준에 따라 추적하며 결과(`isLowest30d` 등)를 `data/gmarket_deals.json` 에 반영합니다.
- 오늘 기준 **30일을 넘긴 포인트는 자동 정리**하고, **60일 넘게 관측되지 않은 상품 항목은 삭제**합니다(상품 1개 = 한 줄 JSON 으로 압축해 파일을 작게 유지).
- 관측일이 2일 이상이거나 직전 `lastPrice` 와 현재가가 다를 때, `ref_price`(30일 최고가, 직전 `lastPrice` 포함)가 현재가보다 높으면 `drop_pct = round((ref_price - price) / ref_price * 100)` 를 계산합니다. **`drop_pct >= 3` 또는 차액 `>= 1,000원`** 일 때만 `prevPrice = ref_price` · `priceDropPct = drop_pct` 를 딜에 기록합니다.
- 30일 내 관측 중 `max_price > price` 이고 `price <= min_price` 이면 `isLowest30d: true` (30일 최저가)입니다.
- 첫 실행에는 `data/deals.json` 의 현재 딜 가격으로 시드한 `data/price_history.json` 이 이미 커밋되어 있고, 다음 실행부터 이 기록과 비교합니다.
- **웹(`app.js`)**: 딜 카드·히어로 줄에 `📉 30일 최저가` 미니 배지, `priceDropPct` 가 있으면 `-N%` 배지 + `prevPrice` 취소선 원가를 표시합니다. 기록이 없는 딜은 기존과 똑같이 표시됩니다(가짜 할인 없음).
- **텔레그램 캡션**: `isLowest30d` 면 첫 줄에 `📉 <b>30일 최저가!</b>`(할인율이 있으면 `(-N%)`), 아니면 `priceDropPct` 가 있을 때 `📉 <b>이전가 대비 -N% 하락!</b>`, 가격 줄에 `prevPrice` 취소선`<s>원가</s>`이 붙습니다.

## 진입 직링크·전환 기능 (v40~v41)

- **빠른 필터 칩**: `📉 30일 최저가` · `🚚 무료배송` · `🔥 온라인 최저가` · `❤️ 찜 (N)` — 여러 개를 켜면 AND 조합, `✕ 필터 해제`로 한 번에 해제합니다. 기존 몰/카테고리/검색어 필터와 함께 동작합니다.
- **카드 공유 · 찜**: 각 카드의 `공유` 버튼은 Web Share API를 우선 사용하고, 미지원/데스크톱에서는 제휴 직링크를 복사한 뒤 `링크를 복사했어요!` 토스트를 띄웁니다. `♡` 찜은 `localStorage`의 `mealmaster_hotdeal_favs_v1`과 기존 `mealmaster_hotdeal_likes`에 병행 저장됩니다.
- **KST 자정 마감 카운트다운**: 골드박스처럼 자정 마감인 딜이 있는 히어로/섹션/검색 결과 상단에 `⏰ 오늘 특가 마감까지 HH:MM:SS 남음` 칩을 1초마다 갱신해 표시합니다(항상 `Asia/Seoul` 기준).
- **단위 단가**: 상품명과 가격으로 정확히 계산되는 경우에만 `100g당`/`100ml당`/`1개당` 등을 카드 단가 줄에 표시하고, `외 N종 택1`·`1+1`·범위 중량 같은 모호한 상품명은 표시하지 않습니다.
- **URL 직링크**: `?q=두유제조기`(검색), `?mall=coupang|gmarket|toss`, `?filter=lowest30d|free|online|fav`, `?src=tg|shorts|blog|insta`(또는 `utm_source`)를 지원합니다. 유입 출처는 `sessionStorage`에만 기록하며 외부 추적 스크립트는 넣지 않습니다.
## G마켓 수동 엄선 특가 (`data/gmarket_deals.json`, v34)

쿠팡 30분 자동 갱신(`data/deals.json` · `scripts/fetch_coupang_deals.py`)과 **분리된** 파일입니다. v40부터 수집 스크립트가 이 파일의 각 딜을 `price_history.json` 에 `gmarket:<id>` 키로 추적해 `isLowest30d`·`prevPrice`·`priceDropPct` 필드만 갱신하며, 상품 항목·나머지 필드는 보존합니다. 식단선생이 직접 고른 G마켓 특가를 이 파일의 `deals` 배열에 추가하면 페이지에 쿠팡 딜과 함께 바로 섞여 보입니다.

```json
{
  "updatedAt": "2027-01-01T09:30:00+09:00",
  "deals": [
    {
      "id": "gm-pepsi-zero-lime-210x30-355x24",
      "mall": "gmarket",
      "title": "펩시 제로라임 210mlx30캔 + 355ml 24캔",
      "price": 20900,
      "originalPrice": 33000,
      "discountRate": 37,
      "imageUrl": "https://.../image.jpg",
      "affiliateUrl": "https://link.gmarket.co.kr/...",
      "category": "생수·음료",
      "badge": "쿠폰가",
      "isStarDelivery": true,
      "isFreeShipping": true,
      "onlineLowest": true,
      "flashSale": false,
      "expiresAt": "2027-01-01T23:59:59+09:00",
      "unitPriceText": "1캔당 498원",
      "rating": 4.8,
      "reviewCount": 1234,
      "createdAt": "2027-01-01T09:00:00+09:00"
    }
  ]
}
```

| 필드 | 필수 | 설명 |
| --- | --- | --- |
| `id` | ✔ | 고유 ID (찜하기·중복 제거 키) |
| `mall` | ✔ | `"gmarket"` (파일 경로상 `gmarket_deals.json` 항목은 자동으로 gmarket 처리) |
| `title` | ✔ | 상품명 |
| `price` | ✔ | 특가(원) |
| `originalPrice` | – | 정가(원). `price` 보다 크면 취소선·할인율 표시 |
| `discountRate` | – | 할인율(%). 없으면 `originalPrice` 로부터 계산 |
| `imageUrl` | – | 상품 이미지 URL |
| `affiliateUrl` | ✔ | G마켓 제휴 링크 (새 탭으로 열림) |
| `category` | ✔ | 기존 8개 품목 카테고리 중 하나: `육류·닭` `수산물` `밀키트·간편식` `라면·간식` `생수·음료` `주방가전` `생활가전` `생활잡화` (그 밖의 값은 `기타` 로 처리) |
| `badge` | – | 가격 옆 미니 알약 문구 (예: `"쿠폰가"`) |
| `isStarDelivery` | – | `true` 면 `스타배송` 알약 표시 |
| `isFreeShipping` | – | 무료배송 여부(불리언, 저장용) |
| `onlineLowest` | – | `true` 면 빨간 `온라인 최저가` 배지 + 홈 맨 위 `G마켓 초특가` 섹션·히어로 우선 |
| `flashSale` | – | `true` 면 파란 `플래시세일` 배지 + 홈 맨 위 `G마켓 초특가` 섹션·히어로 우선 |
| `expiresAt` | – | 마감 시각 ISO 8601 (`+09:00`) 또는 `null`. 남은 시간 배지(`곧 마감` / `N분 남음` / `N시간 남음` / `N일 남음`) 표시, 지난 딜은 목록·개수·히어로·카테고리 모달에서 자동 숨김(30초마다 재검사) |
| `unitPriceText` | – | 수동 단가 문구 (예: `"1캔당 498원"`). 있으면 자동 단가 계산보다 우선 |
| `rating` | – | 평점 (선택) |
| `reviewCount` | – | 리뷰 수 (선택) |
| `createdAt` | – | 등록 시각 ISO 8601 (선택) |

- 파일 루트는 `{ "updatedAt": "<ISO 8601>", "deals": [...] }` 형식이며, 빈 상태는 위 초기 파일처럼 `"deals": []` 입니다.
- **G마켓 칩**: 상단 1줄 필터 칩 (`전체` 바로 뒤)과 하단 `카테고리` 모달의 `특가 · 배송` 그룹에 `G마켓` 항목이 동기화되며, 만료 전 G마켓 딜이 0개면 자동으로 숨겨집니다.
- **카드/히어로 배지**: 초록 `G마켓` 배지 · `온라인 최저가`(빨강) · `플래시세일`(파랑) · 마감까지 남은 시간(카드 배지 `⏰ 2시간 남음`, 히어로는 CTA 알약 `⏰ 2시간 남음 →`). G마켓 카드에는 쿠팡의 `와우가?`/`쿠폰가?` 대신 `badge`(예: `쿠폰가`) · `스타배송` 알약이 표시됩니다.
- **단가**: `unitPriceText` 가 있으면 그 문구를, 없으면 `computeUnitPrice` 가 제목의 `210mlx30캔 + 355ml 24캔` 같은 혼합 구성을 용량 합산해 `100ml당`/`100g당`으로 계산합니다.
- **서비스 워커**: `sw.js` 캐시 `mealmaster-hotdeal-v36` 부터 `data/gmarket_deals.json` · `data/toss_deals.json` 도 `deals.json` 처럼 네트워크 우선(실패 시 캐시 대체)으로 읽습니다. (v37: 토스 지면 배너 리뉴얼로 셸 캐시 갱신)
- **분리·추적 보장**: `scripts/fetch_coupang_deals.py` 는 v40부터 G마켓 딜도 `data/price_history.json` 에 `gmarket:<id>` 키로 하루 1개 최저가 포인트를 기록하고, 그 결과(`isLowest30d` · `prevPrice` · `priceDropPct`)만 `data/gmarket_deals.json` 각 항목에 반영합니다. 상품 항목·다른 필드는 그대로 보존하며, 토스 파일(`toss_deals.json`)은 읽기만 합니다.

## 토스쇼핑 쉐어링크 특가 (`data/toss_deals.json`, v36)

토스쇼핑 쉐어링크에서 **직접 발급받은 정식 단축 링크**(`https://toss.shopping/_m/...`)만 담는, 쿠팡·G마켓과 완전히 분리된 파일입니다. 파일 루트는 `{ "updatedAt": "<ISO 8601>", "landingLinks": [...], "deals": [...], "bestDeals": [...] }` 입니다. (`deals` = 매일 자정 바뀌는 하루특가 20개, `bestDeals` = v55에서 추가한 마감 없는 🏆 토스 BEST 인기템 10개)

```json
{
  "updatedAt": "2027-01-01T11:17:05+09:00",
  "landingLinks": [
    {
      "id": "flash",
      "title": "선착순특가",
      "subtitle": "매일 00시, 한정 수량 특가",
      "url": "https://toss.shopping/_m/Bivfn8vb",
      "badge": "선착순"
    }
  ],
  "deals": [
    {
      "id": "toss-NoZnX0q1",
      "mall": "toss",
      "title": "농심 신라면, 120g, 20개",
      "price": null,
      "imageUrl": "https://resources-fe.toss.im/image-optimize/...",
      "affiliateUrl": "https://toss.shopping/_m/NoZnX0q1",
      "category": "라면·간식",
      "rating": 4.8,
      "reviewCount": 20272,
      "flashSale": true,
      "lowest30d": true,
      "isNextDay": false,
      "expiresAt": "2027-01-01T23:59:59+09:00",
      "createdAt": "2027-01-01T11:17:05+09:00",
      "updatedAt": "2027-01-01T11:17:05+09:00"
    }
  ]
}
```

| 필드 | 필수 | 설명 |
| --- | --- | --- |
| `landingLinks[].url` | ✔ | 토스쇼핑 쉐어링크에서 발급한 지면 링크 (`https://toss.shopping/_m/...`) |
| `landingLinks[].title` / `subtitle` / `badge` | ✔/–/– | 홈 상단 `토스쇼핑 특가지면 바로가기` 버튼 바 문구 |
| `deals[].id` | ✔ | 고유 ID (찜하기·중복 제거·텔레그램 발송 기록 키) |
| `deals[].mall` | ✔ | `"toss"` |
| `deals[].title` | ✔ | 상품명 |
| `deals[].price` | ✔ | 특가(원) 또는 **`null`**. 웹에 가격이 없으면(앱에서 가격 보기) 절대 지어내지 않고 `null` 로 두며, 화면에는 `앱에서 특가 확인 →` 버튼이 나옵니다 |
| `deals[].imageUrl` | – | 토스가 제공하는 원본 이미지 URL 그대로 (크롭·합성·가공 금지) |
| `deals[].affiliateUrl` | ✔ | 토스쇼핑 쉐어링크 정식 발급 링크 (`https://toss.shopping/_m/...`) |
| `deals[].category` | ✔ | 기존 8개 품목 카테고리 중 하나 (`육류·닭` `수산물` `밀키트·간편식` `라면·간식` `생수·음료` `주방가전` `생활가전` `생활잡화`). v55부터 `신선식품`(두부·콩나물·계란·버섯 등) 추가 |
| `deals[].rating` / `reviewCount` | – | 평점 · 상품평 수 (카드에 `★ 4.8 (20,272)` 로 표시) |
| `deals[].flashSale` | – | `선착순특가` 배지 |
| `deals[].lowest30d` | – | `지금 30일 내 최저가예요` → `📉 30일 최저가` 배지 |
| `deals[].isNextDay` | – | `내일도착` 배지 |
| `deals[].expiresAt` | – | 하루특가 마감 시각 ISO 8601 (`+09:00`) 또는 `null`. 남은 시간 배지(`⏰ N시간 남음`) 표시, `expiresAt <= now` 인 딜은 목록·칩·모달에서 자동 숨김(30초마다 재검사) |

- **토스 칩**: 상단 1줄 필터 칩 (`G마켓` 바로 뒤, 파란 `토스 N`)과 하단 `카테고리` 모달의 `특가 · 배송` 그룹에 `토스 N개` 로 동기화되며, 만료 전 토스 딜이 0개면 자동으로 숨겨집니다.
- **카드**: 파란 `토스` 배지 · `선착순특가` · `⏰ 남은 시간` · `내일도착` · `📉 30일 최저가` 배지, 평점·상품평 수, 가격이 `null` 이면 `앱에서 특가 확인 →` 버튼. 이미지는 원본 그대로 노출하며 크롭·가공하지 않습니다.
- **섹션**: 홈에 `토스 선착순특가` 섹션이 추가되고, 검색창 바로 위에 `토스쇼핑 특가지면 바로가기` 슬림 1줄 가로 스크롤 버튼 바(`선착순특가` · `최저가보상` · `오아시스` · `뷰티` · `쇼핑홈`)가 붙습니다(v37 · 히어로 행과 같은 높이 52/62/48px · 항목별 포인트 컬러 · 오른쪽 스크롤 힌트).
- **분리 보장**: `scripts/fetch_coupang_deals.py` 와 `.github/workflows/update-deals.yml` 은 `toss_deals.json` 을 쓰거나 `git add` 하지 않습니다(텔레그램 발송을 위해 읽기만 함).
- **🏆 토스 BEST 인기템 (v55, `bestDeals`)**: 토스쇼핑 BEST 상위 인기템 10개를 `deals` 20개와 별도 섹션(`🏆 토스 BEST 인기템`, `토스 선착순특가` 바로 아래)으로 노출합니다. 각 항목은 `isBest: true` · `flashSale: false` · `expiresAt: null`(마감 없이 상시) · `price: null` 이고, 카드에는 금색 `BEST` 배지가 붙습니다. `토스` 칩 · 검색 · 찜 · 공유 · 최근 본 상품에는 하루특가와 함께 잡히며, `토스 선착순특가` 섹션에는 `isBest` 가 아닌 하루특가 20개만 들어갑니다. 매일 00:15 자동 갱신(`deals`)은 `bestDeals`·`landingLinks` 를 건드리지 않습니다.

## 🍊 제철음식 섹션 (`data/seasonal_deals.json`, v57)

매월 제철을 맞은 신선 식재료 **20개(G마켓 10 + 쿠팡 5 + 토스 5)** 를 `data/seasonal_deals.json` 하나로 관리하는 별도 섹션입니다. `data/deals.json` · `data/gmarket_deals.json` · `data/toss_deals.json` 은 건드리지 않습니다.

- **파일 루트**: `{ "month": 1, "seasonLabel": "1월 겨울 제철", "title": "🍊 1월 제철음식", "badge": "식단선생", "subtitle": "…", "updatedAt": "<KST ISO 8601>", "deals": [ … 20개 ] }`
- **딜 필드**: `id` · `mall`(`gmarket` / `coupang` / `toss`) · `title` · `price` · `imageUrl` · `affiliateUrl` · `category: "신선식품"` · `seasonal: true` · `seasonTag` · `source` + 몰별 필드.
  - G마켓 10개: `originalPrice` · `discountRate` · `isFreeShipping` · `unitPriceText` · `rating` · `reviewCount` · `affiliateUrl` = `https://link.gmarket.co.kr/gate/curator/...`
  - 쿠팡 5개: `cp-<productId>` · `originalPrice` · `discountRate` · `isFreeShipping` · `rocket` · `affiliateUrl` = `https://link.coupang.com/a/...`(쿠팡파트너스 Open API deeplink)
  - 토스 5개: `toss-<shortCode>` · `price: null`(웹에 가격 없음 · `앱에서 특가 확인 →`) · `rating` · `reviewCount` · `expiresAt: null` · `affiliateUrl` = `https://toss.shopping/_m/...`(토스쇼핑 쉐어링크 Open API)
- **화면**: 홈 섹션 맨 위에 `🍊 1월 제철음식` + 주황 그라디언트 `식단선생` 뱃지 + 부제가 표시되고, 카드에는 몰 뱃지(`G마켓` 초록 / `쿠팡` 흰색 / `토스` 파랑)와 `제철` 배지가 붙습니다. 검색 · `신선식품` 칩 · `G마켓`/`토스` 몰 필터 · 찜 · 공유 · 최근 본 상품과 호환됩니다.
- **매월 교체**: `month` · `seasonLabel` · `title` · `subtitle` · `updatedAt` · `deals` 만 새 달 제철 품목으로 바꾸면 됩니다. `sw.js` 는 `seasonal_deals.json` 을 네트워크 우선으로 읽습니다(v57).

## 알림 채널·링크 설정 (`data/config.json`)

```json
{
  "kakaoOpenChatUrl": "",
  "telegramChannelUrl": "",
  "youtubeUrl": "",
  "museUrl": ""
}
```

- 상단 **알림받기** 버튼 모달에는 **`텔레그램 채널`** 버튼 하나만 나옵니다. (카카오톡 오픈채팅 항목은 제거되어 앱에서 읽지 않으며, `kakaoOpenChatUrl` 은 빈 값으로만 남겨 둡니다.)
- `telegramChannelUrl` 에 `https://t.me/...` 주소를 넣으면 **`텔레그램 채널 열기`** 버튼이 바로 열리고, 비어 있으면 **`텔레그램 자동 알림 준비 중`** 안내가 표시됩니다.
- `youtubeUrl` 에 유튜브 채널 주소를 넣으면 상단 **식단선생 핫딜** 제목 옆의 빨간 **`유튜브`** 버튼이 새 탭으로 열리고, 비어 있으면 버튼이 숨겨집니다. (히어로 배너 아래에는 별도 중간 배너를 두지 않습니다.)
- 하단 탭바는 `홈` · `카테고리` · `인플루언서 초특가딜`(`influencerUrl`) · `추천상품`(`museUrl`) 4개이며, `인플루언서 초특가딜` 탭은 새 탭으로 인플루언서 스토어를 바로 엽니다. (v27: 라벨이 길어져 이 탭 라벨만 폰트를 살짝 줄여 390px·360px에서도 다른 탭과 겹치지 않게 했습니다.)
- `museUrl` 에 뮤즈 `구매링크 모음집` 주소를 넣으면 하단 **추천상품** 탭을 누를 때 모달 없이 **새 탭에서 모음집이 바로** 열립니다. (`museUrl` 이 비어 있을 때만 안내 모달)

## 텔레그램 자동 알림 설정 (선택 · env 2줄)

`scripts/fetch_coupang_deals.py` 는 `TELEGRAM_BOT_TOKEN` · `TELEGRAM_CHAT_ID` 가 **둘 다 있을 때만** 새 핫딜을 텔레그램으로 자동 발송합니다. 비어 있으면 아무것도 하지 않고 기존처럼 정상 종료합니다.

1. 텔레그램에서 **@BotFather** → `/newbot` 으로 봇을 만들고 **토큰**을 받습니다.
2. 알림받을 **채널**을 만들고 봇을 **관리자**로 추가한 뒤 **채팅 ID**(`-100...`)를 확인합니다.
3. GitHub 저장소 → **Settings → Secrets and variables → Actions → New repository secret**
   - `TELEGRAM_BOT_TOKEN` : 봇 토큰
   - `TELEGRAM_CHAT_ID` : 채널/채팅 ID
4. `.github/workflows/update-deals.yml` 의 `Fetch Coupang goldbox deals` 스텝 `env:` 블록에 다음 2줄을 추가합니다.

   ```yaml
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
   ```

동작 규칙:

- **새로 등장한 딜만**: 직전 `data/deals.json` 에 없던 ID 이면서 `data/sent_telegram.json` 에 기록되지 않은 딜만 후보로 삼습니다.
- **한 번에 최대 5개**: 후보 중 **골드박스 → 로켓배송 → 높은 가격** 순으로 최대 5개만 발송합니다(도배 방지).
- **메시지 형식**: HTML 캡션에 (30일 최저가·하락 시 첫 줄에 하락 배지) 제목·가격·쿠팡 링크, 맨 아래에 `🕒 HH:MM KST 확인` + `💡 와우할인과 쿠폰은 별도로 적용되어 파격적인 가격이 적용될 수 있으니 꼭 확인해 보세요!` + `※ 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.`(공정위·쿠팡파트너스 공식 권장 대가성 문구, `TELEGRAM_CAPTION_DISCLOSURE`) 세 줄, `쿠팡에서 보기` 버튼(inline keyboard). 이미지가 있으면 `sendPhoto`, 실패하거나 이미지가 없으면 `sendMessage` 로 대체합니다.
- **야간 무음(v26)**: KST **22:00 ~ 07:59** 사이에는 모든 텔레그램 payload 에 `disable_notification: true` 가 자동으로 붙어 알림 소리 없이 조용히 전송됩니다(`08:00 ~ 21:59` 는 `false` — 소리 켜기).
- **아침 8시 `오늘의 특가 TOP 5` 묶음(v26)**: KST **08:00 ~ 10:59** 사이 아직 오늘 묶음이 안 나갔으면, 골드박스 딜 상위 5개(① 30일 최저가 ② 할인율·하락률 ③ 높은 가격 순)를 HTML 텍스트 1건(`sendMessage`, `disable_web_page_preview: true`)으로 묶어 보냅니다. 제목은 `☀️ [식단선생] 오늘의 특가 TOP 5`, 각 줄은 `1. 상품명 — <b>가격원</b> (링크)`, 하단은 `💡 와우할인과 쿠폰은 별도로 적용되어 파격적인 가격이 적용될 수 있으니 꼭 확인해 보세요!` + `🕒 HH:MM KST 기준` + `※ 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.`(`TELEGRAM_DIGEST_FOOTER`) 입니다. 발송에 성공하면 `data/price_history.json` 의 `_meta.morningDigestDate` 에 오늘 KST 날짜(`YYYY-MM-DD`)를 기록해 **하루 1번만** 나가고, 실패하면 기록하지 않아 다음 실행(30분 뒤)에서 다시 시도합니다.
- **G마켓 딜 텔레그램 대가성 문구(v34)**: 향후 G마켓 수동 엄선 특가를 텔레그램으로 보낼 때는 `telegram_disclosure_for(deal)` 헬퍼(또는 `GMARKET_CURATOR_DISCLOSURE` 상수)를 써서 `※ 이 게시물은 G마켓 큐레이터 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.` 를 캡션 맨 아래에 반드시 붙입니다. 1024자 캡션 트림에서도 제목·본문만 줄고 이 대가성 문구는 잘리지 않습니다.
- **토스쇼핑 딜 텔레그램(v36)**: `data/toss_deals.json` 의 유효한 신규 딜을 `notify_toss_telegram()` 이 `@allmasterhotdeal` 로 자동 발송합니다. 발송 이력은 `data/price_history.json` `_meta.sentTossIds`(최근 500개 유지), 1회 최대 5건, 만료(`expiresAt <= now`) 딜 제외, 야간 무음(22:00~07:59), 평문 URL, `price` 가 `null` 이면 `앱에서 특가 확인` 으로 표기합니다. 대가성 문구는 토스 전용 `※ 이 게시물은 토스쇼핑 쉐어링크 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.`(`TOSS_SHARELINK_DISCLOSURE`) 하나만 붙고 쿠팡·G마켓 문구는 0건입니다. 이미지 `sendPhoto` 실패 시 `sendMessage` 로 폴백합니다.
- **실패해도 안전**: 텔레그램 오류는 로그만 남기고 무시하므로 `data/deals.json` 갱신은 절대 실패하지 않습니다.
- 참고: 워크플로 커밋 단계는 `data/deals.json` 만 커밋하므로 `data/sent_telegram.json` 은 CI 실행 사이에 유지되지 않습니다. 그래서 CI 중복 방지는 직전 `deals.json` 의 ID 비교가 기준이며, `sent_telegram.json` 은 로컬 실행에서 추가로 중복을 막습니다.
- 채널 공개 링크(`https://t.me/...`)가 생기면 `data/config.json` 의 `telegramChannelUrl` 에 넣어주세요.

## GitHub Secrets 등록 방법 (쿠팡파트너스 API 키)

1. [쿠팡파트너스 개발자센터](https://developers.coupangcorp.com) → **API 키 발급** (Access Key / Secret Key). 최종 승인된 파트너스 계정이 필요합니다.
2. GitHub 저장소 → **Settings → Secrets and variables → Actions → New repository secret**
   - `COUPANG_ACCESS_KEY` : 발급받은 Access Key
   - `COUPANG_SECRET_KEY` : 발급받은 Secret Key
3. **Actions** 탭 → `Update hot deals` → **Run workflow** 로 한 번 수동 실행해서 `data/deals.json` 이 `mode: "live"` 로 바뀌는지 확인합니다.

> 키는 저장소 파일 어디에도 직접 적지 않습니다. GitHub Secrets에만 보관하세요.

## GitHub Pages

- 설정: **Settings → Pages → Build and deployment → Source: Deploy from a branch → Branch: `main` / `/ (root)` → Save**
- 몇 분 뒤 https://mealmaster-hotdeal.allmasterkor.workers.dev/ 에서 확인할 수 있습니다.
- 페이지를 열면 `data/deals.json` 을 읽어 최신 핫딜을 그립니다. 상단 **알림받기** 버튼은 **텔레그램 채널** 버튼을 띄우고, 제목 옆 빨간 버튼은 유튜브 채널로 연결됩니다.
- 히어로(**오늘의 초특가**)는 **💎 10만원+ · 🔥 5만원+ · ⭐ 1만원+** 가격대별 3줄로, 줄마다 중복 없는 상품 1개(① 할인율 높은 순 → ② 골드박스 우선 → ③ 먼저 들어온 순)를 보여 줍니다. 해당 가격대 딜이 없으면 그 줄은 건너뛰고, 고른 구간이 2개가 안 되면 전체 남은 딜에서 1개를 보충합니다.
- 각 줄은 초슬림 컴팩트 행(모바일 390px 기준 줄 높이 52px·간격 6px, 3줄 전체 약 168px)으로, 왼쪽에 가격대 **아이콘 배지(💎/🔥/⭐, 글자 없음)** · 가운데 **상품명 1줄 말줄임 + 흰 알약 빨간 가격(할인 시 N% 칩·취소선 원가)** · 오른쪽 **42px 정사각 썸네일(모서리 8px)** 만 둡니다. 줄별 그라데이션(딥 오렌지-레드 / 코랄-오렌지 / 앰버-오렌지)은 그대로 유지합니다.
- **하단 `카테고리` 탭 모달(v28)**: 상단 2줄 칩과 **100% 같은 13개 항목**을 `특가 · 배송`(전체 🏷️ · ❤️ 찜함[1개 이상일 때] · 오늘의 특가 ⚡ · 로켓배송 🚀 · 인기 핫딜 🔥 · 로켓프레시 🥬)과 `품목별`(육류·닭 🥩 · 수산물 🐟 · 밀키트·간편식 🍲 · 라면·간식 🍜 · 생수·음료 💧 · 주방가전 🍳 · 생활가전 🔌 · 생활잡화 🧺, 0개면 자동 숨김) 두 그룹으로 보여 주며 각 항목에 실제 개수를 붙입니다. 항목(`data-cat-pick`)을 누르면 해당 카테고리 필터를 적용하고 모달을 닫은 뒤 맨 위로 스크롤하며, 현재 선택된 항목에는 `.is-active` + `✓` 가 표시됩니다. 이 모달에는 `.modal.is-cat-modal` 이 붙어 `max-height: 88vh` 와 컴팩트 행(`padding 9px 12px`, `13.5px`, 줄 간격 2px)으로 390×844에서 13~14개 항목이 스크롤 없이 한 화면에 들어옵니다.
- 카테고리 칩(v27)은 **2줄 분리** 구조입니다. **1줄(필터 행)** 은 `전체 · ❤️ 찜함(1개 이상일 때만) · 오늘의 특가 · 로켓배송 · 인기 핫딜 · 로켓프레시`, **2줄(카테고리 행)** 은 `육류·닭 · 수산물 · 밀키트·간편식 · 라면·간식 · 생수·음료 · 주방가전 · 생활가전 · 생활잡화` 이며, 각 칩은 `app.js` `CATEGORIES` 의 `row`(`filter`/`category`)로 줄이 나뉩니다. `오늘의 특가`=`source goldbox` 또는 `badge 골드박스`, `인기 핫딜`=`source search`, `로켓프레시`=`fresh` 또는 제목의 `[로켓프레시]`, `생활잡화`=`category 기타`. 식품 세분화 5종(`육류·닭`·`수산물`·`밀키트·간편식`·`라면·간식`·`생수·음료`)은 `data/deals.json`을 바꾸지 않고 `app.js` 필터가 상품명 키워드로 실시간 분류하며(주방가전·주방용품과 라면 묶음 상품의 맛 이름은 제외), 결과가 0개인 칩은 자동으로 숨겨집니다(`전체` 제외, 선택 중인 칩은 유지). 두 줄은 각각 독립 가로 스크롤(`overflow-x: auto`, 스크롤바 숨김, 줄 간격 `6px`, 칩 높이 30px·폰트 12px 컴팩트)이고, 한 줄에 보이는 칩이 하나도 없으면(예: 검색 결과 0건일 때 카테고리 행) 그 줄 자체를 `hidden` 처리해 빈 줄을 남기지 않습니다.
- **`전체` 홈 화면 섹션(v24)은 상품 중복 0건 5섹션 큐레이션**입니다(`전체` 칩 + 검색어 없을 때만 표시). 위에서부터 ① **오늘의 특가** (`isGoldbox`, 최대 28개) ② **육류·수산물·밀키트** (`meat|seafood|meal`) ③ **라면·간식·음료** (`snack|drink`) ④ **주방·생활가전** (`kitchen|appliance`) ⑤ **생활잡화** (1~4번에 안 들어간 나머지 전부) 순서로 배정하며, 앞 섹션에 이미 나온 상품 ID는 `seen` 세트에 넣어 아래 섹션에서 제외합니다. 0개인 섹션은 자동 숨김, 각 섹션은 가로 스크롤 + `펼쳐보기` (v28부터 하단 `카테고리` 모달은 섹션 점프 대신 상단 칩과 같은 필터·품목 목록을 보여 줍니다).
- 딜 카드·히어로의 **`📉 30일 최저가`** 미니 배지와 **`-N%`** 배지·취소선 원가(v25)는 `data/price_history.json` 의 실제 30일 관측 기록이 있을 때만 표시됩니다. 기록이 없는 딜은 기존과 똑같이 할인 표시 없이 나옵니다.
- **단가 자동 계산(v26)**: 딜 카드 가격 줄 아래 회색 보조 텍스트로 **`1개당 ○○○원`** / **`100g당 ○○○원`** / **`100ml당 ○○○원`** 을 보여 줍니다. `24개·50개·12팩·20봉·18개입·40개입·6병·10캔` 처럼 개수가 2~500개면 `1개당`(이때 `10종`·`20종`의 `종`이 아니라 `40개입` 같은 실제 개수를 씁니다), 개수가 없거나 `1개`일 때만 `500g·1.5kg·2L` 같은 중량·용량으로 `100g당`/`100ml당`을 계산합니다. 가전·생활잡화(비식품 카테고리, `W`·`cm`·`mm`·`인치`·`GB`·가습기·밥솥·텀블러 등)는 계산하지 않고, `1세트`만 있거나 결과가 10원 미만·총액의 80% 이상이면 표시하지 않습니다.
- **찜하기·정렬(v26)**: 딜 카드 이미지 우하단의 하트(`♡/❤️`) 버튼으로 찜하기(`localStorage` 키 `mealmaster_hotdeal_likes`, 링크 이동 없음). 찜한 딜이 1개 이상이면 카테고리 칩 맨 앞(전체 다음)에 **`❤️ 찜함 N`** 필터 칩이 나타납니다. 목록 위 정렬 바에서 **`최신순 · 낮은가격순 · 할인율순`** 을 고를 수 있고, `전체` 홈에서도 `낮은가격순`/`할인율순`을 고르면 즉시 정렬 그리드로 바뀌며 `최신순`으로 돌리면 기존 중복 0건 5섹션 큐레이션으로 돌아갑니다(`할인율순` = `priceDropPct || discountRate || 0` 내림차순 → 30일 최저가 우선 → 낮은 가격순).
- **가격 확인 시각(v26)**: 정렬 바 오른쪽에 `data/deals.json` 의 `updated_at` 을 KST `HH:MM` 으로 바꾼 **`🕒 HH:MM 기준`** 이 표시되고, 하단 푸터에 쿠팡 파트너스 제휴 안내 문구가 있습니다.
- **와우가 클릭률 3종(v31)**: ① 딜 카드 가격 줄(`.deal-price-row`)의 가격 숫자 바로 뒤에 작은 `↓`(`.price-arrow`, 오렌지-레드) 와 미니 알약 **`와우가?`**(로켓배송, 오렌지 그라데이션) / **`쿠폰가?`**(일반 배송, 오렌지 테두리)를 표시합니다. 390px 카드 폭(152px)에서 `-N%` 칩·취소선 이전가·단가와 겹치지 않고 자연스럽게 줄바꿈됩니다. ② 히어로 각 줄 가격 알약 바로 옆에 흰 테두리 미니 CTA **`확인 →`**(`.hero-cta`)를 붙이고, 가격 숫자 뒤에도 `↓` 를 넣습니다(줄 높이 52px·전체 168px 유지). ③ 상단 오렌지 강조 배너 문구는 **`🔥 표시 가격보다 더 싸질 수 있어요! 눌러서 와우·쿠폰 최종가 확인`** 이고, 텔레그램 단건 캡션·아침 TOP 5 하단에도 `💡 와우·쿠폰 추가 할인 확인해 보세요!` 1줄이 들어갑니다.

## 뮤즈 `구매링크 모음집` 연결 (추후)

라이브 URL이 확정됐으니, 뮤즈 `구매링크 모음집` 상단에 `🔥 실시간 핫딜` 버튼을 추가해 이 페이지로 연결하면 됩니다. (모음집 수정은 별도 확인 후 진행)

## 로컬 확인

```bash
python3 -m http.server 8000
# http://localhost:8000/ → index.html · data/deals.json 확인
python3 -m py_compile scripts/fetch_coupang_deals.py
python3 -m unittest discover -s tests -v   # mock 응답 단위 테스트
python3 scripts/fetch_coupang_deals.py   # 키 없이 실행 → 안전 종료(exit 0) 확인
```
