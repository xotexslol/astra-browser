# -*- coding: utf-8 -*-
"""Обучение собственной нейросети «Астра-Ранкер» (AstraRanker).

Модель — двухслойная нейросеть (MLP 17 -> 12 -> 1, tanh на скрытом слое):
на входе 17 признаков документа относительно поискового запроса (совпадение слов
в заголовке/сниппете/тексте/URL, покрытие запроса, плотность, авторитетность
источника, совпадение фразы и др.), на выходе скор релевантности 0..1.

Данные собираются из открытых источников (Википедия и другие страницы), обучаются
случайной мини-батч-градиентной оптимизацией с L2-регуляризацией, веса сохраняются
в shared/ui/js/ai-ranker.js (используется движком Astra AI на ПК и Android).

Запуск:  python tools/train_ranker.py [--samples 240] [--epochs 40]
"""
import argparse
import html as html_lib
import json
import math
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT_JS = os.path.join(ROOT, "shared", "ui", "js", "ai-ranker.js")
OUT_JSON = os.path.join(ROOT, "tools", "ranker_model.json")

UA = "AstraBrowser/1.0 (ranker training; https://github.com/xotexslol/astra-browser)"
STOP = set("""
и в во не что он на я с со как а то все она так его но да ты к у же вы за бы по только ее мне было вот от меня
еще нет о из ему теперь когда даже ну вдруг ли если уже или ни быть был него до вас нибудь опять уж вам ведь там
потом себя ничего ей может они тут где есть надо ней для мы тебя их чем была сам чтоб без будто чего раз тоже
себе под будет ж тогда кто этот того потому этого какой совсем ним здесь эту сказать всех никогда сегодня можно
при наконец два об другой хоть после над больше тот через эти нас про всего них какая много разве скажет
трех эту моя впрочем хорошо свою этой перед иногда лучше чуть том нельзя такой им более всегда конечно всю
между это для как по его её их или если ли то же этот эта это эти того тому тем чем кем
a an the and or but if then else of in on at to for from by with as is are was were be been being it its this
that these those he she they we you i me his her their our your my not no yes do does did done have has had
will would can could should may might must about into over under again more most other some such only own same
than too very just so also what which who whom when where why how there here all any both each few
""".split())

SOURCE_TRUST = {
    "wikipedia.org": 1.00, "ru.wikipedia.org": 1.00, "en.wikipedia.org": 1.00,
    "gov.ru": 0.96, "cbr.ru": 0.96, "kremlin.ru": 0.95, "mozygov.ru": 0.95,
    "who.int": 0.95, "un.org": 0.95, "nasa.gov": 0.95, "researchgate.net": 0.90,
    "habr.com": 0.90, "arxiv.org": 0.91, "github.com": 0.90, "python.org": 0.91,
    "docs.python.org": 0.92, "microsoft.com": 0.90, "learn.microsoft.com": 0.92,
    "developer.mozilla.org": 0.92, "stackoverflow.com": 0.89, "bbc.com": 0.88,
    "ria.ru": 0.84, "tass.ru": 0.86, "lenta.ru": 0.80, "rbc.ru": 0.84,
    "yandex.ru": 0.80, "mail.ru": 0.76, "youtube.com": 0.78, "reddit.com": 0.74,
    "pikabu.ru": 0.70, "dzen.ru": 0.68, "vk.com": 0.72, "blogspot.com": 0.55,
    "meduza.io": 0.82, "svoboda.org": 0.80, "nytimes.com": 0.87, "theguardian.com": 0.87,
    "reuters.com": 0.90, "bloomberg.com": 0.89, "forbes.com": 0.84, "nature.com": 0.96,
    "sciencedirect.com": 0.93, "britannica.com": 0.94, "wiktionary.org": 0.90,
}

