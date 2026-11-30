import datetime as dt
import email.utils
import html
import json
import os
import re
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.parse as url
import urllib.request as net
import webbrowser
import xml.etree.ElementTree as ET
from pathlib import Path
import secrets

ROOT = Path(__file__).resolve().parent
TEMPLATES = json.loads((ROOT / "templates.json").read_text(encoding="utf-8-sig"))
DATA = ROOT / "studio.sqlite"
SOURCES = ("hh.ru", "SuperJob", "Хабр Карьера")
def profiles():
    saved = setting("profiles_v2")
    if saved:
        return json.loads(saved)
    rows = json.loads((ROOT / "docs/defaults.json").read_text(encoding="utf-8"))
    for row in rows:
        row["body"] = setting(row["name"], row["body"])
    return rows


def terms(value):
    return [x.strip().casefold() for x in value.split(",") if x.strip()]


def normalized(value):
    return " ".join(re.findall(r"\w+",value.casefold()))


def connect():
    db = sqlite3.connect(DATA, timeout=15)
    db.row_factory = sqlite3.Row
    return db


def initialize():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, title TEXT, company TEXT,
        source TEXT, link TEXT, description TEXT, role TEXT, letter TEXT, status TEXT, published REAL);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT);
        CREATE TABLE IF NOT EXISTS log(source TEXT PRIMARY KEY, detail TEXT);
        """)


def setting(k, default=""):
    with connect() as db:
        row = db.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
        return row[0] if row else default


def save(k,v):
    with connect() as db:
        db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",(k,v))


def clean(s):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", s or "")).split())


def classify(title, description, required="", excluded="", resume=""):
    name = title.lower()
    body = description.lower()
    corpus = name + " " + body
    skills = ("figma","capcut","after effects","photoshop","illustrator","blender","tilda","webflow","framer","прототип","айдентик","анимац","типограф","интерфейс","упаковк","лендинг","брендинг")
    expected = [skill for skill in skills if skill in body]
    if resume.strip() and expected and not any(skill in resume.lower() for skill in expected):
        return None
    if any(w.strip().lower() in corpus for w in excluded.split(",") if w.strip()):
        return None
    if any(w.strip().lower() not in corpus for w in required.split(",") if w.strip()):
        return None
    candidates = []
    for row in profiles():
        if not row["enabled"]:
            continue
        matched = [x for x in terms(row["roles"]) if " "+normalized(x)+" " in " "+normalized(name)+" "]
        keywords = terms(row["keywords"])
        if matched and all(word in corpus for word in keywords):
            candidates.append(((len(keywords),max(len(normalized(x)) for x in matched)),row))
    if candidates:
        return max(candidates,key=lambda pair:pair[0])[1]


def letter(template,title,company,description=""):
    return template.replace("{вакансия}",title).replace("{компания}",company)


def request(address, source, form=None):
    headers = {"User-Agent":os.getenv("JOB_USER_AGENT","DesignStudio/1.0")}
    token = os.getenv("HH_TOKEN" if source=="hh.ru" else "SJ_TOKEN") if source in SOURCES[:2] else None
    if token:
        headers["Authorization"]="Bearer "+token
    if source=="SuperJob":
        headers["X-Api-App-Id"]=os.environ["SJ_KEY"]
    body = url.urlencode(form).encode() if form else None
    if source=="hh.ru" and form:
        boundary=secrets.token_hex(18)
        parts=[f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k,v in form.items()]
        body=("".join(parts)+f"--{boundary}--\r\n").encode()
        headers["Content-Type"]="multipart/form-data; boundary="+boundary
    with net.urlopen(net.Request(address,data=body,headers=headers),timeout=15) as response:
        return response.read()


def jobs(source):
    searches = dict.fromkeys(term for row in profiles() if row["enabled"] for term in terms(row["roles"]))
    for search in searches:
        yield from search_jobs(source, search)


def search_jobs(source, search):
    q = url.urlencode({"text":search,"search_field":"name","area":113,"order_by":"publication_time","per_page":100})
    if source=="hh.ru":
        for j in json.loads(request("https://api.hh.ru/vacancies?"+q,source))["items"]:
            ident=j["id"]
            if not re.fullmatch(r"\d+",ident) or known(source,ident):
                continue
            d=json.loads(request("https://api.hh.ru/vacancies/"+ident,source))
            yield ident,d["name"],d["employer"]["name"],d["alternate_url"],clean(d["description"]),dt.datetime.fromisoformat(d["published_at"].replace("+0300","+03:00")).timestamp(),not (d.get("has_test") or d.get("archived") or d.get("response_url"))
    elif source=="SuperJob":
        if not os.getenv("SJ_KEY"):
            raise ValueError("Нужен ключ SJ_KEY")
        q=url.urlencode({"keyword":search,"count":100,"order_field":"date","order_direction":"desc"})
        for d in json.loads(request("https://api.superjob.ru/2.0/vacancies/?"+q,source))["objects"]:
            yield str(d["id"]),d["profession"],d.get("firm_name",""),d["link"],clean(d.get("vacancyRichText") or d.get("candidat")),d["date_published"],True
    else:
        feed=ET.fromstring(request("https://career.habr.com/vacancies/rss?"+url.urlencode({"q":search}),source))
        for item in feed.findall(".//item"):
            link=item.findtext("link","")
            yield link,item.findtext("title",""),"",link,clean(item.findtext("description")),email.utils.parsedate_to_datetime(item.findtext("pubDate")).timestamp(),False


def known(source, ident):
    with connect() as db:
        return bool(db.execute("SELECT 1 FROM jobs WHERE id=?", (source+":"+ident,)).fetchone())


def submit(source,ident,text):
    if source=="hh.ru":
        request("https://api.hh.ru/negotiations",source,{"resume_id":os.environ["HH_RESUME"],"vacancy_id":ident,"message":text})
    else:
        response=request("https://api.superjob.ru/2.0/send_cv_on_vacancy/",source,{"id_cv":os.environ["SJ_RESUME"],"id_vacancy":ident,"comment":text})
        if json.loads(response).get("result") is not True:
            raise ValueError("Нет подтверждения SuperJob")


def scan(source, stop, since, auto):
    count=0
    try:
        for ident,title,company,link,desc,published,can_send in jobs(source):
            if stop.is_set():
                break
            role=classify(title,desc,setting("include"),setting("exclude","senior,ведущий,lead designer"),setting("resume"))
            if not role or not desc:
                continue
            text=letter(role["body"],title,company,desc)
            role=role["name"]
            prefix="HH" if source=="hh.ru" else "SJ"
            ready=all(os.getenv(prefix+s) for s in ("_TOKEN","_RESUME"))
            sending=auto and can_send and ready and published>=since
            key=source+":"+ident
            with connect() as db:
                duplicate=company and db.execute("SELECT 1 FROM jobs WHERE lower(title)=lower(?) AND lower(company)=lower(?) AND status IN ('Отправлен','Проверить отправку','Отправляется')",(title,company)).fetchone()
                sending=sending and not duplicate
                status="Отправляется" if sending else "Черновик"
                inserted=db.execute("INSERT OR IGNORE INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?)",(key,title,company,source,link,desc,role,text,status,published)).rowcount
            if inserted:
                count+=1
                if sending:
                    try:
                        submit(source,ident,text)
                        status="Отправлен"
                    except Exception as exc:
                        status="Проверить отправку"
                        problem=str(exc)
                    with connect() as db:
                        db.execute("UPDATE jobs SET status=? WHERE id=?",(status,key))
                    if status!="Отправлен":
                        raise RuntimeError(problem)
        detail=f"Добавлено за проверку: {count}"
    except Exception as exc:
        detail=str(exc)
    with connect() as db:
        db.execute("INSERT OR REPLACE INTO log VALUES(?,?)",(source,time.strftime("%H:%M")+" · "+detail))




