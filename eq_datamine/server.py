"""The local page: a small JSON API over the catalogs, diffs and art, plus web/.

Binds to 127.0.0.1 only. It serves Daybreak's artwork out of the local cache
and is meant for recording, not for putting on a network.
"""
import json
import mimetypes
import pathlib
import re
import sqlite3
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import catalog, diff, media, spelltext
from .config import WEB, Config

SAFE = re.compile(r"^[A-Za-z0-9._ \-]+$")
_locks = {}
_locks_guard = threading.Lock()


def lock_for(key):
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


class App:
    def __init__(self, cfg):
        self.cfg = cfg
        self._catalogs = {}

    def catalog(self, game, label):
        key = (game, label)
        if key not in self._catalogs:
            with lock_for(("catalog",) + key):
                if key not in self._catalogs:
                    self._catalogs[key] = catalog.open_catalog(self.cfg, game, label)
        return self._catalogs[key]

    def check(self, game, label=None):
        if game not in self.cfg.games:
            raise LookupError(f"no game {game}")
        if label is not None and label not in self.cfg.labels(game):
            raise LookupError(f"no snapshot {label}")

    # ---------------------------------------------------------------- api

    def games(self, q):
        out = []
        for gid, g in self.cfg.games.items():
            labels = self.cfg.labels(gid)
            notes = media.patch_notes(self.cfg, gid)
            try:
                self.cfg.game_dir(gid)
                install = True
            except SystemExit:
                install = False
            out.append({
                "id": gid, "name": g["name"], "short": g.get("short", gid),
                "install": install,
                "labels": [{"label": l,
                            "built": catalog.is_current(catalog.path_of(self.cfg, gid, l)),
                            "media": media.media_dir(self.cfg, gid, l).is_dir(),
                            "notes": l in notes} for l in labels],
                "icons": media.icon_info(self.cfg, gid),
            })
        return out

    def diff(self, q):
        game, old, new = q["game"], q["old"], q["new"]
        self.check(game, old)
        self.check(game, new)
        with lock_for(("diff", game, old, new)):
            d = diff.diff(self.cfg, game, old, new)
        d = dict(d)
        d["counts"] = diff.counts(d)
        d["notes"] = media.patch_notes(self.cfg, game).get(new)
        d["media"] = media.media_groups(self.cfg, game, new)
        return d

    def search(self, q):
        game, label = q["game"], q["label"]
        self.check(game, label)
        c = self.catalog(game, label)
        text = q.get("q", "").strip()
        kind = q.get("kind", "")
        limit = min(int(q.get("limit", 60)), 300)
        if not text:
            return []
        if text.isdigit():
            rows = c.execute("SELECT kind, id, name FROM search WHERE id = ? "
                             + ("AND kind = ? " if kind else "") + "LIMIT ?",
                             (int(text), kind, limit) if kind else (int(text), limit)).fetchall()
        else:
            terms = " ".join('"' + t.replace('"', "") + '"*' for t in text.split())
            sql = "SELECT kind, id, name FROM search WHERE search MATCH ? "
            args = [f"name : ({terms})" if not q.get("body") else terms]
            if kind:
                sql += "AND kind = ? "
                args.append(kind)
            # Exact names first, then names that start with the query, then the
            # rest by relevance; ties by id so the original spell leads its ranks.
            sql += ("ORDER BY lower(name) = lower(?) DESC, lower(name) LIKE lower(?) DESC, "
                    "CASE WHEN lower(name) = lower(?) THEN CAST(id AS INTEGER) END, rank LIMIT ?")
            args += [text, text.replace("%", "") + "%", text, limit]
            try:
                rows = c.execute(sql, args).fetchall()
            except sqlite3.OperationalError:
                rows = []
        return [self.card(c, r["kind"], r["id"]) for r in rows]

    def card(self, c, kind, id_):
        if kind == "spell":
            r = c.execute("SELECT data FROM spells WHERE id=?", (id_,)).fetchone()
            s = json.loads(r[0])
            return {"kind": "spell", **diff.spell_card(s, self._spell_lookup(c))}
        if kind == "achievement":
            r = c.execute("SELECT data FROM achievements WHERE id=?", (id_,)).fetchone()
            return {"kind": "achievement", **diff.ach_card(json.loads(r[0]))}
        if kind == "faction":
            r = c.execute("SELECT data FROM factions WHERE id=?", (id_,)).fetchone()
            return {"kind": "faction", **diff.fac_card(json.loads(r[0]))}
        if kind == "aa":
            r = c.execute("SELECT data FROM aa WHERE id=?", (id_,)).fetchone()
            return {"kind": "aa", **diff.aa_card(json.loads(r[0]))}
        if kind == "zone":
            r = c.execute("SELECT id, name FROM zones WHERE id=?", (id_,)).fetchone()
            return {"kind": "zone", "id": r[0], "name": r[1]}
        return {"kind": kind, "id": id_}

    def _spell_lookup(self, c):
        def look(i):
            r = c.execute("SELECT data FROM spells WHERE id=?", (i,)).fetchone()
            return json.loads(r[0]) if r else None
        return look

    def detail(self, q):
        game, label, kind, id_ = q["game"], q["label"], q["kind"], int(q["id"])
        self.check(game, label)
        c = self.catalog(game, label)
        table = {"spell": "spells", "achievement": "achievements", "faction": "factions",
                 "aa": "aa"}.get(kind)
        if not table:
            raise LookupError(kind)
        r = c.execute(f"SELECT data FROM {table} WHERE id=?", (id_,)).fetchone()
        if not r:
            raise LookupError(f"no {kind} {id_}")
        raw = json.loads(r[0])
        card = self.card(c, kind, id_)
        if kind == "spell":
            card["fields"] = {
                "resist": spelltext.RESIST.get(raw.get("resist"), raw.get("resist")),
                "target": spelltext.TARGET.get(raw.get("target"), raw.get("target")),
                "skill": spelltext.SKILL.get(raw.get("skill"), raw.get("skill")),
                "cast": spelltext.seconds(raw.get("cast_ms")),
                "recovery": spelltext.seconds(raw.get("recovery_ms")),
                "recast": spelltext.seconds(raw.get("recast_ms")),
                "duration": spelltext.duration_text(raw.get("duration_formula", 0),
                                                    raw.get("duration_ticks", 0)),
            }
            card["messages"] = raw.get("messages", {})
            card["reagents"] = raw.get("reagents", [])
        if kind == "aa":
            card["all_ranks"] = raw.get("ranks", [])
        card["raw"] = raw
        return card

    def browse(self, q):
        game, label, kind = q["game"], q["label"], q["kind"]
        self.check(game, label)
        c = self.catalog(game, label)
        offset, limit = int(q.get("offset", 0)), min(int(q.get("limit", 100)), 500)
        if kind == "zones":
            rows = c.execute("SELECT id, name FROM zones ORDER BY id LIMIT ? OFFSET ?",
                             (limit, offset)).fetchall()
            return [{"kind": "zone", "id": r[0], "name": r[1]} for r in rows]
        if kind == "sections":
            return [dict(r) for r in c.execute("SELECT * FROM sections")]
        raise LookupError(kind)

    def archives(self, q):
        game = q["game"]
        self.check(game)
        gd = self.cfg.game_dir(game)
        text = q.get("q", "").lower()
        names = sorted(p.name for p in gd.iterdir()
                       if p.suffix.lower() in (".s3d", ".eqg") and text in p.name.lower())
        return names[:400]

    def render(self, body):
        game, archive = body["game"], body["archive"]
        self.check(game)
        if not SAFE.match(archive) or "/" in archive:
            raise LookupError("bad archive name")
        extra = []
        for flag in ("--zone",):
            if body.get(flag.strip("-")):
                extra.append(flag)
        with lock_for(("render", game, archive)):
            files = media.render(self.cfg, game, archive, extra, bool(body.get("turntable")))
        stem = pathlib.Path(archive).stem
        return {"files": [f"/renders/{game}/{stem}/{f}" for f in files]}