# Каталог для генерации обучающих запросов (явления, персоналии, места)
CATALOG = [
    ("фотосинтез", "ru", "Фотосинтез — процесс преобразования энергии света в химическую энергию органических веществ зелёными растениями."),
    ("гравитация", "ru", "Гравитация — фундаментальное взаимодействие, из-за которого тела притягиваются друг к другу."),
    ("чёрная дыра", "ru", "Чёрная дыра — область пространства-времени с таким сильным притяжением, что покинуть её не может даже свет."),
    ("Великая Китайская стена", "ru", "Великая Китайская стена — длинная оборонительная постройка на севере Китая, одно из крупнейших сооружений в истории."),
    ("Дмитрий Менделеев", "ru", "Дмитрий Иванович Менделеев — русский химик, открывший периодический закон химических элементов."),
    ("теория относительности", "ru", "Теория относительности — физическая теория Альберта Эйнштейна о пространстве, времени и тяготении."),
    ("нейронная сеть", "ru", "Искусственная нейронная сеть — математическая модель, состоящая из соединённых узлов, имитирующая работу мозга."),
    ("фотосинтез растений", "ru", "Хлорофилл в листьях растений поглощает солнечный свет и превращает углекислый газ и воду в глюкозу и кислород."),
    ("столица Австралии", "ru", "Канберра — столица Австралии, расположенная в Австралийской столичной территории."),
    ("скорость света", "ru", "Скорость света в вакууме — фундаментальная физическая константа, равная приблизительно 299 792 458 м/с."),
    ("ДНК", "ru", "Дезоксирибонуклеиновая кислота — молекула, хранящая наследственную информацию живых организмов."),
    ("вулкан", "ru", "Вулкан — геологическое образование, через которое на поверхность выходит магма, лава и газы."),
    ("Тихий океан", "ru", "Тихий океан — крупнейший и глубочайший океан Земли на востоке и западе от Азии и Австралии."),
    ("пирамида Хеопса", "ru", "Пирамида Хеопса — крупнейшая египетская пирамида в Гизе, построенная около 2560 года до н. э."),
    ("Лев Толстой", "ru", "Лев Николаевич Толстой — русский писатель, автор романов «Война и мир» и «Анна Каренина»."),
    ("квантовая механика", "ru", "Квантовая механика — раздел физики, описывающий поведение частиц на атомном и субатомном уровне."),
    ("photosynthesis", "en", "Photosynthesis is the process by which green plants convert light energy into chemical energy."),
    ("black hole", "en", "A black hole is a region of spacetime where gravity is so strong that nothing can escape it."),
    ("DNA", "en", "Deoxyribonucleic acid is a molecule that carries the genetic instructions for the development of living organisms."),
    ("speed of light", "en", "The speed of light in vacuum is a universal physical constant of about 299,792 kilometres per second."),
    ("Mars planet", "en", "Mars is the fourth planet from the Sun, a cold desert world with a thin atmosphere."),
    ("Python programming language", "en", "Python is a high-level, interpreted programming language with dynamic typing and garbage collection."),
]

# Синонимы/морфология для генерации релевантных обучающих пар
RELATED = {
    "фотосинтез": ["фотосинтеза", "фотосинтезе", "хлорофилл", "свет", "растения", "листья", "углекислый", "кислород", "энергия"],
    "гравитация": ["тяготение", "притяжение", "масса", "Ньютон", "вес", "поле", "сила тяжести"],
    "чёрная дыра": ["чёрной дыры", "горизонт событий", "дыра", "коллапсар", "Эйнштейн"],
    "Великая Китайская стена": ["стена", "Китай", "оборонительная", "Мин", "крепость"],
    "Дмитрий Менделеев": ["Менделеев", "периодический закон", "химик", "элементы", "таблица"],
    "теория относительности": ["Эйнштейн", "относительность", "пространство", "время", "тяготение"],
    "нейронная сеть": ["искусственная нейронная сеть", "нейросеть", "машинное обучение", "узлы", "синапсы"],
    "фотосинтез растений": ["хлорофилл", "листья", "солнечный свет", "глюкоза", "кислород"],
    "столица Австралии": ["Канберра", "Австралия", "столица", "город", "территория"],
    "скорость света": ["свет", "константа", "вакуум", "299", "метр"],
    "ДНК": ["дезоксирибонуклеиновая", "ген", "наследственность", "молекула", "нуклеотид"],
    "вулкан": ["магма", "лава", "извержение", "кратер", "геология"],
    "Тихий океан": ["океан", "Земля", "глубина", "Марианская", "Азия"],
    "пирамида Хеопса": ["пирамида", "Египет", "Гиза", "Хеопс", "фараон"],
    "Лев Толстой": ["писатель", "Война и мир", "Анна Каренина", "роман", "Ясная Поляна"],
    "квантовая механика": ["квант", "физика", "частица", "атом", "субатомный"],
    "photosynthesis": ["plants", "light", "energy", "chlorophyll", "chemical"],
    "black hole": ["gravity", "spacetime", "event horizon", "collapse", "star"],
    "DNA": ["genetic", "molecule", "instructions", "organisms", "nucleic"],
    "speed of light": ["vacuum", "constant", "299,792", "photon", "universal"],
    "Mars planet": ["planet", "Sun", "desert", "atmosphere", "Martian"],
    "Python programming language": ["high-level", "interpreted", "dynamic", "garbage", "syntax"],
}

