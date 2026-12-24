"""Testes do hook `pnpm-base` (`hooks/check_pnpm.py`): `uv run pytest` na raiz deste repo."""

import json
from pathlib import Path

import pytest

import check_pnpm
from gitrepo import git, write
from parsed import Table

WORKSPACE = """\
packages:
  - apps/*

# Nenhum script de instalação de dependência roda.
strictDepBuilds: false # só avisa
trustPolicy: no-downgrade

catalog:
  vitest: 5.0.5
"""
LOCKFILE = """\
---
lockfileVersion: '9.0'

importers:

  .:
    configDependencies: {}
---
lockfileVersion: '9.0'

importers:

  .: {}

  packages/ui:
    dependencies:
      vitest:
        specifier: 'catalog:'
        version: 5.0.5

packages:

  vitest@5.0.5: {}
"""
NAMED_CATALOG = WORKSPACE.replace("catalog:\n", "catalogs:\n  test:\n  ")
MANAGER: Table = {"name": "pnpm", "version": "12.14.0", "onFail": "download"}
PACKAGE: Table = {"devEngines": {"packageManager": MANAGER}}


def test_complete_project_passes() -> None:
    assert check_pnpm.workspace_problems(WORKSPACE) == []
    assert check_pnpm.package_problems(PACKAGE) == []


@pytest.mark.parametrize("value", ["true", ""])
def test_strict_dep_builds_must_be_false(value: str) -> None:
    text = WORKSPACE.replace("strictDepBuilds: false # só avisa", f"strictDepBuilds: {value}")
    assert check_pnpm.workspace_problems(text) == ["pnpm-workspace.yaml: `strictDepBuilds: false`"]


def test_missing_strict_dep_builds_fails() -> None:
    text = WORKSPACE.replace("strictDepBuilds: false # só avisa\n", "")
    assert check_pnpm.workspace_problems(text) == ["pnpm-workspace.yaml: `strictDepBuilds: false`"]


@pytest.mark.parametrize(
    "block",
    [
        "allowBuilds:\n  esbuild: false\n",
        "allowBuilds:\n  unrs-resolver: set this to true or false\n",
        "onlyBuiltDependencies:\n  - esbuild\n",
        "dangerouslyAllowAllBuilds: true\n",
        "ignoreScripts: true\n",
        "trustPolicyIgnoreAfter: 43200\n",
        "sharedWorkspaceLockfile: false\n",
        "trustLockfile: true\n",
        '"trustLockfile": true\n',
        "trustLockfile : true\n",
    ],
)
def test_replaced_settings_fail(block: str) -> None:
    found = check_pnpm.workspace_problems(WORKSPACE + block)
    assert len(found) == 1
    assert block.split(":", maxsplit=1)[0].strip('" ') in found[0]


@pytest.mark.parametrize("value", ["", "trustPolicy: off\n"])
def test_trust_policy_must_be_no_downgrade(value: str) -> None:
    text = WORKSPACE.replace("trustPolicy: no-downgrade\n", value)
    assert check_pnpm.workspace_problems(text) == [
        "pnpm-workspace.yaml: `trustPolicy: no-downgrade`"
    ]


@pytest.mark.parametrize("line", ['trustPolicy: "no-downgrade"', "'trustPolicy': no-downgrade"])
def test_quoted_trust_policy_passes(line: str) -> None:
    text = WORKSPACE.replace("trustPolicy: no-downgrade", line)
    assert check_pnpm.workspace_problems(text) == []


@pytest.mark.parametrize("key", ["trustPolicyExclude", '"trustPolicyExclude"'])
def test_trust_exceptions_need_the_reason(key: str) -> None:
    text = f"{WORKSPACE}{key}:\n  # motivo\n  - reselect@5.1.1\n  - semver@6.3.1\n"
    assert check_pnpm.workspace_problems(text) == [
        "pnpm-workspace.yaml: `trustPolicyExclude`: the reason in a comment: - semver@6.3.1"
    ]


def test_trust_exceptions_of_an_exact_version_pass() -> None:
    text = (
        "trustPolicyExclude:\n  - reselect@5.1.1 # sai na 5.2.0\n"
        '  # motivo\n  - "@scope/lib@1.0.0-rc.1"\nhoist: true\n'
    )
    assert check_pnpm.workspace_problems(WORKSPACE + text) == []


@pytest.mark.parametrize(
    "entry",
    [
        "\n  - reselect",
        "\n  - '@scope/lib'",
        "\n  - reselect@^5.1.1",
        "\n  - reselect@5.1.1 || 5.1.2",
        "\n- reselect",
        " [reselect]",
    ],
)
def test_trust_exceptions_must_be_one_exact_version(entry: str) -> None:
    found = check_pnpm.workspace_problems(f"{WORKSPACE}trustPolicyExclude:{entry}\n")
    assert len(found) == 1
    assert "trustPolicyExclude" in found[0]


def test_nested_key_is_not_top_level() -> None:
    text = WORKSPACE + "overrides:\n  allowBuilds: x\n"
    assert check_pnpm.workspace_problems(text) == []


