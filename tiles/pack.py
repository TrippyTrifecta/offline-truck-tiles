"""Pack the routing tiles so a phone can fetch only the ones along its route.

    python pack.py tiles.tar limits.json landmarks.json out/ TAG

out/tiles.pack.N holds the tiles one after another, each gzipped on its own. out/index.json says where each one is:
{"tag", "tiles": {path: [part, offset, packed bytes, bytes]}}. The phone asks for those bytes with an HTTP Range request.
The limits and landmarks become gzipped files with one JSON item a line, so they can be read without holding them all.
"""
import gzip
import json
import sys
import tarfile
from pathlib import Path

from cut import tile_path

PART = 1_900_000_000  # GitHub takes files up to 2 GB


def _lines(items, path):
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as out:
        for item in items:
            out.write(json.dumps(item, separators=(",", ":")).encode() + b"\n")


def _thin(line):
    """The ends, and a point in every small tile between them: enough to know which tiles the road is in."""
    kept, seen = [], set()
    for p in line[:-1]:
        tile = tile_path(2, *p)
        if tile not in seen:
            seen.add(tile)
            kept.append(p)
    return kept + [line[-1]]


def pack(tiles, limits, landmarks, out, tag, part_bytes=PART) -> dict:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    index = {}
    part, at, file = 0, 0, open(out / "tiles.pack.0", "wb")
    with tarfile.open(tiles) as tar:
        # By name, so tiles next to each other on the map are mostly next to each other here.
        for member in sorted((m for m in tar.getmembers() if m.isfile() and m.name.endswith(".gph")), key=lambda m: m.name):
            data = tar.extractfile(member).read()
            packed = gzip.compress(data, 6, mtime=0)
            if at and at + len(packed) > part_bytes:
                file.close()
                part, at = part + 1, 0
                file = open(out / f"tiles.pack.{part}", "wb")
            file.write(packed)
            index[member.name.removeprefix("./")] = [part, at, len(packed), len(data)]
            at += len(packed)
    file.close()
    _lines((x | {"line": _thin(x["line"])} for x in limits), out / "limits.jsonl.gz")
    _lines(landmarks, out / "landmarks.jsonl.gz")
    # Last, so an index is never there without its tiles.
    (out / "index.json").write_text(json.dumps({"tag": tag, "tiles": index}, separators=(",", ":")))
    return {"tiles": len(index), "parts": part + 1, "bytes": sum(x[2] for x in index.values())}


if __name__ == "__main__":
    tiles, limits, landmarks, out, tag = sys.argv[1:]
    print(json.dumps(pack(tiles, json.loads(Path(limits).read_text()), json.loads(Path(landmarks).read_text()), out, tag)))
