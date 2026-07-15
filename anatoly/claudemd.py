"""Bloque gestionado en el `CLAUDE.md` del proyecto.

Para que toda sesión de Claude que abra el proyecto sepa que usa Anatoly, qué módulos
hay y cómo operar (crear tickets vs sesiones resolutoras). Se hace *upsert* entre
marcadores para NO pisar el resto del `CLAUDE.md` del usuario (upsert por marcadores,
un solo bloque de proyecto).
"""

from __future__ import annotations

from pathlib import Path

from .config import anatoly_dir
from .registry import Registry

START = "<!-- anatoly:start -->"
END = "<!-- anatoly:end -->"


def upsert_block(text: str, start: str, end: str, block: str) -> str:
    """Inserta o reemplaza el contenido entre `start` y `end`. Si no existen, los agrega
    al final sin tocar lo demás."""
    wrapped = f"{start}\n{block.strip()}\n{end}"
    if start in text and end in text:
        pre = text[: text.index(start)]
        post = text[text.index(end) + len(end):]
        return pre.rstrip("\n") + "\n\n" + wrapped + "\n" + post.lstrip("\n")
    base = text.rstrip("\n")
    sep = "\n\n" if base else ""
    return base + sep + wrapped + "\n"


def build_block(project: str, reg: Registry) -> str:
    lines = ["## Sistema de tickets (Anatoly)", ""]
    lines.append(
        f"Este proyecto{f' ({project})' if project else ''} usa **Anatoly** para sus tickets: "
        "viven en `anatoly/tickets/` (un archivo por ticket, bitácora append-only) y la cola "
        "vive en `anatoly/queue.log`. El CLI `anatoly` es la plomería; háblale en lenguaje natural."
    )
    lines.append("")
    if reg.modules:
        lines.append("**Módulos** (destinos de ticket / sesiones resolutoras):")
        lines.append("")
        lines.append("| Módulo | Prefijo | Tipo | Responsabilidad |")
        lines.append("|---|---|---|---|")
        for m in reg.modules:
            lines.append(f"| `{m.slug}` | {m.prefix} | {m.kind} | {m.responsibility or '—'} |")
    else:
        lines.append("_(Aún no hay módulos. Agrégalos conversando: \"agrega un módulo backend\".)_")
    lines.append("")
    lines.append("**Cómo operar:**")
    lines.append(
        "- Para **pedir** algo a un módulo, crea un ticket (no lo resuelvas en la sesión que "
        "planifica): describe la petición y Anatoly la encola con `anatoly ask` / `anatoly new`."
    )
    lines.append(
        "- Las **sesiones resolutoras** (una por módulo) corren su comando `/anatoly-<módulo>`: "
        "un monitor vigila `anatoly/queue.log` y, al aparecer trabajo de su módulo, lo resuelven "
        "en el código y cierran con `anatoly done <id> --sha <sha> --entregable \"...\"`."
    )
    lines.append(
        "- Estado: `anatoly queue` (global), `anatoly inbox --module <m>` (por módulo), "
        "`anatoly status` (panorama). Nunca edites entradas de bitácora anteriores; todo cambio "
        "de estado es una entrada nueva."
    )
    return "\n".join(lines)


def write_project_block(root: Path, project: str, reg: Registry) -> Path:
    block = build_block(project, reg)
    target = Path(root) / "CLAUDE.md"
    existing = target.read_text(encoding="utf-8") if target.exists() else ""
    target.write_text(upsert_block(existing, START, END, block), encoding="utf-8")
    return target


def refresh(root: Path, project: str = "") -> Path:
    """Reescribe el bloque a partir del registro actual (tras agregar/editar módulos)."""
    reg = Registry.load(anatoly_dir(root))
    proj = project
    return write_project_block(root, proj, reg)
