import sys
from pathlib import Path

# Permitir importar el paquete `anatoly` desde el árbol fuente sin instalar.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
