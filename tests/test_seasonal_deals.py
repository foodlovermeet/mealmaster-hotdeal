"""v57: 🍊 1월 제철음식 섹션(data/seasonal_deals.json) 3사 20개 검증.

- seasonal_deals.json 스키마·월간 교체용 메타(month · seasonLabel · badge · updatedAt)
- G마켓 10 유지 + 쿠팡 5(쿠팡파트너스 단축 링크) + 토스 5(쉐어링크 단축 링크) = 20개
- 프론트엔드(app.js) 3사 몰 뱃지·필터 호환 · 스타일(style.css) · 서비스워커(sw.js v57) 연결 확인
"""

import json
import os
import re
import unittest


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEASONAL_PATH = os.path.join(ROOT, "data", "seasonal_deals.json")
APP_JS = os.path.join(ROOT, "app.js")
STYLE_CSS = os.path.join(ROOT, "style.css")
INDEX_HTML = os.path.join(ROOT, "index.html")
SW_JS = os.path.join(ROOT, "sw.js")


def read(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


class SeasonalDataFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(read(SEASONAL_PATH))
        cls.deals = cls.data.get("deals", [])
        cls.gmarket = [d for d in cls.deals if d.get("mall") == "gmarket"]
        cls.coupang = [d for d in cls.deals if d.get("mall") == "coupang"]
        cls.toss = [d for d in cls.deals if d.get("mall") == "toss"]

    def test_meta_for_monthly_rotation(self):
        self.assertEqual(self.data.get("month"), 1)
        self.assertIn("1월", self.data.get("seasonLabel", ""))
        self.assertEqual(self.data.get("badge"), "식단선생")
        self.assertIn("제철음식", self.data.get("title", ""))
        self.assertTrue(self.data.get("subtitle"))
        self.assertRegex(
            self.data.get("updatedAt", ""),
            r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+09:00$",
        )

    def test_twenty_seasonal_deals(self):
        self.assertEqual(len(self.deals), 20)
        ids = [d["id"] for d in self.deals]
        self.assertEqual(len(ids), len(set(ids)), "중복 id 없음")
        urls = [d["affiliateUrl"] for d in self.deals]
        self.assertEqual(len(urls), len(set(urls)), "중복 제휴 링크 없음")

    def test_mall_split_is_gmarket_10_coupang_5_toss_5(self):
        self.assertEqual(len(self.gmarket), 10)
        self.assertEqual(len(self.coupang), 5)
        self.assertEqual(len(self.toss), 5)
        self.assertEqual({d["mall"] for d in self.deals}, {"gmarket", "coupang", "toss"})

    def test_gmarket_ten_schema_and_real_values(self):
        for d in self.gmarket:
            with self.subTest(deal=d.get("id")):
                self.assertTrue(d["id"].startswith("gm-"))
                self.assertTrue(d["title"].strip())
                self.assertIsInstance(d["price"], int)
                self.assertGreater(d["price"], 0, "가격은 실제 양수")
                self.assertGreaterEqual(d["originalPrice"], d["price"])
                self.assertTrue(0 <= d["discountRate"] <= 100)
                self.assertTrue(d["imageUrl"].startswith("https://gdimg.gmarket.co.kr/"))
                self.assertTrue(
                    re.match(r"^https://link\.gmarket\.co\.kr/gate/curator/[A-Za-z0-9]+$", d["affiliateUrl"]),
                    "G마켓 큐레이터 단축 링크만 사용",
                )
                self.assertEqual(d["category"], "신선식품")
                self.assertTrue(d.get("seasonal"))
                self.assertIsInstance(d.get("isFreeShipping"), bool)
                self.assertIsInstance(d.get("unitPriceText"), str)
                self.assertGreater(d["rating"], 0)
                self.assertLessEqual(d["rating"], 5)
                self.assertIsInstance(d["reviewCount"], int)
                self.assertGreater(d["reviewCount"], 0)

    def test_coupang_five_schema_and_links(self):
        for d in self.coupang:
            with self.subTest(deal=d.get("id")):
                self.assertTrue(d["id"].startswith("cp-"))
                self.assertTrue(d["title"].strip())
                self.assertIsInstance(d["price"], int)
                self.assertGreater(d["price"], 0, "가격은 실제 양수")
                self.assertGreaterEqual(d["originalPrice"], d["price"])
                self.assertTrue(0 <= d["discountRate"] <= 100)
                self.assertTrue(d["imageUrl"].startswith("https://ads-partners.coupang.com/"))
                self.assertRegex(d["affiliateUrl"], r"^https://link\.coupang\.com/a/[A-Za-z0-9]+$",
                                 "쿠팡파트너스 정식 단축 링크(link.coupang.com/a/...)만 사용")
                self.assertEqual(d["category"], "신선식품")
                self.assertTrue(d.get("seasonal"))
                self.assertEqual(d.get("source"), "coupang_partners_seasonal")
                self.assertIsInstance(d.get("isFreeShipping"), bool)
                self.assertTrue(d.get("seasonTag"))
                self.assertIsNone(d.get("expiresAt"))

    def test_toss_five_schema_and_links(self):
        for d in self.toss:
            with self.subTest(deal=d.get("id")):
                self.assertTrue(d["id"].startswith("toss-"))
                self.assertTrue(d["title"].strip())
                self.assertIsNone(d["price"], "토스웹에 가격이 없으면 지어내지 않고 null 유지")
                self.assertTrue(d["imageUrl"].startswith("https://resources-fe.toss.im/image-optimize/"))
                self.assertTrue(d["imageUrl"].startswith(
                    "https://resources-fe.toss.im/image-optimize/width=1440,quality=75/https%3A%2F%2Fshopping.toss.im%2F"))
                self.assertRegex(d["affiliateUrl"], r"^https://toss\.shopping/_m/[A-Za-z0-9]+$",
                                 "토스쇼핑 쉐어링크 정식 단축 링크만 사용")
                self.assertEqual(d["category"], "신선식품")
                self.assertTrue(d.get("seasonal"))
                self.assertEqual(d.get("source"), "toss_sharelink_seasonal")
                self.assertGreater(d["rating"], 0)
                self.assertLessEqual(d["rating"], 5)
                self.assertIsInstance(d["reviewCount"], int)
                self.assertGreater(d["reviewCount"], 0)
                self.assertIsNone(d.get("expiresAt"))
                self.assertIsNot(d.get("flashSale"), True)

    def test_deals_are_variety_of_january_items(self):
        tags = " ".join(d.get("seasonTag", "") + " " + d["title"] for d in self.deals)
        for keyword in (
            # G마켓 10 (v56 유지)
            "감귤", "딸기", "굴", "꼬막", "과메기", "동태", "시금치", "고구마", "곶감", "유자",
            # 쿠팡 5
            "한라봉", "조기", "배추", "생강", "팥",
            # 토스 5
            "레드향", "대방어", "대추", "밤", "연근",
        ):
            self.assertIn(keyword, tags, keyword)

    def test_id_prefixes_do_not_collide_with_other_data_files(self):
        for name in ("deals.json", "gmarket_deals.json", "toss_deals.json"):
            other = json.loads(read(os.path.join(ROOT, "data", name)))
            other_ids = {str(d.get("id")) for d in (other.get("deals") or []) + (other.get("bestDeals") or [])}
            for d in self.deals:
                self.assertNotIn(d["id"], other_ids, "제철 딜 id가 %s 와 겹치면 안 됨" % name)


class SeasonalFrontendTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = read(APP_JS)
        cls.css = read(STYLE_CSS)
        cls.html = read(INDEX_HTML)
        cls.sw = read(SW_JS)

    def test_app_loads_seasonal_file_and_renders_section_first(self):
        self.assertIn("SEASONAL_DEALS_URL = 'data/seasonal_deals.json'", self.app)
        self.assertIn("fetchSeasonalDeals", self.app)
        self.assertIn("seasonalSectionMeta", self.app)
        self.assertIn("key: 'seasonal'", self.app)
        self.assertIn("sec-seasonal", self.app)
        self.assertIn("season-badge", self.app)
        self.assertIn("badge-season", self.app)
        self.assertIn("version: 'v57'", self.app)
        # 제철 섹션이 SECTIONS 맨 앞에 온다
        self.assertLess(self.app.index("key: 'seasonal'"), self.app.index("key: 'gmarket'"))

    def test_app_keeps_all_three_malls_in_seasonal_section(self):
        # v57: 제철음식 로딩이 gmarket 전용 필터로 쿠팡·토스를 버리지 않는다
        self.assertIn("(d && d.mall) || 'gmarket'", self.app)
        self.assertIn("}).filter(Boolean);\n        seasonalDeals.forEach(function (d) { d.seasonal = true; });", self.app)
        # 몰 뱃지 3사 구분 + 신선식품 칩이 쿠팡 제철 딜도 포함
        self.assertIn('<span class="badge-mall is-gmarket">G마켓</span>', self.app)
        self.assertIn('<span class="badge-mall is-toss">토스</span>', self.app)
        self.assertIn('<span class="badge-mall">쿠팡</span>', self.app)
        self.assertIn("(deal.mall === 'gmarket' || deal.mall === 'toss' || deal.mall === 'coupang') && deal.category === label", self.app)
        # 기존 몰 필터 칩 (G마켓 · 토스) 유지
        self.assertIn("{ id: 'gmarket', row: 'filter', label: 'G마켓', match: function (d) { return d.mall === 'gmarket'; } }", self.app)
        self.assertIn("{ id: 'toss', row: 'filter', label: '토스', match: function (d) { return d.mall === 'toss'; } }", self.app)

    def test_css_defines_seasonal_badge_subtitle_and_mall_badges(self):
        for token in (".sec-seasonal", ".season-badge", ".sec-sub", ".badge-season",
                      "flex-wrap: wrap", ".badge-mall.is-gmarket", ".badge-mall.is-toss"):
            self.assertIn(token, self.css, token)

    def test_sw_v57_network_first_for_seasonal_file(self):
        self.assertIn("var CACHE_NAME = 'mealmaster-hotdeal-v57';", self.sw)
        self.assertIn("'/data/seasonal_deals.json'", self.sw)
        self.assertIn("'./style.css?v=57'", self.sw)
        self.assertIn("'./app.js?v=57'", self.sw)
        branch = self.sw.split("if (url.pathname.indexOf('/data/deals.json') !== -1", 1)[1].split("return;", 1)[0]
        self.assertIn("/data/seasonal_deals.json", branch)
        self.assertIn("style.css?v=57", self.html)
        self.assertIn("app.js?v=57", self.html)

    def test_app_and_sw_parse_with_esprima(self):
        try:
            import esprima
        except ImportError:
            self.skipTest("esprima not installed")
        esprima.parseScript(self.app)
        esprima.parseScript(self.sw)


try:
    import quickjs
except ImportError:  # pragma: no cover
    quickjs = None

# test_toss_integration.py 와 같은 최소 DOM 하네스 — normalizeDeal 단위 검증용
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
  var store = {};
  globalThis.localStorage = {
    getItem: function (k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; },
    setItem: function (k, v) { store[k] = String(v); },
    removeItem: function (k) { delete store[k]; }
  };
  globalThis.sessionStorage = { getItem: function () { return null; }, setItem: function () {}, removeItem: function () {} };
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


class SeasonalMallLogicTest(unittest.TestCase):
    """v57: seasonal_deals.json 의 3사 딜이 normalizeDeal 에서 몰·제철 표시를 유지하는지 검증."""

    @classmethod
    def setUpClass(cls):
        if quickjs is None:
            raise unittest.SkipTest("quickjs not installed")
        cls.ctx = quickjs.Context()
        cls.ctx.eval(HARNESS)
        cls.ctx.eval(read(APP_JS))
        cls.deals = json.loads(read(SEASONAL_PATH))["deals"]

    def _norm(self, raw):
        js = "JSON.stringify(window.__hotdeal.normalizeDeal(%s, 0, %s))" % (
            json.dumps(raw, ensure_ascii=False), json.dumps(raw.get("mall") or "gmarket"))
        return json.loads(self.ctx.eval(js))

    def test_all_twenty_normalize_with_their_mall_and_seasonal_flag(self):
        for raw in self.deals:
            with self.subTest(deal=raw["id"]):
                deal = self._norm(raw)
                self.assertIsNotNone(deal)
                self.assertEqual(deal["mall"], raw["mall"])
                self.assertIs(deal["seasonal"], True)
                self.assertEqual(deal["id"], raw["id"])
                self.assertEqual(deal["url"], raw["affiliateUrl"])
                if raw["mall"] == "toss":
                    self.assertEqual(deal["price"], 0)
                else:
                    self.assertGreater(deal["price"], 0)
                if raw["mall"] == "toss":
                    self.assertIs(deal["isBest"], False)
                    self.assertEqual(deal["expiresAt"], "")
                    self.assertIs(deal["flashSale"], False)
                    self.assertGreater(deal["rating"], 0)
                if raw["mall"] == "coupang":
                    self.assertEqual(deal["expiresAt"], "")
                    self.assertIs(deal["flashSale"], False)
                    self.assertEqual(deal["category"], "신선식품")


if __name__ == "__main__":
    unittest.main()
