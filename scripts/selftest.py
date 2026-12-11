#!/usr/bin/env python3
"""Self-test on real saves: every report, then every edit into a temporary directory.

Checks: reports are produced, the edited save re-parses, only the edited hero records change,
artifacts are conserved, army counts and the build land where they should.

    python3 scripts/selftest.py SAVE [SAVE ...]
"""
import collections
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from homm3save import Save  # noqa: E402
from homm3save.edit import BUILDS, assemble, gear, set_army  # noqa: E402
from homm3save.format import parse_hero  # noqa: E402
from homm3save.report import state_report, threats_report  # noqa: E402
from homm3save.sources import sources_report  # noqa: E402


def in_record(save, hero, i):
    return hero["at"] <= i < hero["at"] + save.hero_stride


def changed_outside(save, original, heroes):
    """Bytes that differ from the original outside the given hero records."""
    return sum(1 for i in range(len(original)) if save.data[i] != original[i] and not any(in_record(save, h, i) for h in heroes))


def artifacts(save, owner):
    return collections.Counter(save.game.artifact_name(r) for h in save.heroes if h["owner"] == owner for _s, r in save.artifacts(h))


def counts_now(save, hero):
    return [c for t, c in parse_hero(save.data, save.hero_base, save.hero_stride, hero["id"])["army"]
            if t not in (0, 0xFFFFFFFF)]


def check(path):
    t0 = time.time()
    save = Save(path)
    player = save.human_flags["current"] if save.human_flags else 0
    mine = [h for h in save.heroes if h["owner"] == player]
    for text in (state_report(save), threats_report(save, player), sources_report(save, player)):
        assert len(text) > 200, "empty report"
    names = [h["name"] for h in mine]
    assert names and len(set(names)) == len(names), "hero names of player %d not sensible: %s" % (player, names)
    assert all(0 <= t["guild_level"] <= 5 and t["name"] for t in save.towns), "towns not sensible"
    original = bytes(save.data)
    notes = ["%d towns, %d heroes of player %d" % (len(save.towns), len(mine), player)]
    tmp = tempfile.mkdtemp(prefix="homm3selftest_")
    try:
        # ---- army: only the count bytes of the first hero move
        _what, changed = set_army(save, ("hero", names[0]), 500)
        counts = counts_now(save, mine[0])
        assert changed and counts and all(c == 500 for c in counts), "counts not set: %s" % counts
        assert changed_outside(save, original, [mine[0]]) == 0, "army edit touched other bytes"
        notes.append("army: %s -> 500 in %d slots" % (names[0], len(changed)))
        save.data[:] = original

        # ---- combos: conjured onto automatic heroes, conserved, confined to the player's hero records
        before = artifacts(save, player)
        worn = {save.game.artifact_name(r) for h in mine for s, r in save.artifacts(h) if s}
        todo = [c for c in sorted(save.game.combos) if c not in worn][:4]  # fewer when the heroes are full
        rep = None
        while todo:
            save.data[:] = original
            try:
                rep = assemble(save, player, [(None, c) for c in todo], conjure=True)
                break
            except SystemExit as e:
                if "fits no hero" not in str(e):
                    raise
                todo = todo[1:]
        if rep is None:
            notes.append("combos: skipped, no hero can host one")
        else:
            assert changed_outside(save, original, mine) == 0, "combo edit touched other bytes"
            after = artifacts(save, player)
            for _t, combo in rep["sets"]:
                assert after[combo] == before[combo] + 1, "%s missing after assembly" % combo
            for name, count in before.items():
                assert after[name] >= count - sum(1 for p, _ in rep["consumed"] if p == name), "%s lost" % name
            notes.append("combos: %d assembled, %d conjured, %d equipped, %d to backpacks" % (
                len(rep["sets"]), len(rep["conjured"]), len(rep["equipped"]), len(rep["backpack"])))
        save.data[:] = original

        # ---- gear on the hero with the emptiest backpack, written out and re-parsed
        H = min(mine, key=lambda h: sum(1 for s, _r in save.artifacts(h) if not s))
        rep = gear(save, H["name"], BUILDS["dragon"])
        assert changed_outside(save, original, [H]) == 0, "gear edit touched other bytes"
        out = os.path.join(tmp, os.path.basename(path))
        save.write(out)
        fresh = Save(out)
        worn = [fresh.game.artifact_name(r) for s, r in fresh.artifacts(fresh.hero(H["name"])) if s]
        assert all(b in worn for b in BUILDS["dragon"]), "build not worn after re-parse"
        assert fresh.hero(H["name"])["mana_left"] == fresh.hero(H["name"])["knowledge"] * 10, "mana not refilled"
        notes.append("gear: %s %s -> %s, mana %d" % (H["name"], rep["stats0"], rep["stats"], rep["mana"]))

        # ---- pictures without icons (needs Pillow): they must build
        from homm3save import pics
        if pics.Image is not None:
            built = [im for im in (pics.where_map(save, player), pics.parts_sheet(save, player), pics.gear_sheet(save, mine[:2])) if im is not None]
            assert built and all(im.width > 100 and im.height > 100 for im in built), "pictures not built"
            notes.append("pictures: %d built" % len(built))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "; ".join(notes) + " [%.1fs]" % (time.time() - t0)


def main(argv):
    ok = True
    for path in argv:
        try:
            print("OK   %s: %s" % (path, check(path)))
        except (AssertionError, SystemExit, ValueError) as e:
            ok = False
            print("FAIL %s: %s" % (path, e))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
