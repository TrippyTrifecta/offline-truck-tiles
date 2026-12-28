# Offline truck tiles

Builds [Valhalla](https://github.com/valhalla/valhalla) routing tiles and lists of posted height and weight limits and of
landmarks (railroad crossings, stop signs, well-known places) from OpenStreetMap, for routing on a phone without a signal. A GitHub Actions job runs it monthly and puts the result in Releases.

- `cat tiles.tar.* > tiles.tar` puts a release back together.
- `python tiles/cut.py tiles.tar limits.json line.json out/ landmarks.json` copies out the tiles, limits and landmarks along one route.
- `pyvalhalla` is pinned at 3.9.1 so the phone's router (3.9.2) is never older than the tiles.

Missing limits are common in the map. A road without one here is not known to be clear.

Data © OpenStreetMap contributors, [ODbL](https://opendatacommons.org/licenses/odbl/). The files in Releases are under the same license.
