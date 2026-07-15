"""Configuración y rutas **por proyecto**.

Anatoly guarda toda su configuración dentro del proyecto: la carpeta `anatoly/` contiene
tickets, cola, prompts y `config.toml`. No hay config global por máquina, ni identidad de
máquina ni remoto.

`find_root()` sube desde el cwd buscando la carpeta `anatoly/` (la que tiene
`modules.toml`), de modo que los comandos funcionan desde cualquier subdirectorio del
proyecto. `ANATOLY_ROOT`, si está seteada, fuerza la raíz (útil en pruebas).
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

MARKER = "anatoly/modules.toml"


# ---------------------------------------------------------------------------
# Rutas
# ---------------------------------------------------------------------------
def anatoly_dir(root: Path) -> Path:
    return Path(root) / "anatoly"


def tickets_dir(root: Path) -> Path:
    return anatoly_dir(root) / "tickets"


def sessions_dir(root: Path) -> Path:
    return anatoly_dir(root) / "sessions"


def queue_log(root: Path) -> Path:
    return anatoly_dir(root) / "queue.log"


def modules_toml(root: Path) -> Path:
    return anatoly_dir(root) / "modules.toml"


def config_toml(root: Path) -> Path:
    return anatoly_dir(root) / "config.toml"


def commands_dir(root: Path) -> Path:
    return Path(root) / ".claude" / "commands"


def skill_dir(root: Path) -> Path:
    return Path(root) / ".claude" / "skills" / "anatoly"


def find_root(start: Path | None = None) -> Path | None:
    """Sube desde `start` (o el cwd) hasta encontrar un proyecto Anatoly. None si no hay."""
    env = os.environ.get("ANATOLY_ROOT")
    if env:
        root = Path(env)
        return root if (root / MARKER).exists() else None
    cur = Path(start or Path.cwd()).resolve()
    for d in [cur, *cur.parents]:
        if (d / MARKER).exists():
            return d
    return None


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
@dataclass
class Config:
    project: str = ""
    # Origen por defecto al crear tickets (la sesión planner).
    default_origin: str = "plan"
    # Comando base de Claude para `ask` (headless: `<cmd> -p ...`).
    claude_cmd: str = "claude"
    # Intervalo de poll del monitor (segundos) cuando no hay fswatch.
    poll_seconds: int = 3
    # Notificación macOS ante BLOCKING nuevo.
    notify: bool = False
    # Auto-commit del estado de tickets en el git del proyecto (pathspec).
    git_autocommit: bool = True


def load(root: Path) -> Config:
    p = config_toml(root)
    if not p.exists():
        return Config()
    data = tomllib.loads(p.read_text(encoding="utf-8"))
    known = {f.name: data[f.name] for f in fields(Config) if f.name in data}
    return Config(**known)


def _toml_value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def render(cfg: Config) -> str:
    lines = ["# Configuración de Anatoly (por proyecto). Editable a mano.", ""]
    for f in fields(Config):
        lines.append(f"{f.name} = {_toml_value(getattr(cfg, f.name))}")
    return "\n".join(lines) + "\n"


def save(root: Path, cfg: Config) -> None:
    p = config_toml(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(render(cfg), encoding="utf-8")
