#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v41 전환율 기능 테스트 — KST 자정 마감 카운트다운 · 단위 단가 파싱/오탐 방지 · URL 쿼리 직링크."""

import importlib.util
import json
import os
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_JS = os.path.join(REPO_ROOT, "app.js")
SW_JS = os.path.join(REPO_ROOT, "sw.js")
STYLE_CSS = os.path.join(REPO_ROOT, "style.css")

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
  var session = JSON.parse(globalThis.__TEST_SESSION_JSON || '{}');
  globalThis.localStorage = {
    getItem: function (k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; },
    setItem: function (k, v) { store[k] = String(v); },
    removeItem: function (k) { delete store[k]; }
  };
  globalThis.sessionStorage = {
    getItem: function (k) { return Object.prototype.hasOwnProperty.call(session, k) ? session[k] : null; },
    setItem: function (k, v) { session[k] = String(v); },
    removeItem: function (k) { delete session[k]; }
  };
  globalThis.__testSession = session;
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
  globalThis.location = { search: globalThis.__TEST_SEARCH || '', href: 'https://example.test/mealmaster-hotdeal/', pathname: '/mealmaster-hotdeal/', hash: '' };
  globalThis.window.location = globalThis.location;
  globalThis.history = { replaceState: function (a, b, url) { globalThis.__lastUrl = url; } };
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


def run_app(search="", session=None):
    if quickjs is None:
        raise unittest.SkipTest("quickjs not installed")
    ctx = quickjs.Context()
    ctx.eval("var __TEST_SEARCH = %s;" % json.dumps(search))
    ctx.eval("var __TEST_SESSION_JSON = %s;" % json.dumps(json.dumps(session or {})))
    ctx.eval(HARNESS)
    ctx.eval(read(APP_JS))
    return ctx


def js(ctx, expr):
    result = ctx.eval(expr)
    return json.loads(result) if isinstance(result, str) and (result.startswith("{") or result.startswith("[")) else result


class MidnightCountdownTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = run_app()

    def js_str(self, expr):
        return self.ctx.eval(expr)

    def test_remaining_ms_always_kst_regardless_of_local_timezone(self):
        # 2027-01-01 15:00:00 KST = 06:00:00 UTC → 자정까지 9시간
        self.assertEqual(
            self.ctx.eval("window.__hotdeal.kstMidnightRemainingMs(Date.UTC(2027,0,1,6,0,0))"),
            9 * 3600 * 1000,
        )
        # 2027-01-01 23:59:30 KST = 14:59:30 UTC → 30초
        self.assertEqual(
            self.ctx.eval("window.__hotdeal.kstMidnightRemainingMs(Date.UTC(2027,0,1,14,59,30))"),
            30000,
        )

    def test_countdown_format_hh_mm_ss(self):
        self.assertEqual(
            self.ctx.eval("window.__hotdeal.formatMidnightCountdown(Date.UTC(2027,0,1,6,0,0))"),
            "09:00:00",
        )
        self.assertEqual(
            self.ctx.eval("window.__hotdeal.formatMidnightCountdown(Date.UTC(2027,0,1,14,59,30))"),
            "00:00:30",
        )
        self.assertEqual(
            self.ctx.eval("window.__hotdeal.formatMidnightCountdown(Date.UTC(2027,0,1,14,59,59))"),
            "00:00:01",
        )
        # 정확히 KST 00:00:00 은 다음 자정까지 하루 → 23:59:59 로 보정
        self.assertEqual(
            self.ctx.eval("window.__hotdeal.formatMidnightCountdown(Date.UTC(2027,0,1,15,0,0))"),
            "23:59:59",
        )

    def test_kst_midnight_timestamp_detection(self):
        self.assertTrue(self.ctx.eval("window.__hotdeal.isKstMidnightTimestamp(Date.parse('2027-01-01T23:59:59+09:00'))"))
        self.assertFalse(self.ctx.eval("window.__hotdeal.isKstMidnightTimestamp(Date.parse('2027-01-01T22:00:00+09:00'))"))
        self.assertFalse(self.ctx.eval("window.__hotdeal.isKstMidnightTimestamp(0)"))

    def test_countdown_rendering_contract_static(self):
        app = read(APP_JS)
        self.assertIn("⏰ 오늘 특가 마감까지 ", app)
        self.assertIn("</b> 남음</span>", app)
        self.assertIn("data-midnight-countdown", app)
        self.assertIn("function isMidnightDeadlineDeal(deal)", app)
        self.assertIn("if (isGoldbox(deal)) return true;", app)
        self.assertIn("setInterval(function () { updateMidnightCountdowns(); }, 1000);", app)
        css = read(STYLE_CSS)
        for token in (".midnight-chip", ".midnight-chip b", ".hero-midnight-row", ".sec-right"):
            self.assertIn(token, css, token)


class UnitPriceLabelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = run_app()

    def label(self, title, price):
        expr = "window.__hotdeal.computeUnitPriceLabel(%s, %s)" % (json.dumps(title), json.dumps(price))
        return self.ctx.eval(expr)

    def test_weight_100g(self):
        self.assertEqual(self.label("국내산 한우 1kg", 11700), "100g당 1,170원")
        self.assertEqual(self.label("사과 500g 2개", 11700), "100g당 1,170원")
        self.assertEqual(self.label("닭가슴살 500g", 5000), "100g당 1,000원")

    def test_liquid_per_container_and_100ml(self):
        self.assertEqual(self.label("생수 2L 30병", 13290), "1병당 443원")
        self.assertEqual(self.label("생수 2L", 13290), "100ml당 665원")
        self.assertEqual(self.label("우유 200ml 24개", 14400), "1개당 600원")
        self.assertEqual(self.label("순창샘물 생수 무라벨, 24개, 1L", 9960), "1개당 415원")
        self.assertEqual(self.label("소갈비탕 600g x 4팩(총 2.4kg)", 20590), "100g당 858원")
        self.assertEqual(self.label("고등어 700g 2봉 총 1.4kg", 40800), "100g당 2,914원")

    def test_quantity_bundles(self):
        self.assertEqual(self.label("행주 100매", 9900), "1매당 99원")
        self.assertEqual(self.label("탄산음료 30캔", 21000), "1캔당 700원")
        self.assertEqual(self.label("라면 10개입", 9000), "1개당 900원")
        self.assertEqual(self.label("간식 3팩", 12000), "1팩당 4,000원")
        self.assertEqual(self.label("두루마리 30롤", 15000), "1롤당 500원")
        self.assertEqual(self.label("기프트 2세트", 20000), "1세트당 10,000원")
        self.assertEqual(self.label("두부 1개", 3000), "")

    def test_ambiguous_titles_are_not_shown(self):
        for title, price in [
            ("혼합세트 외 17종 택1", 11700),
            ("생수 500ml 1+1", 10000),
            ("가방 1+1 1kg", 20000),
            ("생수 2L 300병", 99999),
            ("사과 500g 250개", 20000),
            ("에어프라이어 5.5L", 82560),
            ("가습기 2L", 30000),
            ("모니터 27인치 1kg", 200000),
            ("랜덤 발송 500g 2개", 10000),
            ("생수 2L 옵션 선택", 10000),
            ("한돈 목살 1kg /2kg이상 구매시 무료배송", 18400),
            ("통삼겹 1kg 4kg 구매 시 할인", 16720),
            ("고등어 70-100g 10팩", 21550),
        ]:
            self.assertEqual(self.label(title, price), "", title)

    def test_wired_into_card_rendering(self):
        app = read(APP_JS)
        self.assertIn("function computeUnitPriceLabel(title, price)", app)
        self.assertIn("computeUnitPriceLabel(deal.title, deal.price)", app)


