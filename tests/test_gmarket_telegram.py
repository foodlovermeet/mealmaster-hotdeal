#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G마켓 딜 텔레그램 자동 발송 테스트 (mock, 네트워크 없음).

확인 항목:
  · data/gmarket_deals.json 의 유효한 신규 G마켓 딜만 발송 + 중복 발송 0건
  · 만료(expiresAt <= now) 딜 미발송, expiresAt 없으면 발송
  · 캡션: G마켓 큐레이터 대가성 문구 포함 · 쿠팡 파트너스 문구/쿠팡 언급 없음
           온라인 최저가/플래시세일 강조 · 쿠폰가/스타배송 · 마감 시각 · 평문 URL
  · 1회 최대 5건 상한(GMARKET_TELEGRAM_MAX_PER_RUN), 우선순위
  · 발송 이력은 price_history.json `_meta.sentGmarketIds` (최근 500개 유지)
  · data/gmarket_deals.json 은 읽기만 하고 절대 쓰지 않음
  · TELEGRAM_BOT_TOKEN·TELEGRAM_CHAT_ID 없으면 조용히 skip
  · 이미지(sendPhoto) 실패 시 sendMessage 폴백 · 야간 무음(disable_notification)
  · main() 통합: 쿠팡 발송 직후 G마켓 딜도 자동 발송되고 상태가 저장됨
