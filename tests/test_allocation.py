import pytest

from scto.allocation import (branch_and_bound, brute_force, concave_instance, dynamic_programming,
                             greedy, greedy_counterexample, random_instance, value_of)


def test_greedy_counterexample_is_suboptimal():
    tables, B = greedy_counterexample()
    g, dp, bb = greedy(tables, B), dynamic_programming(tables, B), branch_and_bound(tables, B)
    assert g.alloc == [2, 0] and g.value == 60
    assert dp.alloc == [0, 2] and dp.value == 90
    assert bb.value == 90


@pytest.mark.parametrize("seed", range(40))
def test_dp_and_bb_equal_brute_force(seed):
    R, B = 4, 6
    tables = random_instance(R, B, seed=seed)
    opt = brute_force(tables, B).value
    dp, bb = dynamic_programming(tables, B), branch_and_bound(tables, B)
    assert dp.value == pytest.approx(opt) and bb.value == pytest.approx(opt)
    for r in (dp, bb):
        assert sum(r.alloc) <= B and value_of(tables, r.alloc) == pytest.approx(r.value)
    assert greedy(tables, B).value <= opt + 1e-9


@pytest.mark.parametrize("seed", range(30))
def test_greedy_optimal_on_concave(seed):
    tables = concave_instance(6, 10, seed=seed)
    assert greedy(tables, 10).value == pytest.approx(dynamic_programming(tables, 10).value)


def test_greedy_fails_somewhere_on_random_threshold_instances():
    fails = sum(greedy(t, 12).value < dynamic_programming(t, 12).value - 1e-9
                for t in (random_instance(8, 12, seed=s) for s in range(50)))
    assert fails > 0


def test_greedy_unit_degenerates_on_thresholds():
    from scto.allocation import greedy_unit
    tables = [[0, 0, 0, 120], [0, 0, 80, 80]]   # both routes need >= 2 buses
    assert greedy_unit(tables, 3).value == 0     # no single bus helps -> stops
    assert greedy(tables, 3).value == 120
    assert dynamic_programming(tables, 3).value == 120
