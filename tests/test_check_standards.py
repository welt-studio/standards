"""Testes do hook `standards-version` (`hooks/check_standards.py`): `uv run pytest` na raiz deste
repo."""

from pathlib import Path

import pytest

import check_standards
from gitrepo import git, write

CONFIG = """\
repos:
  - repo: https://github.com/welt-studio/standards
    rev: v7.0.0
    hooks:
      - id: ruff-base
      - id: pnpm-base
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v6.0.0
    hooks:
      - id: check-yaml
"""
PACKAGE = (
    '{"devDependencies": '
    '{"@welt-studio/eslint-config": "github:welt-studio/standards#%s&path:/eslint"}}'
)


def test_single_entry_passes() -> None:
    assert check_standards.config_problems(CONFIG) == ([], "v7.0.0")


def test_quoted_rev_passes() -> None:
    assert check_standards.config_problems(CONFIG.replace("rev: v7.0.0", "rev: 'v7.0.0'")) == (
        [],
        "v7.0.0",
    )


def test_second_entry_fails() -> None:
    second = "  - repo: https://github.com/welt-studio/standards\n    rev: v7.0.0\n    hooks:\n"
    found, version = check_standards.config_problems(CONFIG + second + "      - id: deptry\n")
    assert version is None
    assert found == [
        (
            ".pre-commit-config.yaml: uma entrada só do standards, com todos os hooks "
            "(hoje 2, em v7.0.0)"
        )
    ]


@pytest.mark.parametrize("rev", ["ruff-v2.2.0", "7.0.0", "main"])
def test_rev_outside_single_version_fails(rev: str) -> None:
    found, version = check_standards.config_problems(CONFIG.replace("v7.0.0", rev, 1))
    assert version is None
    assert found == [
        (
            f".pre-commit-config.yaml: `rev: {rev}` na versão única `vX.Y.Z` (a tag por pacote "
            "é da numeração antiga)"
        )
    ]


def test_rev_away_from_repo_fails() -> None:
    text = CONFIG.replace("    rev: v7.0.0\n    hooks:\n", "    hooks:\n", 1)
    found, version = check_standards.config_problems(text)
    assert version is None
    assert found == [".pre-commit-config.yaml: o `rev` na linha logo abaixo do `repo` do standards"]


def test_package_in_the_same_version_passes() -> None:
    assert check_standards.package_problems({"package.json": PACKAGE % "v7.0.0"}, "v7.0.0") == []


@pytest.mark.parametrize("ref", ["eslint-v6.1.1", "v6.9.0"])
def test_package_in_another_version_fails(ref: str) -> None:
    found = check_standards.package_problems({"apps/web/package.json": PACKAGE % ref}, "v7.0.0")
    assert found == [
        f"apps/web/package.json: `standards#{ref}` na versão do `rev` do pre-commit (v7.0.0)"
    ]


def test_hook_reads_versioned_manifests(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    git(tmp_path, "init", "-q")
    write(tmp_path / ".pre-commit-config.yaml", CONFIG)
    write(tmp_path / "package.json", PACKAGE % "v7.0.0")
    write(
        tmp_path / "frontend/pnpm-workspace.yaml",
        "catalog:\n  x: github:welt-studio/standards#v6.0.0&path:/x\n",
    )
    write(tmp_path / "docs/package.json.md", PACKAGE % "v1.0.0")
    write(
        tmp_path / ".github/workflows/ci.yml",
        "jobs:\n  a:\n    uses: welt-studio/standards/.github/workflows/audit.yml@v7.0.0\n",
    )
    git(tmp_path, "add", ".")
    monkeypatch.chdir(tmp_path)
    assert check_standards.main() == 1
    assert check_standards.manifest_paths() == [
        ".github/workflows/ci.yml",
        "frontend/pnpm-workspace.yaml",
        "package.json",
    ]


@pytest.mark.parametrize("ref", ["v7.0.0", "v6.0.0"])
def test_reusable_workflow_follows_the_rev(ref: str) -> None:
    text = f"    uses: welt-studio/standards/.github/workflows/audit.yml@{ref} # x\n"
    found = check_standards.package_problems({".github/workflows/ci.yml": text}, "v7.0.0")
    assert found == (
        []
        if ref == "v7.0.0"
        else [
            f".github/workflows/ci.yml: `standards#{ref}` na versão do `rev` do pre-commit (v7.0.0)"
        ]
    )