NEG_HINTS_TOPIC = ["рецепт", "купить", "цена", "скидка", "отзывы", "форум", "кто", "где", "когда", "сколько",
                   "лучший", "бесплатно", "скачать", "видео", "смотреть", "онлайн", "игра", "игры"]

# Признаки
FEATURES = [
    "title_all", "title_frac", "title_phrase", "snippet_all", "snippet_frac", "snippet_phrase",
    "text_all", "text_frac", "text_density", "url_frac", "url_phrase",
    "coverage", "length_score", "trust", "neg_hint", "has_dates", "is_wiki",
]
N_IN = len(FEATURES)

SEED_QUERIES = {
    "ru": ["наука", "космос", "история России", "животные", "химия", "математика", "музыка", "живопись",
           "архитектура", "спорт", "география", "литература", "информатика", "экономика", "медицина",
           "физика", "биология", "астрономия", "война", "языкознание"],
    "en": ["science", "space", "history", "animals", "chemistry", "mathematics", "music", "painting",
           "architecture", "sport", "geography", "literature", "computing", "economics", "medicine",
           "physics", "biology", "astronomy", "war", "linguistics"],
}
EXTRA_QUERIES = ["столица Франции", "столица Японии", "река Амазонка", "Эверест высота", "вода формула",
                 "кошка домашнее животное", "интернет история", "алгоритм сортировки", "машинное обучение",
                 "большой взрыв", "теорема Пифагора", "химический элемент кислород", "Москва основание",
                 "Юрий Гагарин", "Мария Кюри", "Никола Тесла", "Владимир Вернадский", "Марко Поло",
                 "Ричард Фейнман", "Стив Джобс", "Ada Lovelace", "Alan Turing"]


def tokens(text):
    return [w for w in re.findall(r"[\w\u0400-\u04FF]+", (text or "").lower()) if len(w) > 1 and w not in STOP]


def stem(word):
    w = word.lower()
    for suf in ("иями", "ями", "ами", "ого", "его", "ому", "ему", "иях", "иях", "ией", "ией", "ешь", "ете",
                "ишь", "ите", "уют", "ет", "ут", "ют", "ат", "ят", "ить", "еть", "ать", "ять", "ыми", "ими",
                "ой", "ей", "ого", "его", "ин", "ын", "ин", "ия", "ие", "ий", "ый", "ой", "ей", "ых", "их",
                "ом", "ем", "ам", "ям", "ах", "ях", "ов", "ев", "а", "я", "о", "е", "у", "ю", "ы", "и", "ь", "й"):
        if len(w) - len(suf) >= 3 and w.endswith(suf):
            return w[:-len(suf)]
    return w


def stem_tokens(text):
    return [stem(t) for t in tokens(text)]


def token_match(q_tok, t_toks):
    """Мягкое совпадение: точное или по общему префиксу (стемму)."""
    qs = stem(q_tok)
    for t in t_toks:
        if t == q_tok or stem(t) == qs:
            return True
        if len(qs) >= 4 and len(t) >= 4 and (t.startswith(qs[:4]) or qs.startswith(stem(t)[:4])):
            return True
    return False


