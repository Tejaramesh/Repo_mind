"""BFS over reverse edges: depths, cycles, shortest depth, ordering (T111)."""

from app.impact.graph import bfs_dependents


def test_direct_dependents_are_depth_one_and_indirect_depth_two() -> None:
    reverse = {"core.py": ["service.py"], "service.py": ["app.py"]}
    assert bfs_dependents(reverse, "core.py") == [("service.py", 1), ("app.py", 2)]


def test_cycles_terminate_and_each_file_appears_once() -> None:
    reverse = {"a.py": ["b.py"], "b.py": ["a.py", "c.py"], "c.py": ["b.py"]}
    result = bfs_dependents(reverse, "a.py")
    assert result == [("b.py", 1), ("c.py", 2)]


def test_shortest_depth_wins_when_reachable_two_ways() -> None:
    reverse = {"core.py": ["x.py", "y.py"], "x.py": ["z.py"], "y.py": ["w.py"], "w.py": ["z.py"]}
    depths = dict(bfs_dependents(reverse, "core.py"))
    assert depths["z.py"] == 2
    assert depths["w.py"] == 2


def test_results_sorted_by_depth_then_path() -> None:
    reverse = {"t.py": ["b.py", "a.py"]}
    assert bfs_dependents(reverse, "t.py") == [("a.py", 1), ("b.py", 1)]


def test_no_dependents_is_an_empty_list_not_an_error() -> None:
    assert bfs_dependents({}, "lonely.py") == []
