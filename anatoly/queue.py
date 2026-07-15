"""Cola priorizada — clasificación de tickets (estado efectivo, dependencias, triage).

Toma los tickets (ya parseados) y produce las secciones: BLOCKING, NORMAL, bloqueados
por dependencia, en progreso (con detección de huérfano), stale, banners de triage y
cerrados recientes, más los ciclos de dependencia (DEADLOCK).

Se elimina la detección de "choques" entre personas (uso personal, un solo operador). El
huérfano (IN-PROGRESS sin movimiento) se conserva: sirve para notar que una sesión
resolutora murió sin cerrar.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .cycles import find_cycles
from .model import Ticket, parse_all

RECENT_CLOSED_CAP = 10
STALE_DAYS = 14
WIP_OPEN_LIMIT = 10
ORPHAN_HOURS = 48


def _parse_date(s: str) -> datetime | None:
    try:
        return datetime.strptime(s, "%Y-%m-%d")
    except (ValueError, TypeError):
        return None


@dataclass
class QueueResult:
    banners: list[str] = field(default_factory=list)
    cycles: list[list[str]] = field(default_factory=list)
    blocking: list[Ticket] = field(default_factory=list)
    normal: list[Ticket] = field(default_factory=list)
    dep_blocked: list[Ticket] = field(default_factory=list)
    in_progress: list[Ticket] = field(default_factory=list)
    stale: list[dict] = field(default_factory=list)
    recent_closed: list[dict] = field(default_factory=list)
    orphans: set[str] = field(default_factory=set)
    pending_deps: dict[str, list[str]] = field(default_factory=dict)

    def workable(self) -> list[Ticket]:
        """Tickets tomables ahora, en orden de prioridad: BLOCKING antes que NORMAL."""
        return self.blocking + self.normal


def compute(
    tickets: dict[str, Ticket],
    *,
    archived_ids: set[str] | None = None,
    now: datetime | None = None,
) -> QueueResult:
    archived_ids = archived_ids or set()
    now = now or datetime.now()
    res = QueueResult()

    active = [t for t in tickets.values() if t.is_active()]
    closed = [t for t in tickets.values() if t.is_closed()]
    closed_ids = {t.id for t in closed}
    resolved_ids = closed_ids | archived_ids
    active_id_set = {t.id for t in active}

    # Dependencias pendientes por ticket.
    pending_map: dict[str, list[str]] = {}
    for t in active:
        pending = [d for d in t.deps() if d not in resolved_ids]
        pending_map[t.id] = pending
        res.pending_deps[t.id] = [
            d if (d in tickets or d in archived_ids) else f"{d} (no existe)"
            for d in pending
        ]

    # Grafo dirigido entre activos → ciclos (DEADLOCK).
    graph = {
        t.id: {d for d in pending_map[t.id] if d in active_id_set}
        for t in active
    }
    res.cycles = find_cycles(graph)

    # Clasificación en secciones.
    for t in active:
        st = t.effective_state()
        if st == "IN-PROGRESS":
            ld = _parse_date(t.last_entry_date())
            if ld is not None and (now - ld) > timedelta(hours=ORPHAN_HOURS):
                res.orphans.add(t.id)
            res.in_progress.append(t)
        elif pending_map[t.id]:
            res.dep_blocked.append(t)
        elif t.urgency() == "BLOCKING":
            res.blocking.append(t)
        else:
            res.normal.append(t)

    for section in (res.blocking, res.normal, res.dep_blocked, res.in_progress):
        section.sort(key=lambda x: (x.abierto or "9999", x.id))

    # Stale: sin movimiento > STALE_DAYS, o Caduca vencida.
    for t in active:
        reasons = []
        ld = _parse_date(t.last_entry_date())
        if ld is not None and (now - ld).days > STALE_DAYS:
            reasons.append(f"sin movimiento desde {t.last_entry_date()}")
        cad = _parse_date(t.caduca())
        if cad is not None and cad.date() < now.date():
            reasons.append(f"[CADUCADO] venció {t.caduca()}")
        if reasons:
            res.stale.append({
                "id": t.id, "dest": t.dest, "src": t.abierto_by or t.prefix.lower(),
                "last_date": t.last_entry_date(), "reason": " · ".join(reasons),
            })
    res.stale.sort(key=lambda x: x["last_date"])

    # Banners de triage: WIP soft de OPEN por módulo destino.
    open_by_dest: dict[str, int] = {}
    for t in active:
        if t.effective_state() == "OPEN":
            open_by_dest[t.dest] = open_by_dest.get(t.dest, 0) + 1
    for dest in sorted(open_by_dest):
        n = open_by_dest[dest]
        if n > WIP_OPEN_LIMIT:
            res.banners.append(f"módulo '{dest}' requiere triage ({n} OPEN) — triagear antes de tomar trabajo nuevo")

    # Cerrados recientes (por fecha de cierre desc, cap).
    infos = [t.closing() for t in closed]
    infos.sort(key=lambda c: (c["fecha"] or "", c["id"]), reverse=True)
    res.recent_closed = infos[:RECENT_CLOSED_CAP]

    return res


def compute_from_dir(tickets_dir: Path, *, now: datetime | None = None) -> QueueResult:
    return compute(parse_all(tickets_dir), now=now)


def filter_by_module(res: QueueResult, module: str) -> QueueResult:
    """Vista de la cola limitada a los tickets dirigidos a `module`. Las señales globales
    (ciclos, dependencias pendientes) se conservan."""
    def keep(ts: list[Ticket]) -> list[Ticket]:
        return [t for t in ts if t.dest == module]

    return QueueResult(
        banners=[b for b in res.banners if f"'{module}'" in b],
        cycles=res.cycles,
        blocking=keep(res.blocking),
        normal=keep(res.normal),
        dep_blocked=keep(res.dep_blocked),
        in_progress=keep(res.in_progress),
        stale=[s for s in res.stale if s["dest"] == module],
        recent_closed=[c for c in res.recent_closed if c["dest_module"] == module],
        orphans=res.orphans,
        pending_deps=res.pending_deps,
    )


# ---------------------------------------------------------------------------
# Render de texto para el CLI
# ---------------------------------------------------------------------------
def _flow(t: Ticket) -> str:
    return f"{t.abierto_by or t.prefix.lower()} → {t.dest}"


def render_text(res: QueueResult, *, module: str | None = None, title: str = "Cola") -> str:
    lines: list[str] = []
    scope = f" · módulo {module}" if module else " · global"
    total = len(res.blocking) + len(res.normal) + len(res.dep_blocked) + len(res.in_progress)
    lines.append(f"══ {title}{scope} · {total} activos ══")

    for b in res.banners:
        lines.append(f"  ⚠ {b}")
    if res.cycles:
        lines.append("")
        lines.append("⚠ DEADLOCK — ciclos de dependencia (romper uno):")
        for cyc in res.cycles:
            lines.append("   " + " → ".join(cyc))

    def section(name: str, items: list[Ticket], dep=False):
        lines.append("")
        lines.append(f"{name} ({len(items)})")
        if not items:
            lines.append("   —")
            return
        for t in items:
            extra = ""
            if dep:
                extra = "  ⟵ espera: " + ", ".join(res.pending_deps.get(t.id, []))
            elif t.id in res.orphans:
                extra = "  (¿huérfano? sesión sin cerrar)"
            lines.append(f"   {t.id}  [{_flow(t)}]  {t.title}{extra}")

    section("BLOCKING — atender ya", res.blocking)
    section("NORMAL — pendiente", res.normal)
    section("Bloqueados por dependencia", res.dep_blocked, dep=True)
    section("En progreso", res.in_progress)

    if res.stale:
        lines.append("")
        lines.append(f"Stale — requieren triage ({len(res.stale)})")
        for s in res.stale:
            lines.append(f"   {s['id']}  [{s['src']} → {s['dest']}]  {s['reason']}")

    lines.append("")
    lines.append(f"Cerrados recientes ({len(res.recent_closed)})")
    for c in res.recent_closed:
        sha = f" sha {c['sha']}" if c["sha"] else ""
        lines.append(f"   {c['id']}  {c['estado_final']}  {c['fecha']}{sha}")

    return "\n".join(lines)
