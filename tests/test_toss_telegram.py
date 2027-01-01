#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""토스쇼핑 쉐어링크 딜 텔레그램 자동 발송 테스트 (mock, 네트워크 없음).

확인 항목:
  · data/toss_deals.json 의 유효한 신규 토스 딜만 발송 + 중복 발송 0건
  · 만료(expiresAt <= now) 딜 미발송, expiresAt 없으면 발송
  · 캡션: 토스 전용 대가성 문구만 포함 · 쿠팡 파트너스/G마켓 큐레이터 문구 0건
           선착순특가/30일 최저가 강조 · 평점 · 가격 null → '앱에서 특가 확인' · 평문 URL
  · 1회 최대 5건 상한(TOSS_TELEGRAM_MAX_PER_RUN), 우선순위
  · 발송 이력은 price_history.json `_meta.sentTossIds` (최근 500개 유지, 다른 _meta 보존)
  · data/toss_deals.json 은 읽기만 하고 절대 쓰지 않음
  · TELEGRAM_BOT_TOKEN·TELEGRAM_CHAT_ID 없으면 조용히 skip
  · 이미지(sendPhoto) 실패 시 sendMessage 폴백 · 야간 무음(disable_notification)
  · main() 통합: 쿠팡 → G마켓 → 토스 순서로 자동 발송되고 상태가 저장됨