"""

import importlib.util
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_PATH = os.path.join(REPO_ROOT, "scripts", "fetch_coupang_deals.py")


def load_module():
    spec = importlib.util.spec_from_file_location("fetch_coupang_deals_gm_tg_test", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def gmarket_deal(deal_id, **overrides):
    deal = {
        "id": deal_id,
        "mall": "gmarket",
        "title": "테스트 G마켓 특가 %s" % deal_id,
        "price": 20900,
        "originalPrice": 33000,
        "discountRate": 37,
        "imageUrl": "https://img.example.com/%s.jpg" % deal_id,
        "affiliateUrl": "https://link.gmarket.co.kr/%s" % deal_id,
        "category": "생수·음료",
        "badge": "쿠폰가",
        "isStarDelivery": True,
        "isFreeShipping": True,
        "onlineLowest": True,
        "flashSale": False,
        "expiresAt": "2027-01-01T23:59:59+09:00",
        "unitPriceText": "1캔당 498원",
    }
    deal.update(overrides)
    return deal


def product(pid, name, price, rocket=False):
    return {
        "productId": pid,
        "productName": name,
        "productPrice": price,
        "productImage": "https://img.example.com/%s.jpg" % pid,
        "productUrl": "https://link.coupang.com/re/AFFSDP?pageKey=%s" % pid,
        "isRocket": rocket,
        "isFreeShipping": False,
    }


class GmarketTelegramTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmpdir = tempfile.mkdtemp(prefix="gmarket-telegram-test-")
        self.deals_path = os.path.join(self.tmpdir, "deals.json")
        self.sent_path = os.path.join(self.tmpdir, "sent_telegram.json")
        self.history_path = os.path.join(self.tmpdir, "price_history.json")
        self.gmarket_path = os.path.join(self.tmpdir, "gmarket_deals.json")
        self.mod.DEALS_PATH = self.deals_path
        self.mod.SENT_TELEGRAM_PATH = self.sent_path
        self.mod.PRICE_HISTORY_PATH = self.mod.Path(self.history_path)
        self.mod.GMARKET_DEALS_PATH = self.gmarket_path
        # v36: 실제 data/toss_deals.json 과도 격리 (테스트에서는 없는 임시 경로)
        self.toss_path = os.path.join(self.tmpdir, "toss_deals.json")
        self.mod.TOSS_DEALS_PATH = self.toss_path
        self.mod.time.sleep = lambda seconds: None

        self.telegram_calls = []
        self.telegram_handler = lambda token, method, payload: {"ok": True}
        self.telegram_patch = mock.patch.object(
            self.mod, "telegram_api_call", side_effect=self._fake_telegram
        )
        self.telegram_patch.start()
        self.addCleanup(self.telegram_patch.stop)

        self.set_kst(14, 0)

    def _fake_telegram(self, token, method, payload, timeout=None):
        self.telegram_calls.append({"token": token, "method": method, "payload": payload})
        return self.telegram_handler(token, method, payload)

    def set_kst(self, hour, minute=0, day=1):
        fixed = datetime(2027, 1, day, hour, minute, 0, tzinfo=self.mod.KST)

        def fake_kst_now(now=None):
            if now is None:
                return fixed
            if now.tzinfo is None:
                now = now.replace(tzinfo=self.mod.KST)
            return now.astimezone(self.mod.KST)

        self.mod.kst_now = fake_kst_now
        self.fixed = fixed
        return fixed

    def write_gmarket(self, deals):
        with open(self.gmarket_path, "w", encoding="utf-8") as handle:
            json.dump({"updatedAt": "2027-01-01T14:00:00+09:00", "deals": deals},
                      handle, ensure_ascii=False, indent=2)

    def write_history(self, meta=None):
        with open(self.history_path, "w", encoding="utf-8") as handle:
            json.dump({
                "version": 1,
                "updated_at": "2027-01-01T05:00:00+00:00",
                "window_days": 30,
                "count": 0,
                "_meta": meta or {},
                "products": {},
            }, handle, ensure_ascii=False)

    def read_history(self):
        with open(self.history_path, "r", encoding="utf-8") as handle:
            return json.load(handle)

    def telegram_env(self, **extra):
        env = {
            "TELEGRAM_BOT_TOKEN": "123456:TEST-TOKEN",
            "TELEGRAM_CHAT_ID": "-1001234567890",
        }
        env.update(extra)
        return env

    # ---- 신규 발송 + 중복 0건 ----
    def test_sends_new_valid_deals_once_and_never_resends(self):
        self.write_history({"morningDigestDate": "2027-01-01"})
        self.write_gmarket([
            gmarket_deal("gm-1"),
            gmarket_deal("gm-2", onlineLowest=False, flashSale=True),
        ])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            first = self.mod.notify_gmarket_telegram()
            second = self.mod.notify_gmarket_telegram()

        self.assertEqual(first, 2)
        self.assertEqual(second, 0)
        self.assertEqual(len(self.telegram_calls), 2)
        captions = [c["payload"]["caption"] for c in self.telegram_calls]
        self.assertTrue(any("테스트 G마켓 특가 gm-1" in c for c in captions))
        self.assertTrue(any("테스트 G마켓 특가 gm-2" in c for c in captions))
        meta = self.read_history()["_meta"]
        self.assertEqual(sorted(meta["sentGmarketIds"]), ["gm-1", "gm-2"])
        # 기존 _meta 키 보존
        self.assertEqual(meta["morningDigestDate"], "2027-01-01")

    def test_next_run_sends_only_newly_added_deal(self):
        self.write_gmarket([gmarket_deal("gm-1")])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_gmarket_telegram(), 1)
            self.assertEqual(self.mod.notify_gmarket_telegram(), 0)
            self.write_gmarket([gmarket_deal("gm-1"), gmarket_deal("gm-new")])
            self.assertEqual(self.mod.notify_gmarket_telegram(), 1)
        captions = [c["payload"]["caption"] for c in self.telegram_calls]
        self.assertEqual(len(captions), 2)
        self.assertIn("gm-new", captions[1])
        self.assertEqual(self.read_history()["_meta"]["sentGmarketIds"], ["gm-1", "gm-new"])

    # ---- 만료 딜 미발송 ----
    def test_expired_deals_are_not_sent(self):
        self.write_gmarket([
            gmarket_deal("gm-expired", expiresAt="2027-01-01T13:59:59+09:00"),
            gmarket_deal("gm-boundary", expiresAt="2027-01-01T14:00:00+09:00"),  # == now
            gmarket_deal("gm-valid", expiresAt="2027-01-01T14:00:01+09:00"),
            gmarket_deal("gm-no-expiry", expiresAt=None),
        ])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            sent = self.mod.notify_gmarket_telegram()
        self.assertEqual(sent, 2)
        captions = "\n".join(c["payload"]["caption"] for c in self.telegram_calls)
        self.assertIn("gm-valid", captions)
        self.assertIn("gm-no-expiry", captions)
        self.assertNotIn("gm-expired", captions)
        self.assertNotIn("gm-boundary", captions)
        sent_ids = self.read_history()["_meta"]["sentGmarketIds"]
        self.assertEqual(sorted(sent_ids), ["gm-no-expiry", "gm-valid"])
        # expiresAt 없는 딜은 마감 줄이 없다
        no_expiry = [c for c in self.telegram_calls if "gm-no-expiry" in c["payload"]["caption"]][0]
        self.assertNotIn("⏰ 마감", no_expiry["payload"]["caption"])

    # ---- 캡션: G마켓 대가성 문구 · 쿠팡 문구 없음 · 배지/마감/평문 URL ----
    def test_gmarket_caption_disclosure_and_no_coupang_wording(self):
        self.write_gmarket([gmarket_deal(
            "gm-cap",
            title="펩시 <제로라임> & 210mlx30캔",
            badge="쿠폰가",
            isStarDelivery=True,
            onlineLowest=True,
            flashSale=True,
            expiresAt="2027-01-01T23:59:59+09:00",
        )])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_gmarket_telegram(), 1)

        payload = self.telegram_calls[0]["payload"]
        caption = payload["caption"]
        self.assertEqual(self.telegram_calls[0]["method"], "sendPhoto")
        self.assertEqual(payload["photo"], "https://img.example.com/gm-cap.jpg")
        self.assertNotIn("reply_markup", payload)
        # 대가성 문구: G마켓 큐레이터 문구만, 쿠팡 문구/언급 없음
        self.assertTrue(caption.endswith(self.mod.GMARKET_CURATOR_DISCLOSURE))
        self.assertIn("G마켓 큐레이터 활동의 일환으로", caption)
        self.assertNotIn("쿠팡 파트너스", caption)
        self.assertNotIn("쿠팡", caption)
        self.assertNotIn("와우", caption)
        # 배지 강조 · 쿠폰가/스타배송 표시
        self.assertIn("🏆 <b>온라인 최저가!</b>", caption)
        self.assertIn("⚡ <b>플래시세일!</b>", caption)
        self.assertIn("G마켓", caption)
        self.assertIn("쿠폰가", caption)
        self.assertIn("스타배송", caption)
        # 가격 · 할인율 · 원가 취소선
        self.assertIn("20,900원", caption)
        self.assertIn("-37%", caption)
        self.assertIn("<s>33,000원</s>", caption)
        # HTML 이스케이프
        self.assertIn("&lt;제로라임&gt; &amp;", caption)
        self.assertNotIn("<제로라임>", caption)
        # 마감 시각(KST) 안내
        self.assertIn("⏰ 마감 2027-01-01 23:59 KST", caption)
        # 평문 URL · 버튼/<a href> 없음
        self.assertIn("👇 G마켓에서 바로 보기\nhttps://link.gmarket.co.kr/gm-cap", caption)
        self.assertNotIn("<a href", caption)
        self.assertNotIn('href="', caption)
        self.assertLessEqual(len(caption), self.mod.TELEGRAM_CAPTION_LIMIT)

    def test_gmarket_long_title_caption_keeps_disclosure_within_limit(self):
        self.write_gmarket([gmarket_deal("gm-long", title="가" * 3000)])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_gmarket_telegram(), 1)
        caption = self.telegram_calls[0]["payload"]["caption"]
        self.assertLessEqual(len(caption), self.mod.TELEGRAM_CAPTION_LIMIT)
        self.assertTrue(caption.endswith(self.mod.GMARKET_CURATOR_DISCLOSURE))
        self.assertIn("https://link.gmarket.co.kr/gm-long", caption)

    # ---- 3사 합산 1회 최대 3건 상한 ----
    def test_max_three_per_run_and_priority(self):
        self.assertEqual(self.mod.GMARKET_TELEGRAM_MAX_PER_RUN, 5)
        self.assertEqual(self.mod.TELEGRAM_TOTAL_MAX_PER_RUN, 3)
        deals = [gmarket_deal("gm-%d" % i, onlineLowest=False, flashSale=False, discountRate=10)
                 for i in range(1, 8)]
        deals[5]["flashSale"] = True   # gm-6 flashSale 최우선
        deals[2]["onlineLowest"] = True  # gm-3 onlineLowest 최우선
        self.write_gmarket(deals)
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            first = self.mod.notify_gmarket_telegram()
            self.assertEqual(first, 3)
            self.assertEqual(len(self.telegram_calls), 3)
            captions = [c["payload"]["caption"] for c in self.telegram_calls]
            # 우선순위(온라인 최저가 → 플래시세일 → ID 순)가 먼저 나간다
            self.assertIn("gm-3", captions[0])
            self.assertIn("gm-6", captions[1])
            self.assertIn("gm-1", captions[2])
            # 실제 발송된 건만 sentGmarketIds 에 기록 → 탈락 후보는 다음 회차에 이어서 발송
            self.assertEqual(sorted(self.read_history()["_meta"]["sentGmarketIds"]),
                             ["gm-1", "gm-3", "gm-6"])
            second = self.mod.notify_gmarket_telegram()
            self.assertEqual(second, 3)
            self.assertEqual(len(self.telegram_calls), 6)
            third = self.mod.notify_gmarket_telegram()
            self.assertEqual(third, 1)
            self.assertEqual(len(self.telegram_calls), 7)
            fourth = self.mod.notify_gmarket_telegram()
            self.assertEqual(fourth, 0)
        self.assertEqual(len(self.read_history()["_meta"]["sentGmarketIds"]), 7)

    # ---- 발송 이력은 최근 500개 유지 ----
    def test_sent_history_keeps_latest_500_and_preserves_other_meta(self):
        self.assertEqual(self.mod.GMARKET_SENT_LIMIT, 500)
        self.write_history({"morningDigestDate": "2027-01-01", "other": "keep"})
        ids = ["gm-%03d" % i for i in range(510)]
        self.mod.save_sent_gmarket_ids(ids, path=self.history_path, now=self.fixed)
        meta = self.read_history()["_meta"]
        self.assertEqual(len(meta["sentGmarketIds"]), 500)
        self.assertEqual(meta["sentGmarketIds"][0], "gm-010")
        self.assertEqual(meta["sentGmarketIds"][-1], "gm-509")
        self.assertEqual(meta["morningDigestDate"], "2027-01-01")
        self.assertEqual(meta["other"], "keep")

    # ---- gmarket_deals.json 은 읽기만 함 ----
    def test_gmarket_file_is_never_written(self):
        self.write_gmarket([gmarket_deal("gm-ro")])
        with open(self.gmarket_path, "rb") as handle:
            before = handle.read()
        before_files = sorted(os.listdir(self.tmpdir))
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_gmarket_telegram(), 1)
            self.assertEqual(self.mod.notify_gmarket_telegram(), 0)
        with open(self.gmarket_path, "rb") as handle:
            after = handle.read()
        self.assertEqual(before, after)
        self.assertFalse(os.path.exists(self.gmarket_path + ".tmp"))
        self.assertEqual(sorted(os.listdir(self.tmpdir)),
                         sorted(set(before_files) | {"price_history.json"}))

    # ---- 텔레그램 환경변수 없으면 조용히 skip ----
    def test_skips_quietly_without_telegram_env(self):
        self.write_gmarket([gmarket_deal("gm-1")])
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.mod.notify_gmarket_telegram(), 0)
        with mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "123:TOK"}, clear=True):
            self.assertEqual(self.mod.notify_gmarket_telegram(), 0)
        with mock.patch.dict(os.environ, {"TELEGRAM_CHAT_ID": "-100"}, clear=True):
            self.assertEqual(self.mod.notify_gmarket_telegram(), 0)
        self.assertEqual(self.telegram_calls, [])
        self.assertFalse(os.path.exists(self.history_path))

    # ---- 이미지 없음/실패 폴백 ----
    def test_sendphoto_fallback_to_sendmessage(self):
        def handler(token, method, payload):
            if method == "sendPhoto":
                raise RuntimeError("Telegram API HTTP 400: wrong file identifier")
            return {"ok": True}

        self.telegram_handler = handler
        self.write_gmarket([gmarket_deal("gm-img")])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_gmarket_telegram(), 1)
        self.assertEqual([c["method"] for c in self.telegram_calls], ["sendPhoto", "sendMessage"])
        fallback = self.telegram_calls[-1]["payload"]
        self.assertIn("text", fallback)
        self.assertNotIn("photo", fallback)
        self.assertNotIn("reply_markup", fallback)
        self.assertIn("gm-img", fallback["text"])
        self.assertIn("https://link.gmarket.co.kr/gm-img", fallback["text"])

    def test_deal_without_image_uses_sendmessage(self):
        self.write_gmarket([gmarket_deal("gm-noimg", imageUrl="")])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_gmarket_telegram(), 1)
        self.assertEqual([c["method"] for c in self.telegram_calls], ["sendMessage"])
        self.assertIn("text", self.telegram_calls[0]["payload"])

    # ---- 야간 무음 ----
    def test_night_quiet_hours_disable_notification(self):
        self.set_kst(23, 30)
        self.write_gmarket([gmarket_deal("gm-night",
                                         expiresAt="2027-01-02T23:59:59+09:00")])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_gmarket_telegram(), 1)
        self.assertTrue(self.telegram_calls[0]["payload"]["disable_notification"])

        self.telegram_calls.clear()
        self.set_kst(10, 0)
        self.write_gmarket([gmarket_deal("gm-day",
                                         expiresAt="2027-01-02T23:59:59+09:00")])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_gmarket_telegram(), 1)
        self.assertFalse(self.telegram_calls[0]["payload"]["disable_notification"])

    # ---- 방어: 잘못된 항목/파일 ----
    def test_invalid_entries_and_missing_file_are_skipped(self):
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_gmarket_telegram(), 0)  # 파일 없음
        self.write_gmarket([
            {"id": "bad-url", "title": "링크 없음", "price": 10000, "affiliateUrl": ""},
            {"id": "bad-price", "title": "가격 0", "price": 0,
             "affiliateUrl": "https://link.gmarket.co.kr/x"},
            "not-a-dict",
            gmarket_deal("gm-ok"),
        ])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_gmarket_telegram(), 1)
        self.assertEqual(len(self.telegram_calls), 1)
        self.assertIn("gm-ok", self.telegram_calls[0]["payload"]["caption"])

        with open(self.gmarket_path, "w", encoding="utf-8") as handle:
            handle.write("{broken json")
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_gmarket_telegram(), 0)

    # ---- main() 통합: 쿠팡 발송 직후 G마켓도 발송 + 상태 저장 ----
    def test_main_sends_gmarket_after_coupang_and_persists_state(self):
        self.write_history({})
        self.write_gmarket([gmarket_deal("gm-main-1"), gmarket_deal("gm-main-2",
                                                                    onlineLowest=False)])
        env = dict(
            self.telegram_env(),
            COUPANG_ACCESS_KEY="test-access",
            COUPANG_SECRET_KEY="test-secret",
            SUB_ID="mealmaster_hotdeal",
            DEAL_KEYWORDS="k1",
        )
        goldbox = {"rCode": 0, "rMessage": "", "data": [product("G1", "골드박스 상품", 9000)]}
        search = {"rCode": 0, "rMessage": "",
                  "data": {"landingUrl": "", "productData": []}}

        def run():
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(self.mod, "request_goldbox", return_value=goldbox), \
                    mock.patch.object(self.mod, "request_search", return_value=search):
                return self.mod.main()

        self.assertEqual(run(), 0)
        # 3사 합산 3건 상한: G마켓(onlineLowest·고할인) 2건이 쿠팡 골드박스보다 먼저
        self.assertEqual(len(self.telegram_calls), 3)
        self.assertIn("gm-main-1", self.telegram_calls[0]["payload"]["caption"])
        meta = self.read_history()["_meta"]
        self.assertEqual(sorted(meta["sentGmarketIds"]), ["gm-main-1", "gm-main-2"])
        # 가격 히스토리 추적은 그대로 동작
        with open(self.history_path, "r", encoding="utf-8") as handle:
            history = json.load(handle)
        self.assertIn("G1", history["products"])

        # 2회차: 같은 딜은 다시 보내지 않는다 (쿠팡·G마켓 모두 0건)
        self.telegram_calls.clear()
        self.assertEqual(run(), 0)
        self.assertEqual(self.telegram_calls, [])


if __name__ == "__main__":
    unittest.main()
