# Consola agéntica

[![CI](https://github.com/juaquicar/consola-agentica/actions/workflows/ci.yml/badge.svg)](https://github.com/juaquicar/consola-agentica/actions/workflows/ci.yml)
[![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-blue.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)
![Linux](https://img.shields.io/badge/plataforma-Linux-lightgrey.svg)

Visor de terminal para todas las sesiones de **Claude Code**, **Codex** y **opencode** que hay en marcha en tu equipo Linux, tanto las abiertas en el escritorio como las lanzadas por SSH. Una lista, una vista previa en vivo y, si la sesión corre en tmux, un salto directo a ella.

> **In English:** a single-file terminal dashboard for every `claude`, `codex` and `opencode` session running on your Linux machine. Live transcript preview, busy/idle status, and one-key attach for sessions inside tmux. Python standard library only. The interface is in Spanish.

```text
 AGENTES · 3 sesiones
 ● claude   api-pagos           busy  2s │ ❯ Añade paginación al listado de facturas
   tmux local pts/3 · ~/src/api-pagos    │
                                         │ ● Voy a revisar el endpoint actual antes
 ○ codex    web                 idle 14m │   de tocarlo.
   local pts/5 · ~/src/web               │   ⚙ Read: src/facturas/views.py
                                         │   ⚙ Edit: src/facturas/views.py
 ● opencode infra               busy  4s │   ⚙ Bash: pytest tests/test_facturas.py
   ssh 100.64.0.7 pts/8 · ~/src/infra    │
                                         │ ● Paginación añadida con `limit` y
                                         │   `offset`; pasan los 12 tests.
 ↑↓ mover  ⏎ ver/entrar  n nueva  a todas  r refrescar  q salir
```

Un solo fichero, `agentes.py`, sin dependencias: solo Python 3 y, para manejar sesiones, `tmux`.

## Instalación

Con [pipx](https://pipx.pypa.io/) (deja la orden `agentes` disponible en todo el sistema):

```bash
pipx install git+https://github.com/juaquicar/consola-agentica
```

O descargando el fichero suelto:

```bash
curl -fsSL https://raw.githubusercontent.com/juaquicar/consola-agentica/main/agentes.py -o ~/.local/bin/agentes
chmod +x ~/.local/bin/agentes
```

Requisitos: Linux (lee `/proc`), Python 3.10 o superior y `tmux` si quieres entrar en las sesiones o crear nuevas.

## Uso

```bash
agentes          # interfaz interactiva
agentes -l       # listado plano y salir
agentes -l -a    # listado incluyendo procesos de fondo
```

Funciona igual en local y por SSH. En terminales de menos de 100 columnas (móvil) muestra solo la lista; en las anchas, la lista y una vista previa en vivo de la sesión seleccionada.

## Teclas

En la lista:

| Tecla | Acción |
|-------|--------|
| `↑` `↓` / `k` `j` | Mover la selección |
| `⏎` | Ver la sesión, o entrar en ella si está en tmux |
| `n` | Crear una sesión nueva dentro de tmux |
| `a` | Mostrar u ocultar procesos de fondo (sin terminal) |
| `r` | Refrescar |
| `q` | Salir |

Viendo una sesión:

| Tecla | Acción |
|-------|--------|
| `←` `→` / `h` `l` | Pasar a la sesión anterior o siguiente |
| `↑` `↓` `PgUp` `PgDn` | Desplazar |
| `g` / `G` | Ir al principio o al final |
| `⏎` | Entrar (solo sesiones en tmux) |
| `q` / `Esc` | Volver a la lista |

## Ver frente a manejar

- **Sesión en una terminal normal:** solo lectura. El visor muestra su transcripción en vivo (mensajes y herramientas usadas), pero no se puede escribir en ella desde otra terminal.
- **Sesión dentro de tmux:** `⏎` entra en la sesión real y se puede teclear desde el PC o desde el móvil. `Ctrl-b d` devuelve al visor.

Para poder manejar una sesión desde cualquier sitio, créala con `n` desde el visor o lánzala a mano dentro de tmux.

## Sesiones nuevas

`n` pregunta el agente y la carpeta (por defecto, la de la sesión seleccionada) y lo arranca en una sesión de tmux llamada `<agente>-<carpeta>-<hora>`.

La orden que se lanza para cada agente se puede cambiar con variables de entorno:

```bash
export AGENTES_CLAUDE="claude --model opus"
export AGENTES_CODEX="codex"
export AGENTES_OPENCODE="opencode"
```

## De dónde saca los datos

| Dato | Origen |
|------|--------|
| Procesos, carpeta, terminal, origen local o SSH, panel de tmux | `/proc` |
| Nombre y estado de las sesiones de claude | `~/.claude/sessions/*.json` |
| Transcripción de claude | `~/.claude/projects/*/<sesión>.jsonl` |
| Transcripción de codex | `~/.codex/sessions/AAAA/MM/DD/rollout-*.jsonl` |
| Transcripción de opencode | `~/.local/share/opencode/opencode.db` |
| Pantalla de las sesiones en tmux | `tmux capture-pane` |

Todo se lee en modo solo lectura y nada sale de tu máquina: no hay red, telemetría ni ficheros de configuración. Para codex y opencode, que no publican su estado, se considera ocupada una sesión cuya transcripción ha cambiado en los últimos segundos.

## Limitaciones

- Solo Linux: la detección de procesos depende de `/proc`.
- Solo ve las sesiones del usuario que ejecuta el visor y de esta máquina.
- La transcripción de codex y opencode se asocia al proceso por su carpeta de trabajo: con dos sesiones del mismo agente en la misma carpeta puede mostrarse la misma en ambas.
- Estos formatos son internos de cada herramienta y pueden cambiar con sus actualizaciones. Si algo deja de verse, [abre una incidencia](https://github.com/juaquicar/consola-agentica/issues).

## Proyectos relacionados

- [terminal-remote-job](https://github.com/juaquicar/terminal-remote-job): sigue desde el iPhone los agentes que corren en tu escritorio Linux con tmux, Tailscale y mosh. Combina bien con este visor.

## Contribuir

Las aportaciones son bienvenidas; mira [CONTRIBUTING.md](CONTRIBUTING.md). El objetivo es que siga siendo un único fichero sin dependencias.

## Licencia

[MIT](LICENSE) © Juanma Quijada
