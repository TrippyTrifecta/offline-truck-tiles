"""List the posted height and weight limits on roads in an OpenStreetMap file.

    python limits.py roads.osm.pbf limits.json
"""
import json
import re
import sys

import osmium

HEIGHTS = ("maxheight", "maxheight:physical")
TONNES = {"": 1, "t": 1, "st": 0.90718474, "lb": 0.00045359237, "lbs": 0.00045359237, "kg": 0.001}


def parse_height(text: str) -> float | None:
    """Metres."""
    text = text.strip().lower()
    if m := re.fullmatch(r"(\d+)\s*(?:'|ft|feet)\s*(?:(\d+(?:\.\d+)?)\s*(?:\"|''|in|inches)?)?", text):
        return round(int(m[1]) * 0.3048 + float(m[2] or 0) * 0.0254, 3) or None
    if m := re.fullmatch(r"(\d+(?:\.\d+)?)\s*m?", text):
        return float(m[1]) or None
    return None


def parse_weight(text: str) -> float | None:
    """Metric tons. A number alone is metric tons, as OpenStreetMap defines it."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([a-z]*)", text.strip().lower())
    if not m or m[2] not in TONNES:
        return None
    return round(float(m[1]) * TONNES[m[2]], 3) or None


def limits(path) -> list[dict]:
    found = []
    roads = osmium.FileProcessor(str(path)).with_locations() \
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)) \
        .with_filter(osmium.filter.KeyFilter(*HEIGHTS, "maxweight"))
    for way in roads:
        if "highway" not in way.tags:
            continue
        heights = [h for key in HEIGHTS if (h := parse_height(way.tags.get(key, "")))]
        weight = parse_weight(way.tags.get("maxweight", ""))
        line = [[round(n.lat, 6), round(n.lon, 6)] for n in way.nodes if n.location.valid()]
        if len(line) < 2:
            continue
        if heights:
            found.append({"way": way.id, "kind": "height", "value": min(heights), "line": line})
        if weight:
            found.append({"way": way.id, "kind": "weight", "value": weight, "line": line})
    return found


if __name__ == "__main__":
    found = limits(sys.argv[1])
    with open(sys.argv[2], "w") as f:
        json.dump(found, f, separators=(",", ":"))
    print(len([x for x in found if x["kind"] == "height"]), "height limits,",
          len([x for x in found if x["kind"] == "weight"]), "weight limits")
