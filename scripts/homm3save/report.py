"""Human-readable reports: quick facts, full game state, threats."""
import collections

from .format import COLORS, MINE_KINDS

LEVELS = ["-", "Basic", "Adv", "Exp"]
MINE_KIND = ["sawmill", "alch.lab", "ore", "sulfur", "crystal", "gems", "gold"]
OBJECTS_OF_INTEREST = [
    "DRAGON_UTOPIA", "PRISON", "SEER_HUT", "BORDER_GATE", "BORDERGUARD", "KEYMASTER", "MONOLITH_TWO_WAY",
    "MONOLITH_ONE_WAY_ENTRANCE", "MONOLITH_ONE_WAY_EXIT", "SUBTERRANEAN_GATE", "UNIVERSITY", "LIBRARY_OF_ENLIGHTENMENT",
    "ARENA", "STAR_AXIS", "GARDEN_OF_REVELATION", "LEARNING_STONE", "MARLETTO_TOWER", "MERCENARY_CAMP", "SCHOOL_OF_MAGIC",
    "SCHOOL_OF_WAR", "TREE_OF_KNOWLEDGE", "WITCH_HUT", "SANCTUARY", "GARRISON", "HILL_FORT", "WAR_MACHINE_FACTORY",
    "REFUGEE_CAMP", "LIGHTHOUSE", "OBELISK", "BLACK_MARKET", "TRADING_POST", "TOWN", "CREATURE_BANK"]


def players_in_game(save):
    return [c for c in range(8) if save.setup["colors"][c] != 0xFF]


def date_str(save):
    dt = save.date
    return "month %d week %d day %d" % (dt["month"], dt["week"], dt["day"]) if dt else "date unknown"


def info(save):
    h, s, hf, dt = save.header, save.setup, save.human_flags, save.date
    L = ["FILE %s | unpacked %d bytes | format %d.%d" % (save.path, len(save.data), h["major"], h["minor"]),
         "MAP %dx%d levels=%d | file %r | map difficulty %d | game %s" % (
             h["size"], h["size"], 2 if h["underground"] else 1, s["file"], h["map_difficulty"], s["difficulty"]),
         "DESC %s" % h["desc"]]
    if dt:
        L.append("DATE %s (day %d overall) | turn of %s | humans: %s" % (
            date_str(save), save.day_number(), COLORS[hf["current"]] if hf else "?",
            ", ".join(COLORS[c] for c, f in enumerate(hf["human"]) if f) if hf else "?"))
    L.append("PLAYERS " + ", ".join("%s %s" % (COLORS[c], "human" if s["colors"][c] not in (0xFF, 0x0A) else "computer")
                                      for c in players_in_game(save)))
    return L


def town_summary(t, game):
    f, b = t["faction"], t["visible"]
    hall = next((n for n, bit in (("Village Hall", 10), ("Town Hall", 11), ("City Hall", 12), ("Capitol", 13)) if b >> bit & 1), "-")
    fort = next((n for n, bit in (("Fort", 7), ("Citadel", 8), ("Castle", 9)) if b >> bit & 1), "no fort")
    dw = []
    for tier in range(1, 8):
        built, up = (b >> (29 + tier)) & 1, (b >> (36 + tier)) & 1
        if built or up:
            group = game.fac_cre.get(game.factions.get(f), {}).get(tier) or ["?"]
            dw.append(("#" if up else "") + (group[1] if up and len(group) > 1 else group[0]))
    specials = [game.bits.get(f, {})[bit]["name"] for bit in range(17, 30)
                if b >> bit & 1 and bit in game.bits.get(f, {}) and bit not in (27, 28, 29)]
    return {"hall": hall, "fort": fort, "guild": t["guild_level"], "tavern": bool(b >> 5 & 1), "market": bool(b >> 14 & 1),
            "blacksmith": bool(b >> 16 & 1), "dwellings": dw, "specials": specials}