def make_handler(app):
    cfg = app.cfg
    roots = {
        "icons": lambda game: cfg.cache_dir(game) / "icons",
        "renders": lambda game: cfg.cache_dir(game) / "renders",
        "media": lambda game: cfg.media / game,
    }
    api_get = {"games": app.games, "diff": app.diff, "search": app.search,
               "detail": app.detail, "browse": app.browse, "archives": app.archives}

    class Handler(BaseHTTPRequestHandler):
        server_version = "eq_datamine"

        def log_message(self, fmt, *args):
            pass

        def send(self, code, body, ctype="application/json"):
            if not isinstance(body, (bytes, bytearray)):
                body = json.dumps(body, separators=(",", ":")).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store" if ctype == "application/json" else "max-age=300")
            self.end_headers()
            self.wfile.write(body)

        def file(self, path):
            if not path.is_file():
                return self.send(404, {"error": "not found"})
            ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            self.send(200, path.read_bytes(), ctype)

        def do_GET(self):
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            parts = [p for p in u.path.split("/") if p]
            try:
                if not parts:
                    return self.file(WEB / "index.html")
                if parts[0] == "api" and len(parts) == 2 and parts[1] in api_get:
                    return self.send(200, api_get[parts[1]](q))
                if parts[0] == "static" and len(parts) == 2 and SAFE.match(parts[1]):
                    return self.file(WEB / parts[1])
                if parts[0] in roots and len(parts) >= 3 and parts[1] in cfg.games \
                        and all(SAFE.match(p) and p not in (".", "..") for p in parts[2:]):
                    return self.file(roots[parts[0]](parts[1]).joinpath(*parts[2:]))
                return self.send(404, {"error": "not found"})
            except (LookupError, ValueError) as e:
                return self.send(404, {"error": str(e)})
            except SystemExit as e:
                return self.send(500, {"error": str(e)})
            except Exception as e:  # noqa: BLE001 -- a local tool; say what broke
                traceback.print_exc()
                return self.send(500, {"error": f"{type(e).__name__}: {e}"})

        def do_POST(self):
            u = urlparse(self.path)
            if u.path != "/api/render":
                return self.send(404, {"error": "not found"})
            n = int(self.headers.get("Content-Length", 0))
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
                return self.send(200, app.render(body))
            except (LookupError, ValueError) as e:
                return self.send(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                return self.send(500, {"error": f"{type(e).__name__}: {e}"})

    return Handler


def serve(port=None, host="127.0.0.1"):
    cfg = Config()
    app = App(cfg)
    port = port or cfg.port
    httpd = ThreadingHTTPServer((host, port), make_handler(app))
    print(f"eq_datamine: http://{host}:{port}/")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
