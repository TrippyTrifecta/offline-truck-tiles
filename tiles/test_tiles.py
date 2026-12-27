import json
import tarfile

import pytest

from cut import corridor, cut, limits_near, tile_path
from limits import limits, parse_height, parse_weight


def test_tile_path():
    assert tile_path(2, 41.413203, -73.623787) == "2/000/756/425.gph"
    assert tile_path(1, 41.413203, -73.623787) == "1/047/266.gph"
    assert tile_path(0, 41.413203, -73.623787) == "0/002/906.gph"


def test_corridor_covers_the_sides():
    t = corridor([(38.0, -85.0), (38.5, -85.0)])
    assert tile_path(2, 38.25, -85.17) in t
    assert tile_path(2, 38.25, -86.0) not in t


def test_corridor_has_no_holes_on_a_long_straight_line():
    t = corridor([(38.0, -85.0), (38.0, -82.0)])
    for i in range(301):
        assert tile_path(2, 38.0, -85 + i / 100) in t


def test_corridor_needs_a_line():
    with pytest.raises(ValueError):
        corridor([])


def test_cut_copies_only_the_corridor(tmp_path):
    line = [(38.0, -85.0), (38.1, -85.0)]
    inside, outside = tile_path(2, 38.05, -85.0), tile_path(2, 41.0, -80.0)
    src = tmp_path / "src"
    for name in (inside, outside):
        (src / name).parent.mkdir(parents=True, exist_ok=True)
        (src / name).write_bytes(b"x" * 5000)
    with tarfile.open(tmp_path / "tiles.tar", "w") as tar:
        tar.add(src, arcname=".")
    done = cut(tmp_path / "tiles.tar", line, tmp_path / "out")
    assert (tmp_path / "out" / inside).read_bytes() == b"x" * 5000
    assert not (tmp_path / "out" / outside).exists()
    assert json.loads((tmp_path / "out" / "files.json").read_text()) == {inside: 5000}
    assert done["files"] == 1 and done["bytes"] == 5000 and 0 < done["gzipped"] < 5000


def test_only_limits_near_the_line_are_kept():
    line = [(38.0, -85.0), (38.1, -85.0)]
    near = {"kind": "height", "value": 3.9, "line": [[39.9, -80.0], [38.05, -85.01]]}
    far = {"kind": "height", "value": 3.9, "line": [[39.9, -80.0], [39.8, -80.0]]}
    assert limits_near([near, far], line) == [near]


def test_heights():
    assert parse_height("12'10\"") == pytest.approx(3.91, abs=.01)
    assert parse_height("12'") == pytest.approx(3.66, abs=.01)
    assert parse_height("12 ft 10 in") == pytest.approx(3.91, abs=.01)
    assert parse_height("3.9") == 3.9 and parse_height("3.9 m") == 3.9
    for none in ("default", "none", "", "below_default", "0"):
        assert parse_height(none) is None


def test_weights():
    assert parse_weight("15 st") == pytest.approx(13.6, abs=.1)
    assert parse_weight("10") == 10 and parse_weight("10 t") == 10
    assert parse_weight("30000 lbs") == pytest.approx(13.6, abs=.1)
    assert parse_weight("none") is None


def test_limits_from_a_map_file(tmp_path):
    osm = tmp_path / "small.osm"
    osm.write_text("""<osm version="0.6">
 <node id="1" lat="38.0" lon="-85.0"/><node id="2" lat="38.1" lon="-85.0"/>
 <way id="1"><nd ref="1"/><nd ref="2"/><tag k="highway" v="residential"/>
  <tag k="maxheight" v="13'0&quot;"/><tag k="maxheight:physical" v="12'10&quot;"/><tag k="maxweight" v="15 st"/></way>
 <way id="2"><nd ref="1"/><nd ref="2"/><tag k="waterway" v="canal"/><tag k="maxheight" v="3"/></way>
 <way id="3"><nd ref="1"/><nd ref="2"/><tag k="highway" v="service"/><tag k="maxheight" v="default"/></way>
</osm>""")
    found = limits(osm)
    assert [f["kind"] for f in found] == ["height", "weight"]
    assert [f["way"] for f in found] == [1, 1]
    assert found[0]["value"] == pytest.approx(3.91, abs=.01)
    assert found[0]["line"] == [[38.0, -85.0], [38.1, -85.0]]
    json.dumps(found)
