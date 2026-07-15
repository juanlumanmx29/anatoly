from anatoly import cli, config
from anatoly import model as M
from anatoly import watch as W


def run(*args):
    return cli.main(list(args))


def test_init_new_queue_watch(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    proj.mkdir()
    monkeypatch.setenv("ANATOLY_ROOT", str(proj))

    assert run("init", "--project", str(proj), "--name", "T") == 0
    assert config.modules_toml(proj).exists()
    assert (config.skill_dir(proj) / "SKILL.md").exists()
    assert (config.commands_dir(proj) / "anatoly-backend.md").exists()
    assert (config.commands_dir(proj) / "anatoly-frontend.md").exists()
    assert (config.sessions_dir(proj) / "planner.md").exists()

    assert run("new", "--to", "backend", "--title", "X", "--urgency", "BLOCKING") == 0
    tickets = M.parse_all(config.tickets_dir(proj))
    assert "TICKET-BACK-1" in tickets
    assert "OPEN backend TICKET-BACK-1" in config.queue_log(proj).read_text(encoding="utf-8")

    assert W.watch(proj, "backend", once=True, printer=lambda *a: None) == 0
    assert W.watch(proj, "frontend", once=True, printer=lambda *a: None) == 1

    assert run("take", "TICKET-BACK-1", "--as", "backend") == 0
    assert run("done", "TICKET-BACK-1", "--sha", "abc1234", "--entregable", "listo", "--as", "backend") == 0
    t = M.parse_ticket_file(config.tickets_dir(proj) / "TICKET-BACK-1.md")
    assert t.effective_state() == "DONE"
    assert t.entries[-1].entregable() == "listo"


def test_new_a_modulo_inexistente_falla(tmp_path, monkeypatch):
    proj = tmp_path / "p"
    proj.mkdir()
    monkeypatch.setenv("ANATOLY_ROOT", str(proj))
    run("init", "--project", str(proj))
    assert run("new", "--to", "ghost", "--title", "X") == 1


def test_ask_con_fake_claude(tmp_path, monkeypatch):
    proj = tmp_path / "p2"
    proj.mkdir()
    monkeypatch.setenv("ANATOLY_ROOT", str(proj))
    run("init", "--project", str(proj))

    fake = tmp_path / "fake.py"
    fake.write_text(
        "#!/usr/bin/env python3\n"
        "import sys, json\n"
        "sys.stdin.read()\n"
        "print(json.dumps([\n"
        "  {'dest':'backend','title':'guardar rut'},\n"
        "  {'dest':'frontend','title':'boton rut','depends_on':[0]},\n"
        "]))\n",
        encoding="utf-8",
    )
    fake.chmod(0o755)
    monkeypatch.setenv("ANATOLY_FAKE_CLAUDE", str(fake))

    assert run("ask", "que se guarde y pida el RUT", "--auto") == 0
    tickets = M.parse_all(config.tickets_dir(proj))
    assert len(tickets) == 2
    front = [t for t in tickets.values() if t.dest == "frontend"][0]
    assert front.deps()  # el frontend depende del backend (índice 0)


def test_init_preserva_claudemd_existente(tmp_path, monkeypatch):
    proj = tmp_path / "p3"
    proj.mkdir()
    (proj / "CLAUDE.md").write_text("# Previo\n\nNo perder esto.\n", encoding="utf-8")
    monkeypatch.setenv("ANATOLY_ROOT", str(proj))
    run("init", "--project", str(proj))
    txt = (proj / "CLAUDE.md").read_text(encoding="utf-8")
    assert "No perder esto." in txt
    assert "anatoly:start" in txt and "anatoly:end" in txt


def test_module_add_scaffolda(tmp_path, monkeypatch):
    proj = tmp_path / "p4"
    proj.mkdir()
    monkeypatch.setenv("ANATOLY_ROOT", str(proj))
    run("init", "--project", str(proj), "--no-modules")
    assert run("module", "add", "infra", "--responsibility", "CI y despliegue") == 0
    assert (config.sessions_dir(proj) / "infra.md").exists()
    assert (config.commands_dir(proj) / "anatoly-infra.md").exists()
    assert "infra" in (proj / "CLAUDE.md").read_text(encoding="utf-8")
