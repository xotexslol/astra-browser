/* Astra UI — общие утилиты: тема, пресеты фона, тосты, форматирование. */
(function () {
  'use strict';

  var BG_PRESETS = {
    amethyst: {
      label: 'Аметист',
      css: 'radial-gradient(1100px 760px at 18% 8%, rgba(74,26,107,0.85) 0%, transparent 62%), radial-gradient(900px 700px at 86% 92%, rgba(107,46,158,0.6) 0%, transparent 58%), linear-gradient(160deg, #0A0A0F 0%, #130a22 55%, #1c0d32 100%)',
      stars: true
    },
    nebula: {
      label: 'Туманность',
      css: 'radial-gradient(900px 700px at 76% 18%, rgba(107,46,158,0.8) 0%, transparent 60%), radial-gradient(900px 700px at 14% 82%, rgba(34,211,238,0.26) 0%, transparent 60%), linear-gradient(160deg, #06060c 0%, #12081f 50%, #1b1035 100%)',
      stars: true
    },
    aurora: {
      label: 'Сияние',
      css: 'radial-gradient(900px 600px at 20% 14%, rgba(16,185,129,0.42) 0%, transparent 60%), radial-gradient(900px 700px at 86% 76%, rgba(56,189,248,0.34) 0%, transparent 60%), linear-gradient(160deg, #05070c 0%, #0a1420 60%, #0f1b2a 100%)',
      stars: true
    },
    sunset: {
      label: 'Алый закат',
      css: 'radial-gradient(1000px 700px at 82% 14%, rgba(255,77,109,0.5) 0%, transparent 60%), radial-gradient(900px 700px at 10% 90%, rgba(255,170,80,0.32) 0%, transparent 60%), linear-gradient(160deg, #0d0609 0%, #250b1a 55%, #3a0f24 100%)',
      stars: true
    },
    ocean: {
      label: 'Океан',
      css: 'radial-gradient(1000px 700px at 24% 20%, rgba(31,111,139,0.6) 0%, transparent 60%), radial-gradient(900px 700px at 80% 86%, rgba(59,130,246,0.34) 0%, transparent 60%), linear-gradient(160deg, #04090f 0%, #081826 55%, #0b2233 100%)',
      stars: false
    },
    /* ---------- Анимированные фоны ---------- */
    waves: {
      label: 'Неоновая волна',
      css: 'linear-gradient(160deg, #05060f 0%, #12103a 45%, #1d0f3c 100%)',
      anim: 'waves',
      stars: false
    },
    synth: {
      label: 'Синтвейв',
      css: 'linear-gradient(180deg, #0d0418 0%, #260a3a 42%, #3d0f4f 62%, #120726 100%)',
      anim: 'synth',
      stars: false
    },
    orbs: {
      label: 'Плазма',
      css: 'radial-gradient(circle at 50% 45%, #1c0f38 0%, #0b0a18 62%, #06060c 100%)',
      anim: 'orbs',
      stars: true
    },
    cosmos: {
      label: 'Глубокий космос',
      css: 'radial-gradient(1000px 700px at 76% 18%, rgba(124,58,237,0.6) 0%, transparent 60%), radial-gradient(900px 700px at 14% 84%, rgba(34,211,238,0.3) 0%, transparent 60%), linear-gradient(160deg, #05040c 0%, #120a26 55%, #1d1038 100%)',
      anim: 'canvas',
      stars: true
    },
    /* ---------- Фоны с картинками ---------- */
    pic_mountains: {
      label: 'Горы',
      css: 'linear-gradient(160deg, #0f0a17 0%, #2a1028 50%, #4a1a2a 100%)',
      image: 'img/themes/mountains.jpg'
    },
    pic_city: {
      label: 'Неоновый город',
      css: 'linear-gradient(160deg, #05060f 0%, #14102a 55%, #2a1038 100%)',
      image: 'img/themes/city.jpg'
    },
    pic_ocean: {
      label: 'Ночной океан',
      css: 'linear-gradient(160deg, #040a12 0%, #071c2e 55%, #0b2a44 100%)',
      image: 'img/themes/ocean.jpg'
    },
    pic_space: {
      label: 'Планета',
      css: 'linear-gradient(160deg, #07040f 0%, #1a0b36 55%, #2a1152 100%)',
      image: 'img/themes/space.jpg'
    }
  };

  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }

  function hexToRgb(hex) {
    var h = String(hex || '#8B5CF6').replace('#', '').trim();
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    if (!/^[0-9a-fA-F]{6}$/.test(h)) h = '8B5CF6';
    return {
      r: parseInt(h.slice(0, 2), 16),
      g: parseInt(h.slice(2, 4), 16),
      b: parseInt(h.slice(4, 6), 16)
    };
  }

  function rgba(hex, a) {
    var c = hexToRgb(hex);
    return 'rgba(' + c.r + ',' + c.g + ',' + c.b + ',' + a + ')';
  }

  function normalizeHex(value, fallback) {
    var v = String(value || '').trim();
    if (/^#?[0-9a-fA-F]{6}$/.test(v)) return '#' + v.replace('#', '').toUpperCase();
    if (/^#?[0-9a-fA-F]{3}$/.test(v)) {
      var t = v.replace('#', '');
      return ('#' + t[0] + t[0] + t[1] + t[1] + t[2] + t[2]).toUpperCase();
    }
    return fallback || '#8B5CF6';
  }

  function escapeHtml(s) {
    return String(s === undefined || s === null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function hostOf(url) {
    try { return new URL(url).hostname.replace(/^www\./, ''); }
    catch (e) { return String(url || '').replace(/^https?:\/\//, '').split('/')[0]; }
  }

  function monogram(title, url) {
    var src = String(title || hostOf(url) || '?').trim();
    return (src[0] || '?').toUpperCase();
  }

  function hueFromString(s) {
    var h = 0;
    for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) % 360;
    return h;
  }

  function applySettingsToDom(s) {
    s = s || {};
    var accent = normalizeHex(s.accent, '#8B5CF6');
    var rgb = hexToRgb(accent);
    var glass = clamp(Number(s.glassOpacity === undefined ? 0.55 : s.glassOpacity), 0.15, 0.98);
    var radius = clamp(Number(s.radius === undefined ? 16 : s.radius), 8, 26);
    var root = document.documentElement.style;
    root.setProperty('--accent', accent);
    root.setProperty('--accent-rgb', rgb.r + ',' + rgb.g + ',' + rgb.b);
    root.setProperty('--accent-soft', 'rgba(' + rgb.r + ',' + rgb.g + ',' + rgb.b + ',0.16)');
    root.setProperty('--accent-mid', 'rgba(' + rgb.r + ',' + rgb.g + ',' + rgb.b + ',0.34)');
    root.setProperty('--accent-glow', 'rgba(' + rgb.r + ',' + rgb.g + ',' + rgb.b + ',0.5)');
    root.setProperty('--glass-a', glass);
    root.setProperty('--glass', 'rgba(18,16,28,' + glass + ')');
    root.setProperty('--radius', radius + 'px');
    root.setProperty('--radius-sm', Math.max(8, radius - 6) + 'px');
    var body = document.body;
    if (body) {
      body.classList.toggle('compact', !!s.compact);
      body.classList.toggle('hide-clock', s.showClock === false);
      body.classList.toggle('hide-widgets', s.showWidgets === false);
      body.classList.toggle('hide-calendar', s.showCalendar === false);
      body.classList.toggle('hide-notes', s.showNotes === false);
      var clockStyle = ['minimal', 'digital', 'analog', 'neon'].indexOf(s.clockStyle) >= 0 ? s.clockStyle : 'minimal';
      ['minimal', 'digital', 'analog', 'neon'].forEach(function (name) {
        body.classList.toggle('clock-' + name, name === clockStyle);
      });
      body.classList.toggle('platform-android', s.platform === 'android');
      body.classList.toggle('platform-desktop', s.platform !== 'android');
    }
    window.AstraState = s;
    return s;
  }

  function toast(message, kind) {
    var host = document.getElementById('astraToasts');
    if (!host) {
      host = document.createElement('div');
      host.id = 'astraToasts';
      document.body.appendChild(host);
    }
    var el = document.createElement('div');
    el.className = 'astra-toast' + (kind ? ' ' + kind : '');
    el.textContent = message;
    host.appendChild(el);
    requestAnimationFrame(function () { el.classList.add('show'); });
    setTimeout(function () {
      el.classList.remove('show');
      el.classList.add('hide');
      setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, 420);
    }, 2600);
  }

  function reloadSettings() {
    return window.Astra.getSettings().then(applySettingsToDom);
  }

  /* Единый хук, который вызывают нативные оболочки после смены настроек */
  window.AstraApplyFromNative = function () {
    reloadSettings().then(function (s) {
      if (typeof window.AstraOnSettings === 'function') window.AstraOnSettings(s);
    }).catch(function () {});
  };

  window.AstraUI = {
    BG_PRESETS: BG_PRESETS,
    hexToRgb: hexToRgb,
    rgba: rgba,
    normalizeHex: normalizeHex,
    escapeHtml: escapeHtml,
    hostOf: hostOf,
    monogram: monogram,
    hueFromString: hueFromString,
    applySettingsToDom: applySettingsToDom,
    reloadSettings: reloadSettings,
    toast: toast
  };
})();
