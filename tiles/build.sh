#!/usr/bin/env bash
# Build offline routing tiles and the lists of posted limits and landmarks: build.sh "kentucky indiana"
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
states=${1:?which states}
mkdir -p work/pbf out
cd work

for s in $states; do
  curl -sSfL --retry 6 --retry-delay 20 --retry-all-errors -o "pbf/$s.osm.pbf" "https://download.geofabrik.de/north-america/us/$s-latest.osm.pbf"
done
# One file, so roads and nodes that two states share are in it once.
osmium merge --overwrite -o roads.osm.pbf pbf/*.osm.pbf

python "$here/limits.py" roads.osm.pbf ../out/limits.json
python "$here/landmarks.py" roads.osm.pbf ../out/landmarks.json

valhalla_build_config --mjolnir-tile-dir "$PWD/tiles" --mjolnir-admin "$PWD/admins.sqlite" \
  --mjolnir-tile-extract "" --mjolnir-traffic-extract "" --mjolnir-timezone "" > valhalla.json
mkdir -p tiles
python -m valhalla valhalla_build_admins -c valhalla.json roads.osm.pbf 2>&1 | tail -3
/usr/bin/time -f 'tiles took %E, peak memory %M KB' \
  python -m valhalla valhalla_build_tiles -c valhalla.json roads.osm.pbf > build.log 2>&1 || { tail -30 build.log; exit 1; }
tail -3 build.log

test "$(find tiles -name '*.gph' | wc -l)" -gt 0
tar -C tiles -cf ../out/tiles.tar .
du -sh pbf roads.osm.pbf tiles ../out/*
df -h . | tail -1
