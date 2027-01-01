#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v40 프런트엔드 정적·로직 검사 — 상품 공유(링크 복사) · 찜(favs_v1) · 빠른 필터 칩."""

import json
import os
import re
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_JS = os.path.join(REPO_ROOT, "app.js")
STYLE_CSS = os.path.join(REPO_ROOT, "style.css")
INDEX_HTML = os.path.join(REPO_ROOT, "index.html")
SW_JS = os.path.join(REPO_ROOT, "sw.js")
GMARKET_JSON = os.path.join(REPO_ROOT, "data", "gmarket_deals.json")
HISTORY_JSON = os.path.join(REPO_ROOT, "data", "price_history.json")


def read(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


class V40FrontendTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = read(APP_JS)
        cls.css = read(STYLE_CSS)
        cls.html = read(INDEX_HTML)
        cls.sw = read(SW_JS)

    # ---- 캐시 버전 ----
    def test_service_worker_cache_v43(self):
        self.assertIn("var CACHE_NAME = 'mealmaster-hotdeal-v52';", self.sw)
        self.assertNotIn("mealmaster-hotdeal-v40", self.sw)
        self.assertIn("v52", self.sw)

    # ---- 찜(북마크) ----
    def test_fav_storage_keys_and_toggle(self):
        self.assertIn("var FAVS_STORAGE_KEY = 'mealmaster_hotdeal_favs_v1';", self.app)
        self.assertIn("window.localStorage.setItem(FAVS_STORAGE_KEY, serialized);", self.app)
        self.assertIn("window.localStorage.setItem(LIKES_STORAGE_KEY, serialized);", self.app)
        self.assertIn("[FAVS_STORAGE_KEY, LIKES_STORAGE_KEY].forEach", self.app)
        self.assertIn("function toggleLike(id)", self.app)
        self.assertIn("data-like-id=", self.app)
        self.assertIn("'♡'", self.app)
        self.assertIn("aria-label=", self.app)

    def test_fav_quick_chip_counts_dynamically(self):
        self.assertIn("❤️ 찜 (' + likeCount() + ')", self.app)
        self.assertIn("data-quick=\"fav\"", self.html)
        self.assertIn("❤️ 찜 (0)", self.html)

    # ---- 공유/링크 복사 ----
    def test_share_button_and_web_share(self):
        self.assertIn("data-share-id=", self.app)
        self.assertIn('class="share-btn"', self.app)
        self.assertIn("function shareDeal(id)", self.app)
        self.assertIn("navigator.share(payload)", self.app)
        self.assertIn("title: deal.title,", self.app)
        self.assertIn("text: dealShareText(deal),", self.app)
        self.assertIn("url: url", self.app)
        self.assertIn("function dealShareText(deal)", self.app)
        self.assertIn("formatPrice(deal.price)", self.app)
        self.assertIn("validHttpUrl(deal.url)", self.app)

    def test_share_clipboard_fallback_and_toast(self):
        self.assertIn("navigator.clipboard", self.app)
        self.assertIn("navigator.clipboard.writeText", self.app)
        self.assertIn("document.execCommand('copy')", self.app)
        self.assertIn("function copyTextToClipboard(text)", self.app)
        self.assertIn("function fallbackCopyText(text)", self.app)
        self.assertIn("링크를 복사했어요!", self.app)
        self.assertIn("function showToast(message)", self.app)
        self.assertIn("id=\"toast\"", self.html)
        self.assertIn(".toast", self.css)
        self.assertIn(".toast.is-show", self.css)

    def test_share_and_like_clicks_block_link_navigation(self):
        block = self.app.split("var shareBtn = e.target", 1)[1].split("toggleLike(btn.getAttribute", 1)[0]
        self.assertIn("e.preventDefault();", block)
        self.assertIn("e.stopPropagation();", block)
        self.assertIn("shareDeal(shareBtn.getAttribute('data-share-id'))", block)
        self.assertIn(".like-btn", self.app)

    def test_share_button_css_compact_and_touch_friendly(self):
        share_rule = self.css.split(".share-btn {", 1)[1].split("}", 1)[0]
        self.assertIn("position: absolute;", share_rule)
        self.assertIn("height: 22px;", share_rule)
        self.assertIn("z-index: 3;", share_rule)

    # ---- 빠른 필터 칩 ----
    def test_quick_filter_chips_in_html(self):
        self.assertIn('id="quickFilters"', self.html)
        for token in ('data-quick="lowest"', 'data-quick="free"',
                      'data-quick="online"', 'data-quick="fav"',
                      'id="quickClear"', '📉 30일 최저가', '🚚 무료배송',
                      '🔥 온라인 최저가', '❤️ 찜 (0)', '필터 해제'):
            self.assertIn(token, self.html, token)
        # 검색창 아래, 기존 칩 영역 근처
        self.assertLess(self.html.index('id="searchInput"'), self.html.index('id="quickFilters"'))
        self.assertLess(self.html.index('id="quickFilters"'), self.html.index('id="categoryChips"'))

    def test_quick_filter_logic_and_and_combination(self):
        self.assertIn("var QUICK_FILTERS = [", self.app)
        self.assertIn("id: 'lowest'", self.app)
        self.assertIn("Boolean(d.isLowest30d)", self.app)
        self.assertIn("id: 'free'", self.app)
        self.assertIn("Boolean(d.isFreeShipping)", self.app)
        self.assertIn("id: 'online'", self.app)
        self.assertIn("Boolean(d.onlineLowest)", self.app)
        self.assertIn("id: 'fav'", self.app)
        self.assertIn("Boolean(state.likes[d.id])", self.app)
        self.assertIn("function matchesQuickFilters(deal)", self.app)
        self.assertIn("if (state.quick[f.id] && !f.match(deal)) return false;", self.app)
        self.assertIn("matchesCategory(d, state.category) && matchesMallFilter(d) && matchesQuickFilters(d) && matchesQuery(d, q)", self.app)
        self.assertIn("hasActiveQuickFilters()", self.app)
        self.assertIn("function isFiltering()", self.app)
        self.assertRegex(self.app, r"function isFiltering\(\) \{\s*return state\.query\.trim\(\)\.length > 0 \|\| state\.category !== '전체' \|\| hasActiveQuickFilters\(\) \|\| Boolean\(state\.mallFilter\);")

    def test_quick_filter_toggle_and_clear_all(self):
        self.assertIn("function clearQuickFilters()", self.app)
        self.assertIn("state.quick[id] = !state.quick[id];", self.app)
        self.assertIn("function renderQuickFilters()", self.app)
        self.assertIn("btn.setAttribute('aria-pressed', active ? 'true' : 'false');", self.app)
        self.assertIn("els.quickClear.hidden = !hasActiveQuickFilters();", self.app)
        self.assertIn("els.quickFilters.addEventListener('click'", self.app)
        self.assertIn("clearBtn = e.target.closest('#quickClear')", self.app)

    def test_free_shipping_normalized_for_all_malls(self):
        self.assertIn("raw.isFreeShipping != null ? raw.isFreeShipping : (raw.free_shipping != null ? raw.free_shipping : raw.is_free_shipping)", self.app)

    def test_quick_filter_css_horizontal_scroll_and_active(self):
        for token in (".quick-filters", ".quick-row", ".quick-chip", ".quick-chip.is-active",
                      ".quick-clear", "overflow-x: auto;", ".quick-row::-webkit-scrollbar"):
            self.assertIn(token, self.css, token)

    def test_app_version_marker_v43(self):
        self.assertIn("version: 'v52'", self.app)
        self.assertNotIn("version: 'v42'", self.app)
        self.assertNotIn("version: 'v40'", self.app)

    def test_app_and_sw_parse_with_esprima(self):
        try:
            import esprima
        except ImportError:
            self.skipTest("esprima not installed")
        esprima.parseScript(self.app)
        esprima.parseScript(self.sw)

    # ---- G마켓 30일 최저가 데이터(B감) ----
    def test_gmarket_data_records_is_lowest30d_and_history_namespace(self):
        gmarket = json.loads(read(GMARKET_JSON))
        self.assertEqual(len(gmarket["deals"]), 40)
        for deal in gmarket["deals"]:
            self.assertIsInstance(deal.get("isLowest30d"), bool, deal.get("id"))
        history = json.loads(read(HISTORY_JSON))
        gm_keys = [k for k in history["products"] if k.startswith("gmarket:")]
        self.assertEqual(len(gm_keys), 40)
        for deal in gmarket["deals"]:
            self.assertIn("gmarket:" + deal["id"], history["products"])
        meta = history.get("_meta", {})
        self.assertIn("sentGmarketIds", meta)
        self.assertIn("sentTossIds", meta)


if __name__ == "__main__":
    unittest.main()
