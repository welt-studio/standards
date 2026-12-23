#!/usr/bin/env python3
"""Hook `audit`: a auditoria de dependências do projeto (a fonte de cada uma, pnpm audit, pip-audit
e cargo audit), no push e na CI, com a mesma regra nos dois.

O push já exige rede, e vulnerabilidade nova aparece sem o lockfile mudar: o hook roda em todo
push, no repo inteiro. As pastas vêm dos lockfiles versionados (`pnpm-lock.yaml`, `uv.lock`,
`Cargo.lock`), sem lista no projeto. A exceção é a do `.audit-exceptions.toml` da raiz, cada uma com
motivo e validade; vencida, reprova até alguém corrigir a dependência ou renovar com motivo novo
(PO, `2026-12-02`). A dependência de fonte fora do `audit/sources.toml` também reprova
(`sources.py`), com a exceção no `[[source]]` do mesmo arquivo. As regras estão no README, seção da
auditoria.

As versões do pip-audit e do cargo-audit são as do `audit/tools.toml` deste repo (a única
declaração). O `audit.yml` roda este script na versão do workflow, com `--setup` antes, para
preparar as ferramentas que o projeto usa. Python stdlib, sem dependências.
"""

import argparse
import datetime
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Iterable
from pathlib import Path

import sync_base
from parsed import Table, items, table
from repo import git_paths
from sources import (
    NPMRC,
    PNPM_LOCKFILE,
    WORKSPACE,
    approved_sources,
    cargo_sources,
    pnpm_sources,
    registry_problems,
    source_problems,
    uv_sources,
)

HOOK = "audit"
EXCEPTIONS = Path(".audit-exceptions.toml")
# As listas do arquivo, cada uma com a chave que diz o que ela aceita: a vulnerabilidade ou a fonte.
VULNERABILITY, SOURCE = "exception", "source"
SUBJECTS = {VULNERABILITY: "id", SOURCE: "url"}
TOOLS = sync_base.ROOT / "audit" / "tools.toml"
PNPM, PIP, CARGO = "pnpm", "pip", "cargo"
# O lockfile que diz que a pasta usa a ferramenta.
LOCKFILES = {PNPM: PNPM_LOCKFILE, PIP: "uv.lock", CARGO: "Cargo.lock"}
# Quem lê as fontes de cada lockfile.
SOURCES = {PNPM: pnpm_sources, PIP: uv_sources, CARGO: cargo_sources}
VERSION = re.compile(r"\d+(?:\.\d+)+")
# O `source` do `uv.lock` que é o próprio projeto (ou um membro do workspace): fica de fora pelo
# `--no-emit-project`, e não é dependência para auditar.
OWN_SOURCES = frozenset({"editable", "virtual"})


def tool_versions() -> dict[str, str]:
    """As versões do `audit/tools.toml`, que é deste repo: ilegível é bug daqui, e estoura."""
    data = tomllib.loads(TOOLS.read_text(encoding="utf-8"))
    return {name: value for name, value in data.items() if isinstance(value, str)}


def exception_error(entry: Table, subject: str, today: datetime.date) -> str | None:
    name = entry.get(subject) or "?"
    missing = [key for key in (subject, "tool", "reason", "expires") if not entry.get(key)]
    if missing:
        return f"{EXCEPTIONS}: {name}: missing {', '.join(missing)}"
    tool = entry["tool"]
    if not isinstance(tool, str) or tool not in LOCKFILES:
        return f"{EXCEPTIONS}: {name}: tool {tool!r} not in {', '.join(LOCKFILES)}"
    expires = entry["expires"]
    # A data pura: com hora (`2027-01-31T00:00:00Z`) o TOML dá um `datetime`, subclasse de `date`.
    if type(expires) is not datetime.date:
        return f"{EXCEPTIONS}: {name}: expires is a date (2027-01-31), without quotes or time"
    if expires < today:
        return f"{EXCEPTIONS}: {name}: expired on {expires} ({entry['reason']})"
    return None


