"""Registro de módulos — lee `anatoly/modules.toml` del proyecto.

Cada módulo declara su prefijo de ID, una línea de responsabilidad (que el planner usa
para enrutar), su tipo (`backend`/`frontend`/otro) y opcionalmente un `path`/glob a
dónde vive ese código HOY (Anatoly no mueve código: el módulo es una etiqueta lógica de
ruteo + una sesión resolutora, no una reestructuración física).

Formato:

    [modules.backend]
    prefix = "BACK"
    responsibility = "API, dominio, persistencia, validaciones."
    kind = "backend"
    path = "backend/"
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

SLUG_RE = re.compile(r"^[a-z][a-z0-9-]*$")


@dataclass(frozen=True)
class Module:
    slug: str
    prefix: str
    responsibility: str = ""
    kind: str = "other"
    path: str = ""


class Registry:
    def __init__(self, modules: list[Module]):
        self.modules = modules
        self._by_slug = {m.slug: m for m in modules}
        self._by_prefix = {m.prefix.upper(): m for m in modules}

    @classmethod
    def load(cls, anatoly_dir: Path) -> "Registry":
        f = anatoly_dir / "modules.toml"
        if not f.exists():
            return cls([])
        data = tomllib.loads(f.read_text(encoding="utf-8"))
        mods = []
        for slug, spec in (data.get("modules") or {}).items():
            mods.append(
                Module(
                    slug=slug,
                    prefix=str(spec.get("prefix", slug[:4]).upper()),
                    responsibility=str(spec.get("responsibility", "")),
                    kind=str(spec.get("kind", "other")),
                    path=str(spec.get("path", "")),
                )
            )
        return cls(sorted(mods, key=lambda m: m.slug))

    def by_slug(self, slug: str) -> Module | None:
        return self._by_slug.get(slug)

    def by_prefix(self, prefix: str) -> Module | None:
        return self._by_prefix.get((prefix or "").upper())

    def module_for_prefix(self, prefix: str) -> str:
        m = self.by_prefix(prefix)
        return m.slug if m else (prefix or "").lower()

    def prefix_for_module(self, slug: str) -> str | None:
        m = self.by_slug(slug)
        return m.prefix if m else None

    def slugs(self) -> list[str]:
        return [m.slug for m in self.modules]

    def as_prompt_lines(self) -> str:
        """Descripción de los módulos para el prompt del planner."""
        if not self.modules:
            return "(no hay módulos registrados)"
        return "\n".join(
            f"- {m.slug} (prefijo {m.prefix}): {m.responsibility or 'sin descripción'}"
            for m in self.modules
        )


def default_prefix(slug: str) -> str:
    """Prefijo por defecto derivado del slug (ej. backend→BACK, frontend→FRONT)."""
    known = {"backend": "BACK", "frontend": "FRONT", "infra": "INFRA", "db": "DB",
             "api": "API", "web": "WEB", "mobile": "MOB", "shared": "SHR"}
    if slug in known:
        return known[slug]
    clean = re.sub(r"[^a-z0-9]", "", slug.lower())
    return (clean[:5] or "MOD").upper()


def render_module_block(m: Module) -> str:
    lines = [f"\n[modules.{m.slug}]", f'prefix = "{m.prefix}"']
    lines.append(f'responsibility = "{m.responsibility}"')
    lines.append(f'kind = "{m.kind}"')
    if m.path:
        lines.append(f'path = "{m.path}"')
    return "\n".join(lines) + "\n"
