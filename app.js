/* ==========================================================================
   식단선생 핫딜 — app.js
   data/deals.json 을 읽어 하이라이트·검색·섹션 가로 리스트(펼쳐보기)·모달을 그린다.
   ========================================================================== */
(function () {
  'use strict';

  var DEALS_URL = 'data/deals.json';
  var CONFIG_URL = 'data/config.json';

  var CATEGORY_EMOJI = {
    '식품': '🍎',
    '주방가전': '🍳',
    '생활가전': '🧹',
    '로켓프레시': '🥬',
    '기타': '🧺'
  };

  /* 섹션 정의 — match: 해당 섹션에 들어갈 딜, hideIfEmpty: 비면 숨김 */
  var SECTIONS = [
    {
      key: 'latest',
      title: '최신 딜',
      match: function () { return true; }
    },
    {
      key: 'food',
      title: '식품 딜',
      match: function (d) { return d.category === '식품' || d.category === '로켓프레시'; },
      hideIfEmpty: true
    },
    {
      key: 'appliance',
      title: '주방·생활가전',
      match: function (d) { return d.category === '주방가전' || d.category === '생활가전'; },
      hideIfEmpty: true
    },
    {
      key: 'more',
      title: '더 많은 딜',
      match: function (d) { return d.category === '기타'; },
      hideIfEmpty: true
    }
  ];

  var els = {
    sampleBanner: document.getElementById('sampleBanner'),
    highlightSection: document.getElementById('highlightSection'),
    searchInput: document.getElementById('searchInput'),
    searchClear: document.getElementById('searchClear'),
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
    kakaoBtn: document.getElementById('kakaoBtn'),
    museBtn: document.getElementById('museBtn'),
    modalBackdrop: document.getElementById('modalBackdrop'),
    modalRoot: document.getElementById('modalRoot'),
    modalClose: document.getElementById('modalClose'),
    modalBody: document.getElementById('modalBody')
  };

  var state = {
    deals: [],
    mode: 'sample',
    updatedAt: '',
    query: '',
    expanded: {},
    loaded: false,
    config: {
      kakaoOpenChatUrl: '',
      telegramChannelUrl: '',
      museUrl: ''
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
      return map.year + '-' + map.month + '-' + map.day + ' ' + map.hour + ':' + map.minute;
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
    if (!original || original < price) original = price;
    if ((!discount || discount <= 0) && original > price) {
      discount = Math.round(((original - price) / original) * 100);
    }
    if (discount < 0) discount = 0;
    if (discount > 100) discount = 100;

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
      url: typeof raw.url === 'string' ? raw.url.trim() : '#',
      order: index
    };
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
    if (deal.discount > 0) badges.push('<span class="b b-sale">' + deal.discount + '%</span>');
    if (deal.rocket) badges.push('<span class="b b-rocket">로켓</span>');
    if (deal.rocketFresh) badges.push('<span class="b b-fresh">프레시</span>');

    return '<article class="deal-card">' +
      '<a class="deal-link" href="' + esc(safeUrl(deal.url)) + '" target="_blank" rel="noopener noreferrer sponsored" aria-label="' + esc(deal.title) + ' · ' + esc(formatPrice(deal.price)) + ' 보러가기">' +
        '<div class="deal-media">' +
          mediaHtml(deal, false) +
          (badges.length ? '<div class="deal-badges">' + badges.join('') + '</div>' : '') +
        '</div>' +
        '<div class="deal-info">' +
          '<h3 class="deal-title"><span class="deal-price">[' + esc(formatPrice(deal.price)) + ']</span> ' + esc(deal.title) + '</h3>' +
        '</div>' +
      '</a>' +
    '</article>';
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

  /* ---------- rendering: highlight ---------- */

  function pickHighlight() {
    if (!state.deals.length) return null;
    var discounted = state.deals.filter(function (d) { return d.discount > 0; });
    if (discounted.length) {
      discounted.sort(function (a, b) {
        return (b.discount - a.discount) || byOrder(a, b);
      });
      return discounted[0];
    }
    return state.deals.slice().sort(byOrder)[0];
  }

  function renderHighlight() {
    var top = pickHighlight();
    if (!top) {
      els.highlightSection.hidden = true;
      els.highlightSection.innerHTML = '';
      return;
    }
    var discounted = top.original > top.price && top.discount > 0;
    els.highlightSection.hidden = false;
    els.highlightSection.innerHTML =
      '<a class="hl-card" href="' + esc(safeUrl(top.url)) + '" target="_blank" rel="noopener noreferrer sponsored" aria-label="바로 이 상품 · ' + esc(top.title) + ' · ' + esc(formatPrice(top.price)) + ' 보러가기">' +
        '<div class="hl-media">' + mediaHtml(top, true) + '</div>' +
        '<div class="hl-body">' +
          '<span class="hl-pill">바로 이 상품 👀</span>' +
          '<p class="hl-title"><span class="hl-price">[' + esc(formatPrice(top.price)) + ']</span>' + esc(top.title) + '</p>' +
          (discounted
            ? '<div class="hl-meta"><span class="hl-discount">' + top.discount + '% 할인</span><span class="hl-original">' + esc(formatPrice(top.original)) + '</span></div>'
            : '') +
        '</div>' +
      '</a>';
  }

  /* ---------- rendering: search / view switch ---------- */

  function renderSearch() {
    var raw = state.query.trim();
    var hasQuery = raw.length > 0;

    if (!state.loaded) return;

    if (!hasQuery) {
      els.searchResults.hidden = true;
      if (!state.deals.length) {
        els.sections.hidden = true;
        els.highlightSection.hidden = true;
        els.emptyState.hidden = false;
        els.emptyTitle.textContent = '아직 준비된 핫딜이 없어요';
        els.emptyDesc.textContent = '조금 뒤에 다시 확인해 주세요.';
        els.resetSearchBtn.hidden = true;
        return;
      }
      els.sections.hidden = false;
      els.highlightSection.hidden = false;
      els.emptyState.hidden = true;
      els.resetSearchBtn.hidden = false;
      return;
    }

    els.sections.hidden = true;
    els.highlightSection.hidden = true;

    var results = state.deals.filter(function (d) { return matchesQuery(d, raw); }).sort(byOrder);

    if (!results.length) {
      els.searchResults.hidden = true;
      els.emptyState.hidden = false;
      els.resetSearchBtn.hidden = false;
      els.emptyTitle.textContent = '‘' + raw + '’에 맞는 핫딜이 없어요';
      els.emptyDesc.textContent = '상품명이나 번호를 다시 확인해 보세요.';
      return;
    }

    els.emptyState.hidden = true;
    els.searchResults.hidden = false;
    els.resultsTitle.textContent = '‘' + raw + '’ 검색 결과';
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
    els.updatedAt.hidden = false;
    els.updatedAt.textContent = '업데이트: ' + label + ' KST';
  }

  function renderSampleBanner() {
    els.sampleBanner.hidden = state.mode !== 'sample';
  }

  function renderActions() {
    els.kakaoBtn.setAttribute('href', state.config.kakaoOpenChatUrl || '#');
    els.museBtn.setAttribute('href', state.config.museUrl || '#');
  }

  function renderAll() {
    renderSampleBanner();
    renderHighlight();
    renderSections();
    renderUpdatedAt();
    renderActions();
    renderSearch();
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
    els.highlightSection.hidden = true;
    els.highlightSection.innerHTML = '';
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

  /* ---------- data loading ---------- */

  function loadConfig() {
    return fetch(CONFIG_URL + '?ts=' + Date.now(), { cache: 'no-store' })
      .then(function (res) { return res.ok ? res.json() : null; })
      .then(function (data) {
        if (!data || typeof data !== 'object') return;
        state.config.kakaoOpenChatUrl = validHttpUrl(data.kakaoOpenChatUrl);
        state.config.telegramChannelUrl = validHttpUrl(data.telegramChannelUrl);
        state.config.museUrl = validHttpUrl(data.museUrl);
        renderActions();
      })
      .catch(function () { /* config.json is optional */ });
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
        els.highlightSection.hidden = true;
        els.updatedAt.hidden = true;
        els.errorState.hidden = false;
      });
  }

  function resetSearch(focus) {
    state.query = '';
    els.searchInput.value = '';
    els.searchClear.hidden = true;
    renderSearch();
    if (focus) els.searchInput.focus({ preventScroll: true });
  }

  /* ---------- events ---------- */

  els.notifyBtn.addEventListener('click', function () {
    openModal(notifyModalHtml());
  });

  els.kakaoBtn.addEventListener('click', function (e) {
    if (!state.config.kakaoOpenChatUrl) {
      e.preventDefault();
      openModal(notifyModalHtml());
    }
  });

  els.museBtn.addEventListener('click', function (e) {
    if (!state.config.museUrl) {
      e.preventDefault();
      openModal(picksModalHtml());
    }
  });

  els.modalClose.addEventListener('click', closeModal);

  els.modalBackdrop.addEventListener('click', function (e) {
    if (e.target === els.modalBackdrop) closeModal();
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && modalOpen) closeModal();
  });

  els.modalBody.addEventListener('click', function (e) {
    var installBtn = e.target.closest('#installBtn');
    if (installBtn && deferredInstallPrompt) {
      deferredInstallPrompt.prompt();
      deferredInstallPrompt.userChoice.then(function () {
        deferredInstallPrompt = null;
        closeModal();
      });
    }
  });

  els.sections.addEventListener('click', function (e) {
    var btn = e.target.closest('.sec-toggle');
    if (!btn) return;
    toggleSection(btn.getAttribute('data-sec'), btn);
  });

  els.searchInput.addEventListener('input', function () {
    state.query = els.searchInput.value;
    els.searchClear.hidden = !state.query;
    renderSearch();
  });

  els.searchClear.addEventListener('click', function () {
    resetSearch(true);
  });

  els.resetSearchBtn.addEventListener('click', function () {
    resetSearch(true);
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
