"""El monitor — vigila la cola y dispara cuando hay trabajo para un módulo.

Modelo mental del usuario: los tickets se van appendeando a la cola (`anatoly/queue.log`)
y el monitor de cada sesión resolutora "nota cuando la queue tuvo un nuevo append" y
arranca a resolver los tickets que le corresponden.

Implementación: poll de bajo costo. Cada intervalo recomputa el conjunto **tomable** del
módulo (BLOCKING/NORMAL, ignorando bloqueados por dependencia) a partir de los tickets;
`queue.log` es el disparador barato (su mtime cambia con cada append). En cuanto hay
trabajo tomable, imprime esos tickets y retorna 0. `--once` evalúa una sola vez; `--timeout`
acota la espera (para no colgar en scripts). Sin `fswatch` requerido; si existe, se usa
para reaccionar más rápido.
"""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

from . import config
from . import model
from . import queue as Q


def workable_for(root: Path, module: str) -> list:
    res = Q.compute(model.parse_all(config.tickets_dir(root)))
    return Q.filter_by_module(res, module).workable()


def _sig(path: Path):
    try:
        st = path.stat()
        return (st.st_size, st.st_mtime)
    except FileNotFoundError:
        return None


def _emit(work: list, module: str, printer) -> None:
    printer(f"▶ trabajo para '{module}' ({len(work)} tomable(s)):")
    for t in work:
        urg = t.urgency()
        tag = "BLOCKING" if urg == "BLOCKING" else "normal"
        printer(f"   {t.id}  [{tag}]  {t.title}")


def _notify(work: list, module: str) -> None:
    blocking = [t for t in work if t.urgency() == "BLOCKING"]
    if not blocking or not shutil.which("osascript"):
        return
    msg = f"{len(blocking)} BLOCKING para {module}: {blocking[0].id}"
    try:
        subprocess.run(
            ["osascript", "-e", f'display notification "{msg}" with title "Anatoly"'],
            capture_output=True, check=False, timeout=5,
        )
    except Exception:
        pass


def watch(
    root: Path,
    module: str,
    *,
    poll_seconds: int = 3,
    timeout: int | None = None,
    once: bool = False,
    notify: bool = False,
    printer=print,
) -> int:
    """Bloquea hasta que haya trabajo tomable para `module`. Devuelve 0 si disparó,
    1 si no había trabajo (`once`) o se agotó el `timeout`."""
    work = workable_for(root, module)
    if work:
        _emit(work, module, printer)
        if notify:
            _notify(work, module)
        return 0
    if once:
        printer(f"(sin trabajo para '{module}')")
        return 1

    qlog = config.queue_log(root)
    use_fswatch = bool(shutil.which("fswatch"))
    waited = 0
    printer(f"… monitor de '{module}' esperando nuevos tickets (Ctrl+C para salir)")
    while timeout is None or waited < timeout:
        if use_fswatch:
            step = poll_seconds if timeout is None else min(poll_seconds, timeout - waited)
            try:
                subprocess.run(["fswatch", "-1", str(qlog)], capture_output=True,
                               timeout=max(1, step))
            except subprocess.TimeoutExpired:
                pass
            waited += step
        else:
            time.sleep(poll_seconds)
            waited += poll_seconds
        work = workable_for(root, module)
        if work:
            _emit(work, module, printer)
            if notify:
                _notify(work, module)
            return 0
    printer(f"(sin trabajo para '{module}' tras {timeout}s)")
    return 1


def append_event(root: Path, *, state: str, module: str, tid: str, title: str) -> None:
    """Appendea una línea a la cola (`queue.log`). Es el 'append' que el monitor detecta."""
    line = f"{model.today()} {state} {module} {tid} {title}".rstrip() + "\n"
    qlog = config.queue_log(root)
    qlog.parent.mkdir(parents=True, exist_ok=True)
    with qlog.open("a", encoding="utf-8") as f:
        f.write(line)
