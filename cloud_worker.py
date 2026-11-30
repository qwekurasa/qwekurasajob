"""Single cloud pass. GitHub Actions serializes passes. Private state survives runner loss."""
import json
import os
import subprocess
import threading
import time
from pathlib import Path
import studio


def git(*args):
    return subprocess.check_output(["git", *args], cwd="journal", text=True).strip()


def checkpoint():
    git("add", "studio.sqlite", "activity.json", "-f")
    if git("status", "--porcelain"):
        git("commit", "-qm", "Save private agent activity")
        git("push", "origin", "HEAD:agent-state")


def current_config():
    git("fetch", "-q", "origin", "main")
    return json.loads(git("show", "FETCH_HEAD:config.json"))


def run():
    config = current_config()
    studio.DATA = Path("journal/studio.sqlite")
    studio.initialize()
    for key in ("resume", "include", "exclude"):
        studio.save(key, config.get(key, ""))
    studio.save("profiles_v2", json.dumps(config["profiles"]))
    def report():
        with studio.connect() as db:
            records = db.execute("SELECT title,company,role,source,link,status,substr(letter,1,3000) AS letter FROM jobs ORDER BY published DESC LIMIT 60")
            data = dict(updated=int(time.time()), jobs=[dict(r) for r in records], logs=dict(db.execute("SELECT * FROM log")))
        Path("journal/activity.json").write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")
        checkpoint()
    original_submit = studio.submit
    def send(source, ident, letter):
        fresh = current_config()
        if fresh != config or not fresh["running"] or not fresh["auto"]:
            raise RuntimeError("Настройки изменились. Отправка остановлена")
        report()  # Persist the reservation before contacting the employer.
        original_submit(source, ident, letter)
    studio.submit = send
    if config["running"]:
        for source in studio.SOURCES:
            if current_config()!=config:
                break
            studio.scan(source,threading.Event(),config["since"],config["auto"])
            report()
    else:
        report()


if __name__=="__main__":
    run()
