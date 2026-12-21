/* Astra AI — собственный поисковый модуль «ответов»: ищет в интернете, читает
   страницы и собирает краткий ответ с источниками.

   Компоненты:
   1) Собственная нейросеть AstraRanker (js/ai-ranker.js, MLP 17→12→1) — ранжирует
      результаты поиска по релевантности запросу, на «сырых» выдач проходит по-новому,
      поэтому «сетевые» и «коммерческие» страницы уходят вниз.
   2) Планировщик запросов (простая модель языка: стоп-слова, вопросительные слова,
      лемматизация-стеммер, односимвольные/двухсловные единицы).
   3) Извлечение утверждений из HTML (заголовки, сниппеты, абзацы, списки, JSON-LD)
      и оценка каждого утверждения по признакам: покрытие терминов запроса,
      «определение» (X — это Y), наличие чисел/дат/единиц для фактических вопросов,
      длина, стоп-слова и т. п.
   4) Сборка ответа: лучшие предложения группируются в связный до 4 абзацев текст,
      ниже — карточки-источники со ссылками (клик открывает сайт в новой вкладке).
*/
(function () {
  'use strict';

  /* ---------- Модель ранжировщика (веса из tools/train_ranker.py) ---------- */
  var MODEL = window.AstraRanker || null;
  var FEATURES = (MODEL && MODEL.features) || [];

  function sigmoid(z) {
    if (z >= 0) return 1 / (1 + Math.exp(-z));
    var e = Math.exp(z);
    return e / (1 + e);
  }

  /* Прямой проход нейросети: x[17] -> hidden(tanh) -> out(sigmoid). */
  function rankNet(x) {
    if (!MODEL) return 0;
    var w1 = MODEL.w1, b1 = MODEL.b1, w2 = MODEL.w2, b2 = MODEL.b2;
    var hidden = w1.length;
    var out = b2;
    for (var j = 0; j < hidden; j++) {
      var z = b1[j];
      var row = w1[j];
      for (var i = 0; i < x.length; i++) z += row[i] * x[i];
      out += w2[j] * Math.tanh(z);
    }
    return sigmoid(out);
  }

  /* Признаки документа относительно запроса — точно те же, что при обучении. */
  var STOP_JS = (function () {
    var raw = 'и в во не что он на я с со как а то все она так его но да ты к у же вы за бы по только ее мне было вот от меня ' +
      'еще нет о из ему теперь когда даже ну вдруг ли если уже или ни быть был него до вас нибудь опять уж вам ведь там ' +
      'потом себя ничего ей может они тут где есть надо ней для мы тебя их чем была сам чтоб без будто чего раз тоже ' +
      'себе под будет ж тогда кто этот того потому этого какой совсем ним здесь эту сказать всех никогда сегодня можно ' +
      'при наконец два об другой хоть после над больше тот через эти нас про всего них какая много разве скажет ' +
      'трех эту моя впрочем хорошо свою этой перед иногда лучше чуть том нельзя такой им более всегда конечно всю ' +
      'между это для как по его её их или если ли то же этот эта это эти того тому тем чем кем ' +
      'a an the and or but if then else of in on at to for from by with as is are was were be been being it its this ' +
      'that these those he she they we you i me his her their our your my not no yes do does did done have has had ' +
      'will would can could should may might must about into over under again more most other some such only own same ' +
      'than too very just so also what which who whom when where why how there here all any both each few ' +
      'является представляет собой называются называется';
    var s = {};
    raw.split(/\s+/).forEach(function (w) { if (w) s[w] = true; });
    return s;
  })();

  var TRUST = {
    'wikipedia.org': 1.0, 'gov.ru': 0.96, 'cbr.ru': 0.96, 'kremlin.ru': 0.95, 'who.int': 0.95, 'un.org': 0.95,
    'nasa.gov': 0.95, 'researchgate.net': 0.9, 'habr.com': 0.9, 'arxiv.org': 0.91, 'github.com': 0.9,
    'python.org': 0.91, 'docs.python.org': 0.92, 'microsoft.com': 0.9, 'learn.microsoft.com': 0.92,
    'developer.mozilla.org': 0.92, 'stackoverflow.com': 0.89, 'bbc.com': 0.88, 'ria.ru': 0.84, 'tass.ru': 0.86,
    'lenta.ru': 0.8, 'rbc.ru': 0.84, 'yandex.ru': 0.8, 'mail.ru': 0.76, 'youtube.com': 0.78, 'reddit.com': 0.74,
    'pikabu.ru': 0.7, 'dzen.ru': 0.68, 'vk.com': 0.72, 'blogspot.com': 0.55, 'meduza.io': 0.82, 'svoboda.org': 0.8,
    'nytimes.com': 0.87, 'theguardian.com': 0.87, 'reuters.com': 0.9, 'bloomberg.com': 0.89, 'forbes.com': 0.84,
    'nature.com': 0.96, 'sciencedirect.com': 0.93, 'britannica.com': 0.94, 'wiktionary.org': 0.9
  };
  var NEG_HINTS = ['рецепт', 'купить', 'цена', 'скидки', 'скидка', 'отзывы', 'форум', 'лучший', 'бесплатно',
    'скачать', 'видео', 'смотреть', 'онлайн', 'игра', 'игры'];

  function tokens(text) {
    var out = [];
    var re = /[\w\u0400-\u04FF]+/g;
    var m;
    var low = (text || '').toLowerCase();
    while ((m = re.exec(low))) {
      var w = m[0];
      if (w.length > 1 && !STOP_JS[w]) out.push(w);
    }
    return out;
  }

  var SUFFIXES = ['иями', 'ями', 'ами', 'ого', 'его', 'ому', 'ему', 'иях', 'ией', 'ешь', 'ете', 'ишь', 'ите',
    'уют', 'ет', 'ут', 'ют', 'ат', 'ят', 'ить', 'еть', 'ать', 'ять', 'ыми', 'ими', 'ой', 'ей', 'ин', 'ын',
    'ия', 'ие', 'ий', 'ый', 'ых', 'их', 'ом', 'ем', 'ам', 'ям', 'ах', 'ях', 'ов', 'ев', 'а', 'я', 'о', 'е',
    'у', 'ю', 'ы', 'и', 'ь', 'й'];

  function stem(w) {
    var s = String(w || '').toLowerCase();
    for (var i = 0; i < SUFFIXES.length; i++) {
      var suf = SUFFIXES[i];
      if (s.length - suf.length >= 3 && s.slice(-suf.length) === suf) return s.slice(0, -suf.length);
    }
    return s;
  }

  function rootNorm(st) {
    if (/^выс/.test(st)) return 'выс';      // высота, высокий, высочайший
    if (/^глуб/.test(st)) return 'глуб';    // глубина, глубокий
    if (/^шир/.test(st)) return 'шир';      // ширина, широкий
    if (/^длин/.test(st)) return 'длин';    // длина, длинный
    if (/^скор/.test(st)) return 'скор';    // скорость, скорый
    return st;
  }

  function tokenMatch(qTok, tToks) {
    var qs = rootNorm(stem(qTok));
    for (var i = 0; i < tToks.length; i++) {
      var t = tToks[i];
      if (t === qTok) return true;
      var ts = rootNorm(stem(t));
      if (ts === qs) return true;
      if (qs.length >= 4 && ts.length >= 4 && Math.abs(qs.length - ts.length) <= 2 && (ts.indexOf(qs) === 0 || qs.indexOf(ts) === 0)) return true;
    }
    return false;
  }

  function domainOf(url) {
    try { return (new URL(url)).hostname.toLowerCase().replace(/^www\./, ''); } catch (e) { return ''; }
  }

  function domainTrust(url) {
    var host = domainOf(url) || '';
    if (TRUST[host] !== undefined) return TRUST[host];
    var ks = Object.keys(TRUST);
    for (var i = 0; i < ks.length; i++) {
      if (host.slice(-(ks[i].length + 1)) === '.' + ks[i]) return TRUST[ks[i]];
    }
    if (/\.(gov|edu|int|mil)$/.test(host)) return 0.92;
    if (/\.org$/.test(host)) return 0.78;
    if (/\.ru$/.test(host)) return 0.72;
    return 0.6;
  }

  /* Насколько заголовок источника совпадает с темой запроса (0..0.7). */
  function titleAffinity(qa, title) {
    var tt = tokens(title || '');
    if (!tt.length || !qa.topic.length) return 0;
    var hit = 0;
    for (var i = 0; i < qa.topic.length; i++) { if (tokenMatch(qa.topic[i], tt)) hit++; }
    if (hit / qa.topic.length < 0.999) return 0;
    var extra = tt.length - qa.topic.length;
    if (extra <= 0) return 0.7;
    if (extra === 1) return 0.45;
    if (extra === 2) return 0.3;
    return 0.12;
  }

  function featuresFor(query, title, snippet, text, url) {
    var q = tokens(query);
    if (!q.length) {
      var z = [];
      for (var k = 0; k < 17; k++) z.push(0);
      return z;
    }
    var tToks = tokens(title);
    var sToks = tokens(snippet);
    var bToks = tokens(text);
    var uToks = tokens(String(url || '').replace(/[\/\-_.?=&]/g, ' '));
    var qn = q.length;
    var titleAll = 0, snipAll = 0, textAll = 0, urlAll = 0, totalHits = 0;
    for (var i = 0; i < qn; i++) {
      var w = q[i];
      var inT = tokenMatch(w, tToks);
      var inS = tokenMatch(w, sToks);
      var inB = tokenMatch(w, bToks);
      if (inT) titleAll++;
      if (inS) snipAll++;
      if (inB) textAll++;
      if (tokenMatch(w, uToks)) urlAll++;
      if (inT || inS || inB) totalHits++;
    }
    titleAll /= qn; snipAll /= qn; textAll /= qn; urlAll /= qn;
    var coverage = totalHits / qn;
    var qPhrase = q.join(' ');
    var titlePhrase = (' ' + tToks.join(' ') + ' ').indexOf(' ' + qPhrase + ' ') >= 0 ? 1 : 0;
    var snipPhrase = (' ' + sToks.join(' ') + ' ').indexOf(' ' + qPhrase + ' ') >= 0 ? 1 : 0;
    var urlStr = ' ' + uToks.join(' ').replace(/ /g, '-') + ' ';
    var urlPhrase = (urlStr.indexOf(qPhrase.replace(/ /g, '-')) >= 0 || (' ' + uToks.join(' ') + ' ').indexOf(' ' + qPhrase + ' ') >= 0) ? 1 : 0;
    var hits = 0;
    for (var j = 0; j < bToks.length; j++) {
      for (var r = 0; r < qn; r++) {
        if (tokenMatch(q[r], [bToks[j]])) { hits++; break; }
      }
    }
    var density = Math.min(1, (hits / Math.max(1, bToks.length)) * 6);
    var lengthScore = Math.min(1, (text || '').length / 2500);
    var trust = domainTrust(url);
    var head = ((title || '') + ' ' + (snippet || '')).toLowerCase();
    var neg = 0;
    for (var h = 0; h < NEG_HINTS.length; h++) { if (head.indexOf(NEG_HINTS[h]) >= 0) { neg = 1; break; } }
    var hasDates = /\b(19|20)\d{2}\b/.test(head) ? 1 : 0;
    var isWiki = String(url || '').indexOf('wikipedia.org') >= 0 ? 1 : 0;
    return [titleAll, titleAll, titlePhrase, snipAll, snipAll >= 0.99 ? 1 : snipAll * 0.9, snipPhrase,
      textAll, textAll >= 0.99 ? 1 : textAll * 0.9, density, urlAll, urlPhrase, coverage, lengthScore,
      trust, neg, hasDates, isWiki];
  }

  function rankScore(query, title, snippet, text, url) {
    return rankNet(featuresFor(query, title, snippet, text, url));
  }

  /* ---------- Языковой анализ запроса ---------- */
  var QUESTION_WORDS = {
    кто: 'who', кого: 'who', кому: 'who', кем: 'who', 'что такое': 'what', что: 'what', чем: 'what', чего: 'what',
    где: 'where', куда: 'where', откуда: 'where', когда: 'when', сколько: 'howmany', как: 'how', почему: 'why',
    зачем: 'why', какой: 'which', какая: 'which', какое: 'which', какие: 'which', каков: 'which',
    who: 'who', what: 'what', where: 'where', when: 'when', why: 'why', how: 'how', which: 'which',
    'как называется': 'what', 'кто такой': 'who', 'кто такая': 'who', 'что означает': 'what', 'что значит': 'what'
  };
  var AUX = /^(это|такое|такой|такая|такие|был|была|было|были|есть|является|находится|живёт|живет|расположен|расположена|известен|известна|означает|значит|называется|называют|открыл|изобрел|изобрёл|написал|написала|создал|создала|родился|родилась|умер|умерла|имеет|имеют|происходит|произошло|произошла|длится|равна|равен|равно|составляет)\b/i;

  function analyzeQuery(raw) {
    var q = String(raw || '').trim();
    var low = q.toLowerCase().replace(/[?!.,;:()«»"']/g, ' ').replace(/\s+/g, ' ').trim();
    var intent = 'general';
    var words = low.split(' ');
    for (var n = 3; n >= 1; n--) {
      for (var i = 0; i + n <= words.length; i++) {
        var phrase = words.slice(i, i + n).join(' ');
        if (QUESTION_WORDS[phrase]) { intent = QUESTION_WORDS[phrase]; break; }
      }
      if (intent !== 'general') break;
    }
    if (intent === 'general') {
      if (/\b(это|такое)\b/.test(low)) intent = 'what';
      else if (/\b(кто|кого|кому|кем)\b/.test(low)) intent = 'who';
      else if (/\b(где|куда|откуда)\b/.test(low)) intent = 'where';
      else if (/\b(когда)\b/.test(low)) intent = 'when';
      else if (/\b(сколько|какова|каков|высота|глубина|скорость|расстояние|цена|курс|дата|год|вес|масса|площадь|население|численность)\b/.test(low)) intent = 'howmany';
      else if (/\b(как|почему|зачем)\b/.test(low)) intent = 'how';
      else if (/\b(лучший|список|топ)\b/.test(low)) intent = 'list';
    }
    if (/\b(кто|кого|кому|кем)\b/.test(low) && /\b(написал|написала|создал|создала|изобр[её]л|открыл|родился|родилась|автор|исполнитель|режисс[её]р)\b/.test(low)) intent = 'who';
    if (/\b(когда|в каком году|какого года)\b/.test(low)) intent = 'when';
    if (/\b(высота|глубина|скорость|масса|вес|площадь|население|численность|расстояние|температура|цена|курс|стоимость|объ[её]м|длина|ширина|продолжительность|возраст|мощность|плотность|формула|количество|сколько)\b/.test(low) && intent === 'general') intent = 'howmany';
    if (/\b(зачем|почему)\b/.test(low)) intent = 'why';
    if (/\b(как)\b/.test(low) && /\b(работает|сделать|приготовить|лечить|установить|настроить|выбрать|вычислить|найти|решить)\b/.test(low)) intent = 'how';
    if (/\b(цена|стоимость|курс|погода|новости|сегодня|сейчас|202[4-9])\b/.test(low) && intent === 'general') intent = 'fresh';
    var perms = low.split(' ').filter(function (w) { return w.length > 1 && !STOP_JS[w] && !QUESTION_WORDS[w]; });
    // главные термины: слова, которые несут тему (без вопросительных слов и связок)
    var topic = perms.filter(function (w) { return !/^(это|такое|такой|такая|такие|был|была|было|были|есть|является|находится|живёт|живет|расположен|расположена|известен|известна|означает|значит|называется|называют|открыл|изобрел|изобрёл|написал|написала|создал|создала|родился|родилась|умер|умерла|имеет|имеют|происходит|произошло|произошла|длится|равна|равен|равно|составляет|можно|нужно|скачать|смотреть|онлайн)$/.test(w); });
    if (!topic.length) topic = perms;
    // Фокусная тема для запросов-вопросов: «высота Эвереста» -> «эверест» (для поиска в Википедии)
    var focusTopic = topic.slice();
    var firstTok = focusTopic[0] || '';
    if (focusTopic.length > 1 && /^(высота|глубина|скорость|масса|вес|площадь|население|дата|год|цена|курс|стоимость|длина|возраст|когда|где|кто|что|как|сколько|какой|какая|какое|какие|название|столица)$/.test(firstTok)) {
      focusTopic = focusTopic.slice(1);
    }
    return { raw: q, low: low, intent: intent, perms: perms, topic: topic, focusTopic: focusTopic };
  }

  /* ---------- Утилиты HTML ---------- */
  function decodeEntities(s) {
    return String(s || '')
      .replace(/&#x([0-9a-f]+);/gi, function (m, h) { try { return String.fromCodePoint(parseInt(h, 16)); } catch (e) { return m; } })
      .replace(/&#(\d+);/g, function (m, d) { try { return String.fromCodePoint(parseInt(d, 10)); } catch (e) { return m; } })
      .replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>')
      .replace(/&quot;/g, '"').replace(/&#39;|&apos;/g, "'").replace(/&laquo;/g, '«').replace(/&raquo;/g, '»')
      .replace(/&mdash;/g, '—').replace(/&ndash;/g, '–').replace(/&hellip;/g, '…').replace(/&copy;/g, '©')
      .replace(/&middot;/g, '·');
  }

  function stripTags(html) {
    return decodeEntities(String(html || '').replace(/<(script|style|noscript|template|svg)[\s\S]*?<\/\1>/gi, ' ')
      .replace(/<br\s*\/?>/gi, '\n').replace(/<\/(p|div|li|h[1-6]|tr|section|article)>/gi, '\n')
      .replace(/<[^>]+>/g, ' ')).replace(/[ \t\u00a0]+/g, ' ').replace(/ ?\n ?/g, '\n').replace(/\n{2,}/g, '\n').trim();
  }

  function absUrl(base, href) {
    try { return new URL(href, base).toString(); } catch (e) { return ''; }
  }

  function parseResultsHtml(html, baseUrl, max) {
    var out = [];
    // DuckDuckGo HTML: <a class="result__a" href="...uddg=...">Title</a> ... <a class="result__snippet">Snippet</a>
    var reA = /<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/gi;
    var reSn = /class="result__snippet"[^>]*>([\s\S]*?)<\/(?:a|div|span)>/gi;
    var all = [];
    var m;
    while ((m = reA.exec(html))) all.push(m);
    var snips = [];
    while ((m = reSn.exec(html))) snips.push(decodeEntities(stripTags(m[1])));
    for (var i = 0; i < all.length && i < (max || 10); i++) {
      var href = decodeEntities(all[i][1]).replace(/^\/\//, 'https://');
      var u;
      try {
        var ud = new URL(href, baseUrl).searchParams.get('uddg');
        u = ud ? decodeURIComponent(ud) : href;
      } catch (e) { u = href; }
      if (!/^https?:\/\//i.test(u)) continue;
      out.push({ url: u, title: decodeEntities(stripTags(all[i][2])) || domainOf(u), snippet: snips[i] || '' });
    }
    return out;
  }

  function decodeBingUrl(u) {
    try {
      if (/bing\.com\/ck\/a/i.test(u)) {
        var q = new URL(u).searchParams.get('u') || '';
        if (q.indexOf('a1') === 0) q = q.slice(2);
        q = q.replace(/-/g, '+').replace(/_/g, '/');
        while (q.length % 4) q += '=';
        var dec = '';
        try { dec = atob(q); } catch (e) { dec = ''; }
        try { dec = decodeURIComponent(escape(dec)); } catch (e) { /* уже текст */ }
        if (/^https?:\/\//i.test(dec)) return dec;
      }
    } catch (e) {}
    return String(u || '').replace(/&amp;/g, '&');
  }

  function parseBingHtml(html, baseUrl, max) {
    var out = [];
    var parts = String(html || '').split(/<li[^>]+class="[^"]*\bb_algo\b[^"]*"[^>]*>/i);
    if (parts.length < 2) parts = String(html || '').split(/(?=<h2[^>]*>\s*<a[^>]*href="https:\/\/www\.bing\.com\/ck\/a)/i);
    for (var i = 1; i < parts.length && out.length < (max || 10); i++) {
      var block = parts[i];
      if (block.length > 60000) block = block.slice(0, 60000);
      var m = /<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/i.exec(block);
      if (!m) continue;
      var u = decodeBingUrl(decodeEntities(m[1]));
      if (!/^https?:\/\//i.test(u)) continue;
      var sm = /<p[^>]*>([\s\S]*?)<\/p>/i.exec(block);
      out.push({
        url: u,
        title: decodeEntities(stripTags(m[2])).replace(/\s+/g, ' ').trim() || domainOf(u),
        snippet: sm ? decodeEntities(stripTags(sm[1])).replace(/\s+/g, ' ').trim() : ''
      });
    }
    return out;
  }

  /* ---------- Извлечение содержимого страницы ---------- */
  function extractPage(html, url) {
    var title = '';
    var mt = /<title[^>]*>([\s\S]*?)<\/title>/i.exec(html);
    if (mt) title = decodeEntities(mt[1]).replace(/\s+/g, ' ').trim();
    var og = /<meta[^>]+property=["']og:title["'][^>]+content=["']([^"']+)["']/i.exec(html);
    if (!title && og) title = decodeEntities(og[1]);
    var metaDesc = '';
    var md = /<meta[^>]+name=["']description["'][^>]+content=["']([^"']+)["']/i.exec(html);
    if (md) metaDesc = decodeEntities(md[1]).trim();

    var data = { title: title, description: metaDesc, url: url, blocks: [] };
    // JSON-LD
    try {
      var ldRe = /<script[^>]+type=["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script>/gi;
      var lm;
      while ((lm = ldRe.exec(html))) {
        var raw = lm[1].trim();
        var obj = null;
        try { obj = JSON.parse(raw); } catch (e) { obj = null; }
        if (!obj) continue;
        var list = Array.isArray(obj) ? obj : [obj];
        for (var li = 0; li < list.length; li++) {
          var it = list[li];
          if (!it || typeof it !== 'object') continue;
          var type = String(it['@type'] || '');
          if (it.headline || it.name) data.blocks.push({ kind: 'ld', text: String(it.headline || it.name || '') });
          if (it.description) data.blocks.push({ kind: 'ld', text: String(it.description) });
          if (it.abstract) data.blocks.push({ kind: 'ld', text: String(it.abstract) });
          if (it.text) data.blocks.push({ kind: 'ld', text: String(it.text).slice(0, 600) });
          if (it.articleBody) data.blocks.push({ kind: 'ld', text: String(it.articleBody).slice(0, 1200) });
          if (it.datePublished) data.blocks.push({ kind: 'ld', text: 'Дата публикации: ' + String(it.datePublished) });
          void type;
        }
      }
    } catch (e) { /* ignore */ }

    var body = html.replace(/<head[\s\S]*?<\/head>/i, ' ').replace(/<(script|style|noscript|template|svg|nav|footer|header|form|aside|iframe)[^>]*>[\s\S]*?<\/\1>/gi, ' ');
    body = body.replace(/<(sup|span)[^>]*class=["'][^"']*reference[^"']*["'][^>]*>[\s\S]*?<\/\1>/gi, ' ').replace(/<ol[^>]*class=["'][^"']*references[^"']*["'][^>]*>[\s\S]*?<\/ol>/gi, ' ');
    // Заголовки
    var hRe = /<h([1-3])[^>]*>([\s\S]*?)<\/h\1>/gi;
    var hm;
    while ((hm = hRe.exec(body))) {
      var ht = decodeEntities(stripTags(hm[2])).replace(/\s+/g, ' ').trim();
      if (ht.length > 2) data.blocks.push({ kind: 'h' + hm[1], text: ht });
    }
    // Абзацы и списки
    var pRe = /<(p|li|blockquote|dd|td|figcaption)[^>]*>([\s\S]*?)<\/\1>/gi;
    var pm;
    var count = 0;
    while ((pm = pRe.exec(body)) && count < 120) {
      var pt = decodeEntities(stripTags(pm[2])).replace(/\s+/g, ' ').trim();
      if (pt.length >= 35 && pt.length <= 1200 && /\s/.test(pt)) {
        data.blocks.push({ kind: pm[1].toLowerCase() === 'li' ? 'li' : 'p', text: pt });
        count++;
      }
    }
    // Если абзацев мало — разбиваем текст целиком
    if (count < 4) {
      var all = stripTags(body);
      var parts = all.split(/(?<=[.!?])\s+/);
      for (var i = 0; i < parts.length && i < 80; i++) {
        var t = parts[i].replace(/\s+/g, ' ').trim();
        if (t.length >= 45 && t.length <= 900) data.blocks.push({ kind: 'p', text: t });
      }
    }
    return data;
  }

  /* ---------- Оценка утверждений ---------- */
  var FACT_CUES = /(\d[\d\s]*(?:[.,]\d+)?\s*(?:%|°|км|м|мм|см|кг|г|мг|мл|л|ч|мин|сек|лет|года|год|веке|века|руб|₽|\$|€|млрд|млн|тыс|вариант|раз|человек|жител)|—\s*это|называется|является|представляет собой|расположен|находится|родился|умер|основан|построен|открыт|изобрёл|изобрел|написал|создал|составляет|равна|равен|равно)/i;

  function firstTermIndex(qa, low) {
    var best = -1;
    for (var i = 0; i < qa.topic.length; i++) {
        var t = qa.topic[i];
        if (t.length < 3) continue;
        var st = stem(t);
        var idx = low.indexOf(st);
        if (idx >= 0 && (best < 0 || idx < best)) best = idx;
    }
    return best;
  }

  function sentenceScore(qa, text, blockKind, trust, extraBoost) {
    var tt = tokens(text);
    if (tt.length < 5) return 0;
    var qn = qa.topic.length || 1;
    var hits = 0, firstHits = 0;
    for (var i = 0; i < qa.topic.length; i++) {
      if (tokenMatch(qa.topic[i], tt)) { hits++; if (i === 0) firstHits++; }
    }
    var coverage = hits / qn;
    if (coverage < 0.34) return 0;
    var low = text.toLowerCase();
    var score = coverage * 1.0 + (hits === qn ? 0.3 : 0) + firstHits * 0.08;

    // Определение: фраза выглядит как «X — это Y», «X — Y», «X (…) — Y», «X называется Y»
    var defRe = /^[^.!?]{2,150}(?:\s+\([^)]{0,140}\))?\s*(?:—|–|:|-)\s*(?:это\s+|это\s+есть\s+)?[^.!?]{8,}/;
    var dm = defRe.exec(text);
    var isDef = false;
    if (dm && coverage >= 0.75) {
      var dashPos = text.search(/\s(?:—|–)\s|:\s/);
      var leftPart = dashPos > 0 ? text.slice(0, dashPos) : '';
      var rightPart = dashPos > 0 ? text.slice(dashPos) : text;
      var leftToks = tokens(leftPart);
      var rightToks = tokens(rightPart);
      var leftHit = 0, rightHit = 0;
      for (var li = 0; li < qa.topic.length; li++) {
        if (tokenMatch(qa.topic[li], leftToks)) leftHit++;
        if (tokenMatch(qa.topic[li], rightToks)) rightHit++;
      }
      if (leftPart.length >= 2 && leftPart.length <= 110 && (leftHit >= 1 || rightHit === qa.topic.length)) isDef = true;
      // «является» — только если это определение, а не пассив в середине текста
      var subj = tokens(leftPart);
      if (!isDef && subj.length <= 4 && leftHit >= 1 && /\s(?:является|представляет собой|называется)\s/.test(text) && text.length < 360) isDef = true;
    }
    if (!isDef) {
      // подлежащее в начале: «Канберра ... является столицей», «Столица Австралии — ...»
      isDef = /^[А-ЯA-ZЁ][^.!?]{2,90}\s+(?:является|представляет собой|называется|называют)\s+/i.test(text) && coverage >= 0.75;
    }
    if (isDef) {
      score += 0.8;
      // первое слово — тема запроса?
      var first = tokens(qa.topic[0] || '')[0] || '';
      if (first && low.indexOf(stem(first)) >= 0 && low.indexOf(stem(first)) <= 2) score += 0.25;
    }
    if (/^\S+\s*(?:—|-|–)\s*это\s+не\s+/.test(text)) score -= 0.4;
    // Ответ на вопрос «сколько/значение»: число рядом с термином
    if (qa.intent === 'howmany' || qa.intent === 'when' || qa.intent === 'fresh') {
      if (/\d/.test(text)) score += 0.55;
      if (/\b\d[\d\s]{0,9}(?:[.,]\d+)?\s*(?:км\/с|м\/с|м\/ч|км|м|млн|млрд|тыс|лет|год|г\.|года|век|в\.|руб|₽|\$|€|°|%|чел|жител)/i.test(text)) score += 0.3;
      if (/\b(19|20)\d{2}\b/.test(text)) score += qa.intent === 'when' ? 0.25 : 0.1;
      // мера (высота/скорость/…) — в одном предложении с числом
      var metricBase = qa.topic[0] ? stem(qa.topic[0]) : '';
      if (metricBase && low.indexOf(metricBase) >= 0 && /\d/.test(text)) score += 0.2;
    }
    if (qa.intent === 'why' && /(потому что|так как|поскольку|причина|из-за|поэтому|в результате)/i.test(text)) score += 0.35;
    if (qa.intent === 'who' && /\b(автор|написал|создал|родился|был|была)\b/i.test(text) && /\b(19|20)\d{2}\b/.test(text)) score += 0.15;
    if (FACT_CUES.test(text)) score += 0.12;

    // Явные штрафы
    if (text.length < 40) score -= 0.35;
    if (text.length > 600) score -= 0.25;
    if (isDef && text.length > 420) score -= 0.15;
    if (text.indexOf('[ ') >= 0 || /\[\d+\]|\[\s*\d+\s*\]/.test(text)) score -= 0.2;         // сноски
    if (/править\s*\|\s*править код|\[\s*править\s*\]|Сюжет\s*\[|Книги:\s*«/.test(text)) score -= 1.2;   // вики-разметка разделов
    if (/<|<\/|&lt;|\{\s*"|"\s*:|\[\[|^\s*\{/.test(text)) score -= 0.5;                    // обрывки разметки/JSON
    if (/^\(?\s*[a-zа-яё]+\s+[^)]{0,25}\)\s*[,.\-]?$/i.test(text) || /\(.*?\b(англ|нем|фр|лат|греч|яп)\.\)/i.test(text) && text.length < 120) score -= 0.15;
    if (isDef && qa.topic[0] && /^[A-ZА-Я]/.test(text)) {
      var ft = stem((tokens(qa.topic[0])[0] || ''));
      var startWord = stem((tokens(text)[0] || ''));
      if (ft && startWord && ft === startWord) score += 0.12;
    }
    if (text.length > 80 && text.length < 330 && isDef) score += 0.1;
    if (text.length > 80 && text.length < 330) score += 0.05;
    if (/(cookie|подпис|реклам|жми|нажми|главная|меню|вход|регистрац)/i.test(text)) score -= 0.25;
    if (blockKind === 'h1' || blockKind === 'h2') score -= 0.08;
    if (blockKind === 'p') score += 0.04;
    score += (trust - 0.6) * 0.35;
    score += (extraBoost || 0);
    return Math.max(0, score);
  }

  /* ---------- Текстовое резюме без сети (когда страницы не загрузились) ---------- */
  function summarizeFromSnippets(qa, results) {
    var best = results[0];
    var parts = [];
    for (var i = 0; i < results.length && parts.length < 3; i++) {
      var sn = cleanSentence(results[i].snippet || '');
      if (sn && sn.length > 30 && parts.indexOf(sn) < 0) parts.push(sn);
    }
    var text = parts.join(' ');
    if (!text) text = 'Найдено ресурсов по запросу: ' + results.length + '. Откройте источник, чтобы прочитать подробности.';
    return text;
  }

  function cleanSentence(s) {
    return String(s || '').replace(/\s+/g, ' ').replace(/^[\-–—•·\s]+/, '').trim();
  }

  function splitSentences(text) {
    var out = [];
    var src = String(text || '');
    // не разрываем инициалы, сокращения и обозначения вроде «англ.», «др.-греч.», «т. е.»
    var protectedText = src
      .replace(/([А-ЯA-Z])\.(?=\s?[А-ЯA-Z])\s?/g, '$1 ')
      .replace(/\b([А-ЯA-Z])\.(?=\s?[А-ЯA-Z])/g, '$1\u0001')
      .replace(/(^|\s)(англ|рус|нем|фр|исп|итал|лат|греч|др\.-греч|яп|кит|араб|укр|бел|польск|швед|норв|фин|тур|перс|санскр|иврит)\.\s/gi, '$1$2\u0001 ')
      .replace(/(^|\s)(см|ср|напр|ок|гг|вв|т|т\.\s?е|т\.\s?д|т\.\s?п|им|ул|д|кв|стр|рис|табл|гл|изд|ред|пер|соч|пгт|обл|р-н|миф|энцикл|лит|биол|хим|физ|мат|мед|тех|проф|акад|проф|etc|e\.g|i\.e|vs|fig|no|vol|pp)\.\s/gi, '$1$2\u0001 ')
      .replace(/\b([А-ЯA-Z])\.\s?(?=[А-ЯA-Z][а-яa-z])/g, '$1\u0001');
    var parts = protectedText.split(/(?<=[.!?…])\s+(?=[«"(А-ЯA-Z0-9Ё])/);
    for (var i = 0; i < parts.length; i++) {
      var t = parts[i].replace(/\u0001/g, '.').replace(/\.\u0001/g, '.').replace(/\u0001/g, ' ').replace(/\s+/g, ' ').trim();
      if (t.length >= 30 && t.length <= 700 && !/[\[\{]$|^[\]\)},;]|\}\}'\)|}}|\]:\{|"\s*:\s*"/.test(t)) out.push(t);
    }
    return out;
  }

  /* ---------- Википедия: чистый текст через API ---------- */
  function wikiApiUrl(pageUrl) {
    try {
      var u = new URL(pageUrl);
      if (!/(^|\.)wikipedia\.org$/.test(u.hostname)) return '';
      var m = /^\/wiki\/(.+)$/.exec(u.pathname);
      if (!m) return '';
      var title = decodeURIComponent(m[1]).replace(/_/g, ' ');
      return 'https://' + u.hostname + '/w/api.php?action=query&prop=extracts&explaintext=1&exsectionformat=plain&redirects=1&format=json&origin=*&titles=' + encodeURIComponent(title);
    } catch (e) { return ''; }
  }

  function pageFromWikiJson(body, fallbackTitle, url) {
    try {
      var j = JSON.parse(body);
      var pages = (j && j.query && j.query.pages) || {};
      var keys = Object.keys(pages);
      if (!keys.length) return null;
      var pg = pages[keys[0]];
      var ext = pg && pg.extract ? String(pg.extract) : '';
      if (!ext || ext.length < 40) return null;
      var paras = ext.split(/\n{2,}/).map(function (p) { return p.replace(/\s+/g, ' ').trim(); }).filter(function (p) { return p.length > 0; });
      var blocks = [];
      paras.slice(0, 60).forEach(function (p) {
        if (/^=+[^=]+=+$/.test(p)) blocks.push({ kind: 'h2', text: p.replace(/^=+|\s*=+$/g, '').trim() });
        else blocks.push({ kind: 'p', text: p });
      });
      return { title: pg.title || fallbackTitle || '', description: paras[1] || '', url: url, blocks: blocks };
    } catch (e) { return null; }
  }

  /* ---------- Поисковые запросы ---------- */
  function buildQueries(qa) {
    var topic = qa.topic.join(' ');
    var wikiQuery = topic || qa.low;
    var list = [];
    function enc(x) { return encodeURIComponent(x); }
    var wiki = 'https://ru.wikipedia.org/w/api.php?action=opensearch&limit=5&namespace=0&format=json&origin=*&search=';
    list.push({ url: 'https://html.duckduckgo.com/html/?q=' + enc(wikiQuery), kind: 'ddg' });
    list.push({ url: 'https://www.bing.com/search?q=' + enc(wikiQuery) + '&setlang=ru', kind: 'bing' });
    list.push({ url: wiki + enc(wikiQuery), kind: 'wikipedia-opensearch' });
    var stems = qa.topic.map(function (w) { return stem(w); }).join(' ').trim();
    if (stems && stems !== wikiQuery) list.push({ url: wiki + enc(stems), kind: 'wikipedia-opensearch' });
    if (qa.topic.length > 1) {
      var tail = qa.topic.slice(1).map(function (w) { return stem(w); }).join(' ').trim();
      if (tail.length >= 3 && tail !== wikiQuery && tail !== stems) list.push({ url: wiki + enc(tail), kind: 'wikipedia-opensearch' });
    }
    list.push({ url: 'https://ru.wikipedia.org/w/api.php?action=query&list=search&srlimit=5&format=json&origin=*&srsearch=' + enc(wikiQuery), kind: 'wikipedia-search' });
    if (stems && stems !== wikiQuery) list.push({ url: 'https://ru.wikipedia.org/w/api.php?action=query&list=search&srlimit=5&format=json&origin=*&srsearch=' + enc(stems), kind: 'wikipedia-search' });
    if (qa.topic.length > 1) {
      var tail2 = qa.topic.slice(1).map(function (w) { return stem(w); }).join(' ').trim();
      if (tail2.length >= 3 && tail2 !== wikiQuery && tail2 !== stems) list.push({ url: 'https://ru.wikipedia.org/w/api.php?action=query&list=search&srlimit=4&format=json&origin=*&srsearch=' + enc(tail2), kind: 'wikipedia-search' });
    }
    list.push({ url: 'https://api.duckduckgo.com/?format=json&no_html=1&skip_disambig=1&q=' + enc(wikiQuery), kind: 'ddg-ia' });
    return list;
  }

  /* ---------- Полный цикл поиска ---------- */
  function search(query, opts) {
    opts = opts || {};
    var qa = analyzeQuery(query);
    var log = opts.onEvent || function () {};
    var started = Date.now();
    var state = { qa: qa, results: [], pages: [], candidates: [], sources: [], queries: [], pagesLoaded: 0, pagesFailed: 0 };

    return new Promise(function (resolve) {
      if (!window.Astra || typeof window.Astra.fetchUrl !== 'function') {
        resolve({ ok: false, error: 'Сетевая подсистема недоступна', qa: qa, results: [], sources: [], answer: null });
        return;
      }
      function getRaw(url, timeout, maxBytes) {
        var req = { url: url, timeout: timeout || 9000, maxBytes: maxBytes || 900000 };
        return window.Astra.fetchUrl(req).then(function (r) {
          if (r && r.ok) return r;
          // одна повторная попытка при сетевом сбое (не HTTP-ошибке)
          if (r && r.status === 0) {
            return new Promise(function (res) { setTimeout(res, 350); }).then(function () {
              return window.Astra.fetchUrl(req);
            });
          }
          return r;
        }).catch(function () {
          return new Promise(function (res) { setTimeout(res, 350); }).then(function () {
            return window.Astra.fetchUrl(req);
          }).catch(function () { return { ok: false, status: 0, url: url, finalUrl: url, body: '', error: 'network' }; });
        });
      }
      function getJson(url, timeout, maxBytes) {
        return getRaw(url, timeout, maxBytes).then(function (r) {
          if (!r || !r.ok || !r.body) return null;
          try { return JSON.parse(r.body); } catch (e) { return null; }
        });
      }

      log({ stage: 'queries', text: 'Формирую поисковые запросы…' });
      var queries = buildQueries(qa);
      state.queries = queries.map(function (q) { return q.kind; });

      var searchTasks = queries.map(function (qu) {
        return getRaw(qu.url, 9000, 900000).then(function (res) {
          if (!res || !res.ok) { state.pagesFailed++; return []; }
          try {
            if (qu.kind === 'ddg') return parseResultsHtml(res.body, res.finalUrl || qu.url, 10).map(function (x) { x._from = 'ddg'; return x; });
            if (qu.kind === 'bing') return parseBingHtml(res.body, res.finalUrl || qu.url, 10).map(function (x) { x._from = 'bing'; return x; });
            if (qu.kind === 'wikipedia-opensearch') {
              var arr = JSON.parse(res.body);
              var out = [];
              if (Array.isArray(arr) && Array.isArray(arr[1])) {
                for (var i = 0; i < arr[1].length; i++) {
                  out.push({
                    title: arr[1][i],
                    snippet: (arr[2] && arr[2][i]) || '',
                    url: 'https://ru.wikipedia.org/wiki/' + encodeURIComponent(String(arr[1][i]).replace(/ /g, '_'))
                  });
                }
              }
              return out;
            }
            if (qu.kind === 'wikipedia-search') {
              var obj = JSON.parse(res.body);
              var sr = (obj && obj.query && obj.query.search) || [];
              var r2 = [];
              for (var j = 0; j < sr.length; j++) {
                var title = sr[j].title || '';
                r2.push({
                  title: title,
                  snippet: String(sr[j].snippet || '').replace(/<[^>]+>/g, '').replace(/&quot;/g, '"'),
                  url: 'https://ru.wikipedia.org/wiki/' + encodeURIComponent(title.replace(/ /g, '_')),
                  fromWikiSearch: true
                });
              }
              return r2;
            }
            if (qu.kind === 'ddg-ia') {
              var ia = JSON.parse(res.body);
              if (ia && (ia.AbstractText || ia.Heading)) {
                state.iaAbstract = ia.AbstractText || '';
                state.iaAnswer = ia.Answer || '';
                state.iaAbstractUrl = ia.AbstractURL || '';
                if (ia.AbstractText) {
                  return [{ title: ia.Heading || (qa.topic[0] || qa.raw), snippet: ia.AbstractText, url: ia.AbstractURL || '', abstract: true }];
                }
              }
              return [];
            }
          } catch (e) { return []; }
          return [];
        }).catch(function () { return []; });
      });

      Promise.all(searchTasks).then(function (lists) {
        var found = [];
        lists.forEach(function (l) { if (Array.isArray(l)) l.forEach(function (p) { found.push(p); }); });
        var seen = {};
        var unique = [];
        found.forEach(function (p) {
          if (p && p._from === 'ddg') p.fromDdg = true;
          if (!p || !p.url) {
            if (p && p.abstract && p.snippet) {
              unique.push({ title: p.title || 'DuckDuckGo', snippet: p.snippet, url: p.url || 'https://duckduckgo.com/?q=' + encodeURIComponent(qa.raw), abstract: true });
            }
            return;
          }
          var u = p.url.split('#')[0];
          if (seen[u]) return;
          if (/duckduckgo\.com\/l\/|google\.com\/search|bing\.com\/search|wikipedia\.org\/w\/api\.php/.test(u)) return;
          if (!/^https?:\/\//i.test(u)) return;
          seen[u] = true;
          unique.push(p);
        });

        // Википедия дополнительно, если её нет среди результатов
        var hasWiki = unique.some(function (p) { return /wikipedia\.org/.test(p.url); });
        var wikiExtra = hasWiki ? Promise.resolve([]) : getJson(
          'https://ru.wikipedia.org/w/api.php?action=opensearch&limit=3&namespace=0&format=json&origin=*&search=' + encodeURIComponent(qa.topic.join(' ')), 6000, 200000
        ).then(function (a) {
          var out = [];
          if (Array.isArray(a) && Array.isArray(a[1])) {
            for (var i = 0; i < a[1].length; i++) {
              var u = 'https://ru.wikipedia.org/wiki/' + encodeURIComponent(String(a[1][i]).replace(/ /g, '_'));
              if (!seen[u]) {
                seen[u] = true;
                out.push({ title: a[1][i], snippet: (a[2] && a[2][i]) || '', url: u });
              }
            }
          }
          return out;
        }).catch(function () { return []; });

        return wikiExtra.then(function (extra) {
          unique = unique.concat(extra);
          // Нейросетевое ранжирование результатов (AstraRanker) + эвристики выдачи
          unique.forEach(function (p) {
            p.netScore = rankScore(qa.low, p.title || '', p.snippet || '', p.snippet || '', p.url || '');
            var tt = tokens((p.title || '') + ' ' + (p.snippet || ''));
            var cov = 0;
            for (var i = 0; i < qa.topic.length; i++) { if (tokenMatch(qa.topic[i], tt)) cov++; }
            p.cov = qa.topic.length ? cov / qa.topic.length : 0;
            p.titleAff = titleAffinity(qa, p.title || '');
            var hasNum = /\d/.test((p.snippet || '') + ' ' + (p.title || '')) ? 1 : 0;
            p.preScore = p.netScore * 1.25 + p.cov * 0.5 + domainTrust(p.url || '') * 0.22
              + ((p.snippet || '').length > 50 ? 0.12 : 0) + (p.abstract ? 0.1 : 0) + p.titleAff * 0.8
              + (p.fromWikiSearch ? 0.25 : 0) + (qa.intent === 'howmany' || qa.intent === 'when' || qa.intent === 'fresh' ? hasNum * 0.5 : 0)
              + (p.fromDdg ? 0.45 : 0);
          });
          unique.forEach(function (p) {
            p.netScore = rankScore(qa.low, p.title || '', p.snippet || '', p.snippet || '', p.url || '');
          });
          unique.sort(function (a, b) {
            var ac = /wikipedia\.org/.test(a.url) && a.titleAff >= 0.45 ? 2 : (/wikipedia\.org/.test(a.url) ? 1 : (a.fromDdg ? 1 : 0));
            var bc = /wikipedia\.org/.test(b.url) && b.titleAff >= 0.45 ? 2 : (/wikipedia\.org/.test(b.url) ? 1 : (b.fromDdg ? 1 : 0));
            if (ac !== bc) return bc - ac;
            return b.preScore - a.preScore;
          });
          state.results = unique;

          log({ stage: 'ranking', text: 'AstraRanker оценил ' + unique.length + ' результатов' });
          state.features = state.queries;
          if (!unique.length) {
            resolve({ ok: false, error: 'Поиск не дал результатов', qa: qa, results: [], sources: [], answer: null, tookMs: Date.now() - started });
            return;
          }

          var readList = unique.slice(0, 5);
          log({ stage: 'reading', text: 'Читаю страницы: ' + readList.length + '…' });
          var pageTasks = readList.map(function (p) {
            var wapi = wikiApiUrl(p.url);
            var fetchPage = wapi
              ? getRaw(wapi, 8000, 1500000).then(function (res) {
                  if (res && res.ok && res.body) {
                    var wx = pageFromWikiJson(res.body, p.title, p.url);
                    if (wx) return { ex: wx };
                  }
                  return getRaw(p.url, 8000, 1200000).then(function (r2) { return { html: r2 && r2.ok ? r2.body : '' }; });
                })
              : getRaw(p.url, 8000, 1200000).then(function (res) { return { html: res && res.ok ? res.body : '' }; });
            return fetchPage.then(function (got) {
              var ex = got.ex || (got.html ? extractPage(got.html, p.url) : null);
              if (!ex || !ex.blocks || !ex.blocks.length) { state.pagesFailed++; return null; }
              var pageText = ex.blocks.map(function (b) { return b.text; }).join(' ').slice(0, 8000);
              p.page = ex;
              p.netPageScore = rankScore(qa.low, ex.title || p.title || '', ex.description || p.snippet || '', pageText, p.url);
              var pageTitle = ex.title || p.title || '';
              var aff = Math.max(p.titleAff || 0, titleAffinity(qa, pageTitle));
              p.titleAff = aff;
              var isWikiPage = !!wapi || /wikipedia\.org/.test(p.url);
              if (isWikiPage) {
                p.titleAffExact = aff >= 0.45 ? 1 : aff;
                p.profile = 'wiki';
              } else {
                p.titleAffExact = 0.62;   // страница из топа поисковой выдачи (уже релевантна)
                p.profile = 'web';
              }
              state.pagesLoaded++;
              // Кандидатные предложения из блоков
              var blocks = ex.blocks;
              var candidates = [];
              var seenBlocks = 0;
              for (var i = 0; i < blocks.length && i < 40; i++) {
                var b = blocks[i];
                if (b.kind === 'h1' || b.kind === 'h2') continue;
                var leadBoost = seenBlocks === 0 ? 0.12 : 0;
                if (seenBlocks >= 12) break;
                seenBlocks++;
                var sents = splitSentences(b.text);
                for (var s = 0; s < sents.length; s++) {
                  var sc = sentenceScore(qa, sents[s], b.kind, domainTrust(p.url), 0) + leadBoost * (s === 0 ? 1 : 0.3);
                  if (sc > 0.3) candidates.push({ text: sents[s], score: sc });
                }
              }
              candidates.sort(function (a, b2) { return b2.score - a.score; });
              var profBoost = (p.profile === 'wiki' ? (aff >= 0.45 ? 1.12 : 0.45) : 0.55);
              candidates.slice(0, 4).forEach(function (c) {
                state.candidates.push({
                  text: c.text, score: c.score + 0.05 * domainTrust(p.url) + p.preScore * 0.03 + profBoost,
                  url: p.url, title: pageTitle || domainOf(p.url), host: domainOf(p.url), from: p
                });
              });
              if (p.snippet && p.snippet.length > 40 && !p.abstract) {
                var sc2 = sentenceScore(qa, cleanSentence(p.snippet), 'p', domainTrust(p.url), -0.1) + profBoost * 0.5;
                if (sc2 > 0.25) {
                  state.candidates.push({
                    text: cleanSentence(p.snippet), score: sc2, url: p.url,
                    title: pageTitle || domainOf(p.url), host: domainOf(p.url), from: p
                  });
                }
              }
              return p;
            }).catch(function () { state.pagesFailed++; return null; });
          });

          return Promise.all(pageTasks).then(function () {
            log({ stage: 'composing', text: 'Собираю ответ…' });
            var composed = composeAnswer(state);
            try { window.AstraAI._debug.lastSearch = state; } catch (e) {}
            resolve({
              ok: true, qa: qa, answer: composed, sources: state.sources, results: state.results.slice(0, 8),
              tookMs: Date.now() - started,
              stats: {
                queries: state.queries.length, pagesLoaded: state.pagesLoaded, pagesFailed: state.pagesFailed,
                candidates: state.candidates.length, results: state.results.length
              }
            });
          });
        });
      }).catch(function (e) {
        resolve({ ok: false, error: (e && e.message) || 'Ошибка поиска', qa: qa, results: [], sources: [], answer: null, tookMs: Date.now() - started });
      });
    });
  }

  function candidateScore(qa, text, blockKind, trust) {
    return sentenceScore(qa, text, blockKind, trust, 0);
  }

  /* ---------- Сборка ответа ---------- */
  function composeAnswer(state) {
    var qa = state.qa;
    var cands = state.candidates.slice();
    if (!cands.length && state.results.length) {
      state.results.slice(0, 5).forEach(function (p) {
        var txt = cleanSentence(p.snippet || '');
        if (txt.length > 40) cands.push({ text: txt, score: 0.3 + (p.preScore || 0) * 0.2, url: p.url, title: p.title, host: domainOf(p.url) });
      });
    }
    if (state.iaAbstract) {
      var iaTxt = cleanSentence(state.iaAbstract);
      if (iaTxt.length > 30) cands.push({ text: iaTxt, score: 0.95, url: state.iaAbstractUrl || '', title: 'DuckDuckGo Instant Answer', host: 'duckduckgo.com' });
    }
    // Уникальность
    var seenText = {};
    cands = cands.filter(function (c) {
      var key = c.text.toLowerCase().replace(/[^а-яёa-z0-9]+/g, ' ').slice(0, 80);
      if (seenText[key]) return false;
      seenText[key] = true;
      return true;
    });
    cands.forEach(function (c) {
      if (/^\S+\s*(?:—|-|–)\s*это\s+не\s+/.test(c.text)) c.score -= 0.6;
      if (/Источник\s*—\s*https?:|Категории\s*:|oldid=/.test(c.text)) c.score -= 1.5;
      if (c.text.length < 50) c.score -= 0.15;
    });
    cands.sort(function (a, b) { return b.score - a.score; });
    var chosen = [];
    var usedUrls = {};
    for (var i = 0; i < cands.length && chosen.length < 4; i++) {
      var c = cands[i];
      if (usedUrls[c.url] && chosen.length >= 2) continue;
      var dup = false;
      for (var j = 0; j < chosen.length; j++) {
        if (qSim(c.text, chosen[j].text) > 0.55) { dup = true; break; }
      }
      if (dup) continue;
      chosen.push(c);
      usedUrls[c.url] = (usedUrls[c.url] || 0) + 1;
    }
    if (!chosen.length) {
      chosen.push({ text: 'По запросу найдено ' + state.results.length + ' источников — откройте их ниже.', score: 0, url: '', title: '', host: '' });
    }
    // Определение — первым
    var defIdx = -1;
    for (var d = 0; d < chosen.length; d++) {
      if (/(—|–|-)\s*(это|называется|называют|является|представляет собой)/.test(chosen[d].text) || /^[^.]{2,60}\s+(—|–|-)\s+/.test(chosen[d].text)) { defIdx = d; break; }
    }
    if (defIdx > 0) { var tmp = chosen[0]; chosen[0] = chosen[defIdx]; chosen[defIdx] = tmp; }
    if (qa.intent === 'howmany' || qa.intent === 'fresh' || qa.intent === 'when') {
      var numIdx = -1;
      for (var ni = 0; ni < chosen.length; ni++) {
        var tx = chosen[ni].text;
        if (/\d/.test(tx) && /(\d\s*(?:км\/с|м\/с|м\/ч|км|мм|см|м|кг|г|млн|млрд|тыс|лет|год|век|руб|₽|\$|€|°|%|чел|жител)|\b(?:19|20)\d{2}\b)/i.test(tx)) { numIdx = ni; break; }
      }
      if (numIdx > 0) { var tn = chosen[0]; chosen[0] = chosen[numIdx]; chosen[numIdx] = tn; }
    }
    var paragraphs = [];
    var cur = '';
    chosen.forEach(function (c, idx) {
      var s = c.text.replace(/\s+/g, ' ').trim();
      if (!/[.!?…]$/.test(s)) s += '.';
      cur += (cur ? ' ' : '') + s;
      if (cur.length > 280 || idx === chosen.length - 1) { paragraphs.push(cur); cur = ''; }
    });
    // Источники
    var srcMap = {};
    var sources = [];
    function addSource(url, title, host) {
      if (!url || srcMap[url]) return;
      srcMap[url] = true;
      sources.push({ url: url, title: title || host || url, host: host || domainOf(url) });
    }
    chosen.forEach(function (c) { addSource(c.url, c.title, c.host); });
    state.results.slice(0, 6).forEach(function (p) { addSource(p.url, p.title, domainOf(p.url)); });
    state.sources = sources.slice(0, 6);
    return { paragraphs: paragraphs, intro: buildIntro(qa), sources: state.sources, intent: qa.intent };
  }

  function buildIntro(qa) {
    var t = qa.topic.join(' ') || qa.raw;
    if (qa.intent === 'who') return 'Кто: ' + t;
    if (qa.intent === 'where') return 'Где: ' + t;
    if (qa.intent === 'when') return 'Когда: ' + t;
    if (qa.intent === 'howmany') return 'Сколько / значение: ' + t;
    if (qa.intent === 'why') return 'Почему: ' + t;
    if (qa.intent === 'how') return 'Как: ' + t;
    if (qa.intent === 'what') return 'Что такое «' + t + '»';
    return t;
  }

  function qSim(a, b) {
    var ta = tokens(a), tb = tokens(b);
    if (!ta.length || !tb.length) return 0;
    var set = {};
    tb.forEach(function (w) { set[stem(w)] = true; });
    var inter = 0;
    ta.forEach(function (w) { if (set[stem(w)]) inter++; });
    return inter / Math.max(ta.length, tb.length);
  }

  window.AstraAI = {
    model: MODEL,
    rankNet: rankNet,
    featuresFor: featuresFor,
    rankScore: rankScore,
    analyzeQuery: analyzeQuery,
    extractPage: extractPage,
    parseResultsHtml: parseResultsHtml,
    search: search,
    _debug: { tokens: tokens, stem: stem, sentenceScore: sentenceScore, splitSentences: splitSentences, domainTrust: domainTrust }
  };
})();
