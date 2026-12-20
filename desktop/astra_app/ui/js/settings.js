/* Панель кастомизации: живое применение и сохранение настроек. */
(function () {
  'use strict';
  var UI = window.AstraUI;
  var state = {};
  var closed = false;

  var ACCENTS = [
    { id: 'amethyst', name: 'Аметист', color: '#8B5CF6' },
    { id: 'cyan', name: 'Неон-циан', color: '#22D3EE' },
    { id: 'emerald', name: 'Изумруд', color: '#10B981' },
    { id: 'sunset', name: 'Алый закат', color: '#FF4D6D' }
  ];

  var THEMES = [
    { id: 'amethyst', name: 'Аметист', accent: '#8B5CF6', background: 'amethyst' },
    { id: 'nebula', name: 'Туманность', accent: '#A855F7', background: 'nebula' },
    { id: 'ocean', name: 'Океан', accent: '#3B82F6', background: 'ocean' },
    { id: 'emerald', name: 'Изумруд', accent: '#10B981', background: 'aurora' },
    { id: 'sunset', name: 'Закат', accent: '#FF4D6D', background: 'sunset' },
    { id: 'graphite', name: 'Графит', accent: '#A78BFA', background: 'amethyst' },
    { id: 'pic_mountains', name: 'Горы', accent: '#F59E0B', background: 'pic_mountains', image: 'img/themes/mountains.jpg' },
    { id: 'pic_city', name: 'Неоновый город', accent: '#F472B6', background: 'pic_city', image: 'img/themes/city.jpg' },
    { id: 'pic_ocean', name: 'Ночной океан', accent: '#38BDF8', background: 'pic_ocean', image: 'img/themes/ocean.jpg' },
    { id: 'pic_space', name: 'Планета', accent: '#A855F7', background: 'pic_space', image: 'img/themes/space.jpg' }
  ];

  var ANIM_THEMES = [
    { id: 'waves', name: 'Неоновая волна', accent: '#22D3EE', background: 'waves' },
    { id: 'synth', name: 'Синтвейв', accent: '#FF4D8D', background: 'synth' },
    { id: 'orbs', name: 'Плазма', accent: '#A855F7', background: 'orbs' },
    { id: 'cosmos', name: 'Глубокий космос', accent: '#8B5CF6', background: 'cosmos' }
  ];

  var $ = function (id) { return document.getElementById(id); };
  var accentList = $('accentList');
  var themeList = $('themeList');
  var animThemeList = $('animThemeList');
  var bgList = $('bgList');
  var customBgBox = $('customBgBox');
  var customAccent = $('customAccent');
  var accentHex = $('accentHex');
  var imgUrl = $('imgUrl');
  var rngGlass = $('rngGlass');
  var rngRadius = $('rngRadius');
  var valGlass = $('valGlass');
  var valRadius = $('valRadius');
  var rngWinRadius = $('rngWinRadius');
  var valWinRadius = $('valWinRadius');
  var rngChrome = $('rngChrome');
  var valChrome = $('valChrome');
  var rngFont = $('rngFont');
  var valFont = $('valFont');
  var swAnim = $('swAnim');
  var swCompact = $('swCompact');
  var swClock = $('swClock');
  var swWidgets = $('swWidgets');
  var swCalendar = $('swCalendar');
  var swNotes = $('swNotes');
  var swFullscreenBtn = $('swFullscreenBtn');
  var swGame = $('swGame');
  var swTracker = $('swTracker');
  var trackerInfo = $('trackerInfo');
  var selRegion = $('selRegion');
  var selTimezone = $('selTimezone');
  var tzNow = $('tzNow');
  var proxyManualBox = $('proxyManualBox');
  var proxyHost = $('proxyHost');
  var proxyPort = $('proxyPort');
  var proxyUser = $('proxyUser');
  var proxyPassword = $('proxyPassword');
  var proxyStatus = $('proxyStatus');
  var btnTestProxy = $('btnTestProxy');
  var swRestoreTabs = $('swRestoreTabs');

  function refreshTzNow() {
    if (!tzNow) return;
    var tz = state.timezone || 'auto';
    try {
      var opts = { hour: '2-digit', minute: '2-digit', second: '2-digit', day: 'numeric', month: 'long' };
      if (tz !== 'auto' && tz) opts.timeZone = tz;
      tzNow.textContent = 'Сейчас: ' + new Intl.DateTimeFormat('ru-RU', opts).format(new Date()) + (tz === 'auto' ? ' (системное время)' : '');
    } catch (e) {
      tzNow.textContent = 'Сейчас: —';
    }
  }
  setInterval(refreshTzNow, 15000);

  window.AstraUI.toast = UI.toast;

  /* ---------- Построение списков ---------- */
  function makeThemeButton(t, animated) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'theme-opt' + (animated ? ' anim' : '') + (t.image ? ' pic' : '');
    b.dataset.theme = t.id;
    if (t.image) {
      b.style.background = 'linear-gradient(180deg, rgba(8,8,14,0.04) 0%, rgba(8,8,14,0.74) 100%), url("' + t.image + '") center / cover no-repeat';
    } else {
      b.style.background = 'linear-gradient(135deg, ' + t.accent + ' 0%, ' + t.accent + '55 45%, rgba(10,10,15,0.92) 100%)';
    }
    b.innerHTML = '<span>' + t.name + '</span>' + (animated ? '<i class="theme-badge">анимация</i>' : '');
    b.addEventListener('click', function () {
      state.theme = t.id;
      state.accent = t.accent;
      state.accentName = t.id;
      state.background = t.background;
      if (animated) state.animateBackground = true;
      customAccent.value = t.accent.toLowerCase();
      update({});
      UI.toast('Тема: ' + t.name + (animated ? ' — анимированная' : ''));
    });
    return b;
  }

  function buildThemes() {
    themeList.innerHTML = '';
    THEMES.forEach(function (t) { themeList.appendChild(makeThemeButton(t, false)); });
    if (animThemeList) {
      animThemeList.innerHTML = '';
      ANIM_THEMES.forEach(function (t) { animThemeList.appendChild(makeThemeButton(t, true)); });
    }
  }

  function buildAccents() {
    accentList.innerHTML = '';
    ACCENTS.forEach(function (a) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'acc';
      b.dataset.color = a.color;
      b.innerHTML = '<i style="background:' + a.color + ';color:' + a.color + '"></i><span>' + a.name + '</span>';
      b.addEventListener('click', function () {
        state.accent = a.color;
        state.accentName = a.id;
        customAccent.value = a.color;
        update({});
      });

      accentList.appendChild(b);
    });
  }

  function buildBackgrounds() {
    bgList.innerHTML = '';
    Object.keys(UI.BG_PRESETS).forEach(function (id) {
      var p = UI.BG_PRESETS[id];
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'bg-opt';
      b.dataset.bg = id;
      b.style.background = p.css;
      b.title = p.label;
      b.innerHTML = '<span>' + p.label + '</span>';
      b.addEventListener('click', function () { update({ background: id }); });
      bgList.appendChild(b);
    });
    var c = document.createElement('button');
    c.type = 'button';
    c.className = 'bg-opt custom';
    c.dataset.bg = 'custom';
    c.innerHTML = '<div style="display:flex;flex-direction:column;align-items:center"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M21 19V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2zM8.5 13.5l2.5 3.01L14.5 12l4.5 6H5z"/></svg><span>Своё фото</span></div>';
    c.addEventListener('click', function () {
      if (state.background !== 'custom') {
        state.background = 'custom';
        update({});
      }
      customBgBox.style.display = 'block';
      if (!state.backgroundImage) setTimeout(function () { imgUrl.focus(); }, 100);
    });
    bgList.appendChild(c);
  }

  /* ---------- Синхронизация контролов ---------- */
  function setSeg(id, value) {
    var seg = $(id);
    if (!seg) return;
    Array.prototype.forEach.call(seg.querySelectorAll('button'), function (b) {
      b.classList.toggle('sel', b.dataset.val === String(value));
    });
  }

  function setSwitch(el, on) { el.setAttribute('aria-checked', on ? 'true' : 'false'); }

  function fillRange(el, value) {
    var min = Number(el.min), max = Number(el.max);
    var pct = ((Number(value) - min) / (max - min)) * 100;
    el.style.setProperty('--fill', pct.toFixed(1) + '%');
  }

  function renderControls() {
    var accent = UI.normalizeHex(state.accent, '#8B5CF6');
    accentHex.textContent = accent;
    customAccent.value = accent.toLowerCase();
    Array.prototype.forEach.call(accentList.children, function (b) {
      b.classList.toggle('sel', b.dataset.color.toUpperCase() === accent.toUpperCase());
    });
    function markThemes(list, container) {
      if (!container) return;
      var accentUp = String(accent || '').toUpperCase();
      Array.prototype.forEach.call(container.children, function (b) {
        var t = null;
        for (var i = 0; i < list.length; i++) {
          if (list[i].id === b.dataset.theme) { t = list[i]; break; }
        }
        var selected = state.theme === b.dataset.theme ||
          (t && state.background === t.background && String(t.accent || '').toUpperCase() === accentUp);
        b.classList.toggle('sel', !!selected);
      });
    }
    markThemes(THEMES, themeList);
    markThemes(ANIM_THEMES, animThemeList);

    Array.prototype.forEach.call(bgList.children, function (b) {
      b.classList.toggle('sel', b.dataset.bg === state.background);
    });
    customBgBox.style.display = state.background === 'custom' ? 'block' : 'none';
    if (document.activeElement !== imgUrl) {
      var bi = state.backgroundImage || '';
      imgUrl.value = /^https?:\/\//i.test(bi) ? bi : '';
    }

    rngGlass.value = Math.round((Number(state.glassOpacity === undefined ? 0.55 : state.glassOpacity)) * 100);
    valGlass.textContent = rngGlass.value + '%';
    fillRange(rngGlass, rngGlass.value);

    rngRadius.value = Number(state.radius === undefined ? 16 : state.radius);
    valRadius.textContent = rngRadius.value + ' px';
    fillRange(rngRadius, rngRadius.value);

    if (rngWinRadius) {
      rngWinRadius.value = Number(state.windowRadius === undefined ? 12 : state.windowRadius);
      valWinRadius.textContent = rngWinRadius.value + ' px';
      fillRange(rngWinRadius, rngWinRadius.value);
    }
    if (rngChrome) {
      rngChrome.value = Math.round((Number(state.chromeOpacity === undefined ? 0.92 : state.chromeOpacity)) * 100);
      valChrome.textContent = rngChrome.value + '%';
      fillRange(rngChrome, rngChrome.value);
    }
    if (rngFont) {
      rngFont.value = Number(state.fontSize === undefined ? 13 : state.fontSize);
      valFont.textContent = rngFont.value + ' px';
      fillRange(rngFont, rngFont.value);
    }

    setSeg('segTabs', state.tabPosition || 'top');
    setSeg('segAddress', state.addressBarPosition || 'top');
    setSeg('segToolbar', state.toolbarPosition || 'top');
    setSeg('segSearch', state.searchEngine || 'yandex');
    setSeg('segClock', state.clockStyle || 'minimal');
    if (selRegion) selRegion.value = state.region || 'auto';
    if (selTimezone) selTimezone.value = state.timezone || 'auto';
    refreshTzNow();

    setSeg('segProxyMode', state.proxyMode === 'manual' ? 'manual' : 'off');
    setSeg('segProxyType', state.proxyType || 'http');
    if (proxyManualBox) proxyManualBox.style.display = (state.proxyMode === 'manual') ? 'block' : 'none';
    if (proxyHost && document.activeElement !== proxyHost) proxyHost.value = state.proxyHost || '';
    if (proxyPort && document.activeElement !== proxyPort) proxyPort.value = state.proxyPort ? String(state.proxyPort) : '';
    if (proxyUser && document.activeElement !== proxyUser) proxyUser.value = state.proxyUser || '';
    if (proxyPassword && document.activeElement !== proxyPassword) proxyPassword.value = state.proxyPassword || '';
    if (swRestoreTabs) setSwitch(swRestoreTabs, state.restoreTabs !== false);

    setSwitch(swAnim, state.animateBackground !== false);
    setSwitch(swCompact, !!state.compact);
    setSwitch(swClock, state.showClock !== false);
    setSwitch(swWidgets, state.showWidgets !== false);
    if (swCalendar) setSwitch(swCalendar, state.showCalendar !== false);
    if (swNotes) setSwitch(swNotes, state.showNotes !== false);
    if (swFullscreenBtn) setSwitch(swFullscreenBtn, state.showFullscreenButton !== false);
    if (swGame) setSwitch(swGame, !!state.gameMode);
    setSwitch(swTracker, state.trackingProtection !== false);
    trackerInfo.textContent = 'Заблокировано трекеров: ' + (Number(state.blockedCount) || 0);
  }

  function update(patch) {
    Object.keys(patch || {}).forEach(function (k) { state[k] = patch[k]; });
    UI.applySettingsToDom(state);
    renderControls();
    window.Astra.setSettings(state).catch(function () {});
  }

  /* ---------- Обработчики ---------- */
  customAccent.addEventListener('input', function () {
    state.accent = customAccent.value.toUpperCase();
    state.accentName = 'custom';
    update({});
  });

  rngGlass.addEventListener('input', function () {
    state.glassOpacity = Number(rngGlass.value) / 100;
    update({});
  });
  rngRadius.addEventListener('input', function () {
    state.radius = Number(rngRadius.value);
    update({});
  });
  if (rngWinRadius) {
    rngWinRadius.addEventListener('input', function () {
      state.windowRadius = Number(rngWinRadius.value);
      update({});
    });
  }
  if (rngChrome) {
    rngChrome.addEventListener('input', function () {
      state.chromeOpacity = Number(rngChrome.value) / 100;
      update({});
    });
  }
  if (rngFont) {
    rngFont.addEventListener('input', function () {
      state.fontSize = Number(rngFont.value);
      update({});
    });
  }

  function bindSwitch(el, key, invert) {
    if (!el) return;
    el.addEventListener('click', function () {
      var cur = state[key] !== undefined ? !!state[key] : (invert ? false : true);
      var next = !cur;
      var patch = {};
      patch[key] = invert ? !next : next;
      update(patch);
    });
  }
  bindSwitch(swAnim, 'animateBackground', false);
  bindSwitch(swCompact, 'compact', false);
  bindSwitch(swClock, 'showClock', false);
  bindSwitch(swWidgets, 'showWidgets', false);
  bindSwitch(swCalendar, 'showCalendar', false);
  bindSwitch(swNotes, 'showNotes', false);
  bindSwitch(swFullscreenBtn, 'showFullscreenButton', false);
  bindSwitch(swGame, 'gameMode', false);
  bindSwitch(swTracker, 'trackingProtection', false);
  bindSwitch(swRestoreTabs, 'restoreTabs', false);

  function setProxyStatus(text, kind) {
    if (!proxyStatus) return;
    proxyStatus.textContent = text;
    proxyStatus.className = 'proxy-status' + (kind ? ' ' + kind : '');
  }
  function saveProxyFields() {
    var patch = {};
    if (proxyHost) patch.proxyHost = proxyHost.value.trim();
    if (proxyPort) patch.proxyPort = Math.max(0, Math.min(65535, Number(proxyPort.value) || 0));
    if (proxyUser) patch.proxyUser = proxyUser.value.trim();
    if (proxyPassword) patch.proxyPassword = proxyPassword.value;
    update(patch);
  }
  [proxyHost, proxyPort, proxyUser, proxyPassword].forEach(function (el) {
    if (!el) return;
    el.addEventListener('change', function () { setProxyStatus('Прокси не проверялся', ''); saveProxyFields(); });
  });
  if (btnTestProxy) {
    btnTestProxy.addEventListener('click', function () {
      saveProxyFields();
      setProxyStatus('Проверяю соединение…', '');
      window.Astra.testProxy().then(function (res) {
        if (!res || res.ok === null || res.ok === undefined) return;
        setProxyStatus(res.message || (res.ok ? 'Прокси доступен' : 'Не удалось подключиться'), res.ok ? 'ok' : 'err');
      }).catch(function () {
        setProxyStatus('Не удалось проверить прокси', 'err');
      });
    });
  }
  window.AstraProxyTestResult = function (ok, message) {
    setProxyStatus(message || (ok ? 'Прокси доступен' : 'Не удалось подключиться'), ok ? 'ok' : 'err');
  };

  ['segTabs', 'segAddress', 'segToolbar', 'segSearch', 'segClock', 'segProxyMode', 'segProxyType'].forEach(function (id) {
    var seg = $(id);
    if (!seg) return;
    var key = seg.dataset.key;
    Array.prototype.forEach.call(seg.querySelectorAll('button'), function (b) {
      b.addEventListener('click', function () {
        var patch = {};
        patch[key] = b.dataset.val;
        update(patch);
      });
    });
  });

  $('btnPickImage').addEventListener('click', function () {
    window.Astra.pickImage().then(function (res) {
      if (!res) return;
      state.background = 'custom';
      state.backgroundImage = res;
      update({});
      UI.toast('Фон обновлён');
    }).catch(function () { UI.toast('Не удалось выбрать изображение', 'error'); });
  });

  $('btnApplyImage').addEventListener('click', function () {
    var raw = imgUrl.value.trim();
    if (!raw) { UI.toast('Вставьте ссылку на изображение', 'error'); imgUrl.focus(); return; }
    var url = raw;
    if (!/^(https?:|file:|data:|content:)/i.test(url)) url = 'https://' + url.replace(/^\/+/, '');
    state.background = 'custom';
    state.backgroundImage = url;
    update({});
    UI.toast('Фон по ссылке применён');
  });
  imgUrl.addEventListener('keydown', function (e) { if (e.key === 'Enter') $('btnApplyImage').click(); });

  $('btnReset').addEventListener('click', function () {
    window.Astra.resetSettings().then(function (fresh) {
      state = fresh && typeof fresh === 'object' ? fresh : state;
      UI.applySettingsToDom(state);
      renderControls();
      UI.toast('Настройки сброшены к стандартным');
    }).catch(function () { UI.toast('Не удалось сбросить настройки', 'error'); });
  });

  function closePanel() {
    if (closed) return;
    closed = true;
    document.body.classList.remove('open');
    document.activeElement && document.activeElement.blur && document.activeElement.blur();
    setTimeout(function () { window.Astra.closePanel().catch(function () {}); }, 260);
  }

  $('btnClose').addEventListener('click', closePanel);
  $('btnDone').addEventListener('click', closePanel);
  $('backdrop').addEventListener('click', closePanel);
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closePanel(); });

  /* Android: изображение выбрано через системную галерею (асинхронный путь) */
  window.AstraOnPickedImage = function (url) {
    if (!url) return;
    state.background = 'custom';
    state.backgroundImage = url;
    update({});
    UI.toast('Фон обновлён');
  };

  /* Android: нативная кнопка «Назад» просит закрыть панель с анимацией */
  window.AstraPanelClose = function () {
    if (document.body.classList.contains('open')) {
      closePanel();
    } else {
      closed = true;
      window.Astra.closePanel().catch(function () {});
    }
  };

  /* Повторное открытие панели нативным слоем (desktop overlay / android sheet) */
  window.AstraPanelOpen = function () {
    closed = false;
    window.Astra.getSettings().then(function (s) {
      if (s && typeof s === 'object') state = s;
      UI.applySettingsToDom(state);
      renderControls();
      document.body.classList.add('open');
    }).catch(function () {
      document.body.classList.add('open');
    });
  };

  /* ---------- Инициализация ---------- */
  buildThemes();
  buildAccents();
  buildBackgrounds();

  window.Astra.getSettings().then(function (s) {
    state = s && typeof s === 'object' ? s : {};
    UI.applySettingsToDom(state);
    renderControls();
    requestAnimationFrame(function () {
      requestAnimationFrame(function () { document.body.classList.add('open'); });
    });
  }).catch(function () {
    UI.applySettingsToDom(state);
    renderControls();
    document.body.classList.add('open');
  });
})();