def state_report(save):
    game = save.game
    L = info(save)
    P = L.append
    ob = save.obelisks
    if ob:
        P("OBELISKS %d on map | visited (inferred): Red %d, Blue %d | flags %s" % (
            ob["count"], sum(1 for f in ob["flags"] if f & 1), sum(1 for f in ob["flags"] if f & 2), ob["flags"]))
    P("")
    mines, dws = save.mines, save.dwellings
    for c in players_in_game(save):
        pl = save.players[c]
        inc = collections.Counter()
        for m in mines:
            if m["owner"] == c and m["kind"] <= 6:
                inc[MINE_KIND[m["kind"]]] += 2 if m["kind"] in (0, 2) else (1000 if m["kind"] == 6 else 1)
        hall_gold = 0
        for t in save.towns:
            if t["owner"] == c:
                b = t["visible"]
                hall_gold += next((g for g, bit in ((500, 10), (1000, 11), (2000, 12), (4000, 13)) if b >> bit & 1), 0)
        P("== %s: resources %s | towns %d %s | heroes %d %s | tavern offers %s" % (
            COLORS[c], pl["res"], pl["towns_n"], [x for x in pl["towns"] if x != 255], pl["heroes_n"],
            [x for x in pl["heroes"] if x != 255],
            [save.heroes[i]["name"] if i != 255 else "-" for i in pl["tavern"]]))
        P("   mines owned: %s | mine income %s + halls %d gold/day" % (
            dict(collections.Counter(MINE_KIND[m["kind"]] for m in mines if m["owner"] == c and m["kind"] <= 6)),
            dict(inc), hall_gold))
        P("   dwellings owned: %s" % [
            (game.creatures.get(w["creature"], {}).get("name", "?%d" % w["creature"]), w["stock"], (w["x"], w["y"], w["z"]))
            for w in dws if w["owner"] == c])
    P("   neutral/unowned mines: %s" % dict(collections.Counter(
        MINE_KIND[m["kind"]] for m in mines if m["owner"] == 255 and m["kind"] <= 6)))
    P("")
    P("== TOWNS")
    for t in sorted(save.towns, key=lambda t: (t["owner"] if t["owner"] != 255 else 9, t["name"])):
        ts = town_summary(t, game)
        garrison = game.army_str(t["garrison"])[1] or "-"
        vh, gh = t["visiting_hero"], t["garrison_hero"]
        fac = game.factions.get(t["faction"], "?")
        avail = []
        for tier in range(7):
            group = game.fac_cre.get(fac, {}).get(tier + 1) or ["?"]
            if t["available"][tier]:
                avail.append("%s %d" % (group[0], t["available"][tier]))
            if t["available_up"][tier]:
                avail.append("%s %d" % (group[1] if len(group) > 1 else "?", t["available_up"][tier]))
        P("%-5s %-13s %-10s @(%3d,%3d,%d) %s, %s, MG%d%s%s%s | heroes G/V %s/%s | built_today %d" % (
            COLORS[t["owner"]] if t["owner"] != 255 else "Neut", t["name"], fac, t["x"], t["y"], t["z"],
            ts["hall"], ts["fort"], ts["guild"], " tavern" if ts["tavern"] else "", " market" if ts["market"] else "",
            " smith" if ts["blacksmith"] else "",
            save.heroes[gh]["name"] if gh != 255 else "-", save.heroes[vh]["name"] if vh != 255 else "-", t["built_today"]))
        P("      dwellings: %s" % (", ".join(ts["dwellings"]) or "none"))
        if ts["specials"]:
            P("      specials: %s" % ", ".join(ts["specials"]))
        P("      available: %s | garrison: %s" % (", ".join(avail) or "-", garrison))
    P("")
    P("== HEROES (by owner, then army value)")
    rows = []
    for hh in save.heroes:
        if hh["owner"] == 255:
            continue
        val, army = game.army_str(hh["army"])
        items = save.artifacts(hh)
        eq = [game.artifact_name(r) for s, r in items if s]
        pack = [game.artifact_name(r) for s, r in items if not s]
        sk = ["%s %s" % (game.skills[i] if i < len(game.skills) else "?%d" % i, LEVELS[l]) for i, l in enumerate(hh["skill_levels"][:29]) if l]
        town = save.town_of(hh)
        where = (town["name"] + ("(V)" if town["visiting_hero"] == hh["id"] else "(G)")) if town else "on map"
        rows.append((hh["owner"], val, hh, army, eq, pack, sk, where, [game.spell_by_id.get(k, "?%d" % k) for k in hh["spells_book"]]))
    for owner, val, hh, army, eq, pack, sk, where, spells in sorted(rows, key=lambda r: (r[0], -r[1])):
        P("%-5s %-13s %-12s L%-2d xp%-8d A/D/P/K %2d/%2d/%2d/%2d mana %3d move %4d/%-4d @(%3d,%3d,%d) %s%s value %d" % (
            COLORS[owner], hh["name"], game.hero_classes.get(hh["class"], {}).get("name", "?"), hh["level"], hh["exp"],
            hh["attack"], hh["defense"], hh["power"], hh["knowledge"], hh["mana_left"], hh["move_left"], hh["move_max"],
            hh["x"], hh["y"], hh["z"], where, "" if hh["moved"] else " (not moved)", val))
        P("      army: %s" % army)
        P("      gear: %s" % ", ".join(eq))
        if pack:
            P("      pack(%d): %s" % (len(pack), ", ".join(pack)))
        P("      skills: %s | spells %d%s" % (", ".join(sk), len(spells), (": " + ", ".join(spells)) if len(spells) <= 12 else ""))
        if len(spells) > 12:
            P("      spells: " + ", ".join(spells))
    P("")
    P("== MAP OBJECTS (positions; state not decoded)")
    for cls in OBJECTS_OF_INTEREST:
        pts = [(i, o) for i, o in enumerate(save.objects) if game.objects.get(save.defs[o[0]]["class"]) == cls]
        if not pts:
            continue
        P("%-24s %3d: %s" % (cls, len(pts), " ".join("%d@(%d,%d,%d)" % (i, o[1], o[2], o[3]) for i, o in pts)))
    banks = collections.Counter(save.defs[o[0]]["sub"] for o in save.objects if game.objects.get(save.defs[o[0]]["class"]) == "CREATURE_BANK")
    P("CREATURE_BANK subtypes: %s" % dict(sorted(banks.items())))
    return "\n".join(L)


