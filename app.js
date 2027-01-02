/* ==========================================================================
   식단선생 핫딜 — app.js
   data/deals.json(쿠팡 자동 갱신) + data/gmarket_deals.json(G마켓 수동 엄선 특가)
   + data/toss_deals.json(토스쇼핑 쉐어링크 특가)을
   읽어 히어로(오늘의 초특가)·카테고리 칩·검색·섹션별 가로 스크롤(펼쳐보기)·모달을 그린다.
   v34: G마켓 수동 엄선 특가 연동 (초록 G마켓 배지 · 온라인 최저가 · 플래시세일 · 마감 임박 · 만료 자동 숨김)
   v36: 토스쇼핑 쉐어링크 연동 (파란 토스 배지 · 선착순특가 · 30일 최저가 · 남은 시간 · 내일도착 ·
        앱에서 특가 확인 → · 토스쇼핑 특가지면 바로가기 · 가격 null 은 지어내지 않음)
   v37: 토스쇼핑 특가지면 바로가기를 검색창 바로 위로 이동 · 히어로 행과 같은 높이의 슬림 1줄 바
        (항목별 포인트 컬러 · 짧은 라벨 + 초소형 서브 텍스트 · 오른쪽 스크롤 힌트)
   v40: 상품 카드 공유(링크 복사) 버튼 · ♡ 찜(mealmaster_hotdeal_favs_v1 병행 저장) · ❤️ 찜 (N)
        · 빠른 필터 칩(📉 30일 최저가 · 🚚 무료배송 · 🔥 온라인 최저가 · ❤️ 찜) AND 조합 · 한 번에 해제
   v41: KST 자정 마감 카운트다운(1초 갱신) · 단위 단가 자동 표기(computeUnitPriceLabel · 오탐 방지)
        · URL 쿼리 직링크(?q= · ?mall= · ?filter= · ?src=/utm_source 유입 기록)
   v43: 인기 검색어 추천 칩(데이터에 0건인 키워드는 자동 숨김) · ↑ 맨 위로 플로팅 버튼(400px 이상)
        · 최근 본 상품 바(localStorage mm_recent_deals_v1 · 최대 6개 · 지우기) · PWA 설치 배너(7일 숨김)
   v55: 🏆 토스 BEST 인기템 — data/toss_deals.json 의 bestDeals 10개를 하루특가 20개와 별도 섹션으로 노출
        (마감 없이 상시 · BEST 배지 · 신선식품 품목 칩 · 검색/토스 칩/찜/공유/최근 본 상품 호환)
   v56: 🍊 1월 제철음식 — data/seasonal_deals.json(매월 교체) 10개를 맨 위 별도 섹션으로 노출
        (제목 옆 식단선생 뱃지 · 부제 · 제철 배지 · 검색/신선식품 칩/찜/공유/최근 본 상품 호환)
   v57: 🍊 제철음식 3사 확장 — G마켓 10 유지 + 쿠팡 5 + 토스 5 = 총 20개
        (몰 뱃지 G마켓/쿠팡/토스 구분 · 신선식품 칩·몰 필터·검색 호환 · seasonal_deals.json 한 파일)
   ========================================================================== */
