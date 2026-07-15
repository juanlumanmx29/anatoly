"""CLI `anatoly` — la plomería determinista que la skill de Claude Code invoca desde
lenguaje natural (y que también se puede usar directo en terminal).

Comandos: init · module add/list · ask · new · queue · inbox · watch · take · done ·
reject · show · status.
"""

from __future__ import annotations

import argparse
import sys
from importlib import resources
from pathlib import Path

from . import claudemd, config
from . import coordinator
from . import model as M
from . import watch as W
from .gitlocal import GitError, GitRepo
from .queue import compute, filter_by_module, render_text
from .registry import Module, Registry, default_prefix, render_module_block


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _die(msg: str) -> None:
    print(f"error: {msg}", file=sys.stderr)
    raise SystemExit(1)


def _read_tpl(*parts: str) -> str:
    ref = resources.files("anatoly").joinpath("templates", *parts)
    return ref.read_text(encoding="utf-8")


def _fill(text: str, mapping: dict[str, str]) -> str:
    for k, v in mapping.items():
        text = text.replace("{{" + k + "}}", v)
    return text


def _require_root() -> Path:
    root = config.find_root()
    if root is None:
        _die("no encuentro un proyecto Anatoly (falta `anatoly/modules.toml`). "
             "Corre `anatoly init` en la raíz del proyecto.")
    return root  # type: ignore[return-value]


def _repo(root: Path, cfg: config.Config, author: str = "anatoly") -> GitRepo:
    return GitRepo(root, author=author)


def _commit(root: Path, cfg: config.Config, message: str, paths: list[Path], author: str = "anatoly") -> None:
    if cfg.git_autocommit:
        _repo(root, cfg, author).autocommit(message, paths)


