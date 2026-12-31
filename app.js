/* ==========================================================================
   식단선생 핫딜 — app.js
   data/deals.json 을 읽어 히어로(오늘의 초특가)·카테고리 칩·검색·
   섹션별 가로 스크롤(펼쳐보기)·모달을 그린다.
   ========================================================================== */
(function () {
  'use strict';

  var DEALS_URL = 'data/deals.json';
  var CONFIG_URL = 'data/config.json';

  var CATEGORIES = ['전체', '식품', '주방가전', '생활가전', '로켓프레시', '기타'];
  var CATEGORY_EMOJI = {
    '전체': '🔥',
    '식품': '🍎',
    '주방가전': '🍳',
    '생활가전': '🧹',
    '로켓프레시': '🥬',
    '기타': '🧺'
  };
  var SECTION_EMOJI = {
    influencer: '✨',
    latest: '🔥',
    food: '🍎',
    appliance: '🍳',
    more: '🧺'
  };

  /* 섹션 정의 — match: 해당 섹션에 들어갈 딜 */
  var SECTIONS = [
    {
      key: 'influencer',
      title: '인플루언서 딜',
      match: function (d) { return d.influencer; }
    },
    {
      key: 'latest',
      title: '최신 딜',
      match: function () { return true; }
    },
    {
      key: 'food',
      title: '식품 딜',
      match: function (d) { return d.category === '식품' || d.category === '로켓프레시'; }
    },
    {
      key: 'appliance',
      title: '주방·생활가전',
      match: function (d) { return d.category === '주방가전' || d.category === '생활가전'; }
    },
    {
      key: 'more',
      title: '더 많은 딜',
      match: function (d) { return d.category === '기타'; }
    }
  ];

  var els = {
    sampleBanner: document.getElementById('sampleBanner'),
    heroSection: document.getElementById('heroSection'),
    influencerBanner: document.getElementById('influencerBanner'),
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
      kakaoOpenChatUrl: '',
      telegramChannelUrl: '',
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

    var categories = ['식품', '주방가전', '생활가전', '로켓프레시', '기타'];
    var category = categories.indexOf(raw.category) !== -1 ? raw.category : '기타';

    return {
      id: String(raw.id != null ? raw.id : (raw.product_id != null ? raw.product_id : 'deal-' + index)),
      title: title,
      image: typeof raw.image === 'string' ? raw.image.trim() : '',
      price: price,
      original: original,
      discount: discount,
      category: category,
      rocket: Boolean(raw.rocket != null ? raw.rocket : raw.isRocket),
      rocketFresh: Boolean(raw.rocket_fresh != null ? raw.rocket_fresh : raw.rocketFresh),
      badge: typeof raw.badge === 'string' ? raw.badge.trim() : '',
      isNew: Boolean(raw.is_new != null ? raw.is_new : raw.isNew),
      source: typeof raw.source === 'string' ? raw.source.trim() : '',
      influencer: Boolean(raw.is_influencer != null ? raw.is_influencer : raw.isInfluencer) || raw.source === 'influencer',
      url: typeof raw.url === 'string' ? raw.url.trim() : '#',
      order: index
    };
  }

  function matchesCategory(deal, category) {
    if (category === '전체') return true;
    if (category === '로켓프레시') return deal.rocketFresh || deal.category === '로켓프레시';
    if (category === '식품') return deal.category === '식품' || deal.category === '로켓프레시';
    return deal.category === category;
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

  function cardHtml(deal) {
    var badges = [];
    if (deal.rocket) badges.push('<span class="badge badge-rocket">로켓배송</span>');
    if (deal.rocketFresh) badges.push('<span class="badge badge-fresh">프레시</span>');
    if (deal.badge === '마감임박') badges.push('<span class="badge badge-urgent">마감임박</span>');
    if (deal.isNew) badges.push('<span class="badge badge-new">NEW</span>');

    var discounted = deal.original > deal.price && deal.discount > 0;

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
            (discounted ? '<span class="deal-discount">' + deal.discount + '%</span>' : '') +
            '<span class="deal-price">' + esc(formatPrice(deal.price)) + '</span>' +
            (discounted ? '<span class="deal-original">' + esc(formatPrice(deal.original)) + '</span>' : '') +
          '</div>' +
          '<span class="deal-cta">보러가기 <span aria-hidden="true">›</span></span>' +
        '</div>' +
      '</a>' +
    '</article>';
  }

  /* ---------- rendering: chips ---------- */

  function renderChips() {
    var q = state.query.trim();
    els.categoryChips.innerHTML = CATEGORIES.map(function (cat) {
      var count = state.deals.filter(function (d) {
        return matchesCategory(d, cat) && matchesQuery(d, q);
      }).length;
      var active = state.category === cat;
      return '<button class="chip' + (active ? ' is-active' : '') + '" type="button" role="tab" aria-selected="' + (active ? 'true' : 'false') + '" data-cat="' + esc(cat) + '">' +
        esc(cat) + '<span class="chip-count">' + count + '</span></button>';
    }).join('');
  }

  /* ---------- rendering: sections ---------- */

  function sectionDeals(sec) {
    return state.deals.filter(sec.match).sort(byOrder);
  }

  function sectionBodyHtml(deals, expanded) {
    var cards = deals.map(cardHtml).join('');
    return expanded
      ? '<div class="deal-grid">' + cards + '</div>'
      : '<div class="deal-row">' + cards + '</div>';
  }

  function renderSections() {
    var html = '';
    SECTIONS.forEach(function (sec) {
      var deals = sectionDeals(sec);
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
    var expanded = !state.expanded[key];
    state.expanded[key] = expanded;
    var deals = sectionDeals(sec);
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

  /* ---------- rendering: hero (오늘의 초특가) ---------- */

  /* 히어로(오늘의 초특가)는 5만 원 이상 상품에서만 선정한다.
     1순위: 5만 원 이상 + 할인율 있는 딜 중 최고 할인율(동률 시 가격 높은 순 → 앞 순서)
     2순위: 5만 원 이상 골드박스 딜 → 없으면 첫 번째 5만 원 이상 딜
     fallback: 5만 원 이상 딜이 하나도 없을 때만 전체 딜 대상으로 기존 방식 */
  var HERO_MIN_PRICE = 50000;

  function bestDiscounted(deals) {
    if (!deals.length) return null;
    var sorted = deals.slice().sort(function (a, b) {
      return (b.discount - a.discount) || (b.price - a.price) || byOrder(a, b);
    });
    return sorted[0];
  }

  function pickHero() {
    if (!state.deals.length) return null;

    var premium = state.deals.filter(function (d) { return d.price >= HERO_MIN_PRICE; });
    if (premium.length) {
      var premiumDiscounted = premium.filter(function (d) { return d.original > d.price && d.discount > 0; });
      var bestPremium = bestDiscounted(premiumDiscounted);
      if (bestPremium) return bestPremium;

      var goldbox = premium.filter(function (d) { return d.badge === '골드박스'; });
      if (goldbox.length) return goldbox.slice().sort(byOrder)[0];
      return premium.slice().sort(byOrder)[0];
    }

    /* 5만 원 이상 딜이 하나도 없을 때만 기존 방식으로 대체 */
    var discounted = state.deals.filter(function (d) { return d.original > d.price && d.discount > 0; });
    var best = bestDiscounted(discounted);
    if (best) return best;
    return state.deals.slice().sort(byOrder)[0];
  }

  function renderHero() {
    var top = pickHero();
    if (!top) {
      els.heroSection.hidden = true;
      els.heroSection.innerHTML = '';
      return;
    }
    var discounted = top.original > top.price && top.discount > 0;
    /* 원가·할인율이 실제로 있는 딜만 할인 표시, 없으면 '골드박스 특가' 라벨 */
    var pickLabel = '골드박스 특가';

    els.heroSection.hidden = false;
    els.heroSection.innerHTML =
      '<a class="hero-card" href="' + esc(safeUrl(top.url)) + '" target="_blank" rel="noopener noreferrer sponsored" aria-label="오늘의 초특가 · ' + esc(top.title) + ' · ' + esc(formatPrice(top.price)) + ' 쿠팡에서 보기">' +
        '<span class="hero-watermark" aria-hidden="true"><img src="assets/mealmaster-avatar.jpg" alt="" loading="eager" decoding="async"></span>' +
        '<div class="hero-info">' +
          '<div class="hero-badges">' +
            '<span class="hero-kicker">🔥 오늘의 초특가</span>' +
            '<span class="hero-brand-badge"><img class="hero-brand-avatar" src="assets/mealmaster-avatar.jpg" alt="" width="24" height="24" loading="eager" decoding="async"><span>식단선생 PICK</span></span>' +
          '</div>' +
          '<p class="hero-title">' + esc(top.title) + '</p>' +
          '<div class="hero-price-row">' +
            '<span class="hero-price-box">' +
              (discounted
                ? '<span class="hero-discount">' + top.discount + '%</span>'
                : '<span class="hero-pick">' + pickLabel + '</span>') +
              '<span class="hero-price">' + esc(formatPrice(top.price)) + '</span>' +
            '</span>' +
            (discounted ? '<span class="hero-original">' + esc(formatPrice(top.original)) + '</span>' : '') +
          '</div>' +
          '<span class="hero-cta">보러가기 <span aria-hidden="true">→</span></span>' +
        '</div>' +
        '<div class="hero-media">' + mediaHtml(top, true) + '</div>' +
      '</a>';
  }

  /* ---------- rendering: influencer store banner ---------- */

  function renderInfluencerBanner() {
    var url = state.config.influencerUrl;
    if (!url) {
      els.influencerBanner.hidden = true;
      els.influencerBanner.innerHTML = '';
      return;
    }
    els.influencerBanner.innerHTML =
      '<a class="infl-card" href="' + esc(url) + '" target="_blank" rel="noopener noreferrer" aria-label="식단선생 쿠팡 인플루언서 스토어 (allmasterkor) 바로가기">' +
        '<span class="infl-ico" aria-hidden="true">✨</span>' +
        '<span class="infl-text">' +
          '<span class="infl-title">식단선생 쿠팡 인플루언서 스토어 <span class="infl-handle">(allmasterkor)</span></span>' +
          '<span class="infl-sub">식단선생이 고른 상품을 한곳에서</span>' +
        '</span>' +
        '<span class="infl-cta">바로가기 <span aria-hidden="true">→</span></span>' +
      '</a>';
    els.influencerBanner.hidden = false;
  }

  /* ---------- rendering: view switch (sections ↔ filtered grid) ---------- */

  function renderView() {
    if (!state.loaded) return;

    if (!state.deals.length) {
      els.searchResults.hidden = true;
      els.sections.hidden = true;
      els.heroSection.hidden = true;
      els.influencerBanner.hidden = true;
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
      els.influencerBanner.hidden = !state.config.influencerUrl;
      els.emptyState.hidden = true;
      els.resetSearchBtn.hidden = false;
      return;
    }

    els.sections.hidden = true;
    els.heroSection.hidden = true;
    els.influencerBanner.hidden = true;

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
        els.emptyTitle.textContent = state.category + ' 핫딜이 없어요';
        els.emptyDesc.textContent = '다른 카테고리를 골라 보세요.';
      }
      return;
    }

    els.emptyState.hidden = true;
    els.searchResults.hidden = false;
    els.resultsTitle.textContent = q
      ? (state.category === '전체' ? '‘' + q + '’ 검색 결과' : state.category + ' · ‘' + q + '’ 검색 결과')
      : state.category + ' 핫딜';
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
    renderInfluencerBanner();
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
    els.influencerBanner.hidden = true;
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

  function channelButtonHtml(kind, url) {
    var isKakao = kind === 'kakao';
    var icon = isKakao ? '💬' : '✈️';
    var label = isKakao ? '카카오톡 오픈채팅' : '텔레그램 채널';
    var action = isKakao ? '카카오톡 오픈채팅 열기' : '텔레그램 채널 열기';
    if (url) {
      return '<a class="channel-btn ' + kind + '" href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">' +
        '<span class="channel-icon" aria-hidden="true">' + icon + '</span>' +
        '<span class="channel-label">' + action + '</span>' +
        '<span class="channel-arrow" aria-hidden="true">→</span>' +
      '</a>';
    }
    return '<button class="channel-btn ' + kind + ' is-soon" type="button" disabled aria-disabled="true">' +
      '<span class="channel-icon" aria-hidden="true">' + icon + '</span>' +
      '<span class="channel-label">' + label + '</span>' +
      '<span class="soon-badge">채널 오픈 준비 중</span>' +
    '</button>';
  }

  function notifyModalHtml() {
    var canInstall = Boolean(deferredInstallPrompt);
    var kakao = state.config.kakaoOpenChatUrl;
    var telegram = state.config.telegramChannelUrl;
    var note = (kakao || telegram)
      ? '채널을 누르면 새 핫딜 알림을 바로 받아 볼 수 있어요. 아직 <b>채널 오픈 준비 중</b>인 곳은 오픈되는 대로 열려요.'
      : '알림 채널(카카오톡 오픈채팅·텔레그램)은 <b>오픈 준비 중</b>이에요. 그동안은 홈 화면에 추가해 두시면 업데이트된 핫딜을 바로 확인할 수 있어요.';
    return '' +
      '<h2 class="modal-title" id="modalTitle">🔔 알림받기</h2>' +
      '<p class="modal-sub">새 핫딜이 올라오면 가장 빠르게 받아 볼 수 있어요.</p>' +
      '<div class="channel-list">' +
        channelButtonHtml('kakao', kakao) +
        channelButtonHtml('telegram', telegram) +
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
      var count = sectionDeals(sec).length;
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
        state.config.kakaoOpenChatUrl = validHttpUrl(data.kakaoOpenChatUrl);
        state.config.telegramChannelUrl = validHttpUrl(data.telegramChannelUrl);
        state.config.museUrl = validHttpUrl(data.museUrl);
        state.config.influencerUrl = validHttpUrl(data.influencerUrl);
        state.config.appUrl = validHttpUrl(data.appUrl);
        syncPicksTab();
        syncInfluencerTab();
      })
      .catch(function () { /* config.json is optional */ });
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
      '<h2 class="modal-title" id="modalTitle">✨ 인플루언서</h2>' +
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
        els.influencerBanner.hidden = true;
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
