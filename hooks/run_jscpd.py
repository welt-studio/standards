#!/usr/bin/env python3
"""Hook `jscpd`: o jscpd no repo inteiro, com a cópia do padrão e as exceções do projeto.

A régua é a cópia da raiz (`.jscpd.json`, hook `jscpd-base`), igual em todo projeto. O que o
projeto tira da conta fica no `.jscpd-exceptions.toml` da raiz, uma pasta por entrada e cada uma
com o motivo, como o `.audit-exceptions.toml` da auditoria: a exceção é escrita e se revisa na PR,
e a cópia continua intocável. Sem validade: documentação e espeto não deixam de ser o que são.

    [[exception]]
    path = "crates/spike_*/**"
    reason = "Espeto é medição e vai para o lixo; as rotas se repetem de propósito (regra 2)."

O hook também confere o marcador `jscpd:ignore-start` no código: ele cala o detector no trecho, e
sem trava qualquer clone se calaria sem motivo. Todo marcador leva o motivo na mesma linha
(`jscpd:ignore-start — ADR-0013: ...`) e fecha com `jscpd:ignore-end` no mesmo arquivo.

Uso: `run_jscpd.py uvx jscpd@<versão>`: o comando vem do `entry` do hook, onde o Renovate sobe a
versão (regex do `uvx`). O hook monta a config (cópia + exceções) num arquivo temporário e roda o
comando com ela, sobre a raiz. Python stdlib, sem dependências.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

import sync_base
from repo import git_paths

HOOK = "jscpd"
EXCEPTIONS = Path(".jscpd-exceptions.toml")
EXCEPTION_KEYS = frozenset({"path", "reason"})
# Uma pasta, com pelo menos um segmento de nome: `**/**` ou `*/**` calariam o repo inteiro.
FOLDER = re.compile(r"(?!/)(?!.*\.\.)(?=.*[^*/])[^\s]+/\*\*")
START = "jscpd:ignore-start"
END = "jscpd:ignore-end"
# O marcador vale abrindo um comentário (`//`, `#`, `/*`, `*`, `<!--`), a forma que o jscpd lê: o
# nome citado no meio de um texto, como nesta docstring, não cala nada.
COMMENT = r"^\s*(?://|#|/\*|\*|<!--)\s*"
START_LINE = re.compile(COMMENT + re.escape(START))
END_LINE = re.compile(COMMENT + re.escape(END))
# O motivo vem depois do marcador, separado por travessão, hífen duplo ou dois-pontos.
START_WITH_REASON = re.compile(COMMENT + re.escape(START) + r"\s*(?:—|--|:)\s*\S")


def exception_errors(entries: object) -> tuple[list[str], list[str]]:
    """As pastas das exceções e o que há de errado nelas (entrada sem motivo, com chave a mais ou
    `path` que não é uma pasta)."""
    if not isinstance(entries, list):
        return [], [f"{EXCEPTIONS}: `exception` must be a list of tables ([[exception]])"]
    paths: list[str] = []
    errors: list[str] = []
    for number, entry in enumerate(entries, start=1):
        where = f"{EXCEPTIONS}: exception {number}"
        if not isinstance(entry, dict):
            errors.append(f"{where} is not a table")
            continue
        extra = sorted(set(entry) - EXCEPTION_KEYS)
        path, reason = entry.get("path"), entry.get("reason")
        if extra:
            errors.append(f"{where}: unknown key {', '.join(extra)} (only path and reason)")
        elif not isinstance(reason, str) or not reason.strip():
            errors.append(f"{where}: missing reason")
        elif not isinstance(path, str) or not FOLDER.fullmatch(path):
            errors.append(
                f"{where}: path {path!r} must be a folder relative to the root, ending in `/**`"
            )
        else:
            paths.append(path)
    return paths, errors


def read_exceptions() -> tuple[list[str], list[str]]:
    if not EXCEPTIONS.is_file():
        return [], []
    try:
        data = tomllib.loads(EXCEPTIONS.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        return [], [f"{EXCEPTIONS}: {error}"]
    extra = sorted(set(data) - {"exception"})
    errors = [f"{EXCEPTIONS}: unknown key {', '.join(extra)} (only [[exception]])"] if extra else []
    paths, entry_errors = exception_errors(data.get("exception", []))
    return paths, errors + entry_errors


def marker_errors(path: str, text: str) -> list[str]:
    """Marcador sem motivo, aberto sem fechar ou fechado sem abrir."""
    errors: list[str] = []
    open_line: int | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        if START_LINE.match(line):
            if not START_WITH_REASON.search(line):
                errors.append(f"{path}:{number}: `{START}` without a reason on the same line")
            if open_line is not None:
                errors.append(f"{path}:{number}: `{START}` inside the one opened at {open_line}")
            open_line = number
        elif END_LINE.match(line):
            if open_line is None:
                errors.append(f"{path}:{number}: `{END}` without `{START}`")
            open_line = None
    if open_line is not None:
        errors.append(f"{path}:{open_line}: `{START}` never closed with `{END}`")
    return errors


def read_markers() -> list[str] | None:
    """Os erros de marcador nos arquivos versionados que os citam (`git grep`)."""
    paths = git_paths(HOOK, ["grep", "-z", "-l", "-I", "-e", START, "-e", END], empty_ok=True)
    if paths is None:
        return None
    return [
        error
        for path in paths
        for error in marker_errors(path, Path(path).read_text(encoding="utf-8"))
    ]


def merged_config(base: dict[str, object], paths: list[str]) -> dict[str, object]:
    ignore = base.get("ignore", [])
    return {**base, "ignore": [*(ignore if isinstance(ignore, list) else []), *paths]}


def main(command: list[str]) -> int:
    if not command:
        sys.stderr.write(f"{HOOK}: usage: run_jscpd.py uvx jscpd@<version>\n")
        return 2
    copy = Path(sync_base.copy_name(HOOK))
    if not copy.is_file():
        sys.stderr.write(f"{HOOK}: {copy} not found (hook `{sync_base.hook_id(HOOK)}`)\n")
        return 1
    paths, errors = read_exceptions()
    markers = read_markers()
    if markers is None:
        return 1
    errors += markers
    if errors:
        sys.stderr.write("".join(f"{HOOK}: {error}\n" for error in errors))
        return 1
    executable = shutil.which(command[0])
    if executable is None:
        sys.stderr.write(f"{HOOK}: {command[0]} not found\n")
        return 1
    config = merged_config(json.loads(copy.read_text(encoding="utf-8")), paths)
    with tempfile.TemporaryDirectory() as folder:
        merged = Path(folder) / copy.name
        merged.write_text(json.dumps(config), encoding="utf-8")
        result = subprocess.run(  # noqa: S603 - o comando do `entry` do hook
            [executable, *command[1:], "-c", str(merged), "."], check=False
        )
    return result.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
