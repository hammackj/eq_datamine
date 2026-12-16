# EverQuest Legends datamining: what eqldb learned

eqldb (the EverQuest Legends database site, closed January 1, 2027) did
patch-day datamining for Legends from August to December 2026. Its code
and full database are archived at https://github.com/hammackj/eqldb. This
file keeps what that work established, so it survives eqldb and its repo.

## What came over from eqldb

| Here | From eqldb | What it is |
|---|---|---|
| `snapshots/everquest-legends/` | `snapshots/everquest-legends/` | 30 client snapshots, 2026-08-18 to 2026-12-10 |
| `media/everquest-legends/<label>/` | `assets/patch-media/` | Each patch's files.json, zone-objects.json, images.json, media.json, before/after PNGs and renders |
| `media/everquest-legends/patches.json` | `assets/patches.json` | Every patch row: field-level spell changes and the announcement text |
| `media/everquest-legends/eqldb-assets/` | `assets/` | Client-derived data: spell, item and ability icons, maps, spell models, creature renders, AA, artes, reincarnation, zone roster, item facts, item ids |
| `eq_datamine/tools/` | `tools/` at c855c5a | Every client-reading tool, byte for byte. prepatch.py has gained `--snapshots` here |

The pre-patch image copy lives in `~/eq-datamine-prepatch/<game>/`.
eqldb's older copies are kept outside this repository, on the machine that ran it:

- `2026-12-07-full-client-before-kunark` is the whole 11 GB client before Rulers of Kunark.
- `2026-11-17-before-client-move` is the install before the `client/` mirror appeared.

The tools came over unchanged, so some still write to eqldb paths
(`assets/...`, `build/...`). Point them at this repo's layout when you use
them.

Every tool here reads the game's own files, the snapshots, or the published
patch notes. Nothing reads logs, screenshots, websites' game data or network
traffic.

## Patch day

1. **Before** the patcher runs: `prepatch` on the last post-patch label. It
   takes the snapshot (if missing), `zone-objects.json` (if missing), and a
   sha256-checked copy of every loose image and `.s3d`/`.eqg`/`.zon`, about
   6,400 files and 5 GB. It stops if the install no longer matches the
   manifest.
2. **After**, with `<post>` as the new label:
   - `snapshot-client.py --label <post> --all-binaries`
   - `zone-objects.py --out snapshots/.../<post>/zone-objects.json`
   - `diff-client.py A B` (and `--json -`)
     - `| import-patches.py -` folds it into patches.json, which only grows.
     - `| patch-files.py - --out .../<post>/files.json` writes one sentence per file.
   - `zone-objects.py --diff A B --json ...`
   - `image-diff.py --old <copy> --new $GAME --pre A --post B --out ...`
   - `render-patch-media.py`: add a hand-written PATCHES entry for the
     zones, creatures, armor (`--textures-from globalNN_amr.s3d`) and
     weapons the patch added. Look at every render.
   - Rebuild the client tables: `import-spells.py --game eql`,
     `extract-spell-icons.py`, `import-achievements-client.py`,
     `import-faction-client.py`, `import-artes.py`, `import-reincarnation.py`.
   - `import-patch-notes.py` for the announcement.
   - Last, `prepatch` on `<post>`, which becomes the next baseline.

## Traps, each of which cost something once

**The before side**
- It exists only until the patcher runs. Snapshots fingerprint zone
  archives and images but keep neither. The 4 Nov baseline was taken
  minutes before the download.
- Hotfixes land between labels. On 18 Nov one emptied `client/` and patched
  four binaries. On 8 Dec, at 13:12, one changed `spells_us.txt`. A copy
  that already exists is "kept" by prepatch without re-checking the
  install, so hash the install against the manifest the day before.
  A hotfix between two snapshots gets its own patches.json row: import the
  diff, then set `date` to the patcher-log day.
- A hotfix can land while a snapshot is being taken. On 16 Dec one
  patched 10 files at 08:35 during a retake: the result held the new
  `uifiles` and the old `eqgame.exe` and `dbstr_us.txt`, a client that never
  existed. Before a snapshot, the last run in `.DownloadInfo.txt` must have
  ended ("Finished downloading" or "All files are up to date"). Afterwards,
  nothing but launcher logs and `.ini` files may be newer than the snapshot.
  A mixed snapshot is thrown away, never repaired.

**Proving the diff found everything**
- `<game>/.DownloadInfo.txt` is the patcher's own log. It is append-only
  across every launch, so split on the last `**** Starting at`. Its
  `Found N file(s) to update` and the `Replacing`/`Patching` lines say
  what that run touched. On 9 Sep 2026 it named 34 files and the diff found
  the same 34.
- These always differ and are not content: the launcher's self-update
  (LaunchPad), patcher logs, UI layouts and ini files, `debug.log` and
  `texture.txt`. Player `/output` dumps land in the game directory too.
  List them separately rather than dropping them.

