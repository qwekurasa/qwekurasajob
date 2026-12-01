"""Publish only the public fields used by the Forma catalog."""
import datetime
import json
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

AREAS = {
    "Графический дизайн": "графический дизайнер",
    "UI/UX": "UX UI дизайнер",
    "Веб-дизайн": "веб дизайнер",
    "Продуктовый дизайн": "продуктовый дизайнер",
    "Моушен": "моушн дизайнер",
    "Коммуникационный дизайн": "коммуникационный дизайнер",
}


def collect(category, query):
    address = "https://api.hh.ru/vacancies?" + urlencode({
        "text": query, "search_field": "name", "order_by": "publication_time",
        "per_page": 40, "period": 14,
    })
    request = Request(address, headers={"User-Agent": "Forma/1.0 (public vacancy catalog)"})
    with urlopen(request, timeout=25) as response:
        items = json.load(response)["items"]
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
            "schedule": row.get("schedule"), "employment": row.get("employment"),
            "category": category, "source": "hh.ru",
        }


def main():
    target = Path("feed.json")
    previous = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    groups, errors = {}, []
    for category, query in AREAS.items():
        try:
            groups[category] = list(collect(category, query))
        except (OSError, ValueError, KeyError) as error:
            print(category, type(error).__name__, str(error))
            errors.append(category)
            groups[category] = previous.get("groups", {}).get(category, [])
    if len(errors) == len(AREAS):
        raise SystemExit("Public vacancy source unavailable")
    target.write_text(json.dumps({
        "updated": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "groups": groups, "errors": errors,
    }, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