def read_exceptions(today: datetime.date) -> tuple[dict[str, dict[str, list[str]]], list[str]]:
    """O que cada lista aceita por ferramenta (ids e URLs), e os erros: entrada sem motivo, sem
    validade, vencida ou de ferramenta que não existe."""
    accepted: dict[str, dict[str, list[str]]] = {
        kind: {tool: [] for tool in LOCKFILES} for kind in SUBJECTS
    }
    if not EXCEPTIONS.is_file():
        return accepted, []
    try:
        data = tomllib.loads(EXCEPTIONS.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        return accepted, [f"{EXCEPTIONS}: {error}"]
    errors: list[str] = []
    for kind, subject in SUBJECTS.items():
        for raw in items(data.get(kind)):
            entry = table(raw)
            if error := exception_error(entry, subject, today):
                errors.append(error)
            else:
                accepted[kind][str(entry["tool"])].append(str(entry[subject]))
    return accepted, errors


def versioned(names: Iterable[str]) -> list[Path] | None:
    """Os arquivos com esses nomes, em qualquer pasta, versionados e presentes no disco (o apagado e
    ainda não commitado fica de fora); `None` sem git."""
    wanted = frozenset(names)
    paths = git_paths(HOOK, ["ls-files", "-z", "--", *(f"*{name}" for name in wanted)])
    if paths is None:
        return None
    return sorted(
        Path(path) for path in paths if Path(path).name in wanted and Path(path).is_file()
    )


def lock_dirs() -> dict[str, list[Path]] | None:
    """As pastas de cada ferramenta, pelos lockfiles versionados; `None` sem git."""
    locks = versioned(LOCKFILES.values())
    if locks is None:
        return None
    return {
        tool: [lock.parent for lock in locks if lock.name == name]
        for tool, name in LOCKFILES.items()
    }


def check_sources(dirs: dict[str, list[Path]], accepted: dict[str, list[str]]) -> list[str]:
    """As dependências de fonte que nem o padrão nem o projeto aprovou, em todos os lockfiles."""
    allowed = {tool: [*urls, *accepted[tool]] for tool, urls in approved_sources().items()}
    problems = registry_problems(versioned([NPMRC, WORKSPACE]) or [], allowed[PNPM])
    for tool, folders in dirs.items():
        for folder in folders:
            problems += source_problems(folder / LOCKFILES[tool], SOURCES[tool], allowed[tool])
    return problems


def not_on_pypi(lock: Path) -> tuple[list[str], list[str]]:
    """Os pacotes do `uv.lock` fora do registry, que o pip-audit não resolve: todos (para o
    `--no-emit-package`) e os que são dependência de verdade (git, url, pasta), para o aviso."""
    data = tomllib.loads(lock.read_text(encoding="utf-8"))
    every, foreign = [], []
    for package in items(data.get("package")):
        entry = table(package)
        source = table(entry.get("source"))
        if "registry" in source or not isinstance(name := entry.get("name"), str):
            continue
        every.append(name)
        if not OWN_SOURCES.intersection(source):
            foreign.append(name)
    return sorted(every), sorted(foreign)


def run(label: str, command: list[str], folder: Path) -> str | None:
    """Roda o comando na pasta; o problema, quando ele reprova."""
    sys.stdout.write(f"{HOOK}: {label} ({folder})\n")
    sys.stdout.flush()
    ok = subprocess.run(command, cwd=folder, check=False).returncode == 0  # noqa: S603
    return None if ok else f"{label} failed in {folder}"


def ignore_args(flag: str, ignored: list[str]) -> list[str]:
    """A opção de cada exceção: `--ignore <id>`, uma vez por id."""
    return [arg for vulnerability in ignored for arg in (flag, vulnerability)]


def pnpm_audit(folder: Path, ignored: list[str]) -> str | None:
    pnpm = shutil.which(PNPM)
    if pnpm is None:
        return f"pnpm not found ({folder / LOCKFILES[PNPM]})"
    command = [pnpm, "audit", "--audit-level", "high", *ignore_args("--ignore", ignored)]
    return run("pnpm audit", command, folder)


def pip_audit(folder: Path, ignored: list[str], version: str) -> str | None:
    """O lock exportado, sem instalar: nada compila do source, e o projeto não entra. Todos os
    grupos e extras, o que roda na CI e no dev."""
    uv = shutil.which("uv")
    if uv is None:
        return f"uv not found ({folder / LOCKFILES[PIP]})"
    try:
        every, foreign = not_on_pypi(folder / LOCKFILES[PIP])
    except tomllib.TOMLDecodeError, UnicodeDecodeError:
        return f"pip-audit skipped in {folder}: unreadable {LOCKFILES[PIP]}"
    if foreign:
        sys.stdout.write(f"{HOOK}: not on PyPI, left out of pip-audit: {', '.join(foreign)}\n")
    with tempfile.TemporaryDirectory() as temporary:
        requirements = Path(temporary) / "requirements.txt"
        export = [uv, "export", "--frozen", "--all-groups", "--all-extras", "--no-emit-project"]
        export += ["--no-hashes", "--format", "requirements-txt", "-o", str(requirements)]
        for package in every:
            export += ["--no-emit-package", package]
        if problem := run("uv export", export, folder):
            return problem
        audit = [uv, "tool", "run", f"pip-audit@{version}", "--strict", "--disable-pip"]
        audit += ["--no-deps", "-r", str(requirements), *ignore_args("--ignore-vuln", ignored)]
        return run("pip-audit", audit, folder)


def cargo_audit_problem(cargo: str | None, version: str) -> str | None:
    """O cargo-audit da máquina na versão do padrão. Ele não sai no PyPI, e compilar leva minutos:
    o hook não instala, diz como."""
    install = f"cargo install cargo-audit --version {version} --locked"
    if cargo is None:
        return f"cargo not found (install Rust, then `{install}`)"
    result = subprocess.run(  # noqa: S603
        [cargo, "audit", "--version"], capture_output=True, text=True, check=False
    )
    found = VERSION.findall(result.stdout)
    if result.returncode != 0 or not found:
        return f"cargo-audit not installed: `{install}`"
    if found[-1] != version:
        return f"cargo-audit {found[-1]} instead of {version}: `{install}`"
    return None


def cargo_audit(folder: Path, ignored: list[str], cargo: str) -> str | None:
    """Também reprova crate retirado do registro (`--deny yanked`), que sem a opção só avisa."""
    command = [cargo, "audit", "--file", LOCKFILES[CARGO], "--deny", "yanked"]
    return run("cargo audit", [*command, *ignore_args("--ignore", ignored)], folder)


def audit(dirs: dict[str, list[Path]], ignored: dict[str, list[str]]) -> list[str]:
    """Todas as auditorias, cada uma mesmo depois de outra vermelha: o relatório mostra tudo que
    reprova de uma vez."""
    versions = tool_versions()
    problems = [pnpm_audit(folder, ignored[PNPM]) for folder in dirs[PNPM]]
    problems += [pip_audit(folder, ignored[PIP], versions["pip-audit"]) for folder in dirs[PIP]]
    if dirs[CARGO]:
        cargo = shutil.which(CARGO)
        missing = cargo_audit_problem(cargo, versions["cargo-audit"])
        # Sem cargo o `missing` já diz; o `is None` é o que o tipo do `cargo` precisa abaixo.
        if missing or cargo is None:
            problems.append(missing)
        else:
            problems += [cargo_audit(folder, ignored[CARGO], cargo) for folder in dirs[CARGO]]
    return [problem for problem in problems if problem]


def setup(dirs: dict[str, list[Path]]) -> None:
    """O que a CI prepara antes da auditoria (saída no formato do `$GITHUB_OUTPUT`, lida pelo
    `audit.yml`): a pasta do primeiro `pnpm-lock.yaml` (o pnpm do `devEngines` dela) e a versão do
    cargo-audit, se há `Cargo.lock`. O uv a CI tem sempre: é ele que roda este script."""
    versions = tool_versions()
    sys.stdout.write(f"pnpm-dir={dirs[PNPM][0] if dirs[PNPM] else ''}\n")
    sys.stdout.write(f"cargo-audit={versions['cargo-audit'] if dirs[CARGO] else ''}\n")


def report(problems: list[str]) -> int:
    sys.stderr.write(f"{HOOK}: the dependency audit failed:\n")
    sys.stderr.writelines(f"  - {problem}\n" for problem in problems)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="run_audit.py")
    parser.add_argument("--setup", action="store_true", help="print what the CI must install")
    args = parser.parse_args(argv)
    dirs = lock_dirs()
    if dirs is None:
        return 1
    if args.setup:
        setup(dirs)
        return 0
    accepted, errors = read_exceptions(datetime.datetime.now(tz=datetime.UTC).date())
    if errors:
        return report(errors)
    problems = check_sources(dirs, accepted[SOURCE]) + audit(dirs, accepted[VULNERABILITY])
    return report(problems) if problems else 0


if __name__ == "__main__":
    sys.exit(main())
