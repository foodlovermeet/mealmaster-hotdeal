/* 식단선생 핫딜 — 서비스 워커 (PWA 오프라인 셸 + deals.json·gmarket_deals.json·toss_deals.json·seasonal_deals.json·config.json 네트워크 우선) */
/* v39: 토스쇼핑 지면 배너에 상품 카드(.badge-mall.is-toss)와 같은 파란 '토스' 알약 배지 추가 */
/* v40: 상품 공유(링크 복사) · 찜(favs_v1) · 빠른 필터 칩 + G마켓 30일 최저가 배지 반영 */
/* v41: KST 자정 마감 카운트다운 · 단위 단가 자동 표기 · ?q=/?mall=/?filter=/?src= 직링크 */
/* v42: G마켓·토스 몰 카테고리 칩 브랜드 컬러 통일 (미니앱 동일 색감) */
/* v43: og:image 공유 미리보기 · 3사 통합 메타/안내 문구 · 인기 검색어 칩 · 맨 위로 버튼 · 최근 본 상품 · PWA 설치 배너 */
/* v44: 콤팩트 카드(인기템 112px · 일반 132px · 버튼 28px) · 상단 배너 문구 복구 · 설치 배너 신호 조건 개선 */
/* v45: 카드 세로 높이 확 축소(썸네일 84px/70px · '보러가기' 버튼 제거 · 내부 여백 압축) */
/* v46: style.css/app.js 캐시버스팅(?v=46) 추가 및 섹션 제목 줄바꿈 방지 */
/* v47: 카운트다운 초압축(펼쳐보기 잘림 방지) · 공유/하트 미니화 · 카드 하단 빈 여백 제거 */
/* v48: 카드 높이 통일(stretch) 원복 · 섹션 위아래 여백 축소(24→12px / 10→6px) */
/* v49: 카드 추가 슬림화(썸네일 70/60px · 제목 1줄) · beforeinstallprompt 즉시 버튼 노출 */
/* v50: .pop-price-toss 하단 중복 규칙 display: none 수정 */
/* v51: 우상단 .midnight-chip 시계 배지 숨김 */
/* v54: 카드 너비·높이 여유 확보(152/96 · 인기템 132/84) + 제목 2줄 복구 */
/* v55: 🏆 토스 BEST 인기템 10개 별도 섹션(bestDeals) · BEST 배지 · 신선식품 품목 칩 */
/* v56: 🍊 1월 제철음식 섹션(data/seasonal_deals.json) · 식단선생 뱃지 · 제철 배지 */
/* v57: 🍊 제철음식 3사 확장 (G마켓 10 + 쿠팡 5 + 토스 5 = 20개) */
var CACHE_NAME = 'mealmaster-hotdeal-v57';
var SHELL_ASSETS = [
  './',
  './index.html',
  './style.css?v=57',
  './app.js?v=57',
  './manifest.json',
  './assets/mealmaster-avatar.jpg',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/apple-touch-icon.png'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(function (cache) { return cache.addAll(SHELL_ASSETS); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys()
      .then(function (keys) {
        return Promise.all(keys.filter(function (key) { return key !== CACHE_NAME; })
          .map(function (key) { return caches.delete(key); }));
      })
      .then(function () { return self.clients.claim(); })
  );
});

self.addEventListener('fetch', function (event) {
  var request = event.request;
  if (request.method !== 'GET') return;

  var url;
  try { url = new URL(request.url); } catch (err) { return; }
  if (url.origin !== self.location.origin) return;

  /* 핫딜 데이터·설정(쿠팡 deals.json · G마켓 gmarket_deals.json · 토스 toss_deals.json · 제철 seasonal_deals.json · 텔레그램/뮤즈 링크)은 항상 최신 우선, 실패 시 캐시로 대체 */
  if (url.pathname.indexOf('/data/deals.json') !== -1 || url.pathname.indexOf('/data/gmarket_deals.json') !== -1 || url.pathname.indexOf('/data/toss_deals.json') !== -1 || url.pathname.indexOf('/data/seasonal_deals.json') !== -1 || url.pathname.indexOf('/data/config.json') !== -1) {
    event.respondWith(
      fetch(request, { cache: 'no-store' })
        .then(function (response) {
          if (response && response.ok) {
            var copy = response.clone();
            caches.open(CACHE_NAME).then(function (cache) { cache.put(request, copy); });
          }
          return response;
        })
        .catch(function () { return caches.match(request); })
    );
    return;
  }

  /* 정적 자산은 캐시 우선 + 백그라운드 갱신 */
  event.respondWith(
    caches.match(request).then(function (cached) {
      var network = fetch(request)
        .then(function (response) {
          if (response && response.ok) {
            var copy = response.clone();
            caches.open(CACHE_NAME).then(function (cache) { cache.put(request, copy); });
          }
          return response;
        })
        .catch(function () { return cached; });
      return cached || network;
    })
  );
});
