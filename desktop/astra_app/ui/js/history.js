/* Страница истории посещений. */
(function () {
  'use strict';
  var UI = window.AstraUI;
  var bodyEl = document.getElementById('histBody');
  var subEl = document.getElementById('histSub');
  var searchEl = document.getElementById('histSearch');
  var clearBtn = document.getElementById('btnClear');
  var clearArmed = false;
  var clearTimer = 0;
  var items = [];

  var ICON_DEL = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M19 6.41 17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z"/></svg>';
  var ICON_OPEN = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M19 19H5V5h7V3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7h-2v7zM14 3v2h3.59l-9.83 9.83 1.41 1.41L19 6.41V10h2V3z"/></svg>';

  function dayKey(ts) {
    var d = new Date(ts * 1000);
    return d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate();
  }

  function dayLabel(ts) {
    var d = new Date(ts * 1000);
    var now = new Date();
    var today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
    var that = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    var diff = Math.round((today - that) / 86400000);
    if (diff === 0) return 'Сегодня';
    if (diff === 1) return 'Вчера';
    try {
      var s = new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'long', weekday: 'long' }).format(d);
      if (d.getFullYear() !== now.getFullYear()) s += ' ' + d.getFullYear();
      return s;
    } catch (e) { return d.toLocaleDateString(); }
  }

  function timeOf(ts) {
    var d = new Date(ts * 1000);
    var h = d.getHours(), m = d.getMinutes();
    return (h < 10 ? '0' + h : h) + ':' + (m < 10 ? '0' + m : m);
  }

  function colorOf(url) {
    var h = UI.hueFromString(UI.hostOf(url) || url);
    return 'hsl(' + h + ', 62%, 46%)';
  }

  function render() {
    bodyEl.innerHTML = '';
    if (!items.length) {
      bodyEl.innerHTML = '<div class="empty fade-in">' +
        '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M13 3a9 9 0 0 0-9 9H1l3.89 3.89.07.14L9 12H6a7 7 0 1 1 7 7 6.94 6.94 0 0 1-4.94-2.06l-1.42 1.42A8.95 8.95 0 0 0 13 21a9 9 0 0 0 0-18zm-1 5v5l4.28 2.54.72-1.21-3.5-2.08V8z"/></svg>' +
        '<b>' + (searchEl.value.trim() ? 'Ничего не найдено' : 'История пока пуста') + '</b>' +
        '<span>' + (searchEl.value.trim() ? 'Попробуйте изменить запрос' : 'Посетите любой сайт — он появится здесь') + '</span></div>';
      return;
    }

    var groups = {};
    var order = [];
    items.forEach(function (it) {
      var k = dayKey(it.visited_at);
      if (!groups[k]) { groups[k] = []; order.push(k); }
      groups[k].push(it);
    });

    order.forEach(function (k) {
      var g = document.createElement('section');
      g.className = 'group';
      var title = document.createElement('h2');
      title.className = 'group-title';
      title.textContent = dayLabel(groups[k][0].visited_at) + ' · ' + groups[k].length;
      g.appendChild(title);

      var list = document.createElement('div');
      list.className = 'list';
      groups[k].forEach(function (it, i) {
        var host = UI.hostOf(it.url);
        var row = document.createElement('div');
        row.className = 'row';
        row.style.animationDelay = Math.min(i * 22, 220) + 'ms';
        row.innerHTML =
          '<span class="avatar" style="background:linear-gradient(135deg,' + colorOf(it.url) + ',' + colorOf(it.url) + 'aa)">' + UI.escapeHtml(UI.monogram(it.title, it.url)) + '</span>' +
          '<div class="meta"><div class="t">' + UI.escapeHtml(it.title || host) + '</div><div class="u">' + UI.escapeHtml(it.url) + '</div></div>' +
          '<span class="when">' + timeOf(it.visited_at) + '</span>' +
          '<button class="act" type="button" title="Открыть" aria-label="Открыть">' + ICON_OPEN + '</button>' +
          '<button class="act danger" type="button" title="Удалить из истории" aria-label="Удалить из истории">' + ICON_DEL + '</button>';
        row.querySelector('.meta').addEventListener('click', function () { window.Astra.openUrl({ url: it.url }); });
        row.querySelectorAll('.act')[0].addEventListener('click', function () { window.Astra.openUrl({ url: it.url }); });
        row.querySelectorAll('.act')[1].addEventListener('click', function () {
          window.Astra.removeHistory({ id: it.id }).then(function () {
            items = items.filter(function (x) { return x.id !== it.id; });
            subEl.textContent = 'Записей: ' + items.length;
            render();
          });
        });
        list.appendChild(row);
      });
      g.appendChild(list);
      bodyEl.appendChild(g);
    });
  }

  function load() {
    return window.Astra.getHistory({ q: searchEl.value.trim() }).then(function (list) {
      items = Array.isArray(list) ? list : [];
      subEl.textContent = 'Записей: ' + items.length;
      render();
    }).catch(function () {
      subEl.textContent = 'Не удалось загрузить историю';
    });
  }

  var debounce = 0;
  searchEl.addEventListener('input', function () {
    clearTimeout(debounce);
    debounce = setTimeout(load, 180);
  });

  clearBtn.addEventListener('click', function () {
    if (!items.length) { UI.toast('История уже пуста'); return; }
    if (!clearArmed) {
      clearArmed = true;
      clearBtn.querySelector('span').textContent = 'Точно очистить?';
      clearTimer = setTimeout(function () {
        clearArmed = false;
        clearBtn.querySelector('span').textContent = 'Очистить';
      }, 3000);
      return;
    }
    clearTimeout(clearTimer);
    clearArmed = false;
    clearBtn.querySelector('span').textContent = 'Очистить';
    window.Astra.clearHistory().then(function () {
      items = [];
      subEl.textContent = 'Записей: 0';
      render();
      UI.toast('История очищена');
    });
  });

  document.getElementById('btnHome').addEventListener('click', function () { window.Astra.openPage({ page: 'newtab' }); });

  window.AstraOnSettings = function (s) { UI.applySettingsToDom(s); };

  window.Astra.getSettings().then(UI.applySettingsToDom).catch(function () {});
  load();
})();
