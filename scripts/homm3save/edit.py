"""Editing heroes: army sizes, combination artifacts, whole builds.

Every function mutates `save.data` only; the caller decides where the result goes (Save.write).
Invariant kept by every edit: artifacts are conserved. Stored primary skills include the bonuses of
worn artifacts (the game keeps them that way), so they are shifted whenever a worn artifact changes.
"""
import collections
import difflib
import struct

from .format import EMPTY, FIXED_SLOTS, HERO_SLOTS, u16, u32

SLOTS = HERO_SLOTS[:19]
GROUPS = ("helm", "cloak", "neck", "weapon", "shield", "armor", "hand", "feet", "side")
MACHINES = ("Ballista", "Ammo Cart", "First Aid Tent")
GRANTED = {"Titan's Thunder": "Titan's Lightning Bolt", "Armageddon's Blade": "Armageddon"}
# name -> [artifacts]: one relic taking most of the slots, mana every day, tomes
BUILDS = {
    "dragon": ["Power of the Dragon Father", "Wizard's Well", "Tome of Earth", "Tome of Air"],
    "angelic": ["Angelic Alliance", "Elixir of Life", "Wizard's Well", "Tome of Air"],
}


def suggest(name, names):
    """' (did you mean X?)' for the closest known name, else ''."""
    close = difflib.get_close_matches(name, list(names), n=1)
    return " (did you mean %s?)" % close[0] if close else ""


class Hero:
    """Artifact slots, backpack, reserved-slot counters and primary skills of one hero record."""

    def __init__(self, h, d, game):
        self.name, self.c, self.h, self.game = h["name"], h["at"], h, game
        c0 = h["at"]
        self.slots = [bytes(d[c0 + 408 + 8 * k:c0 + 416 + 8 * k]) for k in range(19)]
        self.pack = [bytes(d[c0 + 560 + 8 * k:c0 + 568 + 8 * k]) for k in range(64)]
        self.res = list(d[c0 + 1073:c0 + 1082])
        self.stats = list(d[c0 + 264:c0 + 268])
        self.stats0 = list(self.stats)

    @staticmethod
    def empty(raw):
        return u16(raw, 0) == 0xFFFF

    def name_of(self, raw):
        return self.game.artifact_name(raw)

    def worn(self):
        """[(slot index, name)] of everything worn except war machines, catapult and spell book."""
        return [(k, self.name_of(r)) for k, r in enumerate(self.slots) if k not in FIXED_SLOTS and not self.empty(r)]

    def fullness(self):
        return len(self.worn()) + sum(self.res)

    def packsize(self):
        return sum(1 for r in self.pack if not self.empty(r))

    def free(self, g):
        return sum(1 for k, s in enumerate(SLOTS) if s == g and self.empty(self.slots[k])) - self.res[GROUPS.index(g)]

    def shift(self, b):
        lo = (0, 0, 1, 1)
        self.stats = [min(99, max(lo[k], self.stats[k] + b[k])) for k in range(4)]

    def knows(self, raw):
        """Does the hero have the spell written on this scroll?"""
        _a, b, c = struct.unpack("<HHI", raw)
        return ((c & 0xFFFF) if c != 0xFFFFFFFF else b) in self.h["spells_book"]

    def stow(self, raw):
        """Into the first free backpack cell; False if the backpack is full."""
        k = next((k for k, r in enumerate(self.pack) if self.empty(r)), None)
        if k is None:
            return False
        self.pack[k] = raw
        return True

    def write(self, d):
        c = self.c
        for k in range(19):
            d[c + 408 + 8 * k:c + 416 + 8 * k] = self.slots[k]
        for k in range(64):
            d[c + 560 + 8 * k:c + 568 + 8 * k] = self.pack[k]
        d[c + 1073:c + 1082] = bytes(self.res)
        d[c + 264:c + 268] = bytes(self.stats)


def raw_of(game, name):
    return struct.pack("<HHI", game.artifacts[name]["id"], 0, 0xFFFFFFFF)


def need_of(game, name):
    """{group: slots taken}: the artifact sits in the first group, the other groups are reserved."""
    groups = game.slots_of[name]
    need = collections.Counter(groups[1:])
    need[groups[0]] += 1
    return need


def place(game, hero, name, displace, pool):
    """Equips name on hero; artifacts in the way go to pool. False if it does not fit or a combination
    would have to be moved (already displaced items stay in pool)."""
    groups = game.slots_of.get(name)
    if not groups or any(g not in GROUPS for g in groups):
        return False
    for g, n in need_of(game, name).items():
        while hero.free(g) < n:
            idx = [k for k, s in enumerate(SLOTS) if s == g and k not in FIXED_SLOTS and not hero.empty(hero.slots[k])]
            if not idx or not displace:
                return False
            k = idx[-1]
            if hero.name_of(hero.slots[k]) in game.combos:
                return False
            pool.append(hero.slots[k])
            hero.shift([-x for x in game.bonus.get(hero.name_of(hero.slots[k]), [0, 0, 0, 0])])
            hero.slots[k] = EMPTY
    k = next(k for k, s in enumerate(SLOTS) if s == groups[0] and hero.empty(hero.slots[k]))
    hero.slots[k] = raw_of(game, name)
    for g in groups[1:]:
        hero.res[GROUPS.index(g)] += 1
    hero.shift(game.bonus.get(name, [0, 0, 0, 0]))
    return True


