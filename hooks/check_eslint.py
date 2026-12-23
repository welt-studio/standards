#!/usr/bin/env python3
"""Hook `eslint-version`: o projeto roda o ESLint na versão do padrão.

A versão do `eslint`, do `@eslint/js` e do `typescript-eslint` é uma só, a dos `peerDependencies`
do `eslint/package.json` do `rev` declarado (README, "ESLint"): ela sobe aqui, numa versão do
standards, e chega a todos os projetos juntos. O hook lê o `pnpm-lock.yaml` do projeto, a versão
que de fato instala, seja qual for o lugar em que o projeto a pede (`catalog`, `package.json` de
cada pacote, `overrides`), e reprova a que divergir. Python stdlib, sem dependências.

Uso: `check_eslint.py [pasta]`, com a pasta do `pnpm-workspace.yaml` (relativa à raiz) quando ele
não está na raiz, como em `frontend/`.
"""

import json
import re
import sys
from pathlib import Path

from parsed import table
from sources import PACKAGE_JSON, PNPM_LOCKFILE
from sync_base import ROOT

HOOK = "eslint-version"
STANDARD = ROOT / "eslint" / PACKAGE_JSON
# Os que andam juntos com o ESLint; os plugins vêm dentro do pacote, em versão fixa.
PINNED = ("eslint", "@eslint/js", "typescript-eslint")
EXACT_VERSION = re.compile(r"\d+\.\d+\.\d+")
# Seção de primeiro nível do lockfile e, dentro de `packages`/`snapshots`, a chave de cada pacote
# instalado: `  eslint@10.16.0:`, `  '@eslint/js@10.0.1':`, ou com os peers,
# `  eslint@10.16.0(jiti@…)`.
SECTION = re.compile(r"^(?P<name>[A-Za-z]\w*):")
PACKAGE = re.compile(r"^  '?(?P<name>@?[^@\s'(]+)@(?P<version>[^\s'(:]+)")
INSTALLED = ("packages", "snapshots")


def declared_versions() -> dict[str, object]:
    """As versões do padrão: os `peerDependencies` do pacote ESLint deste repo, exatos (o
    `tests/test_check_eslint.py` reprova a faixa)."""
    peers = table(table(json.loads(STANDARD.read_text(encoding="utf-8"))).get("peerDependencies"))
    return {name: peers.get(name) for name in PINNED}


def installed_versions(lockfile: str) -> dict[str, set[str]]:
    """As versões de cada pacote de `PINNED` que o lockfile instala."""
    found: dict[str, set[str]] = {name: set() for name in PINNED}
    section = ""
    for line in lockfile.splitlines():
        top = SECTION.match(line)
        if top:
            section = top["name"]
            continue
        match = PACKAGE.match(line) if section in INSTALLED else None
        if match and match["name"] in found:
            found[match["name"]].add(match["version"])
    return found


def problems(lockfile: str, declared: dict[str, object]) -> list[str]:
    return [
        f"{name} {version} (o padrão é {declared[name]})"
        for name, versions in installed_versions(lockfile).items()
        for version in sorted(versions)
        if version != declared[name]
    ]


def main(args: list[str]) -> int:
    if len(args) > 1:
        sys.stderr.write("uso: check_eslint.py [pasta]\n")
        return 2
    lockfile = Path(*args) / PNPM_LOCKFILE
    if not lockfile.is_file():
        sys.stderr.write(f"{HOOK}: não existe: {lockfile}\n")
        return 1
    found = problems(lockfile.read_text(encoding="utf-8"), declared_versions())
    if found:
        sys.stderr.write(
            f"{HOOK}: {lockfile} instala o ESLint fora da versão do padrão (a versão sobe pelo "
            "`rev` do standards; peça a do padrão no `catalog` ou no `package.json`):\n"
        )
        sys.stderr.writelines(f"  - {item}\n" for item in found)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