**What the snapshot covers**
- Until 9 Sep 2026 the snapshot walked only the top level and
  `Resources/`, missing `uifiles/`, `sounds/`, `maps/`, `SpellEffects/`,
  `Textures/` and more: about 10,800 files. A diff across that date shows
  them as added. That is the widening, not a patch.
- `eqstr_us.txt` was fingerprinted but not kept until the 25 Aug evening
  patch moved it. Keep the bytes of any file something parses.
- `client/`, added 17 Nov 2026, is a staging mirror. 11,822 of 11,827
  files match their top-level twin; only the four binaries and `eqhost.txt`
  (which points at staging) differ. Fold an identical `client/X` into `X`,
  or a patch page gets 11k rows and image-diff crashes on
  `kob_chr.s3d`.
- `maps/<subdir>/` folders are player map sets. Skip them.

**The spell file**
- `spells_us.txt` keeps changing width: 174 to 190 columns on 17 Nov
  (16 inserted before the effects string), 191 on 1 Dec (one at 189), then
  192 on 16 Dec (one at 190).
  Align row by row, and fail loudly on a width you don't know.
- The game's spell window miscomputes formulas 106–138: Torment of Argli
  shows +6049, but the true effect is -2 per tick (107/108/120/122 decrease
  by 1/2/5/12 a tick, as in EQEmu). Never "fix" data to match the window.
- `--game` for the client tables is the token `eql`. "EverQuest Legends"
  relabels every row.

**dbstr_us.txt**
- Rows are `id^type^text^0^`, and the id is scoped per type. Type 1 is AA
  name, 4 AA rank description, 6 spell description, 8 race lore, 11 race
  name, 12 race plural, 16 augment slot type, 27 spell name, 45 the
  `Race:`/faction tag. The same id in two types is two unrelated records.
  (15 Sep: AA 18 "Point Blank Fire" and race-lore 18 "You really enjoy
  data mining, don't you?" are not linked.)
- A toggle AA is two entries: an enabled chain plus a far-off
  `<name>: Disabled` twin (Symphonic Aura 49901–49908, twin 49909). The
  9 Sep 2026 patch notes say the Disabled ranks were removed, but the client
  did it for 3 abilities; 51 names still end in `: Enabled`/`: Disabled`.
  Filter them on any import.
- Rank text can be a template (`*@`, `%N`, `#1`, `$2`; Turn Summoned at
  1462 is one row for every rank). A block's length is then not the rank
  count. dbstr has no AA costs at all.
- Reincarnation passives are templated (`#1`..`#3`). The numbers come
  only from the AA window.

**Other tables**
- `racedata.txt` is keyed by (race id, gender); column 1 is gender. Keyed
  by race alone, Legends against live EQ "differs" in 66 races; properly
  keyed it is 18 entries over 14 races. Column 50 is the 3-letter model
  tag; 56 indexes dbstr type 45.
- Achievements: the 1 Dec patch renamed category Ruins to Rulers of Kunark
  (63 moved) and changed one Explorer requirement from a task to an item.
  eqldb's differ compared neither, so patches.json undercounts that patch.

**Zones and models**
- Five zones use a text EQTZ `.zon` (commonlands, steamfontmts, toxxulia,
  mistythicket, neighborhood). Record them as unreadable with their hash.
- A render that looks right is not a check. `.mds` models sometimes need z
  negated; check that the legs point down. Equipment meshes lie along x, so
  check the long axis before choosing a yaw. Apply yaw after the z-up to
  y-up swap. Clip terrain height ramps to the 3rd–99th percentile.

**Patch rows**
- A patch arrives as two rows: the announcement (by date, before any
  snapshot exists) and the diff (by snapshot label). The diff row adopts
  and clears the announcement-only row for its date, if that row has no
  `previous`. Two real patches on one day must not clear each other.
- An empty section is not "no change". A differ that could not compare a
  section says `not_compared`; a `--files-only` diff keeps what the row held.

## Patch history in brief

- 9 Sep 2026: the toggle AAs; Symphonic Aura 8 ranks, Spell Casting
  Subtlety 3, Reaching Notes 6.
- 15 Sep: `racedata.txt` moved; Master of All became 1 rank at 10.
- 22 Oct: house_items00–09 re-pivoted (2,349 meshes moved, 4 new).
- 17 Nov: `client/` mirror; spells 190 columns.
- 1 Dec: Rulers of Kunark in the client; spells 191 columns.
- 8 Dec: Rulers of Kunark launched. A hotfix at 13:12 changed spells.
- 10 Dec: Kerran starting standing with 5 Cabilis factions -1000 → -50;
  Venril Sathir's faction ceiling 2000 → -501.
- 16 Dec: spells 192 columns (one at 190). Sacrifice now costs an unspent
  AA point; Kunark ports renamed. Hotfix at 08:35: Sacrifice's text, and
  Foreign Quarter Inhabitants renamed Foreign Explorers.
