"""Where things are: the games, their installs, and this app's own folders.

`datamine.json` at the top of the checkout names each game's install. It
holds local paths, so it is not tracked; `datamine.example.json` is.
"""
import json
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
PKG = pathlib.Path(__file__).resolve().parent
TOOLS = PKG / "tools"
DATA = PKG / "data"
WEB = ROOT / "web"

# The game ids are the snapshot folder names both eqdb and eqldb already used,
# so their history drops in unchanged.
DEFAULT_GAMES = {
    "everquest": {
        "name": "EverQuest",
        "short": "Live",
        "game_dir": "",
    },
    "everquest-legends": {
        "name": "EverQuest Legends",
        "short": "Legends",
        "game_dir": "",
    },
}


# Within a day: the before side, the patch, then a hotfix's before side; a
# second patch the same day ("-2") comes after the first. Alphabetical order
# puts post-patch before pre-patch, which compares a patch against the wrong day.
_PHASE = {"baseline": 0, "pre-patch": 0, "post-patch": 1, "pre-hotfix": 2, "post-hotfix": 3}


def label_key(label):
    import re
    m = re.match(r"^(\d{4}-\d\d-\d\d)-?(.*?)(?:-(\d+))?$", label)
    if not m:
        return (label, 0, 0, label)
    return (m.group(1), int(m.group(3) or 1), _PHASE.get(m.group(2), 1), label)


class Config:
    def __init__(self, path=None):
        self.path = pathlib.Path(path or os.environ.get("DATAMINE_CONFIG") or ROOT / "datamine.json")
        raw = {}
        if self.path.is_file():
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.snapshots = self._dir(raw.get("snapshots", "snapshots"))
        self.cache = self._dir(raw.get("cache", "cache"))
        # Before/after images, renders and patch notes kept per patch. Game art,
        # so not tracked, and not regenerable once the before side is gone.
        self.media = self._dir(raw.get("media", "media"))
        # Pre-patch copies of loose images and model archives are gigabytes;
        # they live outside the checkout.
        self.prepatch = pathlib.Path(os.path.expanduser(
            raw.get("prepatch_copies", "~/eq-datamine-prepatch")))
        self.port = int(raw.get("port", 8790))
        self.games = {}
        for gid, base in DEFAULT_GAMES.items():
            g = dict(base)
            g.update(raw.get("games", {}).get(gid, {}))
            g["id"] = gid
            self.games[gid] = g
        for gid, g in raw.get("games", {}).items():
            if gid not in self.games:
                self.games[gid] = dict(g, id=gid)

    def _dir(self, value):
        p = pathlib.Path(os.path.expanduser(value))
        return p if p.is_absolute() else ROOT / p

    def game(self, gid):
        if gid in self.games:
            return self.games[gid]
        # Short names on the command line: live, legends.
        for g in self.games.values():
            if gid.lower() in (g.get("short", "").lower(), g["name"].lower()):
                return g
        raise SystemExit(f"datamine: no game {gid!r}; known: {', '.join(self.games)}")

    def game_dir(self, gid):
        d = self.game(gid).get("game_dir")
        if not d:
            raise SystemExit(f"datamine: no game_dir for {gid} in {self.path.name}")
        p = pathlib.Path(os.path.expanduser(d))
        if not (p / "spells_us.txt").is_file():
            raise SystemExit(f"datamine: {p} is not an EverQuest install (no spells_us.txt)")
        return p

    def snapshot_dir(self, gid, label=None):
        d = self.snapshots / gid
        return d / label if label else d

    def labels(self, gid):
        d = self.snapshot_dir(gid)
        if not d.is_dir():
            return []
        return sorted((p.name for p in d.iterdir() if (p / "manifest.json").is_file()), key=label_key)

    def cache_dir(self, gid, label=None):
        d = self.cache / gid
        return d / label if label else d
