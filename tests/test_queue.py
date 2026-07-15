from datetime import datetime

from anatoly import model as M
from anatoly import queue as Q


def mk(tid, dest, *, urgency="NORMAL", depends=None, entries=None, date="2026-07-15"):
    text = M.render_new_ticket(
        tid=tid, title=f"t {tid}", dest=dest, origin_module="plan",
        urgency=urgency, depends_on=depends or [], motivacion="m", cambio="c",
        criterio="cr", verificacion="v", date=date, uuid="aaaaaaaa",
    )
    for e in (entries or []):
        text = M.append_entry_to_text(text, M.render_entry(**e))
    return M.parse_ticket_text(text)


def index(tickets):
    return {t.id: t for t in tickets}


def test_clasificacion_basica():
    tickets = index([
        mk("TICKET-BACK-1", "backend", urgency="BLOCKING"),
        mk("TICKET-BACK-2", "backend"),
        mk("TICKET-FRONT-1", "frontend", depends=["TICKET-BACK-2"]),
        mk("TICKET-BACK-3", "backend", entries=[{"state": "IN-PROGRESS", "author": "backend"}]),
    ])
    res = Q.compute(tickets)
    assert [t.id for t in res.blocking] == ["TICKET-BACK-1"]
    assert [t.id for t in res.normal] == ["TICKET-BACK-2"]
    assert [t.id for t in res.dep_blocked] == ["TICKET-FRONT-1"]
    assert [t.id for t in res.in_progress] == ["TICKET-BACK-3"]
    # workable: BLOCKING antes que NORMAL
    assert [t.id for t in res.workable()] == ["TICKET-BACK-1", "TICKET-BACK-2"]


def test_dependencia_se_desbloquea_al_cerrar():
    dep_closed = mk("TICKET-BACK-2", "backend", entries=[
        {"state": "DONE", "author": "backend", "sha": "abc1234"}])
    front = mk("TICKET-FRONT-1", "frontend", depends=["TICKET-BACK-2"])
    res = Q.compute(index([dep_closed, front]))
    assert [t.id for t in res.normal] == ["TICKET-FRONT-1"]
    assert res.dep_blocked == []


def test_pending_dep_inexistente():
    front = mk("TICKET-FRONT-1", "frontend", depends=["TICKET-DB-9"])
    res = Q.compute(index([front]))
    assert res.pending_deps["TICKET-FRONT-1"] == ["TICKET-DB-9 (no existe)"]


def test_ciclo_deadlock():
    a = mk("TICKET-BACK-1", "backend", depends=["TICKET-FRONT-1"])
    b = mk("TICKET-FRONT-1", "frontend", depends=["TICKET-BACK-1"])
    res = Q.compute(index([a, b]))
    assert len(res.cycles) == 1


def test_stale_y_orphan():
    now = datetime(2026, 8, 1)
    viejo = mk("TICKET-BACK-1", "backend", date="2026-07-01")
    orphan = mk("TICKET-BACK-2", "backend", date="2026-07-01", entries=[
        {"state": "IN-PROGRESS", "author": "backend", "date": "2026-07-01"}])
    res = Q.compute(index([viejo, orphan]), now=now)
    stale_ids = {s["id"] for s in res.stale}
    assert "TICKET-BACK-1" in stale_ids
    assert "TICKET-BACK-2" in res.orphans


def test_caducado_marca_stale():
    now = datetime(2026, 8, 2)
    tt = M.parse_ticket_text(M.render_new_ticket(
        tid="TICKET-BACK-1", title="x", dest="backend", origin_module="plan",
        caduca="2026-08-01", motivacion="m", cambio="c", criterio="cr",
        verificacion="v", date="2026-08-01", uuid="aaaaaaaa"))
    res = Q.compute({tt.id: tt}, now=now)
    assert any("CADUCADO" in s["reason"] for s in res.stale)


def test_filter_by_module():
    tickets = index([
        mk("TICKET-BACK-1", "backend", urgency="BLOCKING"),
        mk("TICKET-FRONT-1", "frontend"),
    ])
    res = Q.compute(tickets)
    view = Q.filter_by_module(res, "frontend")
    assert [t.id for t in view.workable()] == ["TICKET-FRONT-1"]
    assert view.blocking == []
