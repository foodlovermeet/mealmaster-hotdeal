#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fetch_coupang_deals.py 로컬 단위 테스트 (mock 응답, 네트워크 없음).

실행:  python3 -m unittest discover -s tests -v
확인 항목: 5,000원 필터 · 중복 제거(골드박스 우선) · 로켓배송 우선 ·
          키워드별 round-robin · 최대 60개 · 부분 실패(429 등) 방어 ·
          옛 워크플로 env(MIN_PRICE/MAX_DEALS) 무시 · 부분 실패 시 골드박스 보존 ·
          텔레그램 자동 알림(환경변수 가드·신규 딜만·최대 5개·실패 방어·캡션) ·
          30일 가격 히스토리 시드·30일/60일 정리·동일 가격(하락 없음)·
          실제 하락(prevPrice/priceDropPct/isLowest30d)·하락 배지 캡션 ·
          v26: 야간 무음(disable_notification KST 22~08시)·아침 8시 TOP 5 묶음 1일 1회
          (_meta.morningDigestDate)·캡션 확인 시각·제휴 문구
"""

import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_PATH = os.path.join(REPO_ROOT, "scripts", "fetch_coupang_deals.py")


def load_module():
    spec = importlib.util.spec_from_file_location("fetch_coupang_deals_under_test", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def product(pid, name, price, rocket=False, free_shipping=False):
    return {
        "productId": pid,
        "productName": name,
        "productPrice": price,
        "productImage": "https://img.example.com/%s.jpg" % pid,
        "productUrl": "https://link.coupang.com/re/AFFSDP?pageKey=%s" % pid,
        "isRocket": rocket,
        "isFreeShipping": free_shipping,
    }


def goldbox_payload(items):
    return {"rCode": 0, "rMessage": "", "data": items}


def search_payload(items):
    return {"rCode": 0, "rMessage": "", "data": {"landingUrl": "https://coupang.com", "productData": items}}


class FetchCoupangDealsTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmpdir = tempfile.mkdtemp(prefix="hotdeal-test-")
        self.deals_path = os.path.join(self.tmpdir, "deals.json")
        self.mod.DEALS_PATH = self.deals_path
        self.mod.SENT_TELEGRAM_PATH = os.path.join(self.tmpdir, "sent_telegram.json")
        self.history_path = os.path.join(self.tmpdir, "price_history.json")
        self.mod.PRICE_HISTORY_PATH = self.mod.Path(self.history_path) if hasattr(self.mod, "Path") else self.history_path
        # 실제 data/gmarket_deals.json(다른 작업이 동시에 수정)과 격리: 테스트에서는 없는 임시 경로
        self.gmarket_path = os.path.join(self.tmpdir, "gmarket_deals.json")
        self.mod.GMARKET_DEALS_PATH = self.gmarket_path
        # v36: 실제 data/toss_deals.json 과도 격리
        self.toss_path = os.path.join(self.tmpdir, "toss_deals.json")
        self.mod.TOSS_DEALS_PATH = self.toss_path
        self.telegram_calls = []
        self.telegram_handler = lambda token, method, payload: {"ok": True}
        self.sleeps = []
        self.mod.time.sleep = lambda seconds: self.sleeps.append(seconds)
        self.env = {
            "COUPANG_ACCESS_KEY": "test-access",
            "COUPANG_SECRET_KEY": "test-secret",
            "SUB_ID": "mealmaster_hotdeal",
        }
        # 시각 의존 테스트를 결정적으로: 기본은 KST 14:00 (아침 묶음 시간대 밖 · 소리 켜기)
        self.set_kst(14, 0)

    def set_kst(self, hour, minute=0, day=31):
        """kst_now 를 KST 고정 시각으로 patch (v26 야간 무음·아침 묶음 테스트용)."""
        fixed = datetime(2026, 12, day, hour, minute, 0, tzinfo=self.mod.KST)

        def fake_kst_now(now=None):
            if now is None:
                return fixed
            if now.tzinfo is None:
                now = now.replace(tzinfo=self.mod.KST)
            return now.astimezone(self.mod.KST)

        self.mod.kst_now = fake_kst_now
        return fixed

    def run_main(self, goldbox=None, search=None, extra_env=None):
        env = dict(self.env)
        env.update(extra_env or {})

        def fake_goldbox(access_key, secret_key, sub_id):
            if isinstance(goldbox, Exception):
                raise goldbox
            return goldbox if goldbox is not None else goldbox_payload([])

        search_calls = []

        def fake_search(access_key, secret_key, sub_id, keyword, limit=None):
            search_calls.append((keyword, limit))
            result = (search or {}).get(keyword)
            if isinstance(result, Exception):
                raise result
            return result if result is not None else search_payload([])

        def fake_telegram(token, method, payload, timeout=None):
            self.telegram_calls.append({"token": token, "method": method, "payload": payload})
            return self.telegram_handler(token, method, payload)

        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(self.mod, "request_goldbox", side_effect=fake_goldbox), \
                mock.patch.object(self.mod, "request_search", side_effect=fake_search), \
                mock.patch.object(self.mod, "telegram_api_call", side_effect=fake_telegram):
            code = self.mod.main()
        data = None
        if os.path.exists(self.deals_path):
            with open(self.deals_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        return code, data, search_calls

    # ---- 5,000원 필터 + 스키마 ----
    def test_min_price_5000_filter_and_schema(self):
        goldbox = goldbox_payload([
            product("g-cheap", "4,900원 상품", 4900),
            product("g-edge", "5,000원 상품", 5000),
            product("g-ok", "6,000원 상품", 6000, rocket=True),
        ])
        search = {
            "라면": search_payload([
                product("s-cheap", "라면 4,999원", 4999),
                product("s-edge", "라면 5,000원", 5000),
                product("s-ok", "라면 7,000원", 7000, rocket=True),
            ]),
        }
        code, data, _ = self.run_main(goldbox, search, {"DEAL_KEYWORDS": "라면"})
        self.assertEqual(code, 0)
        ids = [d["id"] for d in data["deals"]]
        # 골드박스는 (-할인율, 낮은 가격) 순 → 5,000원(g-edge)이 6,000원(g-ok)보다 먼저
        self.assertEqual(ids, ["g-edge", "g-ok", "s-ok", "s-edge"])
        self.assertEqual(data["min_price"], 5000)
        self.assertEqual(data["source"], "coupang_partners_goldbox+search")
        self.assertEqual(data["count"], 4)
        required = {
            "id", "title", "image", "price", "original_price", "discount_rate",
            "category", "rocket", "rocket_fresh", "free_shipping", "badge",
            "is_new", "url", "source", "keyword",
        }
        for deal in data["deals"]:
            self.assertTrue(required.issubset(deal.keys()), deal.keys())
            self.assertGreaterEqual(deal["price"], 5000)
            # 할인율·원가를 지어내지 않는다
            self.assertEqual(deal["original_price"], deal["price"])
            self.assertEqual(deal["discount_rate"], 0)
        by_id = {d["id"]: d for d in data["deals"]}
        self.assertEqual(by_id["g-ok"]["source"], "goldbox")
        self.assertEqual(by_id["g-ok"]["badge"], "골드박스")
        self.assertEqual(by_id["s-ok"]["source"], "search")
        self.assertEqual(by_id["s-ok"]["keyword"], "라면")
        self.assertEqual(by_id["s-ok"]["badge"], "")
        self.assertEqual(by_id["s-ok"]["category"], "식품")

    # ---- 중복 제거 + 로켓배송 우선 + round-robin ----
    def test_dedupe_rocket_first_and_round_robin(self):
        goldbox = goldbox_payload([product("G1", "골드박스 상품", 9000)])
        search = {
            "닭가슴살": search_payload([
                product("G1", "골드박스와 중복", 9000),
                product("A1", "닭가슴살 일반", 8000),
                product("A2", "닭가슴살 로켓", 8500, rocket=True),
                product("A3", "닭가슴살 3", 8800),
            ]),
            "밀키트": search_payload([
                product("B1", "밀키트 1", 7000),
                product("B2", "밀키트 2", 7500),
                product("A1", "다른 키워드 중복", 8000),
            ]),
            "라면": search_payload([product("C1", "라면 1", 6000)]),
        }
        code, data, _ = self.run_main(goldbox, search, {
            "DEAL_KEYWORDS": "닭가슴살,밀키트,라면", "DEAL_MAX_DEALS": "6",
        })
        self.assertEqual(code, 0)
        ids = [d["id"] for d in data["deals"]]
        # 골드박스 먼저 → 1라운드(A2 로켓 우선, B1, C1) → 2라운드(A1, B2)
        self.assertEqual(ids, ["G1", "A2", "B1", "C1", "A1", "B2"])
        # 중복(G1·A1)은 각각 한 번만
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(data["count"], 6)

    def test_max_deals_cap(self):
        goldbox = goldbox_payload([product("G1", "골드박스 상품", 9000)])
        search = {
            "k1": search_payload([product("X1", "k1 상품", 6000), product("X2", "k1 상품2", 6100)]),
            "k2": search_payload([product("Y1", "k2 상품", 7000), product("Y2", "k2 상품2", 7100)]),
        }
        code, data, _ = self.run_main(goldbox, search, {
            "DEAL_KEYWORDS": "k1,k2", "DEAL_MAX_DEALS": "3",
        })
        self.assertEqual(code, 0)
        self.assertEqual([d["id"] for d in data["deals"]], ["G1", "X1", "Y1"])
        self.assertEqual(data["count"], 3)

    def test_default_cap_is_60(self):
        goldbox = goldbox_payload([product("G%d" % i, "골드박스 %d" % i, 9000) for i in range(5)])
        keywords = ["k1", "k2", "k3", "k4", "k5", "k6"]
        search = {}
        for kw in keywords:
            search[kw] = search_payload([
                product("%s-%d" % (kw, i), "%s 상품 %d" % (kw, i), 6000) for i in range(10)
            ])
        code, data, _ = self.run_main(goldbox, search, {"DEAL_KEYWORDS": ",".join(keywords)})
        self.assertEqual(code, 0)
        self.assertEqual(data["count"], 30)
        self.assertEqual(len(data["deals"]), 30)
        self.assertEqual(len(set(d["id"] for d in data["deals"])), 30)
        # 골드박스 5개 먼저
        self.assertEqual([d["id"] for d in data["deals"][:5]], ["G0", "G1", "G2", "G3", "G4"])

    # ---- 부분 실패 방어 ----
    def test_keyword_failure_keeps_goldbox_and_other_keywords(self):
        goldbox = goldbox_payload([product("G1", "골드박스 상품", 9000)])
        search = {
            "k1": RuntimeError("Coupang API HTTP 429: Too Many Requests"),
            "k2": search_payload([product("B1", "k2 상품", 7000)]),
            "k3": RuntimeError("Coupang API request failed: timed out"),
            "k4": search_payload([product("D1", "k4 상품", 7500)]),
        }
        code, data, calls = self.run_main(goldbox, search, {"DEAL_KEYWORDS": "k1,k2,k3,k4"})
        self.assertEqual(code, 0)
        self.assertEqual([d["id"] for d in data["deals"]], ["G1", "B1", "D1"])
        self.assertEqual(data["source"], "coupang_partners_goldbox+search")
        # 키워드 요청 사이 0.5초 sleep (4개 키워드 → 3회)
        self.assertEqual(self.sleeps, [0.5, 0.5, 0.5])
        self.assertEqual([c[0] for c in calls], ["k1", "k2", "k3", "k4"])
        self.assertTrue(all(c[1] == 10 for c in calls))

    def test_all_keyword_fail_keeps_goldbox_only(self):
        goldbox = goldbox_payload([product("G1", "골드박스 상품", 9000)])
        search = {
            "k1": RuntimeError("Coupang API HTTP 429"),
            "k2": {"rCode": 429, "rMessage": "rate limited"},
        }
        code, data, _ = self.run_main(goldbox, search, {"DEAL_KEYWORDS": "k1,k2"})
        self.assertEqual(code, 0)
        self.assertEqual([d["id"] for d in data["deals"]], ["G1"])
        self.assertEqual(data["source"], "coupang_partners_goldbox")

    def test_goldbox_failure_still_uses_keywords(self):
        goldbox = RuntimeError("Coupang API HTTP 500")
        search = {"k1": search_payload([product("S1", "k1 상품", 6500)])}
        code, data, _ = self.run_main(goldbox, search, {"DEAL_KEYWORDS": "k1"})
        self.assertEqual(code, 0)
        self.assertEqual([d["id"] for d in data["deals"]], ["S1"])
        self.assertEqual(data["source"], "coupang_partners_search")

    def test_all_failed_keeps_existing_file(self):
        with open(self.deals_path, "w", encoding="utf-8") as handle:
            json.dump({"mode": "live", "count": 0, "deals": []}, handle)
        goldbox = RuntimeError("Coupang API HTTP 500")
        search = {"k1": RuntimeError("Coupang API HTTP 500")}
        code, data, _ = self.run_main(goldbox, search, {"DEAL_KEYWORDS": "k1"})
        self.assertEqual(code, 1)
        self.assertEqual(data["deals"], [])

    # ---- env 처리 ----
    def test_legacy_workflow_env_is_ignored(self):
        goldbox = goldbox_payload([product("G1", "골드박스 상품", 6000)])
        keywords = ["k1", "k2", "k3", "k4", "k5", "k6", "k7"]
        search = {}
        for kw in keywords:
            search[kw] = search_payload([
                product("%s-%d" % (kw, i), "%s 상품 %d" % (kw, i), 5500) for i in range(10)
            ])
        code, data, _ = self.run_main(goldbox, search, {
            # 옛 워크플로가 넘기던 값 (10000원 / 30개)
            "MIN_PRICE": "10000",
            "MAX_DEALS": "30",
            "DEAL_KEYWORDS": ",".join(keywords),
        })
        self.assertEqual(code, 0)
        self.assertEqual(data["min_price"], 5000)   # 10000 이 무시됨
        self.assertEqual(data["count"], 30)         # 기본 30
        self.assertTrue(any(d["price"] == 5500 for d in data["deals"]))

    def test_new_env_overrides(self):
        goldbox = goldbox_payload([product("G1", "골드박스 상품", 9000)])
        search = {
            "k1": search_payload([
                product("X1", "k1 7000", 7000),
                product("X2", "k1 9000", 9000),
            ]),
            "k2": search_payload([product("Y1", "k2 8000", 8000)]),
            "k3": search_payload([product("Z1", "k3 8500", 8500)]),
        }
        code, data, calls = self.run_main(goldbox, search, {
            "DEAL_KEYWORDS": " k1 , k2 , k3 ",
            "DEAL_MIN_PRICE": "8000",
            "DEAL_MAX_DEALS": "3",
        })
        self.assertEqual(code, 0)
        self.assertEqual(data["min_price"], 8000)
        self.assertEqual(data["count"], 3)
        # 8,000원 미만(X1)은 제외되고, 골드박스 → k1 → k2 순으로 채워짐
        self.assertEqual([d["id"] for d in data["deals"]], ["G1", "X2", "Y1"])
        self.assertEqual([c[0] for c in calls], ["k1", "k2", "k3"])

    def test_no_keys_exits_zero_without_touching_file(self):
        env = {"COUPANG_ACCESS_KEY": "", "COUPANG_SECRET_KEY": ""}
        with mock.patch.dict(os.environ, env, clear=True):
            code = self.mod.main()
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(self.deals_path))

    def test_rocket_fresh_from_title_marker(self):
        self.assertTrue(self.mod.is_rocket_fresh("", "[로켓프레시] 하림 닭볶음탕 밀키트"))
        self.assertFalse(self.mod.is_rocket_fresh("", "프레시지 밀키트"))
        self.assertTrue(self.mod.is_rocket_fresh("로켓프레시", ""))
        self.assertFalse(self.mod.is_rocket_fresh("", "일반 냉동 만두"))
        deal = self.mod.normalize_deal(
            product("f1", "[로켓프레시] 하림 닭볶음탕 밀키트", 10000),
            5000, source="search", keyword="밀키트",
        )
        self.assertTrue(deal["rocket_fresh"])
        self.assertEqual(deal["category"], "식품")

    def test_default_keywords(self):
        self.assertEqual(
            list(self.mod.DEFAULT_KEYWORDS),
            ["닭가슴살", "밀키트", "간식", "라면", "생수", "에어프라이어", "텀블러", "가습기"],
        )
        self.assertEqual(self.mod.DEFAULT_MIN_PRICE, 5000)
        self.assertEqual(self.mod.DEFAULT_MAX_DEALS, 30)

    # ---- 키워드 검색 1시간(50분 간격) 분리 ----
    def now_utc(self):
        return datetime.now(timezone.utc)

    def iso_ago(self, minutes):
        return (self.now_utc() - timedelta(minutes=minutes)).isoformat(timespec="seconds")

    def search_deal(self, pid, keyword, price=7000, rocket=False):
        return {
            "id": pid,
            "title": "%s 검색 상품" % keyword,
            "image": "https://img.example.com/%s.jpg" % pid,
            "price": price,
            "original_price": price,
            "discount_rate": 0,
            "category": "식품",
            "rocket": rocket,
            "rocket_fresh": False,
            "free_shipping": False,
            "badge": "",
            "is_new": False,
            "url": "https://link.coupang.com/re/AFFSDP?pageKey=%s" % pid,
            "source": "search",
            "keyword": keyword,
        }

    def write_previous(self, deals, search_updated_at=None):
        doc = {"mode": "live", "count": len(deals), "deals": deals}
        if search_updated_at is not None:
            doc["searchUpdatedAt"] = search_updated_at
        with open(self.deals_path, "w", encoding="utf-8") as handle:
            json.dump(doc, handle, ensure_ascii=False)

    def test_should_run_search_thresholds(self):
        now = datetime(2026, 12, 31, 12, 0, 0, tzinfo=timezone.utc)
        at = lambda minutes: (now - timedelta(minutes=minutes)).isoformat()
        run, last, elapsed = self.mod.should_run_search({"searchUpdatedAt": at(49)}, now=now)
        self.assertFalse(run)
        self.assertAlmostEqual(elapsed, 49 * 60)
        self.assertEqual(last, now - timedelta(minutes=49))
        self.assertTrue(self.mod.should_run_search({"searchUpdatedAt": at(50)}, now=now)[0])
        self.assertTrue(self.mod.should_run_search({"searchUpdatedAt": at(51)}, now=now)[0])
        # 값이 없거나 깨져 있으면 실행
        self.assertTrue(self.mod.should_run_search({}, now=now)[0])
        self.assertTrue(self.mod.should_run_search(None, now=now)[0])
        self.assertTrue(self.mod.should_run_search({"searchUpdatedAt": "not-a-date"}, now=now)[0])
        # Z 표기·타임존 표기도 파싱
        self.assertFalse(self.mod.should_run_search(
            {"searchUpdatedAt": "2026-12-31T11:20:00Z"}, now=now)[0])
        # 미래 시각(시계 오차)도 건너뛰기
        self.assertFalse(self.mod.should_run_search(
            {"searchUpdatedAt": at(-5)}, now=now)[0])
        # FORCE_SEARCH=1 이면 무조건 실행
        with mock.patch.dict(os.environ, {"FORCE_SEARCH": "1"}, clear=True):
            self.assertTrue(self.mod.should_run_search({"searchUpdatedAt": at(1)}, now=now)[0])

    def test_search_skipped_under_50min_reuses_cached_search_deals(self):
        stamp = self.iso_ago(20)
        self.write_previous(
            [
                self.search_deal("S1", "k1"),
                self.search_deal("T1", "k2"),
                self.search_deal("S2", "k1", rocket=True),
                self.search_deal("T2", "k2"),
                dict(self.search_deal("OLDG", "k1"), source="goldbox", badge="골드박스", keyword=""),
            ],
            search_updated_at=stamp,
        )
        goldbox = goldbox_payload([product("G1", "골드박스 신규", 9000)])
        search = {"k1": search_payload([product("NEW1", "새 검색 상품", 8000)])}
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code, data, calls = self.run_main(goldbox, search, {"DEAL_KEYWORDS": "k1,k2"})
        self.assertEqual(code, 0)
        # search API 는 한 번도 호출되지 않는다
        self.assertEqual(calls, [])
        self.assertIn("Search skipped (last run 20m ago); reused 4 cached search deals", buf.getvalue())
        self.assertNotIn("Search executed", buf.getvalue())
        # 골드박스 먼저 → 캐시된 검색 딜을 키워드별 round-robin(로켓 우선)으로 재사용
        self.assertEqual([d["id"] for d in data["deals"]], ["G1", "S2", "T1", "S1", "T2"])
        self.assertEqual(data["searchUpdatedAt"], stamp)
        self.assertEqual(data["source"], "coupang_partners_goldbox+search")
        self.assertEqual(data["count"], 5)
        # 직전 골드박스 딜(OLDG)·새 검색 결과(NEW1)는 들어오지 않는다
        self.assertNotIn("OLDG", [d["id"] for d in data["deals"]])
        self.assertNotIn("NEW1", [d["id"] for d in data["deals"]])

    def test_search_skipped_dedupes_cached_against_goldbox_and_min_price(self):
        stamp = self.iso_ago(10)
        self.write_previous(
            [
                self.search_deal("S1", "k1", price=8000),
                self.search_deal("S-CHEAP", "k1", price=4000),
                self.search_deal("S2", "k1", price=9000),
            ],
            search_updated_at=stamp,
        )
        goldbox = goldbox_payload([product("S1", "골드박스로 올라온 S1", 8000, rocket=True)])
        code, data, calls = self.run_main(goldbox, {}, {"DEAL_KEYWORDS": "k1"})
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        ids = [d["id"] for d in data["deals"]]
        self.assertEqual(ids, ["S1", "S2"])
        by_id = {d["id"]: d for d in data["deals"]}
        self.assertEqual(by_id["S1"]["source"], "goldbox")
        self.assertEqual(by_id["S1"]["badge"], "골드박스")
        self.assertEqual(data["searchUpdatedAt"], stamp)

    def test_search_executed_after_50min(self):
        old_stamp = self.iso_ago(51)
        self.write_previous(
            [self.search_deal("CACHED", "k1")], search_updated_at=old_stamp
        )
        goldbox = goldbox_payload([product("G1", "골드박스 상품", 9000)])
        search = {"k1": search_payload([product("NEW1", "새 검색 상품", 8000)])}
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code, data, calls = self.run_main(goldbox, search, {"DEAL_KEYWORDS": "k1"})
        self.assertEqual(code, 0)
        self.assertEqual([c[0] for c in calls], ["k1"])
        self.assertIn("Search executed (1 keywords)", buf.getvalue())
        self.assertNotIn("Search skipped", buf.getvalue())
        self.assertEqual([d["id"] for d in data["deals"]], ["G1", "NEW1"])
        saved = self.mod.parse_utc_timestamp(data["searchUpdatedAt"])
        self.assertIsNotNone(saved)
        self.assertNotEqual(data["searchUpdatedAt"], old_stamp)
        self.assertLess(abs((self.now_utc() - saved).total_seconds()), 60)
        self.assertEqual(data["source"], "coupang_partners_goldbox+search")

    def test_search_executed_on_first_run_and_saves_timestamp(self):
        goldbox = goldbox_payload([product("G1", "골드박스 상품", 9000)])
        search = {"k1": search_payload([product("NEW1", "새 검색 상품", 8000)])}
        code, data, calls = self.run_main(goldbox, search, {"DEAL_KEYWORDS": "k1"})
        self.assertEqual(code, 0)
        self.assertEqual([c[0] for c in calls], ["k1"])
        self.assertEqual([d["id"] for d in data["deals"]], ["G1", "NEW1"])
        saved = self.mod.parse_utc_timestamp(data["searchUpdatedAt"])
        self.assertIsNotNone(saved)
        self.assertLess(abs((self.now_utc() - saved).total_seconds()), 60)

    def test_force_search_env_overrides_recent_timestamp(self):
        old_stamp = self.iso_ago(5)
        self.write_previous([self.search_deal("CACHED", "k1")], search_updated_at=old_stamp)
        goldbox = goldbox_payload([product("G1", "골드박스 상품", 9000)])
        search = {"k1": search_payload([product("NEW1", "새 검색 상품", 8000)])}
        code, data, calls = self.run_main(goldbox, search, {
            "DEAL_KEYWORDS": "k1", "FORCE_SEARCH": "1",
        })
        self.assertEqual(code, 0)
        self.assertEqual([c[0] for c in calls], ["k1"])
        self.assertEqual([d["id"] for d in data["deals"]], ["G1", "NEW1"])
        self.assertNotEqual(data["searchUpdatedAt"], old_stamp)

    def test_search_skipped_keeps_cached_when_goldbox_fails(self):
        stamp = self.iso_ago(15)
        self.write_previous(
            [self.search_deal("S1", "k1"), self.search_deal("S2", "k1", rocket=True)],
            search_updated_at=stamp,
        )
        goldbox = RuntimeError("Coupang API HTTP 500")
        code, data, calls = self.run_main(goldbox, {}, {"DEAL_KEYWORDS": "k1"})
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        self.assertEqual([d["id"] for d in data["deals"]], ["S2", "S1"])
        self.assertEqual(data["source"], "coupang_partners_search")
        self.assertEqual(data["searchUpdatedAt"], stamp)

    # ---- 텔레그램 자동 알림 ----
    def telegram_env(self, **extra):
        env = {
            "TELEGRAM_BOT_TOKEN": "123456:TEST-TOKEN",
            "TELEGRAM_CHAT_ID": "-1001234567890",
        }
        env.update(extra)
        return env

    def write_previous_deals(self, ids):
        with open(self.deals_path, "w", encoding="utf-8") as handle:
            json.dump({"mode": "live", "deals": [{"id": i} for i in ids]}, handle)

    def test_telegram_skipped_without_env(self):
        goldbox = goldbox_payload([product("G1", "골드박스 상품", 9000)])
        search = {"k1": search_payload([product("S1", "k1 상품", 7000)])}
        code, data, _ = self.run_main(goldbox, search, {"DEAL_KEYWORDS": "k1"})
        self.assertEqual(code, 0)
        self.assertEqual(self.telegram_calls, [])
        self.assertFalse(os.path.exists(self.mod.SENT_TELEGRAM_PATH))
        self.assertEqual(data["count"], 2)

    def test_telegram_requires_both_env_values(self):
        goldbox = goldbox_payload([product("G1", "골드박스 상품", 9000)])
        code, _, _ = self.run_main(goldbox, {}, {"TELEGRAM_BOT_TOKEN": "123456:TEST-TOKEN"})
        self.assertEqual(code, 0)
        self.assertEqual(self.telegram_calls, [])
        code, _, _ = self.run_main(goldbox, {}, {"TELEGRAM_CHAT_ID": "-1001234567890"})
        self.assertEqual(code, 0)
        self.assertEqual(self.telegram_calls, [])

    def test_telegram_sends_only_new_deals_in_priority_order(self):
        self.write_previous_deals(["OLD1", "G1"])
        goldbox = goldbox_payload([
            product("G1", "골드박스 기존", 9000),
            product("G2", "골드박스 신규", 12000, rocket=True),
        ])
        search = {"k1": search_payload([
            product("OLD1", "기존 검색", 7000),
            product("N1", "신규 검색 일반", 8000),
            product("N2", "신규 검색 로켓", 15000, rocket=True),
        ])}
        code, data, _ = self.run_main(goldbox, search, dict(
            self.telegram_env(), DEAL_KEYWORDS="k1"))
        self.assertEqual(code, 0)
        self.assertEqual(data["count"], 5)
        # 골드박스 우선 → 로켓 우선 → 높은 가격 순, 기존 딜(OLD1·G1)은 제외
        captions = [c["payload"].get("caption", c["payload"].get("text", ""))
                    for c in self.telegram_calls]
        self.assertEqual(len(captions), 3)
        self.assertIn("골드박스 신규", captions[0])
        self.assertIn("신규 검색 로켓", captions[1])
        self.assertIn("신규 검색 일반", captions[2])
        for caption in captions:
            self.assertNotIn("기존", caption)
        first = self.telegram_calls[0]
        self.assertEqual(first["token"], "123456:TEST-TOKEN")
        self.assertEqual(first["method"], "sendPhoto")
        self.assertEqual(first["payload"]["chat_id"], "-1001234567890")
        self.assertEqual(first["payload"]["parse_mode"], "HTML")
        # 인라인 버튼(reply_markup) 없이 평문 URL 로만 링크를 안내한다
        self.assertNotIn("reply_markup", first["payload"])
        self.assertNotIn("<a href", first["payload"]["caption"])
        self.assertIn(
            "👇 쿠팡에서 바로 보기\nhttps://link.coupang.com/re/AFFSDP?pageKey=G2",
            first["payload"]["caption"],
        )
        # 발송(확인) 기록은 실제로 발송한 신규 딜만 저장된다 (탈락 후보는 기록하지 않음)
        sent = json.load(open(self.mod.SENT_TELEGRAM_PATH, encoding="utf-8"))["sent_ids"]
        self.assertEqual(sorted(sent), ["G2", "N1", "N2"])
        self.assertNotIn("OLD1", sent)
        self.assertNotIn("G1", sent)

    def test_telegram_no_new_deals_sends_nothing(self):
        self.write_previous_deals(["G1"])
        goldbox = goldbox_payload([product("G1", "골드박스 기존", 9000)])
        code, _, _ = self.run_main(goldbox, {}, self.telegram_env())
        self.assertEqual(code, 0)
        self.assertEqual(self.telegram_calls, [])

    def test_telegram_max_three_deals_per_run(self):
        # 3사 합산 1회 최대 3건 상한 (몰별 기존 상한 5건은 유지)
        self.assertEqual(self.mod.TELEGRAM_MAX_PER_RUN, 5)
        self.assertEqual(self.mod.TELEGRAM_TOTAL_MAX_PER_RUN, 3)
        goldbox = goldbox_payload([
            product("G1", "골드박스 1", 9000),
            product("G2", "골드박스 2", 20000, rocket=True),
        ])
        search = {"k1": search_payload([
            product("X1", "검색 1", 6000),
            product("X2", "검색 2", 7000, rocket=True),
            product("X3", "검색 3", 30000),
            product("X4", "검색 4", 8000),
            product("X5", "검색 5", 9000),
            product("X6", "검색 6", 9500),
        ])}
        code, data, _ = self.run_main(goldbox, search, dict(
            self.telegram_env(), DEAL_KEYWORDS="k1"))
        self.assertEqual(code, 0)
        self.assertEqual(data["count"], 8)
        self.assertEqual(len(self.telegram_calls), 3)
        titles = [c["payload"]["caption"] for c in self.telegram_calls]
        # 골드박스 → 로켓 → 고가 순 상위 3개만
        for expected in ("골드박스 2", "골드박스 1", "검색 2"):
            self.assertTrue(any(expected in t for t in titles), expected)
        self.assertFalse(any("검색 3" in t for t in titles))
        sent = json.load(open(self.mod.SENT_TELEGRAM_PATH, encoding="utf-8"))["sent_ids"]
        self.assertEqual(sorted(sent), ["G1", "G2", "X2"])

    def test_telegram_send_failure_does_not_break_deals_json(self):
        def boom(token, method, payload):
            raise RuntimeError("Telegram API HTTP 500: server error")

        self.telegram_handler = boom
        goldbox = goldbox_payload([product("G1", "골드박스 상품", 9000)])
        code, data, _ = self.run_main(goldbox, {}, self.telegram_env())
        self.assertEqual(code, 0)
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["deals"][0]["id"], "G1")
        self.assertTrue(os.path.exists(self.deals_path))

    def test_telegram_sendphoto_falls_back_to_sendmessage(self):
        def handler(token, method, payload):
            if method == "sendPhoto":
                raise RuntimeError("Telegram API HTTP 400: wrong file identifier")
            return {"ok": True}

        self.telegram_handler = handler
        goldbox = goldbox_payload([product("G1", "골드박스 상품", 9000)])
        code, _, _ = self.run_main(goldbox, {}, self.telegram_env())
        self.assertEqual(code, 0)
        methods = [c["method"] for c in self.telegram_calls]
        self.assertEqual(methods, ["sendPhoto", "sendMessage"])
        fallback = self.telegram_calls[-1]["payload"]
        self.assertIn("text", fallback)
        self.assertNotIn("photo", fallback)
        self.assertIn("골드박스 상품", fallback["text"])

    def test_telegram_message_without_image_uses_sendmessage(self):
        goldbox = goldbox_payload([{
            "productId": "NOIMG",
            "productName": "이미지 없는 상품",
            "productPrice": 9000,
            "productUrl": "https://link.coupang.com/re/AFFSDP?pageKey=NOIMG",
            "isRocket": False,
        }])
        code, _, _ = self.run_main(goldbox, {}, self.telegram_env())
        self.assertEqual(code, 0)
        self.assertEqual([c["method"] for c in self.telegram_calls], ["sendMessage"])

    def test_telegram_sent_file_prevents_resend(self):
        self.write_previous_deals([])
        with open(self.mod.SENT_TELEGRAM_PATH, "w", encoding="utf-8") as handle:
            json.dump({"sent_ids": ["G1"]}, handle)
        goldbox = goldbox_payload([product("G1", "골드박스 기존", 9000)])
        code, _, _ = self.run_main(goldbox, {}, self.telegram_env())
        self.assertEqual(code, 0)
        self.assertEqual(self.telegram_calls, [])

    def test_telegram_caption_html_escape_and_disclosure(self):
        deal = {
            "id": "1",
            "title": "펑크린 <배수구> 세정제 & 특가",
            "price": 8660,
            "url": "https://link.coupang.com/re/AFFSDP?pageKey=1&a=2",
            "image": "https://img.example.com/1.jpg",
            "badge": "골드박스",
            "rocket": True,
            "rocket_fresh": False,
        }
        caption = self.mod.build_telegram_caption(deal)
        self.assertIn("8,660원", caption)
        # 가격 강조(굵게+밑줄) + 로켓배송이면 와우가 안내
        self.assertIn("💰 <b><u>8,660원</u> (와우가? ↓)</b>", caption)
        # 와우·쿠폰 안내는 blockquote 강조 박스
        self.assertIn("<blockquote>", caption)
        self.assertIn("</blockquote>", caption)
        self.assertIn(self.mod.TELEGRAM_WOW_HINT, caption)
        self.assertIn("&lt;배수구&gt;", caption)
        self.assertNotIn("<배수구>", caption)
        self.assertNotIn("<a href", caption)
        self.assertNotIn('href="', caption)
        self.assertIn(
            '👇 쿠팡에서 바로 보기\nhttps://link.coupang.com/re/AFFSDP?pageKey=1&amp;a=2',
            caption,
        )
        self.assertIn("골드박스", caption)
        self.assertIn("로켓배송", caption)
        self.assertIn("쿠팡 파트너스", caption)
        self.assertLessEqual(len(caption), self.mod.TELEGRAM_CAPTION_LIMIT)

        long_deal = dict(deal, title="가" * 500)
        long_caption = self.mod.build_telegram_caption(long_deal)
        self.assertLessEqual(len(long_caption), self.mod.TELEGRAM_CAPTION_LIMIT)

    # ---- 30일 가격 히스토리 ----
    def utc_day(self, days_ago=0):
        return (self.now_utc() - timedelta(days=days_ago)).date().isoformat()

    def history_entry(self, observations):
        """observations: [(offset_days, price), ...] → 상품 히스토리 항목.

        offset_days 는 음수(-1 = 어제, -61 = 61일 전) 또는 0(오늘).
        """
        points = [[self.utc_day(-days), p] for days, p in observations]
        last_days, last_price = observations[-1]
        seen = self.now_utc() - timedelta(days=-last_days)
        if last_days == 0:
            seen = seen - timedelta(minutes=30)
        return {
            "lastPrice": last_price,
            "lastSeen": seen.isoformat(timespec="seconds"),
            "points": points,
        }

    def write_history(self, products):
        with open(self.history_path, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "products": products}, handle, ensure_ascii=False)

    def read_history(self):
        with open(self.history_path, "r", encoding="utf-8") as handle:
            return json.load(handle)

    def test_price_history_seeded_on_first_run(self):
        goldbox = goldbox_payload([
            product("G1", "골드박스 1", 9000),
            product("G2", "골드박스 2", 12000),
        ])
        code, data, _ = self.run_main(goldbox, {})
        self.assertEqual(code, 0)
        history = self.read_history()
        self.assertEqual(history["version"], 1)
        self.assertEqual(history["window_days"], 30)
        self.assertEqual(history["count"], 2)
        self.assertEqual(set(history["products"]), {"G1", "G2"})
        today = self.utc_day(0)
        for pid, price in (("G1", 9000), ("G2", 12000)):
            entry = history["products"][pid]
            self.assertEqual(entry["lastPrice"], price)
            self.assertEqual(entry["points"], [[today, price]])
            seen = self.mod.parse_utc_timestamp(entry["lastSeen"])
            self.assertIsNotNone(seen)
            self.assertLess(abs((self.now_utc() - seen).total_seconds()), 60)
        # 첫 관측(시드)에는 하락 데이터가 없다
        for deal in data["deals"]:
            self.assertNotIn("prevPrice", deal)
            self.assertNotIn("priceDropPct", deal)
            self.assertNotIn("isLowest30d", deal)

    def test_price_history_prunes_points_older_than_30_days(self):
        self.write_history({
            "G1": self.history_entry([(-35, 12000), (-31, 11000), (-30, 10000), (-1, 9500)]),
        })
        goldbox = goldbox_payload([product("G1", "골드박스 1", 9000)])
        code, data, _ = self.run_main(goldbox, {})
        self.assertEqual(code, 0)
        entry = self.read_history()["products"]["G1"]
        self.assertEqual(entry["points"], [
            [self.utc_day(30), 10000],
            [self.utc_day(1), 9500],
            [self.utc_day(0), 9000],
        ])
        deal = data["deals"][0]
        # 30일 밖 12,000원은 기준가에서 제외 → 30일 최고가 10,000원 기준 10% 하락
        self.assertEqual(deal["prevPrice"], 10000)
        self.assertEqual(deal["priceDropPct"], 10)
        self.assertTrue(deal["isLowest30d"])

    def test_price_history_prunes_products_unseen_60_days(self):
        self.write_history({
            "G1": self.history_entry([(-1, 10000)]),
            "G-OLD": self.history_entry([(-61, 8000)]),
            "G-RECENT": self.history_entry([(-10, 7000)]),
        })
        goldbox = goldbox_payload([product("G1", "골드박스 1", 9000)])
        code, _, _ = self.run_main(goldbox, {})
        self.assertEqual(code, 0)
        products = self.read_history()["products"]
        self.assertIn("G1", products)
        self.assertIn("G-RECENT", products)
        self.assertNotIn("G-OLD", products)

    def test_no_drop_for_same_price(self):
        self.write_history({"G1": self.history_entry([(-1, 8900)])})
        goldbox = goldbox_payload([product("G1", "골드박스 1", 8900)])
        code, data, _ = self.run_main(goldbox, {})
        self.assertEqual(code, 0)
        deal = data["deals"][0]
        for key in ("prevPrice", "priceDropPct", "isLowest30d"):
            self.assertNotIn(key, deal)
        entry = self.read_history()["products"]["G1"]
        self.assertEqual(entry["points"], [[self.utc_day(1), 8900], [self.utc_day(0), 8900]])
        self.assertEqual(entry["lastPrice"], 8900)

    def test_real_drop_sets_prev_price_drop_pct_and_lowest30d(self):
        self.write_history({
            "G1": self.history_entry([(-3, 12000), (-2, 9500), (-1, 9000)]),
        })
        goldbox = goldbox_payload([product("G1", "골드박스 1", 8000)])
        code, data, _ = self.run_main(goldbox, {})
        self.assertEqual(code, 0)
        deal = data["deals"][0]
        self.assertEqual(deal["prevPrice"], 12000)
        self.assertEqual(deal["priceDropPct"], 33)
        self.assertTrue(deal["isLowest30d"])

    def test_same_day_price_change_counts_as_drop(self):
        self.write_history({"G1": self.history_entry([(0, 10000)])})
        goldbox = goldbox_payload([product("G1", "골드박스 1", 9000)])
        code, data, _ = self.run_main(goldbox, {})
        self.assertEqual(code, 0)
        deal = data["deals"][0]
        self.assertEqual(deal["prevPrice"], 10000)
        self.assertEqual(deal["priceDropPct"], 10)
        self.assertTrue(deal["isLowest30d"])
        # 하루 1개 최저가만 저장 → 오늘 포인트가 9,000원으로 내려감
        self.assertEqual(
            self.read_history()["products"]["G1"]["points"],
            [[self.utc_day(0), 9000]],
        )

    def test_small_drop_has_no_drop_fields_but_is_lowest30d(self):
        self.write_history({"G1": self.history_entry([(-1, 10000)])})
        goldbox = goldbox_payload([product("G1", "골드박스 1", 9800)])
        code, data, _ = self.run_main(goldbox, {})
        self.assertEqual(code, 0)
        deal = data["deals"][0]
        self.assertNotIn("prevPrice", deal)
        self.assertNotIn("priceDropPct", deal)
        self.assertTrue(deal["isLowest30d"])

    def test_drop_of_1000_won_qualifies_even_below_3_percent(self):
        # 40,000 → 39,000: 2.5% → 반올림 2%지만 차액 1,000원이라 기록
        self.write_history({"G1": self.history_entry([(-1, 40000)])})
        goldbox = goldbox_payload([product("G1", "골드박스 1", 39000)])
        code, data, _ = self.run_main(goldbox, {})
        self.assertEqual(code, 0)
        deal = data["deals"][0]
        self.assertEqual(deal["prevPrice"], 40000)
        self.assertEqual(deal["priceDropPct"], 2)
        self.assertTrue(deal["isLowest30d"])

    def test_drop_without_new_30day_low(self):
        self.write_history({"G1": self.history_entry([(-2, 8000), (-1, 9000)])})
        goldbox = goldbox_payload([product("G1", "골드박스 1", 8500)])
        code, data, _ = self.run_main(goldbox, {})
        self.assertEqual(code, 0)
        deal = data["deals"][0]
        self.assertEqual(deal["prevPrice"], 9000)
        self.assertEqual(deal["priceDropPct"], 6)
        self.assertNotIn("isLowest30d", deal)

    def test_price_above_30day_high_has_no_badges(self):
        self.write_history({"G1": self.history_entry([(-2, 8000), (-1, 9000)])})
        goldbox = goldbox_payload([product("G1", "골드박스 1", 9500)])
        code, data, _ = self.run_main(goldbox, {})
        self.assertEqual(code, 0)
        deal = data["deals"][0]
        for key in ("prevPrice", "priceDropPct", "isLowest30d"):
            self.assertNotIn(key, deal)

    def test_price_older_than_30_days_is_not_used(self):
        self.write_history({"G1": self.history_entry([(-40, 20000)])})
        goldbox = goldbox_payload([product("G1", "골드박스 1", 9000)])
        code, data, _ = self.run_main(goldbox, {})
        self.assertEqual(code, 0)
        deal = data["deals"][0]
        for key in ("prevPrice", "priceDropPct", "isLowest30d"):
            self.assertNotIn(key, deal)

    def test_cached_search_deal_stale_badges_are_cleared(self):
        stale = self.search_deal("S1", "k1", price=8000)
        stale["prevPrice"] = 12000
        stale["priceDropPct"] = 33
        stale["isLowest30d"] = True
        self.write_previous([stale], search_updated_at=self.iso_ago(15))
        goldbox = goldbox_payload([product("G1", "골드박스 신규", 9000)])
        code, data, calls = self.run_main(goldbox, {}, {"DEAL_KEYWORDS": "k1"})
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        by_id = {d["id"]: d for d in data["deals"]}
        for key in ("prevPrice", "priceDropPct", "isLowest30d"):
            self.assertNotIn(key, by_id["S1"])

    def test_apply_price_history_keeps_daily_minimum(self):
        t1 = datetime(2026, 12, 31, 1, 0, tzinfo=timezone.utc)
        hist = self.mod.apply_price_history([{"id": "1", "price": 9000}], {}, now=t1)
        self.assertEqual(hist["1"]["points"], [["2026-12-31", 9000]])
        deal2 = {"id": "1", "price": 8500}
        hist = self.mod.apply_price_history([deal2], hist, now=t1 + timedelta(hours=2))
        self.assertEqual(hist["1"]["points"], [["2026-12-31", 8500]])
        self.assertEqual(hist["1"]["lastPrice"], 8500)
        self.assertEqual(deal2["prevPrice"], 9000)
        self.assertEqual(deal2["priceDropPct"], 6)
        self.assertTrue(deal2["isLowest30d"])
        deal3 = {"id": "1", "price": 8700}
        hist = self.mod.apply_price_history([deal3], hist, now=t1 + timedelta(hours=4))
        self.assertEqual(hist["1"]["points"], [["2026-12-31", 8500]])
        self.assertEqual(hist["1"]["lastPrice"], 8700)
        self.assertNotIn("prevPrice", deal3)
        self.assertNotIn("isLowest30d", deal3)

    def test_price_history_file_is_not_created_when_no_deals(self):
        goldbox = RuntimeError("Coupang API HTTP 500")
        search = {"k1": RuntimeError("Coupang API HTTP 500")}
        code, _, _ = self.run_main(goldbox, search, {"DEAL_KEYWORDS": "k1"})
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.history_path))

    # ---- 텔레그램 캡션: 30일 가격 기록 기반 하락 배지 ----
    def base_telegram_deal(self, **extra):
        deal = {
            "id": "1",
            "title": "펑크린 <배수구> 세정제",
            "price": 8000,
            "url": "https://link.coupang.com/re/AFFSDP?pageKey=1",
            "image": "https://img.example.com/1.jpg",
            "badge": "골드박스",
            "rocket": True,
        }
        deal.update(extra)
        return deal

    def test_telegram_caption_lowest30d_first_line(self):
        caption = self.mod.build_telegram_caption(
            self.base_telegram_deal(prevPrice=10000, priceDropPct=20, isLowest30d=True)
        )
        lines = caption.split("\n")
        self.assertEqual(lines[0], "📉 <b>30일 최저가! (-20%)</b>")
        self.assertIn("<s>10,000원</s>", caption)
        self.assertIn("8,000원", caption)

    def test_telegram_caption_drop_only_first_line(self):
        caption = self.mod.build_telegram_caption(
            self.base_telegram_deal(prevPrice=10000, priceDropPct=15)
        )
        lines = caption.split("\n")
        self.assertEqual(lines[0], "📉 <b>이전가 대비 -15% 하락!</b>")
        self.assertIn("<s>10,000원</s>", caption)

    def test_telegram_caption_lowest30d_without_drop_pct(self):
        caption = self.mod.build_telegram_caption(
            self.base_telegram_deal(price=9800, isLowest30d=True)
        )
        lines = caption.split("\n")
        self.assertEqual(lines[0], "📉 <b>30일 최저가!</b>")
        self.assertNotIn("<s>", caption)

    def test_telegram_caption_without_drop_data_has_no_drop_line(self):
        caption = self.mod.build_telegram_caption(self.base_telegram_deal())
        lines = caption.split("\n")
        self.assertTrue(lines[0].startswith("<b>🔥 식단선생 핫딜"))
        self.assertNotIn("📉", caption)
        self.assertNotIn("<s>", caption)

    def test_telegram_integration_includes_drop_badge(self):
        self.write_history({"G1": self.history_entry([(-2, 12000), (-1, 10000)])})
        self.write_previous_deals([])
        goldbox = goldbox_payload([product("G1", "골드박스 1", 8000)])
        code, data, _ = self.run_main(goldbox, {}, self.telegram_env())
        self.assertEqual(code, 0)
        self.assertEqual(len(self.telegram_calls), 1)
        caption = self.telegram_calls[0]["payload"]["caption"]
        self.assertTrue(caption.startswith("📉 <b>30일 최저가! (-33%)</b>\n"))
        self.assertIn("<s>12,000원</s>", caption)
        self.assertTrue(data["deals"][0]["isLowest30d"])

    # ---- v26: 야간 무음 · 아침 8시 TOP 5 묶음 · 캡션 확인 시각 ----
    def test_quiet_hours_kst_boundaries(self):
        for hour in (22, 23, 0, 3, 5, 7):
            now = datetime(2026, 12, 31, hour, 30, tzinfo=self.mod.KST)
            self.assertTrue(self.mod.is_quiet_hours_kst(now), hour)
        for hour in (8, 9, 12, 18, 21):
            now = datetime(2026, 12, 31, hour, 30, tzinfo=self.mod.KST)
            self.assertFalse(self.mod.is_quiet_hours_kst(now), hour)
        # 분 단위 경계: 21:59 낮 / 22:00 무음 / 07:59 무음 / 08:00 낮
        self.assertFalse(self.mod.is_quiet_hours_kst(datetime(2026, 12, 31, 21, 59, tzinfo=self.mod.KST)))
        self.assertTrue(self.mod.is_quiet_hours_kst(datetime(2026, 12, 31, 22, 0, tzinfo=self.mod.KST)))
        self.assertTrue(self.mod.is_quiet_hours_kst(datetime(2026, 12, 31, 7, 59, tzinfo=self.mod.KST)))
        self.assertFalse(self.mod.is_quiet_hours_kst(datetime(2026, 12, 31, 8, 0, tzinfo=self.mod.KST)))

    def test_night_payload_sets_disable_notification_true(self):
        self.set_kst(23, 15)
        goldbox = goldbox_payload([product("G1", "골드박스 밤 상품", 9000)])
        code, _, _ = self.run_main(goldbox, {}, self.telegram_env())
        self.assertEqual(code, 0)
        self.assertEqual(len(self.telegram_calls), 1)
        payload = self.telegram_calls[0]["payload"]
        self.assertIs(payload.get("disable_notification"), True)
        self.assertIn("🕒 23:15 KST 확인", payload["caption"])

    def test_day_payload_keeps_sound_on(self):
        self.set_kst(14, 5)
        goldbox = goldbox_payload([product("G1", "골드박스 낮 상품", 9000)])
        code, _, _ = self.run_main(goldbox, {}, self.telegram_env())
        self.assertEqual(code, 0)
        self.assertEqual(len(self.telegram_calls), 1)
        payload = self.telegram_calls[0]["payload"]
        self.assertIs(payload.get("disable_notification"), False)
        self.assertIn("🕒 14:05 KST 확인", payload["caption"])

    def test_night_sendmessage_fallback_also_silent(self):
        self.set_kst(2, 30)
        goldbox = goldbox_payload([{
            "productId": "NOIMG",
            "productName": "이미지 없는 밤 상품",
            "productPrice": 9000,
            "productUrl": "https://link.coupang.com/re/AFFSDP?pageKey=NOIMG",
            "isRocket": False,
        }])
        code, _, _ = self.run_main(goldbox, {}, self.telegram_env())
        self.assertEqual(code, 0)
        self.assertEqual([c["method"] for c in self.telegram_calls], ["sendMessage"])
        self.assertIs(self.telegram_calls[0]["payload"].get("disable_notification"), True)

    def test_morning_digest_window_boundaries(self):
        self.assertFalse(self.mod.is_morning_digest_window(datetime(2026, 12, 31, 7, 59, tzinfo=self.mod.KST)))
        self.assertTrue(self.mod.is_morning_digest_window(datetime(2026, 12, 31, 8, 0, tzinfo=self.mod.KST)))
        self.assertTrue(self.mod.is_morning_digest_window(datetime(2026, 12, 31, 10, 59, tzinfo=self.mod.KST)))
        self.assertFalse(self.mod.is_morning_digest_window(datetime(2026, 12, 31, 11, 0, tzinfo=self.mod.KST)))

    def digest_calls(self):
        return [
            c for c in self.telegram_calls
            if c["method"] == "sendMessage"
            and str(c["payload"].get("text") or "").startswith("☀️ [식단선생] 오늘의 특가 TOP 5")
        ]

    def test_morning_digest_sends_top5_html_once_per_day(self):
        self.set_kst(9, 7)
        goldbox = goldbox_payload([
            product("G1", "골드박스 1", 10000),
            product("G2", "골드박스 2", 12000, rocket=True),
            product("G3", "골드박스 3", 14000),
            product("G4", "골드박스 4", 16000),
            product("G5", "골드박스 5", 18000, rocket=True),
            product("G6", "골드박스 6", 20000),
        ])
        code, data, _ = self.run_main(goldbox, {}, self.telegram_env())
        self.assertEqual(code, 0)
        digests = self.digest_calls()
        self.assertEqual(len(digests), 1)
        payload = digests[0]["payload"]
        self.assertEqual(digests[0]["token"], "123456:TEST-TOKEN")
        self.assertEqual(payload["chat_id"], "-1001234567890")
        self.assertEqual(payload["parse_mode"], "HTML")
        self.assertIs(payload["disable_web_page_preview"], True)
        self.assertIs(payload["disable_notification"], False)
        lines = payload["text"].split("\n")
        self.assertEqual(lines[0], "☀️ [식단선생] 오늘의 특가 TOP 5")
        numbered = [line for line in lines if line[:3] in ("1. ", "2. ", "3. ", "4. ", "5. ")]
        self.assertEqual(len(numbered), 5)
        self.assertEqual(numbered[0], "1. 골드박스 6 — <b><u>20,000원</u></b>")
        for line in numbered:
            self.assertRegex(line, r" — <b><u>[\d,]+원</u></b>$")
        first_index = lines.index(numbered[0])
        self.assertEqual(lines[first_index + 1], "https://link.coupang.com/re/AFFSDP?pageKey=G6")
        self.assertNotIn("<a href", payload["text"])
        url_lines = [line for line in lines if line.startswith("https://link.coupang.com/")]
        self.assertEqual(len(url_lines), 5)
        self.assertIn("골드박스 2", "\n".join(numbered))
        self.assertNotIn("골드박스 1", "\n".join(numbered))  # 가장 싼 6번째는 제외
        self.assertEqual(
            lines[-2],
            "🕒 09:07 KST 기준",
        )
        self.assertEqual(
            lines[-1],
            "※ 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
        )
        self.assertEqual(
            lines[-3],
            "<blockquote><b>💡 와우할인과 쿠폰은 별도로 적용되어 파격적인 가격이 적용될 수 있으니 꼭 확인해 보세요!</b></blockquote>",
        )
        # price_history.json _meta 에 오늘 KST 날짜 기록
        self.assertEqual(self.read_history()["_meta"]["morningDigestDate"], "2026-12-31")

        # 같은 날 두 번째 실행(30분 뒤)에서는 다시 보내지 않는다
        self.set_kst(9, 37)
        self.telegram_calls.clear()
        code, data, _ = self.run_main(goldbox, {}, self.telegram_env())
        self.assertEqual(code, 0)
        self.assertEqual(self.digest_calls(), [])

    def test_morning_digest_not_sent_outside_window(self):
        goldbox = goldbox_payload([product("G1", "골드박스 1", 10000)])
        for hour, minute in ((7, 59), (11, 0), (14, 0), (22, 30)):
            self.set_kst(hour, minute)
            self.telegram_calls.clear()
            code, _, _ = self.run_main(goldbox, {}, self.telegram_env())
            self.assertEqual(code, 0)
            self.assertEqual(self.digest_calls(), [], (hour, minute))
        self.assertNotIn("morningDigestDate", self.read_history().get("_meta", {}))

    def test_morning_digest_priority_lowest30d_discount_price(self):
        stamp = self.set_kst(9, 30)
        deals = [
            {"id": "A", "title": "일반 비싼", "price": 50000, "url": "https://x/a",
             "badge": "골드박스", "source": "goldbox"},
            {"id": "B", "title": "30일 최저가", "price": 12000, "url": "https://x/b",
             "badge": "골드박스", "source": "goldbox", "isLowest30d": True, "priceDropPct": 10},
            {"id": "C", "title": "할인율 높은", "price": 8000, "url": "https://x/c",
             "badge": "골드박스", "source": "goldbox", "priceDropPct": 40},
            {"id": "D", "title": "검색 딜", "price": 999999, "url": "https://x/d", "source": "search"},
        ]
        text = self.mod.build_morning_digest(deals, now=stamp)
        lines = [line for line in text.split("\n") if line[:3] in ("1. ", "2. ", "3. ")]
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[0].startswith("1. 30일 최저가 — <b><u>12,000원</u></b>"))
        self.assertTrue(lines[1].startswith("2. 할인율 높은 — <b><u>8,000원</u></b>"))
        self.assertTrue(lines[2].startswith("3. 일반 비싼 — <b><u>50,000원</u></b>"))
        self.assertNotIn("검색 딜", text)  # 골드박스가 있으면 골드박스에서만 뽑는다

    def test_morning_digest_html_escapes_title_and_falls_back_without_goldbox(self):
        stamp = self.set_kst(8, 0)
        deals = [
            {"id": "S1", "title": "검색 <특가> & 상품", "price": 7000,
             "url": "https://x/s?a=1&b=2", "source": "search"},
        ]
        text = self.mod.build_morning_digest(deals, now=stamp)
        self.assertIn("1. 검색 &lt;특가&gt; &amp; 상품 — <b><u>7,000원</u></b>\nhttps://x/s?a=1&amp;b=2", text)
        self.assertIn(self.mod.TELEGRAM_WOW_HINT, text)
        self.assertNotIn("<a href", text)
        self.assertNotIn('href="', text)
        self.assertNotIn("</a>", text)
        self.assertIn("🕒 08:00 KST 기준", text)

    def test_morning_digest_failure_not_recorded_and_retries(self):
        self.set_kst(9, 0)
        goldbox = goldbox_payload([product("G1", "골드박스 1", 10000)])

        def fail_digest(token, method, payload):
            if method == "sendMessage":
                raise RuntimeError("Telegram API HTTP 500: server error")
            return {"ok": True}

        self.telegram_handler = fail_digest
        code, _, _ = self.run_main(goldbox, {}, self.telegram_env())
        self.assertEqual(code, 0)
        self.assertNotIn("morningDigestDate", self.read_history().get("_meta", {}))

        self.set_kst(9, 30)
        self.telegram_calls.clear()
        self.telegram_handler = lambda token, method, payload: {"ok": True}
        code, _, _ = self.run_main(goldbox, {}, self.telegram_env())
        self.assertEqual(code, 0)
        self.assertEqual(len(self.digest_calls()), 1)
        self.assertEqual(self.read_history()["_meta"]["morningDigestDate"], "2026-12-31")

    def test_morning_digest_skipped_without_telegram_env(self):
        self.set_kst(9, 0)
        goldbox = goldbox_payload([product("G1", "골드박스 1", 10000)])
        code, _, _ = self.run_main(goldbox, {}, {})
        self.assertEqual(code, 0)
        self.assertEqual(self.telegram_calls, [])
        self.assertNotIn("morningDigestDate", self.read_history().get("_meta", {}))

    def test_telegram_caption_checked_time_and_disclosure_at_bottom(self):
        self.set_kst(9, 7)
        caption = self.mod.build_telegram_caption(self.base_telegram_deal())
        lines = caption.split("\n")
        self.assertEqual(lines[-3], "🕒 09:07 KST 확인")
        self.assertEqual(
            lines[-2],
            "<blockquote><b>💡 와우할인과 쿠폰은 별도로 적용되어 파격적인 가격이 적용될 수 있으니 꼭 확인해 보세요!</b></blockquote>",
        )
        self.assertEqual(
            lines[-1],
            "※ 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
        )
        self.assertIn("💰 <b><u>8,000원</u> (와우가? ↓)</b>", caption)

    def test_telegram_caption_footer_survives_long_title(self):
        self.set_kst(18, 45)
        caption = self.mod.build_telegram_caption(
            dict(self.base_telegram_deal(), title="가" * 500)
        )
        self.assertLessEqual(len(caption), self.mod.TELEGRAM_CAPTION_LIMIT)
        self.assertIn("👇 쿠팡에서 바로 보기\nhttps://link.coupang.com/re/AFFSDP?pageKey=1", caption)
        self.assertTrue(
            caption.endswith(
                "🕒 18:45 KST 확인\n"
                "<blockquote><b>💡 와우할인과 쿠폰은 별도로 적용되어 파격적인 가격이 적용될 수 있으니 꼭 확인해 보세요!</b></blockquote>\n"
                "※ 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
            )
        )
        self.assertIn("<blockquote>", caption)
        self.assertIn("</blockquote>", caption)
        self.assertIn("💰 <b><u>8,000원</u> (와우가? ↓)</b>", caption)

    def test_telegram_caption_long_url_keeps_url_and_footer(self):
        self.set_kst(18, 45)
        long_url = "https://link.coupang.com/re/AFFSDP?" + "p=1&" * 90
        caption = self.mod.build_telegram_caption(
            dict(self.base_telegram_deal(), title="가" * 500, url=long_url)
        )
        self.assertLessEqual(len(caption), self.mod.TELEGRAM_CAPTION_LIMIT)
        self.assertIn("👇 쿠팡에서 바로 보기\n" + long_url.replace("&", "&amp;"), caption)
        self.assertIn(self.mod.TELEGRAM_WOW_HINT, caption)
        self.assertTrue(caption.endswith(self.mod.TELEGRAM_CAPTION_DISCLOSURE))
        self.assertNotIn("<a href", caption)

    def test_telegram_caption_omits_url_block_without_http_url(self):
        self.set_kst(12, 0)
        for bad_url in ("", "   ", "link.coupang.com/x"):
            caption = self.mod.build_telegram_caption(
                dict(self.base_telegram_deal(), url=bad_url)
            )
            self.assertNotIn("👇 쿠팡에서 바로 보기", caption)
            self.assertNotIn("<a href", caption)
            self.assertIn("펑크린", caption)
            self.assertIn("🕒 12:00 KST 확인", caption)
            self.assertIn(self.mod.TELEGRAM_WOW_HINT, caption)
            self.assertIn(self.mod.TELEGRAM_CAPTION_DISCLOSURE, caption)

    # ---- v32: 가격 강조 · 와우/쿠폰 안내 blockquote 박스 ----
    def test_price_emphasis_uses_wow_hint_for_rocket_and_coupon_hint_otherwise(self):
        rocket_caption = self.mod.build_telegram_caption(
            self.base_telegram_deal(price=18900, rocket=True)
        )
        self.assertIn("💰 <b><u>18,900원</u> (와우가? ↓)</b>", rocket_caption)
        self.assertNotIn("(쿠폰가? ↓)", rocket_caption)

        plain_caption = self.mod.build_telegram_caption(
            self.base_telegram_deal(price=18900, rocket=False)
        )
        self.assertIn("💰 <b><u>18,900원</u> (쿠폰가? ↓)</b>", plain_caption)
        self.assertNotIn("(와우가? ↓)", plain_caption)

    def test_price_emphasis_keeps_prev_price_strikethrough(self):
        caption = self.mod.build_telegram_caption(
            self.base_telegram_deal(price=8000, rocket=True, prevPrice=10000, priceDropPct=20, isLowest30d=True)
        )
        self.assertIn("💰 <b><u>8,000원</u> (와우가? ↓)</b> <s>10,000원</s>", caption)

    def test_caption_and_digest_include_blockquote_wow_box(self):
        expected_box = (
            "<blockquote><b>💡 와우할인과 쿠폰은 별도로 적용되어 파격적인 가격이 적용될 수 있으니 꼭 확인해 보세요!</b></blockquote>"
        )
        self.assertEqual(self.mod.TELEGRAM_WOW_HINT, expected_box)

        caption = self.mod.build_telegram_caption(self.base_telegram_deal())
        self.assertEqual(caption.count("<blockquote>"), 1)
        self.assertIn(expected_box, caption)

        stamp = self.set_kst(8, 30)
        deals = [
            {"id": "A", "title": "첫 상품", "price": 12000, "url": "https://x/a",
             "badge": "골드박스", "source": "goldbox"},
            {"id": "B", "title": "둘째 상품", "price": 9000, "url": "https://x/b",
             "badge": "골드박스", "source": "goldbox"},
        ]
        text = self.mod.build_morning_digest(deals, now=stamp)
        self.assertEqual(text.count("<blockquote>"), 1)
        self.assertIn(expected_box, text)
        # TOP 5 각 항목 가격도 굵게+밑줄 강조
        self.assertIn("1. 첫 상품 — <b><u>12,000원</u></b>", text)
        self.assertIn("2. 둘째 상품 — <b><u>9,000원</u></b>", text)

    def test_price_emphasis_and_footer_survive_long_titles(self):
        self.set_kst(18, 45)
        caption = self.mod.build_telegram_caption(
            dict(self.base_telegram_deal(title="가" * 2000, rocket=False))
        )
        self.assertLessEqual(len(caption), self.mod.TELEGRAM_CAPTION_LIMIT)
        self.assertIn("💰 <b><u>8,000원</u> (쿠폰가? ↓)</b>", caption)
        self.assertIn(
            "👇 쿠팡에서 바로 보기\nhttps://link.coupang.com/re/AFFSDP?pageKey=1",
            caption,
        )
        self.assertTrue(caption.endswith(
            "<blockquote><b>💡 와우할인과 쿠폰은 별도로 적용되어 파격적인 가격이 적용될 수 있으니 꼭 확인해 보세요!</b></blockquote>\n"
            "※ 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
        ))
        self.assertNotIn("<a href", caption)
        self.assertNotIn("reply_markup", caption)

    def test_send_telegram_deal_has_no_reply_markup(self):
        deal = self.base_telegram_deal()
        calls = []
        with mock.patch.object(
            self.mod, "telegram_api_call",
            side_effect=lambda token, method, payload: calls.append((method, payload)) or {"ok": True},
        ):
            self.mod.send_telegram_deal("123:TOK", "-1001", deal)
        self.assertEqual([c[0] for c in calls], ["sendPhoto"])
        payload = calls[0][1]
        self.assertNotIn("reply_markup", payload)
        self.assertIn("https://link.coupang.com/re/AFFSDP?pageKey=1", payload["caption"])
        self.assertNotIn("<a href", payload["caption"])

        # 이미지가 없으면 sendMessage 로 가고 여기에도 reply_markup 이 없다
        calls.clear()
        with mock.patch.object(
            self.mod, "telegram_api_call",
            side_effect=lambda token, method, payload: calls.append((method, payload)) or {"ok": True},
        ):
            self.mod.send_telegram_deal("123:TOK", "-1001", dict(deal, image=""))
        self.assertEqual([c[0] for c in calls], ["sendMessage"])
        payload = calls[0][1]
        self.assertNotIn("reply_markup", payload)
        self.assertIn("https://link.coupang.com/re/AFFSDP?pageKey=1", payload["text"])

    def test_telegram_api_call_posts_json_and_checks_ok(self):
        captured = {}

        class FakeResponse:
            def __init__(self, body):
                self._body = body

            def read(self):
                return self._body.encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_urlopen(request, timeout=None):
            captured["url"] = request.full_url
            captured["method"] = request.get_method()
            captured["body"] = json.loads(request.data.decode("utf-8"))
            return FakeResponse(json.dumps({"ok": True, "result": {"message_id": 1}}))

        with mock.patch.object(self.mod.urllib.request, "urlopen", side_effect=fake_urlopen):
            result = self.mod.telegram_api_call("123:TOK", "sendMessage", {"chat_id": "1", "text": "hi"})
        self.assertTrue(result["ok"])
        self.assertEqual(captured["url"], "https://api.telegram.org/bot123:TOK/sendMessage")
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(captured["body"]["text"], "hi")

        def fake_error(request, timeout=None):
            return FakeResponse(json.dumps({"ok": False, "description": "Bad Request: chat not found"}))

        with mock.patch.object(self.mod.urllib.request, "urlopen", side_effect=fake_error):
            with self.assertRaises(RuntimeError) as ctx:
                self.mod.telegram_api_call("123:TOK", "sendMessage", {"chat_id": "1", "text": "hi"})
        self.assertIn("chat not found", str(ctx.exception))
        self.assertNotIn("123:TOK", str(ctx.exception))

    # ---- v34: 텔레그램 대가성 문구 공식 표준 강화 ----
    def test_telegram_disclosure_constants_use_official_wording(self):
        self.assertEqual(
            self.mod.TELEGRAM_CAPTION_DISCLOSURE,
            "※ 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
        )
        self.assertEqual(
            self.mod.TELEGRAM_DIGEST_FOOTER % "09:07",
            "🕒 09:07 KST 기준\n"
            "※ 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
        )
        self.assertEqual(
            self.mod.GMARKET_CURATOR_DISCLOSURE,
            "※ 이 게시물은 G마켓 큐레이터 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
        )

    def test_caption_and_digest_end_with_full_disclosure(self):
        self.set_kst(9, 7)
        caption = self.mod.build_telegram_caption(self.base_telegram_deal())
        self.assertTrue(caption.endswith(self.mod.TELEGRAM_CAPTION_DISCLOSURE))
        self.assertEqual(caption.count("쿠팡 파트너스 활동의 일환으로"), 1)
        self.assertNotIn("수수료를 받을 수 있어요", caption)

        deals = [{"id": "A", "title": "상품", "price": 10000, "url": "https://x/a",
                  "badge": "골드박스", "source": "goldbox"}]
        digest = self.mod.build_morning_digest(deals)
        self.assertTrue(
            digest.endswith(
                "※ 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
            )
        )
        self.assertIn(
            "🕒 09:07 KST 기준\n"
            "※ 이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
            digest,
        )
        self.assertNotIn("일정 수수료를 받을 수 있어요", digest)

    def test_disclosure_not_trimmed_at_1024_limit(self):
        self.set_kst(18, 45)
        long_url = "https://link.coupang.com/re/AFFSDP?" + "p=1&" * 90
        caption = self.mod.build_telegram_caption(
            dict(self.base_telegram_deal(title="가" * 3000, url=long_url))
        )
        self.assertLessEqual(len(caption), self.mod.TELEGRAM_CAPTION_LIMIT)
        self.assertTrue(caption.endswith(self.mod.TELEGRAM_CAPTION_DISCLOSURE))
        self.assertIn(self.mod.TELEGRAM_WOW_HINT, caption)
        self.assertIn("🕒 18:45 KST 확인", caption)
        self.assertEqual(caption.count("쿠팡 파트너스 활동의 일환으로"), 1)

    def test_gmarket_deals_get_gmarket_curator_disclosure(self):
        gm = self.base_telegram_deal(mall="gmarket", badge="쿠폰가", rocket=False)
        self.assertEqual(self.mod.telegram_disclosure_for(gm), self.mod.GMARKET_CURATOR_DISCLOSURE)
        caption = self.mod.build_telegram_caption(gm)
        self.assertTrue(caption.endswith(self.mod.GMARKET_CURATOR_DISCLOSURE))
        self.assertNotIn("쿠팡 파트너스", caption)
        self.assertEqual(
            self.mod.telegram_disclosure_for(self.base_telegram_deal()),
            self.mod.TELEGRAM_CAPTION_DISCLOSURE,
        )


if __name__ == "__main__":
    unittest.main()
