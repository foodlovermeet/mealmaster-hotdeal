#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""토스쇼핑 쉐어링크 연동(v36 · 지면 배너 v37) 테스트.

실행:  python3 -m unittest discover -s tests -v
확인 항목:
  · data/toss_deals.json 스키마({updatedAt, landingLinks, deals}) · 지면 링크 5개 · 상품 10개
  · 토스 정식 단축 링크(https://toss.shopping/_m/...) · 원본 이미지 URL 그대로(가공 금지)
  · 가격이 웹에 없으면 price: null (지어낸 가격 0건)
  · 쿠팡 자동 갱신 스크립트/워크플로가 toss_deals.json 을 쓰거나 커밋하지 않음(분리)
  · sw.js v37 캐시 · toss_deals.json 네트워크 우선 라우팅
  · app.js 문법(esprima) · 토스 로딩/배지/'앱에서 특가 확인 →'/지면 바로가기/칩/모달/섹션/만료 숨김
  · index.html 상단·하단 3사 대가성 문구 + 토스쇼핑 특가지면 바로가기 컨테이너
  · style.css 파란 토스 배지·선착순특가·내일도착·앱에서 특가 확인 버튼·지면 바 스타일
"""

import json
import os
import re
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_PATH = os.path.join(REPO_ROOT, "scripts", "fetch_coupang_deals.py")
TOSS_PATH = os.path.join(REPO_ROOT, "data", "toss_deals.json")
WORKFLOW_PATH = os.path.join(REPO_ROOT, ".github", "workflows", "update-deals.yml")
APP_JS_PATH = os.path.join(REPO_ROOT, "app.js")
SW_JS_PATH = os.path.join(REPO_ROOT, "sw.js")
INDEX_PATH = os.path.join(REPO_ROOT, "index.html")
STYLE_PATH = os.path.join(REPO_ROOT, "style.css")
README_PATH = os.path.join(REPO_ROOT, "README.md")

ITEM_CATEGORIES = {
    "육류·닭", "수산물", "밀키트·간편식", "라면·간식", "생수·음료",
    "주방가전", "생활가전", "생활잡화",
}
# v55: 🏆 토스 BEST 인기템 — 신선한 먹거리(두부·콩나물·계란·버섯) 품목 추가
BEST_ITEM_CATEGORIES = ITEM_CATEGORIES | {"신선식품"}
BEST_REQUIRED_FIELDS = (
    "id", "mall", "title", "price", "imageUrl", "affiliateUrl", "category",
    "rating", "reviewCount", "flashSale", "lowest30d", "isBest",
    "isNextDay", "isTomorrowDelivery", "expiresAt", "createdAt", "updatedAt",
)
TOSS_LINK_RE = r"^https://toss\.shopping/_m/[A-Za-z0-9]+$"
DISCLOSURE_3 = (
    "이 페이지는 쿠팡 파트너스 · G마켓 큐레이터 · 토스쇼핑 쉐어링크 활동의 일환으로, "
    "이에 따른 일정액의 수수료를 제공받습니다."
)


def read(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


class TossDataFileTest(unittest.TestCase):
    def test_toss_deals_file_exists_and_is_valid_json(self):
        self.assertTrue(os.path.exists(TOSS_PATH), "data/toss_deals.json 이 없습니다")
        data = json.loads(read(TOSS_PATH))
        self.assertIsInstance(data, dict)
        self.assertIn("updatedAt", data)
        self.assertRegex(data["updatedAt"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
        self.assertIsInstance(data.get("landingLinks"), list)
        self.assertIsInstance(data.get("deals"), list)

    def test_landing_links_follow_schema(self):
        data = json.loads(read(TOSS_PATH))
        links = data["landingLinks"]
        self.assertEqual(len(links), 5, "지면 링크는 5개(선착순특가·최저가보상·오아시스 새벽배송·뷰티·쇼핑홈)")
        seen_ids = set()
        titles = []
        for link in links:
            self.assertIsInstance(link, dict)
            for key in ("id", "title", "subtitle", "url", "badge"):
                self.assertIn(key, link, "지면 링크에 %s 필드가 없습니다: %r" % (key, link))
                self.assertTrue(str(link[key]).strip(), key)
            self.assertNotIn(link["id"], seen_ids)
            seen_ids.add(link["id"])
            self.assertRegex(link["url"], TOSS_LINK_RE)
            titles.append(link["title"])
        for must in ("선착순특가", "최저가보상", "뷰티", "쇼핑홈"):
            self.assertTrue(any(must in t for t in titles), must)
        self.assertTrue(any("새벽배송" in t or "오아시스" in t for t in titles))

    def test_deal_entries_follow_schema(self):
        data = json.loads(read(TOSS_PATH))
        deals = data["deals"]
        self.assertGreaterEqual(len(deals), 1, "토스 상품은 1~20개")
        self.assertLessEqual(len(deals), 20, "토스 상품은 1~20개")
        seen_ids = set()
        for deal in deals:
            self.assertIsInstance(deal, dict)
            for key in ("id", "mall", "title", "price", "imageUrl", "affiliateUrl",
                        "category", "rating", "reviewCount", "flashSale", "lowest30d", "expiresAt"):
                self.assertIn(key, deal, "딜에 %s 필드가 없습니다: %r" % (key, deal))
            self.assertTrue(str(deal["id"]).strip())
            self.assertNotIn(deal["id"], seen_ids, "중복 id: %s" % deal["id"])
            seen_ids.add(deal["id"])
            self.assertEqual(deal["mall"], "toss")
            self.assertTrue(str(deal["title"]).strip())
            # 가격은 웹에 없으면 null — 지어낸 숫자를 넣지 않는다
            self.assertTrue(deal["price"] is None or (isinstance(deal["price"], int) and deal["price"] > 0))
            self.assertIn(deal["category"], ITEM_CATEGORIES)
            self.assertRegex(deal["affiliateUrl"], TOSS_LINK_RE)
            self.assertRegex(deal["imageUrl"], r"^https://")
            # 토스 이미지 프록시 원본 URL 그대로(리사이즈 파라미터 외 가공 없음)
            self.assertIn("resources-fe.toss.im/image-optimize/", deal["imageUrl"])
            if deal["rating"] is not None:
                self.assertIsInstance(deal["rating"], (int, float))
                self.assertGreater(deal["rating"], 0)
            self.assertIsInstance(deal["reviewCount"], int)
            self.assertGreaterEqual(deal["reviewCount"], 0)
            self.assertIsInstance(deal["flashSale"], bool)
            self.assertIsInstance(deal["lowest30d"], bool)
            self.assertIsInstance(deal["isNextDay"], bool)
            if deal["expiresAt"] is not None:
                self.assertRegex(deal["expiresAt"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
                self.assertIn("+09:00", deal["expiresAt"])

    def test_toss_best_deals_follow_schema(self):
        """v55: 🏆 토스 BEST 인기템 10개 — 마감 없는 상시 노출(expiresAt null) · BEST 표시"""
        data = json.loads(read(TOSS_PATH))
        self.assertIn("bestDeals", data, "v55: bestDeals 배열 필요")
        best = data["bestDeals"]
        self.assertIsInstance(best, list)
        self.assertEqual(len(best), 10, "🏆 토스 BEST 인기템은 10개")
        seen = set()
        for deal in best:
            for key in BEST_REQUIRED_FIELDS:
                self.assertIn(key, deal, "bestDeals에 %s 필드가 없습니다: %r" % (key, deal))
            self.assertTrue(str(deal["id"]).startswith("toss-"))
            self.assertNotIn(deal["id"], seen, "중복 id: %s" % deal["id"])
            seen.add(deal["id"])
            self.assertEqual(deal["mall"], "toss")
            self.assertTrue(deal["title"].strip())
            self.assertIs(deal["isBest"], True)
            self.assertIs(deal["flashSale"], False)
            self.assertIs(deal["lowest30d"], False)
            self.assertIsNone(deal["price"], "가격은 지어내지 않고 null")
            self.assertIsNone(deal["expiresAt"], "BEST는 마감 없이 상시 노출")
            self.assertIn(deal["category"], BEST_ITEM_CATEGORIES)
            self.assertGreaterEqual(deal["rating"], 4.5, "BEST는 평점 4.5 이상")
            self.assertIsInstance(deal["reviewCount"], int)
            self.assertGreater(deal["reviewCount"], 0)
            self.assertRegex(deal["affiliateUrl"], TOSS_LINK_RE)
            self.assertIn("resources-fe.toss.im/image-optimize/", deal["imageUrl"])
            self.assertIsInstance(deal["isNextDay"], bool)
            self.assertIsInstance(deal["isTomorrowDelivery"], bool)
            self.assertRegex(deal["createdAt"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
            self.assertIn("+09:00", deal["createdAt"])
            self.assertRegex(deal["updatedAt"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")

    def test_best_deals_do_not_overlap_hot_deals_or_links(self):
        data = json.loads(read(TOSS_PATH))
        deals, best, links = data["deals"], data["bestDeals"], data["landingLinks"]
        # v55: 기존 하루특가 20개 · 지면 링크 5종 그대로 보존
        self.assertEqual(len(deals), 20)
        self.assertEqual(len(links), 5)
        self.assertEqual(set(), {d["title"] for d in deals} & {d["title"] for d in best},
                         "하루특가 20개와 BEST 10개 중복 0건")
        ids = [d["id"] for d in deals] + [d["id"] for d in best]
        self.assertEqual(len(ids), len(set(ids)), "딜 id 중복")
        urls = [l["url"] for l in links] + [d["affiliateUrl"] for d in deals] + [d["affiliateUrl"] for d in best]
        self.assertEqual(len(urls), len(set(urls)), "토스 링크 중복")

    def test_best_deals_cover_national_staples(self):
        data = json.loads(read(TOSS_PATH))
        titles = " ".join(d["title"] for d in data["bestDeals"])
        for must in ("생수", "구운란", "물티슈", "키친타올"):
            self.assertIn(must, titles, must)

    def test_known_candidates_are_included(self):
        data = json.loads(read(TOSS_PATH))
        titles = " ".join(d["title"] for d in data["deals"])
        # 상품 목록은 매일 갱신되므로 비어 있지 않은 고유 제목만 확인
        self.assertTrue(len(titles.strip()) > 0)
        self.assertEqual(len(data["deals"]), len({d["id"] for d in data["deals"]}))

    def test_landing_and_deal_urls_are_all_unique(self):
        data = json.loads(read(TOSS_PATH))
        urls = [l["url"] for l in data["landingLinks"]] + [d["affiliateUrl"] for d in data["deals"]]
        self.assertEqual(len(urls), len(set(urls)), "토스 발급 링크가 중복되었습니다")

    def test_readme_documents_toss_schema(self):
        text = read(README_PATH)
        self.assertIn("data/toss_deals.json", text)
        for key in ("landingLinks", "affiliateUrl", "lowest30d", "flashSale", "isNextDay",
                    "expiresAt", "reviewCount", "앱에서 특가 확인"):
            self.assertIn(key, text)


class TossIsolationTest(unittest.TestCase):
    def test_coupang_script_reads_toss_file_but_never_writes(self):
        script = read(SCRIPT_PATH)
        # v36: 쿠팡 수집 스크립트가 토스 딜 텔레그램 발송을 위해 toss_deals.json 을 '읽기만' 한다
        self.assertIn("toss_deals", script.lower())
        self.assertIn('os.path.join(REPO_ROOT, "data", "toss_deals.json")', script)
        for line in script.splitlines():
            if "toss_deals" in line.lower():
                for bad in ("write_json_atomic", "save_", "os.replace", ".tmp", '"w"', "'w'", "write("):
                    self.assertNotIn(bad, line.lower(), "%s: %r" % (bad, line))
        self.assertNotIn("open(TOSS_DEALS_PATH, \"w\"", script)
        self.assertNotIn("open(TOSS_DEALS_PATH, 'w'", script)

    def test_workflow_commits_only_coupang_files(self):
        workflow = read(WORKFLOW_PATH)
        self.assertNotIn("toss", workflow.lower())
        add_lines = [line for line in workflow.splitlines() if "git add" in line]
        self.assertTrue(add_lines)
        for line in add_lines:
            self.assertIn("data/deals.json", line)
            self.assertIn("data/price_history.json", line)


class TossServiceWorkerTest(unittest.TestCase):
    def test_cache_version_is_v43(self):
        sw = read(SW_JS_PATH)
        self.assertIn("mealmaster-hotdeal-v56", sw)
        self.assertNotIn("mealmaster-hotdeal-v40", sw)
        self.assertIn("v56", sw)

    def test_toss_best_shell_cache_bust_v55(self):
        sw = read(SW_JS_PATH)
        self.assertIn("'./style.css?v=56'", sw)
        self.assertIn("'./app.js?v=56'", sw)

    def test_toss_feed_is_network_first(self):
        sw = read(SW_JS_PATH)
        self.assertIn("url.pathname.indexOf('/data/toss_deals.json') !== -1", sw)
        branch = sw.split("if (url.pathname.indexOf('/data/deals.json') !== -1", 1)[1].split("return;", 1)[0]
        self.assertIn("/data/toss_deals.json", branch)
        self.assertIn("cache: 'no-store'", branch)
        self.assertIn("caches.match(request)", branch)

    def test_sw_parses_with_esprima(self):
        try:
            import esprima
        except ImportError:
            self.skipTest("esprima not installed")
        esprima.parseScript(read(SW_JS_PATH))


class TossAppJsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = read(APP_JS_PATH)

    def test_app_js_parses_with_esprima(self):
        try:
            import esprima
        except ImportError:
            self.skipTest("esprima not installed")
        esprima.parseScript(self.src)

    def test_loads_separate_toss_feed(self):
        self.assertIn("var TOSS_DEALS_URL = 'data/toss_deals.json';", self.src)
        self.assertIn("fetchTossDeals", self.src)
        self.assertIn("extractRawDeals", self.src)
        self.assertIn("fetchTossDeals()", self.src)
        # toss 파일 로딩 실패는 다른 딜을 막지 않는다
        self.assertIn(".catch(function () { return { landingLinks: [], deals: [] }; });", self.src)

    def test_toss_fields_are_normalized(self):
        for token in ("raw.mall", "raw.isNextDay", "raw.flashSale", "raw.expiresAt",
                      "raw.affiliateUrl", "raw.imageUrl", "raw.rating", "raw.reviewCount",
                      "raw.lowest30d"):
            self.assertIn(token, self.src, token)
        self.assertIn("rawMall === 'toss'", self.src)
        self.assertIn("var isToss = mall === 'toss';", self.src)
        self.assertIn("isNextDay: isToss && Boolean(raw.isNextDay)", self.src)

    def test_price_null_never_fabricated(self):
        # 토스는 price null 허용, 가격이 없으면 '앱에서 특가 확인 →' 로 노출
        self.assertIn("function isPriceHidden(deal)", self.src)
        self.assertIn("if (!isToss && price <= 0) return null;", self.src)
        self.assertIn("앱에서 특가 확인", self.src)
        self.assertIn('deal-price-toss', self.src)

    def test_toss_badges(self):
        self.assertIn('badge-mall is-toss">토스', self.src)
        self.assertIn('badge badge-toss-flash">선착순특가', self.src)
        self.assertIn('badge badge-time">⏰ ', self.src)
        self.assertIn('badge badge-nextday">내일도착', self.src)
        self.assertIn('hero-tag is-toss">토스', self.src)
        self.assertIn("isPriceHidden(deal)) return '앱에서 특가 확인'", self.src)
        # 가격 없는 토스 딜은 히어로 가격대 줄에서 제외
        self.assertIn("return d.price > 0 && !pickedIds[d.id]", self.src)

    def test_toss_chip_in_filter_row_and_category_modal(self):
        self.assertRegex(self.src,
                         r"\{\s*id:\s*'toss',\s*row:\s*'filter',\s*label:\s*'토스',\s*match:\s*function \(d\) \{ return d\.mall === 'toss'; \}")
        self.assertIn("if (cat.id === 'toss' && count < 1) return;", self.src)
        self.assertIn("toss: '🔵'", self.src)
        self.assertIn("cat.id === 'toss' ? ' is-toss'", self.src)

    def test_toss_section_and_landing_bar(self):
        self.assertIn("title: '토스 선착순특가'", self.src)
        self.assertIn("function renderTossLanding()", self.src)
        self.assertIn("토스쇼핑 특가지면 바로가기", self.src)
        self.assertIn("toss-land-chip", self.src)
        self.assertIn("state.tossLandingLinks = rawToss.landingLinks || [];", self.src)
        self.assertIn("renderTossLanding();", self.src)
        # v37: 슬림 1줄 바 — 항목별 짧은 라벨 + 초소형 서브 텍스트 + 포인트 컬러 톤 + 스크롤 힌트
        for token in ("TOSS_LAND_META", "toss-land-ico", "toss-land-sub", "toss-land-go",
                      "is-more", "매일 00시", "10배 보상", "새벽배송", "is-flash", "is-lowest",
                      "is-oasis", "is-beauty", "is-home"):
            self.assertIn(token, self.src, token)
        self.assertNotIn("toss-land-head", self.src, "v37: 머리 제목 1줄을 빼고 배너 높이를 낮춥니다")

    def test_toss_expired_deals_auto_hidden(self):
        self.assertIn("var hasTimedSale = mall === 'gmarket' || mall === 'toss';", self.src)
        self.assertIn("expiresAt: hasTimedSale ? expiresAt : '',", self.src)
        self.assertIn("deal.mall !== 'gmarket' && deal.mall !== 'toss'", self.src)
        self.assertIn("function pruneExpiredDeals()", self.src)

    def test_toss_best_section_and_badge(self):
        # v55: 🏆 토스 BEST 인기템 — 하루특가(토스 선착순특가)와 분리된 별도 섹션
        self.assertIn("title: '🏆 토스 BEST 인기템'", self.src)
        self.assertIn("key: 'tossbest'", self.src)
        self.assertIn("match: function (d) { return d.mall === 'toss' && d.isBest; }", self.src)
        self.assertIn("match: function (d) { return d.mall === 'toss' && !d.isBest; }", self.src)
        self.assertIn('if (deal.isBest) badges.push(\'<span class="badge badge-toss-best">BEST</span>\');', self.src)
        self.assertIn("isBest: isToss && Boolean(raw.isBest)", self.src)
        self.assertIn("bestDeals: Array.isArray(data.bestDeals) ? data.bestDeals : []", self.src)
        self.assertIn("state.tossBestDeals = tossBestDeals;", self.src)
        self.assertIn("state.allDeals = coupangDeals.concat(gmarketDeals).concat(tossDeals).concat(tossBestDeals);", self.src)
        self.assertIn("tossBestDeals: [],", self.src)
        # v55: 신선식품 품목 칩 (두부·콩나물·계란·버섯)
        self.assertIn("{ id: 'freshfood', row: 'category', label: '신선식품', match: function (d) { return hasItemCategory(d, '신선식품'); } }", self.src)
        self.assertIn("'신선식품': '🥬'", self.src)
        self.assertIn("freshfood: '🥬'", self.src)

    def test_existing_features_kept(self):
        self.assertIn("와우가?", self.src)
        self.assertIn("쿠폰가?", self.src)
        self.assertIn("G마켓 초특가", self.src)
        self.assertIn("30일 최저가", self.src)
        self.assertIn("HERO_TIERS", self.src)
        self.assertIn("mealmaster_hotdeal_likes", self.src)
        self.assertIn("mealmaster_hotdeal_favs_v1", self.src)
        self.assertIn("version: 'v56'", self.src)

    def test_sort_handles_null_price(self):
        self.assertIn("return ((a.price || Infinity) - (b.price || Infinity)) || (a.order - b.order);", self.src)


class TossHtmlCssTest(unittest.TestCase):
    def test_three_company_disclosure_top_and_footer(self):
        html = read(INDEX_PATH)
        self.assertEqual(html.count(DISCLOSURE_3), 2, "상단·하단 3사 대가성 문구")
        self.assertIn("토스쇼핑 특가", html)
        self.assertIn("토스쇼핑 쉐어링크 페이지에서 제공하는 정보", html)
        # 기존 요청 사항 유지
        self.assertIn("인플루언서 초특가딜", html)
        self.assertIn("쿠폰·멤버십 할인은 별도로 적용되어", html)
        self.assertNotIn("와우할인과 쿠폰은 별도로 적용되어", html)

    def test_toss_landing_container_exists(self):
        html = read(INDEX_PATH)
        self.assertIn('id="tossLanding"', html)
        self.assertIn('aria-label="토스쇼핑 특가지면 바로가기"', html)
        # v37: 검색창 바로 위(검색 입력·컨트롤 상자 안 첫 자식)
        self.assertLess(html.index('id="tossLanding"'), html.index('id="searchInput"'),
                        "토스 지면 배너는 검색창 위에 있어야 합니다")
        controls = html.split('<div class="controls">', 1)[1]
        self.assertEqual(controls.count('id="tossLanding"'), 1, "토스 지면 배너는 컨트롤 상자 안에 한 곳만")
        self.assertLess(controls.index('id="tossLanding"'), controls.index('class="search-box"'))

    def test_css_best_badge_and_v55_cache_busters(self):
        css = read(STYLE_PATH)
        self.assertIn(".badge-toss-best", css)
        html = read(INDEX_PATH)
        self.assertIn("style.css?v=56", html)
        self.assertIn("app.js?v=56", html)

    def test_css_defines_toss_styles(self):
        css = read(STYLE_PATH)
        for token in (".badge-mall.is-toss", ".badge-toss-flash", ".badge-nextday",
                      ".hero-tag.is-toss", ".chip.is-toss", ".chip.is-toss.is-active",
                      ".deal-price-toss", ".deal-rating", ".toss-landing", ".toss-land-chip",
                      ".toss-land-ico", ".toss-land-name", ".toss-land-sub", ".toss-land-go",
                      ".toss-land-chip.is-flash", ".toss-land-chip.is-lowest", ".toss-land-chip.is-oasis",
                      ".toss-land-chip.is-beauty", ".toss-land-chip.is-home", ".toss-landing.is-more::after"):
            self.assertIn(token, css, token)
        self.assertIn("#2b6bff", css)
        self.assertIn("#0064FF", css)
        self.assertIn("#1E88FF", css)
        # v37: 히어로 행(.hero-row)과 같은 높이·모서리·상하 패딩 (52px·14px·5px / ≥760 62px·16px·6px / ≤380 48px·12px·4px)
        self.assertIn(".toss-landing { position: relative; height: 52px;", css)
        self.assertRegex(css, r"\.toss-land-chip \{[^}]*height: 52px;[^}]*padding: 5px [^}]*border-radius: 14px;")
        self.assertRegex(css, r"\.toss-landing \{ height: 62px;[^}]*\}")
        self.assertRegex(css, r"\.toss-land-chip \{ height: 62px; padding: 6px [^}]*border-radius: 16px;")
        self.assertRegex(css, r"\.toss-landing \{ height: 48px; \}")
        self.assertRegex(css, r"\.toss-land-chip \{ height: 48px; padding: 4px [^}]*border-radius: 12px;")
        # 토스 상품 이미지는 크롭·가공하지 않고 원본 그대로 contain 노출
        self.assertIn(".deal-card.is-toss .deal-media img { object-fit: contain; }", css)
        self.assertIn(".deal-card.is-toss:hover .deal-media img { transform: none; }", css)
        # 기존 배지 스타일 유지
        for token in (".badge-rocket", ".badge-fresh", ".badge-lowest", ".badge-mall.is-gmarket"):
            self.assertIn(token, css)


try:
    import quickjs
except ImportError:  # pragma: no cover
    quickjs = None

# test_v43_frontend.py 와 같은 최소 DOM 하네스 — normalizeDeal 단위 검증용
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


class TossBestDealLogicTest(unittest.TestCase):
    """v55: bestDeals 가 앱 상태에서 하루특가와 구분되고 마감 필터에 걸리지 않는지 검증."""

    @classmethod
    def setUpClass(cls):
        if quickjs is None:
            raise unittest.SkipTest("quickjs not installed")
        cls.ctx = quickjs.Context()
        cls.ctx.eval(HARNESS)
        cls.ctx.eval(read(APP_JS_PATH))

    def _norm(self, raw, mall="toss"):
        js = "JSON.stringify(window.__hotdeal.normalizeDeal(%s, 0, %s))" % (json.dumps(raw), json.dumps(mall))
        return json.loads(self.ctx.eval(js))

    def test_best_deal_is_marked_and_never_expires(self):
        deal = self._norm({"id": "toss-best", "mall": "toss", "title": "시골두부 부침 찌개 겸용 번들, 300g, 2개",
                           "price": None, "isBest": True, "expiresAt": None, "category": "신선식품",
                           "rating": 5.0, "reviewCount": 329303, "isNextDay": False,
                           "affiliateUrl": "https://toss.shopping/_m/zGAL2IMr"})
        self.assertEqual(deal["mall"], "toss")
        self.assertIs(deal["isBest"], True)
        self.assertEqual(deal["price"], 0)
        self.assertEqual(deal["expiresAt"], "")
        self.assertEqual(deal["expiresTs"], 0)
        self.assertEqual(deal["category"], "신선식품")
        self.assertIs(deal["flashSale"], False)
        self.assertEqual(deal["url"], "https://toss.shopping/_m/zGAL2IMr")

    def test_hot_deal_and_other_mall_are_not_best(self):
        hot = self._norm({"id": "toss-hot", "mall": "toss", "title": "하루특가 상품", "price": None,
                          "expiresAt": "2027-01-02T23:59:59+09:00"})
        self.assertIs(hot["isBest"], False)
        self.assertGreater(hot["expiresTs"], 0)
        gmarket = self._norm({"id": "g-1", "mall": "gmarket", "title": "G마켓 상품", "price": 1000, "isBest": True}, "gmarket")
        self.assertIs(gmarket["isBest"], False)

    def test_unknown_category_falls_back(self):
        deal = self._norm({"id": "toss-x", "mall": "toss", "title": "상품", "price": None, "category": "없는카테고리"})
        self.assertEqual(deal["category"], "기타")


if __name__ == "__main__":
    unittest.main()
