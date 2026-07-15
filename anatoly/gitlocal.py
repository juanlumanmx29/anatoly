"""Capa git **local-only** — auto-commit por pathspec, sin remoto.

Anatoly es de un solo usuario y una sola máquina: no hay clone/pull/push/`merge=union`
ni maquinaria de reintentos entre máquinas. Solo se commitea el estado de tickets en el
git del propio proyecto, **acotado a las rutas que Anatoly toca** (pathspec explícito),
para no arrastrar los cambios de código sin commitear del usuario.

Si el proyecto no es un repo git y `git_autocommit` está activo, `ensure_repo()` lo
inicializa. Todo error de git es no fatal para el estado en disco: el ticket ya quedó
escrito; el commit es una comodidad (historial/undo), no la fuente de verdad.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


class GitError(RuntimeError):
    pass


def _warn(msg: str) -> None:
    print(f"aviso: {msg}", file=sys.stderr)


class GitRepo:
    def __init__(self, path: Path, *, author: str = "anatoly"):
        self.path = Path(path)
        self.author = author or "anatoly"

    # --- primitivas --------------------------------------------------------
    def _run(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        cp = subprocess.run(
            ["git", *args],
            cwd=str(self.path),
            text=True,
            capture_output=True,
            check=False,
        )
        if check and cp.returncode != 0:
            raise GitError(f"git {' '.join(args)} falló:\n{cp.stderr or cp.stdout}")
        return cp

    def is_repo(self) -> bool:
        cp = self._run("rev-parse", "--is-inside-work-tree", check=False)
        return cp.returncode == 0 and (cp.stdout or "").strip() == "true"

    def init(self, *, branch: str = "main") -> None:
        self.path.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "-b", branch], cwd=str(self.path),
                       check=True, capture_output=True, text=True)

    def ensure_repo(self, *, branch: str = "main") -> None:
        if not self.is_repo():
            self.init(branch=branch)

    def _ident(self) -> list[str]:
        email = f"{self.author}@anatoly.local"
        return ["-c", f"user.name={self.author}", "-c", f"user.email={email}"]

    def _rel(self, paths: list[Path]) -> list[str]:
        out = []
        for p in paths:
            p = Path(p)
            try:
                out.append(str(p.resolve().relative_to(self.path.resolve())))
            except ValueError:
                out.append(str(p))
        return out

    def commit_paths(self, message: str, paths: list[Path]) -> bool:
        """Stagea y commitea SOLO `paths` (pathspec). Devuelve True si hubo commit,
        False si no había nada que commitear. No fatal ante fallos de git."""
        if not paths:
            return False
        spaths = self._rel(paths)
        try:
            if not self.is_repo():
                _warn("no es un repo git; me salto el commit (el ticket ya está en disco).")
                return False
            self._run("add", "--", *spaths)
            # ¿Hay algo staged en esas rutas? Si no, evitar el fallo de "nothing to commit".
            diff = self._run("diff", "--cached", "--quiet", "--", *spaths, check=False)
            if diff.returncode == 0:
                return False
            self._run(*self._ident(), "commit", "-m", message, "--", *spaths)
            return True
        except GitError as ex:
            _warn(f"no se pudo commitear ({message}): {ex}")
            return False

    def autocommit(self, message: str, paths: list[Path], *, mutate=None) -> bool:
        """Aplica `mutate()` (si se da) y commitea `paths`. Un solo punto para todas las
        mutaciones de estado (crear/append/registrar módulo)."""
        if mutate is not None:
            mutate()
        return self.commit_paths(message, paths)
