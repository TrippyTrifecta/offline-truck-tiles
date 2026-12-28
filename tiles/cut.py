"""Copy the routing tiles, posted limits and landmarks along one route out of the full set.

    python cut.py tiles.tar limits.json line.json out/ landmarks.json       line.json: [[lat, lng], ...]

out/files.json, written last, lists the tiles and every file's size, so a half-finished copy can be noticed.
"""
import gzip
import io
import json
import math
import sys
import tarfile
from pathlib import Path

SIZE = {0: 4.0, 1: 1.0, 2: 0.25}  # degrees on a side, for each level of Valhalla's grid
DIGITS = {0: 6, 1: 6, 2: 9}
MILES_PER_DEGREE = 69.0


def _name(level, row, col):
    digits = str(row * round(360 / SIZE[level]) + col).zfill(DIGITS[level])
    return f"{level}/" + "/".join(digits[i:i + 3] for i in range(0, len(digits), 3)) + ".gph"


def tile_path(level: int, lat: float, lng: float) -> str:
    return _name(level, int((lat + 90) / SIZE[level]), int((lng + 180) / SIZE[level]))


def corridor(line: list[tuple[float, float]], miles: float = 10) -> set[str]:
    """Every tile within `miles` of the line, on all three levels."""
    if not line:
        raise ValueError("the line has no points")
    points = [tuple(line[0])]
    for (a, b), (c, d) in zip(line, line[1:]):
        steps = max(1, math.ceil(max(abs(c - a), abs(d - b)) / 0.05))
        points += [(a + (c - a) * i / steps, b + (d - b) * i / steps) for i in range(1, steps + 1)]
    names = set()
    for lat, lng in points:
        up = miles / MILES_PER_DEGREE
        side = up / math.cos(math.radians(lat))
        for level, size in SIZE.items():
            for row in range(int((lat - up + 90) / size), int((lat + up + 90) / size) + 1):
                for col in range(int((lng - side + 180) / size), int((lng + side + 180) / size) + 1):
                    names.add(_name(level, row, col))
    return names


def limits_near(limits: list[dict], names: set[str]) -> list[dict]:
    """Limits inside any of these tiles. Main roads are in the big tiles, far past the corridor."""
    return [x | {"line": [x["line"][0], x["line"][-1]]} for x in limits
            if any(tile_path(level, *p) in names for p in x["line"] for level in SIZE)]


def landmarks_near(landmarks: list[dict], names: set[str]) -> list[dict]:
    return [x for x in landmarks if tile_path(2, *x["at"]) in names]


def cut(tiles, limits: list[dict], line, out, landmarks=()) -> dict:
    wanted = corridor(line)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    names = []
    done = {"files": 0, "bytes": 0, "gzipped": 0}
    with tarfile.open(tiles) as tar, tarfile.open(out / "tiles.tar", "w") as trip:
        for member in tar:
            name = member.name.removeprefix("./")
            if not member.isfile() or name not in wanted:
                continue
            data = tar.extractfile(member).read()
            one = tarfile.TarInfo(name)
            one.size = len(data)
            trip.addfile(one, io.BytesIO(data))
            names.append(name)
            done["files"] += 1
            done["bytes"] += len(data)
            done["gzipped"] += len(gzip.compress(data, 6))
    near = limits_near(limits, wanted)
    (out / "limits.json").write_text(json.dumps(near, separators=(",", ":")))
    (out / "landmarks.json").write_text(json.dumps(landmarks_near(landmarks, wanted), separators=(",", ":")))
    (out / "line.json").write_text(json.dumps(line))
    sizes = {name: (out / name).stat().st_size for name in ("tiles.tar", "limits.json", "line.json", "landmarks.json")}
    (out / "files.json").write_text(json.dumps({"sizes": sizes, "tiles": names}))
    return done | {"limits": len(near)}


if __name__ == "__main__":
    tiles, limits, line, out, landmarks = sys.argv[1:]
    limits, line, landmarks = (json.loads(Path(p).read_text()) for p in (limits, line, landmarks))
    print(json.dumps(cut(tiles, limits, line, out, landmarks)))
