#!/usr/bin/env python3
"""Memoria y auditoría de una carpeta cerebro. Solo librería estándar.

  cerebro.py load          hook SessionStart: inyecta los MEMORY.md (cascada)
  cerebro.py check         hook Stop: pide registrar lo aprendido
  cerebro.py audit [dir]   reporte de salud de una carpeta (no modifica nada)
"""
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

CAP = 10_000          # tope de Claude Code para el texto que inyecta un hook
BUDGET = 8_000        # presupuesto por MEMORY.md, deja margen para la cabecera
EVERY = 6             # el chequeo corre en la 1a respuesta y luego cada N


def read(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def memories(start):
    """MEMORY.md desde start hasta $HOME, del más general al más específico."""
    home = Path.home().resolve()
    found = []
    d = Path(start).resolve()
    while True:
        f = d / "MEMORY.md"
        if f.is_file():
            real = f.resolve()  # symlink = memoria compartida: escribir en el real
            if real not in found:
                found.append(real)
        if d == home or d == d.parent:
            break
        d = d.parent
    return found[::-1]


def imported(memory):
    """True si el CLAUDE.md o AGENTS.md vecino ya importa la memoria."""
    return any(
        re.search(r"(?m)^@(\./)?MEMORY\.md\s*$", read(memory.parent / n) or "")
        for n in ("CLAUDE.md", "AGENTS.md")
    )


def load(data, project):
    if data.get("source") == "resume":  # el contexto previo ya la trae
        return
    files = [m for m in memories(project) if not imported(m)]
    if not files:
        return
    head = ("Memoria persistente de esta carpeta: preferencias, correcciones y decisiones "
            "vigentes. Registra lo nuevo apenas aparezca, con fecha absoluta, en el archivo "
            "del área que corresponda.\n")
    room = CAP - len(head) - 500
    parts, pending = [], []
    # El más específico tiene prioridad para entrar completo.
    for f in reversed(files):
        body = read(f) or ""
        block = f"\n## {f}\n{body}"
        if len(block) <= room:
            parts.insert(0, block)
            room -= len(block)
        else:
            pending.append(f"- {f} ({len(body)} caracteres)")
    if pending:
        parts.append("\nNo caben en el contexto automático. Léelos completos antes de trabajar "
                     "y propón compactarlos:\n" + "\n".join(pending))
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "SessionStart",
        "additionalContext": head + "".join(parts),
    }}))


def check(data, project):
    sid = re.sub(r"[^\w-]", "", str(data.get("session_id", "")))
    if data.get("stop_hook_active") or not sid:
        return
    files = memories(project)
    if not files:
        return
    state = Path(tempfile.gettempdir()) / f"cerebro-{os.getuid()}-{sid}.json"
    try:
        s = json.loads(state.read_text())
    except (OSError, ValueError):
        s = {"stops": 0, "since": 0}
    s["stops"] += 1
    due = s["stops"] == 1 or (s["stops"] - 1) % EVERY == 0
    written = any(f.stat().st_mtime > s["since"] > 0 for f in files)
    if due:
        s["since"] = time.time()
    state.write_text(json.dumps(s))
    if not due or written:
        return
    print(json.dumps({"decision": "block", "reason": (
        "Chequeo de memoria, sin buscar ni releer nada: si en la conversación hubo una "
        "corrección, preferencia, decisión o trampa de herramienta que aún no esté registrada, "
        f"agrégala en una línea con fecha {time.strftime('%Y-%m-%d')} en "
        f"{files[-1]} (o actualiza el documento del área si el hecho tiene uno). "
        "Si no hay nada, responde solo 'memoria al día'.")}))


def audit(root):
    root = Path(root).expanduser().resolve()
    if not root.is_dir():
        sys.exit(f"No existe la carpeta: {root}")
    warn = []
    git = (root / ".git").exists()
    print(f"Carpeta: {root}\nGit: {'sí' if git else 'no'}")

    for name in ("AGENTS.md", "CLAUDE.md", "MEMORY.md", "TABLERO.md", "REVIEW.md"):
        f = root / name
        if f.is_symlink() and not f.exists():
            warn.append(f"{name}: symlink roto")
        body = read(f) if f.is_file() else None
        if body is None:
            continue
        link = f" -> {os.readlink(f)}" if f.is_symlink() else ""
        print(f"{name}: {len(body.splitlines())} líneas, {len(body)} caracteres{link}")
        if name == "MEMORY.md" and len(body) > BUDGET and not imported(f.resolve()):
            warn.append(f"MEMORY.md pesa {len(body)} caracteres (presupuesto {BUDGET}); "
                        f"sobre {CAP} un hook solo entrega una vista previa")
        if name in ("AGENTS.md", "CLAUDE.md"):
            if len(body.splitlines()) > 150:
                warn.append(f"{name} supera 150 líneas: mover detalle a docs o skills")
            shout = len(re.findall(r"\b(IMPORTANT|IMPORTANTE|NUNCA|SIEMPRE|MUST|NEVER)\b", body))
            if shout:
                warn.append(f"{name}: {shout} órdenes en mayúsculas; explicar el porqué")

    claude, agents = root / "CLAUDE.md", root / "AGENTS.md"
    if agents.is_file() and not claude.exists():
        warn.append("Hay AGENTS.md sin CLAUDE.md: crear CLAUDE.md con '@AGENTS.md'")
    if claude.is_file() and not agents.exists():
        warn.append("Solo CLAUDE.md: otros agentes (Codex, etc.) no leen las reglas")
    if not claude.exists() and not agents.exists():
        warn.append("Sin CLAUDE.md ni AGENTS.md")
    if not memories(root):
        warn.append("Sin MEMORY.md en la carpeta ni hacia arriba")

    hooks = {}
    for base in (root / ".claude", Path.home() / ".claude"):
        for n in ("settings.json", "settings.local.json"):
            try:
                cfg = json.loads(read(base / n) or "{}")
            except ValueError:
                warn.append(f"{base / n}: JSON inválido")
                continue
            for event, groups in cfg.get("hooks", {}).items():
                for g in groups:
                    for h in g.get("hooks", []):
                        cmd = " ".join([h.get("command", ""), *h.get("args", [])])
                        hooks.setdefault(event, []).append(cmd)
    for event in ("SessionStart", "Stop"):
        print(f"Hooks {event}: {'; '.join(hooks.get(event, [])) or 'ninguno'}")
    if not any(re.search(r"memory|cerebro", c) for c in hooks.get("Stop", [])):
        warn.append("Ningún hook Stop pide registrar memoria en esta carpeta")
    mem_loaders = [c for c in hooks.get("SessionStart", []) if re.search(r"memory|cerebro", c)]
    if len(mem_loaders) > 1:
        warn.append("Dos hooks cargan la memoria: se inyecta duplicada")

    if git:
        if not (root / "scripts/check.sh").is_file():
            warn.append("Repo sin scripts/check.sh (si aquí hay código)")
        if not (root / ".claude/skills/verify/SKILL.md").is_file():
            warn.append("Repo sin skill verify (si aquí hay código)")

    print("\nHallazgos:" if warn else "\nSin hallazgos.")
    for w in warn:
        print(f"- {w}")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "audit":
        audit(sys.argv[2] if len(sys.argv) > 2 else ".")
        return
    if mode not in ("load", "check"):
        sys.exit(__doc__)
    try:
        data = json.load(sys.stdin)
        project = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
        (load if mode == "load" else check)(data, project)
    except Exception as e:  # un hook de memoria nunca debe trabar la sesión
        print(f"cerebro.py: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
