"""Anatoly — sistema de tickets personal, instalable por proyecto.

Un solo operador, una sola máquina. Los tickets viven en una carpeta `anatoly/`
dentro del proyecto (visible, commiteada con el repo), como archivos markdown con
bitácora append-only. La coordinación es una cola local (`anatoly/queue.log`) que los
monitores de las sesiones resolutoras vigilan.

El CLI `anatoly` es plomería determinista (estado, git local, IDs). La cara que ve el
usuario es lenguaje natural en Claude Code (la skill `anatoly`), que traduce la
conversación a estas llamadas.

Es un sistema deliberadamente mono-usuario: sin remoto, sin sync, sin identidad de
máquina, sin choques entre personas.
"""

__version__ = "0.1.0"
