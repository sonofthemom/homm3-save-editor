"""Where the parts of combination artifacts are: other heroes, Black Markets, creature banks, the map."""
import collections

from .format import COLORS, bank_entrances, black_markets, creature_banks, onmap_artifacts


def links(save):
    """Ends of two-way monoliths (by subtype) and subterranean gates (paired by x, y)."""
    mono, gates = collections.defaultdict(list), collections.defaultdict(list)
    for i in range(len(save.objects) - 1):
        c = save.class_of(i)
        if c == "MONOLITH_TWO_WAY":
            mono[save.defs[save.objects[i + 1][0]]["sub"]].append(tuple(save.objects[i][1:]))
        elif c == "SUBTERRANEAN_GATE":
            gates[(save.objects[i][1], save.objects[i][2])].append(tuple(save.objects[i][1:]))
    return [v for v in list(mono.values()) + list(gates.values()) if len(v) >= 2]


def walk(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1])) if a[2] == b[2] else None


def dist_route(A, B, L):
    """(tiles, route) for a straight line plus at most two hops; (None, None) across levels without a hop."""
    best = walk(A, B)
    route = "direct" if best is not None else None
    for v in L:
        for a in v:
            d1 = walk(A, a)
            if d1 is None:
                continue
            for b in v:
                if b is a:
                    continue
                d2 = walk(b, B)
                if d2 is not None and (best is None or d1 + d2 < best):
                    best, route = d1 + d2, "hop %s->%s" % (a, b)
    for v1 in L:
        for v2 in L:
            if v1 is v2:
                continue
            for a in v1:
                d1 = walk(A, a)
                if d1 is None:
                    continue
                for b in v1:
                    if b is a:
                        continue
                    for c in v2:
                        d2 = walk(b, c)
                        if d2 is None:
                            continue
                        for e in v2:
                            if e is c:
                                continue
                            d3 = walk(e, B)
                            if d3 is not None and (best is None or d1 + d2 + d3 < best):
                                best, route = d1 + d2 + d3, "two hops"
    return best, route


def dist(A, B, L):
    return dist_route(A, B, L)[0]


def at(pos):
    return "@(%d,%d,%d)" % pos


def scan(save):
    """Black Market stock, creature banks with rewards, artifacts still lying on the map.
    The market table is matched to the market objects in map order (INFERRED, one game)."""
    game, d = save.game, save.data
    _m, lists = black_markets(d, game.artifact_by_id)
    bms = [save.objects[i][1:] for i, c in enumerate(save.obj_class) if c == "BLACK_MARKET"]
    market = [(bms[k] if k < len(bms) else None, [game.artifact_by_id[a] for a in l if a != 0xFFFFFFFF])
              for k, l in enumerate(lists)]
    _bt, recs = creature_banks(d, save.heroes[-1]["at"] + save.hero_stride, game.artifact_by_id)
    ent = bank_entrances(d, save.obj_class, len(recs))
    banks = []
    for k, (_p, types, counts, res, _rcre, arts) in enumerate(recs):
        for oi, st, _sub in ent.get(k, []):
            banks.append({"pos": tuple(save.objects[oi][1:]), "cleared": st >> 24 == 0xFE,
                          "guards": [(game.creatures.get(t, {}).get("name", "?%d" % t), c) for t, c in zip(types, counts) if t != -1],
                          "arts": [game.artifact_by_id.get(a) for a in arts if a in game.artifact_by_id]})
    onmap = [(game.artifact_by_id[a], tuple(pos)) for a, pos in onmap_artifacts(d, save.obj_class, save.objects, game.artifact_by_id)]
    return {"markets": market, "banks": banks, "onmap": onmap, "bank_records": len(recs),
            "banks_located": len({b["pos"] for b in banks})}


