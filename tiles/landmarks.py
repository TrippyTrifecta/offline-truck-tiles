"""List what a driver sees or has to watch for in an OpenStreetMap file: railroad crossings, stop signs, traffic lights,
well-known places, speed humps, steep hills, narrow roads, curves with a posted speed, schools.

    python landmarks.py roads.osm.pbf landmarks.json
"""
import json
import math
import re
import sys
from collections import Counter

import osmium

ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street",
         "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link"}
# Called by the name on the sign.
NAMED = {"amenity": {"fuel", "fast_food", "pharmacy", "bank"}, "shop": {"convenience", "supermarket", "department_store", "variety_store"},
         "tourism": {"hotel", "motel"}}
# Called by what they are.
KINDS = {"fire_station": "fire station", "post_office": "post office", "library": "library", "hospital": "hospital"}
LONGEST_NAME = 24
HUMPS = {"bump", "hump", "table", "yes"}
STEEP = 6  # percent
USED = ("highway", "railway", "traffic_calming", "amenity", "shop", "tourism")  # nothing else is looked at
KINDS_LISTED = ("tracks", "stop", "light", "hump", "steep", "narrow", "slow", "school", "place")


def heading(a, b) -> int:
    """Degrees from north, from point a to point b."""
    east = (b[1] - a[1]) * math.cos(math.radians(a[0]))
    return round(math.degrees(math.atan2(east, b[0] - a[0]))) % 360


def further(line) -> list:
    """A point on the line at least 100 m from its start, or its end."""
    for p in line[1:]:
        if math.hypot(p[0] - line[0][0], (p[1] - line[0][1]) * math.cos(math.radians(p[0]))) * 111_195 >= 100:
            return p
    return line[-1]


def place_name(tags) -> str | None:
    if kind := KINDS.get(tags.get("amenity", "")):
        return kind
    if not any(tags.get(key) in values for key, values in NAMED.items()):
        return None
    name = tags.get("brand") or tags.get("name") or ("gas station" if tags.get("amenity") == "fuel" else "")
    return name if 0 < len(name) <= LONGEST_NAME and ";" not in name else None


def number(text) -> float | None:
    found = re.match(r"\s*(-?\d+(?:\.\d+)?)\s*(?:%|mph)\s*$", text or "")
    return float(found[1]) if found else None


def hazards(tags) -> list[tuple[str, str, str]]:
    """What's wrong with a whole piece of road: its kind, and its name for traffic along the line and against it."""
    found = []
    if grade := number(tags.get("incline")) if "%" in tags.get("incline", "") else None:
        if abs(grade) >= STEEP:
            up, down = f"up {abs(grade):.0f}", f"down {abs(grade):.0f}"
            found.append(("steep", up, down) if grade > 0 else ("steep", down, up))
    if tags.get("lanes") == "1" and tags.get("oneway") not in ("yes", "-1") and tags.get("junction") != "roundabout" and not tags.get("highway").endswith("_link"):
        found.append(("narrow", "one lane", "one lane"))
    elif tags.get("narrow") == "yes":
        found.append(("narrow", "", ""))
    if "mph" in tags.get("maxspeed:advisory", "") and (slow := number(tags.get("maxspeed:advisory"))):
        found.append(("slow", f"{slow:.0f}", f"{slow:.0f}"))
    return found


def school(tags, line) -> dict | None:
    if tags.get("amenity") != "school" or "historical" in tags.get("name", "").lower() or not line:
        return None
    lats, lngs = zip(*line)
    mid = [(min(lats) + max(lats)) / 2, (min(lngs) + max(lngs)) / 2]
    reach = math.hypot(max(lats) - mid[0], (max(lngs) - mid[1]) * math.cos(math.radians(mid[0]))) * 111_195
    return {"kind": "school", "at": [round(x, 6) for x in mid], "reach": round(reach)}