def threats_report(save, player):
    """Who can reach what: enemy heroes against the player's towns, the player's heroes against
    enemy and neutral towns, and the standing defence of every town. Distances are tiles
    (straight lines plus at most two monolith or gate hops), not paths."""
    from .sources import dist_route, links
    game = save.game
    L = links(save)

    def pos(o):
        return (o["x"], o["y"], o["z"])

    def far(p, q):
        return dist_route(p, q, L)[0]

    def tiles(d):
        return "%dt" % d if d is not None else "-"

    def nearest(rows, show, n=3):
        rows = sorted(rows, key=lambda r: r[0] if r[0] is not None else float("inf"))
        return ", ".join(show(d, *rest) for d, *rest in rows[:n]) or "none"

    def value(h):
        return game.army_value(h["army"]) // 1000

    def owner(t):
        return COLORS[t["owner"]] if t["owner"] != 255 else "neutral"

    def defence(t):
        return game.army_value(t["garrison"]) + sum(
            game.army_value(save.heroes[i]["army"]) for i in (t["visiting_hero"], t["garrison_hero"]) if i != 255)

    heroes = [h for h in save.heroes if h["owner"] != 255]
    towns = save.towns
    mine = [h for h in heroes if h["owner"] == player]
    foes = [h for h in heroes if h["owner"] != player]
    out = ["== THREATS for %s (tiles = straight line plus at most two monolith or gate hops; "
           "~turns = tiles x terrain cost x 100 / move points)" % COLORS[player]]
    out.append("-- enemy heroes -> nearest towns of %s or neutral; nearest of your heroes (army value)" % COLORS[player])
    for h in sorted(foes, key=lambda h: -value(h)):
        near_towns = nearest(((far(pos(h), pos(t)), t["name"], owner(t)) for t in towns if t["owner"] in (player, 255)),
                             lambda d, n, o: "%s(%s) %s" % (n, o, tiles(d)))
        near_heroes = nearest(((far(pos(h), pos(g)), g["name"], value(g)) for g in mine),
                              lambda d, n, v: "%s %s (%dk)" % (n, tiles(d), v), 2)
        out.append("%-5s %-10s %6dk move %4d @(%3d,%3d,%d) | towns: %s | your heroes: %s" % (
            COLORS[h["owner"]], h["name"], value(h), h["move_max"], h["x"], h["y"], h["z"], near_towns, near_heroes))
    out.append("-- heroes of %s -> nearest enemy or neutral towns; nearest enemy heroes (army value)" % COLORS[player])
    for h in sorted(mine, key=lambda h: -value(h)):
        near_towns = nearest(((far(pos(h), pos(t)), t["name"], owner(t)) for t in towns if t["owner"] != player),
                             lambda d, n, o: "%s(%s) %s" % (n, o, tiles(d)))
        near_heroes = nearest(((far(pos(h), pos(g)), g["name"], value(g)) for g in foes),
                              lambda d, n, v: "%s %s (%dk)" % (n, tiles(d), v), 2)
        out.append("%-10s %6dk move %4d @(%3d,%3d,%d) | enemy towns: %s | enemy heroes: %s" % (
            h["name"], value(h), h["move_max"], h["x"], h["y"], h["z"], near_towns, near_heroes))
    out.append("-- town defence (garrison + visiting and garrisoned heroes, army value), strongest first")
    for t in sorted(towns, key=lambda t: -defence(t)):
        out.append("%-7s %-13s @(%3d,%3d,%d) defence %8d" % (owner(t), t["name"], t["x"], t["y"], t["z"], defence(t)))
    return "\n".join(out)
