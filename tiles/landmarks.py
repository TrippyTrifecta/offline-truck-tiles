"""List what a driver can see at a corner in an OpenStreetMap file: railroad crossings, stop signs, well-known places.

    python landmarks.py roads.osm.pbf landmarks.json
"""
import json
import math
import sys

import osmium

ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street",
         "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link"}
# Called by the name on the sign.
NAMED = {"amenity": {"fuel", "fast_food", "pharmacy", "bank"}, "shop": {"convenience", "supermarket", "department_store", "variety_store"},
         "tourism": {"hotel", "motel"}}
# Called by what they are.
KINDS = {"fire_station": "fire station", "post_office": "post office", "library": "library", "hospital": "hospital"}
LONGEST_NAME = 24


def heading(a, b) -> int:
    """Degrees from north, from point a to point b."""
    east = (b[1] - a[1]) * math.cos(math.radians(a[0]))
    return round(math.degrees(math.atan2(east, b[0] - a[0]))) % 360


def place_name(tags) -> str | None:
    if kind := KINDS.get(tags.get("amenity", "")):
        return kind
    if not any(tags.get(key) in values for key, values in NAMED.items()):
        return None
    name = tags.get("brand") or tags.get("name") or ("gas station" if tags.get("amenity") == "fuel" else "")
    return name if 0 < len(name) <= LONGEST_NAME and ";" not in name else None


def landmarks(path) -> list[dict]:
    tracks, stops, places = [], [], []
    crossings, signs = set(), {}
    for o in osmium.FileProcessor(str(path)).with_filter(osmium.filter.EntityFilter(osmium.osm.NODE)):
        if o.tags.get("railway") == "level_crossing":
            crossings.add(o.id)
        if o.tags.get("highway") == "stop":
            signs[o.id] = o.tags.get("direction")
        if name := place_name(o.tags):
            places.append({"kind": "place", "at": [round(o.lat, 6), round(o.lon, 6)], "name": name})
    for o in osmium.FileProcessor(str(path)).with_locations().with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)):
        road = o.tags.get("highway") in ROADS
        name = None if road else place_name(o.tags)
        if not road and not name:
            continue
        ids = [n.ref for n in o.nodes if n.location.valid()]
        line = [[round(n.lat, 6), round(n.lon, 6)] for n in o.nodes if n.location.valid()]
        if name and line:
            lats, lngs = zip(*line)
            places.append({"kind": "place", "at": [round((min(lats) + max(lats)) / 2, 6), round((min(lngs) + max(lngs)) / 2, 6)], "name": name})
        if not road or len(line) < 2:
            continue
        for i, (ref, at) in enumerate(zip(ids, line)):
            if ref not in crossings and ref not in signs:
                continue
            along = heading(line[max(0, i - 1)], line[min(len(line) - 1, i + 1)])
            if ref in crossings:
                crossings.discard(ref)  # once, also when two pieces of road meet on it
                tracks.append({"kind": "tracks", "at": at, "heading": along})
            if ref in signs:
                for way in {"forward": [along], "backward": [(along + 180) % 360], "both": [along, (along + 180) % 360]}.get(signs[ref], [None]):
                    stops.append({"kind": "stop", "at": at} | ({} if way is None else {"heading": way}))
    return tracks + stops + places


if __name__ == "__main__":
    found = landmarks(sys.argv[1])
    with open(sys.argv[2], "w") as f:
        json.dump(found, f, separators=(",", ":"))
    print(", ".join(f"{sum(x['kind'] == kind for x in found)} {kind}" for kind in ("tracks", "stop", "place")))
