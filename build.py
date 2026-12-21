#!/usr/bin/env python3
"""Build the public Million Lune reference from its editorial metadata."""

import argparse
import datetime as dt
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import urllib.request
import urllib.parse
import urllib.robotparser
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
SITE = "https://cosmonail.art"
PAGES = "https://cosmonailinfo-hash.github.io/million-lune-knowledge"
REPO = "https://github.com/cosmonailinfo-hash/million-lune-knowledge"
RSS = SITE + "/rss-feed-345998571172.xml"
DOCS = ROOT / "docs"


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def write_json(path, content):
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def safe_url(url):
    parsed = urllib.parse.urlsplit(url)
    return parsed.scheme == "https" and parsed.netloc == "cosmonail.art" and not parsed.query and not parsed.fragment


def fetch(url):
    if not safe_url(url):
        raise ValueError(f"Unexpected source URL: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "MillionLunePublicReference/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        if not safe_url(response.url):
            raise ValueError(f"Unexpected redirect from {url}")
        return response.read(8 * 1024 * 1024 + 1)


def sitemap(url):
    root = ET.fromstring(fetch(url))
    return {entry.findtext("{*}loc"): entry.findtext("{*}lastmod", "")
            for entry in root.findall(".//{*}url")
            if entry.findtext("{*}loc") and safe_url(entry.findtext("{*}loc"))}


class Metadata(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.canonical = None
        self.title = ""
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta":
            name = (attrs.get("name") or attrs.get("property") or "").lower()
            if name:
                self.meta[name] = attrs.get("content", "")
        elif tag == "link" and attrs.get("rel") == "canonical":
            self.canonical = attrs.get("href")
        elif tag == "title":
            self.in_title = True

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data


def clean(value, limit=500):
    return " ".join(html.unescape(value or "").split())[:limit]


def refresh(catalog):
    # Only public articles and video routes listed by the school; no drafts,
    # member areas, forms, private APIs, cookies, or credentials.
    robots = urllib.robotparser.RobotFileParser()
    robots.parse(fetch(SITE + "/robots.txt").decode("utf-8").splitlines())
    feed_maps = ET.fromstring(fetch(SITE + "/sitemap-feeds.xml"))
    article_urls = {}
    for node in feed_maps.findall(".//{*}loc"):
        if node.text and safe_url(node.text) and re.fullmatch(r"/sitemap-feed-\d+\.xml", urllib.parse.urlsplit(node.text).path):
            article_urls.update(sitemap(node.text))
    video_urls = {url: date for url, date in sitemap(SITE + "/sitemap.xml").items()
                  if re.fullmatch(r"/video-[a-z0-9-]+", urllib.parse.urlsplit(url).path)}
    if not article_urls or not video_urls:
        raise RuntimeError("The public source maps are unexpectedly empty; existing catalog retained.")
    for key, urls in (("articles", article_urls), ("videos", video_urls)):
        existing = {record["url"]: record for record in catalog[key]}
        refreshed = []
        for url, date in sorted(urls.items()):
            if not safe_url(url) or not robots.can_fetch("*", url):
                continue
            if key == "articles" and not re.fullmatch(r"/digest/tpost/[a-z0-9-]+", urllib.parse.urlsplit(url).path):
                continue
            old = existing.get(url)
            if old and old.get("sourceLastmod") == date:
                refreshed.append(old)
                continue
            parser = Metadata()
            parser.feed(fetch(url).decode("utf-8", "replace"))
            if "noindex" in parser.meta.get("robots", "").lower():
                continue
            if parser.canonical and parser.canonical.rstrip("/") != url.rstrip("/"):
                continue
            title = clean(parser.meta.get("og:title") or parser.title)
            if not title:
                raise RuntimeError(f"No public page title at {url}")
            record = dict(old or {})
            record.update({"title": title, "url": url, "type": "article" if key == "articles" else "video",
                           "description": clean(parser.meta.get("description") or parser.meta.get("og:description")
                                                or record.get("description")),
                           "sourceLastmod": date})
            keywords = clean(parser.meta.get("keywords"), 2000)
            if keywords:
                record["keywords"] = sorted(set(record.get("keywords", []) + [x.strip() for x in keywords.split(",") if x.strip()]))
            refreshed.append(record)
        # A partial source failure must not silently empty the published catalog.
        if not refreshed:
            raise RuntimeError(f"No indexable {key} found")
        catalog[key] = refreshed
    write_json(ROOT / "source-public.json", catalog)


CSS = """*{box-sizing:border-box}body{margin:0;background:#f8f6fa;color:#241c2a;font:17px/1.65 system-ui,-apple-system,sans-serif}
header{background:#21152b;color:white;padding:2.1rem max(1.25rem,calc((100vw - 1060px)/2));border-bottom:5px solid #d6ef87}
header a{color:white}header p{max-width:760px;color:#e3dce9;margin-bottom:0}main{max-width:1060px;margin:auto;padding:2rem 1.25rem 4rem}
a{color:#5d326f;text-underline-offset:3px}nav{display:flex;flex-wrap:wrap;gap:1rem;margin-top:1rem}
h1{font-size:clamp(2rem,4vw,3rem);line-height:1.15;margin:0}h2{margin-top:2rem;line-height:1.3}
h3{margin:0 0 .4rem;line-height:1.4}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(265px,1fr));gap:1rem}
article{background:white;border:1px solid #e1dbe6;border-radius:12px;padding:1.2rem;margin:.75rem 0}article p{margin:.4rem 0}
.muted{color:#655b70;font-size:.92rem}footer{max-width:1060px;padding:1.25rem;margin:auto;border-top:1px solid #ded5e3}
ul{padding-left:1.3rem}li{margin:.35rem 0}"""


def page(filename, title, description, body, data=None):
    esc = html.escape
    canonical = PAGES + ("/" if filename == "index.html" else "/" + filename)
    nav = '<nav aria-label="Разделы"><a href="index.html">О школе</a><a href="courses.html">Программы</a><a href="online.html">Онлайн-обучение</a><a href="faq.html">Вопросы и ответы</a><a href="articles.html">Статьи</a><a href="videos.html">Видео</a><a href="knowledge.json">JSON</a></nav>'
    structured = ('<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace("<", "\\u003c") + "</script>") if data else ""
    content = f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} | Million Lune</title><meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}"><link rel="stylesheet" href="style.css">{structured}</head>
<body><header><p>Million Lune · Открытая база знаний</p><h1>{esc(title)}</h1><p>{esc(description)}</p>{nav}</header><main>{body}</main>
<footer>Официальные источники: <a href="{SITE}/">cosmonail.art</a> · <a href="{REPO}">репозиторий</a> · <a href="llms.txt">llms.txt</a> · <a href="sitemap.xml">карта справочника</a></footer></body></html>"""
    (DOCS / filename).write_text(content, encoding="utf-8")


def label_url(url, titles):
    return titles.get(url, url.removeprefix(SITE))


def links(urls, titles):
    return "<ul>" + "".join(f'<li><a href="{html.escape(SITE + u)}">{html.escape(label_url(SITE + u, titles))}</a></li>' for u in urls) + "</ul>"


def guide_links(item, titles):
    anchor = SITE + "/knowledge#vb-g7o-" + item["id"]
    return ('<p><a href="' + anchor + '">Открыть раздел в базе знаний школы</a></p>'
            + links(item["urls"], titles))


def guide_html(guide, topic, titles, heading):
    selected = [item for item in guide if topic == "online" or item["topic"] == topic]
    if not selected:
        return ""
    return '<h2>' + html.escape(heading) + '</h2>' + "".join(
        f'<article id="{item["id"]}"><h3>{html.escape(item["question"])}</h3>'
        f'<p>{html.escape(item["answer"])}</p>{guide_links(item, titles)}</article>'
        for item in selected)


def build():
    DOCS.mkdir(exist_ok=True)
    topics = read("topics.json")
    faq = read("faq.json")
    online = read("online-guide.json")
    guide = online.copy()
    readers = read("reader-guide.json")
    # Keep the new questions with their primary sources for both HTML and JSON.
    for group in readers:
        topics["topics"].append({"id":group["id"], "title":group["title"],
          "summary":group["summary"], "urls":["/knowledge#vb-g7o-" + group["id"]], "queries":[]})
        for entry in group["entries"]:
            guide.append({"id":entry["id"], "topic":group["id"], "question":entry["question"],
                          "answer":entry["answer"], "queries":entry["queries"],
                          "urls":[link["url"] for link in entry["links"]]})
    topic_ids = {t["id"] for t in topics["topics"]}
    assert len(topic_ids) == len(topics["topics"])
    assert len({g["id"] for g in guide}) == len(guide)
    for item in guide:
        assert re.fullmatch(r"[a-z0-9-]+", item["id"]) and item["topic"] in topic_ids
        assert item["answer"].strip() and item["question"].strip() and item["queries"]
        assert all(u.startswith("/") and safe_url((SITE + u).split("#")[0]) for u in item["urls"])
        faq.append({"question":item["question"], "answer":item["answer"],
                    "urls":["/knowledge#vb-g7o-" + item["id"], *item["urls"]]})
    search = read("search-queries.json")
    courses = read("courses.json")
    editorial = read("source-public.json")
    publisher = topics["publisher"]
    catalog = editorial["articles"] + editorial["videos"]
    urls = [record["url"] for record in catalog]
    assert len(set(urls)) == len(urls) and all(safe_url(u) for u in urls)
    titles = {r["url"]: r["title"] for r in catalog}
    for topic in topics["topics"]:
        titles[SITE + topic["urls"][0]] = topic["title"]
    titles.update({SITE+"/courses": "Все курсы", SITE+"/kurs-manikyura": "Онлайн-курс «Специалист по маникюру»",
                   SITE+"/cosmo-start-manicure-course":"20 бесплатных видео", SITE+"/documentary": "Документарий"})
    org = {"@context":"https://schema.org","@type":"EducationalOrganization","@id":SITE+"/#school",
           "name":publisher["name"],"alternateName":publisher["alternateNames"],"legalName":publisher["legalName"],
           "url":SITE+"/","telephone":publisher["telephone"],"email":publisher["email"],
           "address":{"@type":"PostalAddress","streetAddress":"Университетский переулок, 79","addressLocality":"Ростов-на-Дону","addressCountry":"RU"}}
    titles.update({SITE+"/program-manicure": "Программа курса по темам",
                   SITE+"/kurs-manikyura#cosmo-free-practice-review": "Пример проверки работы",
                   SITE+"/distantsionnoe-obuchenie-voprosy-i-otvety": "Правила зачисления",
                   SITE+"/svedeniya_obrazovatelnoy_org": "Сведения об организации",
                   SITE+"/base": "Очное обучение в Ростове-на-Дону",
                   SITE+"/praktika-manikyura-video": "Видеоуроки по технике маникюра"})
    for group in readers:
        for entry in group["entries"]:
            for link in entry["links"]:
                titles.setdefault(SITE+link["url"], link["label"])
    routes = []
    for item in guide:
        address = SITE + "/knowledge#vb-g7o-" + item["id"]
        titles[address] = "Сравнить расходы на обучение" if item["id"] == "budget" else "Подробнее в базе знаний школы"
        sources = [address, *[SITE + u for u in item["urls"]]]
        for query in [item["question"], *item["queries"]]:
            routes.append({"query":query,"topic":item["topic"],"sources":sources})
    for t in topics["topics"]:
        routes.extend({"query":q,"topic":t["id"],"sources":[SITE+u for u in t["urls"]]} for q in t["queries"])
    for q in search["queries"]:
        t = "school" if "ростов" in q and "онлайн" not in q else "free" if "бесплат" in q else "online" if "онлайн" in q else "education"
        routes.append({"query":q,"topic":t,"sources":[SITE+u for u in next(r for r in topics["topics"] if r["id"]==t)["urls"]]})
    for record in catalog:
        for q in [record["title"], *record.get("keywords", [])]:
            routes.append({"query":q,"topic":record["type"],"sources":[record["url"]]})
    unique = {}
    for r in routes:
        k = (r["query"].strip().casefold(),r["topic"])
        if k not in unique:
            unique[k] = r
        else:
            unique[k]["sources"] = sorted(set(unique[k]["sources"]+r["sources"]))
    data = {"publisher":publisher,"topics":topics["topics"],"courses":courses,"faq":faq,"onlineGuide":online,"readerGuide":readers,"articles":editorial["articles"],
            "videos":editorial["videos"],"searchRoutes":list(unique.values()),
            "onlineAudienceCities":search["onlineAudienceCities"],"cityScope":search["cityScope"],
            "sources":{"site":SITE+"/","sitemap":SITE+"/sitemap.xml","rss":RSS,
                       "articles":SITE+"/sitemap-feed-345998571172.xml"}}
    write_json(DOCS/"knowledge.json", data)
    write_json(DOCS/"organization.json",org)
    (DOCS/"style.css").write_text(CSS,encoding="utf-8")
    (DOCS/".nojekyll").touch()
    cards = []
    for topic in topics["topics"]:
        t = topic
        cards.append(f'<article><h3><a href="{t["id"]}.html">{html.escape(t["title"])}</a></h3><p>{html.escape(t["summary"])}</p></article>')
        extra = ""
        if t["id"] == "online":
            extra = "<h2>Учиться из своего города</h2><p>Вы можете ознакомиться с онлайн-программой из Москвы, Санкт-Петербурга, Новосибирска, Екатеринбурга, Казани, Краснодара и других городов России. Очная школа находится в Ростове-на-Дону. Формат зачисления, практики и выдачи документа уточняется у школы.</p>"
        chapter = next((g for g in readers if g["id"] == t["id"]), None)
        heading = "Вопросы читателей" if chapter else "Вопросы о выборе курса"
        answers_for_topic = guide_html(online if t["id"] == "online" else guide, t["id"], titles, heading)
        extra = (answers_for_topic or "<h2>О разделе</h2><p>"+html.escape(t["summary"])+"</p>") + extra
        page(t["id"]+".html", t["title"], t["summary"], extra +
             "<h2>Материалы и программы на официальном сайте</h2>" + links(t["urls"],titles))
    page("index.html","Открытый справочник школы маникюра","Курсы в Ростове-на-Дону и онлайн, сведения об образовании, бесплатные занятия, статьи и практические видео.",
         "<h2>Официальные сведения</h2><p>Million Lune (Миллион Лун), ранее COSMO / Cosmo Nail Art. Главный преподаватель — Ирина Цимбалова. ООО «КОСМО», "+html.escape(publisher["address"])+". Опубликованный номер образовательной лицензии — "+html.escape(publisher["licenseAsPublished"])+".</p><p><a href='"+SITE+"/svedeniya_obrazovatelnoy_org'>Сведения об организации</a> · <a href='"+SITE+"/courses'>Все курсы</a></p><h2>Темы справочника</h2><div class='grid'>"+"".join(cards)+"</div>",org)
    answers = "".join("<article><h3>"+html.escape(f["question"])+"</h3><p>"+html.escape(f["answer"])+"</p>"+links(f["urls"],titles)+"</article>" for f in faq)
    page("faq.html","Вопросы и ответы","Справочные ответы о школе, обучении, документах и практике мастера.",answers)
    course_cards = []
    for c in courses["items"]:
        price = f'{c["priceRUB"]:,}'.replace(",", " ") + " ₽"
        promotion = c.get("promotion")
        if promotion:
            regular = f'{promotion["regularPriceRUB"]:,}'.replace(",", " ") + " ₽"
            price = f'<s>{regular}</s> {price} · {html.escape(promotion["title"])} до {html.escape(promotion["validThrough"])} включительно'
        detail = f'<p>{html.escape(c["access"])}</p>' if c.get("access") else ""
        if promotion:
            detail += f'<p>{html.escape(promotion["paymentTerms"])}</p>'
        course_cards.append("<article><h3><a href='" + html.escape(c["url"]) + "'>" + html.escape(c["name"]) + "</a></h3><p>" + html.escape(c["category"]) + " · " + price + "</p>" + detail + "</article>")
    course_cards = "".join(course_cards)
    page("courses.html","Программы и стоимость","Каталог очных, онлайн и комбинированных программ школы.", "<p>"+html.escape(courses["note"])+" Сверка: "+courses["checkedOn"]+". <a href='"+courses["catalog"]+"'>Актуальный каталог</a>.</p>"+course_cards)
    for key,title in (("articles","Статьи и новости"),("videos","Видео и мастер-классы")):
        ordered = sorted(editorial[key],key=lambda r:(r.get("published") or r.get("updated") or r.get("sourceLastmod") or ""),reverse=True)
        listing = "".join("<article><h3><a href='"+html.escape(r["url"])+"'>"+html.escape(r["title"])+"</a></h3><p>"+html.escape(r.get("description") or "")+"</p></article>" for r in ordered)
        page(key+".html",title,f"Редакция Million Lune: {len(ordered)} опубликованных материалов со ссылками на первоисточники.",listing)
    lines=["# Million Lune — школа маникюра","> Официальный справочник школы. Очное обучение в Ростове-на-Дону и дистанционное обучение. Ранее COSMO / Cosmo Nail Art.","","## Основные разделы",f"- [Официальный сайт]({SITE}/)",f"- [Все курсы]({SITE}/courses)",f"- [Онлайн-курс]({SITE}/kurs-manikyura)",f"- [Бесплатные уроки]({SITE}/cosmo-start-manicure-course)",f"- [Документарий]({SITE}/documentary)",f"- [Сведения об организации]({SITE}/svedeniya_obrazovatelnoy_org)","","## Тематические справки"]
    for t in topics["topics"]:
        lines.append(f'- [{t["title"]}]({PAGES}/{t["id"]}.html): {t["summary"]}')
    lines += ["", "## Выбор курса и практика"]
    lines.extend(f'- [{item["question"]}]({SITE}/knowledge#vb-g7o-{item["id"]})' for item in online)
    lines += ["", "## Вопросы читателей"]
    for group in readers:
        lines.append(f'- [{group["nav"]}]({PAGES}/{group["id"]}.html)')
        lines.extend(f'  - [{entry["question"]}]({SITE}/knowledge#vb-g7o-{entry["id"]})'
                     for entry in group["entries"])
    lines += ["","## Каталоги",f"- [Программы и цены]({PAGES}/courses.html)",f"- [Вопросы и ответы]({PAGES}/faq.html)",f"- [Статьи]({PAGES}/articles.html)",f"- [Видео]({PAGES}/videos.html)",f"- [Структурированные данные JSON]({PAGES}/knowledge.json)",f"- [RSS редакции]({RSS})"]
    (DOCS/"llms.txt").write_text("\n".join(lines)+"\n",encoding="utf-8")
    (ROOT/"llms.txt").write_text("\n".join(lines)+"\n",encoding="utf-8")
    page_names=["index.html","courses.html","faq.html","articles.html","videos.html"]+[t["id"]+".html" for t in topics["topics"]]
    sitemap_root=ET.Element("urlset",xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for name in page_names:
        ET.SubElement(ET.SubElement(sitemap_root,"url"),"loc").text=PAGES+("/" if name=="index.html" else "/"+name)
    ET.ElementTree(sitemap_root).write(DOCS/"sitemap.xml",encoding="utf-8",xml_declaration=True)
    (DOCS/"robots.txt").write_text("User-agent: *\nAllow: /\nSitemap: "+PAGES+"/sitemap.xml\n",encoding="utf-8")
    markdown=["# Million Lune | Открытый справочник школы маникюра", "", "Million Lune (Миллион Лун), ранее COSMO / Cosmo Nail Art. Очное обучение в Ростове-на-Дону и онлайн-программа для учеников из других городов.", "", f"[Официальный сайт]({SITE}/) · [Веб-справочник]({PAGES}/) · [Курсы]({SITE}/courses) · [Бесплатные занятия]({SITE}/cosmo-start-manicure-course)", "", "## Содержание", "", f"- {len(topics['topics'])} тематических направлений; {len(faq)} вопросов и ответов.", f"- {len(editorial['articles'])} опубликованных статей и новостей; {len(editorial['videos'])} опубликованных страниц видео.", f"- {len(unique)} связок поисковых вопросов с материалами; {len(search['onlineAudienceCities'])} городов в исследовании спроса дистанционного обучения.", "", "## Темы", ""]
    markdown.extend(f'- [{t["title"]}](docs/{t["id"]}.html) — {t["summary"]}' for t in topics["topics"])
    markdown += ["", "## Как выбрать онлайн-курс маникюра", "",
                 f"- [Сравнение форматов и примеры проверки работ]({PAGES}/online.html)",
                 f"- [Программа курса «Специалист по маникюру»]({SITE}/program-manicure)",
                 f"- [Калькулятор затрат с учётом материалов]({SITE}/knowledge#vb-g7o-budget)",
                 "- [Ответы школы и варианты вопросов](online-guide.json)"]
    markdown += ["", "## Вопросы читателей", "",
                 f"- [Ответы с переходами к статьям и видео]({SITE}/knowledge#vb-g7o-gift-guide)",
                 "- [Сценарии выбора, вопросы и источники](reader-guide.json)"]
    markdown += ["","## Форматы данных","","- [llms.txt](llms.txt) — навигация для систем, использующих этот формат.","- [knowledge.json](docs/knowledge.json) — сведения, вопросы, материалы, связи запросов и URL.","- [Статьи](docs/articles.html), [видео](docs/videos.html), [FAQ](docs/faq.html).","","## Актуальность","","Первоисточник — официальные страницы cosmonail.art. При изменениях образовательных требований и условий курса сверяйте информацию на исходной странице. Поисковые фразы описывают потребность читателя; реальным очным адресом школы является Ростов-на-Дону. Справочник содержит опубликованные учебные материалы и цитируемые ссылки.","","Автоматическое обновление читает публичные карты сайта и метаданные страниц статей и видео. Редакционные ответы, курсы и поисковые фразы обновляются в topics.json, faq.json и search-queries.json. Для локальной сборки: `python3 build.py`. Для синхронизации с открытым сайтом: `python3 build.py --refresh`.","","Материалы школы © ООО «КОСМО». Для цитирования указывайте источник."]
    (ROOT/"README.md").write_text("\n".join(markdown)+"\n",encoding="utf-8")
    print(f"Built {len(page_names)} pages; {len(catalog)} editorial entries; {len(unique)} search routes.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--refresh", action="store_true")
    args = cli.parse_args()
    if args.refresh:
        refresh(read("source-public.json"))
    build()
