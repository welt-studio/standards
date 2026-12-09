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
(`jscpd:ignore-start — ADR-0013: ...`) e fecha com `jscpd:ignore-end` no mesmo arquivo. Só nos
arquivos que o jscpd lê: nas linguagens do `format` e fora do `ignore` (cópia e exceções).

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
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import sync_base
from globs import matches
from repo import git_paths

HOOK = sync_base.JSCPD
BASE_HOOK = sync_base.hook_id(HOOK)
EXCEPTIONS = Path(".jscpd-exceptions.toml")
EXCEPTION_KEYS = frozenset({"path", "reason"})
# Uma pasta, com pelo menos um segmento de nome: `**/**` ou `*/**` calariam o repo inteiro.
FOLDER = re.compile(r"(?!/)(?!.*\.\.)(?=.*[^*/])[^\s]+/\*\*")
START = "jscpd:ignore-start"
END = "jscpd:ignore-end"
# O marcador vale num comentário (`//`, `#`, `/*`, `*`, `<!--`), no começo da linha ou no fim dela,
# depois do código: é onde o jscpd o lê. O sinal de comentário vem no começo ou depois de espaço; o
# nome citado num texto (nesta docstring, numa string `"// jscpd:..."`) não cala nada.
COMMENT = r"(?:^|\s)(?://|#|/\*|\*|<!--)\s*"
START_LINE = re.compile(COMMENT + re.escape(START))
END_LINE = re.compile(COMMENT + re.escape(END))
# O motivo vem depois do marcador, separado por travessão, hífen duplo ou dois-pontos.
START_WITH_REASON = re.compile(COMMENT + re.escape(START) + r"\s*(?:—|--|:)\s*\S")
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
    """A config com que o jscpd roda: a cópia, com as exceções no fim do `ignore`."""

    data: dict[str, object]
    formats: list[str]
    ignore: list[str]

    def checked(self, path: str) -> bool:
        """O arquivo está na conta do jscpd: numa linguagem do `format` e fora do `ignore`."""
        extensions = tuple(ext for name in self.formats for ext in FORMAT_EXTENSIONS.get(name, ()))
        return path.endswith(extensions) and not any(
            matches(PurePosixPath(path), pattern) for pattern in self.ignore
        )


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
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        return None
    return [item for item in value if isinstance(item, str)]


def read_config(copy: Path, exceptions: list[str]) -> tuple[Config | None, list[str]]:
    """A cópia com as exceções no `ignore`. A cópia ilegível ou fora da forma reprova, em vez de o
    jscpd rodar com outra régua (o hook `jscpd-base` a restaura)."""
    try:
        base = json.loads(copy.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        return None, [f"{copy}: {error} (hook `{BASE_HOOK}` restores it)"]
    if not isinstance(base, dict):
        return None, [f"{copy}: not a JSON object (hook `{BASE_HOOK}` restores it)"]
    formats, ignore = strings(base.get("format")), strings(base.get("ignore"))
    if formats is None or ignore is None:
        return None, [f"{copy}: format and ignore must be lists (hook `{BASE_HOOK}` restores it)"]
    ignore = [*ignore, *exceptions]
    return Config({**base, "ignore": ignore}, formats, ignore), []


def marker_errors(path: str, text: str) -> list[str]:
    """Marcador sem motivo, aberto sem fechar ou fechado sem abrir."""
    errors: list[str] = []
    open_line: int | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        if START_LINE.search(line):
            if not START_WITH_REASON.search(line):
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
        if config.checked(path)
        for error in marker_errors(path, Path(path).read_text(encoding="utf-8", errors="replace"))
    ]


def main(command: list[str]) -> int:
    if not command:
        sys.stderr.write(f"{HOOK}: usage: run_jscpd.py uvx jscpd@<version>\n")
        return 2
    copy = Path(sync_base.copy_name(HOOK))
    if not copy.is_file():
        sys.stderr.write(f"{HOOK}: {copy} not found (hook `{BASE_HOOK}`)\n")
        return 1
    exceptions, errors = read_exceptions()
    config, config_errors = read_config(copy, exceptions)
    errors += config_errors
    if config is not None:
        markers = read_markers(config)
        if markers is None:
            return 1
        errors += markers
    if errors or config is None:
        sys.stderr.write("".join(f"{HOOK}: {error}\n" for error in errors))
        return 1
    executable = shutil.which(command[0])
    if executable is None:
        sys.stderr.write(f"{HOOK}: {command[0]} not found\n")
        return 1
    with tempfile.TemporaryDirectory() as folder:
        merged = Path(folder) / copy.name
        merged.write_text(json.dumps(config.data), encoding="utf-8")
        result = subprocess.run(  # noqa: S603 - o comando do `entry` do hook
            [executable, *command[1:], "-c", str(merged), "."], check=False
        )
    return result.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