def domain_trust(url):
    try:
        host = urllib.parse.urlparse(url).hostname or ""
    except Exception:
        host = ""
    host = host.lower().replace("www.", "")
    if host in SOURCE_TRUST:
        return SOURCE_TRUST[host]
    for d, v in SOURCE_TRUST.items():
        if host.endswith("." + d):
            return v
    if host.endswith((".gov", ".edu", ".int", ".mil")):
        return 0.92
    if host.endswith(".org"):
        return 0.78
    if host.endswith(".ru"):
        return 0.72
    return 0.60


def features_for(query, title, snippet, text, url):
    q = tokens(query)
    if not q:
        return [0.0] * N_IN
    t_toks = tokens(title)
    s_toks = tokens(snippet)
    b_toks = tokens(text)
    u_toks = tokens(url)
    qn = float(len(q))
    title_all = sum(1 for w in q if token_match(w, t_toks)) / qn
    snip_all = sum(1 for w in q if token_match(w, s_toks)) / qn
    text_all = sum(1 for w in q if token_match(w, b_toks)) / qn
    url_all = sum(1 for w in q if token_match(w, u_toks)) / qn
    total_hits = 0
    title_hits = 0
    for w in q:
        if token_match(w, t_toks):
            title_hits += 1
        if token_match(w, t_toks) or token_match(w, s_toks) or token_match(w, b_toks):
            total_hits += 1
    coverage = total_hits / qn
    q_phrase = " ".join(q)
    title_phrase = 1.0 if q_phrase in " ".join(t_toks) else 0.0
    snip_phrase = 1.0 if q_phrase in " ".join(s_toks) else 0.0
    url_phrase = 1.0 if q_phrase.replace(" ", "-") in " ".join(u_toks).replace(" ", "-") or q_phrase in " ".join(u_toks) else 0.0
    text_density = min(1.0, (sum(1 for w in b_toks if token_match(w, q)) / max(1.0, float(len(b_toks)))) * 6.0)
    length_score = min(1.0, len(text) / 2500.0)
    trust = domain_trust(url)
    neg = 1.0 if any(h in (title + " " + snippet).lower() for h in NEG_HINTS_TOPIC) else 0.0
    has_dates = 1.0 if re.search(r"\b(19|20)\d{2}\b", title + " " + snippet) else 0.0
    is_wiki = 1.0 if "wikipedia.org" in url else 0.0
    frac = title_all
    return [title_all, frac, title_phrase, snip_all, 1.0 if snip_all >= 0.99 else snip_all * 0.9,
            snip_phrase, text_all, 1.0 if text_all >= 0.99 else text_all * 0.9, text_density, url_all,
            url_phrase, coverage, length_score, trust, neg, has_dates, is_wiki]


# ---------- Сеть ----------
def rand_init(n_in, n_hidden, seed=7):
    rnd = random.Random(seed)
    w1 = [[rnd.uniform(-0.35, 0.35) for _ in range(n_in)] for _ in range(n_hidden)]
    b1 = [rnd.uniform(-0.1, 0.1) for _ in range(n_hidden)]
    w2 = [rnd.uniform(-0.4, 0.4) for _ in range(n_hidden)]
    b2 = 0.0
    return {"w1": w1, "b1": b1, "w2": w2, "b2": b2}


def forward(m, x):
    h = []
    for j in range(len(m["w1"])):
        z = m["b1"][j] + sum(m["w1"][j][i] * x[i] for i in range(len(x)))
        h.append(math.tanh(z))
    out = m["b2"] + sum(m["w2"][j] * h[j] for j in range(len(h)))
    return out, h


def sigmoid(z):
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def predict(m, x):
    z, _ = forward(m, x)
    return sigmoid(z)


def bce(y, p):
    p = min(1.0 - 1e-6, max(1e-6, p))
    return -(y * math.log(p) + (1 - y) * math.log(1 - p))


