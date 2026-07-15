"""Planner — convierte lenguaje natural en tickets enrutados.

`anatoly ask "<texto>"` arma un prompt de descomposición (la petición + los módulos del
proyecto + el formato de ticket) y lo pasa por Claude en modo headless (`claude -p`).
Claude devuelve una lista JSON de tickets con su módulo destino, urgencia, cuerpo y
dependencias. El CLI aloca los IDs y los crea.

Normalmente el planner real es la propia conversación en Claude Code (la skill `anatoly`),
que puede crear tickets con `anatoly new`. `ask` es el atajo headless para descomponer una
petición de una sola vez. `ANATOLY_FAKE_CLAUDE`, si está seteada, apunta a un ejecutable
que recibe el prompt por stdin y emite el JSON (para pruebas sin autenticación).

Las dependencias entre tickets del mismo lote se expresan por índice (0-based) dentro de
la lista; también se aceptan IDs existentes `TICKET-...`.
"""

from __future__ import annotations

import json
import os
import re
import subprocess

PROMPT_TEMPLATE = """\
Eres el planner de un sistema de tickets personal. Recibes una petición en lenguaje
natural y la descompones en tickets concretos y auto-contenidos, enrutados al módulo
correcto.

Módulos disponibles (enruta SOLO a estos slugs):
{modules}

Petición (origen: {origin}):
\"\"\"{text}\"\"\"

Devuelve ÚNICAMENTE un arreglo JSON (sin texto adicional, sin ``` fences), donde cada
elemento es un ticket con estos campos:
- "dest": slug del módulo destino (uno de los de arriba).
- "title": título corto (una línea).
- "urgency": "BLOCKING" o "NORMAL".
- "motivacion": por qué se pide, desde el origen.
- "cambio": el cambio concreto solicitado (pasos/código si aplica).
- "criterio": criterio de aceptación (cómo sabes que quedó listo).
- "verificacion": cómo verifica quien resuelve, sin acceso al origen.
- "depends_on": lista de dependencias; cada una es un entero (índice 0-based de otro
  ticket de ESTA lista del que depende) o un ID existente "TICKET-XXX-NN".

Reglas: si algo necesita datos/almacenamiento/API, va al módulo backend; si necesita UI,
al de frontend, y declara la dependencia de la UI hacia el backend. No inventes módulos.
"""


def build_prompt(text: str, modules_desc: str, origin: str) -> str:
    return PROMPT_TEMPLATE.format(modules=modules_desc, text=text, origin=origin)


def run_claude(claude_cmd: str, prompt: str, *, timeout: int = 180) -> str:
    """Ejecuta `<claude_cmd> -p <prompt>` y devuelve stdout. `ANATOLY_FAKE_CLAUDE`, si
    está seteada, apunta a un ejecutable que recibe el prompt por stdin y emite el JSON."""
    fake = os.environ.get("ANATOLY_FAKE_CLAUDE")
    if fake:
        cp = subprocess.run([fake], input=prompt, text=True, capture_output=True, timeout=timeout)
        return cp.stdout
    parts = claude_cmd.split()
    cp = subprocess.run([*parts, "-p", prompt], text=True, capture_output=True, timeout=timeout)
    if cp.returncode != 0:
        raise RuntimeError(f"claude falló (rc={cp.returncode}):\n{cp.stderr or cp.stdout}")
    return cp.stdout


def parse_response(raw: str) -> list[dict]:
    s = raw.strip()
    # Quitar fences ```json ... ``` si aparecen.
    fence = re.search(r"```(?:json)?\s*(.*?)```", s, re.DOTALL)
    if fence:
        s = fence.group(1).strip()
    try:
        data = json.loads(s)
    except json.JSONDecodeError:
        m = re.search(r"\[.*\]", s, re.DOTALL)
        if not m:
            raise ValueError(f"El planner no devolvió JSON válido:\n{raw[:500]}")
        data = json.loads(m.group(0))
    if not isinstance(data, list):
        raise ValueError("El planner debía devolver una lista de tickets.")
    return data


def decompose(text: str, modules_desc: str, origin: str, claude_cmd: str) -> list[dict]:
    prompt = build_prompt(text, modules_desc, origin)
    raw = run_claude(claude_cmd, prompt)
    return parse_response(raw)