def _split_ids(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [x.strip() for x in raw.replace(",", " ").split() if x.strip()]


# ---------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------
def _parse_module_spec(spec: str) -> Module:
    """`slug[:PREFIX[:responsabilidad]]`. La responsabilidad puede contener ':'."""
    parts = spec.split(":", 2)
    slug = parts[0].strip().lower()
    prefix = (parts[1].strip().upper() if len(parts) > 1 and parts[1].strip() else default_prefix(slug))
    resp = parts[2].strip() if len(parts) > 2 else ""
    kind = slug if slug in ("backend", "frontend") else "other"
    return Module(slug=slug, prefix=prefix, responsibility=resp, kind=kind, path="")


def _default_modules() -> list[Module]:
    return [
        _parse_module_spec('backend:BACK:API, dominio, persistencia y validaciones.'),
        _parse_module_spec('frontend:FRONT:UI, vistas, estado de cliente e integración con el backend.'),
    ]


def _interactive_modules() -> list[Module]:
    print("Definamos los módulos del proyecto. Por defecto propongo: backend, frontend.")
    print("Enter para aceptar el default; o escribe slugs separados por coma (ej. backend, frontend, infra).")
    try:
        raw = input("Módulos: ").strip()
    except EOFError:
        raw = ""
    if not raw:
        return _default_modules()
    mods = []
    for slug in [s.strip().lower() for s in raw.replace(",", " ").split() if s.strip()]:
        try:
            resp = input(f"  responsabilidad de '{slug}' (Enter para omitir): ").strip()
        except EOFError:
            resp = ""
        m = _parse_module_spec(slug)
        mods.append(Module(slug=m.slug, prefix=m.prefix, responsibility=resp, kind=m.kind, path=""))
    return mods


def _scaffold_module(root: Path, project: str, m: Module) -> list[Path]:
    """Escribe el prompt de sesión resolutora y el comando `/anatoly-<slug>` del módulo."""
    mapping = {"PROJECT": project, "MODULE": m.slug, "PREFIX": m.prefix,
               "RESPONSIBILITY": m.responsibility or "(sin descripción)", "KIND": m.kind}
    sess = config.sessions_dir(root) / f"{m.slug}.md"
    sess.parent.mkdir(parents=True, exist_ok=True)
    sess.write_text(_fill(_read_tpl("resolve.md"), mapping), encoding="utf-8")
    cmd = config.commands_dir(root) / f"anatoly-{m.slug}.md"
    cmd.parent.mkdir(parents=True, exist_ok=True)
    cmd.write_text(_fill(_read_tpl("command.md"), mapping), encoding="utf-8")
    return [sess, cmd]


def cmd_init(args) -> None:
    root = Path(args.project).resolve() if args.project else Path.cwd()
    if config.modules_toml(root).exists():
        _die(f"ya existe un proyecto Anatoly en {root} (anatoly/modules.toml). "
             f"Usa `anatoly module add` para sumar módulos.")
    project = args.name or root.name

    if args.module:
        modules = [_parse_module_spec(s) for s in args.module]
    elif args.no_modules:
        modules = []
    elif args.interactive:
        modules = _interactive_modules()
    else:
        modules = _default_modules()

    adir = config.anatoly_dir(root)
    (adir / "tickets").mkdir(parents=True, exist_ok=True)
    config.sessions_dir(root).mkdir(parents=True, exist_ok=True)

    # modules.toml
    body = _read_tpl("modules_header.toml")
    for m in modules:
        body += render_module_block(m)
    config.modules_toml(root).write_text(body, encoding="utf-8")

    # config.toml
    config.save(root, config.Config(project=project))

    # queue.log, protocol.md, README, planner, skill
    config.queue_log(root).write_text("", encoding="utf-8")
    (adir / "protocol.md").write_text(_fill(_read_tpl("protocol.md"), {"PROJECT": project}), encoding="utf-8")
    (adir / "README.md").write_text(_fill(_read_tpl("readme.md"), {"PROJECT": project}), encoding="utf-8")
    mods_list = "\n".join(f"- {m.slug} ({m.prefix}): {m.responsibility or '—'}" for m in modules) or "(ninguno aún)"
    (config.sessions_dir(root) / "planner.md").write_text(
        _fill(_read_tpl("planner.md"), {"PROJECT": project, "MODULES_LIST": mods_list}), encoding="utf-8")
    skill = config.skill_dir(root) / "SKILL.md"
    skill.parent.mkdir(parents=True, exist_ok=True)
    skill.write_text(_fill(_read_tpl("skill.md"), {"PROJECT": project, "MODULES_LIST": mods_list}), encoding="utf-8")

    # per-module scaffolding
    for m in modules:
        _scaffold_module(root, project, m)

    # CLAUDE.md managed block
    reg = Registry.load(adir)
    claudemd.write_project_block(root, project, reg)

    # git
    cfg = config.load(root)
    committed = "(git off)"
    if cfg.git_autocommit:
        repo = GitRepo(root, author="anatoly")
        repo.ensure_repo()
        ok = repo.commit_paths(f"anatoly: init ({project})",
                               [Path("anatoly"), Path(".claude"), Path("CLAUDE.md")])
        committed = "commit hecho" if ok else "sin cambios que commitear"

    print(f"Anatoly instalado en {root}")
    print(f"  proyecto: {project}")
    print(f"  módulos: {', '.join(m.slug for m in modules) or '(ninguno)'}")
    print(f"  git: {committed}")
    if modules:
        print("  sesiones resolutoras: " + ", ".join(f"/anatoly-{m.slug}" for m in modules))


# ---------------------------------------------------------------------------
# module
# ---------------------------------------------------------------------------
def cmd_module_add(args) -> None:
    root = _require_root()
    cfg = config.load(root)
    reg = Registry.load(config.anatoly_dir(root))
    if reg.by_slug(args.slug):
        _die(f"el módulo '{args.slug}' ya existe")
    m = _parse_module_spec(f"{args.slug}:{args.prefix or ''}:{args.responsibility or ''}")
    if args.kind:
        m = Module(slug=m.slug, prefix=m.prefix, responsibility=m.responsibility, kind=args.kind, path=args.path or "")
    elif args.path:
        m = Module(slug=m.slug, prefix=m.prefix, responsibility=m.responsibility, kind=m.kind, path=args.path)

    with config.modules_toml(root).open("a", encoding="utf-8") as f:
        f.write(render_module_block(m))

    paths = _scaffold_module(root, cfg.project, m)
    target = claudemd.refresh(root, cfg.project)
    _commit(root, cfg, f"anatoly: módulo {m.slug}",
            [config.modules_toml(root), target, *paths])
    print(f"módulo '{m.slug}' (prefijo {m.prefix}) agregado. Sesión resolutora: /anatoly-{m.slug}")


def cmd_module_list(args) -> None:
    root = _require_root()
    reg = Registry.load(config.anatoly_dir(root))
    if not reg.modules:
        print("(sin módulos)")
        return
    for m in reg.modules:
        path = f"  path={m.path}" if m.path else ""
        print(f"  {m.slug:<14} {m.prefix:<8} {m.kind:<9} {m.responsibility}{path}")


# ---------------------------------------------------------------------------
# creación de tickets
# ---------------------------------------------------------------------------
def _create_tickets(root: Path, cfg: config.Config, reg: Registry, origin: str,
                    proposals: list[dict]) -> list[Path]:
    """Escribe uno o más tickets (resolviendo deps por índice), appendea a queue.log y
    devuelve las rutas creadas."""
    tdir = config.tickets_dir(root)
    # Alocar IDs por prefijo destino.
    created: list[Path] = []
    ids: list[str] = []
    # Pre-alocar: numeración incremental por prefijo, contando lo que vamos creando.
    running: dict[str, int] = {}
    for p in proposals:
        dest = p["dest"]
        prefix = reg.prefix_for_module(dest) or dest.upper()
        base = running.get(prefix)
        if base is None:
            base = M.next_number(tdir, prefix)
        else:
            base += 1
        running[prefix] = base
        ids.append(f"TICKET-{prefix}-{base}")

    for i, p in enumerate(proposals):
        deps = _resolve_batch_deps(p.get("depends_on") or [], ids)
        md = M.render_new_ticket(
            tid=ids[i], title=p.get("title", "(sin título)"), dest=p["dest"],
            origin_module=origin, urgency=p.get("urgency", "NORMAL"),
            depends_on=deps, caduca=p.get("caduca", ""), motivacion=p.get("motivacion", ""),
            cambio=p.get("cambio", ""), criterio=p.get("criterio", ""),
            verificacion=p.get("verificacion", ""),
        )
        path = tdir / M.ticket_filename(ids[i])
        path.write_text(md, encoding="utf-8")
        W.append_event(root, state="OPEN", module=p["dest"], tid=ids[i], title=p.get("title", ""))
        created.append(path)

    _commit(root, cfg, f"anatoly: +{len(created)} ticket(s)",
            [*created, config.queue_log(root)])
    return created


def _resolve_batch_deps(depends_on: list, ids: list[str]) -> list[str]:
    out = []
    for d in depends_on:
        if isinstance(d, bool):
            continue
        if isinstance(d, int) and 0 <= d < len(ids):
            out.append(ids[d])
        elif isinstance(d, str) and d.startswith("TICKET-"):
            out.append(d)
    return out


def cmd_new(args) -> None:
    root = _require_root()
    cfg = config.load(root)
    reg = Registry.load(config.anatoly_dir(root))
    origin = args.origin or cfg.default_origin
    if not reg.by_slug(args.to):
        _die(f"módulo destino '{args.to}' no está en modules.toml (usa `anatoly module add {args.to}`)")
    proposal = {
        "dest": args.to, "title": args.title, "urgency": args.urgency,
        "depends_on": _split_ids(args.depends), "caduca": args.caduca or "",
        "motivacion": args.motivacion or "", "cambio": args.cambio or "",
        "criterio": args.criterio or "", "verificacion": args.verificacion or "",
    }
    paths = _create_tickets(root, cfg, reg, origin, [proposal])
    tid = paths[0].stem
    deps = _split_ids(args.depends)
    print(f"creado {tid} → {args.to}" + (f" (depende de {', '.join(deps)})" if deps else ""))


def cmd_ask(args) -> None:
    root = _require_root()
    cfg = config.load(root)
    reg = Registry.load(config.anatoly_dir(root))
    origin = args.origin or cfg.default_origin
    if not reg.modules:
        _die("no hay módulos; agrega al menos uno con `anatoly module add`")

    print("descomponiendo la petición…", file=sys.stderr)
    proposals = coordinator.decompose(args.text, reg.as_prompt_lines(), origin, cfg.claude_cmd)
    if not proposals:
        _die("el planner no propuso ningún ticket")
    for i, p in enumerate(proposals):
        if not reg.by_slug(p.get("dest", "")):
            _die(f"ticket #{i} enruta a módulo desconocido '{p.get('dest')}'")

    print(f"\nVoy a crear {len(proposals)} ticket(s) (origen: {origin}):")
    for i, p in enumerate(proposals):
        dep = _fmt_dep_preview(p.get("depends_on") or [], proposals)
        print(f"  • #{i} → {p['dest']:<12} {p.get('urgency','NORMAL'):<8} {p.get('title','(sin título)')}"
              + (f"   depende de {dep}" if dep else ""))
    if not args.auto:
        try:
            ans = input("¿Confirmar y encolar? [s/N] ").strip().lower()
        except EOFError:
            ans = ""
        if ans not in ("s", "si", "sí", "y", "yes"):
            print("cancelado.")
            return

    paths = _create_tickets(root, cfg, reg, origin, proposals)
    print(f"\ncreados y encolados: {', '.join(p.stem for p in paths)}")


def _fmt_dep_preview(depends_on: list, proposals: list[dict]) -> str:
    parts = []
    for d in depends_on:
        if isinstance(d, bool):
            continue
        if isinstance(d, int) and 0 <= d < len(proposals):
            parts.append(f"#{d} ({proposals[d].get('dest','?')})")
        elif isinstance(d, str):
            parts.append(d)
    return ", ".join(parts)


# ---------------------------------------------------------------------------
# cola / vistas
# ---------------------------------------------------------------------------
def cmd_queue(args) -> None:
    root = _require_root()
    res = compute(M.parse_all(config.tickets_dir(root)))
    print(render_text(res, title="Cola"))


def cmd_inbox(args) -> None:
    root = _require_root()
    reg = Registry.load(config.anatoly_dir(root))
    if not reg.by_slug(args.module):
        _die(f"módulo '{args.module}' no existe")
    res = compute(M.parse_all(config.tickets_dir(root)))
    print(render_text(filter_by_module(res, args.module), module=args.module, title="Inbox"))


def cmd_watch(args) -> None:
    root = _require_root()
    cfg = config.load(root)
    reg = Registry.load(config.anatoly_dir(root))
    if not reg.by_slug(args.module):
        _die(f"módulo '{args.module}' no existe")
    rc = W.watch(root, args.module, poll_seconds=args.poll or cfg.poll_seconds,
                 timeout=args.timeout, once=args.once, notify=cfg.notify)
    raise SystemExit(rc)


# ---------------------------------------------------------------------------
# transiciones
# ---------------------------------------------------------------------------
def _ticket_path(root: Path, tid: str) -> Path:
    p = config.tickets_dir(root) / M.ticket_filename(tid)
    if not p.exists():
        _die(f"no existe {tid}")
    return p


def cmd_take(args) -> None:
    root = _require_root()
    cfg = config.load(root)
    path = _ticket_path(root, args.id)
    t = M.parse_ticket_file(path)
    author = args.as_ or (t.dest if t else "anatoly")
    if t and t.effective_state() == "IN-PROGRESS":
        sessions = [s for s in t.in_progress_sessions() if s != author]
        if sessions:
            print(f"aviso: {args.id} ya está IN-PROGRESS ({', '.join(sessions)}); continúo igual (uso personal).",
                  file=sys.stderr)

    entry = M.render_entry(state="IN-PROGRESS", author=author,
                           body=args.note or f"Tomado por {author}.")
    path.write_text(M.append_entry_to_text(path.read_text(encoding="utf-8"), entry), encoding="utf-8")
    W.append_event(root, state="IN-PROGRESS", module=(t.dest if t else ""), tid=args.id, title=(t.title if t else ""))
    _commit(root, cfg, f"anatoly: {args.id} IN-PROGRESS", [path, config.queue_log(root)], author=author)
    print(f"{args.id} → IN-PROGRESS")


def cmd_done(args) -> None:
    root = _require_root()
    cfg = config.load(root)
    path = _ticket_path(root, args.id)
    t = M.parse_ticket_file(path)
    author = args.as_ or (t.dest if t else "anatoly")
    body_lines = []
    if args.entregable:
        body_lines.append(f"- **Entregable**: {args.entregable}")
    if args.note:
        body_lines.append(args.note)
    entry = M.render_entry(state="DONE", author=author, sha=args.sha, body="\n".join(body_lines))
    path.write_text(M.append_entry_to_text(path.read_text(encoding="utf-8"), entry), encoding="utf-8")
    W.append_event(root, state="DONE", module=(t.dest if t else ""), tid=args.id, title=(t.title if t else ""))
    _commit(root, cfg, f"anatoly: {args.id} DONE (sha {args.sha})", [path, config.queue_log(root)], author=author)
    print(f"{args.id} → DONE (sha {args.sha})")


def cmd_reject(args) -> None:
    root = _require_root()
    cfg = config.load(root)
    path = _ticket_path(root, args.id)
    t = M.parse_ticket_file(path)
    author = args.as_ or (t.dest if t else "anatoly")
    entry = M.render_entry(state="REJECTED", author=author, body=args.reason)
    path.write_text(M.append_entry_to_text(path.read_text(encoding="utf-8"), entry), encoding="utf-8")
    W.append_event(root, state="REJECTED", module=(t.dest if t else ""), tid=args.id, title=(t.title if t else ""))
    _commit(root, cfg, f"anatoly: {args.id} REJECTED", [path, config.queue_log(root)], author=author)
    print(f"{args.id} → REJECTED")


def cmd_show(args) -> None:
    root = _require_root()
    print(_ticket_path(root, args.id).read_text(encoding="utf-8"))


def cmd_status(args) -> None:
    root = _require_root()
    reg = Registry.load(config.anatoly_dir(root))
    res = compute(M.parse_all(config.tickets_dir(root)))
    print("══ Estado del proyecto ══")
    counts: dict[str, dict[str, int]] = {}
    for t in res.workable():
        counts.setdefault(t.dest, {}).setdefault("tomables", 0)
        counts[t.dest]["tomables"] += 1
    for t in res.in_progress:
        counts.setdefault(t.dest, {}).setdefault("en_progreso", 0)
        counts[t.dest]["en_progreso"] += 1
    for t in res.dep_blocked:
        counts.setdefault(t.dest, {}).setdefault("bloqueados", 0)
        counts[t.dest]["bloqueados"] += 1
    known = set(reg.slugs()) | set(counts)
    if not known:
        print("  (sin módulos ni tickets)")
    for mod in sorted(known):
        c = counts.get(mod, {})
        print(f"  {mod:<14} " + (", ".join(f"{v} {k}" for k, v in c.items()) if c else "sin trabajo"))
    if res.cycles:
        print("\n⚠ DEADLOCK:")
        for cyc in res.cycles:
            print("   " + " → ".join(cyc))
    if res.stale:
        print(f"\nStale ({len(res.stale)}):")
        for s in res.stale:
            print(f"   {s['id']}  {s['reason']}")


# ---------------------------------------------------------------------------
# argparse
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="anatoly", description="Sistema de tickets personal, por proyecto.")
    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("init", help="instalar Anatoly en el proyecto actual")
    pi.add_argument("--project", default=None, help="ruta del proyecto (default: cwd)")
    pi.add_argument("--name", default=None, help="nombre del proyecto (default: nombre de la carpeta)")
    pi.add_argument("--module", action="append", default=None,
                    help="módulo 'slug[:PREFIX[:responsabilidad]]' (repetible). Default: backend, frontend")
    pi.add_argument("--no-modules", action="store_true", help="no crear módulos (arrancar vacío)")
    pi.add_argument("--interactive", action="store_true", help="preguntar los módulos por stdin")
    pi.set_defaults(func=cmd_init)

    pm = sub.add_parser("module", help="gestionar módulos")
    msub = pm.add_subparsers(dest="module_cmd", required=True)
    pma = msub.add_parser("add", help="agregar un módulo (scaffolda prompt + comando)")
    pma.add_argument("slug")
    pma.add_argument("--prefix", default=None)
    pma.add_argument("--responsibility", default="")
    pma.add_argument("--kind", default=None, choices=["backend", "frontend", "other"])
    pma.add_argument("--path", default=None, help="ruta/glob donde vive ese código HOY (opcional)")
    pma.set_defaults(func=cmd_module_add)
    pml = msub.add_parser("list", help="listar módulos")
    pml.set_defaults(func=cmd_module_list)

    pa = sub.add_parser("ask", help="planner: lenguaje natural → tickets")
    pa.add_argument("text")
    pa.add_argument("--from", dest="origin", default=None)
    pa.add_argument("--auto", action="store_true", help="no pedir confirmación")
    pa.set_defaults(func=cmd_ask)

    pn = sub.add_parser("new", help="crear un ticket a mano")
    pn.add_argument("--to", required=True)
    pn.add_argument("--title", required=True)
    pn.add_argument("--from", dest="origin", default=None)
    pn.add_argument("--urgency", default="NORMAL", choices=["BLOCKING", "NORMAL"])
    pn.add_argument("--depends", default=None)
    pn.add_argument("--caduca", default=None)
    pn.add_argument("--motivacion", default=None)
    pn.add_argument("--cambio", default=None)
    pn.add_argument("--criterio", default=None)
    pn.add_argument("--verificacion", default=None)
    pn.set_defaults(func=cmd_new)

    pq = sub.add_parser("queue", help="cola priorizada global")
    pq.set_defaults(func=cmd_queue)

    pib = sub.add_parser("inbox", help="cola filtrada a un módulo")
    pib.add_argument("--module", required=True)
    pib.set_defaults(func=cmd_inbox)

    pw = sub.add_parser("watch", help="monitor: bloquea hasta que haya trabajo del módulo")
    pw.add_argument("--module", required=True)
    pw.add_argument("--once", action="store_true", help="evaluar una vez y salir")
    pw.add_argument("--timeout", type=int, default=None, help="segundos máximos de espera")
    pw.add_argument("--poll", type=int, default=None, help="intervalo de poll (s)")
    pw.set_defaults(func=cmd_watch)

    pt = sub.add_parser("take", help="marcar IN-PROGRESS")
    pt.add_argument("id")
    pt.add_argument("--as", dest="as_", default=None, help="sesión/módulo que toma (default: destino)")
    pt.add_argument("--note", default=None)
    pt.set_defaults(func=cmd_take)

    pd = sub.add_parser("done", help="cerrar un ticket")
    pd.add_argument("id")
    pd.add_argument("--sha", required=True)
    pd.add_argument("--entregable", default=None)
    pd.add_argument("--as", dest="as_", default=None)
    pd.add_argument("--note", default=None)
    pd.set_defaults(func=cmd_done)

    pr = sub.add_parser("reject", help="rechazar un ticket")
    pr.add_argument("id")
    pr.add_argument("--reason", required=True)
    pr.add_argument("--as", dest="as_", default=None)
    pr.set_defaults(func=cmd_reject)

    psh = sub.add_parser("show", help="mostrar un ticket completo")
    psh.add_argument("id")
    psh.set_defaults(func=cmd_show)

    pst = sub.add_parser("status", help="panorama del proyecto")
    pst.set_defaults(func=cmd_status)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except (GitError, SystemExit) as ex:
        if isinstance(ex, SystemExit):
            return ex.code if isinstance(ex.code, int) else 1
        _die(str(ex))
    except Exception as ex:  # noqa: BLE001
        _die(f"{type(ex).__name__}: {ex}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
