#!/usr/bin/env python3
"""Hook `rust-base`: o padrão Rust da Welt Studio na pasta do crate (ou do workspace).

As cópias (`rustfmt.toml`, `clippy.toml` e `rust-toolchain.toml` na pasta) são as do
`sync_base.py`, de `rust/` deste repo no `rev` declarado: nenhuma das três ferramentas herda config
de outro arquivo. Os lints moram no `Cargo.toml`, que o Cargo não deixa herdar de fora: o hook
confere que a tabela de lints (`[workspace.lints]` num workspace, `[lints]` num crate só) tem cada
lint de `rust/lints.toml` com o mesmo valor. O projeto pode acrescentar lint, não afrouxar um do
padrão. Python stdlib, sem dependências.

Uso: `check_rust.py <pasta>`, com a pasta (relativa à raiz) do `Cargo.toml` (`.` na raiz).
"""

import sys
import tomllib
from pathlib import Path

import sync_base
from parsed import Table, table

COPIES = ("rustfmt", "clippy", "rust-toolchain")
HOOK = sync_base.hook_id(COPIES[0])
LINTS = sync_base.ROOT / "rust" / "lints.toml"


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


def main(args: list[str]) -> int:
    if len(args) != 1:
        sys.stderr.write("uso: check_rust.py <pasta>\n")
        return 2
    synced = [sync_base.main([copy, *args]) for copy in COPIES]
    folder = Path(args[0])
    if not folder.is_dir():
        return max(synced)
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
    return 1 if found or any(synced) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
