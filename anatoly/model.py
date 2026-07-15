"""Modelo de ticket: formato de archivo, parseo, estado efectivo, IDs.

Cada ticket es UN archivo `anatoly/tickets/TICKET-<PREFIJO>-NN.md`, con una
cabecera-spec (escrita una vez) y una **bitácora append-only**. El estado vigente se
deriva de la última entrada de la bitácora — nunca se edita una entrada. Semántica
consolidada de un motor de tickets previo (append-only, IDs con prefijo, dependencias,
urgencias).

En Anatoly el "autor" de una entrada es la **sesión/módulo** que actúa (ej. `plan`,
`backend`), no una persona: es uso personal. Se usa solo para trazar y para dedup blando
entre sesiones paralelas del mismo módulo (no hay "choques" entre personas).

Formato:

    # TICKET-BACK-3 — Endpoint que valida el RUT

    - **Para**: backend
    - **Abierto**: 2026-07-15 por plan
    - **Urgencia**: NORMAL
    - **Depende-de**: TICKET-FRONT-1
    - **Caduca**: 2026-08-01

    **Motivación**: ...
    **Cambio solicitado**: ...
    **Criterio de aceptación**: ...
    **Verificación independiente**: ...

    ## Bitácora

    ### OPEN — 2026-07-15 — plan — a1b2c3d4
    Ticket creado.
"""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

STATE_KEYWORDS = (
    "DONE", "REJECTED", "IN-PROGRESS", "OPEN", "DRAFT",
    "REOPENED", "UPDATE", "UNBLOCKED", "NOTE",
)
REOPEN_STATES = ("REOPENED", "UPDATE", "UNBLOCKED")
INFO_STATES = ("NOTE",)
CLOSED_STATES = ("DONE", "REJECTED")

TICKET_ID_RE = re.compile(r"TICKET-[A-Z]+-\d+")
TITLE_RE = re.compile(r"^#\s+(TICKET-[A-Z]+-\d+)\s*[—–-]?\s*(.*)$", re.MULTILINE)
PARA_RE = re.compile(r"^- \*\*Para\*\*:\s*(.+)$", re.MULTILINE)
ABIERTO_RE = re.compile(r"^- \*\*Abierto\*\*:\s*(\d{4}-\d{2}-\d{2})(?:\s+por\s+(.+))?$", re.MULTILINE)
URGENCIA_RE = re.compile(r"^- \*\*Urgencia\*\*:\s*([A-Za-z][A-Za-z-]*)", re.MULTILINE)
DEPENDE_RE = re.compile(r"^- \*\*Depende-de\*\*:\s*(.+)$", re.MULTILINE)
CADUCA_RE = re.compile(r"^- \*\*Caduca\*\*:\s*(\d{4}-\d{2}-\d{2})", re.MULTILINE)
ENTREGABLE_RE = re.compile(r"^- \*\*Entregable\*\*:\s*(.+)$", re.MULTILINE)
ENTRY_HEADER_RE = re.compile(r"^###\s+(.+)$", re.MULTILINE)
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
SHA_RE = re.compile(r"sha\s+([a-f0-9]{6,40})", re.IGNORECASE)
UUID8_RE = re.compile(r"\b([0-9a-f]{8})\b")
BITACORA_MARK = "## Bitácora"


def normalize_urgency(raw: str) -> str:
    up = (raw or "").upper().strip()
    if up in ("BLOCKED", "BLOCKING"):
        return "BLOCKING"
    return "NORMAL"


def _match_state(text: str) -> str | None:
    tu = (text or "").strip().upper()
    for state in STATE_KEYWORDS:
        if re.match(rf"^{state}\b", tu):
            return state
    return None


def new_uuid8() -> str:
    return secrets.token_hex(4)


def today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


@dataclass
class Entry:
    state: str
    date: str
    author: str
    sha: str
    uuid: str
    header: str
    body: str

    def deps(self) -> list[str]:
        m = DEPENDE_RE.search(self.body)
        return TICKET_ID_RE.findall(m.group(1)) if m else []

    def urgency_raw(self) -> str:
        m = URGENCIA_RE.search(self.body)
        return m.group(1).upper() if m else ""

    def caduca(self) -> str:
        m = CADUCA_RE.search(self.body)
        return m.group(1) if m else ""

    def entregable(self) -> str:
        m = ENTREGABLE_RE.search(self.body)
        return m.group(1).strip() if m else ""


