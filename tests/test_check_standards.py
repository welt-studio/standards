"""Testes do hook `standards-version` (`hooks/check_standards.py`): `uv run pytest` na raiz deste
repo."""

import json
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
    assert check_standards.hook_problems(REQUIRED, []) == []


@pytest.mark.parametrize("hook", check_standards.REQUIRED_HOOKS)
def test_missing_required_hook_fails(hook: str) -> None:
    text = REQUIRED.replace(f"      - id: {hook}\n", "      - id: ruff-base\n", 1)
    text = text.replace(f"      - id: {hook} # a cópia\n", "      - id: ruff-base\n", 1)
    assert check_standards.hook_problems(text, []) == [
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
    assert check_standards.hook_problems(text, []) == [
        (
            f".pre-commit-config.yaml: required hook `jscpd` takes no key besides `id` "
            f"(found: `{name}`)"
        )
    ]


def test_required_hook_outside_the_entry_fails() -> None:
    text = REQUIRED + "      - id: jscpd\n        entry: pnpm exec jscpd .\n"
    assert check_standards.hook_problems(text, []) == [
        (
            ".pre-commit-config.yaml: required hook `jscpd` declared outside the standards "
            "entry (use the published one)"
        )
    ]


def test_hooks_of_another_repo_do_not_count_as_the_standards() -> None:
    text = REQUIRED.replace("      - id: jscpd\n", "", 1)
    text += "      - id: jscpd\n"
    assert check_standards.hook_problems(text, []) == [
        ".pre-commit-config.yaml: required hook `jscpd` missing from the standards entry",
        (
            ".pre-commit-config.yaml: required hook `jscpd` declared outside the standards "
            "entry (use the published one)"
        ),
    ]


def test_config_without_the_standards_fails() -> None:
    assert check_standards.hook_problems("repos:\n  - repo: local\n    hooks: []\n", []) == [
        (
            ".pre-commit-config.yaml: no standards entry "
            "(`repo: https://github.com/welt-studio/standards`)"
        )
    ]


@pytest.mark.parametrize(
    ("skip", "skipped"), [("", []), ("rust-clippy", []), ("x, jscpd", ["jscpd"])]
)
def test_required_hook_cannot_be_skipped(skip: str, skipped: list[str]) -> None:
    assert check_standards.skip_problems(skip, MINIMAL) == [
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
    assert check_standards.hook_problems(REQUIRED + second + "      - id: deptry\n", []) == []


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
    assert check_standards.hook_problems(MINIMAL + tail, []) == []


@pytest.mark.parametrize(
    "item",
    [
        "      - name: j\n        id: jscpd\n        entry: 'true'\n",
        "      - {id: jscpd, entry: 'true'}\n",
    ],
)
def test_required_hook_in_another_shape_outside_the_entry_fails(item: str) -> None:
    text = MINIMAL + "  - repo: local\n    hooks:\n" + item
    assert check_standards.hook_problems(text, []) == [
        (
            ".pre-commit-config.yaml: required hook `jscpd` declared outside the standards "
            "entry (use the published one)"
        )
    ]


def test_required_hook_in_flow_style_with_own_key_fails() -> None:
    text = MINIMAL.replace("      - id: jscpd\n", "      - {id: jscpd, stages: [manual]}\n")
    assert check_standards.hook_problems(text, []) == [
        ".pre-commit-config.yaml: required hook `jscpd` takes no key besides `id` (found: `stages`)"
    ]


@pytest.mark.parametrize(
    "hooks", ["      - name: sem id\n        entry: x\n", "    hooks: [{id: jscpd}]\n"]
)
def test_hook_without_readable_id_fails(hooks: str) -> None:
    head = "  - repo: local\n" + ("" if hooks.startswith("    hooks:") else "    hooks:\n")
    assert check_standards.hook_problems(MINIMAL + head + hooks, []) == [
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
    assert check_standards.hook_problems(stages + MINIMAL, []) == expected


def manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    """Troca o manifesto publicado por `text`, com os obrigatórios que ele não cita sem `stages`."""
    listed = {line.split("id:")[1].strip() for line in text.splitlines() if "- id:" in line}
    others = "".join(
        f"- id: {hook}\n" for hook in check_standards.REQUIRED_HOOKS if hook not in listed
    )
    path = tmp_path / ".pre-commit-hooks.yaml"
    path.write_text(others + text, encoding="utf-8")
    monkeypatch.setattr(check_standards, "MANIFEST", path)


@pytest.mark.parametrize(
    "stages",
    [
        "  stages: [pre-push, manual]\n",
        "  stages:\n    - pre-push\n    - manual\n",
        "  stages:\n  - 'pre-push'\n  - manual\n",
    ],
)
def test_the_stages_of_the_manifest_are_read_in_any_list_form(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stages: str
) -> None:
    manifest(tmp_path, monkeypatch, f"- id: audit\n  name: x\n{stages}")
    assert check_standards.published_stages()["audit"] == ["pre-push", "manual"]


def test_hooks_on_the_same_stage_are_all_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest(
        tmp_path,
        monkeypatch,
        "- id: jscpd\n  stages: [pre-push]\n- id: audit\n  stages: [pre-push, manual]\n",
    )
    text = MINIMAL.removeprefix(INSTALL)
    assert check_standards.hook_problems(text, []) == [
        (
            ".pre-commit-config.yaml: `default_install_hook_types` without `pre-push`: "
            "`pre-commit install` leaves out the hook where the required `jscpd`, `audit` runs"
        )
    ]


def test_a_required_hook_missing_from_the_manifest_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / ".pre-commit-hooks.yaml"
    path.write_text("- id: standards-version\n- id: jscpd-base\n- id: jscpd\n", encoding="utf-8")
    monkeypatch.setattr(check_standards, "MANIFEST", path)
    assert check_standards.hook_problems(MINIMAL, []) == [
        ".pre-commit-hooks.yaml: required hook `audit` is not published by the standards"
    ]


ESLINT = "  - repo: local\n    hooks:\n      - id: eslint\n        entry: pnpm run lint:files\n"
PRETTIER = f"      - id: prettier\n        entry: {check_standards.PRETTIER_COMMAND}\n"


@pytest.mark.parametrize(
    ("extra", "fails"),
    [
        ("        require_serial: true\n", False),
        ("        require_serial: 'true'\n", False),
        ("        require_serial: false\n", True),
        ("", True),
    ],
)
def test_the_eslint_hook_runs_serially(extra: str, fails: bool) -> None:
    """Em paralelo, o pre-commit abre um ESLint tipado por CPU: o hook `eslint` do projeto declara
    `require_serial: true`."""
    expected = (
        [
            (
                ".pre-commit-config.yaml: hook `eslint` without `require_serial: true`: pre-commit "
                "would run one typed ESLint per CPU (~1.5 GB each)"
            )
        ]
        if fails
        else []
    )
    assert check_standards.hook_problems(MINIMAL + ESLINT + extra + PRETTIER, []) == expected


SERIAL = "        require_serial: true\n"
CODE = ["frontend/src/app.tsx", "frontend/src/vendor/lib.ts", "scripts/build.mjs"]


@pytest.mark.parametrize(
    ("prettier", "problem"),
    [
        (PRETTIER, None),
        (PRETTIER + "        types: [text]\n        exclude: ^openapi/\n", None),
        (PRETTIER + "        types:\n        - text\n", None),
        (PRETTIER + "        types: ['text']\n", None),
        (PRETTIER.replace("entry: ", "entry: >-\n          "), None),
        ("", "hook `eslint` without the `prettier` hook: nothing else checks the formatting"),
        (
            PRETTIER.replace("--write", "--list-different"),
            f"hook `prettier` must run `{check_standards.PRETTIER_COMMAND}`",
        ),
        *(
            (
                f"{PRETTIER}        {key}: [manual]\n",
                f"hook `prettier` takes no `{key}`: it formats every text file",
            )
            for key in check_standards.PRETTIER_REFUSED_KEYS
        ),
        (
            PRETTIER + "        types: [markdown]\n",
            "hook `prettier` takes only `types: [text]`",
        ),
        *(
            (
                f"{PRETTIER}        {narrowed}\n",
                (
                    "the `prettier` hook leaves out 1 file(s) that ESLint checks "
                    "(`frontend/src/app.tsx`): nothing else checks their formatting"
                ),
            )
            for narrowed in (
                r"exclude: \.tsx$",
                r'exclude: "\\.tsx$"',
                "exclude: |\n          (?x)^(\n            docs/|\n            .*tsx\n          )",
            )
        ),
    ],
)
def test_the_project_with_eslint_has_the_prettier_hook(prettier: str, problem: str | None) -> None:
    """O ESLint do padrão não confere a formatação: quem confere é o hook `prettier`, em todo
    arquivo que o ESLint recebe."""
    expected = [f".pre-commit-config.yaml: {problem}"] if problem else []
    assert check_standards.hook_problems(MINIMAL + ESLINT + SERIAL + prettier, CODE) == expected


def test_prettier_may_have_the_same_folder_as_eslint() -> None:
    """O arquivo que o ESLint também não recebe (`scripts/`) não é cobrado do Prettier."""
    folder = "        files: ^frontend/\n"
    text = MINIMAL + ESLINT + SERIAL + folder + PRETTIER + folder
    assert check_standards.hook_problems(text, CODE) == []


@pytest.mark.parametrize(
    ("entry", "standard"),
    [
        ("pnpm run lint:files", True),
        ("bash -c 'cd web && pnpm run lint:files --fix'", True),
        ("pnpm -C web run lint:files", True),
        ("pnpm --workspace-root run --silent lint:files --fix", True),
        ("|\n          bash -c '\n          cd web\n          pnpm run lint:files'", True),
        ("bash -c 'cd web && pnpm exec eslint .'", False),
        ("pnpm run lint:files && node_modules/.bin/eslint .", False),
        ("pnpm exec welt-eslint", False),
    ],
)
def test_eslint_is_recognized_by_the_command(entry: str, standard: bool) -> None:
    hook = f"  - repo: local\n    hooks:\n      - id: lint-frontend\n        entry: {entry}\n"
    config = ".pre-commit-config.yaml: hook `lint-frontend`"
    direct = [] if standard else [f"{config} must run `pnpm run lint:files`"]
    assert check_standards.hook_problems(MINIMAL + hook, CODE) == [
        (
            f"{config} without `require_serial: true`: "
            "pre-commit would run one typed ESLint per CPU (~1.5 GB each)"
        ),
        *direct,
        f"{config} without the `prettier` hook: nothing else checks the formatting",
    ]


@pytest.mark.parametrize(
    ("command", "calls"),
    [
        ("eslint .", {"eslint"}),
        ("pnpm eslint .", {"eslint"}),
        ("pnpm -r exec eslint .", {"eslint"}),
        ("node_modules/.bin/eslint .", {"eslint"}),
        ("node -r ./setup.js node_modules/eslint/bin/eslint.js .", {"eslint"}),
        ("npx eslint@10.16.0 .", {"eslint"}),
        ("tsc --noEmit;NODE_ENV=test eslint .", {"eslint"}),
        ("cross-env CI=1 eslint .", {"eslint"}),
        ("pnpm exec \\\n  eslint .", {"eslint"}),
        ('bash -c "cd web && (eslint .)"', {"eslint"}),
        ("welt-eslint .", {"welt-eslint"}),
        ("pnpm lint:files .", {"lint:files"}),
        ("tsc -p eslint/tsconfig.json", set[str]()),
        ("prettier --check eslint/", set[str]()),
        ("pnpm --filter eslint run test", set[str]()),
        ("node eslint.config.mjs", set[str]()),
        ("pnpm run lint", set[str]()),
        ("echo 'unclosed", set[str]()),
        ("CI=1", set[str]()),
    ],
)
def test_eslint_is_found_only_as_the_command(command: str, calls: set[str]) -> None:
    assert check_standards.eslint_calls(command) == calls


def test_the_command_is_the_one_the_package_publishes() -> None:
    manifest = json.loads((sync_base.ROOT / "eslint/package.json").read_text(encoding="utf-8"))
    assert list(manifest["bin"]) == [check_standards.ESLINT_BIN]


def test_the_eslint_hook_takes_no_heap_limit() -> None:
    entry = "env NODE_OPTIONS=--max-old-space-size=12288 pnpm run lint:files"
    text = MINIMAL + ESLINT.replace("pnpm run lint:files", entry) + SERIAL + PRETTIER
    assert check_standards.hook_problems(text, CODE) == [
        (
            ".pre-commit-config.yaml: hook `eslint` sets its own heap limit: "
            "`welt-eslint` already has one"
        )
    ]


@pytest.mark.parametrize(
    ("name", "command", "problem"),
    [
        ("lint:files", "welt-eslint", None),
        ("lint", "pnpm --workspace-root run lint:files packages/ui", None),
        ("lint", "pnpm run lint:files .", None),
        ("inspect", "node eslint.config.mjs && node node_modules/@eslint/x.js", None),
        ("build", "NODE_OPTIONS=--max-old-space-size=4096 vite build", None),
        (
            "lint:files",
            "eslint --max-warnings=0 --no-warn-ignored",
            "script `lint:files` must be exactly `welt-eslint`",
        ),
        (
            "lint:files",
            "NODE_OPTIONS=--max-old-space-size=12288 welt-eslint",
            "script `lint:files` must be exactly `welt-eslint`",
        ),
        ("lint", "eslint .", "script `lint` runs `eslint` directly: call `pnpm run lint:files`"),
        (
            "lint",
            "NODE_OPTIONS=--max_old_space_size=8192 pnpm run lint:files .",
            "script `lint` sets its own heap limit: `welt-eslint` already has one",
        ),
    ],
)
def test_the_scripts_run_eslint_through_the_standards_command(
    name: str, command: str, problem: str | None
) -> None:
    manifests = {"web/package.json": json.dumps({"scripts": {name: command}})}
    expected = [f"web/package.json: {problem}"] if problem else []
    assert check_standards.eslint_script_problems(manifests) == expected


def test_only_package_json_has_scripts() -> None:
    manifests = {"pnpm-workspace.yaml": "packages: [web]\n", "package.json": "{}"}
    assert check_standards.eslint_script_problems(manifests) == []
    assert check_standards.eslint_script_problems({"package.json": "{"})[0].startswith(
        "package.json: invalid JSON ("
    )


def test_the_script_check_waits_for_the_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """O preflight roda com o projeto ainda na versão anterior, sem o `welt-eslint`: com
    `--hooks-only`, o script não é cobrado."""
    git(tmp_path, "init", "-q")
    write(tmp_path / ".pre-commit-config.yaml", MINIMAL)
    write(tmp_path / "package.json", json.dumps({"scripts": {"lint:files": "eslint"}}))
    git(tmp_path, "add", ".")
    monkeypatch.chdir(tmp_path)
    assert check_standards.main(["--hooks-only"]) == 0
    assert check_standards.main([]) == 1
    assert "must be exactly `welt-eslint`" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("hooks", "problems"),
    [
        (ESLINT + PRETTIER, ["`skip`: required hook `prettier` cannot be skipped"]),
        ("  - repo: local\n    hooks:\n" + PRETTIER, []),
    ],
)
def test_prettier_cannot_be_skipped_with_eslint(hooks: str, problems: list[str]) -> None:
    """Sem ESLint, o hook do Prettier não é obrigatório, e a CI pode pulá-lo."""
    assert check_standards.skip_problems("prettier", MINIMAL + hooks) == problems


def test_a_hook_named_eslint_in_another_place_is_not_the_projects() -> None:
    """Só o hook local do projeto: o `eslint-version` do standards não é ele."""
    text = MINIMAL.replace("      - id: audit\n", "      - id: audit\n      - id: eslint-version\n")
    assert check_standards.hook_problems(text, []) == []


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
    assert check_standards.hook_problems(installed + text, []) == expected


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


# A conferência da versão do workflow, no `if` de cada passo que usa o standards baixado.
VERSION_GUARD = "steps.workflow-version.outcome == 'success'"


def workflow_steps() -> list[str]:
    """Os passos do `standards.yml`, cada um com as linhas dele (o comentário acima de um passo fica
    no anterior)."""
    text = (sync_base.ROOT / ".github/workflows/standards.yml").read_text(encoding="utf-8")
    return re.split(r"\n(?=      - )", text)


def named_step(steps: list[str], name: str) -> int:
    found = [index for index, step in enumerate(steps) if f"name: {name}\n" in step]
    assert len(found) == 1, (
        f"standards.yml: no single step named `{name}` (renamed? update this test)"
    )
    return found[0]


def test_every_step_on_the_downloaded_standards_waits_for_the_version_check() -> None:
    """No `standards.yml`, os passos rodam mesmo depois de um vermelho (`!cancelled()`): o passo que
    baixa ou usa o standards da versão do workflow sem a conferência dela rodaria, com a versão
    vazia, sobre o checkout errado."""
    steps = workflow_steps()
    users = [
        step
        for step in steps
        if ("job.workflow_repository" in step or ".standards/" in step)
        and "id: workflow-version" not in step
    ]
    assert len(users) >= 2
    guards = [re.search(r"^ +if: (.*)$", step, re.MULTILINE) for step in users]
    assert [
        step.splitlines()[0]
        for step, guard in zip(users, guards, strict=True)
        if guard is None or VERSION_GUARD not in guard[1]
    ] == []


def test_rust_toolchain_is_installed_before_the_hooks() -> None:
    """O `standards.yml` instala o compilador de cada `rust-toolchain.toml` versionado antes dos
    hooks: sem ele, o `cargo` do runner (proxy do `rustup`) falha, e o projeto pularia o
    `cargo fmt` e o clippy na CI, escrevendo-os de novo num job próprio."""
    steps = workflow_steps()
    rust = named_step(steps, "Rust do projeto")
    assert rust < named_step(steps, "Hooks do padrão"), (
        "the project's Rust must be installed before the hooks run cargo"
    )
    # O nome da cópia do `rust-base`, de uma declaração só: renomeada, o passo deixaria de achá-la.
    toolchain = sync_base.BASES["rust-toolchain"][1]
    assert f"git ls-files -- '*{toolchain}'" in steps[rust]
    assert "rustup toolchain install" in steps[rust]
    # O cache das dependências depois do compilador e antes dos hooks, só com Rust, e salvo também
    # na rodada vermelha.
    cache = named_step(steps, "Cache do Rust")
    assert rust < cache < named_step(steps, "Hooks do padrão")
    assert "Swatinem/rust-cache@" in steps[cache]
    assert "if: ${{ steps.rust.outputs.workspaces != '' }}" in steps[cache]
    assert "workspaces: ${{ steps.rust.outputs.workspaces }}" in steps[cache]
    assert "cache-on-failure: true" in steps[cache]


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
    assert check_standards.hook_problems(text, []) == []


def test_hash_inside_quotes_is_not_a_comment() -> None:
    text = MINIMAL.replace(
        "      - id: jscpd\n",
        '      - {id: jscpd, args: ["a #b"], entry: x} # comentário\n',
    )
    assert check_standards.hook_problems(text, []) == [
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
    assert check_standards.hook_problems(text, []) == []
    assert check_standards.config_problems(text) == ([], "v9.0.0")


def test_crlf_config_is_read() -> None:
    text = MINIMAL.replace("\n", "\r\n")
    assert check_standards.hook_problems(text, []) == []
    assert check_standards.config_problems(text) == ([], "v9.0.0")
