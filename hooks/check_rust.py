#!/usr/bin/env python3
"""Hook `rust-base`: o padrão Rust da Welt Studio na pasta do crate (ou do workspace).

As cópias (`rustfmt.toml`, `clippy.toml` e `rust-toolchain.toml` na pasta) são as do
`sync_base.py`, de `rust/` deste repo no `rev` declarado: nenhuma das três ferramentas herda config
de outro arquivo. No `rust-toolchain.toml`, o `channel` é do projeto: uma versão exata, da mínima do
padrão para cima; ausente, abaixo dela ou não exata, o hook escreve a mínima.

Os lints moram no `Cargo.toml`, que o Cargo não deixa herdar de fora: o hook confere que a tabela de
lints (`[workspace.lints]` num workspace, `[lints]` num crate só) tem cada lint de `rust/lints.toml`
com o mesmo valor. O projeto pode acrescentar lint, não afrouxar um do padrão.

E o MSRV (`rust-version`, a versão mínima do Rust) em cada pacote do workspace: o app
(`publish = false`) não declara, porque a versão do Rust dele é uma só, a do `rust-toolchain.toml`;
o crate publicado declara, porque é a promessa a quem usa a biblioteca com outro compilador. Os
pacotes vêm do `cargo metadata`: o próprio Cargo resolve os membros (inclusive a dependência por
`path` dentro do workspace), a herança do `[workspace.package]` e o `publish`. Por isso o hook
precisa do cargo no PATH. Python stdlib, sem dependências.

Uso: `check_rust.py <pasta>`, com a pasta (relativa à raiz) do `Cargo.toml` (`.` na raiz).
"""

import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import sync_base
from parsed import EXACT_VERSION, Table, items, table, version_key

COPIES = ("rustfmt", "clippy")
TOOLCHAIN = "rust-toolchain"
HOOK = sync_base.hook_id(COPIES[0])
LINTS = sync_base.ROOT / "rust" / "lints.toml"


def channel(text: str) -> str | None:
    """O `channel` de um `rust-toolchain.toml`; nenhum quando não é uma versão exata."""
    try:
        declared = table(tomllib.loads(text).get("toolchain")).get("channel")
    except tomllib.TOMLDecodeError:
        return None
    if isinstance(declared, str) and EXACT_VERSION.fullmatch(declared):
        return declared
    return None


def toolchain_copy(current: str) -> str:
    """O `rust-toolchain.toml` do padrão, com o `channel` do projeto quando ele vale."""
    standard = sync_base.standard_copy(TOOLCHAIN)
    minimum = channel(standard)
    if minimum is None:
        message = f"{sync_base.BASES[TOOLCHAIN][0]}: `channel` sem versão exata"
        raise ValueError(message)
    declared = channel(current)
    if declared is None or version_key(declared) < version_key(minimum):
        return standard
    return standard.replace(f'channel = "{minimum}"', f'channel = "{declared}"')


def sync_toolchain(folder: Path) -> bool:
    """Deixa o `rust-toolchain.toml` da pasta no padrão; diz se precisou escrever."""
    target = folder / sync_base.copy_name(TOOLCHAIN)
    current = target.read_text(encoding="utf-8") if target.exists() else ""
    return sync_base.sync(TOOLCHAIN, target, toolchain_copy(current))


def lint_table(manifest: Table) -> tuple[str, Table]:
    """A tabela de lints que vale para o projeto: a do workspace quando há um, senão a do crate."""
    if "workspace" in manifest:
        return "[workspace.lints]", table(table(manifest["workspace"]).get("lints"))
    return "[lints]", table(manifest.get("lints"))


def lint_problems(manifest: Table, standard: Table, path: Path) -> list[str]:
    """Cada lint do padrão que falta no `Cargo.toml`, ou que está com outro valor."""
    name, lints = lint_table(manifest)
    problems: list[str] = []
    for group, expected in standard.items():
        current = table(lints.get(group))
        for lint, value in table(expected).items():
            if current.get(lint) != value:
                problems.append(f"{path}: `{name}` `{group}.{lint}` = {value!r}")
    return problems