@dataclass
class Ticket:
    id: str
    prefix: str
    title: str
    dest: str
    abierto: str
    abierto_by: str
    spec_urgency: str
    spec_deps: list[str]
    spec_caduca: str
    prose: str
    entries: list[Entry] = field(default_factory=list)
    path: Path | None = None

    # --- estado derivado (mismas reglas que queue-render.py) ---------------
    def effective_state(self) -> str:
        if not self.entries:
            return "DRAFT"
        last_non_info = next(
            (e.state for e in reversed(self.entries) if e.state not in INFO_STATES),
            self.entries[-1].state,
        )
        if last_non_info in REOPEN_STATES:
            return "OPEN"
        return last_non_info

    def is_active(self) -> bool:
        return self.effective_state() in ("OPEN", "IN-PROGRESS")

    def is_closed(self) -> bool:
        return self.effective_state() in CLOSED_STATES

    def urgency(self) -> str:
        for e in reversed(self.entries):
            if e.urgency_raw():
                return normalize_urgency(e.urgency_raw())
        return normalize_urgency(self.spec_urgency)

    def deps(self) -> list[str]:
        out: list[str] = []
        for d in self.spec_deps:
            if d != self.id and d not in out:
                out.append(d)
        for e in self.entries:
            for d in e.deps():
                if d != self.id and d not in out:
                    out.append(d)
        return out

    def caduca(self) -> str:
        for e in reversed(self.entries):
            if e.caduca():
                return e.caduca()
        return self.spec_caduca

    def last_entry_date(self) -> str:
        for e in reversed(self.entries):
            if e.date:
                return e.date
        return self.abierto

    def in_progress_sessions(self) -> list[str]:
        """Sesiones (autores) de los IN-PROGRESS del tramo activo actual (tras el último
        OPEN/reapertura/creación, sin DONE posterior). Con un solo usuario no hay choques
        entre personas; >1 sesión distinta solo se usa como aviso blando de duplicación."""
        sessions: list[str] = []
        for e in self.entries:
            if e.state in CLOSED_STATES:
                sessions = []
            elif e.state in ("OPEN",) or e.state in REOPEN_STATES:
                sessions = []
            elif e.state == "IN-PROGRESS" and e.author:
                if e.author not in sessions:
                    sessions.append(e.author)
        return sessions

    def closing(self) -> dict:
        last = self.entries[-1] if self.entries else None
        sha = last.sha if last else ""
        fecha = (last.date if last and last.date else self.abierto)
        return {
            "id": self.id,
            "src_module": self.abierto_by or self.prefix.lower(),
            "dest_module": self.dest,
            "estado_final": self.effective_state(),
            "fecha": fecha,
            "sha": sha,
            "title": self.title,
        }

    def src_module(self, registry=None) -> str:
        if registry is not None:
            return registry.module_for_prefix(self.prefix)
        return self.abierto_by or self.prefix.lower()


# ---------------------------------------------------------------------------
# Parseo
# ---------------------------------------------------------------------------
def parse_entry(header: str, body: str) -> Entry:
    state = _match_state(header) or "NOTE"
    dm = DATE_RE.search(header)
    date = dm.group(1) if dm else ""
    sm = SHA_RE.search(header)
    sha = sm.group(1)[:7] if sm else ""
    um = UUID8_RE.search(header)
    uuid = um.group(1) if um else ""
    # Autor/sesión: primer segmento tras el estado que no sea fecha/sha/uuid.
    author = ""
    segs = [s.strip() for s in re.split(r"[—–]|(?<!\w)-(?!\w)", header)]
    for seg in segs[1:]:
        if not seg:
            continue
        if DATE_RE.fullmatch(seg) or seg == uuid or seg.lower().startswith("sha "):
            continue
        author = seg
        break
    return Entry(state=state, date=date, author=author, sha=sha, uuid=uuid, header=header.strip(), body=body)


