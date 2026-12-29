"""Companion choice (D25) on captured published town files: every published town within the
companion distance of Leutkirch, Houston and Hamburg (other-sea towns only for Leutkirch and
Hamburg), captured 2026-11-20. Published files carry no source checks, so every town counts as
unchecked here, as a legacy packet does in the build."""

import itertools
import json
from pathlib import Path

from downstream import companions
from downstream.pair_validation import checked_for_pairs
from downstream.site import decode_polyline

TOWNS = json.loads((Path(__file__).parent / "fixtures" / "companions.json").read_text())["towns"]


def _line_km(packet):
    """The capture kept no total_km, so measure the captured (simplified) line itself."""
    points = [{"lon": x, "lat": y} for x, y in decode_polyline(packet["polyline"])]
    return sum(companions._km(a, b) for a, b in itertools.pairwise(points))


for t in TOWNS:
    t["total_km"] = _line_km(t)
PACKETS = {t["town"]["geonameid"]: t for t in TOWNS}
BY_NAME = {(t["town"]["en"], t["town"]["cc"]): t["town"]["geonameid"] for t in TOWNS}


def gid(name, cc):
    return BY_NAME[(name, cc)]


def name(geonameid):
    return PACKETS[geonameid]["town"]["en"]


def test_published_files_count_as_unchecked():
    assert not any(checked_for_pairs(t) for t in TOWNS)


def test_dots_too_close_on_screen_skip_nearer_towns():
    # Leutkirch's Danube path to the Black Sea makes a wide map at a whole zoom level: every North
    # Sea town nearer than Brackenheim (Wangen 21 km, ..., Reutlingen 96 km) would sit too close to
    # it on the OG.
    table = companions.choose(PACKETS)
    kind, km, other = table[gid("Leutkirch", "DE")]
    assert (kind, name(other)) == ("other_sea", "Brackenheim")
    assert 155 < km < 156
    leutkirch = companions.town(PACKETS[gid("Leutkirch", "DE")])
    wangen = companions.town(PACKETS[gid("Wangen", "DE")])
    reutlingen = companions.town(PACKETS[gid("Reutlingen", "DE")])
    assert companions.gap_px(leutkirch, wangen) < companions.MIN_GAP_PX
    assert companions.gap_px(leutkirch, reutlingen) < companions.MIN_GAP_PX


def test_close_pairs_need_the_strict_source_checks():
    # Bad Oldesloe (Baltic Sea) is 38 km from Hamburg (North Sea) and clear on screen, but neither
    # file carries a passed source check. Hamburg's path is short, so (D26) no farther town
    # can stand in: it gets no companion.
    hamburg = companions.town(PACKETS[gid("Hamburg", "DE")])
    oldesloe = companions.town(PACKETS[gid("Bad Oldesloe", "DE")])
    assert companions._km(hamburg, oldesloe) < companions.SHORT_GAP_KM
    assert companions.gap_px(hamburg, oldesloe) >= companions.MIN_GAP_PX
    assert hamburg["path_km"] < companions.MIN_PATH_KM
    assert gid("Hamburg", "DE") not in companions.choose(PACKETS)


def test_same_sea_counts_when_the_mouth_is_far_away(monkeypatch):
    # Houston and Bay City both have short paths, so D26 drops the pair. With the length rule off,
    # the mouth rule still finds Bay City, whose river reaches the Gulf over 150 km further along.
    assert gid("Houston", "US") not in companions.choose(PACKETS)
    monkeypatch.setattr(companions, "MIN_PATH_KM", 0.0)
    kind, _, other = companions.choose(PACKETS)[gid("Houston", "US")]
    assert (kind, name(other)) == ("other_mouth", "Bay City")
    houston = companions.town(PACKETS[gid("Houston", "US")])
    bay_city = companions.town(PACKETS[other])
    assert companions._km(houston["mouth"], bay_city["mouth"]) >= companions.MOUTH_KM


def test_a_pair_over_the_payload_budget_is_never_chosen():
    # The fixture holds no candidate beyond Brackenheim, so Leutkirch is left alone.
    leutkirch = gid("Leutkirch", "DE")
    first = companions.choose(PACKETS)[leutkirch][2]
    asked = []

    def fits(a, b):
        asked.append((a, b))
        return first not in (a, b)

    assert leutkirch not in companions.choose(PACKETS, fits)
    assert (leutkirch, first) in asked


def test_no_companion_beyond_the_distance_limit():
    alone = {k: v for k, v in PACKETS.items() if v["town"]["en"] in ("Leutkirch", "Houston")}
    assert companions.choose(alone) == {}


def test_short_paths_pair_only_as_close_neighbours_on_different_seas():
    def check(a_km, b_km, kind, apart):
        return companions.worth_showing({"path_km": a_km}, kind, apart, {"path_km": b_km})

    assert check(100, 100, "other_mouth", 300)
    assert check(39, 102, "other_sea", 25)
    assert not check(39, 102, "other_mouth", 25)
    assert not check(39, 102, "other_sea", 41)
    assert not check(9.9, 102, "other_sea", 25)
