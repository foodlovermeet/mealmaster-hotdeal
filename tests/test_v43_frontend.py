#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v43 프런트엔드 테스트 — og:image 공유 미리보기 · 3사 통합 문구 · 인기 검색어 칩 ·
↑ 맨 위로 버튼 · 최근 본 상품 · PWA 설치 배너 · 🔥 지금 인기템."""

import json
import os
import struct
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_JS = os.path.join(REPO_ROOT, "app.js")
SW_JS = os.path.join(REPO_ROOT, "sw.js")
STYLE_CSS = os.path.join(REPO_ROOT, "style.css")
INDEX_HTML = os.path.join(REPO_ROOT, "index.html")
MANIFEST_JSON = os.path.join(REPO_ROOT, "manifest.json")
README_MD = os.path.join(REPO_ROOT, "README.md")
OG_IMAGE = os.path.join(REPO_ROOT, "assets", "og-image.png")

try:
    import quickjs
except ImportError:  # pragma: no cover
    quickjs = None


def read(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


HARNESS = r"""
(function () {
  var elsById = {};
  globalThis.__testEls = elsById;
  function makeEl(id) {
    return {
      id: id || '', style: {}, dataset: {}, hidden: false, value: '',
      textContent: '', innerHTML: '', className: '',
      classList: { add: function () {}, remove: function () {}, toggle: function () {}, contains: function () { return false; } },
      addEventListener: function () {}, removeEventListener: function () {},
      setAttribute: function () {}, getAttribute: function () { return null; }, removeAttribute: function () {},
      querySelector: function () { return makeEl(''); }, querySelectorAll: function () { return []; },
      focus: function () {}, select: function () {}, appendChild: function () {}, removeChild: function () {},
      closest: function () { return null; }
    };
  }
  Number.prototype.toLocaleString = function () {
    var n = Math.round(Number(this));
    return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  };
  var store = {};
  globalThis.localStorage = {
    getItem: function (k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; },
    setItem: function (k, v) { store[k] = String(v); },
    removeItem: function (k) { delete store[k]; }
  };
  globalThis.sessionStorage = {
    getItem: function () { return null; },
    setItem: function () {}, removeItem: function () {}
  };
  globalThis.document = {
    getElementById: function (id) { if (!elsById[id]) elsById[id] = makeEl(id); return elsById[id]; },
    querySelector: function (sel) { return makeEl(sel); },
    querySelectorAll: function () { return []; },
    addEventListener: function () {},
    createElement: function () { return makeEl(''); },
    body: makeEl('body'),
    execCommand: function () { return true; }
  };
  globalThis.window = globalThis;
  globalThis.navigator = {};
  globalThis.location = { search: '', href: 'https://example.test/mealmaster-hotdeal/', pathname: '/mealmaster-hotdeal/', hash: '' };
  globalThis.window.location = globalThis.location;
  globalThis.history = { replaceState: function () {} };
  globalThis.window.history = globalThis.history;
  globalThis.scrollTo = function () {};
  globalThis.addEventListener = function () {};
  globalThis.removeEventListener = function () {};
  globalThis.alert = function () {};
  globalThis.setInterval = function () { return 0; };
  globalThis.setTimeout = function () { return 0; };
  globalThis.clearTimeout = function () {};
  globalThis.fetch = function () { return new Promise(function () {}); };
})();
"""


def run_app():
    if quickjs is None:
        raise unittest.SkipTest("quickjs not installed")
    ctx = quickjs.Context()
    ctx.eval(HARNESS)
    ctx.eval(read(APP_JS))
    return ctx


class V43StaticContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = read(APP_JS)
        cls.css = read(STYLE_CSS)
        cls.html = read(INDEX_HTML)
        cls.sw = read(SW_JS)
        cls.manifest = json.loads(read(MANIFEST_JSON))
        cls.readme = read(README_MD)

    # ---- 버전 ----
    def test_service_worker_cache_v43(self):
        self.assertIn("var CACHE_NAME = 'mealmaster-hotdeal-v57';", self.sw)
        self.assertNotIn("mealmaster-hotdeal-v42", self.sw)

    def test_app_version_marker_v43(self):
        self.assertIn("version: 'v57'", self.app)
        self.assertNotIn("version: 'v42'", self.app)

    def test_app_and_sw_parse_with_esprima(self):
        try:
            import esprima
        except ImportError:
            self.skipTest("esprima not installed")
        esprima.parseScript(self.app)
        esprima.parseScript(self.sw)

    # ---- 1. og:image + 3사 메타/안내 문구 ----
    def test_og_image_png_1200x630(self):
        self.assertTrue(os.path.isfile(OG_IMAGE))
        with open(OG_IMAGE, "rb") as handle:
            head = handle.read(24)
        self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(head[12:16], b"IHDR")
        width, height = struct.unpack(">II", head[16:24])
        self.assertEqual((width, height), (1200, 630))
        self.assertGreater(os.path.getsize(OG_IMAGE), 10000)

    def test_index_meta_tags_three_mall_and_og_image(self):
        html = self.html
        title = "식단선생 핫딜 · 쿠팡·G마켓·토스 실시간 특가"
        self.assertIn("<title>%s</title>" % title, html)
        self.assertIn('<meta name="description" content="쿠팡 골드박스 핫딜', html)
        self.assertIn('<meta property="og:title" content="%s">' % title, html)
        self.assertIn('<meta property="og:description" content="', html)
        og_image = "https://mealmaster-hotdeal.allmasterkor.workers.dev/assets/og-image.png"
        self.assertIn('<meta property="og:image" content="%s">' % og_image, html)
        self.assertIn('<meta property="og:image:width" content="1200">', html)
        self.assertIn('<meta property="og:image:height" content="630">', html)
        self.assertIn('<meta property="og:url" content="https://mealmaster-hotdeal.allmasterkor.workers.dev/">', html)
        self.assertIn('<meta name="twitter:card" content="summary_large_image">', html)
        self.assertIn('<meta name="twitter:image" content="%s">' % og_image, html)
        self.assertIn('<meta name="twitter:title" content="%s">' % title, html)
        self.assertIn('<meta name="twitter:description" content="', html)
        # 옛날 쿠팡 전용 문구 제거
        self.assertNotIn("오늘의 쿠팡 초특가", html)
        self.assertNotIn("5천 원 이상", html)

    def test_three_mall_wording_in_banner_footer_manifest_readme(self):
        html = self.html
        # 상단 안내 배너: 3사 통합 문구
        self.assertIn("쿠폰·멤버십 할인은 별도로 적용되어", html)
        self.assertIn("파격적인 가격이 적용될 수 있으니 꼭 확인해 보세요!", html)
        self.assertNotIn("와우할인과 쿠폰은 별도로 적용되어", html)
        # 하단 푸터: 3사 통합 + 공식 대가성 문구 2곳 유지
        self.assertIn("실제 가격은 쿠팡·G마켓·토스 앱에서 쿠폰·멤버십 추가 할인이 적용될 수 있어요.", html)
        self.assertNotIn("실제 가격은 쿠팡 앱에서", html)
        disclosure = "이 페이지는 쿠팡 파트너스 · G마켓 큐레이터 · 토스쇼핑 쉐어링크 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
        self.assertEqual(html.count(disclosure), 2)
        # manifest
        self.assertIn("쿠팡·G마켓·토스", self.manifest["description"])
        self.assertNotIn("5천 원 이상", self.manifest["description"])
        self.assertNotIn("쿠팡 골드박스 핫딜.", self.manifest["description"])
        # README 상단 소개·대가성 문구
        self.assertIn("쿠팡·G마켓·토스", self.readme[:1200])
        self.assertIn("쿠팡 파트너스 · G마켓 큐레이터 · 토스쇼핑 쉐어링크 활동의 일환으로", self.readme)

    # ---- 2. 인기 검색어 칩 + 맨 위로 버튼 ----
    def test_popular_search_chips_contract(self):
        html = self.html
        self.assertIn('id="popularSearches"', html)
        self.assertLess(html.index('class="search-box"'), html.index('id="popularSearches"'))
        self.assertLess(html.index('id="popularSearches"'), html.index('id="quickFilters"'))
        self.assertIn("var POPULAR_KEYWORDS = [", self.app)
        for kw in ("'생수'", "'닭가슴살'", "'세제'", "'커피'", "'가전'", "'떡국'", "'휴지'", "'버터'"):
            self.assertIn(kw, self.app, kw)
        self.assertIn("function filterPopularKeywords(deals)", self.app)
        self.assertIn("function renderPopularSearches()", self.app)
        self.assertIn("function applyPopularKeyword(kw)", self.app)
        self.assertIn("data-pop-kw=", self.app)
        self.assertIn("renderPopularSearches();", self.app)
        for token in (".popular-searches", ".pop-chip", ".pop-chip.is-active", ".pop-label", ".pop-x"):
            self.assertIn(token, self.css, token)

    def test_back_to_top_contract(self):
        html = self.html
        self.assertIn('id="backToTop"', html)
        self.assertIn("↑ 맨 위로", html)
        self.assertIn("var BACK_TO_TOP_THRESHOLD = 400;", self.app)
        self.assertIn("function updateBackToTop()", self.app)
        self.assertIn("y >= BACK_TO_TOP_THRESHOLD", self.app)
        self.assertIn("window.addEventListener('scroll', updateBackToTop, { passive: true });", self.app)
        self.assertIn("window.scrollTo({ top: 0, behavior: 'smooth' });", self.app)
        for token in (".back-to-top", ".back-to-top.is-show", "bottom: calc(var(--tabbar-h) + 26px"):
            self.assertIn(token, self.css, token)

    # ---- 3. 최근 본 상품 ----
    def test_recent_deals_contract(self):
        html = self.html
        self.assertIn('id="recentBar"', html)
        self.assertLess(html.index('id="recentBar"'), html.index('id="sections"'))
        self.assertIn("var RECENT_STORAGE_KEY = 'mm_recent_deals_v1';", self.app)
        self.assertIn("var RECENT_MAX = 6;", self.app)
        self.assertIn("function loadRecentDeals()", self.app)
        self.assertIn("function rememberRecentDeal(id)", self.app)
        self.assertIn("function clearRecentDeals()", self.app)
        self.assertIn("function renderRecentBar()", self.app)
        self.assertIn("window.localStorage.setItem(RECENT_STORAGE_KEY", self.app)
        self.assertIn("최근 본 상품", self.app)
        self.assertIn("id=\"recentClear\"", self.app)
        self.assertIn(">지우기</button>", self.app)
        # 상품 링크에 data-deal-id 연결 (카드 · 히어로 · 인기템 · 최근 본 상품)
        self.assertIn("class=\"deal-link\" href=\"' + esc(safeUrl(deal.url)) + '\" data-deal-id=\"'", self.app)
        self.assertIn("class=\"hero-row ' + row.tier.key + '\" href=\"' + esc(safeUrl(deal.url)) + '\" data-deal-id=\"'", self.app)
        self.assertIn("a.deal-link, a.hero-row, a.recent-item, a.pop-card", self.app)
        self.assertIn("renderRecentBar();", self.app)
        for token in (".recent-bar", ".recent-row", ".recent-item", ".recent-thumb", ".recent-name", ".recent-price", ".recent-clear"):
            self.assertIn(token, self.css, token)

    # ---- 4. PWA 설치 배너 ----
    def test_install_banner_contract(self):
        html = self.html
        self.assertIn('id="installBanner"', html)
        self.assertIn('id="installBannerBtn"', html)
        self.assertIn('id="installBannerClose"', html)
        self.assertIn("앱처럼 추가", html)
        self.assertIn("var INSTALL_DISMISS_KEY = 'mm_install_dismissed_v1';", self.app)
        self.assertIn("var INSTALL_DISMISS_MS = 7 * 24 * 60 * 60 * 1000;", self.app)
        self.assertIn("function isStandaloneMode()", self.app)
        self.assertIn("(display-mode: standalone)", self.app)
        self.assertIn("navigator.standalone === true", self.app)
        self.assertIn("function isInstallBannerDismissed(now)", self.app)
        self.assertIn("window.localStorage.setItem(INSTALL_DISMISS_KEY", self.app)
        self.assertIn("function promptInstall()", self.app)
        self.assertIn("promptEvent.prompt();", self.app)
        self.assertIn("function showInstallGuide()", self.app)
        self.assertIn("공유 버튼 → 홈 화면에 추가", self.app)
        self.assertIn("beforeinstallprompt", self.app)
        for token in (".install-banner", ".install-banner[hidden]", ".install-add", ".install-close", ".install-text"):
            self.assertIn(token, self.css, token)

    # ---- 추가 지시: 🔥 지금 인기템 ----
    def test_popular_picks_section_contract(self):
        html = self.html
        self.assertIn('id="popularPicks"', html)
        self.assertLess(html.index('id="heroSection"'), html.index('id="popularPicks"'))
        self.assertLess(html.index('id="popularPicks"'), html.index('id="recentBar"'))
        self.assertIn("function popularPickScore(deal)", self.app)
        self.assertIn("function pickPopularPicks(deals, limit)", self.app)
        self.assertIn("function renderPopularPicks()", self.app)
        self.assertIn("지금 인기템", self.app)
        self.assertIn("'위</span>'", self.app)
        self.assertIn("perMall[mall] >= 2", self.app)
        self.assertIn("deal.rating", self.app)
        self.assertIn("deal.reviewCount", self.app)
        self.assertIn("deal.discount", self.app)
        self.assertIn("deal.isLowest30d", self.app)
        self.assertIn("deal.onlineLowest", self.app)
        self.assertIn("renderPopularPicks();", self.app)
        self.assertIn("renderRecentBar();", self.app)
        # 허위 지표(가짜 조회수·클릭수·판매량) 없음
        for fake in ("조회수", "클릭수", "판매량", "판매수"):
            self.assertNotIn(fake, self.app, fake)
        for token in (".popular-picks", ".pop-head", ".pop-row", ".pop-card", ".pop-rank", ".pop-media", ".pop-name", ".pop-price-row", ".pop-discount"):
            self.assertIn(token, self.css, token)


class V43LogicTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = run_app()

    def setUp(self):
        # 각 테스트마다 저장소 초기화
        self.ctx.eval("localStorage.removeItem('mm_recent_deals_v1'); localStorage.removeItem('mm_install_dismissed_v1');")

    def test_filter_popular_keywords_hides_zero_match(self):
        deals = [
            {"id": "1", "title": "스파클 생수 2L 24개"},
            {"id": "2", "title": "퍼실 액체세제 3L"},
            {"id": "3", "title": "매일 포션버터 10개입"},
        ]
        result = json.loads(self.ctx.eval(
            "JSON.stringify(window.__hotdeal.filterPopularKeywords(%s))" % json.dumps(deals)))
        self.assertEqual(result, ["생수", "세제", "버터"])
        self.assertNotIn("커피", result)
        self.assertNotIn("떡국", result)
        # 빈 목록이면 아무 키워드도 노출하지 않는다
        self.assertEqual(self.ctx.eval("window.__hotdeal.filterPopularKeywords([]).length"), 0)

    def test_recent_deals_dedupe_order_and_max_six(self):
        for deal_id in ["a", "b", "c", "d", "e", "f", "g"]:
            self.ctx.eval("window.__hotdeal.rememberRecentDeal(%s)" % json.dumps(deal_id))
        recent = json.loads(self.ctx.eval("JSON.stringify(window.__hotdeal.getRecentState())"))
        self.assertEqual(recent, ["g", "f", "e", "d", "c", "b"])
        self.assertEqual(len(recent), 6)
        # 중복 제거 + 최신순 이동
        self.ctx.eval("window.__hotdeal.rememberRecentDeal('d')")
        recent = json.loads(self.ctx.eval("JSON.stringify(window.__hotdeal.getRecentState())"))
        self.assertEqual(recent, ["d", "g", "f", "e", "c", "b"])
        # localStorage 저장 및 복원
        stored = json.loads(self.ctx.eval("localStorage.getItem('mm_recent_deals_v1')"))
        self.assertEqual(stored, ["d", "g", "f", "e", "c", "b"])
        loaded = json.loads(self.ctx.eval("JSON.stringify(window.__hotdeal.loadRecentDeals())"))
        self.assertEqual(loaded, stored)
        # 지우기
        self.ctx.eval("window.__hotdeal.clearRecentDeals()")
        self.assertEqual(self.ctx.eval("window.__hotdeal.getRecentState().length"), 0)
        self.assertEqual(json.loads(self.ctx.eval("localStorage.getItem('mm_recent_deals_v1')")), [])

    def test_install_banner_dismiss_seven_days_and_standalone(self):
        day = 24 * 60 * 60 * 1000
        now = 1800000000000
        self.assertFalse(self.ctx.eval("window.__hotdeal.isInstallBannerDismissed(%d)" % now))
        self.ctx.eval("localStorage.setItem('mm_install_dismissed_v1', String(%d))" % now)
        self.assertTrue(self.ctx.eval("window.__hotdeal.isInstallBannerDismissed(%d)" % (now + 6 * day)))
        self.assertFalse(self.ctx.eval("window.__hotdeal.isInstallBannerDismissed(%d)" % (now + 8 * day)))
        # 데스크톱·Android(프롬프트 없음) → 숨김, iOS UA → 안내 배너 표시
        self.assertFalse(self.ctx.eval("window.__hotdeal.shouldShowInstallBanner(%d)" % (now + 8 * day)))
        self.ctx.eval("navigator.userAgent = 'Mozilla/5.0 (Linux; Android 14; SM-S918N) Chrome/120.0 Mobile'")
        self.assertFalse(self.ctx.eval("window.__hotdeal.shouldShowInstallBanner(%d)" % (now + 8 * day)))
        self.ctx.eval("navigator.userAgent = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile'")
        self.assertTrue(self.ctx.eval("window.__hotdeal.shouldShowInstallBanner(%d)" % (now + 8 * day)))
        # 7일 이내 닫았으면 모바일이어도 숨김
        self.ctx.eval("localStorage.setItem('mm_install_dismissed_v1', String(%d))" % now)
        self.assertFalse(self.ctx.eval("window.__hotdeal.shouldShowInstallBanner(%d)" % (now + 2 * day)))
        # standalone 모드에서는 항상 숨김
        self.ctx.eval("navigator.standalone = true")
        self.assertTrue(self.ctx.eval("window.__hotdeal.isStandaloneMode()"))
        self.assertFalse(self.ctx.eval("window.__hotdeal.shouldShowInstallBanner(%d)" % (now + 8 * day)))
        self.ctx.eval("navigator.standalone = false; navigator.userAgent = '';")

    def test_popular_pick_score_uses_only_real_fields(self):
        strong = self.ctx.eval(
            "window.__hotdeal.popularPickScore({rating: 4.9, reviewCount: 2300, discount: 35, isLowest30d: true, onlineLowest: true})")
        weak = self.ctx.eval(
            "window.__hotdeal.popularPickScore({rating: 0, reviewCount: 0, discount: 0, isLowest30d: false, onlineLowest: false})")
        self.assertGreater(strong, weak)
        self.assertEqual(weak, 0)
        # 없는 필드(가짜 지표)는 점수에 반영되지 않는다
        base = self.ctx.eval("window.__hotdeal.popularPickScore({rating: 0, reviewCount: 0, discount: 10})")
        fake = self.ctx.eval("window.__hotdeal.popularPickScore({rating: 0, reviewCount: 0, discount: 10, views: 999999, sales: 5000})")
        self.assertEqual(base, fake)

    def test_pick_popular_picks_balanced_top_six(self):
        deals = []
        for mall in ("coupang", "gmarket", "toss"):
            for i in range(4):
                deals.append({
                    "id": "%s-%d" % (mall, i),
                    "mall": mall,
                    "title": "%s 상품 %d" % (mall, i),
                    "rating": 4.9 - i * 0.3,
                    "reviewCount": 1000 * (i + 1),
                    "discount": 40 - i * 5,
                    "isLowest30d": i % 2 == 0,
                    "onlineLowest": mall == "gmarket" and i == 0,
                    "order": i,
                })
        picked = json.loads(self.ctx.eval(
            "JSON.stringify(window.__hotdeal.pickPopularPicks(%s, 6).map(function (d) { return { id: d.id, mall: d.mall, score: window.__hotdeal.popularPickScore(d) }; }))" % json.dumps(deals)))
        self.assertEqual(len(picked), 6)
        malls = [p["mall"] for p in picked]
        self.assertEqual(malls.count("coupang"), 2)
        self.assertEqual(malls.count("gmarket"), 2)
        self.assertEqual(malls.count("toss"), 2)
        scores = [p["score"] for p in picked]
        self.assertEqual(scores, sorted(scores, reverse=True), "1위~6위는 점수 내림차순")
        self.assertEqual(len(set(p["id"] for p in picked)), 6)

    def test_pick_popular_picks_fills_when_mall_missing(self):
        deals = [{"id": "c%d" % i, "mall": "coupang", "title": "c%d" % i, "rating": 4.5, "reviewCount": 100 * i, "discount": 10 + i, "order": i} for i in range(8)]
        picked = json.loads(self.ctx.eval(
            "JSON.stringify(window.__hotdeal.pickPopularPicks(%s, 6).map(function (d) { return d.id; }))" % json.dumps(deals)))
        self.assertEqual(len(picked), 6)
        self.assertEqual(len(set(picked)), 6)


if __name__ == "__main__":
    unittest.main()
