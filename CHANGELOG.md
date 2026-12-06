# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/); versiones según [SemVer](https://semver.org/lang/es/).

## [0.1.0] - 2026-12-06

### Añadido

- Detección de sesiones vivas de `claude`, `codex` y `opencode` leyendo `/proc`, con origen local o SSH, terminal y panel de tmux.
- Interfaz curses con lista de sesiones, estado ocupado/libre y vista previa en vivo de la transcripción.
- Entrada directa a las sesiones que corren en tmux y creación de sesiones nuevas con `n`.
- Listado plano con `-l` y `-l -a`.
- Órdenes de arranque configurables con `AGENTES_CLAUDE`, `AGENTES_CODEX` y `AGENTES_OPENCODE`.

[0.1.0]: https://github.com/juaquicar/consola-agentica/releases/tag/v0.1.0
