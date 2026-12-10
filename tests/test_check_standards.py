"""Testes do hook `standards-version` (`hooks/check_standards.py`): `uv run pytest` na raiz deste
repo."""

import re
from pathlib import Path

import pytest

import check_standards
import sync_base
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
    assert check_standards.main([]) == 1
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


INSTALL = "default_install_hook_types: [pre-commit, commit-msg, pre-push]\n"
MINIMAL = (
    INSTALL
    + """\
repos:
  - repo: https://github.com/welt-studio/standards
    rev: v9.0.0
    hooks:
      - id: standards-version
      - id: jscpd-base
      - id: jscpd
      - id: audit
"""
)
# A config com os obrigatórios e mais: um comentário no item e um repo local depois.
REQUIRED = MINIMAL.replace("      - id: jscpd-base\n", "      - id: jscpd-base # a cópia\n") + (
    "  - repo: local\n    hooks:\n      - id: knip\n        entry: pnpm run knip\n"
)


def test_required_hooks_pass() -> None:
    assert check_standards.hook_problems(REQUIRED) == []


@pytest.mark.parametrize("hook", check_standards.REQUIRED_HOOKS)
def test_missing_required_hook_fails(hook: str) -> None:
    text = REQUIRED.replace(f"      - id: {hook}\n", "      - id: ruff-base\n", 1)
    text = text.replace(f"      - id: {hook} # a cópia\n", "      - id: ruff-base\n", 1)
    assert check_standards.hook_problems(text) == [
        f".pre-commit-config.yaml: required hook `{hook}` missing from the standards entry"
    ]


@pytest.mark.parametrize(
    "key",
    [
        "entry: 'true'",
        "exclude: .*",
        "stages: [manual]",
        "files: ^x$",
        "args: [--threshold, '100']",
        "name: Duplicação",
    ],
)
def test_required_hook_with_own_key_fails(key: str) -> None:
    text = REQUIRED.replace("      - id: jscpd\n", f"      - id: jscpd\n        {key}\n", 1)
    name = key.split(":", maxsplit=1)[0]
    assert check_standards.hook_problems(text) == [
        (
            f".pre-commit-config.yaml: required hook `jscpd` takes no key besides `id` "
            f"(found: `{name}`)"
        )
    ]


def test_required_hook_outside_the_entry_fails() -> None:
    text = REQUIRED + "      - id: jscpd\n        entry: pnpm exec jscpd .\n"
    assert check_standards.hook_problems(text) == [
        (
            ".pre-commit-config.yaml: required hook `jscpd` declared outside the standards "
            "entry (use the published one)"
        )
    ]


def test_hooks_of_another_repo_do_not_count_as_the_standards() -> None:
    text = REQUIRED.replace("      - id: jscpd\n", "", 1)
    text += "      - id: jscpd\n"
    assert check_standards.hook_problems(text) == [
        ".pre-commit-config.yaml: required hook `jscpd` missing from the standards entry",
        (
            ".pre-commit-config.yaml: required hook `jscpd` declared outside the standards "
            "entry (use the published one)"
        ),
    ]


def test_config_without_the_standards_fails() -> None:
    assert check_standards.hook_problems("repos:\n  - repo: local\n    hooks: []\n") == [
        (
            ".pre-commit-config.yaml: no standards entry "
            "(`repo: https://github.com/welt-studio/standards`)"
        )
    ]


@pytest.mark.parametrize(
    ("skip", "skipped"), [("", []), ("rust-clippy", []), ("x, jscpd", ["jscpd"])]
)
def test_required_hook_cannot_be_skipped(skip: str, skipped: list[str]) -> None:
    assert check_standards.skip_problems(skip) == [
        f"`skip`: required hook `{hook}` cannot be skipped" for hook in skipped
    ]


def test_main_with_required_hooks_in_skip_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    git(tmp_path, "init", "-q")
    write(tmp_path / ".pre-commit-config.yaml", REQUIRED)
    git(tmp_path, "add", ".")
    monkeypatch.chdir(tmp_path)
    assert check_standards.main([]) == 0
    assert check_standards.main(["--skip", "jscpd-base"]) == 1
    assert "required hook `jscpd-base` cannot be skipped" in capsys.readouterr().err


