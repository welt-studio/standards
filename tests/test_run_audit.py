"""Hook `audit` (`hooks/run_audit.py`): as auditorias das pastas dos lockfiles versionados, com as
exceções do `.audit-exceptions.toml`. As ferramentas são de mentira (no começo do `PATH`), e cada
chamada fica num log. `uv run pytest` na raiz deste repo."""

import json
import re
import sys
from pathlib import Path

import pytest

import check_standards
import run_audit
import sync_base
from gitrepo import git, write
from hookfiles import hooks_in, manifest_hooks

VERSIONS = run_audit.tool_versions()
# Ferramenta de mentira: grava a chamada no `calls.jsonl` do projeto e sai com o código de
# `FAIL_<NOME>` (0 sem ele). O `uv export` escreve o arquivo do `-o`, e o `cargo audit --version`
# diz a versão de `CARGO_AUDIT_VERSION`.
FAKE = """#!{python}
import json, os, pathlib, sys
name = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]
log = pathlib.Path(os.environ["AUDIT_LOG"])
with log.open("a") as out:
    out.write(json.dumps({{"tool": name, "cwd": os.getcwd(), "args": args}}) + "\\n")
if name == "cargo" and args[:2] == ["audit", "--version"]:
    version = os.environ.get("CARGO_AUDIT_VERSION")
    if version is None:
        sys.exit(101)
    print(f"cargo-audit-audit {{version}}")
    sys.exit(0)
if name == "uv" and args[0] == "export":
    pathlib.Path(args[args.index("-o") + 1]).write_text("idna==3.10\\n")
key = name if args[:2] != ["tool", "run"] else "pip_audit"
sys.exit(int(os.environ.get(f"FAIL_{{key.upper()}}", "0")))
"""
UV_LOCK = """\
version = 1

[[package]]
name = "app"
version = "0.1.0"
source = { editable = "." }

[[package]]
name = "idna"
version = "3.10"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "drf-stubs"
version = "3.18.2"
source = { directory = "vendor/drf-stubs" }
"""
FORK = "https://github.com/kellpossible/cargo-i18n"
COMMIT = "2ce7b1dfe9a8cc224288bf50cbc2a67a6de863c4"
CARGO_GIT = f"""\
version = 4

[[package]]
name = "i18n-config"
version = "0.4.8"
source = "git+{FORK}?rev={COMMIT}#{COMMIT}"
"""


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    git(root, "init", "-q")
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("pnpm", "uv", "cargo"):
        fake = tools / name
        fake.write_text(FAKE.format(python=sys.executable), encoding="utf-8")
        fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}:{sys.exec_prefix}/bin:/usr/bin:/bin")
    monkeypatch.setenv("AUDIT_LOG", str(tmp_path / "calls.jsonl"))
    monkeypatch.setenv("CARGO_AUDIT_VERSION", VERSIONS["cargo-audit"])
    monkeypatch.chdir(root)
    return root


def calls(project: Path) -> list[tuple[str, str, list[str]]]:
    """Cada chamada às ferramentas de mentira: ferramenta, pasta (relativa ao projeto) e args."""
    log = project.parent / "calls.jsonl"
    if not log.is_file():
        return []
    found = []
    for line in log.read_text(encoding="utf-8").splitlines():
        call = json.loads(line)
        cwd = Path(str(call["cwd"])).relative_to(project)
        found.append((str(call["tool"]), str(cwd), [str(arg) for arg in call["args"]]))
    return found


def audits(project: Path) -> list[tuple[str, str, list[str]]]:
    """As chamadas que auditam, fora a pergunta de versão e o export."""
    return [
        call
        for call in calls(project)
        if call[2][:2] != ["audit", "--version"] and call[2][:1] != ["export"]
    ]


def lockfiles(project: Path) -> None:
    write(project / "frontend/pnpm-lock.yaml", "lockfileVersion: '9.0'\n")
    write(project / "backend/uv.lock", UV_LOCK)
    write(project / "Cargo.lock", "version = 4\n")
    git(project, "add", ".")


def test_without_lockfiles_audits_nothing(project: Path) -> None:
    write(project / "app.py", "x = 1\n")
    git(project, "add", ".")
    assert run_audit.main([]) == 0
    assert calls(project) == []


def test_each_lockfile_is_audited_in_its_folder(project: Path) -> None:
    lockfiles(project)
    assert run_audit.main([]) == 0
    pip = f"pip-audit@{VERSIONS['pip-audit']}"
    assert [(tool, cwd, args[:3]) for tool, cwd, args in audits(project)] == [
        ("pnpm", "frontend", ["audit", "--audit-level", "high"]),
        ("uv", "backend", ["tool", "run", pip]),
        ("cargo", ".", ["audit", "--file", "Cargo.lock"]),
    ]


