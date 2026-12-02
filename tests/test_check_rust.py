"""Testes do hook `rust-base` (`hooks/check_rust.py`): `uv run pytest` na raiz deste repo."""

import tomllib
from pathlib import Path

import pytest

import check_rust
import sync_base
from gitrepo import write

STANDARD = tomllib.loads(check_rust.LINTS.read_text(encoding="utf-8"))
LINTS = """\
[rust]
unsafe_code = "deny"
missing_docs = "warn"

[rustdoc]
broken_intra_doc_links = "deny"
private_intra_doc_links = "deny"
redundant_explicit_links = "deny"

[clippy]
pedantic = { level = "warn", priority = -1 }
excessive_nesting = "forbid"
allow_attributes_without_reason = "warn"
"""
WORKSPACE = '[workspace]\nmembers = ["crates/*"]\n\n' + LINTS.replace("[", "[workspace.lints.")
CRATE = '[package]\nname = "app"\n\n' + LINTS.replace("[", "[lints.")


@pytest.mark.parametrize("text", [WORKSPACE, CRATE])
def test_manifest_with_the_standard_lints_passes(text: str) -> None:
    assert check_rust.lint_problems(tomllib.loads(text), STANDARD, Path("Cargo.toml")) == []


def test_workspace_reads_only_the_workspace_table() -> None:
    text = WORKSPACE.replace("[workspace.lints.", "[lints.")
    found = check_rust.lint_problems(tomllib.loads(text), STANDARD, Path("Cargo.toml"))
    assert len(found) == sum(len(group) for group in STANDARD.values())
    assert all("`[workspace.lints]`" in item for item in found)


@pytest.mark.parametrize(
    ("line", "lint"),
    [
        ('excessive_nesting = "forbid"', "clippy.excessive_nesting"),
        ('pedantic = { level = "warn", priority = -1 }', "clippy.pedantic"),
        ('unsafe_code = "deny"', "rust.unsafe_code"),
    ],
)
def test_weaker_or_missing_lint_fails(line: str, lint: str) -> None:
    for replacement in ("", line.split(" = ", maxsplit=1)[0] + ' = "allow"'):
        text = CRATE.replace(line, replacement)
        found = check_rust.lint_problems(tomllib.loads(text), STANDARD, Path("x/Cargo.toml"))
        assert len(found) == 1
        assert found[0].startswith(f"x/Cargo.toml: `[lints]` `{lint}` = ")


def test_hook_writes_the_copies_and_checks_lints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(tmp_path / "app/Cargo.toml", CRATE)
    monkeypatch.chdir(tmp_path)
    assert check_rust.main(["app"]) == 1
    for name in check_rust.COPIES:
        source, target, comment = sync_base.BASES[name]
        assert comment is not None
        expected = sync_base.header(name, source, comment)
        expected += (sync_base.ROOT / source).read_text(encoding="utf-8")
        assert (tmp_path / "app" / target).read_text(encoding="utf-8") == expected
        assert "`rust-base`" in expected
    assert check_rust.main(["app"]) == 0


def test_hook_without_manifest_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "app").mkdir()
    monkeypatch.chdir(tmp_path)
    check_rust.main(["app"])
    assert check_rust.main(["app"]) == 1


def test_hook_with_invalid_manifest_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(tmp_path / "Cargo.toml", "[lints\n")
    monkeypatch.chdir(tmp_path)
    check_rust.main(["."])
    assert check_rust.main(["."]) == 1


def test_hook_with_missing_folder_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert check_rust.main(["nope"]) == 1
    assert check_rust.main([]) == 2
