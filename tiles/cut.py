"""Copy the routing tiles along one route out of the full set.

    python cut.py tiles.tar line.json out/       line.json: [[lat, lng], ...]
"""
import gzip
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


def cut(tiles, line, out) -> dict:
    wanted = corridor(line)
    done = {"files": 0, "bytes": 0, "gzipped": 0}
    with tarfile.open(tiles) as tar:
        for member in tar:
            name = member.name.removeprefix("./")
            if not member.isfile() or name not in wanted:
                continue
            data = tar.extractfile(member).read()
            target = Path(out) / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            done["files"] += 1
            done["bytes"] += len(data)
            done["gzipped"] += len(gzip.compress(data))
    return done


if __name__ == "__main__":
    tiles, line, out = sys.argv[1:]
    print(json.dumps(cut(tiles, json.loads(Path(line).read_text()), out)))