"""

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
    spec = importlib.util.spec_from_file_location("fetch_coupang_deals_toss_tg_test", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def toss_deal(deal_id, **overrides):
    deal = {
        "id": deal_id,
        "mall": "toss",
        "title": "테스트 토스 특가 %s" % deal_id,
        "price": None,
        "imageUrl": "https://resources-fe.toss.im/image-optimize/width=1440,quality=75/https%3A%2F%2Fexample.com%2F" + deal_id + ".jpg",
        "affiliateUrl": "https://toss.shopping/_m/%s" % deal_id,
        "category": "라면·간식",
        "rating": 4.7,
        "reviewCount": 1721,
        "flashSale": True,
        "lowest30d": True,
        "isNextDay": True,
        "expiresAt": "2027-01-01T23:59:59+09:00",
    }
    deal.update(overrides)
    return deal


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


class TossTelegramTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmpdir = tempfile.mkdtemp(prefix="toss-telegram-test-")
        self.deals_path = os.path.join(self.tmpdir, "deals.json")
        self.sent_path = os.path.join(self.tmpdir, "sent_telegram.json")
        self.history_path = os.path.join(self.tmpdir, "price_history.json")
        self.gmarket_path = os.path.join(self.tmpdir, "gmarket_deals.json")
        self.toss_path = os.path.join(self.tmpdir, "toss_deals.json")
        self.mod.DEALS_PATH = self.deals_path
        self.mod.SENT_TELEGRAM_PATH = self.sent_path
        self.mod.PRICE_HISTORY_PATH = self.mod.Path(self.history_path)
        self.mod.GMARKET_DEALS_PATH = self.gmarket_path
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

    def write_toss(self, deals, landing=None):
        with open(self.toss_path, "w", encoding="utf-8") as handle:
            json.dump({
                "updatedAt": "2027-01-01T14:00:00+09:00",
                "landingLinks": landing or [],
                "deals": deals,
            }, handle, ensure_ascii=False, indent=2)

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
        self.write_history({"morningDigestDate": "2027-01-01", "sentGmarketIds": ["gm-1"]})
        self.write_toss([
            toss_deal("NoZnX0q1"),
            toss_deal("5bHX6Xtg", lowest30d=False, flashSale=False),
        ])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            first = self.mod.notify_toss_telegram()
            second = self.mod.notify_toss_telegram()

        self.assertEqual(first, 2)
        self.assertEqual(second, 0)
        self.assertEqual(len(self.telegram_calls), 2)
        captions = [c["payload"]["caption"] for c in self.telegram_calls]
        self.assertTrue(any("테스트 토스 특가 NoZnX0q1" in c for c in captions))
        self.assertTrue(any("테스트 토스 특가 5bHX6Xtg" in c for c in captions))
        meta = self.read_history()["_meta"]
        self.assertEqual(sorted(meta["sentTossIds"]), ["5bHX6Xtg", "NoZnX0q1"])
        # 기존 _meta 키 보존
        self.assertEqual(meta["morningDigestDate"], "2027-01-01")
        self.assertEqual(meta["sentGmarketIds"], ["gm-1"])

    def test_next_run_sends_only_newly_added_deal(self):
        self.write_toss([toss_deal("aaa111")])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 1)
            self.assertEqual(self.mod.notify_toss_telegram(), 0)
            self.write_toss([toss_deal("aaa111"), toss_deal("bbb222")])
            self.assertEqual(self.mod.notify_toss_telegram(), 1)
        captions = [c["payload"]["caption"] for c in self.telegram_calls]
        self.assertEqual(len(captions), 2)
        self.assertIn("bbb222", captions[1])
        self.assertEqual(self.read_history()["_meta"]["sentTossIds"], ["aaa111", "bbb222"])

    # ---- 만료 딜 미발송 ----
    def test_expired_deals_are_not_sent(self):
        self.write_toss([
            toss_deal("t-expired", expiresAt="2027-01-01T13:59:59+09:00"),
            toss_deal("t-boundary", expiresAt="2027-01-01T14:00:00+09:00"),  # == now
            toss_deal("t-valid", expiresAt="2027-01-01T14:00:01+09:00"),
            toss_deal("t-no-expiry", expiresAt=None),
        ])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            sent = self.mod.notify_toss_telegram()
        self.assertEqual(sent, 2)
        captions = "\n".join(c["payload"]["caption"] for c in self.telegram_calls)
        self.assertIn("t-valid", captions)
        self.assertIn("t-no-expiry", captions)
        self.assertNotIn("t-expired", captions)
        self.assertNotIn("t-boundary", captions)
        sent_ids = self.read_history()["_meta"]["sentTossIds"]
        self.assertEqual(sorted(sent_ids), ["t-no-expiry", "t-valid"])
        no_expiry = [c for c in self.telegram_calls if "t-no-expiry" in c["payload"]["caption"]][0]
        self.assertNotIn("⏰ 마감", no_expiry["payload"]["caption"])

    # ---- 캡션: 토스 전용 대가성 문구 · 쿠팡/G마켓 문구 0건 · 앱에서 특가 확인 · 평문 URL ----
    def test_toss_caption_disclosure_and_no_other_mall_wording(self):
        self.write_toss([toss_deal(
            "cap123",
            title="펩시 <제로라임> & 210mlx30캔",
            rating=4.8,
            reviewCount=100762,
            flashSale=True,
            lowest30d=True,
            isNextDay=True,
            expiresAt="2027-01-01T23:59:59+09:00",
        )])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 1)

        payload = self.telegram_calls[0]["payload"]
        caption = payload["caption"]
        self.assertEqual(self.telegram_calls[0]["method"], "sendPhoto")
        self.assertEqual(payload["photo"], toss_deal("cap123")["imageUrl"])
        self.assertNotIn("reply_markup", payload)
        # 대가성 문구: 토스쇼핑 쉐어링크 문구만, 쿠팡·G마켓 문구 0건
        self.assertTrue(caption.endswith(self.mod.TOSS_SHARELINK_DISCLOSURE))
        self.assertIn("토스쇼핑 쉐어링크 활동의 일환으로", caption)
        self.assertNotIn("쿠팡 파트너스", caption)
        self.assertNotIn("G마켓 큐레이터", caption)
        self.assertNotIn("쿠팡", caption)
        self.assertNotIn("G마켓", caption)
        self.assertNotIn("와우", caption)
        # 배지 강조 · 평점 · 가격 미노출 문구
        self.assertIn("⚡ <b>선착순특가!</b>", caption)
        self.assertIn("📉 <b>30일 최저가!</b>", caption)
        self.assertIn("토스", caption)
        self.assertIn("선착순특가", caption)
        self.assertIn("내일도착", caption)
        self.assertIn("⭐ 4.8 (100,762)", caption)
        self.assertIn("앱에서 특가 확인", caption)
        # 지어낸 가격 숫자가 없어야 한다
        self.assertNotIn("원</u></b>", caption)
        # HTML 이스케이프
        self.assertIn("&lt;제로라임&gt; &amp;", caption)
        self.assertNotIn("<제로라임>", caption)
        # 마감 시각(KST) 안내
        self.assertIn("⏰ 마감 2027-01-01 23:59 KST", caption)
        # 평문 URL · 버튼/<a href> 없음 (토스 공식 단축 링크)
        self.assertIn("👇 토스쇼핑에서 바로 보기\nhttps://toss.shopping/_m/cap123", caption)
        self.assertNotIn("<a href", caption)
        self.assertNotIn('href="', caption)
        self.assertLessEqual(len(caption), self.mod.TELEGRAM_CAPTION_LIMIT)

    def test_toss_known_price_is_shown_normally(self):
        self.write_toss([toss_deal("kp1", price=12900, flashSale=False, lowest30d=False, isNextDay=False)])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 1)
        caption = self.telegram_calls[0]["payload"]["caption"]
        self.assertIn("12,900원", caption)
        self.assertNotIn("앱에서 특가 확인", caption)

    def test_toss_long_title_caption_keeps_disclosure_within_limit(self):
        self.write_toss([toss_deal("long1", title="가" * 3000)])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 1)
        caption = self.telegram_calls[0]["payload"]["caption"]
        self.assertLessEqual(len(caption), self.mod.TELEGRAM_CAPTION_LIMIT)
        self.assertTrue(caption.endswith(self.mod.TOSS_SHARELINK_DISCLOSURE))
        self.assertIn("https://toss.shopping/_m/long1", caption)

    # ---- 3사 합산 1회 최대 3건 상한 ----
    def test_max_three_per_run_and_priority(self):
        self.assertEqual(self.mod.TOSS_TELEGRAM_MAX_PER_RUN, 5)
        self.assertEqual(self.mod.TELEGRAM_TOTAL_MAX_PER_RUN, 3)
        deals = [toss_deal("p%02d" % i, flashSale=False, lowest30d=False, isNextDay=False,
                           rating=4.0, reviewCount=100)
                 for i in range(1, 8)]
        deals[5]["flashSale"] = True        # p06 최우선
        deals[2]["lowest30d"] = True        # p03 다음
        deals[3]["isNextDay"] = True        # p04 그다음
        self.write_toss(deals)
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            first = self.mod.notify_toss_telegram()
            self.assertEqual(first, 3)
            self.assertEqual(len(self.telegram_calls), 3)
            captions = [c["payload"]["caption"] for c in self.telegram_calls]
            self.assertIn("p06", captions[0])
            self.assertIn("p03", captions[1])
            self.assertIn("p04", captions[2])
            # 실제 발송된 3건만 sentTossIds 에 기록 (탈락 4건은 다음 회차로)
            self.assertEqual(sorted(self.read_history()["_meta"]["sentTossIds"]),
                             ["p03", "p04", "p06"])
            second = self.mod.notify_toss_telegram()
            self.assertEqual(second, 3)
            self.assertEqual(len(self.telegram_calls), 6)
            third = self.mod.notify_toss_telegram()
            self.assertEqual(third, 1)
            self.assertEqual(len(self.telegram_calls), 7)
            fourth = self.mod.notify_toss_telegram()
            self.assertEqual(fourth, 0)
        self.assertEqual(len(self.read_history()["_meta"]["sentTossIds"]), 7)

    # ---- 발송 이력은 최근 500개 유지 ----
    def test_sent_history_keeps_latest_500_and_preserves_other_meta(self):
        self.assertEqual(self.mod.TOSS_SENT_LIMIT, 500)
        self.write_history({"morningDigestDate": "2027-01-01", "sentGmarketIds": ["gm-1"], "other": "keep"})
        ids = ["toss-%03d" % i for i in range(510)]
        self.mod.save_sent_toss_ids(ids, path=self.history_path, now=self.fixed)
        meta = self.read_history()["_meta"]
        self.assertEqual(len(meta["sentTossIds"]), 500)
        self.assertEqual(meta["sentTossIds"][0], "toss-010")
        self.assertEqual(meta["sentTossIds"][-1], "toss-509")
        self.assertEqual(meta["morningDigestDate"], "2027-01-01")
        self.assertEqual(meta["sentGmarketIds"], ["gm-1"])
        self.assertEqual(meta["other"], "keep")

    # ---- toss_deals.json 은 읽기만 함 ----
    def test_toss_file_is_never_written(self):
        self.write_toss([toss_deal("ro1")], landing=[
            {"id": "flash", "title": "선착순특가", "subtitle": "s", "url": "https://toss.shopping/_m/Bivfn8vb", "badge": "b"}
        ])
        with open(self.toss_path, "rb") as handle:
            before = handle.read()
        before_files = sorted(os.listdir(self.tmpdir))
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 1)
            self.assertEqual(self.mod.notify_toss_telegram(), 0)
        with open(self.toss_path, "rb") as handle:
            after = handle.read()
        self.assertEqual(before, after)
        self.assertFalse(os.path.exists(self.toss_path + ".tmp"))
        self.assertEqual(sorted(os.listdir(self.tmpdir)),
                         sorted(set(before_files) | {"price_history.json"}))

    # ---- 텔레그램 환경변수 없으면 조용히 skip ----
    def test_skips_quietly_without_telegram_env(self):
        self.write_toss([toss_deal("skip1")])
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 0)
        with mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "123:TOK"}, clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 0)
        with mock.patch.dict(os.environ, {"TELEGRAM_CHAT_ID": "-100"}, clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 0)
        self.assertEqual(self.telegram_calls, [])
        self.assertFalse(os.path.exists(self.history_path))

    # ---- 이미지 없음/실패 폴백 ----
    def test_sendphoto_fallback_to_sendmessage(self):
        def handler(token, method, payload):
            if method == "sendPhoto":
                raise RuntimeError("Telegram API HTTP 400: wrong file identifier")
            return {"ok": True}

        self.telegram_handler = handler
        self.write_toss([toss_deal("img1")])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 1)
        self.assertEqual([c["method"] for c in self.telegram_calls], ["sendPhoto", "sendMessage"])
        fallback = self.telegram_calls[-1]["payload"]
        self.assertIn("text", fallback)
        self.assertNotIn("photo", fallback)
        self.assertNotIn("reply_markup", fallback)
        self.assertIn("img1", fallback["text"])
        self.assertIn("https://toss.shopping/_m/img1", fallback["text"])

    def test_deal_without_image_uses_sendmessage(self):
        self.write_toss([toss_deal("noimg1", imageUrl="")])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 1)
        self.assertEqual([c["method"] for c in self.telegram_calls], ["sendMessage"])
        self.assertIn("text", self.telegram_calls[0]["payload"])

    # ---- 야간 무음 ----
    def test_night_quiet_hours_disable_notification(self):
        self.set_kst(23, 30)
        self.write_toss([toss_deal("night1", expiresAt="2027-01-02T23:59:59+09:00")])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 1)
        self.assertTrue(self.telegram_calls[0]["payload"]["disable_notification"])

        self.telegram_calls.clear()
        self.set_kst(10, 0)
        self.write_toss([toss_deal("day1", expiresAt="2027-01-02T23:59:59+09:00")])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 1)
        self.assertFalse(self.telegram_calls[0]["payload"]["disable_notification"])

    # ---- 방어: 잘못된 항목/파일 ----
    def test_invalid_entries_and_missing_file_are_skipped(self):
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 0)  # 파일 없음
        self.write_toss([
            {"id": "bad-url", "title": "링크 없음", "price": None, "affiliateUrl": ""},
            {"id": "bad-title", "title": "", "price": None, "affiliateUrl": "https://toss.shopping/_m/x"},
            "not-a-dict",
            toss_deal("ok1"),
        ])
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 1)
        self.assertEqual(len(self.telegram_calls), 1)
        self.assertIn("ok1", self.telegram_calls[0]["payload"]["caption"])

        with open(self.toss_path, "w", encoding="utf-8") as handle:
            handle.write("{broken json")
        with mock.patch.dict(os.environ, self.telegram_env(), clear=True):
            self.assertEqual(self.mod.notify_toss_telegram(), 0)

    def test_disclosure_helper_routes_three_malls(self):
        self.assertEqual(self.mod.telegram_disclosure_for({"mall": "toss"}),
                         self.mod.TOSS_SHARELINK_DISCLOSURE)
        self.assertEqual(self.mod.telegram_disclosure_for({"mall": "gmarket"}),
                         self.mod.GMARKET_CURATOR_DISCLOSURE)
        self.assertEqual(self.mod.telegram_disclosure_for({"mall": "coupang"}),
                         self.mod.TELEGRAM_CAPTION_DISCLOSURE)
        self.assertEqual(
            self.mod.TOSS_SHARELINK_DISCLOSURE,
            "※ 이 게시물은 토스쇼핑 쉐어링크 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
        )

    def test_missing_id_gets_deterministic_toss_id(self):
        raw = toss_deal("x")
        raw.pop("id")
        norm = self.mod.normalize_toss_deal(raw)
        self.assertTrue(norm["id"].startswith("toss-"))
        self.assertEqual(norm["id"], self.mod.normalize_toss_deal(dict(raw))["id"])

    # ---- main() 통합: 쿠팡 → G마켓 → 토스 순서로 발송 + 상태 저장 ----
    def test_main_sends_toss_after_coupang_and_gmarket_and_persists_state(self):
        self.write_history({})
        with open(self.gmarket_path, "w", encoding="utf-8") as handle:
            json.dump({"updatedAt": "2027-01-01T14:00:00+09:00", "deals": [gmarket_deal("gm-main-1")]},
                      handle, ensure_ascii=False)
        self.write_toss([toss_deal("toss-main-1"), toss_deal("toss-main-2", flashSale=False, lowest30d=False)])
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
        # 3사 합산 3건 상한: G마켓(onlineLowest) → 토스(선착순·최저가) → 쿠팡 골드박스
        # 토스 2번째(main-2)는 탈락 → 발송 이력에 기록되지 않고 다음 회차에 이어서 발송
        self.assertEqual(len(self.telegram_calls), 3)
        self.assertIn("gm-main-1", self.telegram_calls[0]["payload"]["caption"])
        self.assertIn("toss-main-1", self.telegram_calls[1]["payload"]["caption"])
        self.assertIn("골드박스 상품", self.telegram_calls[2]["payload"]["caption"])
        meta = self.read_history()["_meta"]
        self.assertEqual(sorted(meta["sentTossIds"]), ["toss-main-1"])
        self.assertEqual(sorted(meta["sentGmarketIds"]), ["gm-main-1"])
        with open(self.history_path, "r", encoding="utf-8") as handle:
            history = json.load(handle)
        self.assertIn("G1", history["products"])

        # 2회차: 탈락했던 toss-main-2 한 건만 이어서 발송 (쿠팡·G마켓·이미 발송 토스는 0건)
        self.telegram_calls.clear()
        self.assertEqual(run(), 0)
        self.assertEqual(len(self.telegram_calls), 1)
        self.assertIn("toss-main-2", self.telegram_calls[0]["payload"]["caption"])
        self.assertEqual(sorted(self.read_history()["_meta"]["sentTossIds"]),
                         ["toss-main-1", "toss-main-2"])

        # 3회차: 같은 딜은 다시 보내지 않는다 (쿠팡·G마켓·토스 모두 0건)
        self.telegram_calls.clear()
        self.assertEqual(run(), 0)
        self.assertEqual(self.telegram_calls, [])


if __name__ == "__main__":
    unittest.main()
