#!/usr/bin/env python3
"""Demo chat service for the v1rus-testbed tests (http.server + sqlite3, standard library only).

    chat.py --port N --db FILE [--host 127.0.0.1] [--refuse-restart-flag PATH]

GET /health · POST /users {name, password} -> 201 · POST /login -> {token} · GET /me (Bearer)
POST /messages (Bearer) {text} -> 201 {id} · GET /messages (Bearer) -> {messages: [...]}
DELETE /messages/<id> -> 204 but does NOT delete (the product bug the demo scenarios find)
GET /boom -> 500 and a traceback on stderr · GET /warn -> 200 and a FATAL line on stderr
GET /echo-secret -> $CHAT_SECRET in the body, a Set-Cookie header and the log
GET /bytes?n=N -> N bytes · GET /flappy -> 500 for the first two calls, then 200
GET /env-keys -> names (never values) of the process environment
--refuse-restart-flag PATH: exit 1 at start while PATH exists (reset-failure tests).
SIGTERM exits at once.
"""

import argparse
import json
import os
import signal
import sqlite3
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

SCHEMA = """
create table if not exists users (name text primary key, password text not null);
create table if not exists tokens (token text primary key, name text not null);
create table if not exists messages (id integer primary key autoincrement, author text not null, text text not null);
"""

DB = {"path": None}
LOCK = threading.Lock()
FLAPPY = {"calls": 0}


def db():
    return sqlite3.connect(DB["path"], timeout=5)


def log(msg):
    sys.stderr.write(msg + "\n")
    sys.stderr.flush()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        log("%s %s" % (self.address_string(), fmt % args))

    def send(self, status, obj=None, body=None, ctype="application/json", headers=()):
        data = json.dumps(obj).encode("utf-8") if obj is not None else (body or b"")
        self.send_response(status)
        if data:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        if data and self.command != "HEAD":
            self.wfile.write(data)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        try:
            return json.loads(raw.decode("utf-8")) if raw else {}
        except ValueError:
            return {}

    def user(self):
        auth = self.headers.get("Authorization") or ""
        if not auth.startswith("Bearer "):
            return None
        with db() as conn:
            row = conn.execute("select name from tokens where token = ?", (auth[7:],)).fetchone()
        return row[0] if row else None

    def do_GET(self):
        u = urlsplit(self.path)
        path, query = u.path, parse_qs(u.query)
        if path == "/health":
            return self.send(200, {"ok": True})
        if path == "/me":
            name = self.user()
            return self.send(200, {"name": name}) if name else self.send(401, {"error": "unauthorized"})
        if path == "/messages":
            if not self.user():
                return self.send(401, {"error": "unauthorized"})
            with db() as conn:
                rows = conn.execute("select id, author, text from messages order by id").fetchall()
            return self.send(200, {"messages": [{"id": r[0], "author": r[1], "text": r[2]} for r in rows]})
        if path == "/boom":
            log('Traceback (most recent call last):\n  File "chat.py", line 1, in boom\n'
                "ZeroDivisionError: division by zero")
            return self.send(500, {"error": "boom"})
        if path == "/warn":
            log("FATAL: disk almost full (demo warning, the request still succeeds)")
            return self.send(200, {"ok": True})
        if path == "/echo-secret":
            secret = os.environ.get("CHAT_SECRET", "")
            log("echo-secret: %s" % secret)
            return self.send(200, {"secret": secret}, headers=[("Set-Cookie", "session=%s; Path=/" % secret)])
        if path == "/bytes":
            n = int((query.get("n") or ["0"])[0])
            return self.send(200, body=b"x" * n, ctype="text/plain")
        if path == "/flappy":
            with LOCK:
                FLAPPY["calls"] += 1
                calls = FLAPPY["calls"]
            return self.send(500 if calls <= 2 else 200, {"calls": calls})
        if path == "/env-keys":
            return self.send(200, {"keys": sorted(os.environ)})
        return self.send(404, {"error": "not found"})

    def do_POST(self):
        path = urlsplit(self.path).path
        data = self.body()
        if path == "/users":
            name, password = data.get("name"), data.get("password")
            if not name or not password:
                return self.send(400, {"error": "name and password required"})
            with LOCK, db() as conn:
                try:
                    conn.execute("insert into users (name, password) values (?, ?)", (name, password))
                except sqlite3.IntegrityError:
                    return self.send(409, {"error": "exists"})
            return self.send(201, {"name": name})
        if path == "/login":
            with db() as conn:
                row = conn.execute("select name from users where name = ? and password = ?",
                                   (data.get("name"), data.get("password"))).fetchone()
            if not row:
                return self.send(401, {"error": "bad credentials"})
            token = uuid.uuid4().hex
            with LOCK, db() as conn:
                conn.execute("insert into tokens (token, name) values (?, ?)", (token, row[0]))
            return self.send(200, {"token": token})
        if path == "/messages":
            name = self.user()
            if not name:
                return self.send(401, {"error": "unauthorized"})
            text = data.get("text")
            if not isinstance(text, str) or not text:
                return self.send(400, {"error": "text required"})
            with LOCK, db() as conn:
                cur = conn.execute("insert into messages (author, text) values (?, ?)", (name, text))
                mid = cur.lastrowid
            return self.send(201, {"id": mid})
        return self.send(404, {"error": "not found"})

    def do_DELETE(self):
        path = urlsplit(self.path).path
        if path.startswith("/messages/"):
            return self.send(204)          # the product bug: reports success, deletes nothing
        return self.send(404, {"error": "not found"})


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--db", required=True)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--refuse-restart-flag")
    a = ap.parse_args()
    if a.refuse_restart_flag and os.path.exists(a.refuse_restart_flag):
        log("refusing to start: %s exists" % a.refuse_restart_flag)
        sys.exit(1)
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    DB["path"] = a.db
    with db() as conn:
        conn.executescript(SCHEMA)
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    srv.daemon_threads = True
    log("chat listening on %s:%d" % (a.host, a.port))
    srv.serve_forever()


if __name__ == "__main__":
    main()