def train(data, epochs=40, lr=0.08, l2=1e-4, hidden=12, seed=7, log=print):
    m = rand_init(N_IN, hidden, seed)
    rnd = random.Random(seed)
    n = len(data)
    for ep in range(epochs):
        rnd.shuffle(data)
        total = 0.0
        batch = 32
        for start in range(0, n, batch):
            chunk = data[start:start + batch]
            gw1 = [[0.0] * N_IN for _ in range(hidden)]
            gb1 = [0.0] * hidden
            gw2 = [0.0] * hidden
            gb2 = 0.0
            for x, y in chunk:
                z, h = forward(m, x)
                p = sigmoid(z)
                total += bce(y, p)
                d_out = p - y
                for j in range(hidden):
                    gw2[j] += d_out * h[j]
                    d_h = d_out * m["w2"][j] * (1.0 - h[j] * h[j])
                    gb1[j] += d_h
                    row = gw1[j]
                    for i in range(N_IN):
                        row[i] += d_h * x[i]
                gb2 += d_out
            k = float(len(chunk))
            for j in range(hidden):
                m["w2"][j] -= lr * (gw2[j] / k + l2 * m["w2"][j])
                m["b1"][j] -= lr * (gb1[j] / k)
                for i in range(N_IN):
                    m["w1"][j][i] -= lr * (gw1[j][i] / k + l2 * m["w1"][j][i])
            m["b2"] -= lr * (gb2 / k)
        if ep % 5 == 0 or ep == epochs - 1:
            log("  эпоха %2d  loss=%.4f" % (ep + 1, total / max(1, n)))
    return m


def evaluate(m, data):
    ok = 0
    loss = 0.0
    for x, y in data:
        p = predict(m, x)
        loss += bce(y, p)
        ok += 1 if (p >= 0.5) == (y >= 0.5) else 0
    return ok / max(1, len(data)), loss / max(1, len(data))


# ---------- Данные с Википедии ----------
def wiki_extract(title, lang="ru"):
    params = {
        "action": "query", "prop": "extracts", "explaintext": 1, "exintro": 0, "exsectionformat": "plain",
        "titles": title, "format": "json", "utf8": 1, "redirects": 1,
    }
    url = "https://%s.wikipedia.org/w/api.php?%s" % (lang, urllib.parse.urlencode(params))
    return _get_json(url, timeout=20)


def wiki_random(lang="ru", n=4):
    url = "https://%s.wikipedia.org/w/api.php?action=query&generator=random&grnnamespace=0&grnlimit=%d&prop=extracts&explaintext=1&exintro=1&exlimit=%d&format=json&utf8=1" % (lang, n, n)
    return _get_json(url, timeout=20)


def _get_json(url, timeout=20):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ru-RU,ru;q=0.9"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        return {"__err__": repr(e)[:120]}


def wiki_search(query, lang="ru", limit=8):
    params = {
        "action": "query", "list": "search", "srsearch": query, "srlimit": limit,
        "format": "json", "utf8": 1,
    }
    url = "https://%s.wikipedia.org/w/api.php?%s" % (lang, urllib.parse.urlencode(params))
    data = _get_json(url, timeout=20)
    out = []
    try:
        for r in data.get("query", {}).get("search", []):
            out.append({
                "title": r.get("title", ""),
                "snippet": re.sub(r"<[^>]+>", "", html_lib.unescape(r.get("snippet", ""))),
                "url": "https://%s.wikipedia.org/wiki/%s" % (lang, urllib.parse.quote(r.get("title", "").replace(" ", "_"))),
            })
    except Exception:
        pass
    return out


