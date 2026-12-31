# 🔥 식단선생 핫딜 (`mealmaster-hotdeal`)

쿠팡파트너스 **골드박스 + 키워드 검색** 핫딜을 GitHub Actions로 자동 수집·갱신해서 GitHub Pages로 보여 주는 정적 핫딜 페이지입니다.

- 라이브 페이지: https://foodlovermeet.github.io/mealmaster-hotdeal/
- 저장소: https://github.com/foodlovermeet/mealmaster-hotdeal

> 이 페이지는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.

## 저장소 구조

```
.
├── index.html                       # 페이지 마크업 (B안 · 2열 핫딜 앱 스타일)
├── mealmaster-app.html              # 식단선생 월간 식단표 앱 HTML 보존본 (2026-12-31 업로드분)
├── style.css                        # 코랄·오렌지 커머스 UI 스타일
├── app.js                           # deals.json 로드 · 필터/정렬/검색 · 모달 · 탭바
├── manifest.json                    # PWA 매니페스트
├── sw.js                            # 서비스 워커 (오프라인 셸 + deals.json 최신 우선)
├── icons/                           # PWA 아이콘 (192·512·maskable·apple-touch)
├── data/deals.json                  # 핫딜 데이터 (mode: sample → live)
├── data/config.json                 # 알림 채널·추천상품 링크 설정 (카카오 오픈채팅·텔레그램·뮤즈)
├── scripts/fetch_coupang_deals.py   # 쿠팡파트너스 OpenAPI 수집 스크립트 (표준 라이브러리만)
├── tests/test_fetch_coupang_deals.py # fetch 스크립트 단위 테스트 (mock 응답)
├── .github/workflows/update-deals.yml  # 30분마다 자동 갱신 워크플로
└── .nojekyll                        # GitHub Pages Jekyll 처리 비활성화
```

## 동작 방식

1. `.github/workflows/update-deals.yml` 이 **30분마다** (`*/30 * * * *`)와 수동 실행(`workflow_dispatch`)으로 돌아갑니다.
2. `scripts/fetch_coupang_deals.py` 가 쿠팡파트너스 OpenAPI를 HMAC-SHA256 서명으로 호출합니다.
   - **골드박스** (`GET /v2/providers/affiliate_open_api/apis/openapi/v1/products/goldbox`) — 1차 수집, 항상 우선 포함
   - **키워드 검색** (`GET /v2/providers/affiliate_open_api/apis/openapi/v1/products/search?keyword=…&limit=10&subId=…`) — 기본 키워드 8개(닭가슴살·밀키트·간식·라면·생수·에어프라이어·텀블러·가습기)를 0.5초 간격으로 호출. 실패한 키워드(429·5xx·타임아웃 등)는 로그만 남기고 건너뛰며, 골드박스 결과는 유지됩니다.
3. **5,000원 이상** 상품만 골라 `식품` / `주방가전` / `생활가전` / `기타` 로 분류합니다. `productId` 중복은 골드박스 우선으로 제거하고, 골드박스를 먼저 담은 뒤 남은 슬롯을 키워드별로 골고루(round-robin, 로켓배송 우선) 채워 **최대 60개**까지 구성합니다. API가 돌려준 **본인 제휴 링크(`productUrl`)** 그대로 `data/deals.json` 에 기록합니다 (`mode: "live"`, `updated_at` KST ISO). 정가·할인율은 API가 실제로 줄 때만 쓰고 지어내지 않습니다.
4. `data/deals.json` 이 바뀌면 워크플로가 `github-actions[bot]` 이름으로 자동 커밋·push → GitHub Pages에 바로 반영됩니다.
5. **API 키가 아직 없으면** 스크립트가 `API keys not configured; keeping existing deals.json` 을 출력하고 **exit 0** 으로 끝납니다. 기존 `deals.json`(샘플)이 그대로 유지됩니다.

### 조정 가능한 환경변수

| 이름 | 기본값 | 설명 |
| --- | --- | --- |
| `DEAL_MIN_PRICE` | `5000` | 이 가격 미만 상품 제외 |
| `DEAL_MAX_DEALS` | `60` | 저장할 최대 상품 수 |
| `DEAL_KEYWORDS` | 닭가슴살,밀키트,간식,라면,생수,에어프라이어,텀블러,가습기 | 키워드 검색어 (쉼표 구분) |
| `SUB_ID` | `mealmaster_hotdeal` | 쿠팡파트너스 추적용 subId |

워크플로 `.github/workflows/update-deals.yml` 의 옛 `MIN_PRICE`/`MAX_DEALS` env는 더 이상 사용하지 않습니다(스크립트가 무시하고 로그만 남김). 값을 바꾸려면 같은 `env:` 블록에 `DEAL_MIN_PRICE` · `DEAL_MAX_DEALS` · `DEAL_KEYWORDS` 를 추가하세요.

## 알림 채널·링크 설정 (`data/config.json`)

```json
{
  "kakaoOpenChatUrl": "",
  "telegramChannelUrl": "",
  "museUrl": ""
}
```

- 상단 **알림받기** 버튼과 하단 **알림** 탭 모달에 `카카오톡 오픈채팅` · `텔레그램 채널` · `홈 화면에 추가(PWA)` 안내가 나옵니다.
- `kakaoOpenChatUrl` / `telegramChannelUrl` 에 `https://...` 주소를 넣으면 해당 버튼이 바로 열리고, 비어 있으면 **`채널 오픈 준비 중`** 비활성 배지로 표시됩니다.
- `museUrl` 에 뮤즈 `구매링크 모음집` 주소를 넣으면 하단 **추천상품** 탭을 누를 때 모달 없이 **새 탭에서 모음집이 바로** 열립니다. (`museUrl` 이 비어 있을 때만 안내 모달)

## GitHub Secrets 등록 방법 (쿠팡파트너스 API 키)

1. [쿠팡파트너스 개발자센터](https://developers.coupangcorp.com) → **API 키 발급** (Access Key / Secret Key). 최종 승인된 파트너스 계정이 필요합니다.
2. GitHub 저장소 → **Settings → Secrets and variables → Actions → New repository secret**
   - `COUPANG_ACCESS_KEY` : 발급받은 Access Key
   - `COUPANG_SECRET_KEY` : 발급받은 Secret Key
3. **Actions** 탭 → `Update hot deals` → **Run workflow** 로 한 번 수동 실행해서 `data/deals.json` 이 `mode: "live"` 로 바뀌는지 확인합니다.

> 키는 저장소 파일 어디에도 직접 적지 않습니다. GitHub Secrets에만 보관하세요.

## GitHub Pages

- 설정: **Settings → Pages → Build and deployment → Source: Deploy from a branch → Branch: `main` / `/ (root)` → Save**
- 몇 분 뒤 https://foodlovermeet.github.io/mealmaster-hotdeal/ 에서 확인할 수 있습니다.
- 페이지를 열면 `data/deals.json` 을 읽어 최신 핫딜을 그립니다. 상단 **알림받기** 버튼은 홈 화면에 추가(PWA) 안내와 추후 알림 채널 오픈 예정 안내를 띄웁니다.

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