@pytest.mark.parametrize(
    "package",
    [
        {},
        {"devEngines": {"runtime": {"name": "node"}}},
        {"devEngines": {"packageManager": {"name": "pnpm"}}},
        {"devEngines": {"packageManager": {**MANAGER, "name": "npm"}}},
        # `error` só recusaria o pnpm de outra versão; o `download` o troca pelo do projeto.
        {"devEngines": {"packageManager": {**MANAGER, "onFail": "error"}}},
        {"devEngines": {"packageManager": {**MANAGER, "onFail": "warn"}}},
        # Sem versão, o `pnpm/setup` recusa o projeto; com faixa, cada máquina usaria uma.
        {"devEngines": {"packageManager": {"name": "pnpm", "onFail": "download"}}},
        {"devEngines": {"packageManager": {**MANAGER, "version": "^12.14.0"}}},
        {"devEngines": {"packageManager": {**MANAGER, "version": 12}}},
    ],
)
def test_package_manager_must_be_pnpm_exact_with_download(package: Table) -> None:
    found = check_pnpm.package_problems(package)
    assert len(found) == 1
    assert "devEngines.packageManager" in found[0]


@pytest.mark.parametrize("manager", ["pnpm@12.14.0", "pnpm@12.14.0+sha512.ab"])
def test_second_version_declaration_fails(manager: str) -> None:
    found = check_pnpm.package_problems({**PACKAGE, "packageManager": manager})
    assert len(found) == 1
    assert "sem `packageManager`" in found[0]


def test_main_reads_the_folder(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pnpm-workspace.yaml").write_text(
        WORKSPACE + "ignoreScripts: true\n", encoding="utf-8"
    )
    (tmp_path / "package.json").write_text(json.dumps(PACKAGE), encoding="utf-8")
    assert check_pnpm.main([str(tmp_path)]) == 1
    assert "ignoreScripts" in capsys.readouterr().err


def test_main_passes_on_complete_folder(monorepo: Path) -> None:
    assert check_pnpm.main([str(monorepo)]) == 0


@pytest.fixture
def monorepo(tmp_path: Path) -> Path:
    write(tmp_path / "pnpm-workspace.yaml", WORKSPACE)
    write(tmp_path / "pnpm-lock.yaml", LOCKFILE)
    write(tmp_path / "package.json", json.dumps(PACKAGE))
    return tmp_path


def write_ui(folder: Path, section: str, spec: str) -> None:
    write(folder / "packages/ui/package.json", json.dumps({section: {"vitest": spec, "zod": "^4"}}))


def test_workspace_members_come_from_both_lockfile_documents() -> None:
    assert check_pnpm.workspace_members(LOCKFILE) == [".", "packages/ui"]


@pytest.mark.parametrize(
    "catalog",
    [
        "catalog:\n  # motivo\n\n  vitest: 5.0.5 # motivo\n",
        'catalog:\n  "vitest": 5.0.5\n',
        '"catalog":\n  vitest: 5.0.5\n',
        "catalog :\n  vitest: 5.0.5\n",
        "catalogs:\n  legacy:\n    react: ^18\n  next:\n    vitest: 6.0.0\nhoist: true\n",
        "catalog: {}\n'catalogs':\n  next:\n    vitest: 6.0.0\n",
    ],
)
def test_every_form_of_the_catalog_is_read(monorepo: Path, catalog: str) -> None:
    write(monorepo / "pnpm-workspace.yaml", catalog)
    write_ui(monorepo, "dependencies", "^5.0.0")
    assert len(check_pnpm.catalog_problems(monorepo)) == 1


@pytest.mark.parametrize("section", check_pnpm.DEPENDENCY_SECTIONS)
def test_catalog_package_with_its_own_range_fails(
    monorepo: Path, section: str, capsys: pytest.CaptureFixture[str]
) -> None:
    write_ui(monorepo, section, "^5.0.0")
    assert check_pnpm.main([str(monorepo)]) == 1
    err = capsys.readouterr().err
    assert f'packages/ui/package.json: `{section}`: "vitest": "catalog:", not "^5.0.0"' in err
    assert "zod" not in err


@pytest.mark.parametrize("spec", ["catalog:", "catalog:legacy"])
def test_catalog_package_from_the_catalog_passes(monorepo: Path, spec: str) -> None:
    write_ui(monorepo, "peerDependencies", spec)
    assert check_pnpm.main([str(monorepo)]) == 0


def test_root_package_follows_the_catalog(monorepo: Path) -> None:
    write(
        monorepo / "package.json", json.dumps({**PACKAGE, "devDependencies": {"vitest": "5.0.5"}})
    )
    assert len(check_pnpm.catalog_problems(monorepo)) == 1


def test_package_outside_the_workspace_is_not_checked(monorepo: Path) -> None:
    write(
        monorepo / "test/fixture/package.json",
        json.dumps({"dependencies": {"vitest": "^4.0.0"}}),
    )
    assert check_pnpm.main([str(monorepo)]) == 0


