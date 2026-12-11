#!/usr/bin/env python3
"""Heroes III / Horn of the Abyss saves: inspect, analyze, edit.

    homm3save.py find
    homm3save.py info|report|threats|sources SAVE [--player N]
    homm3save.py edit army   SAVE (--hero NAME | --town NAME) --count N [--out FILE | --in-place]
    homm3save.py edit combos SAVE [--player N] [--sets "Combination[@Hero], ..."] [--conjure] [--main A,B] [--out FILE | --in-place]
    homm3save.py edit gear   SAVE --hero NAME [--build dragon|angelic | --artifacts "A, B, ..."] [--out FILE | --in-place]

Without --player the human player whose turn it is. Edits write a NEW file next to the source unless
--out is given; --in-place overwrites the source after keeping a .bak copy.
"""
import argparse
import collections
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from homm3save import Save  # noqa: E402
from homm3save import locate  # noqa: E402
from homm3save.edit import BUILDS, SLOTS, assemble, gear, set_army  # noqa: E402
from homm3save.format import COLORS  # noqa: E402
from homm3save.report import date_str, info, state_report, threats_report  # noqa: E402
from homm3save.sources import sources_report  # noqa: E402


def player_of(save, player):
    if player is not None:
        if not 0 <= player <= 7 or save.setup["colors"][player] == 0xFF:
            raise SystemExit("player %d is not in this game (in game: %s)" % (
                player, ", ".join(COLORS[c] for c in range(8) if save.setup["colors"][c] != 0xFF)))
        return player
    return save.human_flags["current"] if save.human_flags else 0


def ready_sets(save, player):
    game = save.game
    pool = collections.Counter(game.artifact_name(r) for h in save.heroes if h["owner"] == player for _s, r in save.artifacts(h))
    worn = {n for h in save.heroes if h["owner"] == player for n in (game.artifact_name(r) for s, r in save.artifacts(h) if s)}
    return [(None, c) for c, parts in sorted(game.combos.items()) if all(pool[p] for p in parts) and c not in worn]


def parse_sets(text):
    out = []
    for item in text.split(","):
        item = item.strip()
        if not item:
            continue
        combo, _, target = (x.strip() for x in item.partition("@"))
        out.append((target or None, combo))
    return out


def output_path(src, out, inplace, tag):
    stem, ext = os.path.splitext(src)
    if inplace:
        bak = stem + ".bak" + ext
        if not os.path.exists(bak):
            shutil.copy2(src, bak)
        return src, bak
    dst = out or stem + "_" + tag + ext
    if os.path.exists(dst) and out:
        raise SystemExit("%s exists; choose another --out" % dst)
    return dst, None


def describe(save, name):
    game = save.game
    h = save.hero(name)
    items = save.artifacts(h)
    L = ["%s (%s, L%d, %s): A/D/P/K %d/%d/%d/%d, mana %d/%d, army %s (value %d)" % (
        name, game.hero_classes.get(h["class"], {}).get("name", "?"), h["level"],
        save.town_of(h)["name"] if save.town_of(h) else "on map", h["attack"], h["defense"], h["power"], h["knowledge"],
        h["mana_left"], h["knowledge"] * 10, game.army_str(h["army"])[1], game.army_value(h["army"])),
        "   worn: %s" % (", ".join("%s: %s" % (s, game.artifact_name(r)) for s, r in items if s) or "-"),
        "   pack: %s" % (", ".join("%s x%d" % kv for kv in sorted(collections.Counter(
            game.artifact_name(r) for s, r in items if not s).items())) or "-")]
    return L


def finish(original, save, dst, title):
    """Write, re-parse the result and report what changed."""
    save.write(dst)
    check = Save(dst)
    changed = sum(a != b for a, b in zip(original, check.data))
    print("%s -> %s (%d bytes, %d differ from the source, re-parsed OK)" % (title, dst, os.path.getsize(dst), changed))
    return check