def test_required_hooks_wait_for_the_single_entry() -> None:
    second = "  - repo: https://github.com/welt-studio/standards\n    rev: v9.0.0\n    hooks:\n"
    assert check_standards.hook_problems(REQUIRED + second + "      - id: deptry\n") == []


def test_config_with_only_the_standards_entry_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(tmp_path, "init", "-q")
    write(tmp_path / ".pre-commit-config.yaml", MINIMAL)
    git(tmp_path, "add", ".")
    monkeypatch.chdir(tmp_path)
    assert check_standards.main([]) == 0


@pytest.mark.parametrize("tail", ["ci:\n  autofix_prs: false\n", "exclude: ^vendor/\n"])
def test_top_level_keys_after_the_entry_are_not_hook_keys(tail: str) -> None:
    assert check_standards.hook_problems(MINIMAL + tail) == []


@pytest.mark.parametrize(
    "item",
    [
        "      - name: j\n        id: jscpd\n        entry: 'true'\n",
        "      - {id: jscpd, entry: 'true'}\n",
    ],
)
def test_required_hook_in_another_shape_outside_the_entry_fails(item: str) -> None:
    text = MINIMAL + "  - repo: local\n    hooks:\n" + item
    assert check_standards.hook_problems(text) == [
        (
            ".pre-commit-config.yaml: required hook `jscpd` declared outside the standards "
            "entry (use the published one)"
        )
    ]


def test_required_hook_in_flow_style_with_own_key_fails() -> None:
    text = MINIMAL.replace("      - id: jscpd\n", "      - {id: jscpd, stages: [manual]}\n")
    assert check_standards.hook_problems(text) == [
        ".pre-commit-config.yaml: required hook `jscpd` takes no key besides `id` (found: `stages`)"
    ]


@pytest.mark.parametrize(
    "hooks", ["      - name: sem id\n        entry: x\n", "    hooks: [{id: jscpd}]\n"]
)
def test_hook_without_readable_id_fails(hooks: str) -> None:
    head = "  - repo: local\n" + ("" if hooks.startswith("    hooks:") else "    hooks:\n")
    assert check_standards.hook_problems(MINIMAL + head + hooks) == [
        (
            ".pre-commit-config.yaml: hook item without a readable `id` (write it as "
            "`- id: <hook>`, in block style)"
        )
    ]


@pytest.mark.parametrize(
    ("stages", "fails"),
    [
        ("default_stages: [pre-commit]\n", False),
        ("default_stages: [commit, pre-push]\n", False),
        ("default_stages:\n  - pre-commit\n", False),
        ("default_stages: [manual]\n", True),
        ("default_stages:\n  - pre-push\n", True),
    ],
)
def test_default_stages_keep_the_commit(stages: str, fails: bool) -> None:
    expected = (
        [
            (
                ".pre-commit-config.yaml: `default_stages` without `pre-commit` takes the "
                "required hooks out of the commit and the CI"
            )
        ]
        if fails
        else []
    )
    assert check_standards.hook_problems(stages + MINIMAL) == expected


@pytest.mark.parametrize(
    ("installed", "fails"),
    [
        (INSTALL, False),
        ("default_install_hook_types:\n  - pre-commit\n  - 'pre-push'\n", False),
        ("default_install_hook_types: [pre-commit, commit-msg]\n", True),
        ("", True),
    ],
)
def test_the_push_hook_is_installed(installed: str, fails: bool) -> None:
    """Sem o `pre-push` no `default_install_hook_types`, o `pre-commit install` não instala o gancho
    em que o `audit` obrigatório roda."""
    text = MINIMAL.removeprefix(INSTALL)
    expected = (
        [
            (
                ".pre-commit-config.yaml: `default_install_hook_types` without `pre-push`: "
                "`pre-commit install` leaves out the hook where the required `audit` runs"
            )
        ]
        if fails
        else []
    )
    assert check_standards.hook_problems(installed + text) == expected


