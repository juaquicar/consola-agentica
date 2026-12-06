#!/usr/bin/env python3
"""Visor de sesiones de agentes (claude / codex / opencode) de este equipo.

Uso:
    agentes.py        interfaz interactiva (funciona igual en local y por SSH)
    agentes.py -l     listado plano y salir

Las sesiones que corren dentro de tmux se pueden abrir y manejar (Enter).
Las que corren en una terminal normal solo se pueden ver (transcripción en vivo).
Las sesiones nuevas creadas con `n` nacen dentro de tmux.
"""
import curses
import glob
import json
import locale
import os
import re
import sqlite3
import subprocess
import sys
import textwrap
import time

HOME = os.path.expanduser("~")
AGENTS = ("claude", "codex", "opencode")
# Orden con la que se lanza cada agente al crear una sesión nueva (tecla n).
COMMANDS = {a: os.environ.get("AGENTES_" + a.upper(), a) for a in AGENTS}
OPENCODE_DB = HOME + "/.local/share/opencode/opencode.db"
TAIL_BYTES = 400_000
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def read_bytes(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return b""


def short(path):
    return "~" + path[len(HOME):] if path.startswith(HOME) else path


def age(ts):
    if not ts:
        return "-"
    s = max(0, int(time.time() - ts))
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60)):
        if s >= size:
            return f"{s // size}{unit}"
    return f"{s}s"


# ---------------------------------------------------------------- detección

def tty_name(tty_nr):
    major, minor = (tty_nr >> 8) & 0xFFF, (tty_nr & 0xFF) | ((tty_nr >> 12) & 0xFFF00)
    if 136 <= major <= 143:
        return f"pts/{minor + (major - 136) * 256}"
    if major == 4:
        return f"tty{minor}"
    return ""


def scan(show_all=False):
    """Devuelve las sesiones de agentes vivas, leyendo /proc."""
    meta = {}
    for f in glob.glob(HOME + "/.claude/sessions/*.json"):
        try:
            d = json.loads(read_bytes(f))
            meta[int(d["pid"])] = d
        except (ValueError, KeyError, TypeError):
            pass

    found = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        argv = [a.decode(errors="replace") for a in read_bytes(f"/proc/{pid}/cmdline").split(b"\0")]
        base = [os.path.basename(a) for a in argv[:2]] + [""]
        if base[0] in AGENTS:
            agent = base[0]
        elif base[0] in ("node", "bun") and base[1] in AGENTS:
            agent = base[1]
        else:
            continue
        try:
            stat = read_bytes(f"/proc/{pid}/stat").decode().rsplit(")", 1)[1].split()
            cwd = os.readlink(f"/proc/{pid}/cwd")
            started = os.stat(f"/proc/{pid}").st_mtime
        except (OSError, IndexError):
            continue
        env = {}
        for item in read_bytes(f"/proc/{pid}/environ").split(b"\0"):
            key, _, value = item.partition(b"=")
            if key in (b"SSH_CONNECTION", b"TMUX", b"TMUX_PANE"):
                env[key.decode()] = value.decode(errors="replace")
        pid = int(pid)
        m = meta.get(pid, {})
        found[pid] = {
            "pid": pid,
            "ppid": int(stat[1]),
            "agent": agent,
            "cwd": cwd,
            "tty": tty_name(int(stat[4])),
            "origin": "ssh " + env["SSH_CONNECTION"].split()[0] if env.get("SSH_CONNECTION") else "local",
            "pane": env.get("TMUX_PANE", ""),
            "sock": env.get("TMUX", "").split(",")[0],
            "name": m.get("name") or os.path.basename(cwd) or "/",
            "sid": m.get("sessionId", ""),
            "status": m.get("status", ""),
            "started": started,
        }

    sessions = []
    for s in found.values():
        parent = found.get(s["ppid"])
        if parent and parent["agent"] == s["agent"]:
            continue  # binario hijo del lanzador del mismo agente
        if not s["tty"] and not show_all:
            continue  # procesos de fondo (SDK, observadores)
        s["log"] = find_log(s)
        s["mtime"] = log_mtime(s["log"])
        if not s["status"]:
            s["status"] = "busy" if time.time() - s["mtime"] < 6 else "idle"
        sessions.append(s)
    sessions.sort(key=lambda s: (not s["tty"], s["started"]))
    return sessions


