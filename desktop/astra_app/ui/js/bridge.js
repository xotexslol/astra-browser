/* Astra Bridge — единый асинхронный слой между UI и нативной оболочкой.
   Desktop: QWebChannel (объект "astra", слоты принимают/возвращают строку JSON).
   Android: JavascriptInterface window.AstraNative (методы возвращают строку синхронно). */
(function () {
  'use strict';

  var started = false;
  var connecting = false;
  var ready = false;
  var qobject = null;
  var pending = [];

  function nativeAvailable() {
    return !!(window.AstraNative && typeof window.AstraNative.getSettings === 'function');
  }

  function doCall(p) {
    try {
      if (nativeAvailable()) {
        var res = window.AstraNative[p.name](p.arg);
        p.resolve(res === undefined || res === null ? '' : String(res));
        return;
      }
      if (qobject && typeof qobject[p.name] === 'function') {
        qobject[p.name](p.arg, function (res) {
          p.resolve(res === undefined || res === null ? '' : String(res));
        });
        return;
      }
      p.reject(new Error('Astra bridge: no backend for ' + p.name));
    } catch (e) {
      p.reject(e);
    }
  }

  /* Внутри QWebChannel-Slot колбэк может выполниться только после возврата из
     JS-вызова, поэтому отправляем очередь через setTimeout(0). */
  function flush() {
    var list = pending;
    pending = [];
    setTimeout(function () {
      for (var i = 0; i < list.length; i++) doCall(list[i]);
    }, 0);
  }

  /* Ждём появления транспорта QWebChannel (QtWebEngine иногда отдаёт его с задержкой
     после перехода между внутренними страницами), затем подключаемся. */
  function start() {
    if (started) return;
    started = true;
    if (qobject) return;
    if (nativeAvailable()) {
      ready = true;
      flush();
      return;
    }
    var attempts = 0;
    var tryConnect = function () {
      if (qobject || connecting) return;
      if (window.qt && window.qt.webChannelTransport && typeof window.QWebChannel !== 'undefined') {
        connecting = true;
        // Страховка: если подтверждение QWebChannel так и не пришло — пробуем ещё раз
        setTimeout(function () {
          if (connecting && !qobject) {
            connecting = false;
            started = false;
            start();
          }
        }, 2500);
        try {
          new window.QWebChannel(window.qt.webChannelTransport, function (channel) {
            connecting = false;
            if (!channel || !channel.objects || !channel.objects.astra) {
              started = false;
              setTimeout(start, 120);
              return;
            }
            qobject = channel.objects.astra;
            ready = true;
            flush();
          });
        } catch (e) {
          connecting = false;
          ready = true;
          flush();
        }
        return;
      }
      attempts += 1;
      if (attempts < 100) {
        setTimeout(tryConnect, 50);
      } else {
        ready = true;
        flush();
      }
    };
    tryConnect();
  }

  function call(name, arg) {
    var payload = typeof arg === 'string' ? arg : JSON.stringify(arg === undefined ? {} : arg);
    var p = { name: name, arg: payload, resolve: null, reject: null };
    var promise = new Promise(function (resolve, reject) { p.resolve = resolve; p.reject = reject; });
    if (!started) start();
    if (qobject || nativeAvailable()) doCall(p);
    else if (ready) doCall(p);
    else pending.push(p);
    return promise;
  }

  /* Нативная оболочка вызывает это после повторной установки webChannel на странице */
  window.AstraReconnect = function () {
    if (nativeAvailable()) {
      ready = true;
      flush();
      return;
    }
    if (!qobject && !connecting) {
      started = false;
      start();
    }
  };

  function parseJson(text, fallback) {
    try { return JSON.parse(text); } catch (e) { return fallback; }
  }

  /* Принимает либо «сырое» значение, либо объект вида {key: value} — чтобы вызовы
     Astra.openUrl({url}) и Astra.openUrl(url) работали одинаково. */
  function field(value, key) {
    if (value && typeof value === 'object') return value[key];
    return value;
  }

  function fieldText(value, key) {
    var v = field(value, key);
    return v === undefined || v === null ? '' : String(v);
  }

  /* ---------- Фоновые HTTP-запросы Astra AI ----------
     Нативный мост отвечает сразу объектом {ok:null, pending:true, id}, а готовый
     результат приходит позже вызовом window.AstraOnFetch({id, ok, status, body, ...}).
     fetchUrl() возвращает Promise, который резолвится именно финальным ответом. */
  var fetchSeq = 0;
  var fetchWaiters = {};

  window.AstraOnFetch = function (res) {
    try {
      if (!res || typeof res !== 'object') return;
      var w = null;
      if (res.id && fetchWaiters[res.id]) {
        w = fetchWaiters[res.id];
        delete fetchWaiters[res.id];
      } else {
        var keys = Object.keys(fetchWaiters);
        if (keys.length === 1) {
          w = fetchWaiters[keys[0]];
          delete fetchWaiters[keys[0]];
        }
      }
      if (w) {
        clearTimeout(w.timer);
        w.resolve(res);
      }
    } catch (e) { /* ignore */ }
  };

  function fetchUrlAsync(o) {
    o = o || {};
    var url = String(o.url || '');
    return new Promise(function (resolve) {
      if (!url) {
        resolve({ ok: false, status: 0, url: '', finalUrl: '', body: '', error: 'Пустой адрес' });
        return;
      }
      var id = 'f' + (++fetchSeq);
      var payload = { url: url, timeout: o.timeout || 9000, maxBytes: o.maxBytes || 900000, id: id };
      var finished = false;
      var timer = null;
      function finish(res) {
        if (finished) return;
        finished = true;
        if (timer) clearTimeout(timer);
        try { delete fetchWaiters[id]; } catch (e) {}
        resolve(res || { ok: false, status: 0, url: url, finalUrl: url, body: '', error: 'Нет ответа' });
      }
      var waitMs = Math.max(3500, Number(o.timeout || 9000) + 3000);
      timer = setTimeout(function () {
        finish({ ok: false, status: 0, url: url, finalUrl: url, body: '', error: 'Превышено время ожидания' });
      }, waitMs);
      fetchWaiters[id] = { resolve: finish, timer: timer };
      call('fetchUrl', payload).then(function (res) {
        res = parseJson(res, {});
        if (!res) return;
        if (res.pending === true) return;              // ждём AstraOnFetch
        if (res.id && res.body !== undefined) { finish(res); return; }
        if (res.ok === false && (res.error || res.status === 0)) { finish(res); }
      }).catch(function (e) {
        finish({ ok: false, status: 0, url: url, finalUrl: url, body: '', error: String((e && e.message) || e) });
      });
    });
  }

  window.Astra = {
    call: call,
    _status: function () { return { started: started, ready: ready, qobject: !!qobject, transport: !!(window.qt && window.qt.webChannelTransport), pending: pending.length }; },
    getSettings: function () { return call('getSettings', {}).then(function (s) { return parseJson(s, {}); }); },
    setSettings: function (s) { return call('setSettings', s || {}); },
    resetSettings: function () { return call('resetSettings', {}).then(function (s) { return parseJson(s, {}); }); },
    getTiles: function () { return call('getTiles', {}).then(function (s) { return parseJson(s, []); }); },
    addTile: function (t) { return call('addTile', t || {}).then(function (s) { return parseJson(s, []); }); },
    removeTile: function (tile) { return call('removeTile', { id: fieldText(tile, 'id') }).then(function (s) { return parseJson(s, []); }); },
    getHistory: function (query) { return call('getHistory', { q: fieldText(query, 'q') }).then(function (s) { return parseJson(s, []); }); },
    removeHistory: function (entry) { return call('removeHistory', { id: field(entry, 'id') }); },
    clearHistory: function () { return call('clearHistory', {}); },
    getBookmarks: function () { return call('getBookmarks', {}).then(function (s) { return parseJson(s, []); }); },
    removeBookmark: function (entry) { return call('removeBookmark', { id: field(entry, 'id') }).then(function (s) { return parseJson(s, []); }); },
    openUrl: function (u) { return call('openUrl', { url: fieldText(u, 'url') }); },
    openPage: function (p) { return call('openPage', { page: fieldText(p, 'page'), q: fieldText(p, 'q') }); },
    search: function (q) { return call('search', { q: fieldText(q, 'q') }); },
    pickImage: function () { return call('pickImage', {}); },
    closePanel: function () { return call('closePanel', {}); },
    toast: function (m) { return call('toast', { msg: fieldText(m, 'msg') }); },
    dataChanged: function () { return call('dataChanged', {}); },
    getCode: function () { return call('getCode', {}).then(function (s) { return parseJson(s, {}); }); },
    testProxy: function () { return call('testProxy', {}).then(function (s) { return parseJson(s, {}); }); },
    fetchUrl: fetchUrlAsync,
    getAiQuery: function () { return call('getAiQuery', {}).then(function (s) { return parseJson(s, {}); }); }
  };
})();
