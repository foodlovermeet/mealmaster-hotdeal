#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""텔레그램 정예 알림(3사 합산 1회 최대 3건 · G마켓/최저가 우선) 테스트."""

import importlib.util
import json
import os
import tempfile
import unittest
from datetime import datetime
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_PATH = os.path.join(REPO_ROOT, "scripts", "fetch_coupang_deals.py")


def load_module():
    spec = importlib.util.spec_from_file_location("fetch_coupang_deals_elite_test", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def gmarket_deal(deal_id, **overrides):
    deal = {
        "id": deal_id,
        "mall": "gmarket",
        "title": "G마켓 %s" % deal_id,
        "price": 20900,
        "originalPrice": 33000,
        "discountRate": 37,
        "imageUrl": "https://img.example.com/%s.jpg" % deal_id,
        "affiliateUrl": "https://link.gmarket.co.kr/%s" % deal_id,
        "isStarDelivery": False,
        "onlineLowest": False,
        "flashSale": False,
        "expiresAt": "2027-01-02T23:59:59+09:00",
    }
    deal.update(overrides)
    return deal


def toss_deal(deal_id, **overrides):
    deal = {
        "id": deal_id,
        "mall": "toss",
        "title": "토스 %s" % deal_id,
        "price": None,
        "imageUrl": "https://img.example.com/%s.jpg" % deal_id,
        "affiliateUrl": "https://toss.shopping/_m/%s" % deal_id,
        "rating": 4.0,
        "reviewCount": 100,
        "flashSale": False,
        "lowest30d": False,
        "isNextDay": False,
        "expiresAt": "2027-01-02T23:59:59+09:00",
    }
    deal.update(overrides)
    return deal


def coupang_deal(deal_id, **overrides):
    deal = {
        "id": deal_id,
        "title": "쿠팡 %s" % deal_id,
        "price": 15000,
        "image": "https://img.example.com/%s.jpg" % deal_id,
        "url": "https://link.coupang.com/re/AFFSDP?pageKey=%s" % deal_id,
        "discount_rate": 0,
        "priceDropPct": 0,
        "isLowest30d": False,
        "rocket": False,
        "badge": "",
    }
    deal.update(overrides)
    return deal


class TelegramEliteTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmpdir = tempfile.mkdtemp(prefix="telegram-elite-test-")
        self.sent_path = os.path.join(self.tmpdir, "sent_telegram.json")
        self.history_path = os.path.join(self.tmpdir, "price_history.json")
        self.gmarket_path = os.path.join(self.tmpdir, "gmarket_deals.json")
        self.toss_path = os.path.join(self.tmpdir, "toss_deals.json")
        self.mod.SENT_TELEGRAM_PATH = self.sent_path
        self.mod.PRICE_HISTORY_PATH = self.mod.Path(self.history_path)
        self.mod.GMARKET_DEALS_PATH = self.gmarket_path
        self.mod.TOSS_DEALS_PATH = self.toss_path

        fixed = datetime(2027, 1, 1, 14, 0, 0, tzinfo=self.mod.KST)

        def fake_kst_now(now=None):
            if now is None:
                return fixed
            if now.tzinfo is None:
                now = now.replace(tzinfo=self.mod.KST)
            return now.astimezone(self.mod.KST)

        self.mod.kst_now = fake_kst_now
        self.calls = []

        def fake_telegram(token, method, payload, timeout=None):
            self.calls.append({"method": method, "payload": payload})
            return {"ok": True}

        patcher = mock.patch.object(self.mod, "telegram_api_call", side_effect=fake_telegram)
        patcher.start()
        self.addCleanup(patcher.stop)

        with open(self.history_path, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "window_days": 30, "_meta": {"morningDigestDate": "2027-01-01"},
                       "products": {}}, handle)

    def write_json(self, path, payload):
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)

    def read_meta(self):
        with open(self.history_path, "r", encoding="utf-8") as handle:
            return json.load(handle)["_meta"]

    def env(self):
        return {
            "TELEGRAM_BOT_TOKEN": "123456:TEST-TOKEN",
            "TELEGRAM_CHAT_ID": "-1001234567890",
        }

    def captions(self):
        return [c["payload"].get("caption", c["payload"].get("text", "")) for c in self.calls]

    def test_score_priority_gmarket_lowest_coupang_toss(self):
        self.assertEqual(self.mod.TELEGRAM_TOTAL_MAX_PER_RUN, 3)
        gm_best = gmarket_deal("a", onlineLowest=True, discountRate=40)
        cp_best = coupang_deal("b", isLowest30d=True, priceDropPct=30)
        toss_best = toss_deal("c", flashSale=True, lowest30d=True, isNextDay=True, rating=4.8)
        toss_plain = toss_deal("e")
        self.assertGreater(self.mod.telegram_pick_score(gm_best),
                           self.mod.telegram_pick_score(cp_best))
        self.assertGreater(self.mod.telegram_pick_score(cp_best),
                           self.mod.telegram_pick_score(toss_best))
        self.assertGreater(self.mod.telegram_pick_score(toss_best),
                           self.mod.telegram_pick_score(toss_plain))
        self.assertGreater(self.mod.telegram_pick_score(toss_best),
                           self.mod.telegram_pick_score(coupang_deal("f")))

    def test_combined_cap_three_and_carry_over_unsent(self):
        # G마켓 3 + 쿠팡 2 + 토스 2 = 신규 7건 → 합산 최대 3건만 발송
        self.write_json(self.gmarket_path, {"deals": [
            gmarket_deal("gm-a", onlineLowest=True, discountRate=40),   # 480
            gmarket_deal("gm-b", flashSale=True, discountRate=10),      # 380
            gmarket_deal("gm-c", discountRate=5),                       # 310
        ]})
        self.write_json(self.toss_path, {"deals": [
            toss_deal("toss-f", flashSale=True, lowest30d=True, isNextDay=True, rating=4.8),  # 259
            toss_deal("toss-g"),                                        # 124
        ]})
        coupang = [
            coupang_deal("cp-d", isLowest30d=True, priceDropPct=30),    # 360
            coupang_deal("cp-e"),                                       # 200
        ]

        with mock.patch.dict(os.environ, self.env(), clear=True):
            first = self.mod.notify_telegram_all(coupang, previous_ids=[])

        self.assertEqual(first, 3)
        self.assertEqual(len(self.calls), 3)
        caps = self.captions()
        self.assertIn("gm-a", caps[0])
        self.assertIn("gm-b", caps[1])
        self.assertIn("cp-d", caps[2])
        self.assertNotIn("toss-f", "\n".join(caps))
        # 실제 발송된 건만 각 몰 이력에 기록
        meta = self.read_meta()
        self.assertEqual(sorted(meta["sentGmarketIds"]), ["gm-a", "gm-b"])
        self.assertNotIn("sentTossIds", meta)
        with open(self.sent_path, "r", encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["sent_ids"], ["cp-d"])
        self.assertEqual(meta["morningDigestDate"], "2027-01-01")

        # 2회차: 탈락 후보(gm-c 310, toss-f 259, cp-e 200, toss-g 124) 중 상위 3건
        self.calls.clear()
        with mock.patch.dict(os.environ, self.env(), clear=True):
            second = self.mod.notify_telegram_all(coupang, previous_ids=[])
        self.assertEqual(second, 3)
        caps = self.captions()
        self.assertIn("gm-c", caps[0])
        self.assertIn("toss-f", caps[1])
        self.assertIn("cp-e", caps[2])
        meta = self.read_meta()
        self.assertEqual(sorted(meta["sentGmarketIds"]), ["gm-a", "gm-b", "gm-c"])
        self.assertEqual(meta["sentTossIds"], ["toss-f"])
        with open(self.sent_path, "r", encoding="utf-8") as handle:
            self.assertEqual(sorted(json.load(handle)["sent_ids"]), ["cp-d", "cp-e"])

        # 3회차: 마지막 남은 toss-g 1건 → 4회차는 0건
        self.calls.clear()
        with mock.patch.dict(os.environ, self.env(), clear=True):
            third = self.mod.notify_telegram_all(coupang, previous_ids=[])
            fourth = self.mod.notify_telegram_all(coupang, previous_ids=[])
        self.assertEqual(third, 1)
        self.assertEqual(fourth, 0)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.read_meta()["sentTossIds"], ["toss-f", "toss-g"])

    def test_no_env_or_no_candidates_touches_nothing(self):
        self.write_json(self.gmarket_path, {"deals": [gmarket_deal("gm-a", onlineLowest=True)]})
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.mod.notify_telegram_all([coupang_deal("cp-d")]), 0)
        self.assertEqual(self.calls, [])
        self.assertFalse(os.path.exists(self.sent_path))

    def test_digest_and_quiet_policy_constants_preserved(self):
        self.assertEqual(self.mod.TELEGRAM_DIGEST_TOP_N, 5)
        self.assertEqual(self.mod.TELEGRAM_DIGEST_START_HOUR, 8)
        self.assertEqual(self.mod.TELEGRAM_DIGEST_END_HOUR, 11)
        self.assertEqual(self.mod.TELEGRAM_QUIET_START_HOUR, 22)
        self.assertEqual(self.mod.TELEGRAM_QUIET_END_HOUR, 8)
        self.assertEqual(self.mod.TELEGRAM_MAX_PER_RUN, 5)
        self.assertEqual(self.mod.GMARKET_TELEGRAM_MAX_PER_RUN, 5)
        self.assertEqual(self.mod.TOSS_TELEGRAM_MAX_PER_RUN, 5)


if __name__ == "__main__":
    unittest.main()