# ------------------------------------------------------------ transcripciones

_codex_cache = {}


def find_log(s):
    """Localiza la transcripción: ruta de fichero, o ('opencode', id_sesión)."""
    if s["agent"] == "claude":
        hits = glob.glob(f"{HOME}/.claude/projects/*/{s['sid']}.jsonl") if s["sid"] else []
        if not hits:
            folder = HOME + "/.claude/projects/" + re.sub(r"[^A-Za-z0-9]", "-", s["cwd"])
            hits = sorted(glob.glob(folder + "/*.jsonl"), key=os.path.getmtime)[-1:]
        return hits[0] if hits else None
    if s["agent"] == "codex":
        if s["pid"] in _codex_cache:
            return _codex_cache[s["pid"]]
        files = sorted(glob.glob(HOME + "/.codex/sessions/*/*/*/rollout-*.jsonl"), key=os.path.getmtime)
        for path in reversed(files[-40:]):
            if os.path.getmtime(path) < s["started"] - 5:
                break
            try:
                with open(path) as f:
                    for _ in range(12):
                        line = f.readline()
                        if not line:
                            break
                        if json.loads(line).get("payload", {}).get("cwd") == s["cwd"]:
                            _codex_cache[s["pid"]] = path
                            return path
            except (OSError, ValueError):
                pass
        return None
    try:
        row = opencode_db().execute(
            "select id from session where directory=? order by time_updated desc limit 1", (s["cwd"],)
        ).fetchone()
        return ("opencode", row[0]) if row else None
    except sqlite3.Error:
        return None


def opencode_db():
    return sqlite3.connect(f"file:{OPENCODE_DB}?mode=ro", uri=True, timeout=1)


def log_mtime(log):
    try:
        if isinstance(log, str):
            return os.path.getmtime(log)
        if log:
            row = opencode_db().execute("select time_updated from session where id=?", (log[1],)).fetchone()
            return row[0] / 1000 if row else 0
    except (OSError, sqlite3.Error):
        pass
    return 0


