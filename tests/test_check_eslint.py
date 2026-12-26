"""Testes do hook `eslint-version` (`hooks/check_eslint.py`): `uv run pytest` na raiz deste repo."""

from pathlib import Path

import pytest

import check_eslint
from parsed import EXACT_VERSION

DECLARED: dict[str, object] = {
    "eslint": "10.16.0",
    "@eslint/js": "10.0.1",
    "typescript-eslint": "8.74.0",
}
# O formato do lockfile do pnpm: a chave do pacote em `packages`, e com os peers em `snapshots`.
LOCKFILE = """\
lockfile: '9.0'

importers:

  .:
    devDependencies:
      eslint:
        specifier: 'catalog:'
        version: 10.16.0(jiti@2.7.0)

packages:

  '@eslint/js@10.0.1':
    resolution: {integrity: sha512-x}

  eslint@10.16.0:
    resolution: {integrity: sha512-x}

  typescript-eslint@8.74.0:
    resolution: {integrity: sha512-x}

snapshots:

  '@eslint/js@10.0.1(eslint@10.16.0(jiti@2.7.0))': {}

  eslint@10.16.0(jiti@2.7.0):
    dependencies:
      minimatch: 11.0.9

  typescript-eslint@8.74.0(eslint@10.16.0(jiti@2.7.0))(typescript@6.0.3): {}
"""


def test_declared_versions_are_the_exact_peers() -> None:
    declared = check_eslint.declared_versions()
    assert set(declared) == set(check_eslint.PINNED)
    assert all(
        isinstance(version, str) and EXACT_VERSION.fullmatch(version)
        for version in declared.values()
    ), declared


def test_project_on_the_standard_passes() -> None:
    assert check_eslint.problems(LOCKFILE, DECLARED) == []


@pytest.mark.parametrize(
    ("old", "new", "found"),
    [
        ("eslint@10.16.0", "eslint@10.12.0", "eslint 10.12.0 (o padrão é 10.16.0)"),
        ("'@eslint/js@10.0.1", "'@eslint/js@10.0.0", "@eslint/js 10.0.0 (o padrão é 10.0.1)"),
        (
            "typescript-eslint@8.74.0:",
            "typescript-eslint@8.70.0:",
            "typescript-eslint 8.70.0 (o padrão é 8.74.0)",
        ),
    ],
)
def test_other_version_fails(old: str, new: str, found: str) -> None:
    assert found in check_eslint.problems(LOCKFILE.replace(old, new), DECLARED)


def test_second_version_next_to_the_standard_fails() -> None:
    text = LOCKFILE.replace(
        "\nsnapshots:", "\n  eslint@10.12.0:\n    resolution: {integrity: sha512-y}\n\nsnapshots:"
    )
    assert check_eslint.problems(text, DECLARED) == ["eslint 10.12.0 (o padrão é 10.16.0)"]


def test_other_packages_and_sections_are_ignored() -> None:
    # Nome parecido (`@typescript-eslint/utils`), dependência dentro de um pacote e o `importers`.
    text = LOCKFILE + "\n  '@typescript-eslint/utils@8.70.0': {}\n  eslint-plugin-x@1.0.0: {}\n"
    assert check_eslint.problems(text, DECLARED) == []
    importers = LOCKFILE.replace("version: 10.16.0(jiti", "version: 10.12.0(jiti")
    assert check_eslint.problems(importers, DECLARED) == []


def test_main_reads_the_folder(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pnpm-lock.yaml").write_text(LOCKFILE.replace("10.16.0", "10.12.0"), "utf-8")
    assert check_eslint.main([str(tmp_path)]) == 1
    assert "eslint 10.12.0" in capsys.readouterr().err


def test_main_without_lockfile_fails(tmp_path: Path) -> None:
    assert check_eslint.main([str(tmp_path)]) == 1