def workspace_packages(manifest_path: Path) -> list[Table] | None:
    """Os pacotes do workspace, já resolvidos pelo `cargo metadata --no-deps` (`None`, com o motivo
    no stderr, sem cargo ou quando ele falha)."""
    cargo = shutil.which("cargo")
    if cargo is None:
        sys.stderr.write(
            f"{HOOK}: cargo não encontrado (o MSRV é conferido pelo `cargo metadata`)\n"
        )
        return None
    command = ["metadata", "--no-deps", "--format-version", "1", "--manifest-path"]
    result = subprocess.run(  # noqa: S603 - o cargo do PATH, com argumentos do hook
        [cargo, *command, str(manifest_path)], capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        sys.stderr.write(f"{HOOK}: cargo metadata falhou: {result.stderr.strip()}\n")
        return None
    return [table(package) for package in items(table(json.loads(result.stdout)).get("packages"))]


def msrv_problems(packages: list[Table], shared: Table, root: Path) -> list[str]:
    """O `rust-version` declarado em app ou que falta em crate publicado, nos pacotes do `cargo
    metadata` (`publish` nulo é qualquer registro; `[]`, nenhum). `shared` é o
    `[workspace.package]` do `Cargo.toml` em `root`: o `rust-version` dele sem crate publicado que o
    declare também reprova."""
    problems: list[str] = []
    declared_by_published = False
    for package in sorted(packages, key=lambda package: str(package.get("manifest_path"))):
        path = Path(os.path.relpath(str(package.get("manifest_path"))))
        publish = package.get("publish")
        published = publish is None or bool(items(publish))
        declared = package.get("rust_version") is not None
        declared_by_published |= published and declared
        if published and not declared:
            problems.append(
                f"{path}: crate publicado declara `rust-version` (o MSRV de quem usa a biblioteca)"
            )
        elif declared and not published:
            problems.append(
                f"{path}: app (`publish = false`) sem `rust-version`: a versão do Rust é a do "
                "`rust-toolchain.toml`"
            )
    if "rust-version" in shared and not declared_by_published:
        problems.append(
            f"{root}: `[workspace.package]` `rust-version` sem crate publicado que o declare"
        )
    return problems


def main(args: list[str]) -> int:
    if len(args) != 1:
        sys.stderr.write("uso: check_rust.py <pasta>\n")
        return 2
    synced = [sync_base.main([copy, *args]) for copy in COPIES]
    folder = Path(args[0])
    if not folder.is_dir():
        return max(synced)
    synced.append(int(sync_toolchain(folder)))
    manifest_path = folder / "Cargo.toml"
    try:
        manifest = tomllib.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        sys.stderr.write(f"{HOOK}: não existe: {manifest_path}\n")
        return 1
    except tomllib.TOMLDecodeError as error:
        sys.stderr.write(f"{HOOK}: {manifest_path} não é TOML válido: {error}\n")
        return 1
    standard = tomllib.loads(LINTS.read_text(encoding="utf-8"))
    found = lint_problems(manifest, standard, manifest_path)
    if found:
        sys.stderr.write(f"{HOOK}: lints fora do padrão Rust da Welt Studio (rust/lints.toml):\n")
        sys.stderr.writelines(f"  - falta {item}\n" for item in found)
    packages = workspace_packages(manifest_path)
    if packages is None:
        return 1
    shared = table(table(manifest.get("workspace")).get("package"))
    msrv = msrv_problems(packages, shared, manifest_path)
    if msrv:
        sys.stderr.write(f"{HOOK}: MSRV fora do padrão Rust da Welt Studio:\n")
        sys.stderr.writelines(f"  - {item}\n" for item in msrv)
    return 1 if found or msrv or any(synced) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