def test_lockfile_deleted_but_not_committed_is_not_audited(project: Path) -> None:
    lockfiles(project)
    (project / "backend/uv.lock").unlink()
    (project / "backend").rmdir()
    assert run_audit.main([]) == 0
    assert "uv" not in {tool for tool, _, _ in audits(project)}


def test_untracked_lockfile_is_not_audited(project: Path) -> None:
    write(project / "pnpm-lock.yaml", "lockfileVersion: '9.0'\n")
    assert run_audit.main([]) == 0
    assert calls(project) == []


def test_a_package_outside_pypi_is_left_out(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lockfiles(project)
    assert run_audit.main([]) == 0
    args = next(args for _, _, args in calls(project) if args[:1] == ["export"])
    assert [args[i + 1] for i, arg in enumerate(args) if arg == "--no-emit-package"] == [
        "app",
        "drf-stubs",
    ]
    assert "not on PyPI, left out of pip-audit: drf-stubs" in capsys.readouterr().out


def test_an_accepted_git_package_is_left_out_of_pip_audit(project: Path) -> None:
    lockfiles(project)
    git_source = f'git = "{FORK}?rev={COMMIT}#{COMMIT}"'
    write(
        project / "backend/uv.lock",
        UV_LOCK.replace('directory = "vendor/drf-stubs"', git_source),
    )
    write(
        project / ".audit-exceptions.toml",
        f'[[source]]\nurl = "{FORK}"\ntool = "pip"\nreason = "r"\nexpires = 2999-01-31\n',
    )
    assert run_audit.main([]) == 0
    export = next(args for _, _, args in calls(project) if args[:1] == ["export"])
    assert "drf-stubs" in export


def test_an_unreadable_lockfile_does_not_stop_the_other_audits(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lockfiles(project)
    write(project / "backend/uv.lock", "<<<<<<< HEAD\n")
    assert run_audit.main([]) == 1
    assert "backend/uv.lock: " in capsys.readouterr().err
    assert {tool for tool, _, _ in audits(project)} == {"pnpm", "cargo"}


def test_an_unapproved_registry_fails(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lockfiles(project)
    write(project / "frontend/.npmrc", "@acme:registry=https://npm.example.com/\n")
    git(project, "add", ".")
    assert run_audit.main([]) == 1
    assert "frontend/.npmrc: registry not approved: npm.example.com" in capsys.readouterr().err


def test_valid_exceptions_reach_each_tool(project: Path) -> None:
    lockfiles(project)
    entries = [("GHSA-1", "pnpm"), ("PYSEC-2", "pip"), ("RUSTSEC-3", "cargo")]
    write(
        project / ".audit-exceptions.toml",
        "".join(
            f'[[exception]]\nid = "{vuln}"\ntool = "{tool}"\nreason = "sem correção"\n'
            "expires = 2999-01-31\n"
            for vuln, tool in entries
        ),
    )
    assert run_audit.main([]) == 0
    found = {tool: args for tool, _, args in audits(project)}
    assert found["pnpm"][-2:] == ["--ignore", "GHSA-1"]
    assert found["uv"][-2:] == ["--ignore-vuln", "PYSEC-2"]
    assert found["cargo"][-2:] == ["--ignore", "RUSTSEC-3"]


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ('id = "X"\ntool = "pnpm"\nexpires = 2999-01-31', "X: missing reason"),
        ('id = "X"\ntool = "pnpm"\nreason = "r"', "X: missing expires"),
        ('id = "X"\ntool = "npm"\nreason = "r"\nexpires = 2999-01-31', "tool 'npm' not in"),
        ('id = "X"\ntool = "pip"\nreason = "r"\nexpires = "2999-01-31"', "without quotes"),
        ('id = "X"\ntool = "cargo"\nreason = "r"\nexpires = 2020-01-31', "expired on 2020-01-31"),
        ('id = "X"\ntool = "pip"\nreason = "r"\nexpires = 2999-01-31T00:00:00Z', "without quotes"),
        ('[[source]]\nurl = "X"\ntool = "pip"\nreason = "r"\nexpires = 2020-01-31', "X: expired"),
        ('[[source]]\nid = "X"\ntool = "pip"\nreason = "r"\nexpires = 2999-01-31', "missing url"),
        ('id = "X"\ntool = ["pnpm"]\nreason = "r"\nexpires = 2999-01-31', "tool ['pnpm'] not in"),
    ],
)
def test_bad_exception_fails_before_the_tools(
    project: Path, entry: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    lockfiles(project)
    header = "" if entry.startswith("[[") else "[[exception]]\n"
    write(project / ".audit-exceptions.toml", f"{header}{entry}\n")
    assert run_audit.main([]) == 1
    assert message in capsys.readouterr().err
    assert calls(project) == []


def test_an_unapproved_source_fails_and_the_audits_still_run(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lockfiles(project)
    write(project / "Cargo.lock", CARGO_GIT)
    assert run_audit.main([]) == 1
    assert f"Cargo.lock: i18n-config: source not approved: {FORK}?rev=" in capsys.readouterr().err
    assert {tool for tool, _, _ in audits(project)} == {"pnpm", "uv", "cargo"}


def test_a_source_exception_is_for_one_tool(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lockfiles(project)
    write(project / "Cargo.lock", CARGO_GIT)
    entry = f'[[source]]\nurl = "{FORK}"\nreason = "r"\nexpires = 2999-01-31\n'
    write(project / ".audit-exceptions.toml", f'{entry}tool = "cargo"\n')
    assert run_audit.main([]) == 0
    write(project / ".audit-exceptions.toml", f'{entry}tool = "pip"\n')
    assert run_audit.main([]) == 1
    assert "source not approved" in capsys.readouterr().err


def test_unreadable_exceptions_fail(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(project / ".audit-exceptions.toml", "[[exception]\n")
    assert run_audit.main([]) == 1
    assert ".audit-exceptions.toml:" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("failing", "message"),
    [
        ("PNPM", "pnpm audit failed in frontend"),
        ("PIP_AUDIT", "pip-audit failed in backend"),
        ("UV", "uv export failed in backend"),
        ("CARGO", "cargo audit failed in ."),
    ],
)
def test_one_red_audit_fails_and_the_others_still_run(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failing: str,
    message: str,
) -> None:
    lockfiles(project)
    monkeypatch.setenv(f"FAIL_{failing}", "1")
    assert run_audit.main([]) == 1
    assert message in capsys.readouterr().err
    assert {tool for tool, _, _ in audits(project)} >= {"pnpm", "cargo"}


@pytest.mark.parametrize(
    ("version", "message"), [(None, "not installed"), ("0.1.0", "0.1.0 instead")]
)
def test_cargo_audit_of_another_version_fails_with_the_install(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    version: str | None,
    message: str,
) -> None:
    lockfiles(project)
    if version is None:
        monkeypatch.delenv("CARGO_AUDIT_VERSION")
    else:
        monkeypatch.setenv("CARGO_AUDIT_VERSION", version)
    assert run_audit.main([]) == 1
    err = capsys.readouterr().err
    assert message in err
    assert f"cargo install cargo-audit --version {VERSIONS['cargo-audit']} --locked" in err
    assert "cargo" not in {tool for tool, _, _ in audits(project)}


def test_missing_tool_fails(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lockfiles(project)
    (project.parent / "bin" / "pnpm").unlink()
    assert run_audit.main([]) == 1
    assert "pnpm not found (frontend/pnpm-lock.yaml)" in capsys.readouterr().err


def test_setup_says_what_the_ci_installs(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lockfiles(project)
    assert run_audit.main(["--setup"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "pnpm-dir=frontend",
        f"cargo-audit={VERSIONS['cargo-audit']}",
    ]
    assert calls(project) == []


def test_setup_without_lockfiles_installs_nothing(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_audit.main(["--setup"]) == 0
    assert capsys.readouterr().out.splitlines() == ["pnpm-dir=", "cargo-audit="]


def test_renovate_updates_every_tool_version() -> None:
    """Cada versão do `audit/tools.toml` tem o gerenciador dela no preset do Renovate."""
    preset = (sync_base.ROOT / "renovate" / "default.json5").read_text(encoding="utf-8")
    assert [name for name in VERSIONS if f"(?<depName>{name})" not in preset] == []


def test_the_workflow_reads_only_what_setup_prints(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Cada `steps.setup.outputs.<chave>` do `audit.yml` é uma chave que o `--setup` escreve: a
    chave renomeada de um lado só deixaria o `if:` falso calado, e a ferramenta sem instalar."""
    assert run_audit.main(["--setup"]) == 0
    printed = {line.split("=", 1)[0] for line in capsys.readouterr().out.splitlines()}
    workflow = (sync_base.ROOT / ".github/workflows/audit.yml").read_text(encoding="utf-8")
    read = set(re.findall(r"steps\.setup\.outputs\.([\w-]+)", workflow))
    assert read == printed


def test_the_repo_runs_the_published_hook() -> None:
    """O `audit` do `.pre-commit-config.yaml` deste repo é o publicado, e o `standards-version`
    exige instalado o gancho em que ele roda, lido do manifesto."""
    published = manifest_hooks()[run_audit.HOOK]
    assert hooks_in(".pre-commit-config.yaml")[run_audit.HOOK] == published
    assert check_standards.published_stages()[run_audit.HOOK] == ["pre-push", "manual"]