def brief(value):
    """Resumen de una línea de los argumentos de una herramienta."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return value
    if isinstance(value, dict):
        for key in ("command", "cmd", "file_path", "filePath", "path", "pattern", "query", "description", "prompt"):
            if value.get(key):
                return str(value[key])
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def tail_json(path):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - TAIL_BYTES))
            lines = f.read().decode(errors="replace").split("\n")
    except OSError:
        return
    for line in lines[1 if size > TAIL_BYTES else 0:]:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            yield item


def entries(s):
    """Últimos mensajes de la sesión como pares (rol, texto); rol: user|assistant|tool."""
    log = s["log"]
    if not log:
        return
    if s["agent"] == "claude":
        for d in tail_json(log):
            if d.get("type") not in ("user", "assistant") or d.get("isMeta") or d.get("isSidechain") \
                    or d.get("isCompactSummary"):
                continue
            content = (d.get("message") or {}).get("content")
            if isinstance(content, str):
                yield d["type"], content
            for block in content if isinstance(content, list) else []:
                if block.get("type") == "text":
                    yield d["type"], block.get("text", "")
                elif block.get("type") == "tool_use":
                    yield "tool", f"{block.get('name')}: {brief(block.get('input'))}"
    elif s["agent"] == "codex":
        for d in tail_json(log):
            p = d.get("payload") or {}
            if d.get("type") != "response_item":
                continue
            if p.get("type") == "message" and p.get("role") in ("user", "assistant"):
                for block in p.get("content") or []:
                    text = block.get("text", "")
                    if text and not text.startswith(("# AGENTS.md", "<")):
                        yield p["role"], text
            elif p.get("type") in ("function_call", "custom_tool_call"):
                yield "tool", f"{p.get('name')}: {brief(p.get('arguments') or p.get('input') or '')}"
    else:
        try:
            rows = opencode_db().execute(
                "select m.data, p.data from part p join message m on m.id = p.message_id "
                "where p.session_id=? order by p.time_created desc limit 120", (log[1],)).fetchall()
        except sqlite3.Error:
            return
        for message, part in reversed(rows):
            try:
                role, part = json.loads(message).get("role", "assistant"), json.loads(part)
            except ValueError:
                continue
            if part.get("type") == "text":
                yield role, part.get("text", "")
            elif part.get("type") == "tool":
                yield "tool", f"{part.get('tool')}: {brief((part.get('state') or {}).get('input') or '')}"


def tmux(s, *args):
    return ["tmux"] + (["-S", s["sock"]] if s.get("sock") else []) + list(args)


_render_cache = {}


def render(s, width):
    """Líneas (rol, texto) listas para pintar a un ancho dado."""
    width = max(20, width)
    if s["pane"]:  # sesión en tmux: la pantalla real
        try:
            out = subprocess.run(tmux(s, "capture-pane", "-p", "-t", s["pane"]),
                                 capture_output=True, text=True, timeout=2).stdout
            return [("assistant", line[:width]) for line in out.rstrip().split("\n")]
        except (OSError, subprocess.SubprocessError):
            pass
    key = (s["pid"], str(s["log"]), s["mtime"], width)
    if key in _render_cache:
        return _render_cache[key]
    lines = []
    for role, text in entries(s):
        text = CONTROL.sub("", text.replace("\t", "    ")).strip()
        if not text:
            continue
        if role == "tool":
            lines.append((role, ("  ⚙ " + text.split("\n")[0])[:width]))
            continue
        if lines and lines[-1][0] != "tool" or role == "user":
            lines.append((role, ""))
        mark = "❯ " if role == "user" else "● "
        for paragraph in text[:6000].split("\n"):
            for chunk in textwrap.wrap(paragraph, width - 2) or [""]:
                lines.append((role, mark + chunk))
                mark = "  "
    if not lines:
        lines = [("tool", "(sin transcripción localizada para esta sesión)")]
    _render_cache.clear()
    _render_cache[key] = lines
    return lines


# ----------------------------------------------------------------- interfaz

class App:
    def __init__(self, scr):
        self.scr = scr
        self.sessions, self.sel, self.show_all = [], 0, False
        self.viewing, self.scroll, self.note = False, 0, ""
        curses.curs_set(0)
        curses.use_default_colors()
        pairs = {"user": curses.COLOR_CYAN, "busy": curses.COLOR_YELLOW, "idle": curses.COLOR_GREEN,
                 "other": curses.COLOR_MAGENTA}
        self.attr = {"assistant": 0, "tool": curses.A_DIM}
        for i, (name, color) in enumerate(pairs.items(), 1):
            curses.init_pair(i, color, -1)
            self.attr[name] = curses.color_pair(i)
        self.attr["user"] |= curses.A_BOLD

    def put(self, y, x, text, attr=0, width=None):
        h, w = self.scr.getmaxyx()
        if 0 <= y < h and x < w:
            try:
                self.scr.addnstr(y, x, text, min(width or w, w - x - 1), attr)
            except curses.error:
                pass

    def current(self):
        return self.sessions[self.sel] if self.sessions else None

    def refresh_sessions(self):
        pid = self.current()["pid"] if self.sessions else None
        self.sessions = scan(self.show_all)
        pids = [s["pid"] for s in self.sessions]
        self.sel = pids.index(pid) if pid in pids else min(self.sel, max(0, len(pids) - 1))

    def draw(self):
        self.scr.erase()
        h, w = self.scr.getmaxyx()
        s = self.current()
        if self.viewing and s:
            self.put(0, 0, f" {s['agent']} · {s['name']} · {short(s['cwd'])} · {s['status']} · {age(s['mtime'])} "
                     .ljust(w), curses.A_REVERSE)
            self.draw_content(s, 1, 0, h - 2, w - 1)
            keys = "←→ otra sesión  ↑↓ PgUp PgDn desplazar  G final  "
            keys += "⏎ entrar  q volver" if s["pane"] else "q volver  (solo lectura: no está en tmux)"
            self.put(h - 1, 0, keys, curses.A_DIM)
        else:
            wide = w >= 100
            left = 46 if wide else w
            self.put(0, 0, f" AGENTES · {len(self.sessions)} sesiones{' (todas)' if self.show_all else ''} ".ljust(w),
                     curses.A_REVERSE)
            first = max(0, self.sel - (h - 3) // 3 + 1)
            for row, item in enumerate(self.sessions[first:]):
                y = 1 + row * 3
                if y + 1 >= h - 1:
                    break
                chosen = curses.A_REVERSE if first + row == self.sel else 0
                state = self.attr.get(item["status"], self.attr["other"])
                self.put(y, 0, " " * (left - 1), chosen)
                self.put(y, 1, "●" if item["status"] != "idle" else "○", state | chosen)
                title = f"{item['agent']:<8} {item['name']}"
                self.put(y, 3, title, chosen | curses.A_BOLD, left - 20)
                tail = f"{item['status']} {age(item['mtime']):>3}"
                self.put(y, left - len(tail) - 2, tail, state | chosen)
                place = f"{'tmux ' if item['pane'] else ''}{item['origin']} {item['tty'] or 'sin tty'} · {short(item['cwd'])}"
                self.put(y + 1, 3, place, curses.A_DIM, left - 4)
            if not self.sessions:
                self.put(2, 2, "No hay sesiones de agentes en marcha. Pulsa n para crear una.")
            if wide and s:
                for y in range(1, h - 1):
                    self.put(y, left, "│", curses.A_DIM)
                self.draw_content(s, 1, left + 2, h - 2, w - left - 3, follow=True)
            self.put(h - 1, 0, self.note or "↑↓ mover  ⏎ ver/entrar  n nueva  a todas  r refrescar  q salir",
                     curses.A_DIM)
        self.scr.refresh()

    def draw_content(self, s, y, x, height, width, follow=False):
        lines = render(s, width)
        limit = max(0, len(lines) - height)
        self.scroll = 0 if follow else min(self.scroll, limit)
        end = len(lines) - self.scroll
        for i, (role, text) in enumerate(lines[max(0, end - height):end]):
            self.put(y + i, x, text, self.attr.get(role, 0), width)

    def ask(self, prompt):
        h, w = self.scr.getmaxyx()
        self.put(h - 1, 0, " " * (w - 1))
        self.put(h - 1, 0, prompt)
        curses.echo()
        curses.curs_set(1)
        self.scr.timeout(-1)
        try:
            return self.scr.getstr(h - 1, min(len(prompt), w - 2), 300).decode(errors="replace").strip()
        finally:
            curses.noecho()
            curses.curs_set(0)

    def attach(self, s):
        curses.endwin()
        target = subprocess.run(tmux(s, "display-message", "-p", "-t", s["pane"], "#{session_name}"),
                                capture_output=True, text=True).stdout.strip()
        subprocess.call(tmux(s, "select-window", "-t", s["pane"]))
        subprocess.call(tmux(s, "select-pane", "-t", s["pane"]))
        if os.environ.get("TMUX", "").split(",")[0] == (s["sock"] or "\0"):
            subprocess.call(tmux(s, "switch-client", "-t", target))
        else:
            env = {k: v for k, v in os.environ.items() if k != "TMUX"}
            subprocess.call(tmux(s, "attach-session", "-t", target), env=env)
        self.scr.clear()

    def new_session(self):
        key = self.ask("Nueva sesión: [c]laude  code[x]  [o]pencode  (otra tecla cancela): ")[:1].lower()
        agent = {"c": "claude", "x": "codex", "o": "opencode"}.get(key)
        if not agent:
            return
        default = self.current()["cwd"] if self.sessions else os.getcwd()
        folder = os.path.expanduser(self.ask(f"Carpeta [{short(default)}]: ") or default)
        if not os.path.isdir(folder):
            self.note = f"No existe la carpeta: {folder}"
            return
        name = re.sub(r"[^A-Za-z0-9_-]", "-", f"{agent}-{os.path.basename(folder)}-{time.strftime('%H%M%S')}")
        shell = os.environ.get("SHELL", "/bin/bash")
        result = subprocess.run(
            ["tmux", "new-session", "-d", "-P", "-F", "#{pane_id}", "-s", name, "-c", folder,
             shell, "-ic", COMMANDS[agent]], capture_output=True, text=True)
        if result.returncode:
            self.note = "tmux: " + result.stderr.strip()
            return
        sock = subprocess.run(["tmux", "display-message", "-p", "#{socket_path}"],
                              capture_output=True, text=True).stdout.strip()
        self.attach({"pane": result.stdout.strip(), "sock": sock})

    def run(self):
        last_scan = 0
        while True:
            if time.time() - last_scan > 2:
                self.refresh_sessions()
                last_scan = time.time()
            self.draw()
            self.scr.timeout(1000)
            key = self.scr.getch()
            if key == -1:
                continue
            self.note = ""
            page = max(1, self.scr.getmaxyx()[0] - 4)
            count = max(1, len(self.sessions))
            s = self.current()
            if key in (ord("q"), 27) and self.viewing:
                self.viewing = False
            elif key == ord("q"):
                return
            elif key in (10, 13, curses.KEY_ENTER) and s:
                if s["pane"]:
                    self.attach(s)
                    last_scan = 0
                else:
                    self.viewing, self.scroll = True, 0
            elif self.viewing:
                if key in (curses.KEY_LEFT, ord("h")):
                    self.sel, self.scroll = (self.sel - 1) % count, 0
                elif key in (curses.KEY_RIGHT, ord("l"), 9):
                    self.sel, self.scroll = (self.sel + 1) % count, 0
                elif key in (curses.KEY_UP, ord("k")):
                    self.scroll += 1
                elif key in (curses.KEY_DOWN, ord("j")):
                    self.scroll = max(0, self.scroll - 1)
                elif key == curses.KEY_PPAGE:
                    self.scroll += page
                elif key in (curses.KEY_NPAGE, ord(" ")):
                    self.scroll = max(0, self.scroll - page)
                elif key == ord("G"):
                    self.scroll = 0
                elif key == ord("g"):
                    self.scroll = 10 ** 9
            elif key in (curses.KEY_UP, ord("k")):
                self.sel = (self.sel - 1) % count
            elif key in (curses.KEY_DOWN, ord("j"), 9):
                self.sel = (self.sel + 1) % count
            elif key == ord("a"):
                self.show_all = not self.show_all
                last_scan = 0
            elif key == ord("r"):
                last_scan = 0
            elif key == ord("n"):
                self.new_session()
                last_scan = 0


def main():
    if "-h" in sys.argv or "--help" in sys.argv:
        print(__doc__)
    elif "-l" in sys.argv:
        for s in scan("-a" in sys.argv):
            print(f"{s['pid']:>8}  {s['agent']:<8} {s['status']:<8} {age(s['mtime']):>4}  "
                  f"{'tmux ' if s['pane'] else ''}{s['origin']} {s['tty'] or '-':<7} {s['name']:<24} {short(s['cwd'])}")
    else:
        locale.setlocale(locale.LC_ALL, "")
        os.environ.setdefault("ESCDELAY", "25")
        curses.wrapper(lambda scr: App(scr).run())


if __name__ == "__main__":
    main()
