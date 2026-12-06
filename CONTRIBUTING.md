# Contribuir

Gracias por el interés. Incidencias y pull requests son bienvenidos, en español o en inglés.

## Principios

- **Un solo fichero.** Todo vive en `agentes.py`.
- **Sin dependencias.** Solo la biblioteca estándar de Python (3.10+).
- **Solo lectura.** El visor nunca escribe en los datos de los agentes; lo único que ejecuta es `tmux`.

## Probar cambios

```bash
git clone https://github.com/juaquicar/consola-agentica
cd consola-agentica
./agentes.py -l -a   # listado, útil para depurar la detección
./agentes.py         # interfaz
```

Antes de enviar un pull request comprueba que `python -m py_compile agentes.py` pasa y que la interfaz sigue funcionando en una terminal estrecha (menos de 100 columnas) y en una ancha.

## Informar de un fallo

Los formatos de transcripción son internos de cada agente y cambian con sus actualizaciones. Al abrir una incidencia indica:

- Agente y versión (`claude --version`, `codex --version`, `opencode --version`).
- Distribución de Linux, versión de Python y de tmux.
- Salida de `agentes -l -a`, quitando las rutas o nombres que no quieras publicar.

## Añadir otro agente

Hacen falta tres cosas en `agentes.py`: el nombre del binario en `AGENTS`, una rama en `find_log()` que localice su transcripción y otra en `entries()` que la convierta en pares `(rol, texto)`.
