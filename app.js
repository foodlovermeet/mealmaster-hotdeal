/* ==========================================================================
   식단선생 핫딜 — app.js
   data/deals.json 을 읽어 히어로(오늘의 초특가)·카테고리 칩·검색·
   섹션별 가로 스크롤(펼쳐보기)·모달을 그린다.
   ========================================================================== */
(function () {
  'use strict';

  var DEALS_URL = 'data/deals.json';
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

  function isFoodKeywordDeal(deal) {
    if (deal.category === '주방가전' || deal.category === '생활가전') return false;
    if (deal.category !== '식품' && deal.category !== '로켓프레시' && KITCHEN_GEAR_RE.test(deal.title || '')) return false;
    return true;
  }

  function matchesFoodKeyword(deal, re, skipRamen) {
    if (!isFoodKeywordDeal(deal)) return false;
    var title = deal.title || '';
    if (skipRamen && RAMEN_TITLE_RE.test(title)) return false;
    return re.test(title);
  }

  var CATEGORIES = [
    { id: 'all', label: '전체', match: function () { return true; } },
    { id: 'goldbox', label: '오늘의 특가', match: function (d) { return isGoldbox(d); } },
    { id: 'rocket', label: '로켓배송', match: function (d) { return d.rocket === true; } },
    { id: 'search', label: '인기 핫딜', match: function (d) { return d.source === 'search'; } },
    { id: 'meat', label: '육류·닭', match: function (d) { return matchesFoodKeyword(d, MEAT_RE, true); } },
    { id: 'seafood', label: '수산물', match: function (d) { return matchesFoodKeyword(d, SEAFOOD_RE, true); } },
    { id: 'meal', label: '밀키트·간편식', match: function (d) { return matchesFoodKeyword(d, MEAL_RE, true); } },
    { id: 'snack', label: '라면·간식', match: function (d) { return matchesFoodKeyword(d, SNACK_RE, false); } },
    { id: 'drink', label: '생수·음료', match: function (d) { return matchesFoodKeyword(d, DRINK_RE, true); } },
    { id: 'kitchen', label: '주방가전', match: function (d) { return d.category === '주방가전'; } },
    { id: 'appliance', label: '생활가전', match: function (d) { return d.category === '생활가전'; } },
    { id: 'fresh', label: '로켓프레시', match: function (d) { return d.fresh === true || d.category === '로켓프레시' || /\[로켓프레시\]/.test(d.title || ''); } },
    { id: 'etc', label: '생활잡화', match: function (d) { return d.category === '기타'; } }
  ];

  var CATEGORY_EMOJI = {
    '전체': '🔥',
    '식품': '🍎',
    '주방가전': '🍳',
    '생활가전': '🧹',
    '로켓프레시': '🥬',
    '기타': '🧺'
  };
  var SECTION_EMOJI = {
    today: '⚡',
    meatbox: '🥩',
    snackbox: '🍜',
    kitchenbox: '🍳',
    living: '🧺'
  };

  /* 골드박스(오늘의 특가) 판별 — '오늘의 특가' 칩·섹션 공용 기준 */
  function isGoldbox(deal) {
    return deal.source === 'goldbox' || deal.badge === '골드박스';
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
    categoryChips: document.getElementById('categoryChips'),
    sections: document.getElementById('sections'),
    searchResults: document.getElementById('searchResults'),
    resultsTitle: document.getElementById('resultsTitle'),
    resultsCount: document.getElementById('resultsCount'),
    resultsGrid: document.getElementById('resultsGrid'),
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
    mode: 'sample',
    updatedAt: '',
    category: '전체',
    query: '',
    expanded: {},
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

  function normalizeDeal(raw, index) {
    if (!raw || typeof raw !== 'object') return null;
    var title = String(raw.title || raw.productName || '').trim();
    if (!title) return null;

    var price = Math.round(toNumber(raw.price != null ? raw.price : raw.productPrice));
    if (price <= 0) return null;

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
    var isLowest30d = Boolean(raw.isLowest30d != null ? raw.isLowest30d : raw.is_lowest_30d);

    var categories = ['식품', '주방가전', '생활가전', '로켓프레시', '기타'];
    var category = categories.indexOf(raw.category) !== -1 ? raw.category : '기타';

    return {
      id: String(raw.id != null ? raw.id : (raw.product_id != null ? raw.product_id : 'deal-' + index)),
      title: title,
      image: typeof raw.image === 'string' ? raw.image.trim() : '',
      price: price,
      original: original,
      discount: discount,
      prevPrice: prevPrice,
      priceDropPct: priceDropPct,
      isLowest30d: isLowest30d,
      category: category,
      rocket: Boolean(raw.rocket != null ? raw.rocket : raw.isRocket),
      rocketFresh: Boolean(raw.rocket_fresh != null ? raw.rocket_fresh : raw.rocketFresh),
      fresh: Boolean(raw.fresh != null ? raw.fresh : (raw.rocket_fresh != null ? raw.rocket_fresh : raw.rocketFresh)),
      badge: typeof raw.badge === 'string' ? raw.badge.trim() : '',
      isNew: Boolean(raw.is_new != null ? raw.is_new : raw.isNew),
      source: typeof raw.source === 'string' ? raw.source.trim() : '',
      influencer: Boolean(raw.is_influencer != null ? raw.is_influencer : raw.isInfluencer) || raw.source === 'influencer',
      url: typeof raw.url === 'string' ? raw.url.trim() : '#',
      order: index
    };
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

  function isFiltering() {
    return state.query.trim().length > 0 || state.category !== '전체';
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

  function cardHtml(deal) {
    var badges = [];
    if (deal.isLowest30d) badges.push(lowestBadgeHtml());
    if (deal.rocket) badges.push('<span class="badge badge-rocket">로켓배송</span>');
    if (deal.rocketFresh) badges.push('<span class="badge badge-fresh">프레시</span>');
    if (deal.badge === '마감임박') badges.push('<span class="badge badge-urgent">마감임박</span>');
    if (deal.isNew) badges.push('<span class="badge badge-new">NEW</span>');

    var pd = dealPriceDisplay(deal);
    var pctText = pctBadgeText(pd);

    return '<article class="deal-card">' +
      '<a class="deal-link" href="' + esc(safeUrl(deal.url)) + '" target="_blank" rel="noopener noreferrer sponsored" aria-label="' + esc(deal.title) + ' · ' + esc(formatPrice(deal.price)) + ' 쿠팡에서 보기">' +
        '<div class="deal-media">' +
          mediaHtml(deal, false) +
          '<span class="badge-mall">쿠팡</span>' +
          (badges.length ? '<div class="badge-stack">' + badges.join('') + '</div>' : '') +
        '</div>' +
        '<div class="deal-body">' +
          '<h3 class="deal-title">' + esc(deal.title) + '</h3>' +
          '<div class="deal-price-row">' +
            (pctText ? '<span class="deal-discount' + (pd.drop ? ' is-drop' : '') + '">' + pctText + '</span>' : '') +
            '<span class="deal-price">' + esc(formatPrice(deal.price)) + '</span>' +
            (pd.ref > 0 ? '<span class="deal-original' + (pd.drop ? ' is-prev' : '') + '">' + esc(formatPrice(pd.ref)) + '</span>' : '') +
          '</div>' +
          '<span class="deal-cta">보러가기 <span aria-hidden="true">›</span></span>' +
        '</div>' +
      '</a>' +
    '</article>';
  }

  /* ---------- rendering: chips ---------- */

  function renderChips() {
    var q = state.query.trim();
    els.categoryChips.innerHTML = CATEGORIES.filter(function (cat) {
      if (cat.id === 'all' || cat.label === state.category) return true;
      return state.deals.some(function (d) {
        return cat.match(d) && matchesQuery(d, q);
      });
    }).map(function (cat) {
      var count = state.deals.filter(function (d) {
        return cat.match(d) && matchesQuery(d, q);
      }).length;
      var active = state.category === cat.label;
      return '<button class="chip' + (active ? ' is-active' : '') + '" type="button" role="tab" aria-selected="' + (active ? 'true' : 'false') + '" data-cat="' + esc(cat.label) + '">' +
        esc(cat.label) + '<span class="chip-count">' + count + '</span></button>';
    }).join('');
  }

  /* ---------- rendering: sections ---------- */

  /* 섹션별 딜을 위에서부터 순서대로 배정하며 seen 에 넣어 상품 중복 0건을 만든다 */
  var computedSections = [];

  function computeSections() {
    var seen = {};
    computedSections = SECTIONS.map(function (sec) {
      var picked = [];
      state.deals.forEach(function (d) {
        if (seen[d.id]) return;
        if (sec.limit && picked.length >= sec.limit) return;
        if (!sec.match(d)) return;
        picked.push(d);
        seen[d.id] = true;
      });
      return { sec: sec, deals: picked.sort(byOrder) };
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
      html += '<section class="section" data-sec="' + sec.key + '">' +
        '<div class="sec-head">' +
          '<h2 class="sec-title">' + esc(sec.title) + '<span class="sec-count">' + deals.length + '</span></h2>' +
          toggle +
        '</div>' +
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
    return (b.discount - a.discount) ||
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
        return !pickedIds[d.id] && d.price >= tier.min && d.price < tier.max;
      });
      var pick = pickHeroDeal(candidates);
      if (!pick) return;
      pickedIds[pick.id] = true;
      rows.push({ deal: pick, tier: tier });
    });
    if (rows.length < 2) {
      var rest = state.deals.filter(function (d) { return !pickedIds[d.id]; });
      var extra = pickHeroDeal(rest);
      if (extra) rows.push({ deal: extra, tier: heroTierFor(extra) });
    }
    return rows;
  }

  function heroRowHtml(row) {
    var deal = row.deal;
    var pd = dealPriceDisplay(deal);
    var pctText = pctBadgeText(pd);
    var discounted = pd.pct > 0;
    return '<a class="hero-row ' + row.tier.key + '" href="' + esc(safeUrl(deal.url)) + '" target="_blank" rel="noopener noreferrer sponsored" aria-label="' + esc(row.tier.label) + ' · ' + esc(deal.title) + ' · ' + esc(formatPrice(deal.price)) + ' 쿠팡에서 보기">' +
        '<span class="hero-tier" aria-hidden="true">' + esc(row.tier.icon) + '</span>' +
        '<span class="hero-row-info">' +
          '<span class="hero-row-title">' +
            (deal.isLowest30d ? '<span class="hero-lowest">📉 30일 최저가</span>' : '') +
            esc(deal.title) +
          '</span>' +
          '<span class="hero-price-row">' +
            '<span class="hero-price-box' + (discounted ? '' : ' no-discount') + '">' +
              (discounted ? '<span class="hero-discount' + (pd.drop ? ' is-drop' : '') + '">' + pctText + '</span>' : '') +
              '<span class="hero-price">' + esc(formatPrice(deal.price)) + '</span>' +
            '</span>' +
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
    els.heroSection.innerHTML = '<div class="hero-board">' + rows.map(heroRowHtml).join('') + '</div>';
  }

  /* ---------- rendering: view switch (sections ↔ filtered grid) ---------- */

  function renderView() {
    if (!state.loaded) return;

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

    if (!isFiltering()) {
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
    var results = state.deals.filter(function (d) {
      return matchesCategory(d, state.category) && matchesQuery(d, q);
    }).sort(byOrder);

    if (!results.length) {
      els.searchResults.hidden = true;
      els.emptyState.hidden = false;
      els.resetSearchBtn.hidden = false;
      if (q) {
        els.emptyTitle.textContent = '‘' + q + '’에 맞는 핫딜이 없어요';
        els.emptyDesc.textContent = '상품명이나 번호를 다시 확인해 보세요.';
      } else {
        els.emptyTitle.textContent = categoryHeading(state.category) + '이 없어요';
        els.emptyDesc.textContent = '다른 카테고리를 골라 보세요.';
      }
      return;
    }

    els.emptyState.hidden = true;
    els.searchResults.hidden = false;
    els.resultsTitle.textContent = q
      ? (state.category === '전체' ? '‘' + q + '’ 검색 결과' : state.category + ' · ‘' + q + '’ 검색 결과')
      : categoryHeading(state.category);
    els.resultsCount.textContent = results.length + '개';
    els.resultsGrid.innerHTML = results.map(cardHtml).join('');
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

  function renderAll() {
    renderSampleBanner();
    renderChips();
    renderHero();
    renderSections();
    renderUpdatedAt();
    renderView();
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
    els.modalBackdrop.hidden = false;
    document.body.classList.add('modal-open');
    modalOpen = true;
    els.modalRoot.focus({ preventScroll: true });
  }

  function closeModal() {
    if (!modalOpen) return;
    els.modalBackdrop.hidden = true;
    els.modalBody.innerHTML = '';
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

  function sectionModalHtml() {
    var rows = SECTIONS.map(function (sec) {
      var count = sectionDeals(sec.key).length;
      if (!count) return '';
      var expanded = Boolean(state.expanded[sec.key]);
      return '<button class="cat-item' + (expanded ? ' is-active' : '') + '" type="button" data-sec-jump="' + sec.key + '">' +
        '<span><span class="cat-emoji" aria-hidden="true">' + (SECTION_EMOJI[sec.key] || '🏷️') + '</span>' + esc(sec.title) + '</span>' +
        '<span class="cat-meta">' + count + '개' + (expanded ? ' <span class="cat-check" aria-hidden="true">✓</span>' : '') + '</span>' +
      '</button>';
    }).join('');
    return '' +
      '<h2 class="modal-title" id="modalTitle">카테고리</h2>' +
      '<p class="modal-sub">보고 싶은 섹션으로 바로 이동해서 펼쳐 볼 수 있어요.</p>' +
      '<div class="cat-list">' + rows + '</div>';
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
      })
    ])
      .then(function (results) {
        var data = results[1];
        var rawDeals = [];
        if (Array.isArray(data)) rawDeals = data;
        else if (data && Array.isArray(data.deals)) rawDeals = data.deals;

        state.deals = rawDeals.map(normalizeDeal).filter(Boolean);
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
        els.errorState.hidden = false;
      });
  }

  function resetFilters(focus) {
    state.category = '전체';
    state.query = '';
    els.searchInput.value = '';
    els.searchClear.hidden = true;
    renderChips();
    renderView();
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
    var jumpBtn = e.target.closest('[data-sec-jump]');
    if (jumpBtn) {
      var key = jumpBtn.getAttribute('data-sec-jump');
      if (isFiltering()) resetFilters(false);
      state.expanded[key] = true;
      renderSections();
      closeModal();
      var secEl = els.sections.querySelector('.section[data-sec="' + key + '"]');
      if (secEl && secEl.scrollIntoView) {
        secEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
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

  els.categoryChips.addEventListener('click', function (e) {
    var chip = e.target.closest('.chip');
    if (!chip) return;
    var cat = chip.getAttribute('data-cat');
    if (!cat || cat === state.category) return;
    state.category = cat;
    renderChips();
    renderView();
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
  });

  els.searchClear.addEventListener('click', function () {
    state.query = '';
    els.searchInput.value = '';
    els.searchClear.hidden = true;
    renderChips();
    renderView();
    els.searchInput.focus({ preventScroll: true });
  });

  els.resetSearchBtn.addEventListener('click', function () {
    resetFilters(true);
  });

  els.retryBtn.addEventListener('click', loadDeals);

  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    deferredInstallPrompt = e;
  });
  window.addEventListener('appinstalled', function () {
    deferredInstallPrompt = null;
  });

  /* ---------- service worker (PWA) ---------- */
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('sw.js').catch(function () { /* PWA is optional */ });
    });
  }

  /* ---------- start ---------- */
  loadDeals();
})();
