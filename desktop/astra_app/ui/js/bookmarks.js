/* Страница закладок. */
(function () {
  'use strict';
  var UI = window.AstraUI;
  var bodyEl = document.getElementById('bmBody');
  var subEl = document.getElementById('bmSub');
  var searchEl = document.getElementById('bmSearch');
  var items = [];

  var ICON_DEL = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M19 6.41 17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z"/></svg>';

  function colorOf(url) {
    var h = UI.hueFromString(UI.hostOf(url) || url);
    return 'hsl(' + h + ', 62%, 46%)';
  }

  function dateOf(ts) {
    try { return new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'short', year: 'numeric' }).format(new Date(ts * 1000)); }
    catch (e) { return ''; }
  }

  function filterItems() {
    var q = searchEl.value.trim().toLowerCase();
    if (!q) return items;
    return items.filter(function (it) {
      return (it.title || '').toLowerCase().indexOf(q) >= 0 || (it.url || '').toLowerCase().indexOf(q) >= 0;
    });
  }

  function render() {
    bodyEl.innerHTML = '';
    var list = filterItems();
    if (!list.length) {
      bodyEl.innerHTML = '<div class="empty fade-in">' +
        '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M17 3H7a2 2 0 0 0-2 2v16l7-3 7 3V5a2 2 0 0 0-2-2z"/></svg>' +
        '<b>' + (searchEl.value.trim() ? 'Ничего не найдено' : 'Закладок пока нет') + '</b>' +
        '<span>' + (searchEl.value.trim() ? 'Попробуйте изменить запрос' : 'Нажмите ★ в адресной строке, чтобы сохранить сайт') + '</span></div>';
      return;
    }
    var grid = document.createElement('div');
    grid.className = 'cards';
    list.forEach(function (it, i) {
      var host = UI.hostOf(it.url);
      var card = document.createElement('div');
      card.className = 'card';
      card.style.animationDelay = Math.min(i * 30, 240) + 'ms';
      card.innerHTML =
        '<button class="del" type="button" title="Удалить закладку" aria-label="Удалить закладку">' + ICON_DEL + '</button>' +
        '<div class="top">' +
          '<span class="avatar" style="background:linear-gradient(135deg,' + colorOf(it.url) + ',' + colorOf(it.url) + 'aa)">' + UI.escapeHtml(UI.monogram(it.title, it.url)) + '</span>' +
          '<div style="min-width:0"><div class="t">' + UI.escapeHtml(it.title || host) + '</div><div class="u">' + UI.escapeHtml(host) + '</div></div>' +
        '</div>' +
        '<div class="u">' + UI.escapeHtml(it.url) + '</div>' +
        '<div class="when">Добавлено ' + dateOf(it.added_at) + '</div>';
      card.addEventListener('click', function (ev) {
        if (ev.target.closest('.del')) return;
        window.Astra.openUrl({ url: it.url });
      });
      card.querySelector('.del').addEventListener('click', function (ev) {
        ev.stopPropagation();
        window.Astra.removeBookmark({ id: it.id }).then(function (fresh) {
          items = Array.isArray(fresh) ? fresh : items.filter(function (x) { return x.id !== it.id; });
          subEl.textContent = 'Сохранено: ' + items.length;
          render();
          UI.toast('Закладка удалена');
        });
      });
      grid.appendChild(card);
    });
    bodyEl.appendChild(grid);
  }

  function load() {
    return window.Astra.getBookmarks().then(function (list) {
      items = Array.isArray(list) ? list : [];
      subEl.textContent = 'Сохранено: ' + items.length;
      render();
    }).catch(function () { subEl.textContent = 'Не удалось загрузить закладки'; });
  }

  searchEl.addEventListener('input', render);
  document.getElementById('btnHome').addEventListener('click', function () { window.Astra.openPage({ page: 'newtab' }); });

  window.AstraOnSettings = function (s) { UI.applySettingsToDom(s); };

  window.Astra.getSettings().then(UI.applySettingsToDom).catch(function () {});
  load();
})();
