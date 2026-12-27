from scto.graph import generate_city
from scto.optimizer import SmartCityOptimizer


def test_scenario_end_to_end():
    opt = SmartCityOptimizer(generate_city(225, 3), n_routes=5, fleet=12, seed=3)
    rep = opt.run_scenario(n_updates=30, seed=3)
    assert rep["traffic"]["results_identical"]
    for snap in (rep["before"], rep["after"]):
        a = snap["allocation"]
        assert a["dp"]["pax_per_hour"] == a["bnb"]["pax_per_hour"] >= a["greedy"]["pax_per_hour"]
        assert sum(a["dp"]["alloc"]) <= 12
        t = snap["tour"]
        assert t["exact_bnb"]["cost"] <= t["nearest_neighbor"]["cost"] + 1e-6
    c = rep["commute"]
    assert abs(c["dijkstra"]["cost"] - c["astar"]["cost"]) < 1e-9
    assert c["bfs"]["cost"] >= c["dijkstra"]["cost"] - 1e-9


def test_traffic_changes_round_trip_times():
    opt = SmartCityOptimizer(generate_city(144, 1), n_routes=4, fleet=10, seed=1)
    before = [r.round_trip_min for r in opt.routes]
    r0 = opt.routes[0]
    jam = [(a, b, opt.g.base[(a, b)] * 10) for a, b in zip(r0.path_out, r0.path_out[1:])]
    opt.traffic_event(jam)
    assert opt.routes[0].round_trip_min > before[0]
