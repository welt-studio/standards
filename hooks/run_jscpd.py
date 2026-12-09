#!/usr/bin/env python3
"""Hook `jscpd`: o jscpd no repo inteiro, com a cópia do padrão (`.jscpd.json`, hook `jscpd-base`)
mais as pastas do `.jscpd-exceptions.toml` do projeto, juntas numa config temporária; e o marcador
`jscpd:ignore-start` só com motivo. As regras estão no README, seção do jscpd.

Uso: `run_jscpd.py uvx jscpd@<versão>`: o comando vem do `entry` do hook, onde o Renovate sobe a
versão (regex do `uvx`). Python stdlib, sem dependências.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

import sync_base
from globs import ignored
from parsed import items
from repo import git_paths

HOOK = sync_base.JSCPD
RESTORED = f"(hook `{sync_base.hook_id(HOOK)}` restores it)"
EXCEPTIONS = Path(".jscpd-exceptions.toml")
EXCEPTION_KEYS = frozenset({"path", "reason"})
# Uma pasta, com pelo menos um segmento de nome: `**/**` ou `*/**` calariam o repo inteiro.
FOLDER = re.compile(r"(?!/)(?!.*\.\.)(?=.*[^*/])[^\s]+/\*\*")
START = "jscpd:ignore-start"
END = "jscpd:ignore-end"
# O marcador num comentário, no começo da linha ou depois do código, como o jscpd o lê; o sinal de
# comentário vem no começo ou depois de espaço, e o nome citado num texto não conta. O motivo vem
# depois, separado por travessão, hífen duplo ou dois-pontos.
COMMENT = r"(?:^|\s)(?://|#|/\*|\*|<!--)\s*"
START_LINE = re.compile(COMMENT + re.escape(START) + r"(?P<reason>\s*(?:—|--|:)\s*\S)?")
END_LINE = re.compile(COMMENT + re.escape(END))
# As extensões de cada linguagem do `format` da cópia: o marcador só se confere onde o jscpd lê.
# O teste reprova a linguagem da cópia sem extensão aqui.
FORMAT_EXTENSIONS: dict[str, tuple[str, ...]] = {
    "python": (".py", ".pyi", ".pyw"),
    "typescript": (".ts", ".mts", ".cts"),
    "tsx": (".tsx",),
    "javascript": (".js", ".mjs", ".cjs"),
    "jsx": (".jsx",),
    "rust": (".rs",),
    "glsl": (".glsl", ".vert", ".frag", ".geom", ".comp", ".tesc", ".tese"),
    "wgsl": (".wgsl",),
    "bash": (".sh", ".bash"),
}


@dataclass(frozen=True)
class Config:
    """A config com que o jscpd roda (a cópia, com as exceções no fim do `ignore`) e o que ela diz
    sobre os arquivos que ele lê."""

    data: dict[str, object]
    extensions: tuple[str, ...]
    ignore: list[str]

    def reads(self, path: str) -> bool:
        return path.endswith(self.extensions) and not ignored(path, self.ignore)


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
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        return [], [f"{EXCEPTIONS}: {error}"]
    extra = sorted(set(data) - {"exception"})
    errors = [f"{EXCEPTIONS}: unknown key {', '.join(extra)} (only [[exception]])"] if extra else []
    paths, entry_errors = exception_errors(data.get("exception", []))
    return paths, errors + entry_errors


def strings(value: object) -> list[str] | None:
    """A lista de textos da cópia (`format`, `ignore`); `None` fora dessa forma."""
    found = [item for item in items(value) if isinstance(item, str)]
    return found if isinstance(value, list) and len(found) == len(value) else None


def read_config(copy: Path, exceptions: list[str]) -> Config | str:
    """A cópia com as exceções no `ignore`, ou o erro: a cópia ilegível ou fora da forma reprova, em
    vez de o jscpd rodar com outra régua."""
    try:
        base = json.loads(copy.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        return f"{copy}: {error} {RESTORED}"
    if not isinstance(base, dict):
        return f"{copy}: not a JSON object {RESTORED}"
    formats, ignore = strings(base.get("format")), strings(base.get("ignore"))
    if formats is None or ignore is None:
        return f"{copy}: format and ignore must be lists {RESTORED}"
    ignore = [*ignore, *exceptions]
    extensions = tuple(ext for name in formats for ext in FORMAT_EXTENSIONS.get(name, ()))
    return Config({**base, "ignore": ignore}, extensions, ignore)


def marker_errors(path: str, text: str) -> list[str]:
    """Marcador sem motivo, aberto sem fechar ou fechado sem abrir."""
    errors: list[str] = []
    open_line: int | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        if start := START_LINE.search(line):
            if not start["reason"]:
                errors.append(f"{path}:{number}: `{START}` without a reason on the same line")
            if open_line is not None:
                errors.append(f"{path}:{number}: `{START}` inside the one opened at {open_line}")
            open_line = number
        elif END_LINE.search(line):
            if open_line is None:
                errors.append(f"{path}:{number}: `{END}` without `{START}`")
            open_line = None
    if open_line is not None:
        errors.append(f"{path}:{open_line}: `{START}` never closed with `{END}`")
    return errors


def read_markers(config: Config) -> list[str] | None:
    """Os erros de marcador nos arquivos que o jscpd lê e que os citam: os versionados e os novos
    que o git não ignora (`git grep --untracked`), como o jscpd, que lê a pasta."""
    args = ["grep", "-z", "-l", "-I", "--untracked", "-e", START, "-e", END]
    paths = git_paths(HOOK, args, empty_ok=True)
    if paths is None:
        return None
    return [
        error
        for path in paths
        if config.reads(path)
        for error in marker_errors(path, Path(path).read_text(encoding="utf-8", errors="replace"))
    ]


def report(errors: list[str]) -> int:
    sys.stderr.write(f"{HOOK}: the duplication check cannot run:\n")
    sys.stderr.writelines(f"  - {error}\n" for error in errors)
    return 1


def checked_config(copy: Path) -> Config | list[str] | None:
    """A config pronta para o jscpd, ou o que impede: os erros da cópia, das exceções e dos
    marcadores; `None` quando o git falhou (o motivo já está no stderr)."""
    if not copy.is_file():
        return [f"{copy} not found {RESTORED}"]
    exceptions, errors = read_exceptions()
    config = read_config(copy, exceptions)
    if isinstance(config, str):
        return [*errors, config]
    markers = read_markers(config)
    if markers is None:
        return None
    return errors + markers or config


def main(command: list[str]) -> int:
    if not command:
        sys.stderr.write(f"{HOOK}: usage: run_jscpd.py uvx jscpd@<version>\n")
        return 2
    copy = Path(sync_base.copy_name(HOOK))
    config = checked_config(copy)
    if config is None:
        return 1
    if isinstance(config, list):
        return report(config)
    executable = shutil.which(command[0])
    if executable is None:
        return report([f"{command[0]} not found"])
    with tempfile.TemporaryDirectory() as folder:
        merged = Path(folder) / copy.name
        merged.write_text(json.dumps(config.data), encoding="utf-8")
        result = subprocess.run(  # noqa: S603 - o comando do `entry` do hook
            [executable, *command[1:], "-c", str(merged), "."], check=False
        )
    return result.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