def parse_ticket_text(text: str, path: Path | None = None) -> Ticket | None:
    tm = TITLE_RE.search(text)
    id_search = TICKET_ID_RE.search(text)
    if not id_search:
        return None
    tid = (tm.group(1) if tm else id_search.group(0))
    title = (tm.group(2).strip() if tm else "")
    prefix = tid.split("-")[1]

    # Separar spec (antes de la bitácora) de la bitácora.
    idx = text.find(BITACORA_MARK)
    spec_region = text[:idx] if idx != -1 else text
    bit_region = text[idx:] if idx != -1 else ""

    dest = ""
    pm = PARA_RE.search(spec_region)
    if pm:
        dest = pm.group(1).strip()
    abierto, abierto_by = "", ""
    am = ABIERTO_RE.search(spec_region)
    if am:
        abierto = am.group(1)
        abierto_by = (am.group(2) or "").strip()
    spec_urgency = ""
    um = URGENCIA_RE.search(spec_region)
    if um:
        spec_urgency = um.group(1).upper()
    spec_deps: list[str] = []
    dm = DEPENDE_RE.search(spec_region)
    if dm:
        spec_deps = TICKET_ID_RE.findall(dm.group(1))
    spec_caduca = ""
    cm = CADUCA_RE.search(spec_region)
    if cm:
        spec_caduca = cm.group(1)

    # Prosa: lo que queda del spec.
    prose = spec_region

    # Entradas de la bitácora.
    entries: list[Entry] = []
    if bit_region:
        matches = list(ENTRY_HEADER_RE.finditer(bit_region))
        for i, m in enumerate(matches):
            header = m.group(1)
            body_start = m.end()
            body_end = matches[i + 1].start() if i + 1 < len(matches) else len(bit_region)
            body = bit_region[body_start:body_end]
            entries.append(parse_entry(header, body))

    return Ticket(
        id=tid, prefix=prefix, title=title, dest=dest,
        abierto=abierto, abierto_by=abierto_by,
        spec_urgency=spec_urgency, spec_deps=spec_deps, spec_caduca=spec_caduca,
        prose=prose, entries=entries, path=path,
    )


def parse_ticket_file(path: Path) -> Ticket | None:
    return parse_ticket_text(path.read_text(encoding="utf-8"), path=path)


def parse_all(tickets_dir: Path) -> dict[str, Ticket]:
    out: dict[str, Ticket] = {}
    if not tickets_dir.exists():
        return out
    for f in sorted(tickets_dir.glob("TICKET-*.md")):
        t = parse_ticket_file(f)
        if t:
            out[t.id] = t
    return out


# ---------------------------------------------------------------------------
# Creación / IDs / append
# ---------------------------------------------------------------------------
def existing_numbers(tickets_dir: Path, prefix: str) -> list[int]:
    pat = re.compile(rf"^TICKET-{re.escape(prefix.upper())}-(\d+)\.md$")
    nums = []
    if tickets_dir.exists():
        for f in tickets_dir.glob(f"TICKET-{prefix.upper()}-*.md"):
            m = pat.match(f.name)
            if m:
                nums.append(int(m.group(1)))
    return sorted(nums)


def next_number(tickets_dir: Path, prefix: str) -> int:
    nums = existing_numbers(tickets_dir, prefix)
    return (nums[-1] + 1) if nums else 1


def ticket_filename(tid: str) -> str:
    return f"{tid}.md"


def render_new_ticket(
    *, tid: str, title: str, dest: str, origin_module: str,
    urgency: str = "NORMAL", depends_on: list[str] | None = None,
    caduca: str = "", motivacion: str = "", cambio: str = "",
    criterio: str = "", verificacion: str = "",
    date: str | None = None, uuid: str | None = None,
) -> str:
    date = date or today()
    uuid = uuid or new_uuid8()
    depends_on = depends_on or []
    lines = [f"# {tid} — {title}", ""]
    lines.append(f"- **Para**: {dest}")
    lines.append(f"- **Abierto**: {date} por {origin_module}")
    lines.append(f"- **Urgencia**: {normalize_urgency(urgency)}")
    if depends_on:
        lines.append(f"- **Depende-de**: {', '.join(depends_on)}")
    if caduca:
        lines.append(f"- **Caduca**: {caduca}")
    lines.append("")
    lines.append(f"**Motivación**: {motivacion or '—'}")
    lines.append("")
    lines.append(f"**Cambio solicitado**: {cambio or '—'}")
    lines.append("")
    lines.append(f"**Criterio de aceptación**: {criterio or '—'}")
    lines.append("")
    lines.append(f"**Verificación independiente**: {verificacion or '—'}")
    lines.append("")
    lines.append(BITACORA_MARK)
    lines.append("")
    lines.append(f"### OPEN — {date} — {origin_module} — {uuid}")
    lines.append("Ticket creado.")
    lines.append("")
    return "\n".join(lines)


def render_entry(
    *, state: str, author: str, body: str = "",
    sha: str = "", date: str | None = None, uuid: str | None = None,
) -> str:
    date = date or today()
    uuid = uuid or new_uuid8()
    header = f"### {state} — {date} — {author}"
    if sha:
        header += f" — sha {sha}"
    header += f" — {uuid}"
    out = ["", header]
    if body.strip():
        out.append(body.rstrip())
    out.append("")
    return "\n".join(out)


def append_entry_to_text(text: str, entry_md: str) -> str:
    base = text.rstrip("\n")
    return base + "\n" + entry_md.lstrip("\n")
