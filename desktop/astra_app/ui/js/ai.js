/* Astra AI — интерфейс страницы ответов: вопрос → поиск → ответ нейросети с источниками. */
(function () {
  'use strict';

  var UI = window.AstraUI;
  var AI = window.AstraAI;

  var form = document.getElementById('aiForm');
  var input = document.getElementById('aiInput');
  var goBtn = document.getElementById('aiGo');
  var chips = document.getElementById('aiChips');
  var stage = document.getElementById('aiStage');
  var statusBox = document.getElementById('aiStatus');
  var statusText = document.getElementById('aiStatusText');
  var stepsEl = document.getElementById('aiSteps');
  var answerBox = document.getElementById('aiAnswer');
  var answerBody = document.getElementById('aiAnswerBody');
  var metaEl = document.getElementById('aiMeta');
  var sourcesBox = document.getElementById('aiSources');
  var sourceList = document.getElementById('aiSourceList');
  var exploreBox = document.getElementById('aiExplore');
  var resultsBox = document.getElementById('aiResults');
  var errorBox = document.getElementById('aiError');
  var errorText = document.getElementById('aiErrorText');
  var introBox = document.getElementById('aiIntro');
  var btnOpenSearch = document.getElementById('aiOpenSearch');
  var btnCopy = document.getElementById('aiCopy');
  var btnAgain = document.getElementById('aiAgain');
  var modelBadge = document.getElementById('aiModelBadge');

  var busy = false;
  var lastQuery = '';
  var lastAnswerText = '';
  var STAGES = [
    { key: 'queries', label: 'Формирую поисковые запросы' },
    { key: 'ranking', label: 'Оцениваю результаты нейросетью AstraRanker' },
    { key: 'reading', label: 'Читаю лучшие страницы' },
    { key: 'composing', label: 'Собираю ответ и источники' }
  ];

  if (modelBadge && AI && AI.model) {
    modelBadge.title = 'Нейросеть AstraRanker: ' + (AI.model.arch || 'MLP') + ', обучена локально';
  }

  function esc(s) {
    return UI && UI.escapeHtml ? UI.escapeHtml(String(s || '')) : String(s || '').replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function highlight(text, query) {
    var safe = esc(text);
    if (!query || !AI || !AI._debug) return safe;
    var words = AI._debug.tokens(query).filter(function (w) { return w.length >= 3; });
    if (!words.length) return safe;
    var uniq = [];
    words.forEach(function (w) {
      var st = AI._debug.stem(w).slice(0, Math.max(3, Math.min(w.length, 6)));
      if (uniq.indexOf(st) < 0) uniq.push(st);
    });
    uniq.sort(function (a, b) { return b.length - a.length; });
    var plain = String(text);
    var out = '';
    var i = 0;
    while (i < plain.length) {
      var matched = 0;
      for (var k = 0; k < uniq.length; k++) {
        var frag = plain.slice(i, i + uniq[k].length).toLowerCase();
        if (frag === uniq[k].toLowerCase()) { matched = uniq[k].length; break; }
      }
      if (matched > 0 && (i === 0 || /[^A-Za-zА-Яа-яЁё]/.test(plain[i - 1]))) {
        out += '<mark>' + esc(plain.slice(i, i + matched)) + '</mark>';
        i += matched;
      } else {
        out += esc(plain[i]);
        i += 1;
      }
    }
    return out;
  }

  function setBusy(on) {
    busy = on;
    if (goBtn) goBtn.disabled = on;
    if (input) input.disabled = false;
  }

  function showIntro(show) {
    if (introBox) introBox.hidden = !show;
  }

  function resetOutput() {
    if (answerBox) answerBox.hidden = true;
    if (sourcesBox) sourcesBox.hidden = true;
    if (exploreBox) exploreBox.hidden = true;
    if (errorBox) errorBox.hidden = true;
  }

  function renderSteps(doneKeys, activeKey) {
    if (!stepsEl) return;
    stepsEl.innerHTML = '';
    STAGES.forEach(function (st) {
      var li = document.createElement('li');
      var done = doneKeys.indexOf(st.key) >= 0;
      li.textContent = st.label;
      if (done) li.className = 'done';
      else if (st.key === activeKey) li.textContent = st.label + '…';
      stepsEl.appendChild(li);
    });
  }

  function sourcesHtml(sources) {
    return sources.map(function (s, i) {
      return '<button type="button" class="ai-source" data-url="' + esc(s.url) + '" style="animation-delay:' + (i * 45) + 'ms">' +
        '<span class="src-host"><span class="dot"></span>' + esc(s.host || '') + '</span>' +
        '<span class="src-title">' + esc(s.title || s.url) + '</span>' +
        '<span class="src-url">' + esc(String(s.url || '').replace(/^https?:\/\//, '')) + '</span>' +
        '</button>';
    }).join('');
  }

  function resultsHtml(results) {
    return results.map(function (r) {
      return '<a class="ai-result" href="#" data-url="' + esc(r.url) + '">' +
        '<div class="r-title">' + esc(r.title || r.url) + '</div>' +
        '<div class="r-url">' + esc(String(r.url || '').replace(/^https?:\/\//, '')) + '</div>' +
        (r.snippet ? '<div class="r-snip">' + esc(r.snippet) + '</div>' : '') +
        '</a>';
    }).join('');
  }

  function openUrl(url) {
    if (!url) return;
    if (window.Astra && window.Astra.openUrl) window.Astra.openUrl({ url: url });
  }

  function renderAnswer(res, query) {
    var ans = res.answer || {};
    var paragraphs = ans.paragraphs || [];
    answerBody.innerHTML = paragraphs.map(function (p) { return '<p>' + highlight(p, query) + '</p>'; }).join('');
    lastAnswerText = paragraphs.join('\n\n');
    var tot = res.tookMs ? (res.tookMs / 1000).toFixed(1).replace('.', ',') + ' с' : '';
    var stats = res.stats || {};
    metaEl.textContent = [tot, stats.pagesLoaded ? 'страниц: ' + stats.pagesLoaded : '', 'источников: ' + (res.sources || []).length]
      .filter(Boolean).join(' · ');
    answerBox.hidden = false;

    if (res.sources && res.sources.length) {
      sourceList.innerHTML = sourcesHtml(res.sources);
      sourcesBox.hidden = false;
    }
    if (res.results && res.results.length) {
      resultsBox.innerHTML = resultsHtml(res.results);
      exploreBox.hidden = false;
    }
  }

  function showError(text, query) {
    resetOutput();
    errorText.textContent = text || 'Не удалось получить ответ.';
    errorBox.hidden = false;
    if (query) lastQuery = query;
  }

  function runSearch(query) {
    var q = String(query || '').trim();
    if (!q || busy) return;
    lastQuery = q;
    if (input && input.value.trim() !== q) input.value = q;
    showIntro(false);
    resetOutput();
    setBusy(true);
    statusBox.hidden = false;
    var doneKeys = [];
    statusText.textContent = 'Ищу в интернете…';
    renderSteps(doneKeys, 'queries');
    var t0 = Date.now();
    if (!AI || typeof AI.search !== 'function') {
      statusBox.hidden = true;
      setBusy(false);
      showError('Модуль Astra AI не загрузился.', q);
      return;
    }
    var isLocal = window.Astra && window.Astra.fetchUrl;
    if (!isLocal) {
      statusBox.hidden = true;
      setBusy(false);
      showError('Сетевая подсистема браузера недоступна.', q);
      return;
    }
    AI.search(q, {
      onEvent: function (ev) {
        if (!ev) return;
        if (ev.stage) {
          if (doneKeys.indexOf(ev.stage) < 0 && ev.stage !== 'queries') doneKeys.push('queries');
          if (ev.stage === 'composing') { doneKeys.push('ranking', 'reading'); }
          renderSteps(doneKeys, ev.stage);
        }
        if (ev.text) statusText.textContent = ev.text;
      }
    }).then(function (res) {
      setBusy(false);
      statusBox.hidden = true;
      if (!res) { showError('Пустой ответ.', q); return; }
      if (!res.ok) {
        showError((res.error || 'Ничего не найдено') + '. Попробуйте переформулировать вопрос или открыть обычный поиск.', q);
        if (res.results && res.results.length) {
          resultsBox.innerHTML = resultsHtml(res.results);
          exploreBox.hidden = false;
        }
        return;
      }
      renderAnswer(res, q);
      try { window.scrollTo({ top: 0, behavior: 'smooth' }); } catch (e) {}
    }).catch(function (err) {
      setBusy(false);
      statusBox.hidden = true;
      showError((err && err.message) || 'Ошибка поиска.', q);
    });
  }

  /* ---------- События ---------- */
  if (form) {
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      runSearch(input.value);
    });
  }
  if (chips) {
    chips.addEventListener('click', function (e) {
      var b = e.target.closest('.ai-chip');
      if (!b) return;
      var q = b.getAttribute('data-q') || '';
      input.value = q;
      runSearch(q);
    });
  }
  document.addEventListener('click', function (e) {
    var src = e.target.closest('.ai-source');
    if (src) { e.preventDefault(); openUrl(src.getAttribute('data-url')); return; }
    var link = e.target.closest('.ai-result');
    if (link) { e.preventDefault(); openUrl(link.getAttribute('data-url')); }
  });
  if (btnOpenSearch) btnOpenSearch.addEventListener('click', function () {
    if (!lastQuery) return;
    if (window.Astra && window.Astra.search) window.Astra.search(lastQuery);
    else openUrl('https://yandex.ru/search/?text=' + encodeURIComponent(lastQuery));
  });
  if (btnCopy) btnCopy.addEventListener('click', function () {
    var text = lastAnswerText;
    if (!text) return;
    var done = function () { UI && UI.toast ? UI.toast('Ответ скопирован') : null; };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(function () { fallbackCopy(text, done); });
    } else fallbackCopy(text, done);
  });
  function fallbackCopy(text, done) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text; ta.style.position = 'fixed'; ta.style.left = '-9999px';
      document.body.appendChild(ta); ta.select();
      var ok = document.execCommand('copy');
      document.body.removeChild(ta);
      if (ok) done(); else if (UI && UI.toast) UI.toast('Не удалось скопировать', 'error');
    } catch (e) {}
  }
  if (btnAgain) btnAgain.addEventListener('click', function () {
    if (input) { input.focus(); input.select(); }
    try { window.scrollTo({ top: 0, behavior: 'smooth' }); } catch (e) {}
  });

  /* ---------- Внешние триггеры (переход из новой вкладки / меню) ---------- */
  var pendingQuery = '';
  var pageReady = false;

  window.AstraSetQuery = function (q) {
    var s = String(q || '').trim();
    if (!s) return;
    pendingQuery = s;
    if (pageReady && !busy) {
      if (input) input.value = s;
      runSearch(s);
    }
  };

  function consumeStartQuery() {
    if (!window.Astra || typeof window.Astra.getAiQuery !== 'function') return;
    window.Astra.getAiQuery().then(function (r) {
      var q = (r && r.q) || pendingQuery || '';
      if (q) {
        if (input) input.value = q;
        runSearch(q);
      } else if (input) {
        input.focus();
      }
    }).catch(function () { if (input) input.focus(); });
  }

  /* ---------- Тема и настройки ---------- */
  window.AstraOnSettings = function (s) {
    if (UI && UI.applySettingsToDom) UI.applySettingsToDom(s || {});
  };
  if (window.Astra && window.Astra.getSettings) {
    window.Astra.getSettings().then(function (s) {
      if (UI && UI.applySettingsToDom) UI.applySettingsToDom(s || {});
    }).catch(function () {});
  }

  pageReady = true;
  consumeStartQuery();
})();
