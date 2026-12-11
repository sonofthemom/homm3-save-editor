# homm3-save-editor

An agent skill that reads and edits Heroes of Might and Magic III / Horn of the Abyss save
files (`.GM1`): game-state reports, combination-artifact shopping lists, and hero edits (army
sizes, assembling artifact sets, equipping a full build). Python 3.8+, standard library only.

## Install

```sh
npx skills add sonofthemom/homm3-save-editor
# or by hand
git clone https://github.com/sonofthemom/homm3-save-editor ~/.agents/skills/homm3-save-editor
```

The skill directory is the repository root (`SKILL.md` at the top level).

## Use

```sh
python3 scripts/homm3save.py find
python3 scripts/homm3save.py report  AUTOSAVE.GM1
python3 scripts/homm3save.py sources AUTOSAVE.GM1
python3 scripts/homm3save.py edit army   COPY.GM1 --hero Vidomina --count 500 --out V500.GM1
python3 scripts/homm3save.py edit combos COPY.GM1 --main Ranloo --out SETS.GM1
python3 scripts/homm3save.py edit gear   COPY.GM1 --hero Thunar --build dragon --out THUNAR.GM1
```

As a library:

```python
from homm3save import Save
save = Save("AUTOSAVE.GM1")
print(save.date, [(t["name"], t["owner"]) for t in save.towns])
```

Commands never modify their input unless `--in-place` is given (a `.bak` copy is kept).
Every edit is verified by re-parsing the result and by an artifact conservation check.

## Status

- Verified on Horn of the Abyss 1.8.1 saves (format 44.11). Other HotA versions and SoD saves
  are untested; the parser finds blocks by signature, so an unsupported file is reported, not
  silently misread.
- Edits were loaded by the game: autosaves it wrote afterwards still carry the assembled
  combinations and the equipped build.
- Read, not written: resources, towns, the map. Not decoded: tiles, paths, events, quests.
- `python3 scripts/selftest.py SAVE...` runs every report and edit on real saves in a temporary
  directory and checks the invariants.

Layout of the save format: `references/format.md`. Recipes: `references/workflows.md`.

## Layout

```
SKILL.md                 instructions for the agent
scripts/homm3save.py     command line
scripts/homm3save/       format.py (parsing), edit.py, sources.py, report.py, locate.py, gamedata.py
scripts/selftest.py      self-test on real saves
data/*.json              derived game tables: artifact ids, slots and bonuses, creatures, spells,
                         hero classes, buildings, map object classes
references/              format.md, workflows.md
```

## License

MIT. The data tables are derived from three MIT-licensed projects (h3sed, Siniskalc, h3mtxt);
see `THIRD_PARTY_NOTICES.md`. Heroes of Might and Magic III is a trademark of Ubisoft;
Horn of the Abyss is a fan-made expansion by its own team. This project contains no game assets.
