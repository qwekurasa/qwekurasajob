"""Publish only the public fields used by the Forma catalog."""
import datetime
import json
import os
import re
import html
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

AREAS = {
    "Графический дизайн": "графический дизайнер",
    "UI/UX": "UX UI дизайнер",
    "Веб-дизайн": "веб дизайнер",
    "Продуктовый дизайн": "продуктовый дизайнер",
    "Моушен": "моушн дизайнер",
    "Коммуникационный дизайн": "коммуникационный дизайнер",
}


CHANNELS = {
    "Design Hunters": "designhunters",
    "DESIGN Careers": "design_careers",
    "Вакансии для Дизайнеров": "design_jobs_uxui",
    "Вакансии дизайнерам · jun_hi": "jun_hi_vacancies",
    "Designer.ru · Telegram": "designer_ru_work",
    "Dprofile. Работа": "dprofilejob",
    "Job for Designers": "fordesigner",
    "Многовакансий": "mnogovakansiy",
    "Джун Дизайнер": "junior_designers",
    "Поступашки · Telegram": "postypashki_old",
}
CATEGORY_TERMS = (
    ("Моушен", r"motion|моуш[нне]"),
    ("Продуктовый дизайн", r"продуктов\w* дизайнер|дизайнер\w* продукта|product designer"),
    ("UI/UX", r"\bux\b|\bui\b|дизайнер\w* интерфейс"),
    ("Веб-дизайн", r"веб[- ]дизайнер|web designer"),
    ("Коммуникационный дизайн", r"коммуникацион|digital designer|smm[- ]дизайнер"),
    ("Графический дизайн", r"графическ|graphic|бренд|иллюстратор"),
)


def excerpt(value):
    return html.unescape(re.sub(r"<[^>]+>", " ", value or "")).strip()[:1000]


INTERNSHIP = {"id": "probation", "name": "Стажировка"}
POSTYPASHKI_URL = "https://old.postypashki.ru/" + quote("стажировки-2") + "/"


def is_internship(title):
    return re.search(r"стажир|стаж[её]р|\bintern(ship)?\b|\btrainee\b", title, re.I) is not None


def postypashki_directory():
    return [{
        "id": "postypashki-directory",
        "title": "Стажировки в компаниях · каталог",
        "company": "Поступашки",
        "source": "Поступашки · сайт",
        "category": "Стажировки",
        "employment": INTERNSHIP,
        "link": POSTYPASHKI_URL,
        "published": None,
        "kind": "directory",
        "description": "Справочник стажировок в компаниях. Актуальность набора и направления проверяй на странице самой программы.",
    }]


def category_for(title):
    for category, pattern in CATEGORY_TERMS:
        if re.search(pattern,title,re.I):
            return category
    return "Дизайн"


def download(address):
    headers = {"User-Agent": "Forma/1.0 (public vacancy catalog)"}
    token = os.getenv("HH_CATALOG_TOKEN")
    if token and urlsplit(address).hostname == "api.hh.ru":
        headers["Authorization"] = "Bearer " + token
    request = Request(address, headers=headers)
    with urlopen(request, timeout=18) as response:
        return response.read()


def from_habr():
    feed = ET.fromstring(download("https://career.habr.com/vacancies/rss?"+urlencode({"q":"дизайнер"})))
    for item in feed.findall("./channel/item"):
        title, link, published = (item.findtext(key,"") for key in ("title","link","pubDate"))
        if not title or not published or urlsplit(link).hostname != "career.habr.com":
            continue
        yield dict(id=link,title=title,link=link,company="",category=category_for(title),
                   published=parsedate_to_datetime(published).isoformat(),source="Хабр Карьера",
                   description=excerpt(item.findtext("description")),
                   employment=INTERNSHIP if is_internship(title) else None)


def from_telegram(source, channel):
    page = download(f"https://t.me/s/{channel}").decode("utf-8")
    chunks = re.split(r'<div class="tgme_widget_message_wrap[^"]*">',page)
    if len(chunks) == 1:
        raise ValueError("No public Telegram message markup")
    job_terms = r"дизайнер|designer|иллюстратор|арт[- ]директор"
    internship_channel = channel == "postypashki_old"
    for chunk in chunks[1:]:
        post = re.search(r'data-post="'+channel+r'/(\d+)"',chunk)
        date = re.search(r'<time[^>]+datetime="([^"]+)"',chunk)
        body = re.search(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>',chunk,re.S)
        if not (post and date and body):
            continue
        lines = re.split(r"<br\s*/?>",body[1],flags=re.I)
        lines = [html.unescape(re.sub(r"<[^>]+>","",line)).strip() for line in lines]
        title = next((line for line in lines[:7] if 5 < len(line) <= 150 and not line.startswith("#")
                      and (is_internship(line) if internship_channel else re.search(job_terms,line,re.I))),None)
        if not title or not re.search(r"ваканси|ищ[еу]|нужен|требован|отклик|портфолио|опыт|hiring|apply|набор|подать|регистраци|заявк|стажиров", " ".join(lines),re.I):
            continue
        if re.search(r"курс|вебинар|лекция|мастер-класс|гайд|дайджест|подборка|разбор|подготовка|собеседован|магистратура|шад",title,re.I):
            continue
        link = f"https://t.me/{channel}/{post[1]}"
        remote = re.search(r"удал[её]н|\bremote\b"," ".join(lines[:10]),re.I)
        yield dict(id=link,title=title,link=link,company="",published=date[1],category=("Стажировки" if internship_channel else category_for(title)),
                   employment=INTERNSHIP if is_internship(title) else None,
                   source=source,description="\n".join(lines[:12])[:1000],schedule={"id":"remote","name":"Удалённо"} if remote else None)


def collect(category, query):
    address = "https://api.hh.ru/vacancies?" + urlencode({
        "text": query, "search_field": "name", "order_by": "publication_time",
        "per_page": 40, "period": 14,
    })
    items = json.loads(download(address))["items"]
    for row in items:
        link = row["alternate_url"]
        if urlsplit(link).hostname != "hh.ru":
            continue
        yield {
            "id": row["id"], "title": row["name"], "link": link,
            "company": (row.get("employer") or {}).get("name"),
            "location": (row.get("area") or {}).get("name"),
            "published": row["published_at"], "salary": row.get("salary"),
            "experience": row.get("experience"), "format": row.get("work_format"),
            "schedule": row.get("schedule"), "employment": INTERNSHIP if is_internship(row["name"]) else row.get("employment"),
            "category": category, "source": "hh.ru",
            "description": excerpt(" ".join((row.get("snippet") or {}).get(k) or "" for k in ("requirement","responsibility"))),
        }


def main():
    target = Path("feed.json")
    previous = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    feeds = {
        **{f"hh.ru · {category}": lambda c=category,q=query: collect(c,q) for category,query in AREAS.items()},
        "Хабр Карьера": from_habr,
        **{name: lambda n=name,h=handle: from_telegram(n,h) for name,handle in CHANNELS.items()},
    }
    groups, errors = {}, []
    for key, reader in feeds.items():
        try:
            groups[key] = list(reader())
            print(key, len(groups[key]))
        except (OSError, ValueError, KeyError, ET.ParseError) as error:
            print(key, type(error).__name__, str(error))
            errors.append(key)
            old_key = key.removeprefix("hh.ru · ")
            groups[key] = previous.get("groups", {}).get(key, previous.get("groups", {}).get(old_key, []))
    groups["Поступашки · сайт"] = postypashki_directory()
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    target.write_text(json.dumps({
        "updated": now if len(errors) < len(feeds) else previous.get("updated"),
        "groups": groups, "errors": errors,
    }, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