(function () {
  'use strict';

  var DEALS_URL = 'data/deals.json';
  /* v34: G마켓 수동 엄선 특가 — 쿠팡 30분 자동 갱신과 완전히 분리된 파일 */
  var GMARKET_DEALS_URL = 'data/gmarket_deals.json';
  /* v36: 토스쇼핑 쉐어링크 특가 — 쿠팡·G마켓과 완전히 분리된 파일 */
  var TOSS_DEALS_URL = 'data/toss_deals.json';
  /* v56: 🍊 제철음식 — 매월 교체하는 별도 파일 (다른 딜 파일은 건드리지 않는다) */
  var SEASONAL_DEALS_URL = 'data/seasonal_deals.json';
  var CONFIG_URL = 'data/config.json';

  /* 카테고리 칩(v23) — 확정 순서·이름. 식품은 제목 키워드로 실시간 세분화한다.
     0개인 칩은 renderChips 에서 자동 숨김(전체 제외). */
  var MEAT_RE = /닭|치킨|가슴살|안심|한우|소고기|돼지|삼겹|목살|갈비|불고기|돈까스|스테이크|오리|양고기|육포|소시지|햄|베이컨/;
  var SEAFOOD_RE = /연어|쭈꾸미|주꾸미|오징어|새우|고등어|갈치|동태|명태|대구|조기|(?:^|[^너])굴|전복|홍합|조개|문어|낙지|꽃게|게(?!티)|참치|황태|멸치|어묵|해산물|수산|생선/;
  var MEAL_RE = /밀키트|나베|칼국수|볶음밥|국밥|찌개|(?:^|[^설사])탕(?!면|비실)|전골|떡국|만두|죽|햇반|햅쌀|쌀|덮밥|카레|파스타|리조또|샐러드|도시락|유부/;
  var SNACK_RE = /라면|컵라면|짜파게티|신라면|진라면|너구리|과자|쿠키|샌드|초코|캔디|사탕|젤리|마쉬멜로|마시멜로|빵|케이크|떡|아이스크림|견과|아몬드|호두|간식|스낵|탕비실/;
  var DRINK_RE = /생수|삼다수|스파클|샘물|암반수|워터|이온음료|토레타|포카리|음료|주스|콜라(?!겐)|사이다|커피|라떼|아메리카노|녹차|홍차|(?:아이스|밀크|레몬|버블|허브|페퍼민트|자몽|유자|보이)티|티백|우유|두유|탄산수/;
  /* 라면·사발면 묶음 상품의 맛 이름(짜파게티·새우·곰탕·도시락 등)이 다른 식품 칩으로 새지 않도록 */
  var RAMEN_TITLE_RE = /라면|사발면/;
  /* 주방가전/용품 제목은 식품 키워드 칩에서 제외 (에어프라이어·텀블러 등 오분류 방지) */
  var KITCHEN_GEAR_RE = /에어프라이어|냄비|프라이팬|후라이팬|밥솥|토스터|믹서기|블렌더|전자레인지|텀블러|쿠커|가습기|수세미/;

  /* ---------- v26: 단가 계산(1개당/100g당/100ml당) ---------- */
  var UNIT_COUNT_SRC = '(\\d{1,4})\\s*(개입|개(?!월|년|념|서|발|편|척|인|정|량)|팩|봉입|봉|병|캔|박스|포)';
  var UNIT_WEIGHT_SRC = '(\\d+(?:\\.\\d+)?)\\s*(kg|ml|g|l)(?![a-z])';
  /* 가전·생활잡화 단위(W·cm·mm·인치·GB 등)와 비식품 제목은 단가를 계산하지 않는다 */
  var NON_FOOD_UNIT_RE = /(?:^|[^0-9])\d+(?:\.\d+)?\s*(?:W|kW|cm|mm|인치|GB|TB|Hz|mAh)(?![a-zA-Z])/;
  var NON_FOOD_TITLE_RE = /에어프라이어|가습기|제습기|공기청정기|청소기|밥솥|쿠커|전자레인지|전기포트|커피머신|블렌더|믹서기|토스터|프라이팬|냄비|텀블러|수세미|스펀지|와이파이|이어폰|헤드폰|스피커|모니터|노트북|태블릿|충전기|케이블|캐리어|의자|서랍장|매트리스|이불|베개|섬유유연제|세제|앰플|크림|로션|토너|세럼|염모제|샴푸|치약|칫솔|화장지|물티슈|기저귀|마스크|입장권|이용권|종일권|시간권|콘도/;

  var LIKES_STORAGE_KEY = 'mealmaster_hotdeal_likes';
  /* v40: 찜 저장 키 — 기존 키와 함께 병행 저장·병합 로드해 기존 찜이 그대로 유지된다 */
  var FAVS_STORAGE_KEY = 'mealmaster_hotdeal_favs_v1';
  var LIKED_LABEL = '❤️ 찜함';
  /* v40: 상단 빠른 필터 토글 칩 — 여러 개 동시 선택 시 AND 조합 */
  var QUICK_FILTERS = [
    { id: 'lowest', label: '📉 30일 최저가', match: function (d) { return Boolean(d.isLowest30d); } },
    { id: 'free', label: '🚚 무료배송', match: function (d) { return Boolean(d.isFreeShipping); } },
    { id: 'online', label: '🔥 온라인 최저가', match: function (d) { return Boolean(d.onlineLowest); } },
    { id: 'fav', label: '❤️ 찜', match: function (d) { return Boolean(state.likes[d.id]); } }
  ];
  /* v41: URL 쿼리(?filter=) ↔ 빠른 필터 토글 매핑 · 유입 출처 기록 키 */
  var QUICK_PARAM_TO_FILTER = { lowest30d: 'lowest', lowest: 'lowest', free: 'free', online: 'online', fav: 'fav' };
  var QUICK_FILTER_TO_PARAM = { lowest: 'lowest30d', free: 'free', online: 'online', fav: 'fav' };
  var SRC_STORAGE_KEY = 'mealmaster_hotdeal_src_v1';
  /* v43: 인기 검색어 추천 칩 — 실제 state.deals 에 1건 이상 매칭되는 키워드만 노출 */
  var POPULAR_KEYWORDS = ['생수', '닭가슴살', '세제', '커피', '라면', '에어프라이어', '버터', '청소기', '가습기', '가전', '떡국', '휴지', '물티슈', '만두', '김치', '새우', '탄산수'];
  /* v43: 최근 본 상품 저장 키 · 최대 6개 · 최신순 */
  var RECENT_STORAGE_KEY = 'mm_recent_deals_v1';
  var RECENT_MAX = 6;
  /* v43: PWA 설치 배너 닫기 저장 키 · 7일간 숨김 */
  var INSTALL_DISMISS_KEY = 'mm_install_dismissed_v1';
  var INSTALL_DISMISS_MS = 7 * 24 * 60 * 60 * 1000;
  var BACK_TO_TOP_THRESHOLD = 400;
  var SORT_OPTIONS = [
    { id: 'latest', label: '최신순' },
    { id: 'price', label: '낮은가격순' },
    { id: 'discount', label: '할인율순' }
  ];

  function isUnitPriceCategory(category) {
    if (!category) return true;
    /* v34: G마켓은 품목 카테고리(육류·닭 … 생수·음료)로 들어오므로 식품 계열 칩도 단가 계산 대상에 넣는다 */
    return category === '식품' || category === '로켓프레시' || category === '신선' ||
      category === '육류·닭' || category === '수산물' || category === '밀키트·간편식' ||
      category === '라면·간식' || category === '생수·음료';
  }

  function unitPriceValid(unit, total) {
    if (!isFinite(unit) || unit < 10) return false;
    if (unit >= total * 0.8) return false;
    return true;
  }

  /* 상품명과 가격에서 단가 문구를 만든다. 계산할 수 없거나 비식품이면 ''.
     · 24개·50개·12팩·20봉·18개입·40개입·6병·10캔 → '1개당 ○○○원' (2~500개)
     · 개수가 없거나 1개일 때 500g·1.5kg·2L → '100g당 ○○○원' / '100ml당 ○○○원'
     · 10종(+1)·20종 40개입 처럼 개수가 있으면 '종'이 아니라 '개입/개'를 쓴다 */
  function computeUnitPrice(title, price, category) {
    if (!isUnitPriceCategory(category)) return '';
    var text = String(title == null ? '' : title).replace(/(\d),(\d{3})/g, '$1$2');
    var total = Math.round(Number(price) || 0);
    if (!text || total <= 0) return '';
    if (NON_FOOD_TITLE_RE.test(text) || NON_FOOD_UNIT_RE.test(text)) return '';

    /* v34: G마켓 혼합 구성(예: '210mlx30캔 + 355ml 24캔')은 용량×수량을 전부 합산해
       100ml당/100g당으로 계산한다. (단일 구성은 기존 1개당 규칙 유지) */
    var comboRe = /(\d+(?:\.\d+)?)\s*(ml|l|g|kg)\s*(?:[x×*]\s*)?(\d{1,3})\s*(?:캔|개입|개|병|팩|봉|포|입)/gi;
    var comboMl = 0;
    var comboG = 0;
    var comboCount = 0;
    var cm;
    while ((cm = comboRe.exec(text)) !== null) {
      var cAmount = parseFloat(cm[1]);
      var cQty = parseInt(cm[3], 10);
      if (!isFinite(cAmount) || cAmount <= 0 || !isFinite(cQty) || cQty <= 0) continue;
      var cUnit = cm[2].toLowerCase();
      comboCount++;
      if (cUnit === 'ml') comboMl += cAmount * cQty;
      else if (cUnit === 'l') comboMl += cAmount * 1000 * cQty;
      else if (cUnit === 'g') comboG += cAmount * cQty;
      else if (cUnit === 'kg') comboG += cAmount * 1000 * cQty;
    }
    if (comboCount >= 2) {
      if (comboMl > 0) {
        var mixedPer100ml = Math.round(total / comboMl * 100);
        if (unitPriceValid(mixedPer100ml, total)) return '100ml당 ' + mixedPer100ml.toLocaleString('ko-KR') + '원';
        return '';
      }
      if (comboG > 0) {
        var mixedPer100g = Math.round(total / comboG * 100);
        if (unitPriceValid(mixedPer100g, total)) return '100g당 ' + mixedPer100g.toLocaleString('ko-KR') + '원';
        return '';
      }
    }

    var countRe = new RegExp(UNIT_COUNT_SRC, 'g');
    var m;
    var count = 0;
    while ((m = countRe.exec(text)) !== null) {
      var n = parseInt(m[1], 10);
      if (n >= 2 && n <= 500) { count = n; break; }
    }
    if (count) {
      var each = Math.round(total / count);
      if (unitPriceValid(each, total)) return '1개당 ' + each.toLocaleString('ko-KR') + '원';
      return '';
    }

    var weightRe = new RegExp(UNIT_WEIGHT_SRC, 'gi');
    var grams = 0;
    var mls = 0;
    while ((m = weightRe.exec(text)) !== null) {
      var amount = parseFloat(m[1]);
      if (!isFinite(amount) || amount <= 0) continue;
      var unit = m[2].toLowerCase();
      if (unit === 'kg') grams = Math.max(grams, amount * 1000);
      else if (unit === 'g') grams = Math.max(grams, amount);
      else if (unit === 'l') mls = Math.max(mls, amount * 1000);
      else if (unit === 'ml') mls = Math.max(mls, amount);
    }
    if (grams > 0) {
      var per100g = Math.round(total / grams * 100);
      if (unitPriceValid(per100g, total)) return '100g당 ' + per100g.toLocaleString('ko-KR') + '원';
      return '';
    }
    if (mls > 0) {
      var per100ml = Math.round(total / mls * 100);
      if (unitPriceValid(per100ml, total)) return '100ml당 ' + per100ml.toLocaleString('ko-KR') + '원';
      return '';
    }
    return '';
  }

  /* v41: 단위 단가 자동 표기용 순수 파싱 함수 — 상품명과 가격만으로 정확히 계산될 때만 문구를 돌려준다.
     · 중량: kg/g → '100g당 XXX원' (500g 2개 같은 곱셈 묶음 합산)
     · 액체: L/ml → 용량×수량이 분명하면 '1병당/1캔당 XXX원', 아니면 '100ml당 XXX원'
     · 수량 묶음: N병/N개/N개입/N입/N팩/N롤/N매/N세트 → '1병당/1개당/1팩당/1롤당/1매당 XXX원' (N>=2)
     · 모호한 상품명(외 N종 택1, 1+1, 옵션/랜덤, 과도한 수량, 가전 스펙 단위)은 '' 로 건너뛴다. */
  var UNIT_PRICE_LABEL_MAX_QTY = 200;

  function formatUnitPrice(value) {
    return Math.round(value).toLocaleString('ko-KR') + '원';
  }

  function normalizeUnitLabel(unit) {
    var u = String(unit || '').trim();
    if (u === '개입' || u === '입') return '개';
    return u;
  }

  function computeUnitPriceLabel(title, price) {
    var text = String(title == null ? '' : title)
      .replace(/(\d),(\d{3})/g, '$1$2')
      .replace(/\s+/g, ' ')
      .trim();
    var total = Math.round(Number(price) || 0);
    if (!text || total <= 0) return '';
    if (NON_FOOD_TITLE_RE.test(text) || NON_FOOD_UNIT_RE.test(text)) return '';

    /* 오탐 방지: 모호한 구성/옵션/덤/과대 수량 표기 */
    if (/\d\s*\+\s*\d/.test(text)) return '';
    if (/(?:외\s*\d+\s*종|\d+\s*종\s*(?:중|택)|택\s*\d)/.test(text)) return '';
    if (/(?:옵션|랜덤|골라\s?담기|무작위\s?발송|랜덤\s?발송)/.test(text)) return '';
    if (/1\s*개\s*(?:만|단독)/.test(text)) return '';
    /* 조건부 증량/범위 중량은 실제 구매 단위와 달라 오표시 위험 → 표시하지 않는다 */
    if (/(?:이상|초과)\s*(?:구매|주문)|(?:구매|주문|결제)\s*시/.test(text)) return '';
    if (/\d+(?:\.\d+)?\s*[-~]\s*\d+(?:\.\d+)?\s*(?:kg|g|ml|l)(?![a-z])/i.test(text)) return '';

    /* '총 2.4kg' 처럼 전체 중량·용량이 명시되면 그 값을 합계로 우선 사용 (구성 합산 중복 방지) */
    var totalOverrideG = 0;
    var totalOverrideMl = 0;
    var totalMatch = /(?:총|합계)\s*(\d+(?:\.\d+)?)\s*(kg|g|l|ml)(?![a-z])/i.exec(text);
    if (totalMatch) {
      var totalAmount = parseFloat(totalMatch[1]);
      var totalUnit = String(totalMatch[2] || '').toLowerCase();
      if (isFinite(totalAmount) && totalAmount > 0) {
        if (totalUnit === 'kg') totalOverrideG = totalAmount * 1000;
        else if (totalUnit === 'g') totalOverrideG = totalAmount;
        else if (totalUnit === 'l') totalOverrideMl = totalAmount * 1000;
        else if (totalUnit === 'ml') totalOverrideMl = totalAmount;
      }
    }

    var volumeRe = /(\d+(?:\.\d+)?)\s*(ml|l|g|kg)(?![a-z])(?:\s*(?:[x×*]\s*)?(\d{1,3})\s*(캔|개입|개|병|팩|봉|포|입|롤|매|세트|박스))?/gi;
    var totalG = 0;
    var totalMl = 0;
    var volumeHits = [];
    var m;
    while ((m = volumeRe.exec(text)) !== null) {
      var amount = parseFloat(m[1]);
      var unit = String(m[2] || '').toLowerCase();
      if (!isFinite(amount) || amount <= 0) continue;
      var qty = 1;
      var container = m[4] || '';
      if (m[3]) {
        qty = parseInt(m[3], 10);
      } else {
        /* '24개, 1L' 처럼 수량이 용량 앞에 오는 표기도 인식 */
        var beforeText = text.slice(0, m.index);
        var beforeQty = /(\d{1,3})\s*(병|개입|개|입|팩|봉|포|롤|매|세트|박스|캔)\s*[,/]?\s*$/.exec(beforeText);
        if (beforeQty) {
          qty = parseInt(beforeQty[1], 10);
          container = beforeQty[2];
        }
      }
      if (!isFinite(qty) || qty < 0) return '';
      if (qty > UNIT_PRICE_LABEL_MAX_QTY) return '';
      if (unit === 'kg') totalG += amount * 1000 * qty;
      else if (unit === 'g') totalG += amount * qty;
      else if (unit === 'l') totalMl += amount * 1000 * qty;
      else if (unit === 'ml') totalMl += amount * qty;
      volumeHits.push({ amount: amount, unit: unit, qty: qty, container: container });
    }
    if (totalOverrideG > 0) {
      if (totalMl > 0) return '';
      totalG = totalOverrideG;
    }
    if (totalOverrideMl > 0) {
      if (totalG > 0) return '';
      totalMl = totalOverrideMl;
    }
    /* 중량과 액체가 섞여 있으면 기준을 하나로 정할 수 없어 표시하지 않는다 */
    if (totalG > 0 && totalMl > 0) return '';

    if (totalG > 0) {
      if (totalG > 500000) return ''; /* 500kg 초과는 수량 오탐으로 간주 */
      var per100g = total / (totalG / 100);
      if (!unitPriceValid(per100g, total)) return '';
      return '100g당 ' + formatUnitPrice(per100g);
    }

    if (totalMl > 0) {
      if (totalMl > 1000000) return ''; /* 1,000L 초과는 오탐 */
      /* 용량 × 용기 수가 분명한 단일 구성(예: 2L 30병)은 용기당 가격을 우선 표시 */
      if (volumeHits.length === 1 && volumeHits[0].container && volumeHits[0].qty >= 2) {
        var each = total / volumeHits[0].qty;
        if (unitPriceValid(each, total)) {
          return '1' + normalizeUnitLabel(volumeHits[0].container) + '당 ' + formatUnitPrice(each);
        }
      }
      var per100ml = total / (totalMl / 100);
      if (!unitPriceValid(per100ml, total)) return '';
      return '100ml당 ' + formatUnitPrice(per100ml);
    }

    /* 용량 없이 수량 묶음만 있는 경우 (예: 30캔 → 1캔당) */
    var qtyRe = /(\d{1,4})\s*(병|개입|개|입|팩|봉|포|롤|매|세트|박스|캔)/g;
    var qtyHits = [];
    var qm;
    while ((qm = qtyRe.exec(text)) !== null) {
      var n = parseInt(qm[1], 10);
      if (!isFinite(n) || n > UNIT_PRICE_LABEL_MAX_QTY) return '';
      if (n >= 2) qtyHits.push({ n: n, unit: qm[2] });
    }
    if (qtyHits.length !== 1) return '';
    var perEach = total / qtyHits[0].n;
    if (!unitPriceValid(perEach, total)) return '';
    return '1' + normalizeUnitLabel(qtyHits[0].unit) + '당 ' + formatUnitPrice(perEach);
  }

  function isFoodKeywordDeal(deal) {
    if (deal.category === '주방가전' || deal.category === '생활가전' || deal.category === '생활잡화') return false;
    if (deal.category !== '식품' && deal.category !== '로켓프레시' && KITCHEN_GEAR_RE.test(deal.title || '')) return false;
    return true;
  }

  function matchesFoodKeyword(deal, re, skipRamen) {
    if (!isFoodKeywordDeal(deal)) return false;
    var title = deal.title || '';
    if (skipRamen && RAMEN_TITLE_RE.test(title)) return false;
    return re.test(title);
  }

  /* v27: 칩 바 2줄 분리 — 각 칩의 row 로 1줄(filter)·2줄(category)을 나눈다.
     1줄: 전체 · G마켓(v34 · 딜 있을 때만) · ❤️ 찜함(1개 이상일 때만) · 오늘의 특가 · 로켓배송 · 인기 핫딜 · 로켓프레시
     2줄: 육류·닭 · 수산물 · 밀키트·간편식 · 라면·간식 · 생수·음료 · 주방가전 · 생활가전 · 생활잡화
     두 줄은 각각 독립 가로 스크롤이고, 0개인 칩은 renderChips 에서 자동 숨김(전체·선택 중인 칩 제외).
     한 줄에 보이는 칩이 하나도 없으면 그 줄 자체를 숨긴다. */
  var CATEGORIES = [
    { id: 'all', row: 'filter', label: '전체', match: function () { return true; } },
    /* v34: G마켓 수동 엄선 특가 — 만료 전 딜이 0개면 renderChipRow 에서 자동 숨김 (전체 바로 뒤) */
    { id: 'gmarket', row: 'filter', label: 'G마켓', match: function (d) { return d.mall === 'gmarket'; } },
    /* v36: 토스쇼핑 쉐어링크 특가 — 만료 전 딜이 0개면 renderChipRow 에서 자동 숨김 (G마켓 바로 뒤) */
    { id: 'toss', row: 'filter', label: '토스', match: function (d) { return d.mall === 'toss'; } },
    { id: 'goldbox', row: 'filter', label: '오늘의 특가', match: function (d) { return isGoldbox(d); } },
    { id: 'rocket', row: 'filter', label: '로켓배송', match: function (d) { return d.rocket === true; } },
    { id: 'search', row: 'filter', label: '인기 핫딜', match: function (d) { return d.source === 'search'; } },
    { id: 'fresh', row: 'filter', label: '로켓프레시', match: function (d) { return d.fresh === true || d.category === '로켓프레시' || /\[로켓프레시\]/.test(d.title || ''); } },
    { id: 'meat', row: 'category', label: '육류·닭', match: function (d) { return hasItemCategory(d, '육류·닭') || matchesFoodKeyword(d, MEAT_RE, true); } },
    { id: 'seafood', row: 'category', label: '수산물', match: function (d) { return hasItemCategory(d, '수산물') || matchesFoodKeyword(d, SEAFOOD_RE, true); } },
    { id: 'meal', row: 'category', label: '밀키트·간편식', match: function (d) { return hasItemCategory(d, '밀키트·간편식') || matchesFoodKeyword(d, MEAL_RE, true); } },
    { id: 'snack', row: 'category', label: '라면·간식', match: function (d) { return hasItemCategory(d, '라면·간식') || matchesFoodKeyword(d, SNACK_RE, false); } },
    { id: 'drink', row: 'category', label: '생수·음료', match: function (d) { return hasItemCategory(d, '생수·음료') || matchesFoodKeyword(d, DRINK_RE, true); } },
    /* v55: 토스 BEST 인기템의 두부·콩나물·계란·버섯 등 신선 먹거리 */
    { id: 'freshfood', row: 'category', label: '신선식품', match: function (d) { return hasItemCategory(d, '신선식품'); } },
    { id: 'kitchen', row: 'category', label: '주방가전', match: function (d) { return d.category === '주방가전'; } },
    { id: 'appliance', row: 'category', label: '생활가전', match: function (d) { return d.category === '생활가전'; } },
    { id: 'etc', row: 'category', label: '생활잡화', match: function (d) { return d.category === '기타' || d.category === '생활잡화'; } }
  ];

  var CATEGORY_EMOJI = {
    '전체': '🔥',
    '식품': '🍎',
    '주방가전': '🍳',
    '생활가전': '🧹',
    '로켓프레시': '🥬',
    '기타': '🧺',
    '육류·닭': '🥩',
    '수산물': '🐟',
    '밀키트·간편식': '🍲',
    '라면·간식': '🍜',
    '생수·음료': '💧',
    '신선식품': '🥬',
    '생활잡화': '🧺'
  };
  /* v28: 하단 '카테고리' 탭 모달 — 상단 2줄 칩(CATEGORIES)과 같은 항목·개수·이모지 */
  var CAT_PICK_EMOJI = {
    all: '🏷️',
    liked: '❤️',
    goldbox: '⚡',
    rocket: '🚀',
    search: '🔥',
    fresh: '🥬',
    gmarket: '🟢',
    toss: '🔵',
    meat: '🥩',
    seafood: '🐟',
    meal: '🍲',
    snack: '🍜',
    drink: '💧',
    freshfood: '🥬',
    kitchen: '🍳',
    appliance: '🔌',
    etc: '🧺'
  };

  /* 골드박스(오늘의 특가) 판별 — '오늘의 특가' 칩·섹션 공용 기준 */
  function isGoldbox(deal) {
    return deal.source === 'goldbox' || deal.badge === '골드박스';
  }

  /* v34: G마켓 딜의 품목 카테고리(육류·닭 … 생수·음료) 직접 매칭 (v36: 토스도 동일 기준, v57: 제철 쿠팡도 포함) */
  function hasItemCategory(deal, label) {
    return (deal.mall === 'gmarket' || deal.mall === 'toss' || deal.mall === 'coupang') && deal.category === label;
  }

  /* v34: G마켓 '플래시세일·온라인 최저가'는 상단에 눈에 띄게 */
  function hotPriority(deal) {
    return deal.mall === 'gmarket' && (deal.flashSale || deal.onlineLowest) ? 1 : 0;
  }

  /* 여러 칩의 match 를 하나로 묶는 섹션용 매처 (예: meat | seafood | meal) */
  function matchAnyCategory(ids) {
    return function (deal) {
      for (var i = 0; i < ids.length; i++) {
        for (var j = 0; j < CATEGORIES.length; j++) {
          if (CATEGORIES[j].id === ids[i] && CATEGORIES[j].match(deal)) return true;
        }
      }
      return false;
    };
  }

  /* 섹션 정의(v24) — '전체' 홈 화면(검색어 없음) 전용 '중복 0건' 5섹션 큐레이션.
     computeSections 가 위에서 이미 보여 준 상품 ID 를 seen 세트에 넣어 아래 섹션에서 제외한다.
     마지막 생활잡화(전체 매치)가 남은 딜을 모두 받아 누락 0건을 보장한다. */
  var SECTIONS = [
    {
      /* v56/v57: 🍊 제철음식 — data/seasonal_deals.json 의 seasonal 딜(3사 20개)만 맨 위 섹션으로 모은다 */
      key: 'seasonal',
      title: '제철음식',
      match: function (d) { return d.seasonal === true; }
    },
    {
      /* v34: G마켓 플래시세일·온라인 최저가를 '전체' 홈 맨 위에 강조 */
      key: 'gmarket',
      title: 'G마켓 초특가',
      match: function (d) { return d.mall === 'gmarket' && (d.flashSale || d.onlineLowest); }
    },
    {
      /* v36: 토스쇼핑 쉐어링크 특가 — 파란 토스 배지·선착순특가·30일 최저가·남은 시간·내일도착 */
      key: 'toss',
      title: '토스 선착순특가',
      match: function (d) { return d.mall === 'toss' && !d.isBest; }
    },
    {
      /* v55: 🏆 토스 BEST 인기템 — 마감(expiresAt null) 없이 상시 노출되는 국민 인기템 10개 */
      key: 'tossbest',
      title: '🏆 토스 BEST 인기템',
      match: function (d) { return d.mall === 'toss' && d.isBest; }
    },
    {
      key: 'today',
      title: '오늘의 특가',
      limit: 28,
      match: isGoldbox
    },
    {
      key: 'meatbox',
      title: '육류·수산물·밀키트',
      match: matchAnyCategory(['meat', 'seafood', 'meal'])
    },
    {
      key: 'snackbox',
      title: '라면·간식·음료',
      match: matchAnyCategory(['snack', 'drink'])
    },
    {
      key: 'kitchenbox',
      title: '주방·생활가전',
      match: matchAnyCategory(['kitchen', 'appliance'])
    },
    {
      key: 'living',
      title: '생활잡화',
      match: function () { return true; }
    }
  ];

  var els = {
    sampleBanner: document.getElementById('sampleBanner'),
    heroSection: document.getElementById('heroSection'),
    searchInput: document.getElementById('searchInput'),
    searchClear: document.getElementById('searchClear'),
    popularSearches: document.getElementById('popularSearches'),
    recentBar: document.getElementById('recentBar'),
    installBanner: document.getElementById('installBanner'),
    installBannerBtn: document.getElementById('installBannerBtn'),
    installBannerClose: document.getElementById('installBannerClose'),
    backToTop: document.getElementById('backToTop'),
    popularPicks: document.getElementById('popularPicks'),
    tossLanding: document.getElementById('tossLanding'),
    categoryChips: document.getElementById('categoryChips'),
    quickFilters: document.getElementById('quickFilters'),
    quickClear: document.getElementById('quickClear'),
    toast: document.getElementById('toast'),
    filterChips: document.getElementById('filterChips'),
    categoryRow: document.getElementById('categoryRow'),
    listToolbar: document.getElementById('listToolbar'),
    sortBar: document.getElementById('sortBar'),
    checkedAt: document.getElementById('checkedAt'),
    sections: document.getElementById('sections'),
    searchResults: document.getElementById('searchResults'),
    resultsTitle: document.getElementById('resultsTitle'),
    resultsCount: document.getElementById('resultsCount'),
    resultsGrid: document.getElementById('resultsGrid'),
    resultsMidnight: document.getElementById('resultsMidnight'),
    emptyState: document.getElementById('emptyState'),
    emptyTitle: document.getElementById('emptyTitle'),
    emptyDesc: document.getElementById('emptyDesc'),
    resetSearchBtn: document.getElementById('resetSearchBtn'),
    errorState: document.getElementById('errorState'),
    retryBtn: document.getElementById('retryBtn'),
    updatedAt: document.getElementById('updatedAt'),
    notifyBtn: document.getElementById('notifyBtn'),
    youtubeBtn: document.getElementById('youtubeBtn'),
    backBtn: document.getElementById('backBtn'),
    tabbar: document.querySelector('.tabbar'),
    picksTab: document.getElementById('picksTab'),
    influencerTab: document.getElementById('influencerTab'),
    modalBackdrop: document.getElementById('modalBackdrop'),
    modalRoot: document.getElementById('modalRoot'),
    modalClose: document.getElementById('modalClose'),
    modalBody: document.getElementById('modalBody')
  };

  var state = {
    deals: [],
    allDeals: [],
    mode: 'sample',
    updatedAt: '',
    category: '전체',
    query: '',
    sort: 'latest',
    likes: {},
    quick: { lowest: false, free: false, online: false, fav: false },
    mallFilter: '',
    src: '',
    expanded: {},
    tossLandingLinks: [],
    tossBestDeals: [],
    seasonalMeta: null,
    seasonalDeals: [],
    recent: [],
    loaded: false,
    config: {
      telegramChannelUrl: '',
      youtubeUrl: '',
      museUrl: '',
      influencerUrl: '',
      appUrl: ''
    }
  };

  var deferredInstallPrompt = null;
  var lastFocused = null;
  var modalOpen = false;

  /* ---------- helpers ---------- */

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
    });
  }

  function validHttpUrl(value) {
    var raw = String(value == null ? '' : value).trim();
    if (!raw) return '';
    try {
      var url = new URL(raw, window.location.href);
      if (url.protocol === 'http:' || url.protocol === 'https:') return url.href;
    } catch (err) { /* ignore */ }
    return '';
  }

  function safeUrl(value) {
    var raw = String(value == null ? '' : value).trim();
    if (!raw || raw === '#') return '#';
    return validHttpUrl(raw) || '#';
  }

  function toNumber(value) {
    if (typeof value === 'number' && isFinite(value)) return value;
    var cleaned = String(value == null ? '' : value).replace(/[^0-9.\-]/g, '');
    var num = parseFloat(cleaned);
    return isFinite(num) ? num : 0;
  }

  function formatPrice(value) {
    var n = Math.round(Number(value) || 0);
    return n.toLocaleString('ko-KR') + '원';
  }

  function formatUpdated(iso) {
    if (!iso) return '';
    var date = new Date(iso);
    if (isNaN(date.getTime())) return String(iso);
    try {
      var parts = new Intl.DateTimeFormat('ko-KR', {
        timeZone: 'Asia/Seoul',
        year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
      }).formatToParts(date);
      var map = {};
      parts.forEach(function (p) { map[p.type] = p.value; });
      return map.year + '.' + map.month + '.' + map.day + ' ' + map.hour + ':' + map.minute;
    } catch (err) {
      return String(iso);
    }
  }

  /* v26: 가격 확인 시각 — updated_at(ISO)을 KST HH:MM 으로 변환 */
  function formatClockKst(iso) {
    if (!iso) return '';
    var date = new Date(iso);
    if (isNaN(date.getTime())) return '';
    try {
      var parts = new Intl.DateTimeFormat('ko-KR', {
        timeZone: 'Asia/Seoul',
        hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
      }).formatToParts(date);
      var map = {};
      parts.forEach(function (p) { map[p.type] = p.value; });
      if (!map.hour || !map.minute) return '';
      return map.hour + ':' + map.minute;
    } catch (err) {
      return '';
    }
  }

  /* ---------- v41: KST 자정 마감 카운트다운 (로컬 타임존 무관 · UTC+9 고정 계산) ---------- */
  var KST_OFFSET_MS = 9 * 60 * 60 * 1000;
  var DAY_MS = 24 * 60 * 60 * 1000;

  function nowMs(now) {
    if (now instanceof Date) return now.getTime();
    if (typeof now === 'number' && isFinite(now)) return now;
    return Date.now();
  }

  /* 다음 KST 자정(24:00)까지 남은 밀리초 — 로컬 타임존과 무관하게 항상 Asia/Seoul 기준 */
  function kstMidnightRemainingMs(now) {
    var kst = new Date(nowMs(now) + KST_OFFSET_MS);
    var elapsed = kst.getUTCHours() * 3600000 + kst.getUTCMinutes() * 60000 +
      kst.getUTCSeconds() * 1000 + kst.getUTCMilliseconds();
    return DAY_MS - elapsed;
  }

  /* 'HH:MM:SS' — 자정 직후(24:00:00)는 23:59:59 로 보정해 하루 단위로 표시 */
  function formatMidnightCountdown(now) {
    var totalSeconds = Math.ceil(kstMidnightRemainingMs(now) / 1000);
    if (totalSeconds >= 86400) totalSeconds = 86399;
    if (totalSeconds < 0) totalSeconds = 0;
    var h = Math.floor(totalSeconds / 3600);
    var m = Math.floor((totalSeconds % 3600) / 60);
    var s = totalSeconds % 60;
    function pad(n) { return n < 10 ? '0' + n : String(n); }
    return pad(h) + ':' + pad(m) + ':' + pad(s);
  }

  function kstClockParts(ms) {
    var kst = new Date(Number(ms) + KST_OFFSET_MS);
    return {
      hour: kst.getUTCHours(),
      minute: kst.getUTCMinutes(),
      second: kst.getUTCSeconds()
    };
  }

  function isKstMidnightTimestamp(ms) {
    if (!isFinite(ms) || ms <= 0) return false;
    var p = kstClockParts(ms);
    return p.hour === 23 && p.minute === 59;
  }

  /* 자정(24:00 KST) 마감이 분명한 딜 — 골드박스 또는 KST 23:59 마감(토스 하루특가·기타 일일 특가) */
  function isMidnightDeadlineDeal(deal) {
    if (!deal) return false;
    if (isGoldbox(deal)) return true;
    return Boolean(deal.expiresTs && isKstMidnightTimestamp(deal.expiresTs));
  }

  function midnightCountdownHtml() {
    return '<span class="midnight-chip">⏰ <b data-midnight-countdown>' +
      formatMidnightCountdown() + '</b></span>';
  }

  function updateMidnightCountdowns(now) {
    var text = formatMidnightCountdown(now);
    var nodes = document.querySelectorAll('[data-midnight-countdown]');
    Array.prototype.forEach.call(nodes, function (node) {
      if (node.textContent !== text) node.textContent = text;
    });
  }

  /* ---------- v41: URL 쿼리 파라미터 파싱 (외부 스크립트/추적 코드 없음) ---------- */
  function safeDecodeQueryValue(raw) {
    var value = String(raw == null ? '' : raw).replace(/\+/g, ' ');
    try { return decodeURIComponent(value).trim(); } catch (err) { return ''; }
  }

  function parseQueryString(search) {
    var out = { q: '', mall: '', filter: '', src: '' };
    var text = String(search == null ? '' : search);
    if (text.charAt(0) === '?') text = text.slice(1);
    if (text.charAt(0) === '#') return out;
    var hashIndex = text.indexOf('#');
    if (hashIndex !== -1) text = text.slice(0, hashIndex);
    if (!text) return out;
    text.split('&').forEach(function (pair) {
      if (!pair) return;
      var idx = pair.indexOf('=');
      var key = safeDecodeQueryValue(idx === -1 ? pair : pair.slice(0, idx)).toLowerCase();
      var value = idx === -1 ? '' : safeDecodeQueryValue(pair.slice(idx + 1));
      if (!key) return;
      if (key === 'q') out.q = value;
      else if (key === 'mall') out.mall = value.toLowerCase();
      else if (key === 'filter') out.filter = value.toLowerCase();
      else if (key === 'src' || key === 'utm_source') out.src = value;
    });
    return out;
  }

  function sanitizeSource(raw) {
    var src = String(raw == null ? '' : raw).trim().toLowerCase();
    return /^[a-z0-9_-]{1,40}$/.test(src) ? src : '';
  }

  function rememberTrafficSource(raw) {
    var src = sanitizeSource(raw);
    if (src) state.src = src;
    if (state.src) {
      try { window.sessionStorage.setItem(SRC_STORAGE_KEY, state.src); } catch (err) { /* ignore */ }
    }
  }

  function loadTrafficSource() {
    if (state.src) return state.src;
    try {
      state.src = sanitizeSource(window.sessionStorage.getItem(SRC_STORAGE_KEY) || '');
    } catch (err) { state.src = ''; }
    return state.src;
  }

  function applyQueryParams(search) {
    var params = parseQueryString(typeof search === 'string' ? search : window.location.search);
    if (params.q) {
      state.query = params.q;
      if (els.searchInput) els.searchInput.value = params.q;
      if (els.searchClear) els.searchClear.hidden = false;
    }
    if (params.mall === 'coupang') {
      state.category = '전체';
      state.mallFilter = 'coupang';
    } else if (params.mall === 'gmarket') {
      state.category = 'G마켓';
      state.mallFilter = '';
    } else if (params.mall === 'toss') {
      state.category = '토스';
      state.mallFilter = '';
    }
    if (params.filter) {
      params.filter.split(',').forEach(function (token) {
        var key = QUICK_PARAM_TO_FILTER[String(token || '').trim().toLowerCase()];
        if (key) state.quick[key] = true;
      });
    }
    if (params.src) rememberTrafficSource(params.src);
    else loadTrafficSource();
    return params;
  }

  function syncUrlParams() {
    try {
      if (!window.history || typeof window.history.replaceState !== 'function') return;
      var parts = [];
      var q = state.query.trim();
      if (q) parts.push('q=' + encodeURIComponent(q));
      if (state.mallFilter) parts.push('mall=' + encodeURIComponent(state.mallFilter));
      else if (state.category === 'G마켓') parts.push('mall=gmarket');
      else if (state.category === '토스') parts.push('mall=toss');
      var filters = [];
      QUICK_FILTERS.forEach(function (f) {
        if (state.quick[f.id] && QUICK_FILTER_TO_PARAM[f.id]) filters.push(QUICK_FILTER_TO_PARAM[f.id]);
      });
      if (filters.length) parts.push('filter=' + encodeURIComponent(filters.join(',')));
      if (state.src) parts.push('src=' + encodeURIComponent(state.src));
      var next = window.location.pathname + (parts.length ? '?' + parts.join('&') : '') + window.location.hash;
      window.history.replaceState(null, '', next);
    } catch (err) { /* ignore */ }
  }

  /* v36: 토스쇼핑은 웹에 가격이 없으면(앱에서 가격 보기) 가격을 지어내지 않고 '앱에서 특가 확인 →' 로 노출 */
  function isPriceHidden(deal) {
    return Boolean(deal && deal.mall === 'toss' && !(deal.price > 0));
  }

  function normalizeDeal(raw, index, defaultMall) {
    if (!raw || typeof raw !== 'object') return null;
    var rawMall = String(raw.mall || defaultMall || '').trim().toLowerCase();
    var mall = rawMall === 'gmarket' ? 'gmarket' : (rawMall === 'toss' ? 'toss' : 'coupang');
    var isToss = mall === 'toss';
    /* v36: 토스쇼핑도 마감(expiresAt) 있는 시간제 딜을 쓴다 */
    var hasTimedSale = mall === 'gmarket' || mall === 'toss';
    var title = String(raw.title || raw.productName || '').trim();
    if (!title) return null;

    /* v36: 토스쇼핑은 price 가 null(앱에서 가격 보기)일 수 있다 — 이때는 0 으로 두고 지어내지 않는다 */
    var priceRaw = raw.price != null ? raw.price : raw.productPrice;
    var price = Math.round(toNumber(priceRaw));
    if (price < 0) price = 0;
    if (!isToss && price <= 0) return null;
    if (isToss && price <= 0) price = 0;

    var original = Math.round(toNumber(raw.original_price != null ? raw.original_price : raw.originalPrice));
    var discount = Math.round(toNumber(raw.discount_rate != null ? raw.discount_rate : raw.discountRate));
    /* 실제 원가(original > price)가 없는 딜은 할인율을 만들지 않는다 */
    if (!original || original <= price) {
      original = price;
      discount = 0;
    } else {
      if (!discount || discount <= 0) {
        discount = Math.round(((original - price) / original) * 100);
      }
      if (discount < 1) discount = 1;
      if (discount > 100) discount = 100;
    }

    /* 30일 가격 추적(실제 관측 기록) 기반 필드 — 기록이 없으면 아무것도 만들지 않는다 */
    var prevPrice = Math.round(toNumber(raw.prevPrice != null ? raw.prevPrice : raw.prev_price));
    var priceDropPct = Math.round(toNumber(raw.priceDropPct != null ? raw.priceDropPct : raw.price_drop_pct));
    if (!prevPrice || prevPrice <= price) {
      prevPrice = 0;
      priceDropPct = 0;
    } else {
      if (!priceDropPct || priceDropPct <= 0) {
        priceDropPct = Math.round(((prevPrice - price) / prevPrice) * 100);
      }
      if (priceDropPct < 1) priceDropPct = 1;
      if (priceDropPct > 99) priceDropPct = 99;
    }
    var isLowest30d = Boolean(raw.isLowest30d != null ? raw.isLowest30d : (raw.is_lowest_30d != null ? raw.is_lowest_30d : raw.lowest30d));

    var categories = ['식품', '주방가전', '생활가전', '로켓프레시', '기타',
      '육류·닭', '수산물', '밀키트·간편식', '라면·간식', '생수·음료', '신선식품', '생활잡화'];
    var category = categories.indexOf(raw.category) !== -1 ? raw.category : '기타';

    /* v34: G마켓 마감 시각(ISO 8601) — 지난 딜은 로딩 시점에 바로 걸러낸다 (v36: 토스도 동일) */
    var expiresAt = typeof raw.expiresAt === 'string' ? raw.expiresAt.trim() : '';
    var expiresTs = expiresAt ? Date.parse(expiresAt) : 0;
    if (!isFinite(expiresTs) || expiresTs <= 0) {
      expiresAt = '';
      expiresTs = 0;
    }

    var imageUrl = typeof raw.imageUrl === 'string' ? raw.imageUrl.trim() : '';
    var image = imageUrl || (typeof raw.image === 'string' ? raw.image.trim() : '');
    var url = typeof raw.affiliateUrl === 'string' ? raw.affiliateUrl.trim() : (typeof raw.url === 'string' ? raw.url.trim() : '');

    return {
      id: String(raw.id != null ? raw.id : (raw.product_id != null ? raw.product_id : 'deal-' + index)),
      mall: mall,
      title: title,
      image: image,
      price: price,
      original: original,
      discount: discount,
      prevPrice: prevPrice,
      priceDropPct: priceDropPct,
      isLowest30d: isLowest30d,
      category: category,
      rocket: mall === 'coupang' ? Boolean(raw.rocket != null ? raw.rocket : raw.isRocket) : false,
      rocketFresh: mall === 'coupang' ? Boolean(raw.rocket_fresh != null ? raw.rocket_fresh : raw.rocketFresh) : false,
      fresh: mall === 'coupang' ? Boolean(raw.fresh != null ? raw.fresh : (raw.rocket_fresh != null ? raw.rocket_fresh : raw.rocketFresh)) : false,
      badge: typeof raw.badge === 'string' ? raw.badge.trim() : '',
      isNew: Boolean(raw.is_new != null ? raw.is_new : raw.isNew),
      source: typeof raw.source === 'string' ? raw.source.trim() : '',
      influencer: Boolean(raw.is_influencer != null ? raw.is_influencer : raw.isInfluencer) || raw.source === 'influencer',
      /* v34: G마켓 전용 필드 */
      isStarDelivery: mall === 'gmarket' && Boolean(raw.isStarDelivery),
      isFreeShipping: Boolean(raw.isFreeShipping != null ? raw.isFreeShipping : (raw.free_shipping != null ? raw.free_shipping : raw.is_free_shipping)),
      onlineLowest: mall === 'gmarket' && Boolean(raw.onlineLowest),
      flashSale: hasTimedSale && Boolean(raw.flashSale),
      expiresAt: hasTimedSale ? expiresAt : '',
      expiresTs: hasTimedSale ? expiresTs : 0,
      /* v55: 토스 BEST 인기템 — 마감 없이 상시 노출(expiresAt null), 하루특가와 구분 */
      isBest: isToss && Boolean(raw.isBest),
      /* v56/v57: 🍊 제철음식 전용 딜(별도 파일 seasonal_deals.json · gmarket/coupang/toss) */
      seasonal: Boolean(raw.seasonal) || raw.source === 'gmarket_curator_seasonal',
      seasonTag: typeof raw.seasonTag === 'string' ? raw.seasonTag.trim() : '',
      unitPriceText: mall === 'gmarket' && typeof raw.unitPriceText === 'string' ? raw.unitPriceText.trim() : '',
      /* v36: 토스쇼핑 전용 필드 (flashSale = 선착순특가, isLowest30d = 30일 최저가, isNextDay = 내일도착) */
      isNextDay: isToss && Boolean(raw.isNextDay),
      rating: toNumber(raw.rating),
      reviewCount: Math.round(toNumber(raw.reviewCount)),
      createdAt: typeof raw.createdAt === 'string' ? raw.createdAt.trim() : '',
      url: url || '#',
      order: index
    };
  }

  /* v34: 마감(expiresAt)이 지난 딜은 목록·개수·히어로·카테고리 모달에서 자동 숨김 */
  function isDealExpired(deal, now) {
    if (!deal || !deal.expiresTs) return false;
    return deal.expiresTs <= (now || Date.now());
  }

  function filterActiveDeals(list, now) {
    var ts = now || Date.now();
    return list.filter(function (d) { return !isDealExpired(d, ts); });
  }

  /* 마감까지 남은 시간 문구: 곧 마감 / N분 남음 / N시간 남음 / N일 남음 */
  function formatRemaining(expiresAt, now) {
    if (!expiresAt) return '';
    var end = typeof expiresAt === 'number' ? expiresAt : Date.parse(expiresAt);
    if (!isFinite(end) || end <= 0) return '';
    var ms = end - (now || Date.now());
    if (ms <= 0) return '';
    var minutes = Math.floor(ms / 60000);
    if (minutes < 10) return '곧 마감';
    if (minutes < 60) return minutes + '분 남음';
    var hours = Math.floor(minutes / 60);
    if (hours < 24) return hours + '시간 남음';
    return Math.floor(hours / 24) + '일 남음';
  }

  function mallName(deal) {
    if (deal && deal.mall === 'gmarket') return 'G마켓';
    if (deal && deal.mall === 'toss') return '토스쇼핑';
    return '쿠팡';
  }

  function remainingText(deal) {
    if (!deal || (deal.mall !== 'gmarket' && deal.mall !== 'toss') || !deal.expiresTs) return '';
    return formatRemaining(deal.expiresTs);
  }

  function findCategory(label) {
    for (var i = 0; i < CATEGORIES.length; i++) {
      if (CATEGORIES[i].label === label) return CATEGORIES[i];
    }
    return null;
  }

  function matchesCategory(deal, category) {
    var cat = findCategory(category);
    return cat ? cat.match(deal) : false;
  }

  /* 필터 결과 제목: 칩 이름 뒤에 '핫딜'을 붙이되, 이미 '핫딜'로 끝나는 이름(인기 핫딜)은 그대로 쓴다 */
  function categoryHeading(label) {
    if (label === LIKED_LABEL) return '❤️ 찜한 핫딜';
    return /핫딜$/.test(label) ? label : label + ' 핫딜';
  }

  function matchesQuery(deal, query) {
    var tokens = String(query || '').toLowerCase().replace(/#/g, ' ').split(/\s+/).filter(Boolean);
    if (!tokens.length) return true;
    var haystack = (deal.title + ' ' + deal.id).toLowerCase();
    for (var i = 0; i < tokens.length; i++) {
      if (haystack.indexOf(tokens[i]) === -1) return false;
    }
    return true;
  }

  function byOrder(a, b) { return a.order - b.order; }

  /* v40: 빠른 필터(30일 최저가 · 무료배송 · 온라인 최저가 · 찜) — 여러 개면 AND 조합 */
  function activeQuickFilterIds() {
    var ids = [];
    QUICK_FILTERS.forEach(function (f) {
      if (state.quick[f.id]) ids.push(f.id);
    });
    return ids;
  }

  function hasActiveQuickFilters() {
    return activeQuickFilterIds().length > 0;
  }

  function matchesQuickFilters(deal) {
    for (var i = 0; i < QUICK_FILTERS.length; i++) {
      var f = QUICK_FILTERS[i];
      if (state.quick[f.id] && !f.match(deal)) return false;
    }
    return true;
  }

  function activeQuickFilterLabels() {
    var labels = [];
    QUICK_FILTERS.forEach(function (f) {
      if (state.quick[f.id]) labels.push(f.id === 'fav' ? ('❤️ 찜 (' + likeCount() + ')') : f.label);
    });
    return labels;
  }

  function renderQuickFilters() {
    if (els.quickFilters) {
      var buttons = els.quickFilters.querySelectorAll('.quick-chip[data-quick]');
      Array.prototype.forEach.call(buttons, function (btn) {
        var id = btn.getAttribute('data-quick');
        var active = Boolean(state.quick[id]);
        btn.classList.toggle('is-active', active);
        btn.setAttribute('aria-pressed', active ? 'true' : 'false');
        if (id === 'fav') btn.textContent = '❤️ 찜 (' + likeCount() + ')';
      });
    }
    if (els.quickClear) els.quickClear.hidden = !hasActiveQuickFilters();
  }

  function clearQuickFilters() {
    QUICK_FILTERS.forEach(function (f) { state.quick[f.id] = false; });
    renderQuickFilters();
    renderView();
  }

  function matchesMallFilter(deal) {
    if (!state.mallFilter) return true;
    return deal.mall === state.mallFilter;
  }

  function isFiltering() {
    return state.query.trim().length > 0 || state.category !== '전체' || hasActiveQuickFilters() || Boolean(state.mallFilter);
  }

  /* v26: 정렬 — '전체' 홈에서도 최신순이 아니면 즉시 정렬 그리드로 전환 */
  function isSortedView() {
    return state.sort !== 'latest';
  }

  function isGridView() {
    return isFiltering() || isSortedView();
  }

  function sortLabel(id) {
    for (var i = 0; i < SORT_OPTIONS.length; i++) {
      if (SORT_OPTIONS[i].id === id) return SORT_OPTIONS[i].label;
    }
    return '';
  }

  function dealDiscountPercent(deal) {
    return deal.priceDropPct || deal.discount || 0;
  }

  function sortDeals(list) {
    var arr = list.slice();
    if (state.sort === 'price') {
      return arr.sort(function (a, b) {
        /* v36: 가격이 없는 토스 딜(price 0)은 낮은가격순 맨 뒤로 */
        return ((a.price || Infinity) - (b.price || Infinity)) || (a.order - b.order);
      });
    }
    if (state.sort === 'discount') {
      return arr.sort(function (a, b) {
        var diff = dealDiscountPercent(b) - dealDiscountPercent(a);
        if (diff !== 0) return diff;
        var lowDiff = (b.isLowest30d ? 1 : 0) - (a.isLowest30d ? 1 : 0);
        if (lowDiff !== 0) return lowDiff;
        return (a.price - b.price) || (a.order - b.order);
      });
    }
    return arr.sort(byOrder);
  }

  /* v26/v40: 찜하기(localStorage mealmaster_hotdeal_likes + mealmaster_hotdeal_favs_v1 병행) */
  function loadLikes() {
    var map = {};
    [FAVS_STORAGE_KEY, LIKES_STORAGE_KEY].forEach(function (key) {
      try {
        var raw = window.localStorage.getItem(key);
        var list = raw ? JSON.parse(raw) : [];
        if (Array.isArray(list)) {
          list.forEach(function (id) { if (id != null) map[String(id)] = true; });
        }
      } catch (err) { /* storage unavailable → empty */ }
    });
    return map;
  }

  function saveLikes() {
    try {
      var list = [];
      for (var id in state.likes) {
        if (Object.prototype.hasOwnProperty.call(state.likes, id) && state.likes[id]) list.push(id);
      }
      var serialized = JSON.stringify(list);
      window.localStorage.setItem(FAVS_STORAGE_KEY, serialized);
      window.localStorage.setItem(LIKES_STORAGE_KEY, serialized);
    } catch (err) { /* ignore */ }
  }

  function likeCount() {
    var n = 0;
    for (var id in state.likes) {
      if (Object.prototype.hasOwnProperty.call(state.likes, id) && state.likes[id]) n++;
    }
    return n;
  }

  function syncLikeButtons() {
    var buttons = document.querySelectorAll('.like-btn[data-like-id]');
    Array.prototype.forEach.call(buttons, function (btn) {
      var liked = Boolean(state.likes[btn.getAttribute('data-like-id')]);
      btn.classList.toggle('is-liked', liked);
      btn.setAttribute('aria-pressed', liked ? 'true' : 'false');
      btn.setAttribute('aria-label', liked ? '찜 해제' : '찜하기');
      btn.innerHTML = liked ? '❤️' : '♡';
    });
  }

  function toggleLike(id) {
    if (!id) return;
    if (state.likes[id]) delete state.likes[id];
    else state.likes[id] = true;
    saveLikes();
    syncLikeButtons();
    renderQuickFilters();
    renderChips();
    /* '찜' 필터 중에는 찜을 풀면 목록에서 바로 빠져야 한다 */
    if (state.quick.fav || state.category === LIKED_LABEL) renderView();
  }

  /* v40: 상품 공유 — Web Share API 우선, 미지원·데스크톱은 제휴 링크 복사 + 토스트 */
  var toastTimer = null;

  function showToast(message) {
    if (!els.toast) return;
    els.toast.textContent = message;
    els.toast.hidden = false;
    els.toast.classList.add('is-show');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      els.toast.classList.remove('is-show');
      els.toast.hidden = true;
    }, 1800);
  }

  function findDealById(id) {
    var key = String(id == null ? '' : id);
    var pools = [state.deals, state.allDeals];
    for (var p = 0; p < pools.length; p++) {
      var list = pools[p] || [];
      for (var i = 0; i < list.length; i++) {
        if (String(list[i].id) === key) return list[i];
      }
    }
    return null;
  }

  function dealShareText(deal) {
    var priceText = isPriceHidden(deal) ? '앱에서 특가 확인' : formatPrice(deal.price);
    return '[' + mallName(deal) + '] ' + deal.title + ' · ' + priceText;
  }

  function fallbackCopyText(text) {
    try {
      var area = document.createElement('textarea');
      area.value = text;
      area.setAttribute('readonly', '');
      area.style.position = 'fixed';
      area.style.top = '-9999px';
      area.style.left = '-9999px';
      document.body.appendChild(area);
      area.select();
      area.setSelectionRange(0, area.value.length);
      var ok = document.execCommand('copy');
      document.body.removeChild(area);
      return Boolean(ok);
    } catch (err) {
      return false;
    }
  }

  function copyTextToClipboard(text) {
    var value = String(text == null ? '' : text);
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      return navigator.clipboard.writeText(value).then(function () { return true; },
        function () { return fallbackCopyText(value); });
    }
    return Promise.resolve(fallbackCopyText(value));
  }

  function shareDeal(id) {
    var deal = findDealById(id);
    if (!deal) return;
    var url = validHttpUrl(deal.url) || window.location.href;
    var payload = {
      title: deal.title,
      text: dealShareText(deal),
      url: url
    };
    if (navigator.share && typeof navigator.share === 'function') {
      navigator.share(payload).catch(function (err) {
        if (err && err.name === 'AbortError') return;
        copyTextToClipboard(url).then(function (ok) {
          showToast(ok ? '링크를 복사했어요!' : '링크를 복사하지 못했어요');
        });
      });
      return;
    }
    copyTextToClipboard(url).then(function (ok) {
      showToast(ok ? '링크를 복사했어요!' : '링크를 복사하지 못했어요');
    });
  }

  /* ---------- v43: 🔥 지금 인기템 (실제 필드만으로 점수 계산 · 몰별 최대 2개 균형 TOP 6) ---------- */

  /* 가짜 지표 없이 실제 딜 필드(평점 · 리뷰 수 · 할인율 · 30일 최저가 · 온라인 최저가)만 더한다 */
  function popularPickScore(deal) {
    if (!deal) return 0;
    var score = 0;
    if (deal.rating > 0) score += deal.rating * 20;
    if (deal.reviewCount > 0) score += Math.min(60, Math.log(deal.reviewCount + 1) / Math.LN10 * 20);
    if (deal.discount > 0) score += Math.min(40, deal.discount);
    if (deal.isLowest30d) score += 25;
    if (deal.onlineLowest) score += 15;
    return score;
  }

  function popularPickSort(a, b) {
    var diff = popularPickScore(b) - popularPickScore(a);
    if (diff !== 0) return diff;
    var reviewDiff = (b.reviewCount || 0) - (a.reviewCount || 0);
    if (reviewDiff !== 0) return reviewDiff;
    return byOrder(a, b);
  }

  /* 몰이 한쪽에 쏠리지 않게 각 몰 최대 2개씩 먼저 뽑고, 부족하면 남은 딜에서 점수순으로 채운다 */
  function pickPopularPicks(deals, limit) {
    var maxCount = limit || 6;
    var list = (deals || state.deals || []).slice();
    if (!list.length) return [];
    var sorted = list.sort(popularPickSort);
    var perMall = {};
    var picked = [];
    var pickedIds = {};
    sorted.forEach(function (d) {
      if (picked.length >= maxCount) return;
      var mall = d.mall || 'coupang';
      if (!Object.prototype.hasOwnProperty.call(perMall, mall)) perMall[mall] = 0;
      if (perMall[mall] >= 2) return;
      perMall[mall]++;
      picked.push(d);
      pickedIds[d.id] = true;
    });
    if (picked.length < maxCount) {
      sorted.forEach(function (d) {
        if (picked.length >= maxCount || pickedIds[d.id]) return;
        picked.push(d);
        pickedIds[d.id] = true;
      });
    }
    return picked.sort(popularPickSort).slice(0, maxCount);
  }

  function popularPickCardHtml(deal, rank) {
    var pd = dealPriceDisplay(deal);
    var pctText = pctBadgeText(pd);
    var hiddenPrice = isPriceHidden(deal);
    var priceLabel = hiddenPrice ? '앱에서 특가 확인' : formatPrice(deal.price);
    var emoji = CATEGORY_EMOJI[deal.category] || '🛍️';
    var thumb = deal.image
      ? '<img src="' + esc(deal.image) + '" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">'
      : '';
    var priceRow = hiddenPrice
      ? '<span class="pop-price-toss">앱에서 특가 확인 <span aria-hidden="true">→</span></span>'
      : (pctText ? '<span class="pop-discount' + (pd.drop ? ' is-drop' : '') + '">' + pctText + '</span>' : '') +
        '<span class="pop-price">' + esc(formatPrice(deal.price)) + '</span>';
    return '<a class="pop-card' + (deal.mall === 'toss' ? ' is-toss' : '') + '" href="' + esc(safeUrl(deal.url)) + '" data-deal-id="' + esc(deal.id) + '" target="_blank" rel="noopener noreferrer sponsored" aria-label="' + rank + '위 · ' + esc(deal.title) + ' · ' + esc(priceLabel) + ' ' + esc(mallName(deal)) + '에서 보기">' +
      '<span class="pop-media">' +
        '<span class="pop-ph" aria-hidden="true">' + emoji + '</span>' + thumb +
        '<span class="pop-rank">' + rank + '위</span>' +
      '</span>' +
      '<span class="pop-body">' +
        mallBadgeHtml(deal) +
        '<span class="pop-name">' + esc(deal.title) + '</span>' +
        '<span class="pop-price-row">' + priceRow + '</span>' +
      '</span>' +
    '</a>';
  }

  /* 검색·필터·정렬 모드가 아닌 기본 홈 화면에서만 표시 */
  function renderPopularPicks() {
    if (!els.popularPicks) return;
    var deals = state.loaded && !isGridView() && state.deals.length ? pickPopularPicks(state.deals, 6) : [];
    if (!deals.length) {
      els.popularPicks.hidden = true;
      els.popularPicks.innerHTML = '';
      return;
    }
    var html = '<div class="pop-head">' +
        '<h2 class="pop-title"><span aria-hidden="true">🔥</span> 지금 인기템</h2>' +
        '<span class="pop-sub">리뷰·할인·최저가 기준 TOP ' + deals.length + '</span>' +
      '</div>' +
      '<div class="pop-row">' + deals.map(function (deal, index) { return popularPickCardHtml(deal, index + 1); }).join('') + '</div>';
    els.popularPicks.innerHTML = html;
    els.popularPicks.hidden = false;
  }

  /* ---------- v43: 최근 본 상품 (localStorage mm_recent_deals_v1 · 최대 6개 · 최신순) ---------- */

  function loadRecentDeals() {
    try {
      var raw = window.localStorage.getItem(RECENT_STORAGE_KEY);
      var list = raw ? JSON.parse(raw) : [];
      if (!Array.isArray(list)) return [];
      var seen = {};
      var out = [];
      list.forEach(function (id) {
        var key = String(id == null ? '' : id);
        if (!key || seen[key]) return;
        seen[key] = true;
        out.push(key);
      });
      return out.slice(0, RECENT_MAX);
    } catch (err) { return []; }
  }

  function saveRecentDeals(list) {
    try { window.localStorage.setItem(RECENT_STORAGE_KEY, JSON.stringify(list || [])); } catch (err) { /* ignore */ }
  }

  function rememberRecentDeal(id) {
    var key = String(id == null ? '' : id);
    if (!key) return;
    var list = loadRecentDeals().filter(function (x) { return x !== key; });
    list.unshift(key);
    if (list.length > RECENT_MAX) list = list.slice(0, RECENT_MAX);
    state.recent = list;
    saveRecentDeals(list);
    /* 링크 이동(기본 동작)이 끝난 뒤 바를 다시 그린다 */
    if (typeof setTimeout === 'function') setTimeout(renderRecentBar, 0);
    else renderRecentBar();
  }

  function clearRecentDeals() {
    state.recent = [];
    saveRecentDeals([]);
    renderRecentBar();
  }

  /* 최근 본 id 중 지금 state.deals 에 살아 있는 상품만 최신순으로 */
  function recentDealsForDisplay() {
    var out = [];
    var ids = state.recent && state.recent.length ? state.recent : loadRecentDeals();
    ids.forEach(function (id) {
      for (var i = 0; i < state.deals.length; i++) {
        if (String(state.deals[i].id) === String(id)) { out.push(state.deals[i]); break; }
      }
    });
    return out;
  }

  function recentItemHtml(deal) {
    var emoji = CATEGORY_EMOJI[deal.category] || '🛍️';
    var priceText = isPriceHidden(deal) ? '앱에서 특가 확인' : formatPrice(deal.price);
    var thumb = deal.image
      ? '<img src="' + esc(deal.image) + '" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">'
      : '';
    return '<a class="recent-item" href="' + esc(safeUrl(deal.url)) + '" data-deal-id="' + esc(deal.id) + '" target="_blank" rel="noopener noreferrer sponsored" aria-label="' + esc(deal.title) + ' · ' + esc(priceText) + ' ' + esc(mallName(deal)) + '에서 보기">' +
      '<span class="recent-thumb" aria-hidden="true"><span class="recent-ph">' + emoji + '</span>' + thumb + '</span>' +
      '<span class="recent-info">' +
        '<span class="recent-name">' + esc(deal.title) + '</span>' +
        '<span class="recent-price">' + esc(priceText) + '</span>' +
      '</span>' +
    '</a>';
  }

  /* 검색·필터·정렬 모드가 아닌 기본 홈 화면에서만, 살아 있는 최근 상품이 1개 이상일 때 표시 */
  function renderRecentBar() {
    if (!els.recentBar) return;
    var deals = state.loaded && !isGridView() && state.deals.length > 0 ? recentDealsForDisplay() : [];
    if (!deals.length) {
      els.recentBar.hidden = true;
      els.recentBar.innerHTML = '';
      return;
    }
    var html = '<div class="recent-head">' +
        '<span class="recent-title"><span aria-hidden="true">👀</span> 최근 본 상품</span>' +
        '<button class="recent-clear" id="recentClear" type="button">지우기</button>' +
      '</div>' +
      '<div class="recent-row">' + deals.map(recentItemHtml).join('') + '</div>';
    els.recentBar.innerHTML = html;
    els.recentBar.hidden = false;
  }

  /* ---------- v43: ↑ 맨 위로 플로팅 버튼 (400px 이상 스크롤 시 표시) ---------- */

  function updateBackToTop() {
    if (!els.backToTop) return;
    var y = typeof window.scrollY === 'number' ? window.scrollY : (window.pageYOffset || 0);
    els.backToTop.classList.toggle('is-show', y >= BACK_TO_TOP_THRESHOLD);
  }

  /* ---------- v43: PWA 홈 화면 추가(설치) 배너 ---------- */

  function isStandaloneMode() {
    try {
      if (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) return true;
    } catch (err) { /* ignore */ }
    return Boolean(window.navigator && window.navigator.standalone === true);
  }

  function isIosDevice() {
    var ua = (window.navigator && window.navigator.userAgent) || '';
    return /iPhone|iPad|iPod/i.test(ua);
  }

  function isInstallBannerDismissed(now) {
    try {
      var saved = Number(window.localStorage.getItem(INSTALL_DISMISS_KEY) || 0);
      if (!saved || !isFinite(saved)) return false;
      var current = nowMs(now);
      if (current < saved) return false;
      return (current - saved) < INSTALL_DISMISS_MS;
    } catch (err) { return false; }
  }

  function shouldShowInstallBanner(now) {
    if (isStandaloneMode()) return false;
    if (isInstallBannerDismissed(now)) return false;
    return Boolean(deferredInstallPrompt) || isIosDevice();
  }

  function renderInstallBanner(now) {
    if (!els.installBanner) return;
    els.installBanner.hidden = !shouldShowInstallBanner(now);
  }

  function dismissInstallBanner(now) {
    try { window.localStorage.setItem(INSTALL_DISMISS_KEY, String(nowMs(now))); } catch (err) { /* ignore */ }
    renderInstallBanner(now);
  }

  function showInstallGuide() {
    openModal('' +
      '<h2 class="modal-title" id="modalTitle">📲 홈 화면에 추가</h2>' +
      '<p class="modal-sub">공유 버튼 → 홈 화면에 추가 순서로 누르면 앱처럼 바로 열 수 있어요.</p>' +
      '<div class="modal-section"><ul>' +
        '<li><b>아이폰 Safari</b> · 아래 <b>공유</b> 버튼 → <b>홈 화면에 추가</b></li>' +
        '<li><b>안드로이드 Chrome</b> · 오른쪽 위 ⋮ 메뉴 → <b>홈 화면에 추가</b> 또는 <b>앱 설치</b></li>' +
      '</ul></div>');
  }

  function promptInstall() {
    if (deferredInstallPrompt) {
      var promptEvent = deferredInstallPrompt;
      deferredInstallPrompt = null;
      try {
        promptEvent.prompt();
        if (promptEvent.userChoice && typeof promptEvent.userChoice.then === 'function') {
          promptEvent.userChoice.then(function () { renderInstallBanner(); });
        }
      } catch (err) { /* ignore */ }
      renderInstallBanner();
      return;
    }
    showInstallGuide();
  }

  function renderSortBar() {
    if (!els.sortBar) return;
    var buttons = els.sortBar.querySelectorAll('.sort-chip');
    Array.prototype.forEach.call(buttons, function (btn) {
      var active = btn.getAttribute('data-sort') === state.sort;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
  }

  function renderCheckedAt() {
    if (!els.checkedAt) return;
    var clock = formatClockKst(state.updatedAt);
    if (!clock) {
      els.checkedAt.hidden = true;
      els.checkedAt.textContent = '';
      return;
    }
    els.checkedAt.hidden = false;
    els.checkedAt.textContent = '🕒 ' + clock + ' 기준';
  }

  /* ---------- rendering: build pieces ---------- */

  function mediaHtml(deal, eager) {
    var emoji = CATEGORY_EMOJI[deal.category] || '🛍️';
    return '<div class="media-ph" aria-hidden="true">' + emoji + '</div>' +
      (deal.image
        ? '<img src="' + esc(deal.image) + '" alt="" loading="' + (eager ? 'eager' : 'lazy') + '" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">'
        : '');
  }

  /* 가격 표시용: 실제 원가(original) 또는 30일 최고가 대비 하락(prevPrice) 중
     실제로 기록된 더 높은 기준가를 쓴다. 기록이 없으면 할인 표시를 만들지 않는다. */
  function dealPriceDisplay(deal) {
    var dropRef = deal.prevPrice > deal.price ? deal.prevPrice : 0;
    var origRef = deal.original > deal.price ? deal.original : 0;
    if (dropRef && deal.priceDropPct > 0 && dropRef >= origRef) {
      return { pct: deal.priceDropPct, ref: dropRef, drop: true };
    }
    if (origRef && deal.discount > 0) {
      return { pct: deal.discount, ref: origRef, drop: false };
    }
    return { pct: 0, ref: 0, drop: false };
  }

  function pctBadgeText(pd) {
    if (!pd || pd.pct <= 0) return '';
    return (pd.drop ? '-' : '') + pd.pct + '%';
  }

  function lowestBadgeHtml() {
    return '<span class="badge badge-lowest">📉 30일 최저가</span>';
  }

  /* v31: '표시 가격보다 더 내려갈 수 있다' 신호 — 가격 숫자 뒤 작은 ↓ */
  function priceArrowHtml() {
    return '<span class="price-arrow" aria-hidden="true">↓</span>';
  }

  /* v34: G마켓 = 초록 G마켓 배지, 쿠팡 = 기존 흰 배지, v36: 토스 = 파란 토스 배지 */
  function mallBadgeHtml(deal) {
    if (deal.mall === 'gmarket') return '<span class="badge-mall is-gmarket">G마켓</span>';
    if (deal.mall === 'toss') return '<span class="badge-mall is-toss">토스</span>';
    return '<span class="badge-mall">쿠팡</span>';
  }

  function cardHtml(deal) {
    var badges = [];
    /* v56: 제철음식 딜 — 썸네일 첫 배지로 '제철' 표시 (v52 규칙상 첫 배지만 노출) */
    if (deal.seasonal) badges.push('<span class="badge badge-season">제철</span>');
    /* v36: 토스 '지금 30일 내 최저가예요' → 30일 최저가 배지 */
    if (deal.isLowest30d) badges.push(lowestBadgeHtml());
    if (deal.mall === 'toss') {
      /* v55: BEST 배지를 첫 번째로 — 썸네일 위 서브 배지 겹침 방지 규칙(v52)상 이것만 노출 */
      if (deal.isBest) badges.push('<span class="badge badge-toss-best">BEST</span>');
      if (deal.flashSale) badges.push('<span class="badge badge-toss-flash">선착순특가</span>');
      var tossRemaining = remainingText(deal);
      if (tossRemaining) badges.push('<span class="badge badge-time">⏰ ' + esc(tossRemaining) + '</span>');
      if (deal.isNextDay) badges.push('<span class="badge badge-nextday">내일도착</span>');
    } else if (deal.mall === 'gmarket') {
      if (deal.onlineLowest) badges.push('<span class="badge badge-online">온라인 최저가</span>');
      if (deal.flashSale) badges.push('<span class="badge badge-flash">플래시세일</span>');
      var remaining = remainingText(deal);
      if (remaining) badges.push('<span class="badge badge-time">⏰ ' + esc(remaining) + '</span>');
    } else {
      if (deal.rocket) badges.push('<span class="badge badge-rocket">로켓배송</span>');
      if (deal.rocketFresh) badges.push('<span class="badge badge-fresh">프레시</span>');
      if (deal.isNew) badges.push('<span class="badge badge-new">NEW</span>');
    }
    if (deal.badge === '마감임박' && deal.mall === 'coupang') badges.push('<span class="badge badge-urgent">마감임박</span>');

    var pd = dealPriceDisplay(deal);
    var pctText = pctBadgeText(pd);
    var hiddenPrice = isPriceHidden(deal);
    /* v34: G마켓은 unitPriceText 수동 지정을 우선 표시 (v36: 가격 미노출 토스는 단가 계산 생략) */
    var unitText = (deal.mall === 'gmarket' && deal.unitPriceText) || (hiddenPrice ? '' : computeUnitPriceLabel(deal.title, deal.price));
    var liked = Boolean(state.likes[deal.id]);
    /* v31: 가격 옆 클릭 유도 미니 알약 — 로켓배송은 '와우가?', 일반 배송은 '쿠폰가?'
       v34: G마켓은 '와우가?/쿠폰가?' 대신 쿠폰가 배지(deal.badge)·스타배송(해당 시)
       v36: 토스는 가격 미노출이 기본이라 와우가?/쿠폰가? 알약을 붙이지 않는다 */
    var wowChip;
    if (deal.mall === 'toss') {
      wowChip = '';
    } else if (deal.mall === 'gmarket') {
      wowChip = '';
      if (deal.badge) wowChip += '<span class="wow-chip is-coupon">' + esc(deal.badge) + '</span>';
      if (deal.isStarDelivery) wowChip += '<span class="wow-chip is-star">스타배송</span>';
    } else {
      wowChip = '<span class="wow-chip' + (deal.rocket ? '' : ' is-coupon') + '">' + (deal.rocket ? '와우가?' : '쿠폰가?') + '</span>';
    }

    var priceRowHtml;
    if (hiddenPrice) {
      /* v36: 가격이 웹에 없으면 지어내지 않고 '앱에서 특가 확인 →' 버튼으로 깔끔하게 노출 */
      priceRowHtml = '<span class="deal-price-toss">앱에서 특가 확인 <span aria-hidden="true">→</span></span>';
    } else {
      priceRowHtml = (pctText ? '<span class="deal-discount' + (pd.drop ? ' is-drop' : '') + '">' + pctText + '</span>' : '') +
        '<span class="deal-price">' + esc(formatPrice(deal.price)) + priceArrowHtml() + '</span>' +
        wowChip +
        (pd.ref > 0 ? '<span class="deal-original' + (pd.drop ? ' is-prev' : '') + '">' + esc(formatPrice(pd.ref)) + '</span>' : '');
    }

    /* v36: 토스 평점·상품평 수 */
    var ratingText = '';
    if (deal.mall === 'toss' && deal.rating > 0) {
      ratingText = '<div class="deal-rating">★ ' + esc(String(deal.rating)) +
        (deal.reviewCount > 0 ? ' (' + deal.reviewCount.toLocaleString('ko-KR') + ')' : '') + '</div>';
    }

    var priceLabel = hiddenPrice ? '앱에서 특가 확인' : formatPrice(deal.price);
    var ctaLabel = deal.mall === 'toss' ? '토스에서 보기' : '보러가기';

    return '<article class="deal-card' + (deal.mall === 'toss' ? ' is-toss' : '') + '">' +
      '<a class="deal-link" href="' + esc(safeUrl(deal.url)) + '" data-deal-id="' + esc(deal.id) + '" target="_blank" rel="noopener noreferrer sponsored" aria-label="' + esc(deal.title) + ' · ' + esc(priceLabel) + ' ' + esc(mallName(deal)) + '에서 보기">' +
        '<div class="deal-media">' +
          mediaHtml(deal, false) +
          mallBadgeHtml(deal) +
          (badges.length ? '<div class="badge-stack">' + badges.join('') + '</div>' : '') +
          '<button class="like-btn' + (liked ? ' is-liked' : '') + '" type="button" data-like-id="' + esc(deal.id) + '" aria-pressed="' + (liked ? 'true' : 'false') + '" aria-label="' + (liked ? '찜 해제' : '찜하기') + '">' + (liked ? '❤️' : '♡') + '</button>' +
          '<button class="share-btn" type="button" data-share-id="' + esc(deal.id) + '" aria-label="' + esc(deal.title) + ' 공유·링크 복사"><span aria-hidden="true">↗</span> 공유</button>' +
        '</div>' +
        '<div class="deal-body">' +
          '<h3 class="deal-title">' + esc(deal.title) + '</h3>' +
          ratingText +
          '<div class="deal-price-row">' + priceRowHtml + '</div>' +
          (unitText ? '<div class="deal-unit">' + esc(unitText) + '</div>' : '') +
          '<span class="deal-cta">' + esc(ctaLabel) + ' <span aria-hidden="true">›</span></span>' +
        '</div>' +
      '</a>' +
    '</article>';
  }

  /* ---------- rendering: chips ---------- */

  function chipHtml(cat, q) {
    var count = state.deals.filter(function (d) {
      return cat.match(d) && matchesQuery(d, q);
    }).length;
    var active = state.category === cat.label;
    var mallCls = cat.id === 'toss' ? ' is-toss' : (cat.id === 'gmarket' ? ' is-gmarket' : '');
    return '<button class="chip' + (active ? ' is-active' : '') + mallCls + '" type="button" role="tab" aria-selected="' + (active ? 'true' : 'false') + '" data-cat="' + esc(cat.label) + '">' +
      esc(cat.label) + '<span class="chip-count">' + count + '</span></button>';
  }

  /* v27: 한 줄(row='filter' | 'category')만 그린다. 보이는 칩이 0개면 그 줄 자체를 숨겨 빈 줄을 막는다. */
  function renderChipRow(el, rowKey, q) {
    if (!el) return;
    var html = '';
    CATEGORIES.forEach(function (cat) {
      if (cat.row !== rowKey) return;
      var show = cat.id === 'all' || cat.label === state.category || state.deals.some(function (d) {
        return cat.match(d) && matchesQuery(d, q);
      });
      if (!show) return;
      html += chipHtml(cat, q);
    });
    el.innerHTML = html;
    el.hidden = !html;
  }

  function renderChips() {
    var q = state.query.trim();
    renderChipRow(els.filterChips, 'filter', q);
    renderChipRow(els.categoryRow, 'category', q);
    renderPopularSearches();
  }

  /* ---------- v43: 인기 검색어 추천 칩 ---------- */

  /* 현재 딜 목록에 1건 이상 매칭되는 인기 키워드만 남긴다 (0건 키워드는 자동 숨김) */
  function filterPopularKeywords(deals) {
    var list = deals || state.deals || [];
    if (!list.length) return [];
    return POPULAR_KEYWORDS.filter(function (kw) {
      return list.some(function (d) { return matchesQuery(d, kw); });
    });
  }

  function renderPopularSearches() {
    if (!els.popularSearches) return;
    var keywords = filterPopularKeywords(state.deals);
    if (!keywords.length) {
      els.popularSearches.hidden = true;
      els.popularSearches.innerHTML = '';
      return;
    }
    var activeQuery = state.query.trim();
    var html = '<span class="pop-label">인기</span>';
    keywords.forEach(function (kw) {
      var active = activeQuery === kw;
      html += '<button class="pop-chip' + (active ? ' is-active' : '') + '" type="button" data-pop-kw="' + esc(kw) + '" aria-pressed="' + (active ? 'true' : 'false') + '">' +
        esc(kw) + (active ? '<span class="pop-x" aria-hidden="true">×</span>' : '') + '</button>';
    });
    els.popularSearches.innerHTML = html;
    els.popularSearches.hidden = false;
  }

  function applyPopularKeyword(kw) {
    var keyword = String(kw == null ? '' : kw).trim();
    if (!keyword) return;
    var same = state.query.trim() === keyword;
    state.query = same ? '' : keyword;
    if (els.searchInput) els.searchInput.value = state.query;
    if (els.searchClear) els.searchClear.hidden = !state.query;
    renderChips();
    renderView();
    syncUrlParams();
  }

  /* ---------- rendering: sections ---------- */

  /* 섹션별 딜을 위에서부터 순서대로 배정하며 seen 에 넣어 상품 중복 0건을 만든다 */
  var computedSections = [];

  /* v56: 제철음식 섹션 제목·부제·뱃지는 data/seasonal_deals.json 에서 매월 바꾼다 */
  function seasonalSectionMeta() {
    var meta = state.seasonalMeta || {};
    var month = Number(meta.month);
    var fallbackTitle = (month >= 1 && month <= 12 ? month + '월 ' : '') + '제철음식';
    return {
      title: String(meta.title || '').trim() || fallbackTitle,
      subtitle: String(meta.subtitle || '').trim(),
      badge: String(meta.badge || '').trim()
    };
  }

  function computeSections() {
    var seen = {};
    computedSections = SECTIONS.map(function (sec) {
      var outSec = sec;
      if (sec.key === 'seasonal') {
        var meta = seasonalSectionMeta();
        outSec = {
          key: sec.key,
          title: meta.title,
          subtitle: meta.subtitle,
          badge: meta.badge,
          match: sec.match
        };
      }
      var picked = [];
      state.deals.forEach(function (d) {
        if (seen[d.id]) return;
        if (outSec.limit && picked.length >= outSec.limit) return;
        if (!outSec.match(d)) return;
        picked.push(d);
        seen[d.id] = true;
      });
      return { sec: outSec, deals: picked.sort(byOrder) };
    });
    return computedSections;
  }

  function sectionDeals(key) {
    for (var i = 0; i < computedSections.length; i++) {
      if (computedSections[i].sec.key === key) return computedSections[i].deals;
    }
    return [];
  }

  function sectionBodyHtml(deals, expanded) {
    var cards = deals.map(cardHtml).join('');
    return expanded
      ? '<div class="deal-grid">' + cards + '</div>'
      : '<div class="deal-row">' + cards + '</div>';
  }

  function renderSections() {
    computeSections();
    var html = '';
    computedSections.forEach(function (entry) {
      var sec = entry.sec;
      var deals = entry.deals;
      if (!deals.length) return;
      var expanded = Boolean(state.expanded[sec.key]);
      var toggle = deals.length > 1
        ? '<button class="sec-toggle" type="button" data-sec="' + sec.key + '" aria-expanded="' + (expanded ? 'true' : 'false') + '">' + (expanded ? '접기' : '펼쳐보기') + '</button>'
        : '';
      var midnightChip = deals.some(isMidnightDeadlineDeal) ? midnightCountdownHtml() : '';
      var badgeHtml = sec.badge ? '<span class="season-badge">' + esc(sec.badge) + '</span>' : '';
      var subHtml = sec.subtitle ? '<p class="sec-sub">' + esc(sec.subtitle) + '</p>' : '';
      html += '<section class="section' + (sec.key === 'seasonal' ? ' sec-seasonal' : '') + '" data-sec="' + sec.key + '">' +
        '<div class="sec-head">' +
          '<h2 class="sec-title">' + esc(sec.title) + badgeHtml + '<span class="sec-count">' + deals.length + '</span></h2>' +
          '<span class="sec-right">' + midnightChip + toggle + '</span>' +
        '</div>' + subHtml +
        '<div class="sec-body">' + sectionBodyHtml(deals, expanded) + '</div>' +
      '</section>';
    });
    els.sections.innerHTML = html;
  }

  function toggleSection(key, btn) {
    var sec = null;
    for (var i = 0; i < SECTIONS.length; i++) {
      if (SECTIONS[i].key === key) { sec = SECTIONS[i]; break; }
    }
    if (!sec) return;
    if (!computedSections.length) computeSections();
    var expanded = !state.expanded[key];
    state.expanded[key] = expanded;
    var deals = sectionDeals(key);
    var sectionEl = els.sections.querySelector('.section[data-sec="' + key + '"]');
    if (sectionEl) {
      var body = sectionEl.querySelector('.sec-body');
      if (body) body.innerHTML = sectionBodyHtml(deals, expanded);
    }
    if (btn) {
      btn.textContent = expanded ? '접기' : '펼쳐보기';
      btn.setAttribute('aria-expanded', expanded ? 'true' : 'false');
    }
  }

  /* ---------- rendering: hero (오늘의 초특가 · 가격대 3줄) ---------- */

  /* 가격대별 3줄을 한 줄에 한 상품씩(중복 없음) 고른다.
     한 구간 안에서는 ① 할인율 높은 순 → ② 골드박스 우선 → ③ 먼저 들어온 순.
     딜이 없는 구간은 그 줄을 건너뛰고, 고른 구간이 2개가 안 되면 전체 남은 딜에서 1개 보충한다. */
  var HERO_TIERS = [
    { key: 'tier-100', icon: '💎', label: '10만원+', min: 100000, max: Infinity },
    { key: 'tier-50', icon: '🔥', label: '5만원+', min: 50000, max: 100000 },
    { key: 'tier-10', icon: '⭐', label: '1만원+', min: 10000, max: 50000 }
  ];
  var HERO_FALLBACK_TIER = { key: 'tier-any', icon: '🛍️', label: '오늘의 딜' };

  function heroSort(a, b) {
    return (hotPriority(b) - hotPriority(a)) ||
      (b.discount - a.discount) ||
      ((b.badge === '골드박스' ? 1 : 0) - (a.badge === '골드박스' ? 1 : 0)) ||
      byOrder(a, b);
  }

  function pickHeroDeal(deals) {
    if (!deals.length) return null;
    return deals.slice().sort(heroSort)[0];
  }

  function heroTierFor(deal) {
    for (var i = 0; i < HERO_TIERS.length; i++) {
      if (deal.price >= HERO_TIERS[i].min && deal.price < HERO_TIERS[i].max) return HERO_TIERS[i];
    }
    return HERO_FALLBACK_TIER;
  }

  function pickHeroRows() {
    var pickedIds = {};
    var rows = [];
    HERO_TIERS.forEach(function (tier) {
      var candidates = state.deals.filter(function (d) {
        /* v36: 가격이 없는 토스 딜(price 0)은 히어로 가격대 줄에서 제외 */
        return d.price > 0 && !pickedIds[d.id] && d.price >= tier.min && d.price < tier.max;
      });
      var pick = pickHeroDeal(candidates);
      if (!pick) return;
      pickedIds[pick.id] = true;
      rows.push({ deal: pick, tier: tier });
    });
    if (rows.length < 2) {
      var rest = state.deals.filter(function (d) { return d.price > 0 && !pickedIds[d.id]; });
      var extra = pickHeroDeal(rest);
      if (extra) rows.push({ deal: extra, tier: heroTierFor(extra) });
    }
    return rows;
  }

  /* v34: 히어로 줄 제목 앞 배지 — 쿠팡은 기존 30일 최저가, G마켓은 초록 G마켓·온라인 최저가·플래시세일
     (마감까지 남은 시간은 히어로 CTA 알약에 표시해 상품명이 덜 잘리게 한다)
     v36: 토스는 파란 토스·선착순특가·30일 최저가 */
  function heroTagsHtml(deal) {
    if (deal.mall === 'toss') {
      var tossHtml = '<span class="hero-tag is-toss">토스</span>';
      if (deal.flashSale) tossHtml += '<span class="hero-tag is-flash">선착순특가</span>';
      if (deal.isLowest30d) tossHtml += '<span class="hero-lowest">📉 30일 최저가</span>';
      return tossHtml;
    }
    if (deal.mall !== 'gmarket') {
      return deal.isLowest30d ? '<span class="hero-lowest">📉 30일 최저가</span>' : '';
    }
    var html = '<span class="hero-tag is-gmarket">G마켓</span>';
    if (deal.onlineLowest) html += '<span class="hero-tag is-online">온라인 최저가</span>';
    if (deal.flashSale) html += '<span class="hero-tag is-flash">플래시세일</span>';
    return html;
  }

  function heroCtaText(deal) {
    if (deal.mall === 'toss') {
      if (isPriceHidden(deal)) return '앱에서 특가 확인';
      var tossRemaining = remainingText(deal);
      if (tossRemaining) return '⏰ ' + tossRemaining;
      return '확인';
    }
    if (deal.mall === 'gmarket') {
      var remaining = remainingText(deal);
      if (remaining) return '⏰ ' + remaining;
      if (deal.badge) return deal.badge;
      if (deal.isStarDelivery) return '스타배송';
      return '확인';
    }
    return deal.rocket ? '와우가?' : '쿠폰가?';
  }

  function heroRowHtml(row) {
    var deal = row.deal;
    var pd = dealPriceDisplay(deal);
    var pctText = pctBadgeText(pd);
    var discounted = pd.pct > 0;
    return '<a class="hero-row ' + row.tier.key + '" href="' + esc(safeUrl(deal.url)) + '" data-deal-id="' + esc(deal.id) + '" target="_blank" rel="noopener noreferrer sponsored" aria-label="' + esc(row.tier.label) + ' · ' + esc(deal.title) + ' · ' + esc(formatPrice(deal.price)) + ' ' + esc(mallName(deal)) + '에서 보기">' +
        '<span class="hero-tier" aria-hidden="true">' + esc(row.tier.icon) + '</span>' +
        '<span class="hero-row-info">' +
          '<span class="hero-row-title">' +
            heroTagsHtml(deal) +
            esc(deal.title) +
          '</span>' +
          '<span class="hero-price-row">' +
            '<span class="hero-price-box' + (discounted ? '' : ' no-discount') + '">' +
              (discounted ? '<span class="hero-discount' + (pd.drop ? ' is-drop' : '') + '">' + pctText + '</span>' : '') +
              '<span class="hero-price">' + esc(formatPrice(deal.price)) + priceArrowHtml() + '</span>' +
            '</span>' +
            '<span class="hero-cta" aria-hidden="true">' + esc(heroCtaText(deal)) + ' <span class="hero-cta-arrow">→</span></span>' +
            (pd.ref > 0 ? '<span class="hero-original' + (pd.drop ? ' is-prev' : '') + '">' + esc(formatPrice(pd.ref)) + '</span>' : '') +
          '</span>' +
        '</span>' +
        '<span class="hero-row-media">' + mediaHtml(deal, true) + '</span>' +
      '</a>';
  }

  function renderHero() {
    var rows = pickHeroRows();
    if (!rows.length) {
      els.heroSection.hidden = true;
      els.heroSection.innerHTML = '';
      return;
    }
    els.heroSection.hidden = false;
    var heroMidnight = state.deals.some(isMidnightDeadlineDeal)
      ? '<div class="hero-midnight-row">' + midnightCountdownHtml() + '</div>'
      : '';
    els.heroSection.innerHTML = heroMidnight + '<div class="hero-board">' + rows.map(heroRowHtml).join('') + '</div>';
  }

  /* ---------- rendering: view switch (sections ↔ filtered grid) ---------- */

  function renderView() {
    if (!state.loaded) return;
    renderPopularPicks();
    renderRecentBar();
    if (els.listToolbar) els.listToolbar.hidden = !(state.deals.length > 0);

    if (!state.deals.length) {
      els.searchResults.hidden = true;
      els.sections.hidden = true;
      els.heroSection.hidden = true;
      els.emptyState.hidden = false;
      els.emptyTitle.textContent = '아직 준비된 핫딜이 없어요';
      els.emptyDesc.textContent = '조금 뒤에 다시 확인해 주세요.';
      els.resetSearchBtn.hidden = true;
      return;
    }

    if (!isGridView()) {
      els.searchResults.hidden = true;
      els.sections.hidden = false;
      els.heroSection.hidden = false;
      els.emptyState.hidden = true;
      els.resetSearchBtn.hidden = false;
      return;
    }

    els.sections.hidden = true;
    els.heroSection.hidden = true;

    var q = state.query.trim();
    var results = sortDeals(state.deals.filter(function (d) {
      return matchesCategory(d, state.category) && matchesMallFilter(d) && matchesQuickFilters(d) && matchesQuery(d, q);
    }));

    if (!results.length) {
      els.searchResults.hidden = true;
      els.emptyState.hidden = false;
      els.resetSearchBtn.hidden = false;
      if (q) {
        els.emptyTitle.textContent = '‘' + q + '’에 맞는 핫딜이 없어요';
        els.emptyDesc.textContent = '상품명이나 번호를 다시 확인해 보세요.';
      } else if (state.quick.fav || state.category === LIKED_LABEL) {
        els.emptyTitle.textContent = '아직 찜한 핫딜이 없어요';
        els.emptyDesc.textContent = '마음에 드는 딜의 ♡ 하트를 눌러 모아 보세요.';
      } else if (hasActiveQuickFilters()) {
        els.emptyTitle.textContent = activeQuickFilterLabels().join(' · ') + ' 조건에 맞는 핫딜이 없어요';
        els.emptyDesc.textContent = '필터를 하나씩 풀거나 ✕ 필터 해제를 눌러 보세요.';
      } else {
        els.emptyTitle.textContent = categoryHeading(state.category) + '이 없어요';
        els.emptyDesc.textContent = '다른 카테고리를 골라 보세요.';
      }
      return;
    }

    els.emptyState.hidden = true;
    els.searchResults.hidden = false;
    var title;
    var quickLabels = activeQuickFilterLabels();
    var quickSuffix = quickLabels.length ? quickLabels.join(' · ') : '';
    var mallSuffix = state.mallFilter === 'coupang' ? '쿠팡' : '';
    if (q) {
      title = state.category === '전체' ? '‘' + q + '’ 검색 결과' : state.category + ' · ‘' + q + '’ 검색 결과';
      if (mallSuffix) title = mallSuffix + ' · ' + title;
      if (quickSuffix) title += ' · ' + quickSuffix;
    } else if (state.category === '전체') {
      title = quickSuffix || mallSuffix ? [mallSuffix, quickSuffix].filter(Boolean).join(' · ') + ' 핫딜' : '전체 핫딜';
    } else {
      title = categoryHeading(state.category) + (quickSuffix ? ' · ' + quickSuffix : '');
    }
    if (isSortedView()) title += ' · ' + sortLabel(state.sort);
    els.resultsTitle.textContent = title;
    els.resultsCount.textContent = results.length + '개';
    els.resultsGrid.innerHTML = results.map(cardHtml).join('');
    if (els.resultsMidnight) {
      var showResultsMidnight = results.some(isMidnightDeadlineDeal);
      els.resultsMidnight.hidden = !showResultsMidnight;
      els.resultsMidnight.innerHTML = showResultsMidnight ? midnightCountdownHtml() : '';
    }
    updateMidnightCountdowns();
  }

  function renderUpdatedAt() {
    var label = formatUpdated(state.updatedAt);
    if (!label) {
      els.updatedAt.hidden = true;
      els.updatedAt.textContent = '';
      return;
    }
    var pillClass = state.mode === 'live' ? 'mode-pill live' : 'mode-pill';
    var pillText = state.mode === 'live' ? '실시간 갱신' : '샘플 데이터';
    els.updatedAt.hidden = false;
    els.updatedAt.innerHTML = '마지막 업데이트 ' + esc(label) + ' (KST) <span class="' + pillClass + '">' + pillText + '</span>';
  }

  function renderSampleBanner() {
    els.sampleBanner.hidden = state.mode !== 'sample';
  }

  /* v37: 토스쇼핑 특가지면 바로가기 — 검색창 바로 위 슬림 1줄 바
     히어로 행과 같은 높이(52/62/48px)·모서리(14/16/12px)·상하 패딩(5/6/4px)에
     항목별 포인트 컬러 + 짧은 라벨 + 초소형 서브 텍스트 */
  /* v39: 토스쇼핑 특가지면 바로가기 — 토스 상품 카드(.badge-mall.is-toss)와 같은 파란 '토스' 배지 통일 */
  var TOSS_LAND_META = {
    flash:  { icon: '⚡', label: '선착순특가', sub: '매일 00시', tone: 'is-flash' },
    lowest: { icon: '💰', label: '최저가보상', sub: '10배 보상', tone: 'is-lowest' },
    oasis:  { icon: '🌙', label: '오아시스', sub: '새벽배송', tone: 'is-oasis' },
    beauty: { icon: '✨', label: '뷰티', sub: '특가', tone: 'is-beauty' },
    home:   { icon: '🛍️', label: '쇼핑홈', sub: '전체', tone: 'is-home' }
  };

  function tossLandMeta(link) {
    var meta = link && TOSS_LAND_META[link.id];
    if (meta) return meta;
    return {
      icon: '🔵',
      label: (link && link.title) || '쇼핑',
      sub: (link && link.subtitle) || '',
      tone: 'is-lowest'
    };
  }

  function renderTossLanding() {
    if (!els.tossLanding) return;
    var links = state.tossLandingLinks || [];
    if (!links.length) {
      els.tossLanding.hidden = true;
      els.tossLanding.innerHTML = '';
      return;
    }
    var html = '<div class="toss-land-row" aria-label="토스쇼핑 특가지면 바로가기">';
    links.forEach(function (link) {
      var meta = tossLandMeta(link);
      var label = meta.label || link.title;
      var aria = '토스 ' + label + (meta.sub ? ' · ' + meta.sub : '');
      html += '<a class="toss-land-chip ' + meta.tone + '" href="' + esc(safeUrl(link.url)) + '" target="_blank" rel="noopener noreferrer sponsored" aria-label="' + esc(aria) + '">' +
        '<span class="toss-land-ico" aria-hidden="true">' + esc(meta.icon) + '</span>' +
        '<span class="toss-land-text">' +
          '<span class="toss-land-name">' + esc(label) + '</span>' +
          '<span class="toss-land-sub-row">' +
            '<span class="toss-land-pill">토스</span>' +
            (meta.sub ? '<span class="toss-land-sub">' + esc(meta.sub) + '</span>' : '') +
          '</span>' +
        '</span>' +
        '<span class="toss-land-go" aria-hidden="true">›</span>' +
      '</a>';
    });
    html += '</div>';
    els.tossLanding.hidden = false;
    els.tossLanding.innerHTML = html;
    bindTossLandingHint();
  }

  /* v37: 오른쪽에 더 볼 항목이 있을 때만 페이드 + 화살표 스크롤 힌트 */
  var tossLandHintBound = false;

  function updateTossLandingHint() {
    if (!els.tossLanding) return;
    var row = els.tossLanding.querySelector('.toss-land-row');
    if (!row) { els.tossLanding.classList.remove('is-more'); return; }
    var more = row.scrollWidth - row.clientWidth - row.scrollLeft > 4;
    els.tossLanding.classList.toggle('is-more', more);
  }

  function bindTossLandingHint() {
    var row = els.tossLanding.querySelector('.toss-land-row');
    if (!row) return;
    row.addEventListener('scroll', updateTossLandingHint, { passive: true });
    if (!tossLandHintBound) {
      tossLandHintBound = true;
      window.addEventListener('resize', updateTossLandingHint);
    }
    updateTossLandingHint();
    if (typeof window.requestAnimationFrame === 'function') window.requestAnimationFrame(updateTossLandingHint);
  }

  function renderAll() {
    renderSampleBanner();
    renderInstallBanner();
    renderQuickFilters();
    renderChips();
    renderHero();
    renderTossLanding();
    renderSections();
    renderSortBar();
    renderCheckedAt();
    renderUpdatedAt();
    renderView();
    updateMidnightCountdowns();
  }

  function skeletonCardHtml() {
    return '<div class="skeleton-card" aria-hidden="true">' +
      '<div class="skeleton-media skeleton-shimmer"></div>' +
      '<div class="skeleton-line skeleton-shimmer"></div>' +
      '<div class="skeleton-line short skeleton-shimmer"></div>' +
    '</div>';
  }

  function showSkeleton() {
    var skeletons = '';
    for (var i = 0; i < 6; i++) skeletons += skeletonCardHtml();
    els.heroSection.hidden = false;
    els.heroSection.innerHTML = '<div class="hero-skeleton skeleton-shimmer" aria-hidden="true"></div>';
    els.searchResults.hidden = true;
    els.emptyState.hidden = true;
    els.sections.hidden = false;
    els.sections.innerHTML = '<section class="section">' +
      '<div class="sec-head"><h2 class="sec-title">핫딜 불러오는 중</h2></div>' +
      '<div class="deal-row">' + skeletons + '</div>' +
    '</section>';
  }

  /* ---------- modal ---------- */

  function openModal(html) {
    if (!modalOpen) lastFocused = document.activeElement;
    els.modalBody.innerHTML = html;
    /* v28: 카테고리 모달은 항목이 13~14개라 한 화면에 다 보이도록 별도 클래스를 붙인다 */
    els.modalRoot.classList.toggle('is-cat-modal', html.indexOf('cat-group') !== -1);
    els.modalBackdrop.hidden = false;
    document.body.classList.add('modal-open');
    modalOpen = true;
    els.modalRoot.focus({ preventScroll: true });
  }

  function closeModal() {
    if (!modalOpen) return;
    els.modalBackdrop.hidden = true;
    els.modalBody.innerHTML = '';
    els.modalRoot.classList.remove('is-cat-modal');
    document.body.classList.remove('modal-open');
    modalOpen = false;
    setActiveTab('home');
    if (lastFocused && typeof lastFocused.focus === 'function') {
      lastFocused.focus({ preventScroll: true });
    }
    lastFocused = null;
  }

  function telegramChannelHtml(url) {
    if (url) {
      return '<a class="channel-btn telegram" href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">' +
        '<span class="channel-icon" aria-hidden="true">✈️</span>' +
        '<span class="channel-label">텔레그램 채널 열기</span>' +
        '<span class="channel-arrow" aria-hidden="true">→</span>' +
      '</a>';
    }
    return '<div class="channel-btn telegram is-soon">' +
      '<span class="channel-icon" aria-hidden="true">✈️</span>' +
      '<span class="channel-label">텔레그램 자동 알림 준비 중</span>' +
      '<span class="soon-badge">준비 중</span>' +
    '</div>';
  }

  function notifyModalHtml() {
    var canInstall = Boolean(deferredInstallPrompt);
    var telegram = state.config.telegramChannelUrl;
    var note = telegram
      ? '텔레그램 채널을 누르면 새 핫딜이 올라올 때마다 가장 빠르게 알림을 받아 볼 수 있어요.'
      : '텔레그램 자동 알림을 준비하고 있어요. 곧 이 버튼으로 채널에 바로 들어올 수 있어요.';
    return '' +
      '<h2 class="modal-title" id="modalTitle">🔔 알림받기</h2>' +
      '<p class="modal-sub">새 핫딜이 올라오면 가장 빠르게 받아 볼 수 있어요.</p>' +
      '<div class="channel-list">' +
        telegramChannelHtml(telegram) +
      '</div>' +
      '<div class="modal-section">' +
        '<h3>📲 홈 화면에 추가 (PWA)</h3>' +
        '<ul>' +
          '<li><b>안드로이드 Chrome</b> · 오른쪽 위 ⋮ 메뉴 → <b>홈 화면에 추가</b> 또는 <b>앱 설치</b></li>' +
          '<li><b>아이폰 Safari</b> · 아래 <b>공유</b> 버튼 → <b>홈 화면에 추가</b></li>' +
          '<li><b>PC Chrome·Edge</b> · 주소창 오른쪽 <b>설치</b> 아이콘 클릭</li>' +
        '</ul>' +
      '</div>' +
      '<button class="modal-btn" id="installBtn" type="button"' + (canInstall ? '' : ' hidden') + '>지금 홈 화면에 추가하기</button>' +
      '<p class="modal-note">' + note + '</p>';
  }

  /* v28: 하단 '카테고리' 탭 모달 — 상단 2줄 칩(CATEGORIES)과 100% 동일한 항목·개수로 필터한다.
     ① '특가 · 배송' = row 'filter' (찜함은 1개 이상일 때만) ② '품목별' = row 'category' (0개면 자동 숨김).
     항목을 누르면 data-cat-pick → state.category 적용 → render → 모달 닫기 → 맨 위로 스크롤. */
  function sectionModalHtml() {
    var q = state.query.trim();
    function countOf(cat) {
      return state.deals.filter(function (d) {
        return cat.match(d) && matchesQuery(d, q);
      }).length;
    }
    function itemHtml(cat, count) {
      var active = state.category === cat.label;
      var labelText = cat.id === 'liked' ? cat.label.replace(/^[^가-힣A-Za-z0-9]+/, '') : cat.label;
      return '<button class="cat-item' + (active ? ' is-active' : '') + '" type="button" data-cat-pick="' + esc(cat.label) + '"' + (active ? ' aria-current="true"' : '') + '>' +
        '<span><span class="cat-emoji" aria-hidden="true">' + (CAT_PICK_EMOJI[cat.id] || '🏷️') + '</span>' + esc(labelText) + '</span>' +
        '<span class="cat-meta">' + count + '개' + (active ? ' <span class="cat-check" aria-hidden="true">✓</span>' : '') + '</span>' +
      '</button>';
    }
    function groupHtml(rowKey, title, hideEmpty) {
      var rows = '';
      CATEGORIES.forEach(function (cat) {
        if (cat.row !== rowKey) return;
        var count = countOf(cat);
        if (cat.id === 'liked' && count < 1) return;
        /* v34: G마켓 항목은 만료 전 딜이 있을 때만(0개면 숨김) */
        if (cat.id === 'gmarket' && count < 1) return;
        /* v36: 토스 항목도 만료 전 딜이 있을 때만(0개면 숨김) */
        if (cat.id === 'toss' && count < 1) return;
        if (hideEmpty && count < 1) return;
        rows += itemHtml(cat, count);
      });
      if (!rows) return '';
      return '<section class="cat-group" data-cat-group="' + rowKey + '">' +
        '<h3 class="cat-group-title">' + esc(title) + '</h3>' +
        '<div class="cat-list">' + rows + '</div>' +
      '</section>';
    }
    return '' +
      '<h2 class="modal-title" id="modalTitle">카테고리</h2>' +
      '<p class="modal-sub">보고 싶은 특가·품목을 골라 바로 모아 볼 수 있어요.</p>' +
      groupHtml('filter', '특가 · 배송', false) +
      groupHtml('category', '품목별', true);
  }

  function picksModalHtml() {
    var muse = state.config.museUrl;
    return '' +
      '<h2 class="modal-title" id="modalTitle">추천상품 모음집</h2>' +
      '<p class="modal-sub">식단선생이 직접 써 보고 고른 추천상품 모음집이에요.</p>' +
      '<div class="picks-preview">' +
        '<span class="pp-emoji" aria-hidden="true">🛍️</span>' +
        '<div>' +
          '<p class="pp-title">식단선생 추천상품 모음집</p>' +
          '<p class="pp-desc">주방·살림·식재료 추천템을 한곳에서 볼 수 있어요.</p>' +
        '</div>' +
      '</div>' +
      (muse
        ? '<a class="modal-btn" href="' + esc(muse) + '" target="_blank" rel="noopener noreferrer">식단선생 추천상품 모음집 열기</a>'
        : '<p class="modal-note">추천상품 모음집 링크가 연결되면 이 버튼으로 바로 이동할 수 있게 돼요. 지금은 위쪽의 <b>핫딜</b>을 먼저 만나 보세요.</p>');
  }

  function setActiveTab(tabName) {
    if (!els.tabbar) return;
    var tabs = els.tabbar.querySelectorAll('.tab');
    Array.prototype.forEach.call(tabs, function (tab) {
      var active = tab.getAttribute('data-tab') === tabName;
      tab.classList.toggle('is-active', active);
      if (active) tab.setAttribute('aria-current', 'page');
      else tab.removeAttribute('aria-current');
    });
  }

  /* ---------- data loading ---------- */

  function loadConfig() {
    return fetch(CONFIG_URL + '?ts=' + Date.now(), { cache: 'no-store' })
      .then(function (res) { return res.ok ? res.json() : null; })
      .then(function (data) {
        if (!data || typeof data !== 'object') return;
        state.config.telegramChannelUrl = validHttpUrl(data.telegramChannelUrl);
        state.config.youtubeUrl = validHttpUrl(data.youtubeUrl);
        state.config.museUrl = validHttpUrl(data.museUrl);
        state.config.influencerUrl = validHttpUrl(data.influencerUrl);
        state.config.appUrl = validHttpUrl(data.appUrl);
        syncYoutubeBtn();
        syncPicksTab();
        syncInfluencerTab();
      })
      .catch(function () { /* config.json is optional */ });
  }

  /* 제목 옆 유튜브 버튼: youtubeUrl 이 있으면 새 탭으로 바로 이동, 없으면 버튼 숨김 */
  function syncYoutubeBtn() {
    if (!els.youtubeBtn) return;
    var url = state.config.youtubeUrl;
    if (url) {
      els.youtubeBtn.setAttribute('href', url);
      els.youtubeBtn.setAttribute('target', '_blank');
      els.youtubeBtn.setAttribute('rel', 'noopener noreferrer');
      els.youtubeBtn.hidden = false;
    } else {
      els.youtubeBtn.hidden = true;
    }
  }

  /* 추천상품 탭: museUrl 이 있으면 실제 링크(a[href])로 바로 새 탭 이동, 없으면 '#' 유지 → 클릭 시 안내 모달 */
  function syncPicksTab() {
    if (!els.picksTab) return;
    var muse = state.config.museUrl;
    if (muse) {
      els.picksTab.setAttribute('href', muse);
      els.picksTab.setAttribute('target', '_blank');
      els.picksTab.setAttribute('rel', 'noopener noreferrer');
    } else {
      els.picksTab.setAttribute('href', '#');
    }
  }

  /* 인플루언서 탭: influencerUrl 이 있으면 실제 링크(a[href])로 바로 새 탭 이동, 없으면 비활성 처리 → 클릭 시 안내 모달 */
  function syncInfluencerTab() {
    if (!els.influencerTab) return;
    var url = state.config.influencerUrl;
    if (url) {
      els.influencerTab.setAttribute('href', url);
      els.influencerTab.setAttribute('target', '_blank');
      els.influencerTab.setAttribute('rel', 'noopener noreferrer');
      els.influencerTab.removeAttribute('aria-disabled');
      els.influencerTab.classList.remove('is-disabled');
    } else {
      els.influencerTab.setAttribute('href', '#');
      els.influencerTab.setAttribute('aria-disabled', 'true');
      els.influencerTab.classList.add('is-disabled');
    }
  }

  function influencerModalHtml() {
    return '' +
      '<h2 class="modal-title" id="modalTitle">✨ 인플루언서딜</h2>' +
      '<p class="modal-sub">식단선생 쿠팡 인플루언서 스토어 링크를 준비 중이에요.</p>' +
      '<p class="modal-note">링크가 연결되면 이 탭에서 바로 새 창으로 이동할 수 있어요. 지금은 홈에서 핫딜을 먼저 만나 보세요.</p>';
  }

  function extractRawDeals(data) {
    if (Array.isArray(data)) return data;
    if (data && Array.isArray(data.deals)) return data.deals;
    return [];
  }

  /* v34: G마켓 수동 엄선 특가 — 파일이 없거나 실패해도 쿠팡 핫딜은 그대로 보인다 */
  function fetchGmarketDeals() {
    return fetch(GMARKET_DEALS_URL + '?ts=' + Date.now(), { cache: 'no-store' })
      .then(function (res) { return res.ok ? res.json() : null; })
      .then(function (data) { return extractRawDeals(data); })
      .catch(function () { return []; });
  }

  /* v56: 🍊 제철음식 — 매월 교체되는 별도 파일. 파일이 없거나 실패해도 다른 딜은 그대로 보인다 */
  function fetchSeasonalDeals() {
    return fetch(SEASONAL_DEALS_URL + '?ts=' + Date.now(), { cache: 'no-store' })
      .then(function (res) { return res.ok ? res.json() : null; })
      .then(function (data) {
        if (!data || typeof data !== 'object') return { meta: null, deals: [] };
        return {
          meta: {
            month: data.month,
            seasonLabel: String(data.seasonLabel || '').trim(),
            title: String(data.title || '').trim(),
            subtitle: String(data.subtitle || '').trim(),
            badge: String(data.badge || '').trim(),
            updatedAt: String(data.updatedAt || '').trim()
          },
          deals: Array.isArray(data.deals) ? data.deals : []
        };
      })
      .catch(function () { return { meta: null, deals: [] }; });
  }

  /* v36: 토스쇼핑 쉐어링크 특가 + 지면 링크 — 파일이 없거나 실패해도 다른 딜은 그대로 보인다 */
  function fetchTossDeals() {
    return fetch(TOSS_DEALS_URL + '?ts=' + Date.now(), { cache: 'no-store' })
      .then(function (res) { return res.ok ? res.json() : null; })
      .then(function (data) {
        if (!data || typeof data !== 'object') return { landingLinks: [], deals: [] };
        var rawLinks = Array.isArray(data.landingLinks) ? data.landingLinks : [];
        var landingLinks = rawLinks.filter(function (l) {
          return l && typeof l === 'object' && String(l.title || '').trim() && validHttpUrl(l.url);
        }).map(function (l) {
          return {
            id: String(l.id || l.title || '').trim(),
            title: String(l.title || '').trim(),
            subtitle: String(l.subtitle || '').trim(),
            badge: String(l.badge || '').trim(),
            url: validHttpUrl(l.url)
          };
        });
        return { landingLinks: landingLinks, deals: extractRawDeals(data), bestDeals: Array.isArray(data.bestDeals) ? data.bestDeals : [] };
      })
      .catch(function () { return { landingLinks: [], deals: [] }; });
  }

  function loadDeals() {
    state.loaded = false;
    showSkeleton();
    els.errorState.hidden = true;
    els.sampleBanner.hidden = true;
    els.updatedAt.hidden = true;
    return Promise.all([
      loadConfig(),
      fetch(DEALS_URL + '?ts=' + Date.now(), { cache: 'no-store' }).then(function (res) {
        if (!res.ok) throw new Error('HTTP ' + res.status);
        return res.json();
      }),
      fetchGmarketDeals(),
      fetchTossDeals(),
      fetchSeasonalDeals()
    ])
      .then(function (results) {
        var data = results[1];
        var rawDeals = extractRawDeals(data);
        var rawGmarket = results[2] || [];
        var rawToss = results[3] || { landingLinks: [], deals: [] };
        var rawSeasonal = results[4] || { meta: null, deals: [] };

        var coupangDeals = rawDeals.map(function (d, i) { return normalizeDeal(d, i, 'coupang'); }).filter(Boolean);
        var gmarketDeals = rawGmarket.map(function (d, i) {
          return normalizeDeal(d, coupangDeals.length + i, 'gmarket');
        }).filter(function (d) { return Boolean(d) && d.mall === 'gmarket'; });
        var tossDeals = (rawToss.deals || []).map(function (d, i) {
          return normalizeDeal(d, coupangDeals.length + gmarketDeals.length + i, 'toss');
        }).filter(function (d) { return Boolean(d) && d.mall === 'toss'; });

        var tossBestDeals = (rawToss.bestDeals || []).map(function (d, i) {
          return normalizeDeal(d, coupangDeals.length + gmarketDeals.length + tossDeals.length + i, 'toss');
        }).filter(function (d) { return Boolean(d) && d.mall === 'toss'; });

        var seasonalBaseOrder = coupangDeals.length + gmarketDeals.length + tossDeals.length + tossBestDeals.length;
        /* v57: 제철음식은 G마켓·쿠팡·토스 3사 딜을 모두 담는다 (각 딜의 mall 필드로 몰 뱃지·필터 구분) */
        var seasonalDeals = (rawSeasonal.deals || []).map(function (d, i) {
          return normalizeDeal(d, seasonalBaseOrder + i, (d && d.mall) || 'gmarket');
        }).filter(Boolean);
        seasonalDeals.forEach(function (d) { d.seasonal = true; });

        state.allDeals = coupangDeals.concat(gmarketDeals).concat(tossDeals).concat(tossBestDeals);
        /* v56/v57: 제철음식 20개(3사)는 기존 3사 목록 뒤에 별도로 더한다 (기존 순서·중복 규칙 유지) */
        state.allDeals = state.allDeals.concat(seasonalDeals);
        state.tossLandingLinks = rawToss.landingLinks || [];
        state.tossBestDeals = tossBestDeals;
        state.seasonalMeta = rawSeasonal.meta || null;
        state.seasonalDeals = seasonalDeals;
        state.deals = filterActiveDeals(state.allDeals);
        state.mode = data && data.mode === 'live' ? 'live' : 'sample';
        state.updatedAt = data && (data.updated_at || data.updatedAt) ? (data.updated_at || data.updatedAt) : '';
        state.loaded = true;
        renderAll();
      })
      .catch(function (err) {
        console.error('[hotdeal] deals.json load failed:', err);
        els.sections.hidden = true;
        els.sections.innerHTML = '';
        els.searchResults.hidden = true;
        els.emptyState.hidden = true;
        els.heroSection.hidden = true;
        els.heroSection.innerHTML = '';
        els.updatedAt.hidden = true;
        if (els.listToolbar) els.listToolbar.hidden = true;
        els.errorState.hidden = false;
      });
  }

  function resetFilters(focus) {
    state.category = '전체';
    state.mallFilter = '';
    state.query = '';
    state.sort = 'latest';
    QUICK_FILTERS.forEach(function (f) { state.quick[f.id] = false; });
    els.searchInput.value = '';
    els.searchClear.hidden = true;
    renderQuickFilters();
    renderChips();
    renderSortBar();
    renderView();
    syncUrlParams();
    if (focus) els.searchInput.focus({ preventScroll: true });
  }

  /* ---------- events ---------- */

  els.notifyBtn.addEventListener('click', function () {
    openModal(notifyModalHtml());
  });

  /* 상단 뒤로가기(웹뷰 물리키 대응): history.back() 우선, 실패/히스토리 없으면 식단선생 페이지로 폴백 */
  if (els.backBtn) {
    els.backBtn.addEventListener('click', function () {
      var fallbackUrl = state.config.appUrl || 'https://foodlovermeet.github.io/index';
      var beforeHref = window.location.href;
      if (window.history.length > 1) {
        window.history.back();
        setTimeout(function () {
          if (window.location.href === beforeHref) {
            window.location.href = fallbackUrl;
          }
        }, 350);
      } else {
        window.location.href = fallbackUrl;
      }
    });
  }

  els.modalClose.addEventListener('click', closeModal);

  els.modalBackdrop.addEventListener('click', function (e) {
    if (e.target === els.modalBackdrop) closeModal();
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && modalOpen) closeModal();
  });

  els.modalBody.addEventListener('click', function (e) {
    /* v28: 카테고리 모달 항목 선택 → 해당 카테고리 필터 적용 → 모달 닫기 → 목록 맨 위로 */
    var pickBtn = e.target.closest('[data-cat-pick]');
    if (pickBtn) {
      var pickKey = pickBtn.getAttribute('data-cat-pick');
      var pickCat = findCategory(pickKey);
      if (pickCat) {
        state.category = pickCat.label;
        closeModal();
        renderChips();
        renderView();
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }
      return;
    }
    var installBtn = e.target.closest('#installBtn');
    if (installBtn && deferredInstallPrompt) {
      deferredInstallPrompt.prompt();
      deferredInstallPrompt.userChoice.then(function () {
        deferredInstallPrompt = null;
        closeModal();
      });
    }
  });

  if (els.tabbar) {
    els.tabbar.addEventListener('click', function (e) {
      var tab = e.target.closest('.tab');
      if (!tab) return;
      var name = tab.getAttribute('data-tab');
      if (name === 'home') {
        closeModal();
        resetFilters(false);
        setActiveTab('home');
        window.scrollTo({ top: 0, behavior: 'smooth' });
      } else if (name === 'category') {
        setActiveTab('category');
        openModal(sectionModalHtml());
      } else if (name === 'influencer') {
        /* influencerUrl 이 있으면 앵커 기본 동작으로 인플루언서 스토어를 새 탭에서 바로 연다 (모달 없음) */
        if (state.config.influencerUrl) {
          tab.setAttribute('href', state.config.influencerUrl);
          tab.setAttribute('target', '_blank');
          tab.setAttribute('rel', 'noopener noreferrer');
          return;
        }
        e.preventDefault();
        openModal(influencerModalHtml());
      } else if (name === 'picks') {
        /* museUrl 이 있으면 앵커 기본 동작으로 새 탭에서 모음집을 바로 연다 (모달 없음) */
        if (state.config.museUrl) {
          tab.setAttribute('href', state.config.museUrl);
          tab.setAttribute('target', '_blank');
          tab.setAttribute('rel', 'noopener noreferrer');
          return;
        }
        e.preventDefault();
        setActiveTab('picks');
        openModal(picksModalHtml());
      }
    });
  }

  /* v40: 상단 빠른 필터 칩(30일 최저가 · 무료배송 · 온라인 최저가 · 찜) 토글 + 한 번에 해제 */
  if (els.quickFilters) {
    els.quickFilters.addEventListener('click', function (e) {
      var clearBtn = e.target.closest('#quickClear');
      if (clearBtn) {
        clearQuickFilters();
        syncUrlParams();
        return;
      }
      var chip = e.target.closest('.quick-chip[data-quick]');
      if (!chip) return;
      var id = chip.getAttribute('data-quick');
      if (!Object.prototype.hasOwnProperty.call(state.quick, id)) return;
      state.quick[id] = !state.quick[id];
      renderQuickFilters();
      renderView();
      syncUrlParams();
    });
  }

  els.categoryChips.addEventListener('click', function (e) {
    var chip = e.target.closest('.chip');
    if (!chip) return;
    var cat = chip.getAttribute('data-cat');
    if (!cat || (cat === state.category && !state.mallFilter)) return;
    state.category = cat;
    state.mallFilter = '';
    renderChips();
    renderView();
    syncUrlParams();
  });

  /* v26: 정렬 칩(최신순 · 낮은가격순 · 할인율순) */
  if (els.sortBar) {
    els.sortBar.addEventListener('click', function (e) {
      var btn = e.target.closest('.sort-chip');
      if (!btn) return;
      var sort = btn.getAttribute('data-sort');
      if (!sort || sort === state.sort) return;
      state.sort = sort;
      renderSortBar();
      renderView();
    });
  }

  /* v26/v40: 찜하기 하트 · 공유 버튼 — 링크 이동을 막고 상태/공유 동작만 수행 */
  document.addEventListener('click', function (e) {
    var shareBtn = e.target && e.target.closest ? e.target.closest('.share-btn') : null;
    if (shareBtn) {
      e.preventDefault();
      e.stopPropagation();
      shareDeal(shareBtn.getAttribute('data-share-id'));
      return;
    }
    var btn = e.target && e.target.closest ? e.target.closest('.like-btn') : null;
    if (!btn) return;
    e.preventDefault();
    e.stopPropagation();
    toggleLike(btn.getAttribute('data-like-id'));
  });

  els.sections.addEventListener('click', function (e) {
    var btn = e.target.closest('.sec-toggle');
    if (!btn) return;
    toggleSection(btn.getAttribute('data-sec'), btn);
  });

  els.searchInput.addEventListener('input', function () {
    state.query = els.searchInput.value;
    els.searchClear.hidden = !state.query;
    renderChips();
    renderView();
    syncUrlParams();
  });

  els.searchClear.addEventListener('click', function () {
    state.query = '';
    els.searchInput.value = '';
    els.searchClear.hidden = true;
    renderChips();
    renderView();
    syncUrlParams();
    els.searchInput.focus({ preventScroll: true });
  });

  els.resetSearchBtn.addEventListener('click', function () {
    resetFilters(true);
  });

  els.retryBtn.addEventListener('click', loadDeals);

  /* v43: 인기 검색어 칩 — 탭하면 검색창에 입력 + 즉시 필터, 같은 칩을 다시 누르면 해제 */
  if (els.popularSearches) {
    els.popularSearches.addEventListener('click', function (e) {
      var chip = e.target && e.target.closest ? e.target.closest('.pop-chip[data-pop-kw]') : null;
      if (!chip) return;
      applyPopularKeyword(chip.getAttribute('data-pop-kw'));
    });
  }

  /* v43: 최근 본 상품 — 상품 링크(.deal-link · .hero-row · .recent-item) 클릭 시 id 저장 */
  document.addEventListener('click', function (e) {
    var target = e.target;
    var link = target && target.closest ? target.closest('a.deal-link, a.hero-row, a.recent-item, a.pop-card') : null;
    if (!link) return;
    var id = link.getAttribute('data-deal-id');
    if (id) rememberRecentDeal(id);
  });

  if (els.recentBar) {
    els.recentBar.addEventListener('click', function (e) {
      var clearBtn = e.target && e.target.closest ? e.target.closest('#recentClear') : null;
      if (!clearBtn) return;
      e.preventDefault();
      clearRecentDeals();
      showToast('최근 본 상품을 지웠어요');
    });
  }

  /* v43: ↑ 맨 위로 — 400px 이상 스크롤 시 표시, 탭하면 부드럽게 맨 위로 */
  window.addEventListener('scroll', updateBackToTop, { passive: true });
  if (els.backToTop) {
    els.backToTop.addEventListener('click', function () {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
  }

  /* v43: PWA 설치 배너 — Android Chrome 은 바로 설치 프롬프트, iOS 등은 공유 → 홈 화면 추가 안내 */
  if (els.installBannerBtn) els.installBannerBtn.addEventListener('click', promptInstall);
  if (els.installBannerClose) {
    els.installBannerClose.addEventListener('click', function () { dismissInstallBanner(); });
  }

  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    deferredInstallPrompt = e;
    var modalInstallBtn = document.getElementById('installBtn');
    if (modalInstallBtn) modalInstallBtn.hidden = false;
    renderInstallBanner();
  });
  window.addEventListener('appinstalled', function () {
    deferredInstallPrompt = null;
    renderInstallBanner();
  });

  /* ---------- service worker (PWA) ---------- */
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('sw.js').catch(function () { /* PWA is optional */ });
    });
  }

  /* ---------- v34: 마감 지난 G마켓 딜 자동 숨김 (30초마다 검사) ---------- */
  function pruneExpiredDeals() {
    if (!state.loaded || !state.allDeals.length) return;
    var active = filterActiveDeals(state.allDeals);
    if (active.length === state.deals.length) return;
    state.deals = active;
    renderAll();
    if (modalOpen && els.modalRoot.classList.contains('is-cat-modal')) {
      els.modalBody.innerHTML = sectionModalHtml();
    }
  }
  setInterval(pruneExpiredDeals, 30000);
  /* v41: KST 자정 마감 카운트다운 1초마다 갱신 */
  setInterval(function () { updateMidnightCountdowns(); }, 1000);

  /* ---------- start ---------- */
  state.likes = loadLikes();
  state.recent = loadRecentDeals();
  /* v41: ?q= · ?mall= · ?filter= · ?src=(utm_source) 즉시 적용 */
  applyQueryParams();
  renderInstallBanner();
  updateBackToTop();

  /* 개발·검수용 노출 (브라우저 전역 — 읽기 전용 헬퍼) */
  if (typeof window !== 'undefined') {
    window.__hotdeal = {
      version: 'v57',
      computeUnitPrice: computeUnitPrice,
      computeUnitPriceLabel: computeUnitPriceLabel,
      formatClockKst: formatClockKst,
      formatRemaining: formatRemaining,
      kstMidnightRemainingMs: kstMidnightRemainingMs,
      formatMidnightCountdown: formatMidnightCountdown,
      isKstMidnightTimestamp: isKstMidnightTimestamp,
      parseQueryString: parseQueryString,
      filterPopularKeywords: filterPopularKeywords,
      popularPickScore: popularPickScore,
      pickPopularPicks: pickPopularPicks,
      loadRecentDeals: loadRecentDeals,
      rememberRecentDeal: rememberRecentDeal,
      clearRecentDeals: clearRecentDeals,
      isStandaloneMode: isStandaloneMode,
      isInstallBannerDismissed: isInstallBannerDismissed,
      shouldShowInstallBanner: shouldShowInstallBanner,
      getRecentState: function () { return (state.recent || []).slice(); },
      getQueryState: function () {
        return {
          query: state.query,
          category: state.category,
          mallFilter: state.mallFilter,
          quick: {
            lowest: state.quick.lowest,
            free: state.quick.free,
            online: state.quick.online,
            fav: state.quick.fav
          },
          src: state.src
        };
      },
      isPriceHidden: isPriceHidden,
      normalizeDeal: normalizeDeal
    };
  }

  loadDeals();
})();
