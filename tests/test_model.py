from anatoly import model as M


def build(**kw):
    return M.render_new_ticket(
        tid=kw.get("tid", "TICKET-BACK-3"),
        title=kw.get("title", "Endpoint valida RUT"),
        dest=kw.get("dest", "backend"),
        origin_module=kw.get("origin", "plan"),
        urgency=kw.get("urgency", "NORMAL"),
        depends_on=kw.get("depends_on", []),
        caduca=kw.get("caduca", ""),
        motivacion="m", cambio="c", criterio="cr", verificacion="v",
        date="2026-07-15", uuid="aaaaaaaa",
    )


def test_render_parse_roundtrip():
    t = M.parse_ticket_text(build(depends_on=["TICKET-FRONT-1"], caduca="2026-08-01",
                                  urgency="BLOCKING"))
    assert t.id == "TICKET-BACK-3"
    assert t.prefix == "BACK"
    assert t.title == "Endpoint valida RUT"
    assert t.dest == "backend"
    assert t.abierto == "2026-07-15"
    assert t.abierto_by == "plan"
    assert t.deps() == ["TICKET-FRONT-1"]
    assert t.caduca() == "2026-08-01"
    assert t.urgency() == "BLOCKING"


def test_draft_without_bitacora():
    text = "# TICKET-BACK-9 — sin bitácora\n\n- **Para**: backend\n"
    t = M.parse_ticket_text(text)
    assert t.effective_state() == "DRAFT"
    assert not t.is_active()


def test_state_progression():
    text = build()
    t = M.parse_ticket_text(text)
    assert t.effective_state() == "OPEN"
    text = M.append_entry_to_text(text, M.render_entry(state="IN-PROGRESS", author="backend"))
    t = M.parse_ticket_text(text)
    assert t.effective_state() == "IN-PROGRESS"
    assert t.in_progress_sessions() == ["backend"]
    text = M.append_entry_to_text(text, M.render_entry(state="DONE", author="backend", sha="abc1234"))
    t = M.parse_ticket_text(text)
    assert t.effective_state() == "DONE"
    assert t.is_closed()
    assert t.closing()["sha"] == "abc1234"


def test_reopen_equivales_open():
    text = build()
    text = M.append_entry_to_text(text, M.render_entry(state="DONE", author="backend", sha="a1b2c3d"))
    text = M.append_entry_to_text(text, M.render_entry(state="REOPENED", author="plan"))
    t = M.parse_ticket_text(text)
    assert t.effective_state() == "OPEN"
    assert t.is_active()


def test_note_preserva_estado():
    text = build()
    text = M.append_entry_to_text(text, M.render_entry(state="IN-PROGRESS", author="backend"))
    text = M.append_entry_to_text(text, M.render_entry(state="NOTE", author="backend", body="un comentario"))
    t = M.parse_ticket_text(text)
    assert t.effective_state() == "IN-PROGRESS"


def test_urgency_desde_entrada_posterior():
    text = build(urgency="NORMAL")
    text = M.append_entry_to_text(text, M.render_entry(state="UPDATE", author="plan",
                                                       body="- **Urgencia**: BLOCKING"))
    t = M.parse_ticket_text(text)
    assert t.urgency() == "BLOCKING"


def test_deps_desde_spec_y_entrada():
    text = build(depends_on=["TICKET-FRONT-1"])
    text = M.append_entry_to_text(text, M.render_entry(state="NOTE", author="plan",
                                                       body="- **Depende-de**: TICKET-DB-2"))
    t = M.parse_ticket_text(text)
    assert t.deps() == ["TICKET-FRONT-1", "TICKET-DB-2"]


def test_next_number(tmp_path):
    d = tmp_path / "tickets"
    d.mkdir()
    assert M.next_number(d, "BACK") == 1
    (d / "TICKET-BACK-1.md").write_text("# TICKET-BACK-1 — x", encoding="utf-8")
    (d / "TICKET-BACK-4.md").write_text("# TICKET-BACK-4 — x", encoding="utf-8")
    assert M.next_number(d, "BACK") == 5
    assert M.existing_numbers(d, "BACK") == [1, 4]