class UrlQueryParamsTest(unittest.TestCase):
    def test_parse_query_string(self):
        ctx = run_app()
        parsed = json.loads(ctx.eval(
            "JSON.stringify(window.__hotdeal.parseQueryString('?q=%EB%91%90%EC%9C%A0%EC%A0%9C%EC%A1%B0%EA%B8%B0&mall=coupang&filter=lowest30d,free&src=tg'))"))
        self.assertEqual(parsed["q"], "두유제조기")
        self.assertEqual(parsed["mall"], "coupang")
        self.assertEqual(parsed["filter"], "lowest30d,free")
        self.assertEqual(parsed["src"], "tg")
        parsed = json.loads(ctx.eval(
            "JSON.stringify(window.__hotdeal.parseQueryString('?q=a+b&utm_source=shorts'))"))
        self.assertEqual(parsed["q"], "a b")
        self.assertEqual(parsed["src"], "shorts")
        # 깨진 인코딩도 예외 없이 빈 값
        parsed = json.loads(ctx.eval(
            "JSON.stringify(window.__hotdeal.parseQueryString('?q=%E0%A4%A&mall=bad'))"))
        self.assertEqual(parsed["q"], "")
        self.assertEqual(parsed["mall"], "bad")

    def test_apply_q_mall_filter_src_on_load(self):
        ctx = run_app("?q=두유제조기&mall=coupang&filter=lowest30d,free&src=tg")
        state = json.loads(ctx.eval("JSON.stringify(window.__hotdeal.getQueryState())"))
        self.assertEqual(state["query"], "두유제조기")
        self.assertEqual(state["category"], "전체")
        self.assertEqual(state["mallFilter"], "coupang")
        self.assertTrue(state["quick"]["lowest"])
        self.assertTrue(state["quick"]["free"])
        self.assertFalse(state["quick"]["online"])
        self.assertFalse(state["quick"]["fav"])
        self.assertEqual(state["src"], "tg")
        # 검색창 자동 입력
        self.assertEqual(ctx.eval("__testEls.searchInput.value"), "두유제조기")
        # 유입 출처를 sessionStorage 에 안전 기록
        self.assertEqual(ctx.eval("__testSession['mealmaster_hotdeal_src_v1']"), "tg")

    def test_apply_mall_gmarket_and_toss(self):
        ctx = run_app("?mall=gmarket")
        state = json.loads(ctx.eval("JSON.stringify(window.__hotdeal.getQueryState())"))
        self.assertEqual(state["category"], "G마켓")
        self.assertEqual(state["mallFilter"], "")
        ctx = run_app("?mall=toss&filter=online")
        state = json.loads(ctx.eval("JSON.stringify(window.__hotdeal.getQueryState())"))
        self.assertEqual(state["category"], "토스")
        self.assertTrue(state["quick"]["online"])

    def test_session_source_is_reused_and_sanitized(self):
        ctx = run_app("", session={"mealmaster_hotdeal_src_v1": "blog"})
        state = json.loads(ctx.eval("JSON.stringify(window.__hotdeal.getQueryState())"))
        self.assertEqual(state["src"], "blog")
        ctx = run_app("?src=%3Cscript%3E")
        state = json.loads(ctx.eval("JSON.stringify(window.__hotdeal.getQueryState())"))
        self.assertEqual(state["src"], "")

    def test_share_uses_clean_affiliate_url_without_page_query(self):
        app = read(APP_JS)
        share_block = app.split("function shareDeal(id)", 1)[1].split("function renderSortBar", 1)[0]
        self.assertIn("validHttpUrl(deal.url)", share_block)
        self.assertNotIn("window.location.search", share_block)
        self.assertNotIn("state.query", share_block)
        self.assertNotIn("state.quick", share_block)
        self.assertIn("syncUrlParams", app)
        self.assertIn("?q=", app)
        self.assertIn("?mall=", app)
        self.assertIn("?filter=", app)
        # 외부 추적 스크립트(GA4 등) 없음
        html = read(os.path.join(REPO_ROOT, "index.html"))
        self.assertNotIn("googletagmanager", html)
        self.assertNotIn("gtag(", html)
        self.assertNotIn("googletagmanager", app)
        self.assertNotIn("gtag(", app)


if __name__ == "__main__":
    unittest.main()