def in_the_way(game, hero, name):
    """How many worn artifacts name pushes into the backpack; None if one of them is a combination
    or a reserved slot of another artifact is in the way."""
    total = 0
    for g, n in need_of(game, name).items():
        short = n - hero.free(g)
        if short <= 0:
            continue
        idx = [k for k, s in enumerate(SLOTS) if s == g and k not in FIXED_SLOTS and not hero.empty(hero.slots[k])]
        if short > len(idx) or any(hero.name_of(hero.slots[k]) in game.combos for k in idx[-short:]):
            return None
        total += short
    return total


def inventory(hero):
    return [hero.name_of(r) for r in hero.slots + hero.pack if not Hero.empty(r)]


def pack_counts(hero):
    return sorted(collections.Counter(n for n in (hero.name_of(r) for r in hero.pack) if n).items())


# ---------------------------------------------------------------- army
def set_army(save, where, count):
    """where = ("hero", name) or ("town", name): every occupied army slot gets `count` creatures.
    Returns [(creature, old count)]. Empty slots stay empty: a count without a creature type is garbage; count 0 empties the slot."""
    game = save.game
    if where[0] == "hero":
        at, what = save.hero(where[1])["at"] + 167, "hero %s" % where[1]
    else:
        t = save.town(where[1])
        at, what = t["at"] + 37, "garrison of %s" % where[1]
        if t["garrison_hero"] != 255 and all(n == 0 for _t, n in t["garrison"]):
            raise SystemExit("%s is empty: the army is carried by garrisoned hero %s, use --hero" % (
                what, save.heroes[t["garrison_hero"]]["name"]))
    changed = []
    for s in range(7):
        t, n = u32(save.data, at - 28 + 4 * s), u32(save.data, at + 4 * s)
        if t in (0, 0xFFFFFFFF) or not n:
            continue
        if not count:  # an empty slot has no creature type either
            struct.pack_into("<I", save.data, at - 28 + 4 * s, 0xFFFFFFFF)
        struct.pack_into("<I", save.data, at + 4 * s, count)
        changed.append((game.creatures.get(t, {}).get("name", "?%d" % t), n))
    if not changed:
        raise SystemExit("%s has no army" % what)
    return what, changed


