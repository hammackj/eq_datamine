"""eq_datamine: snapshot, diff and show what EverQuest's client files say.

    datamine status                       games, installs, snapshots
    datamine snapshot live [--label L]    copy the install's data files now
    datamine prepatch live                keep the "before" side for the next patch
    datamine build [live] [--label L]     read snapshots into catalogs
    datamine diff live [OLD NEW]          what changed (default: the last two)
    datamine art live [OLD NEW]           before/after images, zone objects
    datamine icons [live]                 re-encode the icon sheets
    datamine render live ARCHIVE          draw the models in one archive
    datamine serve                        the local page, http://127.0.0.1:8790/

Games are `live` (EverQuest) and `legends` (EverQuest Legends), or their ids.
"""
import argparse
import datetime
import sys

from . import catalog, diff, media, server, tools
from .config import Config


def status(args):
    cfg = Config()
    for gid, g in cfg.games.items():
        try:
            gd = cfg.game_dir(gid)
            inst = str(gd)
        except SystemExit as e:
            inst = f"(none: {e})"
        labels = cfg.labels(gid)
        built = sum(catalog.is_current(catalog.path_of(cfg, gid, l)) for l in labels)
        print(f"{g['name']} [{g.get('short')}]  {gid}")
        print(f"  install    {inst}")
        print(f"  snapshots  {len(labels)}, {built} read" + (f", latest {labels[-1]}" if labels else ""))
        copy = cfg.prepatch / gid
        copies = sorted(p.name for p in copy.iterdir() if (p / "prepatch.json").is_file()) \
            if copy.is_dir() else []
        print(f"  pre-patch  {', '.join(copies) or 'none'}  ({copy})")


def snapshot(args):
    cfg = Config()
    gid = cfg.game(args.game)["id"]
    label = args.label or f"{datetime.date.today().isoformat()}-post-patch"
    tools.run("snapshot-client.py", "--game-dir", cfg.game_dir(gid), "--out", cfg.snapshots,
              "--game", gid, "--label", label, "--all-binaries")
    tools.run("zone-objects.py", "--game-dir", cfg.game_dir(gid),
              "--out", cfg.snapshot_dir(gid, label) / "zone-objects.json", check=False)
    catalog.build(cfg, gid, label)
    print(cfg.snapshot_dir(gid, label))


def prepatch(args):
    cfg = Config()
    gid = cfg.game(args.game)["id"]
    labels = cfg.labels(gid)
    label = args.label or (labels[-1] if labels else None)
    if not label:
        sys.exit("datamine: no snapshot yet; run `datamine snapshot` first")
    (cfg.prepatch / gid).mkdir(parents=True, exist_ok=True)
    tools.run("prepatch.py", label, "--game-dir", cfg.game_dir(gid), "--game", gid,
              "--copy-root", cfg.prepatch / gid, "--snapshots", cfg.snapshots)
    print(f"\nAfter the patch:  datamine snapshot {args.game}  then  datamine art {args.game}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="datamine", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status").set_defaults(fn=status)

    p = sub.add_parser("snapshot", help="copy the install's data files")
    p.add_argument("game")
    p.add_argument("--label")
    p.set_defaults(fn=snapshot)

    p = sub.add_parser("prepatch", help="keep the before side for the next patch")
    p.add_argument("game")
    p.add_argument("--label", help="the snapshot the install still matches (default: latest)")
    p.set_defaults(fn=prepatch)

    p = sub.add_parser("build", help="read snapshots into catalogs")
    p.add_argument("game", nargs="?")
    p.add_argument("--label")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=catalog.main_build)

    p = sub.add_parser("diff", help="what changed between two snapshots")
    p.add_argument("game")
    p.add_argument("old", nargs="?")
    p.add_argument("new", nargs="?")
    p.add_argument("--json", action="store_true")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=diff.main_diff)

    p = sub.add_parser("art", help="before/after images and zone objects for a patch")
    p.add_argument("game")
    p.add_argument("old", nargs="?")
    p.add_argument("new", nargs="?")
    p.set_defaults(fn=media.main_art)

    p = sub.add_parser("icons", help="re-encode the icon sheets")
    p.add_argument("game", nargs="?")
    p.set_defaults(fn=media.main_icons)

    p = sub.add_parser("render", help="draw the models in one archive")
    p.add_argument("game")
    p.add_argument("archive")
    p.add_argument("--turntable", action="store_true")
    p.add_argument("extra", nargs=argparse.REMAINDER)
    p.set_defaults(fn=media.main_render)

    p = sub.add_parser("serve", help="the local page")
    p.add_argument("--port", type=int)
    p.set_defaults(fn=lambda a: server.serve(a.port))

    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
