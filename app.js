/* ==========================================================================
   식단선생 핫딜 — app.js
   data/deals.json 을 읽어 히어로·카테고리·검색·정렬·카드 그리드를 그린다.
   ========================================================================== */
(function () {
  'use strict';

  var CATEGORIES = ['전체', '식품', '주방가전', '생활가전', '로켓프레시', '기타'];
  var CATEGORY_EMOJI = {
    '전체': '🔥',
    '식품': '🍎',
    '주방가전': '🍳',
    '생활가전': '🧹',
    '로켓프레시': '🥬',
    '기타': '🧺'
  };
  var DEALS_URL = 'data/deals.json';
  var CONFIG_URL = 'data/config.json';

  var els = {
    sampleBanner: document.getElementById('sampleBanner'),
    heroSection: document.getElementById('heroSection'),
    categoryChips: document.getElementById('categoryChips'),
    searchInput: document.getElementById('searchInput'),
    searchClear: document.getElementById('searchClear'),
    sortSelect: document.getElementById('sortSelect'),
    listTitle: document.getElementById('listTitle'),
    listCount: document.getElementById('listCount'),
    dealGrid: document.getElementById('dealGrid'),
    emptyState: document.getElementById('emptyState'),
    emptyTitle: document.getElementById('emptyTitle'),
    emptyDesc: document.getElementById('emptyDesc'),
    errorState: document.getElementById('errorState'),
    retryBtn: document.getElementById('retryBtn'),
    resetFiltersBtn: document.getElementById('resetFiltersBtn'),
    updatedAt: document.getElementById('updatedAt'),
    notifyBtn: document.getElementById('notifyBtn'),
    tabbar: document.querySelector('.tabbar'),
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
    sort: 'latest',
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
    if (!original || original < price) original = price;
    if ((!discount || discount <= 0) && original > price) {
      discount = Math.round(((original - price) / original) * 100);
    }
    if (discount < 0) discount = 0;
    if (discount > 100) discount = 100;

    var category = CATEGORIES.indexOf(raw.category) > 0 ? raw.category : '기타';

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
    if (!query) return true;
    return deal.title.toLowerCase().indexOf(query) !== -1;
  }

  /* ---------- rendering ---------- */

  function renderSampleBanner() {
    els.sampleBanner.hidden = state.mode !== 'sample';
  }

  function renderUpdatedAt() {
    var label = formatUpdated(state.updatedAt);
    if (!label && !state.deals.length) {
      els.updatedAt.hidden = true;
      els.updatedAt.innerHTML = '';
      return;
    }
    var pillClass = state.mode === 'live' ? 'mode-pill live' : 'mode-pill';
    var pillText = state.mode === 'live' ? '실시간 갱신' : '샘플 데이터';
    els.updatedAt.hidden = false;
    els.updatedAt.innerHTML = (label ? '마지막 업데이트 ' + esc(label) + ' (KST) ' : '') +
      '<span class="' + pillClass + '">' + pillText + '</span>';
  }

  function renderHero() {
    if (!state.deals.length) {
      els.heroSection.hidden = true;
      els.heroSection.innerHTML = '';
      return;
    }
    var top = state.deals.slice().sort(function (a, b) {
      return (b.discount - a.discount) || (b.price - a.price) || (a.order - b.order);
    })[0];
    var emoji = CATEGORY_EMOJI[top.category] || '🛍️';
    var discounted = top.original > top.price;

    els.heroSection.hidden = false;
    els.heroSection.innerHTML =
      '<article class="hero-card">' +
        '<div class="hero-info">' +
          '<span class="hero-kicker">🔥 오늘의 초특가</span>' +
          '<p class="hero-title">' + esc(top.title) + '</p>' +
          '<div class="hero-price-row">' +
            (top.discount > 0 ? '<span class="hero-discount">' + top.discount + '% OFF</span>' : '') +
            '<span class="hero-price">' + esc(formatPrice(top.price)) + '</span>' +
            (discounted ? '<span class="hero-original">' + esc(formatPrice(top.original)) + '</span>' : '') +
          '</div>' +
          '<a class="hero-cta" href="' + esc(safeUrl(top.url)) + '" target="_blank" rel="noopener noreferrer sponsored">보러가기 <span aria-hidden="true">→</span></a>' +
        '</div>' +
        '<div class="hero-media">' +
          '<div class="media-ph" aria-hidden="true">' + emoji + '</div>' +
          (top.image ? '<img src="' + esc(top.image) + '" alt="" loading="eager" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">' : '') +
          '<span class="hero-rank">할인율 1위</span>' +
        '</div>' +
      '</article>';
  }

  function renderChips() {
    els.categoryChips.innerHTML = CATEGORIES.map(function (cat) {
      var count = state.deals.filter(function (d) { return matchesCategory(d, cat); }).length;
      var active = state.category === cat;
      return '<button class="chip' + (active ? ' is-active' : '') + '" type="button" role="tab" aria-selected="' + (active ? 'true' : 'false') + '" data-cat="' + esc(cat) + '">' +
        esc(cat) + '<span class="chip-count">' + count + '</span></button>';
    }).join('');
  }

  function cardHtml(deal) {
    var badges = [];
    if (deal.rocket) badges.push('<span class="badge badge-rocket">로켓배송</span>');
    if (deal.badge === '마감임박') badges.push('<span class="badge badge-urgent">마감임박</span>');
    if (deal.isNew) badges.push('<span class="badge badge-new">NEW</span>');

    var emoji = CATEGORY_EMOJI[deal.category] || '🛍️';
    var discounted = deal.original > deal.price;

    return '<article class="deal-card">' +
      '<div class="deal-media">' +
        '<div class="media-ph" aria-hidden="true">' + emoji + '</div>' +
        (deal.image ? '<img src="' + esc(deal.image) + '" alt="' + esc(deal.title) + '" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">' : '') +
        '<span class="badge-mall">쿠팡</span>' +
        (badges.length ? '<div class="badge-stack">' + badges.join('') + '</div>' : '') +
      '</div>' +
      '<div class="deal-body">' +
        '<h3 class="deal-title">' + esc(deal.title) + '</h3>' +
        '<div class="deal-price-row">' +
          '<span class="deal-price">' + esc(formatPrice(deal.price)) + '</span>' +
          (deal.discount > 0 ? '<span class="deal-discount">' + deal.discount + '% OFF</span>' : '') +
        '</div>' +
        (discounted ? '<div class="deal-original-row"><span class="deal-original">' + esc(formatPrice(deal.original)) + '</span></div>' : '') +
        '<a class="deal-cta" href="' + esc(safeUrl(deal.url)) + '" target="_blank" rel="noopener noreferrer sponsored" aria-label="' + esc(deal.title) + ' 보러가기">보러가기 <span aria-hidden="true">›</span></a>' +
      '</div>' +
    '</article>';
  }

  function getVisibleDeals() {
    var query = state.query.trim().toLowerCase();
    var list = state.deals.filter(function (d) {
      return matchesCategory(d, state.category) && matchesQuery(d, query);
    });
    if (state.sort === 'discount') {
      list.sort(function (a, b) { return (b.discount - a.discount) || (a.price - b.price) || (a.order - b.order); });
    } else if (state.sort === 'price') {
      list.sort(function (a, b) { return (a.price - b.price) || (b.discount - a.discount) || (a.order - b.order); });
    } else {
      list.sort(function (a, b) { return a.order - b.order; });
    }
    return list;
  }

  function renderDeals() {
    var list = getVisibleDeals();
    els.listTitle.textContent = state.category === '전체' ? '전체 핫딜' : state.category + ' 핫딜';
    els.listCount.textContent = list.length ? list.length + '개' : '';

    if (!list.length) {
      els.dealGrid.innerHTML = '';
      els.dealGrid.hidden = true;
      els.emptyState.hidden = false;
      if (!state.deals.length) {
        els.emptyTitle.textContent = '아직 준비된 핫딜이 없어요';
        els.emptyDesc.textContent = '조금 뒤에 다시 확인해 주세요.';
      } else {
        els.emptyTitle.textContent = '조건에 맞는 핫딜이 없어요';
        els.emptyDesc.textContent = '다른 검색어나 카테고리를 골라 보세요.';
      }
      return;
    }

    els.emptyState.hidden = true;
    els.dealGrid.hidden = false;
    els.dealGrid.innerHTML = list.map(cardHtml).join('');
  }

  function renderAll() {
    renderSampleBanner();
    renderHero();
    renderChips();
    renderDeals();
    renderUpdatedAt();
  }

  function showSkeleton() {
    var skeletons = '';
    for (var i = 0; i < 6; i++) {
      skeletons += '<div class="skeleton-card" aria-hidden="true">' +
        '<div class="skeleton-media skeleton-shimmer"></div>' +
        '<div class="skeleton-line skeleton-shimmer"></div>' +
        '<div class="skeleton-line short skeleton-shimmer"></div>' +
      '</div>';
    }
    els.dealGrid.hidden = false;
    els.dealGrid.innerHTML = skeletons;
    els.emptyState.hidden = true;
    els.listCount.textContent = '';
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

  function categoryModalHtml() {
    var rows = CATEGORIES.map(function (cat) {
      var count = state.deals.filter(function (d) { return matchesCategory(d, cat); }).length;
      var active = state.category === cat;
      return '<button class="cat-item' + (active ? ' is-active' : '') + '" type="button" data-cat="' + esc(cat) + '">' +
        '<span><span class="cat-emoji" aria-hidden="true">' + (CATEGORY_EMOJI[cat] || '🏷️') + '</span>' + esc(cat) + '</span>' +
        '<span class="cat-meta">' + count + '개' + (active ? ' <span class="cat-check" aria-hidden="true">✓</span>' : '') + '</span>' +
      '</button>';
    }).join('');
    return '' +
      '<h2 class="modal-title" id="modalTitle">카테고리</h2>' +
      '<p class="modal-sub">보고 싶은 카테고리만 골라서 볼 수 있어요.</p>' +
      '<div class="cat-list">' + rows + '</div>';
  }

  function picksModalHtml() {
    var muse = state.config.museUrl;
    return '' +
      '<h2 class="modal-title" id="modalTitle">추천상품</h2>' +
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
      })
      .catch(function () { /* config.json is optional */ });
  }

  function loadDeals() {
    showSkeleton();
    els.errorState.hidden = true;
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
        renderAll();
      })
      .catch(function (err) {
        console.error('[hotdeal] deals.json load failed:', err);
        els.dealGrid.innerHTML = '';
        els.dealGrid.hidden = true;
        els.emptyState.hidden = true;
        els.heroSection.hidden = true;
        els.updatedAt.hidden = true;
        els.listCount.textContent = '';
        els.errorState.hidden = false;
      });
  }

  function resetFilters() {
    state.category = '전체';
    state.query = '';
    state.sort = 'latest';
    els.searchInput.value = '';
    els.searchClear.hidden = true;
    els.sortSelect.value = 'latest';
    renderChips();
    renderDeals();
    els.searchInput.focus({ preventScroll: true });
  }

  /* ---------- events ---------- */

  els.notifyBtn.addEventListener('click', function () {
    openModal(notifyModalHtml());
  });

  els.modalClose.addEventListener('click', closeModal);

  els.modalBackdrop.addEventListener('click', function (e) {
    if (e.target === els.modalBackdrop) closeModal();
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && modalOpen) closeModal();
  });

  els.modalBody.addEventListener('click', function (e) {
    var catBtn = e.target.closest('.cat-item');
    if (catBtn) {
      state.category = catBtn.getAttribute('data-cat');
      renderChips();
      renderDeals();
      closeModal();
      window.scrollTo({ top: 0, behavior: 'smooth' });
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
        setActiveTab('home');
        window.scrollTo({ top: 0, behavior: 'smooth' });
      } else if (name === 'category') {
        setActiveTab('category');
        openModal(categoryModalHtml());
      } else if (name === 'notify') {
        setActiveTab('notify');
        openModal(notifyModalHtml());
      } else if (name === 'picks') {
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
    renderDeals();
  });

  els.searchInput.addEventListener('input', function () {
    state.query = els.searchInput.value;
    els.searchClear.hidden = !state.query;
    renderDeals();
  });

  els.searchClear.addEventListener('click', function () {
    state.query = '';
    els.searchInput.value = '';
    els.searchClear.hidden = true;
    renderDeals();
    els.searchInput.focus({ preventScroll: true });
  });

  els.sortSelect.addEventListener('change', function () {
    state.sort = els.sortSelect.value;
    renderDeals();
  });

  els.resetFiltersBtn.addEventListener('click', resetFilters);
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
