/* Стартовая страница: часы разных стилей, поиск, быстрые ярлыки, календарь, заметки, фон с туманностью. */
(function () {
  'use strict';

  var UI = window.AstraUI;
  var state = {};
  var tiles = [];
  var TILE_COLORS = ['#8B5CF6', '#22D3EE', '#10B981', '#FF4D6D', '#F59E0B', '#3B82F6', '#EC4899', '#6366F1'];
  var ENGINE_LABEL = { yandex: 'Яндекс', google: 'Google', duckduckgo: 'DuckDuckGo', bing: 'Bing' };
  var ENGINE_ORDER = ['yandex', 'google', 'duckduckgo', 'bing'];
  var CLOCK_STYLES = ['minimal', 'digital', 'analog', 'neon'];

  /* ---------- Часы ---------- */
  var timeEl = document.getElementById('clockTime');
  var secEl = document.getElementById('clockSec');
  var dateEl = document.getElementById('clockDate');
  var handHour = document.getElementById('handHour');
  var handMin = document.getElementById('handMin');
  var handSec = document.getElementById('handSec');
  var ticksEl = document.getElementById('clockTicks');

  function pad(n) { return n < 10 ? '0' + n : '' + n; }

  function buildClockTicks() {
    if (!ticksEl) return;
    var svgNS = 'http://www.w3.org/2000/svg';
    var html = '';
    for (var i = 0; i < 12; i++) {
      var major = i % 3 === 0;
      var r1 = major ? 39 : 41;
      var r2 = 45;
      html += '<line x1="50" y1="' + (50 - r1) + '" x2="50" y2="' + (50 - r2) + '"' +
        (major ? ' class="major"' : '') + ' transform="rotate(' + (i * 30) + ' 50 50)"></line>';
    }
    ticksEl.innerHTML = html;
  }

  function currentTz() {
    return state && state.timezone ? String(state.timezone) : 'auto';
  }

  function tzParts(d) {
    var tz = currentTz();
    if (!tz || tz === 'auto') {
      return { y: d.getFullYear(), mo: d.getMonth() + 1, da: d.getDate(), h: d.getHours(), mi: d.getMinutes(), s: d.getSeconds() };
    }
    try {
      var fmt = new Intl.DateTimeFormat('en-GB', {
        timeZone: tz, hour12: false,
        year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit', second: '2-digit'
      });
      var p = {};
      fmt.formatToParts(d).forEach(function (x) { p[x.type] = x.value; });
      var h = parseInt(p.hour, 10);
      if (h === 24) h = 0;
      return { y: parseInt(p.year, 10), mo: parseInt(p.month, 10), da: parseInt(p.day, 10), h: h, mi: parseInt(p.minute, 10), s: parseInt(p.second, 10) };
    } catch (e) {
      return { y: d.getFullYear(), mo: d.getMonth() + 1, da: d.getDate(), h: d.getHours(), mi: d.getMinutes(), s: d.getSeconds() };
    }
  }

  function todayInTz() {
    var p = tzParts(new Date());
    return { y: p.y, mo: p.mo, da: p.da };
  }

  function tickClock() {
    var d = new Date();
    var p = tzParts(d);
    timeEl.textContent = pad(p.h) + ':' + pad(p.mi);
    secEl.textContent = pad(p.s);
    try {
      var tz = currentTz();
      if (tz && tz !== 'auto') {
        var dateObj = new Date(Date.UTC(p.y, p.mo - 1, p.da, 12, 0, 0));
        dateEl.textContent = new Intl.DateTimeFormat('ru-RU', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' }).format(dateObj);
      } else {
        dateEl.textContent = new Intl.DateTimeFormat('ru-RU', { weekday: 'long', day: 'numeric', month: 'long' }).format(d);
      }
    } catch (e) {
      dateEl.textContent = d.toLocaleDateString();
    }
    if (handHour) {
      var sec = p.s;
      var min = p.mi + sec / 60;
      var hr = (p.h % 12) + min / 60;
      handHour.setAttribute('transform', 'rotate(' + (hr * 30).toFixed(2) + ' 50 50)');
      handMin.setAttribute('transform', 'rotate(' + (min * 6).toFixed(2) + ' 50 50)');
      handSec.setAttribute('transform', 'rotate(' + (sec * 6).toFixed(2) + ' 50 50)');
    }
  }

  function applyClockStyle() {
    var style = CLOCK_STYLES.indexOf(state.clockStyle) >= 0 ? state.clockStyle : 'minimal';
    CLOCK_STYLES.forEach(function (name) {
      document.body.classList.toggle('clock-' + name, name === style);
    });
  }

  buildClockTicks();
  tickClock();
  setInterval(tickClock, 1000);

  /* ---------- Поиск ---------- */
  var form = document.getElementById('searchForm');
  var input = document.getElementById('searchInput');
  var engineBtn = document.getElementById('engineBtn');
  var askAiBtn = document.getElementById('askAiBtn');

  function refreshEngineLabel() {
    engineBtn.textContent = ENGINE_LABEL[state.searchEngine] || 'Яндекс';
  }

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var q = input.value.trim();
    if (!q) { input.focus(); return; }
    window.Astra.search(q).then(function () {
      input.value = '';
      input.blur();
    }).catch(function () {
      UI.toast('Не удалось выполнить поиск', 'error');
    });
  });

  /* Astra AI: передаём вопрос нейросети — она откроет страницу ответов */
  function askAi() {
    var q = input.value.trim();
    if (!q) { input.focus(); UI.toast('Напишите вопрос для Astra AI'); return; }
    window.Astra.openPage({ page: 'ai', q: q }).then(function () {
      if (input) { input.value = ''; input.blur(); }
    }).catch(function () {
      UI.toast('Не удалось открыть Astra AI', 'error');
    });
  }
  if (askAiBtn) askAiBtn.addEventListener('click', askAi);
  input.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); askAi(); }
  });

  engineBtn.addEventListener('click', function () {
    var idx = ENGINE_ORDER.indexOf(state.searchEngine);
    var next = ENGINE_ORDER[(idx + 1) % ENGINE_ORDER.length];
    state.searchEngine = next;
    refreshEngineLabel();
    window.Astra.setSettings({ searchEngine: next }).then(function () {
      UI.toast('Поисковик: ' + ENGINE_LABEL[next]);
    });
  });

  /* ---------- Быстрые ярлыки (плитки) ---------- */
  var tilesEl = document.getElementById('tiles');
  var modal = document.getElementById('tileModal');
  var nameInput = document.getElementById('tileName');
  var urlInput = document.getElementById('tileUrl');
  var colorsEl = document.getElementById('tileColors');
  var pickedColor = TILE_COLORS[0];

  function renderColorSwatches() {
    colorsEl.innerHTML = '';
    TILE_COLORS.forEach(function (c) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'swatch' + (c === pickedColor ? ' sel' : '');
      b.style.background = 'linear-gradient(135deg, ' + c + ', ' + c + 'aa)';
      b.setAttribute('aria-label', 'Цвет ' + c);
      b.addEventListener('click', function () {
        pickedColor = c;
        renderColorSwatches();
      });
      colorsEl.appendChild(b);
    });
  }

  function tileGradient(color) {
    return 'linear-gradient(135deg, ' + color + ', ' + color + '99)';
  }

  function renderTiles() {
    tilesEl.innerHTML = '';
    tiles.forEach(function (t, i) {
      var el = document.createElement('div');
      el.className = 'tile';
      el.style.animationDelay = Math.min(i * 35, 240) + 'ms';
      el.setAttribute('role', 'link');
      el.setAttribute('tabindex', '0');
      var color = t.color || TILE_COLORS[UI.hueFromString(t.id || t.url || 'a') % TILE_COLORS.length];
      el.innerHTML =
        '<button class="del" type="button" title="Удалить плитку" aria-label="Удалить плитку">' +
          '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M19 6.41 17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z"/></svg>' +
        '</button>' +
        '<span class="mono" style="background:' + tileGradient(color) + '">' + UI.escapeHtml(UI.monogram(t.title, t.url)) + '</span>' +
        '<span class="name">' + UI.escapeHtml(t.title || UI.hostOf(t.url)) + '</span>';
      el.addEventListener('click', function (ev) {
        if (ev.target.closest('.del')) return;
        window.Astra.openUrl({ url: t.url });
      });
      el.addEventListener('keydown', function (ev) {
        if (ev.key === 'Enter') window.Astra.openUrl({ url: t.url });
      });
      el.querySelector('.del').addEventListener('click', function (ev) {
        ev.stopPropagation();
        window.Astra.removeTile({ id: t.id }).then(function (list) {
          tiles = list;
          renderTiles();
          UI.toast('Плитка удалена');
        });
      });
      tilesEl.appendChild(el);
    });

    var add = document.createElement('div');
    add.className = 'tile add';
    add.style.animationDelay = Math.min(tiles.length * 35, 240) + 'ms';
    add.setAttribute('role', 'button');
    add.setAttribute('tabindex', '0');
    add.innerHTML =
      '<span class="mono"><svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><path d="M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6z"/></svg></span>' +
      '<span class="name">Добавить</span>';
    add.addEventListener('click', openTileModal);
    add.addEventListener('keydown', function (ev) { if (ev.key === 'Enter') openTileModal(); });
    tilesEl.appendChild(add);
  }

  function openTileModal() {
    pickedColor = TILE_COLORS[tiles.length % TILE_COLORS.length];
    nameInput.value = '';
    urlInput.value = '';
    renderColorSwatches();
    modal.classList.add('open');
    setTimeout(function () { nameInput.focus(); }, 120);
  }

  function closeTileModal() { modal.classList.remove('open'); }

  document.getElementById('tileCancel').addEventListener('click', closeTileModal);
  modal.addEventListener('click', function (e) { if (e.target === modal) closeTileModal(); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && modal.classList.contains('open')) closeTileModal();
  });

  document.getElementById('tileSave').addEventListener('click', function () {
    var raw = urlInput.value.trim();
    if (!raw) { UI.toast('Укажите адрес сайта', 'error'); urlInput.focus(); return; }
    var url = /^https?:\/\//i.test(raw) ? raw : 'https://' + raw.replace(/^\/+/, '');
    var title = nameInput.value.trim() || UI.hostOf(url);
    window.Astra.addTile({ title: title, url: url, color: pickedColor }).then(function (list) {
      tiles = list;
      renderTiles();
      closeTileModal();
      UI.toast('Плитка «' + title + '» добавлена');
    }).catch(function () { UI.toast('Не удалось добавить плитку', 'error'); });
  });

  urlInput.addEventListener('keydown', function (e) { if (e.key === 'Enter') document.getElementById('tileSave').click(); });
  nameInput.addEventListener('keydown', function (e) { if (e.key === 'Enter') urlInput.focus(); });

  /* ---------- Календарь ---------- */
  var calTitle = document.getElementById('calTitle');
  var calGrid = document.getElementById('calGrid');
  var calWeek = document.getElementById('calWeek');
  var calView = new Date();
  calView.setDate(1);
  var MONTHS = ['Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь', 'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь'];
  var WEEKDAYS = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'];

  function renderCalendar() {
    if (!calGrid) return;
    calWeek.innerHTML = '';
    WEEKDAYS.forEach(function (d) { var s = document.createElement('span'); s.textContent = d; calWeek.appendChild(s); });
    var year = calView.getFullYear();
    var month = calView.getMonth();
    calTitle.textContent = MONTHS[month] + ' ' + year;
    var firstDow = (new Date(year, month, 1).getDay() + 6) % 7; // Пн = 0
    var daysInMonth = new Date(year, month + 1, 0).getDate();
    var today = todayInTz();
    var isThisMonth = today.y === year && (today.mo - 1) === month;
    calGrid.innerHTML = '';
    for (var i = 0; i < firstDow; i++) {
      var empty = document.createElement('div');
      empty.className = 'cal-day empty';
      calGrid.appendChild(empty);
    }
    for (var d = 1; d <= daysInMonth; d++) {
      var cell = document.createElement('div');
      var dow = (firstDow + d - 1) % 7;
      cell.className = 'cal-day' + (dow >= 5 ? ' weekend' : '') + (isThisMonth && d === today.da ? ' today' : '');
      cell.textContent = d;
      calGrid.appendChild(cell);
    }
  }

  document.getElementById('calPrev').addEventListener('click', function () {
    calView.setMonth(calView.getMonth() - 1);
    renderCalendar();
  });
  document.getElementById('calNext').addEventListener('click', function () {
    calView.setMonth(calView.getMonth() + 1);
    renderCalendar();
  });
  renderCalendar();

  /* ---------- Заметки ---------- */
  var noteInput = document.getElementById('noteInput');
  var noteState = document.getElementById('noteState');
  var noteTimer = 0;

  function saveNotes() {
    noteState.textContent = 'сохраняю…';
    window.Astra.setSettings({ notesText: noteInput.value }).then(function () {
      noteState.textContent = 'сохранено';
    }).catch(function () {
      noteState.textContent = 'ошибка сохранения';
    });
  }

  if (noteInput) {
    noteInput.addEventListener('input', function () {
      state.notesText = noteInput.value;
      noteState.textContent = '…';
      clearTimeout(noteTimer);
      noteTimer = setTimeout(saveNotes, 600);
    });
  }

  /* ---------- Навигация со стартовой ---------- */
  document.getElementById('openSettings').addEventListener('click', function () { window.Astra.openPage({ page: 'settings' }); });
  document.getElementById('linkHistory').addEventListener('click', function (e) { e.preventDefault(); window.Astra.openPage({ page: 'history' }); });
  document.getElementById('linkBookmarks').addEventListener('click', function (e) { e.preventDefault(); window.Astra.openPage({ page: 'bookmarks' }); });
  var linkAi = document.getElementById('linkAi');
  if (linkAi) linkAi.addEventListener('click', function (e) { e.preventDefault(); window.Astra.openPage({ page: 'ai' }); });

  /* ---------- Фон и анимация туманности ---------- */
  var bgEl = document.getElementById('bg');
  var bgImageEl = document.getElementById('bgImage');
  var bgFxEl = document.getElementById('bgFx');
  var canvas = document.getElementById('nebula');
  var ctx = canvas.getContext('2d');
  var rafId = 0;
  var stars = [];
  var blobs = [];
  var nebulaActive = false;
  var W = 0, H = 0, DPR = 1;

  function resizeCanvas() {
    DPR = Math.min(window.devicePixelRatio || 1, 1.5);
    W = window.innerWidth; H = window.innerHeight;
    canvas.width = Math.round(W * DPR);
    canvas.height = Math.round(H * DPR);
    canvas.style.width = W + 'px';
    canvas.style.height = H + 'px';
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    seedScene();
  }

  function seedScene() {
    var count = Math.min(170, Math.round((W * H) / 9000) + 50);
    stars = [];
    for (var i = 0; i < count; i++) {
      stars.push({
        x: Math.random() * W,
        y: Math.random() * H,
        r: Math.random() * 1.35 + 0.25,
        a: Math.random() * 0.55 + 0.2,
        tw: Math.random() * Math.PI * 2,
        sp: Math.random() * 0.9 + 0.3
      });
    }
    var c = UI.hexToRgb(state.accent || '#8B5CF6');
    blobs = [
      { x: 0.22, y: 0.28, r: 0.48, c: [c.r, c.g, c.b], a: 0.30, sx: 0.00023, sy: 0.00031, ph: 0.0 },
      { x: 0.78, y: 0.24, r: 0.42, c: [107, 46, 158], a: 0.34, sx: 0.00019, sy: 0.00027, ph: 1.7 },
      { x: 0.55, y: 0.82, r: 0.52, c: [34, 120, 190], a: 0.22, sx: 0.00016, sy: 0.00022, ph: 3.1 },
      { x: 0.12, y: 0.85, r: 0.36, c: [c.r, c.g, c.b], a: 0.20, sx: 0.00021, sy: 0.00018, ph: 4.4 }
    ];
  }

  function draw(now) {
    if (!nebulaActive) return;
    ctx.clearRect(0, 0, W, H);
    var t = now || 0;
    ctx.globalCompositeOperation = 'lighter';

    for (var b = 0; b < blobs.length; b++) {
      var bl = blobs[b];
      var bx = (bl.x + Math.sin(t * bl.sx + bl.ph) * 0.08) * W;
      var by = (bl.y + Math.cos(t * bl.sy + bl.ph) * 0.07) * H;
      var br = bl.r * Math.max(W, H) * 0.75;
      var g = ctx.createRadialGradient(bx, by, 0, bx, by, br);
      var col = bl.c[0] + ',' + bl.c[1] + ',' + bl.c[2];
      g.addColorStop(0, 'rgba(' + col + ',' + bl.a + ')');
      g.addColorStop(0.45, 'rgba(' + col + ',' + (bl.a * 0.35) + ')');
      g.addColorStop(1, 'rgba(' + col + ',0)');
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(bx, by, br, 0, Math.PI * 2);
      ctx.fill();
    }

    for (var i = 0; i < stars.length; i++) {
      var s = stars[i];
      var tw = 0.55 + 0.45 * Math.sin(t * 0.0012 * s.sp + s.tw);
      ctx.fillStyle = 'rgba(235,235,255,' + (s.a * tw).toFixed(3) + ')';
      ctx.beginPath();
      ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalCompositeOperation = 'source-over';
    rafId = requestAnimationFrame(draw);
  }

  function startNebula() {
    if (nebulaActive) return;
    nebulaActive = true;
    resizeCanvas();
    rafId = requestAnimationFrame(draw);
  }

  function stopNebula() {
    nebulaActive = false;
    if (rafId) cancelAnimationFrame(rafId);
    rafId = 0;
    ctx.clearRect(0, 0, W, H);
  }

  function applyBackground(s) {
    var preset = UI.BG_PRESETS[s.background] || UI.BG_PRESETS.amethyst;
    var custom = s.background === 'custom' && s.backgroundImage;
    bgImageEl.classList.remove('on');
    bgEl.style.background = '';
    if (bgFxEl) {
      bgFxEl.className = '';
      bgFxEl.style.background = '';
    }
    if (custom) {
      bgEl.style.background = 'linear-gradient(160deg, #0A0A0F 0%, #150b26 55%, #1f0f38 100%)';
      bgImageEl.style.backgroundImage = 'url("' + String(s.backgroundImage).replace(/"/g, '%22') + '")';
      bgImageEl.classList.add('on');
    } else if (preset.image) {
      bgEl.style.background = preset.css;
      bgImageEl.style.backgroundImage = 'url("' + preset.image + '")';
      bgImageEl.classList.add('on');
    } else {
      bgEl.style.background = preset.css;
      bgImageEl.style.backgroundImage = '';
    }
    var animated = s.animateBackground !== false && !s.compact && !s.gameMode;
    var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var useAnim = animated && !reduced;
    var fxType = '';
    if (!custom && !preset.image) {
      fxType = preset.anim || 'canvas';
    }
    if (fxType === 'canvas') {
      if (useAnim) startNebula(); else stopNebula();
    } else {
      stopNebula();
      if (fxType && useAnim && bgFxEl) {
        bgFxEl.className = 'on fx-' + fxType;
      }
    }
  }

  window.addEventListener('resize', function () { if (nebulaActive) resizeCanvas(); });

  /* ---------- Инициализация ---------- */
  function loadTiles() {
    return window.Astra.getTiles().then(function (list) {
      tiles = Array.isArray(list) ? list : [];
      renderTiles();
    });
  }

  function applyNotesFromState() {
    if (!noteInput) return;
    if (typeof state.notesText === 'string' && document.activeElement !== noteInput) {
      noteInput.value = state.notesText;
    }
  }

  window.AstraOnSettings = function (s) {
    var prevTz = currentTz();
    state = s || {};
    UI.applySettingsToDom(state);
    applyClockStyle();
    refreshEngineLabel();
    applyNotesFromState();
    applyBackground(state);
    if (nebulaActive) seedScene();
    tickClock();
    if (prevTz !== currentTz()) {
      var tp = todayInTz();
      calView = new Date(tp.y, tp.mo - 1, 1);
    }
    renderCalendar();
  };

  window.Astra.getSettings().then(function (s) {
    state = s || {};
    UI.applySettingsToDom(state);
    applyClockStyle();
    refreshEngineLabel();
    applyNotesFromState();
    applyBackground(state);
    return loadTiles();
  }).catch(function () { renderTiles(); });
})();
