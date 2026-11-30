from studio import *
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

stop=threading.Event()
worker=None
lock=threading.Lock()
nonce=secrets.token_urlsafe(32)


def monitor(since, auto):
    while not stop.is_set():
        for source in SOURCES:
            if stop.is_set():
                return
            scan(source,stop,since,auto)
        stop.wait(600)


def state():
    with connect() as db:
        return dict(jobs=[dict(row) for row in db.execute("SELECT * FROM jobs ORDER BY published DESC LIMIT 300")],
                    logs=dict(db.execute("SELECT * FROM log")),sources=SOURCES,
                    profiles=profiles(),
                    resume=setting("resume"),include=setting("include"),exclude=setting("exclude","senior,ведущий,lead designer"),
                    running=bool(worker and worker.is_alive()),stopping=stop.is_set(),
                    ready={s:all(os.getenv(k) for k in keys) for s,keys in zip(SOURCES,[("HH_TOKEN","HH_RESUME"),("SJ_KEY","SJ_TOKEN","SJ_RESUME")])})


class Handler(BaseHTTPRequestHandler):
    def answer(self,data,kind="application/json"):
        self.send_response(200)
        self.send_header("Content-Type",kind+"; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Frame-Options","DENY")
        self.end_headers()
        self.wfile.write(data.encode())

    def do_GET(self):
        if self.headers.get("Host")!=self.server.local:
            return self.send_error(403)
        if self.path=="/":
            self.answer((ROOT/"index.html").read_text(encoding="utf-8-sig").replace("__TOKEN__",nonce),"text/html")
        elif self.path=="/templates":
            self.answer((ROOT/"docs/index.html").read_text(encoding="utf-8").replace("__LOCAL_TOKEN__",nonce),"text/html")
        elif self.path=="/state":
            self.answer(json.dumps(state()))
        else:
            self.send_error(404)

    def do_POST(self):
        global worker
        if self.headers.get("Host")!=self.server.local or self.headers.get("X-Forma")!=nonce:
            return self.send_error(403)
        size=int(self.headers.get("Content-Length",0))
        if not 0<size<5000000:
            return self.send_error(400)
        payload=json.loads(self.rfile.read(size))
        with lock:
            if self.path=="/start" and not (worker and worker.is_alive()):
                stop.clear()
                worker=threading.Thread(target=monitor,args=(time.time(),payload.get("auto") is True),daemon=True)
                worker.start()
            elif self.path=="/stop":
                stop.set()
            elif self.path=="/profiles":
                rows=payload.get("rows")
                if not isinstance(rows,list) or not all(isinstance(r,dict) and all(isinstance(r.get(k),str) and r[k].strip() for k in ("id","name","roles","body")) and terms(r["roles"]) and isinstance(r.get("keywords"),str) and isinstance(r.get("enabled"),bool) for r in rows):
                    return self.send_error(400)
                save("profiles_v2",json.dumps(rows,ensure_ascii=False))
            elif self.path=="/save":
                for k,v in payload.items():
                    if k in [*TEMPLATES,"include","exclude","resume"] and isinstance(v,str) and (k not in TEMPLATES or v.strip()):
                        save(k,v)
        self.answer("{}")


if __name__=="__main__":
    initialize()
    server=ThreadingHTTPServer(("127.0.0.1",8765),Handler)
    server.local="127.0.0.1:8765"
    print("Forma: http://"+server.local,flush=True)
    webbrowser.open("http://"+server.local)
    server.serve_forever()

