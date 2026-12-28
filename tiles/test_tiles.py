import gzip
import json
import tarfile

import pytest

from cut import corridor, cut, landmarks_near, limits_near, tile_path
from landmarks import further, landmarks
from limits import limits, parse_height, parse_weight
from pack import _thin, pack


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


def limit(*line, way=1):
    return {"way": way, "kind": "height", "value": 3.9, "line": [list(p) for p in line]}


def test_cut_makes_one_trip_folder(tmp_path):
    line = [(38.0, -85.0), (38.1, -85.0)]
    inside, outside = tile_path(2, 38.05, -85.0), tile_path(2, 41.0, -80.0)
    src = tmp_path / "src"
    for name in (inside, outside):
        (src / name).parent.mkdir(parents=True, exist_ok=True)
        (src / name).write_bytes(b"x" * 5000)
    with tarfile.open(tmp_path / "tiles.tar", "w") as tar:
        tar.add(src, arcname=".")
    out = tmp_path / "out"
    done = cut(tmp_path / "tiles.tar", [limit((38.05, -85.0), (38.06, -85.0))], line, out)
    with tarfile.open(out / "tiles.tar") as tar:
        assert tar.getnames() == [inside]
        assert tar.extractfile(inside).read() == b"x" * 5000
    made = json.loads((out / "files.json").read_text())
    assert made["tiles"] == [inside]
    assert set(made["sizes"]) == {"tiles.tar", "limits.json", "line.json", "landmarks.json"}
    assert all((out / name).stat().st_size == size for name, size in made["sizes"].items())
    assert done["files"] == 1 and done["bytes"] == 5000 and 0 < done["gzipped"] < 5000 and done["limits"] == 1


def test_limits_are_kept_wherever_a_shipped_tile_reaches():
    names = corridor([(38.0, -85.0), (38.1, -85.0)])
    near = limit((39.9, -80.0), (38.02, -85.01), (38.05, -85.01))
    main_road_far_off = limit((39.5, -86.5), (39.6, -86.5), way=2)  # only in the 4 degree tile
    elsewhere = limit((45.0, -70.0), (45.1, -70.0), way=3)
    kept = limits_near([near, main_road_far_off, elsewhere], names)
    assert [x["way"] for x in kept] == [1, 2]
    assert kept[0]["line"] == [[39.9, -80.0], [38.05, -85.01]]  # the ends are enough, and small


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


def test_landmarks_from_a_map_file(tmp_path):
    osm = tmp_path / "small.osm"
    osm.write_text("""<osm version="0.6">
 <node id="1" lat="38.0" lon="-85.0"/>
 <node id="2" lat="38.001" lon="-85.0"><tag k="railway" v="level_crossing"/></node>
 <node id="3" lat="38.002" lon="-85.0"><tag k="highway" v="stop"/><tag k="direction" v="forward"/></node>
 <node id="4" lat="38.003" lon="-85.0"><tag k="highway" v="stop"/><tag k="direction" v="backward"/></node>
 <node id="5" lat="38.004" lon="-85.0"><tag k="highway" v="stop"/></node>
 <node id="6" lat="38.005" lon="-85.0"/>
 <node id="7" lat="38.006" lon="-85.001"><tag k="amenity" v="fuel"/><tag k="name" v="Test Food Mart"/><tag k="brand" v="Testoil"/></node>
 <node id="8" lat="38.006" lon="-85.002"><tag k="amenity" v="library"/><tag k="name" v="Some Long Name Library"/></node>
 <node id="9" lat="38.006" lon="-85.003"><tag k="shop" v="hairdresser"/><tag k="name" v="Small Shop"/></node>
 <node id="10" lat="38.007" lon="-85.0"><tag k="railway" v="level_crossing"/></node>
 <node id="11" lat="38.01" lon="-85.01"/><node id="12" lat="38.01" lon="-85.012"/><node id="13" lat="38.012" lon="-85.012"/><node id="14" lat="38.012" lon="-85.01"/>
 <way id="1"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="4"/><nd ref="5"/><nd ref="6"/><tag k="highway" v="residential"/></way>
 <way id="2"><nd ref="1"/><nd ref="10"/><tag k="highway" v="footway"/></way>
 <way id="3"><nd ref="11"/><nd ref="12"/><nd ref="13"/><nd ref="14"/><nd ref="11"/><tag k="shop" v="supermarket"/><tag k="name" v="Test Market"/></way>
</osm>""")
    found = landmarks(osm)
    assert [x for x in found if x["kind"] == "tracks"] == [{"kind": "tracks", "at": [38.001, -85.0], "heading": 0}]
    # A stop sign counts for one direction of travel; without one written down nobody can tell.
    assert [(x["at"][0], x.get("heading")) for x in found if x["kind"] == "stop"] == [(38.002, 0), (38.003, 180), (38.004, None)]
    assert [(x["name"], x["at"]) for x in found if x["kind"] == "place"] == [
        ("Testoil", [38.006, -85.001]), ("library", [38.006, -85.002]), ("Test Market", [38.011, -85.011])]