@pytest.mark.parametrize(
    "catalog",
    [
        "catalog: { vitest: 5.0.5 }\n",
        "catalogs: { next: { vitest: 6.0.0 } }\n",
        "catalogs:\n  next: { vitest: 6.0.0 }\n",
    ],
)
def test_inline_catalog_fails(monorepo: Path, catalog: str) -> None:
    write(monorepo / "pnpm-workspace.yaml", catalog)
    found = check_pnpm.catalog_problems(monorepo)
    assert len(found) == 1
    assert "one catalog package per line" in found[0]


def test_package_removed_from_the_folder_is_skipped(monorepo: Path) -> None:
    assert not (monorepo / "packages/ui").exists()
    assert check_pnpm.catalog_problems(monorepo) == []


def test_catalog_without_the_lockfile_fails(monorepo: Path) -> None:
    (monorepo / "pnpm-lock.yaml").unlink()
    found = check_pnpm.catalog_problems(monorepo)
    assert len(found) == 1
    assert "pnpm-lock.yaml: missing" in found[0]


def test_invalid_workspace_package_is_reported(
    monorepo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(monorepo / "packages/ui/package.json", "{")
    assert check_pnpm.main([str(monorepo)]) == 1
    assert "packages/ui/package.json: not valid JSON" in capsys.readouterr().err


@pytest.mark.parametrize(
    "start",
    [
        "# Política.\n",
        "\n  # Política.\n",
        "---\n# Política.\n",
        "--- # Política.\n",
        "\ufeff# Política.\n",
    ],
)
@pytest.mark.parametrize("catalog", ["catalog", "catalogs"])
def test_comment_above_the_first_key_fails_with_a_catalog(
    monorepo: Path, capsys: pytest.CaptureFixture[str], start: str, catalog: str
) -> None:
    text = WORKSPACE if catalog == "catalog" else NAMED_CATALOG
    write(monorepo / "pnpm-workspace.yaml", start + text)
    assert check_pnpm.main([str(monorepo)]) == 1
    assert "move it below the first key: # Política." in capsys.readouterr().err


@pytest.mark.parametrize(
    "text",
    ["# Política.\n" + WORKSPACE.split("catalog:", maxsplit=1)[0], "---\n" + WORKSPACE],
    ids=["without a catalog", "document marker"],
)
def test_other_starts_of_the_workspace_pass(tmp_path: Path, text: str) -> None:
    workspace = tmp_path / "pnpm-workspace.yaml"
    write(workspace, text)
    assert check_pnpm.leading_comment_problems(workspace) == []


def test_main_without_files_fails(tmp_path: Path) -> None:
    assert check_pnpm.main([str(tmp_path)]) == 1


def test_main_reports_invalid_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pnpm-workspace.yaml").write_text(WORKSPACE, encoding="utf-8")
    (tmp_path / "package.json").write_text('{"devEngines": }', encoding="utf-8")
    assert check_pnpm.main([str(tmp_path)]) == 1
    assert "não é JSON válido" in capsys.readouterr().err


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Projeto no padrão: o workspace em `web/`, com o Dockerfile na versão do pnpm dele."""
    write(tmp_path / "web/pnpm-workspace.yaml", WORKSPACE)
    write(tmp_path / "web/package.json", json.dumps(PACKAGE))
    write(tmp_path / "web/pnpm-lock.yaml", LOCKFILE)
    write(tmp_path / "web/Dockerfile", "FROM ghcr.io/pnpm/pnpm:12.14.0 AS deps\nRUN pnpm i\n")
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", ".")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_pnpm_image_on_the_project_version_passes(project: Path) -> None:
    assert check_pnpm.main(["web"]) == 0


@pytest.mark.parametrize(
    "line",
    [
        "FROM ghcr.io/pnpm/pnpm:12.14.0-alpine",
        "COPY --from=ghcr.io/pnpm/pnpm:12.14.0@sha256:abc /pnpm /usr/local/bin/pnpm",
        "FROM node:24-slim",
    ],
)
def test_other_forms_pass(project: Path, line: str) -> None:
    write(project / "web/Dockerfile", f"{line}\n")
    assert check_pnpm.main(["web"]) == 0


@pytest.mark.parametrize(
    ("line", "found"),
    [
        ("FROM ghcr.io/pnpm/pnpm:12.13.0", "diverge"),
        ("FROM ghcr.io/pnpm/pnpm:${PNPM_VERSION}", "por variável"),
        ("FROM ghcr.io/pnpm/pnpm AS deps", "sem tag"),
    ],
)
def test_pnpm_image_off_the_project_version_fails(
    project: Path, line: str, found: str, capsys: pytest.CaptureFixture[str]
) -> None:
    write(project / "web/Dockerfile", f"{line}\n")
    assert check_pnpm.main(["web"]) == 1
    err = capsys.readouterr().err
    assert "web/Dockerfile:1:" in err
    assert found in err


def test_pnpm_image_without_a_version_reports_only_the_package(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(project / "web/package.json", json.dumps({"devEngines": {"packageManager": {}}}))
    assert check_pnpm.main(["web"]) == 1
    err = capsys.readouterr().err
    assert "devEngines.packageManager" in err
    assert "Dockerfile" not in err