def main(argv=None):
    ap = argparse.ArgumentParser(prog="homm3save", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("info", "report", "threats", "sources"):
        p = sub.add_parser(name, help={"info": "map, date, players", "report": "full game state",
                                       "threats": "who can reach which town", "sources": "combination artifacts and where to get the parts"}[name])
        p.add_argument("save")
        if name != "report":
            p.add_argument("--player", type=int, help="colour 0-7 (default: the human player whose turn it is)")
        if name == "sources":
            p.add_argument("--refs", help="heroes the distances are measured from, e.g. Ranloo,Vidomina (default: two strongest)")
    sub.add_parser("find", help="locate saves on this machine")
    p = sub.add_parser("pics", help="pictures: where the missing parts are, the sets with icons, hero inventories")
    p.add_argument("save")
    p.add_argument("--player", type=int, help="colour 0-7 (default: the human player whose turn it is)")
    p.add_argument("--hero", help="inventory sheet for these heroes only (default: all heroes of the player)")
    p.add_argument("--what", dest="kinds", help="comma list of where, parts, gear, gallery (default: where, parts, gear)")
    p.add_argument("--out", help="output directory (default: pics_<save name>/ in the current directory)")
    p.add_argument("--game-dir", help="game folder with Data/H3ab_bmp.lod for the icons (default: found automatically)")
    p.add_argument("--lang", choices=("en", "ru"), default="en", help="wording of the labels")
    e = sub.add_parser("edit", help="write a modified copy").add_subparsers(dest="what", required=True)
    p = e.add_parser("army", help="set the size of every army slot")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--hero")
    g.add_argument("--town", help="the town garrison (not the army of a garrisoned hero)")
    p.add_argument("save")
    p.add_argument("--count", type=int, required=True)
    p = e.add_parser("combos", help="assemble combination artifacts and re-distribute backpacks")
    p.add_argument("save")
    p.add_argument("--player", type=int)
    p.add_argument("--sets", help='e.g. "Titan\'s Thunder@Darkstorn, Statue of Legion"; default: every combination whose parts are all owned; @Hero picks the carrier')
    p.add_argument("--conjure", action="store_true", help="create missing parts out of thin air (needs --sets)")
    p.add_argument("--main", help="A,B: A gives up the backpack to the pool; A and B are stripped for parts first and last and served last, e.g. Ranloo,Vidomina")
    p = e.add_parser("gear", help="equip one hero with a full build")
    p.add_argument("save")
    p.add_argument("--hero", required=True)
    p.add_argument("--build", choices=sorted(BUILDS))
    p.add_argument("--artifacts", help="custom build, e.g. \"Angelic Alliance, Elixir of Life, Wizard's Well\"")
    for p in e.choices.values():
        p.add_argument("--out", help="output file (default: <save>_<army|combos|gear>.<ext>)")
        p.add_argument("--in-place", action="store_true", help="overwrite the source; a .bak copy is kept")
    a = ap.parse_args(argv)

    if a.cmd == "find":
        print(locate.report())
        return
    t0 = time.time()
    save = Save(a.save)
    if a.cmd == "info":
        print("\n".join(info(save)))
    elif a.cmd == "report":
        print(state_report(save))
    elif a.cmd == "threats":
        print(threats_report(save, player_of(save, a.player)))
    elif a.cmd == "sources":
        refs = [r.strip() for r in a.refs.split(",")] if a.refs else []
        print(sources_report(save, player_of(save, a.player), refs))
    elif a.cmd == "pics":
        from homm3save import pics
        if pics.Image is None:
            raise SystemExit("pictures need Pillow: pip install Pillow")
        player = player_of(save, a.player)
        kinds = [w.strip() for w in a.kinds.split(",")] if a.kinds else ["where", "parts", "gear"]
        folders = [a.game_dir] if a.game_dir else locate.game_dirs()
        icons = None
        if folders and os.path.isfile(os.path.join(folders[0], "Data", "H3ab_bmp.lod")):
            icons = pics.Icons(folders[0])
        heroes = [save.hero(n.strip()) for n in a.hero.split(",")] if a.hero else sorted(
            (h for h in save.heroes if h["owner"] == player), key=lambda h: -save.game.army_value(h["army"]))
        out_dir = a.out or "pics_" + os.path.splitext(os.path.basename(save.path))[0]
        made = pics.make(save, kinds, out_dir, player, heroes, icons, a.lang)
        for kind, path in made.items():
            print("%-8s %s" % (kind, path))
        if not icons:
            print("no game folder with Data/H3ab_bmp.lod found: icons are placeholders (pass --game-dir)")
        if "parts" in kinds and "parts" not in made:
            print("parts: nothing to show, every combination is assembled")
    else:
        tag = a.what
        dst, bak = output_path(save.path, a.out, a.in_place, tag)
        original = bytes(save.data)
        if a.what == "army":
            if not 0 <= a.count <= 2_000_000_000:
                raise SystemExit("--count must be 0..2000000000")
            what, changed = set_army(save, ("hero", a.hero) if a.hero else ("town", a.town), a.count)
            print("%s: %s -> %d" % (what, ", ".join("%s %d" % c for c in changed), a.count))
            check = finish(original, save, dst, "army")
            if a.hero:
                print("\n".join(describe(check, a.hero)))
            else:
                print("garrison now: %s" % check.game.army_str(check.town(a.town)["garrison"])[1])
        elif a.what == "combos":
            player = player_of(save, a.player)
            sets = parse_sets(a.sets) if a.sets else ready_sets(save, player)
            if a.conjure and not a.sets:
                raise SystemExit("--conjure needs an explicit --sets list")
            if not sets:
                raise SystemExit("nothing to assemble: no combination of %s has all its parts" % COLORS[player])
            rep = assemble(save, player, sets, conjure=a.conjure, main=[m.strip() for m in a.main.split(",")] if a.main else [])
            print("player %s | %s | %s" % (COLORS[player], save.path, date_str(save)))
            for target, combo in rep["sets"]:
                b = save.game.bonus.get(combo, [0] * 4)
                print("  %-10s <- %-24s %s" % (target, combo, " ".join("%+d %s" % (v, n) for v, n in zip(b, ("atk", "def", "pow", "kn")) if v) or "(no primary stats)"))
            print("CONJURED (did not exist in the save): %s" % (", ".join("%s (%s)" % x for x in rep["conjured"]) or "none"))
            print("CONSUMED: %s" % (", ".join("%s from %s" % x for x in rep["consumed"]) or "none"))
            print("EQUIPPED from the backpacks: %d | left for backpacks: %d%s" % (
                len(rep["equipped"]), len(rep["backpack"]),
                ": " + ", ".join(rep["backpack"]) if 0 < len(rep["backpack"]) <= 12 else ""))
            for name, worn, pack, stats0, stats, res, w, pk in rep["heroes"]:
                print("%-10s worn -> %2d, backpack -> %2d | A/D/P/K %s -> %s | reserved %s" % (name, worn, pack, stats0, stats, res))
                print("      worn: %s" % (", ".join("%s: %s" % (SLOTS[k], nm) for k, nm in w) or "-"))
                if pk:
                    print("      pack: %s" % ", ".join("%s x%d" % kv for kv in pk))
            check = finish(original, save, dst, "combos")
            after = collections.Counter(n for H in check.heroes if H["owner"] == player for n in (check.game.artifact_name(r) for _s, r in check.artifacts(H)))
            assert all(after[combo] >= 1 for _t, combo in rep["sets"])
        else:
            build = [x.strip() for x in a.artifacts.split(",")] if a.artifacts else BUILDS[a.build] if a.build else BUILDS["dragon"]
            rep = gear(save, a.hero, build)
            print("%s <- %s" % (rep["hero"], ", ".join(rep["build"])))
            check = finish(original, save, dst, "gear")
            print("\n".join(describe(check, a.hero)))
            print("   stats %s -> %s, mana -> %d, reserved-slot counters %s, moved to the backpack: %s" % (
                rep["stats0"], rep["stats"], rep["mana"], rep["reserved"], ", ".join(rep["to_backpack"]) or "nothing"))
        if bak:
            print("backup of the original: %s" % bak)
    if a.cmd != "find":
        print("[%s, parsed in %.1fs]" % (os.path.basename(save.path), time.time() - t0))



if __name__ == "__main__":
    try:
        main()
    except KeyError as e:  # unknown hero or town: a message instead of a traceback
        if e.args and str(e.args[0]).startswith(("no hero named", "no town named")):
            raise SystemExit(e.args[0])
        raise
    except ValueError as e:  # not a Heroes 3 save, truncated gzip stream
        raise SystemExit(e)
    except OSError as e:  # missing file, unwritable output
        raise SystemExit(e)
