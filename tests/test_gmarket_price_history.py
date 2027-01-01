#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G마켓 30일 최저가 추적 테스트 (gmarket:<id> 네임스페이스 · isLowest30d 반영)."""

import importlib.util
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_PATH = os.path.join(REPO_ROOT, "scripts", "fetch_coupang_deals.py")


def load_module():
    spec = importlib.util.spec_from_file_location("fetch_coupang_deals_gm_history_test", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def gmarket_deal(deal_id, price, **overrides):
    deal = {
        "id": deal_id,
        "mall": "gmarket",
        "title": "G마켓 상품 %s" % deal_id,
        "price": price,
        "originalPrice": price + 5000,
        "discountRate": 20,
        "imageUrl": "https://img.example.com/%s.jpg" % deal_id,
        "affiliateUrl": "https://link.gmarket.co.kr/%s" % deal_id,
        "category": "생수·음료",
        "badge": "쿠폰가",
        "isStarDelivery": True,
        "isFreeShipping": True,
        "onlineLowest": True,
        "flashSale": False,
        "expiresAt": None,
        "createdAt": "2027-01-01T09:00:00+09:00",
    }
    deal.update(overrides)
    return deal


class GmarketPriceHistoryTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmpdir = tempfile.mkdtemp(prefix="gmarket-history-test-")
        self.gmarket_path = os.path.join(self.tmpdir, "gmarket_deals.json")
        self.history_path = os.path.join(self.tmpdir, "price_history.json")

    def write_gmarket(self, deals):
        with open(self.gmarket_path, "w", encoding="utf-8") as handle:
            json.dump({"updatedAt": "2027-01-01T09:00:00+09:00", "deals": deals},
                      handle, ensure_ascii=False)

    def read_gmarket(self):
        with open(self.gmarket_path, "r", encoding="utf-8") as handle:
            return json.load(handle)

    def write_history(self, products, meta=None):
        with open(self.history_path, "w", encoding="utf-8") as handle:
            json.dump({
                "version": 1,
                "updated_at": "2026-12-31T05:00:00+00:00",
                "window_days": 30,
                "count": len(products),
                "_meta": meta or {},
                "products": products,
            }, handle, ensure_ascii=False)

    def read_history(self):
        with open(self.history_path, "r", encoding="utf-8") as handle:
            return json.load(handle)

    def test_first_day_seeds_namespaced_keys_without_false_lowest_badge(self):
        coupon_entry = {
            "lastPrice": 9900,
            "lastSeen": "2026-12-31T05:00:00+00:00",
            "points": [["2026-12-30", 9900], ["2026-12-31", 9900]],
        }
        meta = {"morningDigestDate": "2027-01-01", "sentGmarketIds": ["gm-1"],
                "sentTossIds": ["toss-1"]}
        self.write_history({"gm-1": coupon_entry, "coupang-2": coupon_entry}, meta=meta)
        self.write_gmarket([gmarket_deal("gm-1", 10000), gmarket_deal("gm-2", 20000)])

        now = datetime(2027, 1, 1, 5, 0, 0, tzinfo=timezone.utc)
        count = self.mod.update_gmarket_price_history(
            gmarket_path=self.gmarket_path, history_path=self.history_path, now=now)
        self.assertEqual(count, 2)

        history = self.read_history()
        # 기존 쿠팡 이력·_meta 100% 보존
        self.assertEqual(history["products"]["gm-1"], coupon_entry)
        self.assertEqual(history["products"]["coupang-2"], coupon_entry)
        self.assertEqual(history["_meta"], meta)
        # gmarket:<id> 로 분리 저장
        gm1 = history["products"]["gmarket:gm-1"]
        self.assertEqual(gm1["lastPrice"], 10000)
        self.assertEqual(gm1["points"], [["2027-01-01", 10000]])
        gm2 = history["products"]["gmarket:gm-2"]
        self.assertEqual(gm2["points"], [["2027-01-01", 20000]])
        # 최초 관측일에는 30일 최저가 배지가 붙지 않는다 (쿠팡과 동일 기준)
        data = self.read_gmarket()
        for deal in data["deals"]:
            self.assertIs(deal["isLowest30d"], False)
            self.assertNotIn("prevPrice", deal)
            self.assertNotIn("priceDropPct", deal)
        # 기존 항목·필드 보존
        self.assertEqual(data["updatedAt"], "2027-01-01T09:00:00+09:00")
        self.assertEqual([d["id"] for d in data["deals"]], ["gm-1", "gm-2"])
        self.assertEqual(data["deals"][0]["title"], "G마켓 상품 gm-1")
        self.assertEqual(data["deals"][0]["onlineLowest"], True)

    def test_drop_sets_lowest30d_and_prev_price_like_coupang(self):
        self.write_history({
            "gmarket:gm-1": {
                "lastPrice": 12000,
                "lastSeen": "2026-12-31T05:00:00+00:00",
                "points": [["2026-12-30", 15000], ["2026-12-31", 12000]],
            },
        }, meta={"sentGmarketIds": ["gm-1"]})
        self.write_gmarket([
            gmarket_deal("gm-1", 10000),
            gmarket_deal("gm-2", 20000),
        ])

        now = datetime(2027, 1, 1, 5, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(self.mod.update_gmarket_price_history(
            gmarket_path=self.gmarket_path, history_path=self.history_path, now=now), 2)

        deals = {d["id"]: d for d in self.read_gmarket()["deals"]}
        self.assertIs(deals["gm-1"]["isLowest30d"], True)
        self.assertEqual(deals["gm-1"]["prevPrice"], 15000)
        self.assertEqual(deals["gm-1"]["priceDropPct"], 33)
        self.assertIs(deals["gm-2"]["isLowest30d"], False)

        history = self.read_history()
        self.assertEqual(
            history["products"]["gmarket:gm-1"]["points"],
            [["2026-12-30", 15000], ["2026-12-31", 12000], ["2027-01-01", 10000]],
        )
        self.assertEqual(history["_meta"]["sentGmarketIds"], ["gm-1"])

    def test_same_day_takes_min_price_and_clears_stale_badge_on_rebound(self):
        self.write_history({
            "gmarket:gm-1": {
                "lastPrice": 10000,
                "lastSeen": "2026-12-31T05:00:00+00:00",
                "points": [["2026-12-30", 12000], ["2026-12-31", 10000]],
            },
        })
        self.write_gmarket([gmarket_deal("gm-1", 11000, isLowest30d=True, prevPrice=99999,
                                         priceDropPct=77)])
        now = datetime(2027, 1, 1, 5, 0, 0, tzinfo=timezone.utc)
        self.mod.update_gmarket_price_history(
            gmarket_path=self.gmarket_path, history_path=self.history_path, now=now)

        deal = self.read_gmarket()["deals"][0]
        # 11,000원은 30일 최저가(10,000원)가 아니다 → 옛 배지 제거
        self.assertIs(deal["isLowest30d"], False)
        self.assertEqual(deal["prevPrice"], 12000)
        self.assertEqual(deal["priceDropPct"], 8)

        # 같은 날 더 낮은 9,000원으로 다시 관측되면 하루 1개 최저가 포인트로 갱신
        self.write_gmarket([gmarket_deal("gm-1", 9000)])
        self.mod.update_gmarket_price_history(
            gmarket_path=self.gmarket_path, history_path=self.history_path, now=now)
        history = self.read_history()
        self.assertEqual(history["products"]["gmarket:gm-1"]["points"][-1],
                         ["2027-01-01", 9000])
        self.assertEqual(len(history["products"]["gmarket:gm-1"]["points"]), 3)

    def test_missing_file_or_empty_deals_is_safe(self):
        self.assertEqual(self.mod.update_gmarket_price_history(
            gmarket_path=self.gmarket_path, history_path=self.history_path), 0)
        self.write_gmarket([])
        self.assertEqual(self.mod.update_gmarket_price_history(
            gmarket_path=self.gmarket_path, history_path=self.history_path), 0)

    def test_real_gmarket_file_has_40_items_and_is_preserved_by_tracking(self):
        real_gmarket = os.path.join(REPO_ROOT, "data", "gmarket_deals.json")
        with open(real_gmarket, "r", encoding="utf-8") as handle:
            original = json.load(handle)
        self.assertEqual(len(original["deals"]), 40)
        temp_gmarket = os.path.join(self.tmpdir, "real_copy.json")
        with open(temp_gmarket, "w", encoding="utf-8") as handle:
            json.dump(original, handle, ensure_ascii=False)
        now = datetime(2027, 1, 1, 5, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(self.mod.update_gmarket_price_history(
            gmarket_path=temp_gmarket, history_path=self.history_path, now=now), 40)
        with open(temp_gmarket, "r", encoding="utf-8") as handle:
            after = json.load(handle)
        self.assertEqual(len(after["deals"]), 40)
        tracking = ("isLowest30d", "prevPrice", "priceDropPct")
        for old, new in zip(original["deals"], after["deals"]):
            self.assertEqual(
                {k: v for k, v in new.items() if k not in tracking},
                {k: v for k, v in old.items() if k not in tracking},
            )
        history = self.read_history()
        self.assertEqual(len([k for k in history["products"] if k.startswith("gmarket:")]), 40)


if __name__ == "__main__":
    unittest.main()
