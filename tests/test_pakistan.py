import math

import networkx as nx
import pytest

from scto.pakistan import PakistanNetwork, great_circle_km


@pytest.fixture(scope="module")
def net():
    return PakistanNetwork()


def test_dataset_loaded_and_strongly_connected(net):
    assert len(net.names) >= 60
    assert {"Quetta", "Karachi", "Lahore", "Islamabad", "Peshawar", "Gilgit", "Gwadar"} <= set(net.names)
    for metric in net.METRICS:
        assert nx.is_strongly_connected(net.graphs[metric].to_networkx())
    assert all(w > 0 for w in net.km.values()) and all(h > 0 for h in net.hours.values())


def test_great_circle_known_value():
    # Quetta (30.18N, 67.00E) to Karachi (24.86N, 67.01E): about 592 km along the meridian
    assert great_circle_km(30.18, 67.0, 24.86, 67.01) == pytest.approx(592, abs=5)


@pytest.mark.parametrize("metric", ["distance", "time"])
def test_heuristic_admissible_and_consistent(net, metric):
    g = net.graphs[metric]
    G = g.to_networkx()
    for t in range(0, len(net.names), 7):
        h = net.heuristic(metric, t)
        dist = nx.single_source_dijkstra_path_length(G.reverse(), t, weight="weight")
        for v in range(len(net.names)):
            assert h(v) <= dist[v] + 1e-9
        for u, v, w in g.edges():
            assert h(u) <= w + h(v) + 1e-9


@pytest.mark.parametrize("metric", ["distance", "time"])
def test_all_pairs_astar_and_dijkstra_match_networkx(net, metric):
    G = net.graphs[metric].to_networkx()
    ref = dict(nx.all_pairs_dijkstra_path_length(G, weight="weight"))
    for a in net.names:
        for b in net.names:
            if a == b:
                continue
            ia, ib = net.index[a], net.index[b]
            for algo in ("astar", "dijkstra"):
                r = net.route(a, b, metric, algo)
                val = r.km if metric == "distance" else r.hours
                assert val == pytest.approx(ref[ia][ib])
                assert r.cities[0] == a and r.cities[-1] == b


def test_quetta_to_karachi(net):
    r = net.route("Quetta", "Karachi", "distance")
    assert r.found and r.cities[0] == "Quetta" and r.cities[-1] == "Karachi"
    assert 500 < r.km < 1000          # great-circle 592 km; OSRM ~685 km
    a = net.route("Quetta", "Karachi", "distance", "astar")
    d = net.route("Quetta", "Karachi", "distance", "dijkstra")
    assert a.expanded <= d.expanded


def test_bfs_dfs_not_better_than_optimal(net):
    for a, b in (("Quetta", "Karachi"), ("Gwadar", "Gilgit"), ("Peshawar", "Badin")):
        opt = net.route(a, b, "distance", "dijkstra").km
        for algo in ("bfs", "dfs"):
            assert net.route(a, b, "distance", algo).km >= opt - 1e-9


def test_closure_reroutes_and_dp_repair_matches(net):
    from scto.pathfinding import dijkstra_all

    net2 = PakistanNetwork()
    r = net2.route("Quetta", "Karachi", "distance")
    tr = net2.tree("Quetta", "distance")
    a, b = r.cities[0], r.cities[1]
    net2.set_closed(a, b, True, trees=[tr])
    r2 = net2.route("Quetta", "Karachi", "distance")
    assert r2.found and r2.km >= r.km - 1e-9
    assert not any({x, y} == {a, b} for x, y in zip(r2.cities, r2.cities[1:]))
    ref, _, _ = dijkstra_all(net2.graphs["distance"], net2.index["Quetta"])
    assert all((math.isinf(x) and math.isinf(y)) or x == pytest.approx(y) for x, y in zip(tr.dist, ref))
    rt = net2.tree_route(tr, "Karachi", "distance")
    assert rt.km == pytest.approx(r2.km)
    for algo in ("bfs", "dfs"):    # weight-blind searches must also avoid the closed road
        p = net2.route("Quetta", "Karachi", "distance", algo).cities
        assert not any({x, y} == {a, b} for x, y in zip(p, p[1:]))
    net2.set_closed(a, b, False, trees=[tr])
    assert net2.route("Quetta", "Karachi", "distance").km == pytest.approx(r.km)
    ref, _, _ = dijkstra_all(net2.graphs["distance"], net2.index["Quetta"])
    assert all(x == pytest.approx(y) for x, y in zip(tr.dist, ref))


def test_isolating_a_city_gives_no_route():
    net2 = PakistanNetwork()
    t = net2.index["Skardu"]
    for (u, v) in list(net2.km):
        if v == t:
            net2.set_closed(net2.names[u], net2.names[v], True)
    assert not net2.route("Lahore", "Skardu").found


def test_validation_gap_is_reported(net):
    assert len(net.validation) >= 10
    for (a, b), (km, h) in net.validation.items():
        # OSRM's reference is its FASTEST route, so compare time with time: our network can only use the
        # listed highway segments, so its fastest route cannot be much faster than OSRM's.
        r = net.route(a, b, "time")
        assert r.hours >= 0.95 * h


def test_road_shapes_oriented_and_connected(net):
    r = net.route("Quetta", "Karachi")
    for a, b in zip(r.cities, r.cities[1:]):
        pts = net.shape(a, b)
        (la1, lo1), (la2, lo2) = net.latlon[net.index[a]], net.latlon[net.index[b]]
        # the shape starts near a and ends near b (OSRM snaps city points to the nearest road)
        assert great_circle_km(pts[0][1], pts[0][0], la1, lo1) < 15
        assert great_circle_km(pts[-1][1], pts[-1][0], la2, lo2) < 15
    full = net.route_shape(r.cities)
    assert len(full) >= len(r.cities)