def analyze(save, player, refs=()):
    """Everything about the player's combination artifacts: for each combination who carries it
    (None unless assembled) and, per part, who holds it or where it can be got as
    [(part, holders, [(kind, text)])]; kind is enemy, market, bank or onmap. Plus the scanned
    sources, the reference heroes and what every hero carries."""
    game = save.game
    mine = [h for h in save.heroes if h["owner"] == player]
    inv = {h["name"]: [game.artifact_name(r) for _s, r in save.artifacts(h)] for h in save.heroes if h["owner"] != 255}
    worn_by = {n: h["name"] for h in mine for s, r in save.artifacts(h) if s for n in [game.artifact_name(r)]}
    pool = collections.Counter(n for h in mine for n in inv[h["name"]])
    S = scan(save)
    L = links(save)
    named = [save.hero(n) for n in refs]
    ref = named or sorted(mine, key=lambda h: -game.army_value(h["army"]))[:2]
    names = [h["name"] for h in ref]

    def pos(o):
        return (o["x"], o["y"], o["z"])

    def away(p):
        return ", ".join("%s %st" % (n, d) if d is not None else "%s -" % n for n, h in zip(names, ref)
                         for d in [dist(pos(h), p, L)])

    combos = {}
    for combo, parts in sorted(game.combos.items()):
        rows = []
        for p in parts:
            holders = [h["name"] for h in mine if p in inv[h["name"]]]
            src = []
            if not holders:
                for h in save.heroes:
                    if h["owner"] != 255 and h["owner"] != player and p in inv[h["name"]]:
                        src.append(("enemy", "enemy %s %s L%d %dk %s: %s" % (
                            COLORS[h["owner"]], h["name"], h["level"], game.army_value(h["army"]) // 1000, at(pos(h)), away(pos(h)))))
                for mpos, stock in S["markets"]:
                    if p in stock:
                        src.append(("market", "market %s: %s" % (at(mpos), away(mpos)) if mpos else "market (position unknown)"))
                seen = set()
                for b in S["banks"]:
                    if p in b["arts"] and not b["cleared"] and b["pos"] not in seen:
                        seen.add(b["pos"])
                        src.append(("bank", "bank %s guards %s: %s" % (
                            at(b["pos"]), "+".join("%s x%d" % g for g in b["guards"]), away(b["pos"]))))
                for name, op in S["onmap"]:
                    if name == p:
                        src.append(("onmap", "on map %s: %s" % (at(op), away(op))))
            rows.append((p, holders, src))
        combos[combo] = {"carrier": worn_by.get(combo), "parts": rows}
    return {"player": player, "combos": combos, "scan": S, "refs": names, "heroes": len(mine),
            "items": sum(pool.values()), "carried": {n: set(v) for n, v in inv.items()}}


def sources_report(save, player, refs=()):
    """Combination artifacts: what the player owns, what is missing and every known source of each
    missing part, with the distance from the reference heroes."""
    A = analyze(save, player, refs)
    S = A["scan"]
    carrier = {c: i["carrier"] for c, i in A["combos"].items()}
    done = sorted("%s (%s)" % (c, carrier[c]) for c in save.game.combos if carrier.get(c))
    ready, partial = [], []
    for combo, info in A["combos"].items():
        if info["carrier"]:
            continue
        have = [(p, holders) for p, holders, _src in info["parts"] if holders]
        miss = [(p, src) for p, holders, src in info["parts"] if not holders]
        if not miss:
            ready.append("%s: %s" % (combo, "; ".join("%s(%s)" % (p, ",".join(hs)) for p, hs in have)))
            continue
        lines = ["%s: have %d/%d - %s" % (combo, len(have), len(info["parts"]),
                                           "; ".join("%s(%s)" % (p, ",".join(hs)) for p, hs in have) or "no parts")]
        for p, src in miss:
            lines.append("   MISSING %-28s -> %s" % (p, " | ".join(text for _kind, text in src) or "no known source"))
        partial.append("\n".join(lines))
    out = ["== ARTIFACTS of %s: %d heroes, %d items" % (COLORS[A["player"]], A["heroes"], A["items"]),
           "   markets %d, banks located %d/%d, artifacts on map %d (on-map detection is INFERRED: confirm in game)" % (
               len(S["markets"]), S["banks_located"], S["bank_records"], len(S["onmap"])),
           "   distances from: %s" % ", ".join(A["refs"]),
           "\n== COMBINATIONS already assembled: %d%s" % (len(done), ": " + ", ".join(done) if done else ""),
           "\n== COMBINATIONS ready to assemble: %d" % len(ready)]
    out += ["   " + r for r in ready]
    out.append("\n== COMBINATIONS with missing parts: %d" % len(partial))
    out += partial
    out.append("\n== ON-MAP ARTIFACTS (%d)" % len(S["onmap"]))
    out += ["   %-28s %s" % (name, at(p)) for name, p in sorted(S["onmap"], key=lambda x: (x[1][2], x[1][1], x[1][0]))]
    return "\n".join(out)