def landmarks(path) -> list[dict]:
    tracks, stops, places, seen = [], [], [], []
    crossings, signs, lights, humps = set(), {}, {}, set()
    for o in osmium.FileProcessor(str(path)).with_filter(osmium.filter.EntityFilter(osmium.osm.NODE)).with_filter(osmium.filter.KeyFilter(*USED)):
        if o.tags.get("railway") == "level_crossing":
            crossings.add(o.id)
        if o.tags.get("highway") == "stop":
            signs[o.id] = o.tags.get("direction")
        if o.tags.get("highway") == "traffic_signals":
            lights[o.id] = o.tags.get("traffic_signals:direction") or o.tags.get("direction")
        if o.tags.get("traffic_calming") in HUMPS:
            humps.add(o.id)
        if found := school(o.tags, [(o.lat, o.lon)]):
            seen.append(found)
        if name := place_name(o.tags):
            places.append({"kind": "place", "at": [round(o.lat, 6), round(o.lon, 6)], "name": name})
    roads_at = Counter()
    for o in osmium.FileProcessor(str(path)).with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)).with_filter(osmium.filter.KeyFilter(*USED)):
        if lights and o.tags.get("highway") in ROADS:
            ids = [n.ref for n in o.nodes]
            for i, ref in enumerate(ids):
                if ref in lights:
                    roads_at[ref] += 1 if i in (0, len(ids) - 1) else 2  # arms: two is a road going on
    for o in osmium.FileProcessor(str(path)).with_locations().with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)).with_filter(osmium.filter.KeyFilter(*USED)):
        road = o.tags.get("highway") in ROADS
        name = None if road else place_name(o.tags)
        if not road and not name and o.tags.get("amenity") != "school":
            continue
        ids = [n.ref for n in o.nodes if n.location.valid()]
        line = [[round(n.lat, 6), round(n.lon, 6)] for n in o.nodes if n.location.valid()]
        if name and line:
            lats, lngs = zip(*line)
            places.append({"kind": "place", "at": [round((min(lats) + max(lats)) / 2, 6), round((min(lngs) + max(lngs)) / 2, 6)], "name": name})
        if found := None if road else school(o.tags, line):
            seen.append(found)
        if not road or len(line) < 2:
            continue
        oneway = o.tags.get("oneway")
        for kind, there, back in hazards(o.tags):
            for name, way, wrong in ((there, line, "-1"), (back, line[::-1], "yes")):
                if oneway != wrong:
                    seen.append({"kind": kind, "at": way[0], "heading": heading(way[0], way[1]), "to": further(way)} | ({"name": name} if name else {}))
        for i, (ref, at) in enumerate(zip(ids, line)):
            if ref not in crossings and ref not in signs and ref not in lights and ref not in humps:
                continue
            along = heading(line[max(0, i - 1)], line[min(len(line) - 1, i + 1)])
            if ref in crossings:
                crossings.discard(ref)  # once, also when two pieces of road meet on it
                tracks.append({"kind": "tracks", "at": at, "heading": along})
            if ref in signs:
                for way in {"forward": [along], "backward": [(along + 180) % 360], "both": [along, (along + 180) % 360]}.get(signs[ref], [None]):
                    stops.append({"kind": "stop", "at": at} | ({} if way is None else {"heading": way}))
            both = [] if oneway == "-1" else [along]
            both += [] if oneway == "yes" else [(along + 180) % 360]
            if ref in humps:
                humps.discard(ref)
                seen += [{"kind": "hump", "at": at, "heading": way} for way in both]
            if ref in lights:
                if roads_at[ref] > 2:
                    seen.append({"kind": "light", "at": at})
                else:
                    ways = {"forward": [along], "backward": [(along + 180) % 360]}.get(lights[ref], both)
                    seen += [{"kind": "light", "at": at, "heading": way} for way in ways]
                del lights[ref]
    return tracks + stops + seen + places


if __name__ == "__main__":
    found = landmarks(sys.argv[1])
    with open(sys.argv[2], "w") as f:
        json.dump(found, f, separators=(",", ":"))
    print(", ".join(f"{sum(x['kind'] == kind for x in found)} {kind}" for kind in KINDS_LISTED))