# ---------------------------------------------------------------- combination artifacts
def assemble(save, player, sets, conjure=False, main=()):
    """sets = [(target hero or None for automatic, combination)]. Builds each combination from the parts the
    player's heroes carry, conjuring missing parts only with conjure=True. The backpack of the first `main`
    hero and everything pushed out of slots is then re-distributed over all heroes; main heroes are served last.
    Returns a report dict."""
    game, d = save.game, save.data
    heroes = collections.OrderedDict((h["name"], Hero(h, d, game)) for h in save.heroes if h["owner"] == player)
    if not heroes:
        raise SystemExit("player %d has no heroes" % player)
    unknown = [n for n in list(main) + [t for t, _ in sets if t] if n not in heroes]
    if unknown:
        raise SystemExit("not a hero of player %d: %s" % (player, ", ".join(n + suggest(n, heroes) for n in sorted(set(unknown)))))
    main = list(main)
    donor = main[:1]  # gives up the backpack; the other main heroes are simply served last
    others = [n for n in heroes if n not in main]
    take_order = main[:1] + others + main[1:]  # parts are taken from the first main hero first, the others last
    seen = set()
    for _target, combo in sets:  # validated before anything is touched
        if combo not in game.combos:
            raise SystemExit("unknown combination %r%s; known: %s" % (combo, suggest(combo, game.combos), ", ".join(sorted(game.combos))))
        if combo in seen:
            raise SystemExit("%s listed twice" % combo)
        seen.add(combo)
        if any(n == combo for H in heroes.values() for _k, n in H.worn()):
            raise SystemExit("%s is already assembled on one of the heroes" % combo)
    before = collections.Counter(n for H in heroes.values() for n in inventory(H))
    pool = []

    def pick(combo):
        """Hero where the combination pushes the fewest artifacts into the backpack, then the emptiest."""
        cands = [H for n, H in heroes.items() if n not in main] or list(heroes.values())
        scored = sorted((w, H.fullness(), H.name) for H in cands for w in [in_the_way(game, H, combo)] if w is not None)
        if not scored:
            raise SystemExit("%s fits no hero of player %d" % (combo, player))
        return scored[0][2]

    def find_part(name):
        for want_pack in (True, False):
            for hn in take_order:
                H = heroes[hn]
                worn = [H.slots[k] if k not in FIXED_SLOTS else EMPTY for k in range(19)]
                for k, r in enumerate(H.pack if want_pack else worn):
                    if not H.empty(r) and H.name_of(r) == name:
                        if want_pack:
                            H.pack[k] = EMPTY
                        else:
                            H.slots[k] = EMPTY
                            H.shift([-x for x in game.bonus.get(name, [0, 0, 0, 0])])
                        return hn
        return None

    conjured, consumed, chosen = [], [], []
    for target, combo in sets:  # an automatic target is chosen when its turn comes, on the current state
        target = target or pick(combo)
        for part in game.combos[combo]:
            who = find_part(part)
            (consumed if who else conjured).append((part, who or combo))
        if not place(game, heroes[target], combo, displace=True, pool=pool):
            raise SystemExit("cannot place %s on %s" % (combo, target))
        chosen.append((target, combo))
        if combo in GRANTED:
            d[heroes[target].c + 338 + game.spells[GRANTED[combo]]["id"]] = 1
    pool += [r for m in donor for r in heroes[m].pack if not Hero.empty(r)]
    for m in donor:
        heroes[m].pack = [EMPTY] * 64
    # ---- re-distribution: best artifacts first, to the least equipped hero with a free slot
    items = [(game.artifact_name(r), r) for r in pool]
    items.sort(key=lambda x: (x[0] not in game.combos, -sum(abs(v) for v in game.bonus.get(x[0], [0])),
                              -game.cost.get(x[0], 0), x[0]))
    equipped, left = [], []
    for name, r in items:
        done = False
        if name in game.bonus:  # artifacts with unknown bonuses stay in the backpack: stats could go wrong
            cands = [H for H in heroes.values() if not any(n == name for _k, n in H.worn())]
            cands.sort(key=lambda H: (H.fullness(), H.name in main))
            for H in cands:
                if place(game, H, name, displace=False, pool=pool):
                    equipped.append((name, H.name))
                    done = True
                    break
        if not done:
            left.append((name, r))
    book = [H for H in heroes.values() if not H.empty(H.slots[17])]
    rest = []
    for name, r in left:
        H = None
        if u16(r, 0) == 1:  # spell scroll: a hero with a spell book who lacks the spell
            cands = sorted([b for b in book if not b.knows(r)], key=lambda b: (b.packsize(), b.name in main))
            H = cands[0] if cands else None
        if H is None:
            H = min(heroes.values(), key=lambda b: (b.packsize(), b.name in main))
        if not H.stow(r):
            rest.append((name, r))
    for name, r in rest:
        for H in list(heroes.values()) + [heroes[m] for m in donor]:
            if H.stow(r):
                break
        else:
            raise SystemExit("backpacks full, item lost: %s" % name)
    for H in heroes.values():
        H.write(d)
    after = collections.Counter(n for H in heroes.values() for n in inventory(H))
    expect = collections.Counter(before)
    for part, _ in consumed:
        expect[part] -= 1
    for _t, combo in chosen:
        expect[combo] += 1
    if after != expect:
        raise SystemExit("artifact conservation violated: extra %s, missing %s" % (dict(after - expect), dict(expect - after)))
    return {
        "sets": chosen, "conjured": conjured, "consumed": consumed, "equipped": equipped,
        "backpack": [n for n, _ in left], "main": main,
        "heroes": [(H.name, len(H.worn()), H.packsize(), list(H.stats0), list(H.stats), list(H.res),
                    list(H.worn()), pack_counts(H)) for H in heroes.values()],
    }


# ---------------------------------------------------------------- whole builds
def gear(save, hero_name, build, machines=True):
    """Strips the hero (everything worn goes to the backpack) and equips the given artifacts plus the
    three war machines. Spells of the tomes become available and mana is refilled to the new maximum."""
    game, d = save.game, save.data
    unknown = [n for n in build if n not in game.slots_of]
    if unknown:
        raise SystemExit("not a wearable artifact: %s" % ", ".join(n + suggest(n, game.slots_of) for n in unknown))
    H = Hero(save.hero(hero_name), d, game)
    pool = []
    for k in range(19):
        if k in (16, 17) or H.empty(H.slots[k]):
            continue
        pool.append(H.slots[k])
        H.shift([-x for x in game.bonus.get(H.name_of(H.slots[k]), [0, 0, 0, 0])])
        H.slots[k] = EMPTY
    H.res = [0] * 9
    for name in build:
        if not place(game, H, name, displace=False, pool=pool):
            raise SystemExit("%s does not fit together with the rest of the build on %s" % (name, hero_name))
    if machines:
        for k, name in zip((13, 14, 15), MACHINES):
            H.slots[k] = raw_of(game, name)
    for name in build:
        for spell in game.spells_of_school(game.tomes[name]) if name in game.tomes else []:
            d[H.c + 338 + game.spells[spell]["id"]] = 1
    for r in pool:
        if not H.stow(r):
            raise SystemExit("backpack of %s is full, an old artifact does not fit" % hero_name)
    H.write(d)
    struct.pack_into("<H", d, H.c + 73, H.stats[3] * 10)
    return {"hero": H.name, "build": list(build), "machines": machines, "stats0": list(H.stats0), "stats": list(H.stats),
            "mana": H.stats[3] * 10, "reserved": list(H.res), "to_backpack": [n for n in (H.name_of(r) for r in pool) if n],
            "worn": [n for _k, n in H.worn()], "pack": pack_counts(H)}