def test_hazards_and_lights_from_a_map_file(tmp_path):
    def way(n, a, b, **tags):
        return f'<way id="{n}"><nd ref="{a}"/><nd ref="{b}"/>' + "".join(f'<tag k="{k.replace("__", ":")}" v="{v}"/>' for k, v in tags.items()) + "</way>"
    osm = tmp_path / "small.osm"
    osm.write_text("""<osm version="0.6">
 <node id="1" lat="38.0" lon="-85.0"/><node id="2" lat="38.001" lon="-85.0"/>
 <node id="3" lat="38.002" lon="-85.0"><tag k="highway" v="traffic_signals"/></node>
 <node id="4" lat="38.003" lon="-85.0"><tag k="highway" v="traffic_signals"/><tag k="traffic_signals:direction" v="forward"/></node>
 <node id="5" lat="38.004" lon="-85.0"><tag k="highway" v="traffic_signals"/></node>
 <node id="6" lat="38.005" lon="-85.0"><tag k="traffic_calming" v="hump"/></node><node id="7" lat="38.006" lon="-85.0"/>
 <node id="8" lat="38.004" lon="-85.001"/><node id="9" lat="38.004" lon="-84.999"/>
 <node id="10" lat="38.01" lon="-85.01"><tag k="amenity" v="school"/><tag k="name" v="Old School (historical)"/></node>
 <node id="11" lat="38.01" lon="-85.02"/><node id="12" lat="38.01" lon="-85.022"/><node id="13" lat="38.012" lon="-85.022"/><node id="14" lat="38.012" lon="-85.02"/>
 <way id="1"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="4"/><nd ref="5"/><nd ref="6"/><nd ref="7"/><tag k="highway" v="primary"/></way>
 <way id="2"><nd ref="8"/><nd ref="5"/><nd ref="9"/><tag k="highway" v="residential"/></way>
 <way id="3"><nd ref="11"/><nd ref="12"/><nd ref="13"/><nd ref="14"/><nd ref="11"/><tag k="amenity" v="school"/></way>"""
        + way(4, 1, 2, highway="tertiary", incline="-10%") + way(5, 1, 2, highway="tertiary", incline="3%")
        + way(6, 1, 2, highway="tertiary", lanes="1", oneway="yes") + way(7, 1, 2, highway="tertiary", lanes="1")
        + way(8, 1, 2, highway="motorway_link", oneway="yes", maxspeed__advisory="25 mph") + "</osm>")
    found = landmarks(osm)
    of = lambda kind: [(x["at"][0], x.get("heading"), x.get("name")) for x in found if x["kind"] == kind]
    # Between crossings a light is for its own road only; on a crossing it's for every road there.
    assert of("light") == [(38.002, 0, None), (38.002, 180, None), (38.003, 0, None), (38.004, None, None)]
    assert of("hump") == [(38.005, 0, None), (38.005, 180, None)]
    assert of("steep") == [(38.0, 0, "down 10"), (38.001, 180, "up 10")]
    assert of("narrow") == [(38.0, 0, "one lane"), (38.001, 180, "one lane")]
    assert of("slow") == [(38.0, 0, "25")]
    # Where the road goes from there: an exit ramp starts on the highway, but isn't on the way of who stays on it.
    assert [x["to"] for x in found if x["kind"] == "steep"] == [[38.001, -85.0], [38.0, -85.0]]
    assert further([[38.0, -85.0], [38.0005, -85.0], [38.0012, -85.0], [38.01, -85.0]]) == [38.0012, -85.0]
    school, = [x for x in found if x["kind"] == "school"]
    assert school["at"] == [38.011, -85.021] and 130 < school["reach"] < 150


def test_landmarks_near_the_trip(tmp_path):
    names = corridor([(38.0, -85.0), (38.1, -85.0)])
    near, far = {"kind": "tracks", "at": [38.05, -85.0]}, {"kind": "tracks", "at": [41.0, -80.0]}
    assert landmarks_near([near, far], names) == [near]
    (tmp_path / "src").mkdir()
    with tarfile.open(tmp_path / "tiles.tar", "w") as tar:
        tar.add(tmp_path / "src", arcname=".")
    cut(tmp_path / "tiles.tar", [], [(38.0, -85.0), (38.1, -85.0)], tmp_path / "out", [near, far])
    assert json.loads((tmp_path / "out/landmarks.json").read_text()) == [near]
    sizes = json.loads((tmp_path / "out/files.json").read_text())["sizes"]
    assert sizes["landmarks.json"] == (tmp_path / "out/landmarks.json").stat().st_size


def test_pack_lets_a_phone_take_one_tile(tmp_path):
    src = tmp_path / "src"
    names = [tile_path(2, 38.0, -85.0), tile_path(2, 38.0, -84.75), tile_path(1, 38.0, -85.0)]
    for i, name in enumerate(names):
        (src / name).parent.mkdir(parents=True, exist_ok=True)
        (src / name).write_bytes(bytes([i]) * (4000 + i))
    with tarfile.open(tmp_path / "tiles.tar", "w") as tar:
        tar.add(src, arcname=".")
    out = tmp_path / "out"
    done = pack(tmp_path / "tiles.tar", [limit((38.05, -85.0), (38.06, -85.0))], [{"kind": "stop", "at": [38.0, -85.0]}], out, "t1", part_bytes=60)
    index = json.loads((out / "index.json").read_text())
    assert index["tag"] == "t1" and set(index["tiles"]) == set(names) and done["tiles"] == 3 and done["parts"] > 1
    for i, name in enumerate(names):
        part, at, packed, size = index["tiles"][name]
        data = gzip.decompress((out / f"tiles.pack.{part}").read_bytes()[at:at + packed])
        assert data == bytes([i]) * (4000 + i) and len(data) == size
    assert json.loads(gzip.decompress((out / "limits.jsonl.gz").read_bytes()).splitlines()[0])["kind"] == "height"
    assert len(gzip.decompress((out / "landmarks.jsonl.gz").read_bytes()).splitlines()) == 1


def test_a_packed_limit_keeps_every_tile_it_is_in():
    line = [[38.0, -85.0 + i / 100] for i in range(101)]
    thin = _thin(line)
    assert thin[0] == line[0] and thin[-1] == line[-1] and len(thin) < 8
    assert {tile_path(2, *p) for p in thin} == {tile_path(2, *p) for p in line}