def build_dataset(samples=260, log=print):
    rnd = random.Random(42)
    data = []
    seen = set()
    cache = {}

    def add(query, title, snippet, text, url, y):
        key = (query, title, url, round(float(y), 2))
        if key in seen:
            return
        seen.add(key)
        data.append((features_for(query, title, snippet, text, url), float(y)))

    def extract_of(title, lang):
        k = (title, lang)
        if k in cache:
            return cache[k]
        art = wiki_extract(title, lang)
        txt = ""
        try:
            for pg in (art.get("query", {}).get("pages", {}) or {}).values():
                txt = pg.get("extract") or ""
                break
        except Exception:
            txt = ""
        cache[k] = txt
        return txt

    def fetch_pool(lang):
        pool = []
        for q in SEED_QUERIES.get(lang, []):
            for r in wiki_search(q, lang, 3):
                pool.append(r)
        for _ in range(3):
            rr = wiki_random(lang, 12)
            for pg in (rr.get("query", {}).get("pages", {}) or {}).values():
                t = pg.get("title", "")
                if t:
                    pool.append({"title": t, "snippet": (pg.get("extract") or "")[:160],
                                 "url": "https://%s.wikipedia.org/wiki/%s" % (lang, urllib.parse.quote(t.replace(" ", "_")))})
        rnd.shuffle(pool)
        return pool

    pools = {"ru": fetch_pool("ru"), "en": fetch_pool("en")}
    log("  пулы: ru=%d, en=%d" % (len(pools["ru"]), len(pools["en"])))

    # 1) Каталог: запрос -> релевантная статья и негативы из пула
    for query, lang, fact in CATALOG:
        pages = wiki_search(query, lang, limit=5)
        if not pages:
            continue
        top = pages[0]
        text = extract_of(top["title"], lang) or fact
        add(query, top["title"], top["snippet"], text, top["url"], 1.0)
        add(query, query.capitalize() + " — " + top["title"], fact, fact, top["url"], 0.95)
        for p in pages[1:]:
            x = features_for(query, p["title"], p["snippet"], p["snippet"], p["url"])
            cov = x[FEATURES.index("coverage")]
            y = 0.9 if cov >= 0.99 else (0.6 if cov >= 0.5 else 0.03)
            add(query, p["title"], p["snippet"], p["snippet"], p["url"], y)
        pool = pools[lang]
        for _ in range(3):
            p = pool[rnd.randrange(len(pool))]
            t = p["title"]
            ex = p["snippet"]
            x = features_for(query, t, ex, ex, p["url"])
            cov = x[FEATURES.index("coverage")]
            y = 0.9 if cov >= 0.99 else (0.6 if cov >= 0.55 else 0.02)
            add(query, t, ex, ex, p["url"], y)
        add(query, "Купить %s дешево с доставкой" % query, "", "рейтинг отзывы скидки", "https://shop.example.ru/" + urllib.parse.quote(query), 0.0)
        for word in RELATED.get(query, []):
            add(query, "%s — %s" % (query.split()[0], word), fact, fact + " " + word, "https://example.org/" + urllib.parse.quote(word), 0.7)

    # 2) Дополнительные пары «запрос — статья Википедии»
    for q in EXTRA_QUERIES:
        lang = "en" if all(ord(c) < 128 for c in q) else "ru"
        pages = wiki_search(q, lang, limit=4)
        if not pages:
            continue
        top = pages[0]
        text = extract_of(top["title"], lang) or top["snippet"]
        add(q, top["title"], top["snippet"], text, top["url"], 1.0)
        for pg in pages[1:]:
            x = features_for(q, pg["title"], pg["snippet"], pg["snippet"], pg["url"])
            cov = x[FEATURES.index("coverage")]
            add(q, pg["title"], pg["snippet"], pg["snippet"], pg["url"], 0.85 if cov >= 0.99 else (0.5 if cov >= 0.5 else 0.03))
        pool = pools[lang]
        for _ in range(2):
            p = pool[rnd.randrange(len(pool))]
            ex = p["snippet"]
            x = features_for(q, p["title"], ex, ex, p["url"])
            cov = x[FEATURES.index("coverage")]
            add(q, p["title"], ex, ex, p["url"], 0.85 if cov >= 0.99 else (0.5 if cov >= 0.5 else 0.02))

    # 3) Умножение негативов (случайные пары пул × пул) для баланса классов
    negs = [d for d in data if d[1] < 0.1]
    need = max(0, int(len(data) * 0.55) - len(negs))
    all_pool = pools["ru"] + pools["en"]
    for _ in range(need):
        a = all_pool[rnd.randrange(len(all_pool))]
        b = all_pool[rnd.randrange(len(all_pool))]
        qtext = a["title"] + " " + a["snippet"][:60]
        ex = b["snippet"]
        x = features_for(qtext, b["title"], ex, ex, b["url"])
        cov = x[FEATURES.index("coverage")]
        if cov >= 0.6:
            continue
        add(qtext, b["title"], ex, ex, b["url"], 0.02 + 0.06 * cov)

    if len(data) > samples:
        pos = [d for d in data if d[1] >= 0.5]
        neg = [d for d in data if d[1] < 0.5]
        rnd.shuffle(neg)
        keep = max(0, samples - len(pos))
        data = pos + neg[:keep]
    return data


