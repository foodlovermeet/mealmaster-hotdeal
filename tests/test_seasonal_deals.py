"""v56: 🍊 1월 제철음식 섹션(data/seasonal_deals.json) 기본 검증.

- seasonal_deals.json 스키마·월간 교체용 메타(month · seasonLabel · badge · updatedAt)
- 10개 딜: 실제 가격·이미지·큐레이터 단축 링크·평점/상품평 수
- 프론트엔드(app.js) · 스타일(style.css) · 서비스워커(sw.js v56) 연결 확인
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

    def test_ten_seasonal_deals(self):
        self.assertEqual(len(self.deals), 10)
        ids = [d["id"] for d in self.deals]
        self.assertEqual(len(ids), len(set(ids)), "중복 id 없음")

    def test_deal_schema_and_real_values(self):
        for d in self.deals:
            with self.subTest(deal=d.get("id")):
                self.assertTrue(d["id"].startswith("gm-"))
                self.assertEqual(d["mall"], "gmarket")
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
                self.assertNotIn("link.coupang.com", d["affiliateUrl"])
                self.assertEqual(d["category"], "신선식품")
                self.assertTrue(d.get("seasonal"))
                self.assertIsInstance(d.get("isFreeShipping"), bool)
                self.assertIsInstance(d.get("unitPriceText"), str)
                self.assertGreater(d["rating"], 0)
                self.assertLessEqual(d["rating"], 5)
                self.assertIsInstance(d["reviewCount"], int)
                self.assertGreater(d["reviewCount"], 0)

    def test_deals_are_variety_of_january_items(self):
        tags = " ".join(d.get("seasonTag", "") + " " + d["title"] for d in self.deals)
        for keyword in ("감귤", "딸기", "굴", "꼬막", "과메기", "동태", "시금치", "고구마", "곶감", "유자"):
            self.assertIn(keyword, tags, keyword)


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
        self.assertIn("version: 'v56'", self.app)
        # 제철 섹션이 SECTIONS 맨 앞에 온다
        self.assertLess(self.app.index("key: 'seasonal'"), self.app.index("key: 'gmarket'"))

    def test_css_defines_seasonal_badge_and_subtitle(self):
        for token in (".sec-seasonal", ".season-badge", ".sec-sub", ".badge-season", "flex-wrap: wrap"):
            self.assertIn(token, self.css, token)

    def test_sw_v56_network_first_for_seasonal_file(self):
        self.assertIn("var CACHE_NAME = 'mealmaster-hotdeal-v56';", self.sw)
        self.assertIn("'/data/seasonal_deals.json'", self.sw)
        self.assertIn("'./style.css?v=56'", self.sw)
        self.assertIn("'./app.js?v=56'", self.sw)
        branch = self.sw.split("if (url.pathname.indexOf('/data/deals.json') !== -1", 1)[1].split("return;", 1)[0]
        self.assertIn("/data/seasonal_deals.json", branch)
        self.assertIn("style.css?v=56", self.html)
        self.assertIn("app.js?v=56", self.html)

    def test_app_and_sw_parse_with_esprima(self):
        try:
            import esprima
        except ImportError:
            self.skipTest("esprima not installed")
        esprima.parseScript(self.app)
        esprima.parseScript(self.sw)


if __name__ == "__main__":
    unittest.main()
