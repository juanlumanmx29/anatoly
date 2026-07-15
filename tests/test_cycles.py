from anatoly.cycles import find_cycles


def test_sin_ciclo():
    g = {"A": {"B"}, "B": {"C"}, "C": set()}
    assert find_cycles(g) == []


def test_ciclo_simple():
    g = {"A": {"B"}, "B": {"A"}}
    cycles = find_cycles(g)
    assert len(cycles) == 1
    assert cycles[0][0] == cycles[0][-1]


def test_ciclo_triple_dedup():
    g = {"A": {"B"}, "B": {"C"}, "C": {"A"}}
    cycles = find_cycles(g)
    assert len(cycles) == 1
    assert set(cycles[0]) == {"A", "B", "C"}


def test_deps_a_nodo_inexistente_se_ignoran():
    g = {"A": {"B", "Z"}, "B": set()}
    assert find_cycles(g) == []