def save_model(m, metrics):
    os.makedirs(os.path.dirname(OUT_JS), exist_ok=True)
    payload = {
        "name": "AstraRanker", "version": 1, "arch": "MLP %d-%d-1 (tanh, sigmoid)" % (N_IN, len(m["w1"])),
        "features": FEATURES, "w1": m["w1"], "b1": m["b1"], "w2": m["w2"], "b2": m["b2"],
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"model": payload, **metrics}, f, ensure_ascii=False, indent=1)
    js = (
        "/* AstraRanker — маршрут* нейросеть ранжирования результатов поиска, обучена tools/train_ranker.py.\n"
        "   Архитектура: " + payload["arch"] + ". НЕ РЕДАКТИРОВАТЬ ВРУЧНУЮ. */\n"
        "(function () {\n"
        "  'use strict';\n"
        "  window.AstraRanker = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "})();\n"
    )
    js = js.replace("маршрут*", "маршрут")
    with open(OUT_JS, "w", encoding="utf-8") as f:
        f.write(js)
    return OUT_JS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=260)
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--offline", action="store_true", help="не ходить в сеть, использовать сохранённый датасет")
    args = ap.parse_args()
    cache = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ranker_dataset.json")
    t0 = time.time()
    if args.offline and os.path.isfile(cache):
        with open(cache, "r", encoding="utf-8") as f:
            raw = json.load(f)
        data = [(d[0], d[1]) for d in raw]
        print("датасет из кэша: %d примеров" % len(data))
    else:
        print("собираю датасет из Википедии…")
        data = build_dataset(args.samples)
        with open(cache, "w", encoding="utf-8") as f:
            json.dump([[x, y] for x, y in data], f, ensure_ascii=False)
        print("датасет: %d примеров (%.1f с)" % (len(data), time.time() - t0))
    pos = sum(1 for _, y in data if y >= 0.5)
    print("положительных: %d, остальных: %d" % (pos, len(data) - pos))
    random.seed(42)
    rnd = data[:]
    random.Random(42).shuffle(rnd)
    split = int(len(rnd) * 0.85)
    train_set, test_set = rnd[:split], rnd[split:]
    print("обучение: %d, проверка: %d" % (len(train_set), len(test_set)))
    m = train(train_set, epochs=args.epochs)
    acc_t, loss_t = evaluate(m, train_set)
    acc_v, loss_v = evaluate(m, test_set)
    print("train acc=%.3f loss=%.4f | val acc=%.3f loss=%.4f" % (acc_t, loss_t, acc_v, loss_v))
    # Важность признаков: вклад весов первого слоя (сумма модулей)
    imp = [(FEATURES[i], sum(abs(m["w1"][j][i]) for j in range(len(m["w1"])))) for i in range(N_IN)]
    imp.sort(key=lambda t: -t[1])
    print("важность признаков (топ-6): " + ", ".join("%s=%.2f" % (n, v) for n, v in imp[:6]))
    metrics = {"samples": len(data), "accuracy_val": round(acc_v, 4), "loss_val": round(loss_v, 4), "trainedAt": time.strftime("%Y-%m-%d")}
    path = save_model(m, metrics)
    print("веса сохранены: %s (%d КБ)" % (path, os.path.getsize(path) // 1024))
    # Проверка на живом примере
    for title, snip, url in [
        ("Фотосинтез — Википедия", "Фотосинтез — процесс преобразования энергии света в энергию химических связей органических веществ зелёными...", "https://ru.wikipedia.org/wiki/Фотосинтез"),
        ("Купить носки оптом", "Низкие цены, доставка по России", "https://socks.example.ru/"),
    ]:
        x = features_for("фотосинтез", title, snip, snip, url)
        print("  %-28s -> %.3f" % (title[:28], predict(m, x)))


if __name__ == "__main__":
    main()
