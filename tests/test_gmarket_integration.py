#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G마켓 수동 엄선 특가 연동(v34) 테스트.

실행:  python3 -m unittest discover -s tests -v
확인 항목:
  · data/gmarket_deals.json 초기 스키마({updatedAt, deals}) · 딜 객체 필드 규격
  · 쿠팡 30분 자동 갱신 스크립트/워크플로가 gmarket_deals.json 을 쓰거나 커밋하지 않음(분리)
  · 쿠팡 수집 main() 실행 뒤에도 data/gmarket_deals.json 원본 그대로 유지
  · sw.js v34 캐시 · gmarket_deals.json 네트워크 우선 라우팅
  · app.js 문법(esprima) · G마켓 로딩/배지/만료 숨김/칩/모달/섹션/단가 연동
  · index.html 푸터 G마켓 안내 + 기존 쿠팡 파트너스 문구 유지
  · style.css G마켓 초록 배지·온라인 최저가·플래시세일·마감 시간·스타배송 스타일
"""

import importlib.util
import json
import os
import re
import unittest
from datetime import datetime
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_PATH = os.path.join(REPO_ROOT, "scripts", "fetch_coupang_deals.py")
GMARKET_PATH = os.path.join(REPO_ROOT, "data", "gmarket_deals.json")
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


def read(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def load_module():
    spec = importlib.util.spec_from_file_location("fetch_coupang_deals_gmarket_test", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GmarketDataFileTest(unittest.TestCase):
    def test_gmarket_deals_file_exists_and_is_valid_json(self):
        self.assertTrue(os.path.exists(GMARKET_PATH), "data/gmarket_deals.json 이 없습니다")
        data = json.loads(read(GMARKET_PATH))
        self.assertIsInstance(data, dict)
        self.assertIn("updatedAt", data)
        self.assertIsInstance(data["updatedAt"], str)
        self.assertRegex(data["updatedAt"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
        self.assertIsInstance(data.get("deals"), list)

    def test_gmarket_deal_entries_follow_schema(self):
        data = json.loads(read(GMARKET_PATH))
        seen_ids = set()
        for deal in data["deals"]:
            self.assertIsInstance(deal, dict)
            for key in ("id", "mall", "title", "price", "affiliateUrl", "category"):
                self.assertIn(key, deal, "딜에 %s 필드가 없습니다: %r" % (key, deal))
            self.assertTrue(str(deal["id"]).strip())
            self.assertNotIn(deal["id"], seen_ids, "중복 id: %s" % deal["id"])
            seen_ids.add(deal["id"])
            self.assertEqual(deal["mall"], "gmarket")
            self.assertTrue(str(deal["title"]).strip())
            self.assertIsInstance(deal["price"], int)
            self.assertGreater(deal["price"], 0)
            self.assertIn(deal["category"], ITEM_CATEGORIES)
            self.assertRegex(deal["affiliateUrl"], r"^https?://")
            # 선택 필드 타입 검증(있을 때만)
            for bool_key in ("isStarDelivery", "isFreeShipping", "onlineLowest", "flashSale"):
                if bool_key in deal:
                    self.assertIsInstance(deal[bool_key], bool, bool_key)
            if deal.get("expiresAt") is not None:
                self.assertRegex(deal["expiresAt"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
                self.assertIn("+09:00", deal["expiresAt"])
            if "unitPriceText" in deal:
                self.assertIsInstance(deal["unitPriceText"], str)
            if "createdAt" in deal:
                self.assertRegex(deal["createdAt"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")

    def test_readme_documents_gmarket_schema(self):
        text = read(README_PATH)
        self.assertIn("data/gmarket_deals.json", text)
        for key in ("unitPriceText", "isStarDelivery", "isFreeShipping", "onlineLowest",
                    "flashSale", "expiresAt", "discountRate", "originalPrice", "affiliateUrl"):
            self.assertIn(key, text)


class GmarketIsolationTest(unittest.TestCase):
    def test_coupang_script_tracks_gmarket_price_history_with_namespaced_keys(self):
        script = read(SCRIPT_PATH)
        # v40: 쿠팡 수집 스크립트가 G마켓 딜의 30일 최저가를 추적한다
        self.assertIn('os.path.join(REPO_ROOT, "data", "gmarket_deals.json")', script)
        self.assertIn("def update_gmarket_price_history", script)
        self.assertIn('GMARKET_HISTORY_PREFIX = "gmarket:"', script)
        # 토스 파일은 여전히 읽기 전용
        for line in script.splitlines():
            if "toss_deals" in line.lower():
                for bad in ("write_json_atomic", "save_", "os.replace", ".tmp", '"w"', "'w'", "write("):
                    self.assertNotIn(bad, line.lower(), "%s: %r" % (bad, line))

    def test_workflow_commits_coupang_files_and_never_toss(self):
        workflow = read(WORKFLOW_PATH)
        self.assertNotIn("toss", workflow.lower())
        add_lines = [line for line in workflow.splitlines() if "git add" in line]
        self.assertTrue(add_lines)
        for line in add_lines:
            self.assertIn("data/deals.json", line)
            self.assertIn("data/price_history.json", line)

    def test_coupang_main_run_updates_only_gmarket_tracking_flags(self):
        mod = load_module()
        import tempfile
        tmpdir = tempfile.mkdtemp(prefix="hotdeal-gm-test-")
        mod.DEALS_PATH = os.path.join(tmpdir, "deals.json")
        mod.SENT_TELEGRAM_PATH = os.path.join(tmpdir, "sent_telegram.json")
        mod.PRICE_HISTORY_PATH = mod.Path(os.path.join(tmpdir, "price_history.json"))
        # 실제 레포 파일 동시 수정과 무관하게 검증: 임시 복사본으로 경로를 고정한다
        temp_gmarket = os.path.join(tmpdir, "gmarket_deals.json")
        with open(temp_gmarket, "w", encoding="utf-8") as handle:
            handle.write(read(GMARKET_PATH))
        mod.GMARKET_DEALS_PATH = temp_gmarket
        # v36: 토스 특가 파일도 임시 경로로 격리(테스트에서는 없는 파일)
        mod.TOSS_DEALS_PATH = os.path.join(tmpdir, "toss_deals.json")
        before = read(temp_gmarket)
        mod.time.sleep = lambda seconds: None

        fixed = datetime(2026, 12, 31, 14, 0, 0, tzinfo=mod.KST)

        def fake_kst_now(now=None):
            if now is None:
                return fixed
            if now.tzinfo is None:
                now = now.replace(tzinfo=mod.KST)
            return now.astimezone(mod.KST)

        item = {
            "productId": "gm-test-1",
            "productName": "테스트 상품",
            "productPrice": 9900,
            "productImage": "https://img.example.com/1.jpg",
            "productUrl": "https://link.coupang.com/re/AFFSDP?pageKey=gm-test-1",
            "isRocket": True,
            "isFreeShipping": False,
        }
        env = {
            "COUPANG_ACCESS_KEY": "test-access",
            "COUPANG_SECRET_KEY": "test-secret",
            "SUB_ID": "mealmaster_hotdeal",
        }

        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(mod, "kst_now", side_effect=fake_kst_now), \
                mock.patch.object(mod, "request_goldbox",
                                  return_value={"rCode": 0, "rMessage": "", "data": [item]}), \
                mock.patch.object(mod, "request_search",
                                  return_value={"rCode": 0, "rMessage": "",
                                                "data": {"landingUrl": "", "productData": []}}), \
                mock.patch.object(mod, "telegram_api_call", return_value={"ok": True}):
            code = mod.main()

        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(mod.DEALS_PATH))
        # G마켓 파일은 이제 30일 최저가 추적 필드만 추가되고, 기존 40개 항목·other 필드는 그대로 보존된다
        before_data = json.loads(before)
        after_data = json.loads(read(temp_gmarket))
        self.assertEqual(after_data.get("updatedAt"), before_data.get("updatedAt"))
        self.assertEqual(len(after_data["deals"]), len(before_data["deals"]))
        tracking_fields = ("isLowest30d", "prevPrice", "priceDropPct")
        for old_deal, new_deal in zip(before_data["deals"], after_data["deals"]):
            stripped_old = {k: v for k, v in old_deal.items() if k not in tracking_fields}
            stripped_new = {k: v for k, v in new_deal.items() if k not in tracking_fields}
            self.assertEqual(stripped_new, stripped_old)
            self.assertIsInstance(new_deal.get("isLowest30d"), bool)
        self.assertEqual(len(after_data["deals"]), 40)
        # price_history.json 에는 gmarket:<id> 키와 기존 쿠팡 키가 함께 저장된다
        with open(mod.PRICE_HISTORY_PATH, "r", encoding="utf-8") as handle:
            history = json.load(handle)
        self.assertIn("gm-test-1", history["products"])
        gmarket_keys = [k for k in history["products"] if k.startswith("gmarket:")]
        self.assertEqual(len(gmarket_keys), 40)
        self.assertIn("gmarket:" + before_data["deals"][0]["id"], history["products"])


class GmarketServiceWorkerTest(unittest.TestCase):
    def test_cache_version_is_v43(self):
        sw = read(SW_JS_PATH)
        self.assertIn("mealmaster-hotdeal-v43", sw)
        self.assertNotIn("mealmaster-hotdeal-v40", sw)
        self.assertIn("v43", sw)

    def test_gmarket_feed_is_network_first(self):
        sw = read(SW_JS_PATH)
        self.assertIn("url.pathname.indexOf('/data/gmarket_deals.json') !== -1", sw)
        # deals.json · config.json 과 같은 네트워크 우선 분기 안에 있어야 한다
        branch = sw.split("if (url.pathname.indexOf('/data/deals.json') !== -1", 1)[1].split("return;", 1)[0]
        self.assertIn("/data/gmarket_deals.json", branch)
        self.assertIn("cache: 'no-store'", branch)
        self.assertIn("caches.match(request)", branch)

    def test_sw_parses_with_esprima(self):
        try:
            import esprima
        except ImportError:
            self.skipTest("esprima not installed")
        esprima.parseScript(read(SW_JS_PATH))


class GmarketAppJsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = read(APP_JS_PATH)

    def test_app_js_parses_with_esprima(self):
        try:
            import esprima
        except ImportError:
            self.skipTest("esprima not installed")
        esprima.parseScript(self.src)

    def test_loads_separate_gmarket_feed(self):
        self.assertIn("var GMARKET_DEALS_URL = 'data/gmarket_deals.json';", self.src)
        self.assertIn("fetchGmarketDeals", self.src)
        self.assertIn("extractRawDeals", self.src)
        # gmarket 파일 로딩 실패는 쿠팡 딜을 막지 않는다
        self.assertIn(".catch(function () { return []; });", self.src)

    def test_gmarket_fields_are_normalized(self):
        for token in ("raw.onlineLowest", "raw.flashSale", "raw.isStarDelivery",
                      "raw.isFreeShipping", "raw.unitPriceText", "raw.expiresAt",
                      "raw.affiliateUrl", "raw.imageUrl", "raw.originalPrice",
                      "raw.discountRate", "raw.rating", "raw.reviewCount", "raw.createdAt"):
            self.assertIn(token, self.src, token)
        self.assertIn("mall: mall", self.src)
        self.assertIn("mall === 'gmarket'", self.src)

    def test_gmarket_badges_and_promo_chips(self):
        # 초록 G마켓 배지 · 온라인 최저가(빨강) · 플래시세일(파랑) · 마감 남은 시간
        self.assertIn('badge-mall is-gmarket">G마켓', self.src)
        self.assertIn('badge badge-online">온라인 최저가', self.src)
        self.assertIn('badge badge-flash">플래시세일', self.src)
        self.assertIn('badge badge-time">⏰ ', self.src)
        # G마켓 카드는 와우가?/쿠폰가? 대신 쿠폰가 배지·스타배송
        self.assertIn('wow-chip is-star">스타배송', self.src)
        self.assertIn("if (deal.mall === 'gmarket')", self.src)
        # 히어로 배지·CTA (남은 시간은 히어로 CTA 알약에 표시)
        self.assertIn("heroTagsHtml", self.src)
        self.assertIn('hero-tag is-gmarket">G마켓', self.src)
        self.assertIn('hero-tag is-online">온라인 최저가', self.src)
        self.assertIn('hero-tag is-flash">플래시세일', self.src)
        self.assertIn("'⏰ ' + remaining", self.src)
        self.assertIn("heroCtaText", self.src)

    def test_remaining_time_texts(self):
        self.assertIn("'곧 마감'", self.src)
        self.assertIn("'분 남음'", self.src)
        self.assertIn("'시간 남음'", self.src)
        self.assertIn("'일 남음'", self.src)
        self.assertIn("formatRemaining", self.src)

    def test_expired_gmarket_deals_auto_hidden(self):
        self.assertIn("function isDealExpired(deal, now)", self.src)
        self.assertIn("function filterActiveDeals(list, now)", self.src)
        self.assertIn("state.deals = filterActiveDeals(state.allDeals);", self.src)
        self.assertIn("function pruneExpiredDeals()", self.src)
        self.assertIn("setInterval(pruneExpiredDeals, 30000);", self.src)
        # 만료 재검사 때 카테고리 모달도 갱신
        self.assertIn("els.modalBody.innerHTML = sectionModalHtml();", self.src)

    def test_gmarket_chip_in_filter_row_and_category_modal(self):
        self.assertRegex(self.src,
                         r"\{\s*id:\s*'gmarket',\s*row:\s*'filter',\s*label:\s*'G마켓'")
        self.assertIn("return d.mall === 'gmarket';", self.src)
        self.assertIn("if (cat.id === 'gmarket' && count < 1) return;", self.src)
        # 0개 칩 자동 숨김 로직(기존) 유지
        self.assertIn("cat.id === 'all' || cat.label === state.category", self.src)

    def test_gmarket_top_section_and_hero_priority(self):
        self.assertIn("title: 'G마켓 초특가'", self.src)
        self.assertIn("d.mall === 'gmarket' && (d.flashSale || d.onlineLowest)", self.src)
        self.assertIn("function hotPriority(deal)", self.src)
        self.assertIn("(hotPriority(b) - hotPriority(a))", self.src)

    def test_gmarket_item_categories_supported(self):
        self.assertIn("function hasItemCategory(deal, label)", self.src)
        for label in ("'육류·닭'", "'수산물'", "'밀키트·간편식'", "'라면·간식'", "'생수·음료'", "'생활잡화'"):
            self.assertIn(label, self.src)
        self.assertIn("category === '생수·음료'", self.src)

    def test_unit_price_manual_text_and_mixed_volume(self):
        # v36: 가격 미노출 토스(hiddenPrice)는 단가 계산을 생략하고, G마켓 unitPriceText 우선은 그대로
        self.assertIn("(deal.mall === 'gmarket' && deal.unitPriceText) || (hiddenPrice ? '' : computeUnitPrice", self.src)
        self.assertIn("comboRe", self.src)
        self.assertIn("100ml당 ' + mixedPer100ml", self.src)
        self.assertIn("100g당 ' + mixedPer100g", self.src)

    def test_existing_v33_features_kept(self):
        # 기존 쿠팡 기능 회귀 방지
        self.assertIn("와우가?", self.src)
        self.assertIn("쿠폰가?", self.src)
        self.assertIn("badge-lowest", self.src)
        self.assertIn("30일 최저가", self.src)
        self.assertIn("HERO_TIERS", self.src)
        self.assertIn("renderChipRow(els.filterChips, 'filter', q)", self.src)
        self.assertIn("renderChipRow(els.categoryRow, 'category', q)", self.src)
        self.assertIn("mealmaster_hotdeal_likes", self.src)
        self.assertIn("telegramChannelHtml", self.src)
        self.assertIn("deferredInstallPrompt", self.src)
        self.assertIn("prune", self.src.lower())

    def test_version_marker_is_v43(self):
        self.assertIn("version: 'v43'", self.src)


class GmarketHtmlCssTest(unittest.TestCase):
    def test_footer_mentions_gmarket_and_keeps_coupang_disclosure(self):
        html = read(INDEX_PATH)
        self.assertIn("G마켓 엄선 특가", html)
        self.assertIn("G마켓 특가는 식단선생이 직접 골라 올린 엄선 핫딜", html)
        # v36: 쿠팡 파트너스 · G마켓 큐레이터 · 토스쇼핑 쉐어링크 3사 대가성 문구 (상단·하단)
        disclosure = "이 페이지는 쿠팡 파트너스 · G마켓 큐레이터 · 토스쇼핑 쉐어링크 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
        self.assertEqual(html.count(disclosure), 2)
        # 기존 요청 사항 유지
        self.assertIn("인플루언서 초특가딜", html)
        self.assertIn("쿠폰·멤버십 할인은 각 쇼핑몰 결제 시", html)
        self.assertNotIn("와우할인과 쿠폰은 별도로 적용되어", html)

    def test_css_defines_gmarket_badges(self):
        css = read(STYLE_PATH)
        self.assertIn(".badge-mall.is-gmarket", css)
        self.assertIn("#00a651", css)
        self.assertIn(".badge-online", css)
        self.assertIn(".badge-flash", css)
        self.assertIn(".badge-time", css)
        self.assertIn(".wow-chip.is-star", css)
        self.assertIn(".hero-tag.is-gmarket", css)
        self.assertIn(".hero-tag.is-online", css)
        self.assertIn(".hero-tag.is-flash", css)
        # 기존 배지 스타일 유지
        for token in (".badge-rocket", ".badge-fresh", ".badge-lowest", ".wow-chip.is-coupon"):
            self.assertIn(token, css)


if __name__ == "__main__":
    unittest.main()