@pytest.mark.parametrize(
    ("workflow", "script"),
    [("standards.yml", "hooks/check_standards.py"), ("audit.yml", "hooks/run_audit.py")],
)
def test_workflow_runs_files_of_this_repo(workflow: str, script: str) -> None:
    """O workflow reutilizável roda o script e lê o `.python-version` deste repo (em `.standards`),
    na versão dele, e só cita o que existe aqui."""
    text = (sync_base.ROOT / ".github/workflows" / workflow).read_text(encoding="utf-8")
    paths = re.findall(r"\.standards/([\w./-]+)", text)
    assert script in paths
    assert [path for path in paths if not (sync_base.ROOT / path).is_file()] == []


def test_list_at_the_key_indent_is_read() -> None:
    """A lista de uma chave na indentação dela, como o `pre-commit sample-config` escreve."""
    text = (
        "default_install_hook_types:\n- pre-commit\n- pre-push\n"
        "default_stages:\n- pre-commit\nrepos:\n"
        "-   repo: https://github.com/welt-studio/standards\n    rev: v9.0.0\n    hooks:\n"
        "    -   id: standards-version\n    -   id: jscpd-base\n    -   id: jscpd\n"
        "    -   id: audit\n"
        "-   repo: local\n    hooks:\n    -   id: knip\n        entry: pnpm run knip\n"
    )
    assert check_standards.hook_problems(text) == []


def test_hash_inside_quotes_is_not_a_comment() -> None:
    text = MINIMAL.replace(
        "      - id: jscpd\n",
        '      - {id: jscpd, args: ["a #b"], entry: x} # comentário\n',
    )
    assert check_standards.hook_problems(text) == [
        (
            ".pre-commit-config.yaml: required hook `jscpd` takes no key besides `id` "
            "(found: `args`, `entry`)"
        )
    ]


def test_hooks_only_accepts_a_commit_rev_and_skips_the_manifests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O preflight troca o `rev` pelo commit do ref: só os hooks obrigatórios e a entrada única."""
    git(tmp_path, "init", "-q")
    write(tmp_path / ".pre-commit-config.yaml", MINIMAL.replace("v9.0.0", "0123abcd" * 5))
    write(tmp_path / "package.json", PACKAGE % ("0123abcd" * 5))
    git(tmp_path, "add", ".")
    monkeypatch.chdir(tmp_path)
    assert check_standards.main(["--hooks-only"]) == 0
    assert check_standards.main([]) == 1


@pytest.mark.parametrize(
    ("config", "expected"),
    [
        (
            REQUIRED.replace("      - id: jscpd\n", ""),
            "`jscpd`",
        ),
        (
            MINIMAL + "  - repo: https://github.com/welt-studio/standards\n    rev: x\n",
            "uma entrada só",
        ),
    ],
)
def test_hooks_only_still_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    config: str,
    expected: str,
) -> None:
    git(tmp_path, "init", "-q")
    write(tmp_path / ".pre-commit-config.yaml", config)
    git(tmp_path, "add", ".")
    monkeypatch.chdir(tmp_path)
    assert check_standards.main(["--hooks-only"]) == 1
    assert expected in capsys.readouterr().err


@pytest.mark.parametrize(
    "repo",
    [
        "  - repo: 'https://github.com/welt-studio/standards'\n",
        '  - repo: "https://github.com/welt-studio/standards"\n',
    ],
)
def test_quoted_standards_url_is_the_entry(repo: str) -> None:
    text = MINIMAL.replace("  - repo: https://github.com/welt-studio/standards\n", repo, 1)
    assert check_standards.hook_problems(text) == []
    assert check_standards.config_problems(text) == ([], "v9.0.0")


def test_crlf_config_is_read() -> None:
    text = MINIMAL.replace("\n", "\r\n")
    assert check_standards.hook_problems(text) == []
    assert check_standards.config_problems(text) == ([], "v9.0.0")
