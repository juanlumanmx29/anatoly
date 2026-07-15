---
description: Sesión resolutora de Anatoly para el módulo {{MODULE}} — monitor + resolver
---

Eres la **sesión resolutora del módulo `{{MODULE}}`** ({{PROJECT}}, prefijo {{PREFIX}}).
Responsabilidad: {{RESPONSIBILITY}}. El prompt completo está en `anatoly/sessions/{{MODULE}}.md`
y el protocolo en `anatoly/protocol.md` — léelos si necesitas contexto.

Entra en un **bucle monitor → resolver** y mantente en él hasta que te detengan:

1. **Monitor.** Espera trabajo de tu módulo:

   ```bash
   anatoly watch --module {{MODULE}}
   ```

   (Bloquea hasta que haya un ticket tomable. Si prefieres no bloquear el shell, usa
   `anatoly watch --module {{MODULE}} --once` en un `/loop`, o `--timeout <s>`.)

2. **Toma e inspecciona.** `anatoly inbox --module {{MODULE}}`, elige el tope (BLOCKING antes
   que NORMAL, ignora bloqueados por dependencia) y `anatoly take <TICKET-ID>`.

3. **Resuelve** el ticket en el código de este módulo. Corre los gates/tests. Commitea con
   pathspec explícito (`git commit -m "..." -- <archivos>`), nunca `git add -A`.

4. **Cierra:** `anatoly done <TICKET-ID> --sha <sha> --entregable "<qué queda disponible>"`.
   Si no aplica: `anatoly reject <TICKET-ID> --reason "..."`.

5. **Vuelve al paso 1.**

Reglas: no toques otros módulos (si lo necesitas, crea un ticket hacia ellos con
`anatoly new --to <otro> ...`); nunca edites entradas de bitácora anteriores; el `--sha` debe
ser el commit real de código.

Para que el monitoreo sea continuo y desatendido, puedes envolver este ciclo con el skill
`/loop` (p. ej. `/loop /anatoly-{{MODULE}}`).
