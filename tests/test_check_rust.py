"""Testes do hook `rust-base` (`hooks/check_rust.py`): `uv run pytest` na raiz deste repo."""

import tomllib
from pathlib import Path

import pytest

import check_rust
import sync_base
from gitrepo import write
from parsed import Table, version_key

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


def crate(folder: Path, manifest: str) -> None:
    """Um crate que o `cargo metadata` aceita: o manifesto e um alvo."""
    write(folder / "Cargo.toml", manifest)
    write(folder / "src/lib.rs", "")


def test_hook_writes_the_copies_and_checks_lints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    crate(tmp_path / "app", CRATE.replace('name = "app"', 'name = "app"\npublish = false'))
    monkeypatch.chdir(tmp_path)
    assert check_rust.main(["app"]) == 1
    for name in (*check_rust.COPIES, check_rust.TOOLCHAIN):
        expected = sync_base.standard_copy(name)
        assert (tmp_path / "app" / sync_base.copy_name(name)).read_text(
            encoding="utf-8"
        ) == expected
        assert "`rust-base`" in expected
    assert check_rust.main(["app"]) == 0


MINIMUM = tomllib.loads(sync_base.standard_copy(check_rust.TOOLCHAIN))["toolchain"]["channel"]
MAJOR, MINOR, PATCH = version_key(MINIMUM)
ABOVE = f"{MAJOR}.{MINOR + 1}.0"
BELOW = f"{MAJOR}.{MINOR - 1}.{PATCH}"


def toolchain(channel: str) -> str:
    """O `rust-toolchain.toml` do padrão com o `channel` dado."""
    standard = sync_base.standard_copy(check_rust.TOOLCHAIN)
    return standard.replace(f'channel = "{MINIMUM}"', f'channel = "{channel}"')


@pytest.mark.parametrize(
    "channel",
    [MINIMUM, f"{MAJOR}.{MINOR}.{PATCH + 1}", ABOVE, f"{MAJOR + 1}.0.0"],
)
def test_project_keeps_an_exact_version_from_the_minimum_up(channel: str) -> None:
    text = toolchain(channel)
    assert f'channel = "{channel}"' in text
    assert check_rust.toolchain_copy(text) == text


@pytest.mark.parametrize(
    "current",
    [
        *(toolchain(channel) for channel in (BELOW, "stable", f"{MAJOR}.{MINOR + 1}", "nightly")),
        "",
        "[toolchain\n",
        "[toolchain]\nchannel = 1\n",
    ],
)
def test_channel_missing_below_the_minimum_or_not_exact_becomes_the_minimum(current: str) -> None:
    assert check_rust.toolchain_copy(current) == toolchain(MINIMUM)


def test_versions_compare_as_numbers() -> None:
    assert version_key("1.100.0") > version_key("1.98.0")


def test_only_the_channel_belongs_to_the_project() -> None:
    changed = toolchain(ABOVE).replace('"minimal"', '"default"')
    assert check_rust.toolchain_copy(changed) == toolchain(ABOVE)


def test_shared_script_refuses_the_copy_with_a_project_value(tmp_path: Path) -> None:
    """Sozinho, o `sync_base.py` trocaria a versão do projeto pela mínima."""
    assert sync_base.main([check_rust.TOOLCHAIN, str(tmp_path)]) == 2
    assert list(tmp_path.iterdir()) == []


def test_hook_keeps_the_project_version_on_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    target = tmp_path / sync_base.copy_name(check_rust.TOOLCHAIN)
    write(target, toolchain(ABOVE))
    assert not check_rust.sync_toolchain(Path())
    write(target, toolchain(BELOW))
    assert check_rust.sync_toolchain(Path())
    assert target.read_text(encoding="utf-8") == sync_base.standard_copy(check_rust.TOOLCHAIN)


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


def test_hook_without_cargo_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    crate(tmp_path / "app", CRATE.replace('name = "app"', 'name = "app"\npublish = false'))
    monkeypatch.chdir(tmp_path)
    check_rust.main(["app"])
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    assert check_rust.main(["app"]) == 1


def test_hook_reports_what_cargo_rejects(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(tmp_path / "app/Cargo.toml", CRATE)
    monkeypatch.chdir(tmp_path)
    check_rust.main(["app"])
    assert check_rust.main(["app"]) == 1


def package(path: str, *, publish: list[str] | None, rust_version: str | None) -> Table:
    """Um pacote como o `cargo metadata` o descreve."""
    return {"manifest_path": path, "publish": publish, "rust_version": rust_version}


APP = package("app/Cargo.toml", publish=[], rust_version=None)
LIBRARY = package("lib/Cargo.toml", publish=None, rust_version="1.90")


def test_app_without_msrv_and_library_with_it_pass() -> None:
    assert check_rust.msrv_problems([APP, LIBRARY], {}, Path("Cargo.toml")) == []


def test_app_with_msrv_fails() -> None:
    app = package("app/Cargo.toml", publish=[], rust_version="1.96")
    assert check_rust.msrv_problems([app], {}, Path("Cargo.toml")) == [
        (
            "app/Cargo.toml: app (`publish = false`) sem `rust-version`: a versão do Rust é a do "
            "`rust-toolchain.toml`"
        )
    ]


@pytest.mark.parametrize("publish", [None, ["crates-io"]])
def test_published_crate_without_msrv_fails(publish: list[str] | None) -> None:
    library = package("lib/Cargo.toml", publish=publish, rust_version=None)
    assert check_rust.msrv_problems([library], {}, Path("Cargo.toml")) == [
        "lib/Cargo.toml: crate publicado declara `rust-version` (o MSRV de quem usa a biblioteca)"
    ]


def test_workspace_msrv_without_published_crate_fails() -> None:
    shared: Table = {"publish": False, "rust-version": "1.96"}
    assert check_rust.msrv_problems([APP], shared, Path("Cargo.toml")) == [
        "Cargo.toml: `[workspace.package]` `rust-version` sem crate publicado que o declare"
    ]
    assert check_rust.msrv_problems([APP, LIBRARY], shared, Path("Cargo.toml")) == []


def test_hook_reads_the_workspace_through_cargo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = WORKSPACE.replace(
        'members = ["crates/*"]', 'members = ["crates/*"]\nexclude = ["crates/old"]'
    )
    shared = "\n[workspace.package]\npublish = false\n"
    member = '[package]\nname = "{}"\npublish.workspace = true\n'
    crate(tmp_path / "ws", root + shared)
    (tmp_path / "ws/src/lib.rs").unlink()
    crate(tmp_path / "ws/crates/a", member.format("a"))
    crate(tmp_path / "ws/crates/old", member.format("old") + 'rust-version = "1.90"\n')
    crate(tmp_path / "tests/fixtures/x", '[package]\nname = "x"\n')
    monkeypatch.chdir(tmp_path)
    check_rust.main(["ws"])
    assert check_rust.main(["ws"]) == 0
    write(tmp_path / "ws/Cargo.toml", root + shared + 'rust-version = "1.96"\n')
    write(
        tmp_path / "ws/crates/a/Cargo.toml", member.format("a") + "rust-version.workspace = true\n"
    )
    assert check_rust.main(["ws"]) == 1
