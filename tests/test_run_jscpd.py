"""Hook `jscpd` (`hooks/run_jscpd.py`): a cópia do padrão mais as exceções do projeto, cada uma com
motivo, e o marcador `jscpd:ignore-start` só com motivo. `uv run pytest` na raiz deste repo."""

import json
import sys
from pathlib import Path

import pytest

import run_jscpd
import sync_base
from gitrepo import git, write

# O marcador, de uma declaração só: escrito por extenso num texto com espaço antes do `#`, o próprio
# hook o leria como marcador de verdade neste arquivo.
START, END = run_jscpd.START, run_jscpd.END
BASE = {"format": ["python", "typescript"], "ignore": ["**/vendor/**"], "exitCode": 1}
EXCEPTION = '[[exception]]\npath = "spike_*/**"\nreason = "espeto"\n'
# O "jscpd" de mentira: grava a config que recebeu (`-c <arquivo>`) e sai com o código pedido.
FAKE = """import json, pathlib, sys
config = json.loads(pathlib.Path(sys.argv[sys.argv.index("-c") + 1]).read_text())
pathlib.Path("received.json").write_text(json.dumps({"config": config, "args": sys.argv[1:]}))
sys.exit(int(sys.argv[1]))
"""
EXCEPTIONS = ".jscpd-exceptions.toml"


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    git(tmp_path, "init", "-q")
    write(tmp_path / ".jscpd.json", json.dumps(BASE))
    write(tmp_path / "fake_jscpd.py", FAKE)
    write(tmp_path / "app.py", "x = 1\n")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def run(project: Path, exit_code: int = 0, *, stage: bool = True) -> int:
    if stage:
        git(project, "add", ".")
    return run_jscpd.main([sys.executable, "fake_jscpd.py", str(exit_code)])


def received(project: Path) -> dict[str, object]:
    return json.loads((project / "received.json").read_text(encoding="utf-8"))


def test_without_exceptions_runs_with_the_copy(project: Path) -> None:
    assert run(project) == 0
    data = received(project)
    assert data["config"] == BASE
    args = data["args"]
    assert isinstance(args, list)
    assert args[-1] == "."


def test_exit_code_is_the_tool_one(project: Path) -> None:
    assert run(project, exit_code=1) == 1


def test_exceptions_join_the_copy_ignore(project: Path) -> None:
    write(project / EXCEPTIONS, EXCEPTION)
    assert run(project) == 0
    assert received(project)["config"] == {**BASE, "ignore": ["**/vendor/**", "spike_*/**"]}


@pytest.mark.parametrize(
    ("name", "text"),
    [
        # Com motivo e fechado, no começo da linha ou depois do código.
        ("app.py", f"# {START} — ADR-0013: DTO de fronteira\nx = 1\n# {END}\n"),
        ("app.py", f"x = 1  # {START} -- motivo\ny = 2  # {END}\n"),
        # O nome num texto ou numa string não é marcador.
        ("app.py", f'"""Use `{START}` com motivo."""\nS = "{END}"\n'),
        ("app.ts", f'const a = "// {START}";\nconst b = "# {END}";\n'),
        # Fora do que o jscpd lê: no `ignore` da cópia, numa exceção, fora do `format`.
        ("vendor/lib/app.py", f"# {START}\nx\n"),
        ("spike_a/app.py", f"# {START}\nx\n"),
        ("docs/guia.md", f"// {START}\nx\n"),
        ("tools/build.rs", f"// {START}\nx\n"),
    ],
)
def test_passes(project: Path, name: str, text: str) -> None:
    write(project / EXCEPTIONS, EXCEPTION)
    write(project / name, text)
    assert run(project) == 0


def test_file_not_in_utf8_does_not_crash(project: Path) -> None:
    text = f"# {START} -- razão\nx = 'ç'\n# {END}\n"
    (project / "latin.py").write_bytes(text.encode("latin-1"))
    assert run(project) == 0


def exception(entry: str) -> str:
    return f"[[exception]]\n{entry}\n"


@pytest.mark.parametrize(
    ("name", "text", "message"),
    [
        # A exceção do projeto.
        (EXCEPTIONS, exception('path = "a/**"'), "missing reason"),
        (EXCEPTIONS, exception('path = "a/**"\nreason = "  "'), "missing reason"),
        (EXCEPTIONS, exception('path = "a/**"\nreason = "x"\nexpires = 2027-01-31'), "expires"),
        (EXCEPTIONS, exception('path = "a/x.rs"\nreason = "x"'), "must be a folder"),
        (EXCEPTIONS, exception('path = "**/**"\nreason = "x"'), "must be a folder"),
        (EXCEPTIONS, exception('path = "*/**"\nreason = "x"'), "must be a folder"),
        (EXCEPTIONS, exception('path = "/a/**"\nreason = "x"'), "must be a folder"),
        (EXCEPTIONS, exception('path = "../b/**"\nreason = "x"'), "must be a folder"),
        (EXCEPTIONS, 'ignore = ["a/**"]\n', "unknown key ignore"),
        (EXCEPTIONS, "[[exception]\n", f"{EXCEPTIONS}:"),
        (EXCEPTIONS, 'exception = "a/**"\n', "must be a list of tables"),
        (EXCEPTIONS, "exception = [1]\n", "exception 1 is not a table"),
        # O marcador.
        ("app.ts", f"// {START}\nx\n// {END}\n", "without a reason"),
        ("app.py", f"x = 1  # {START}\ny = 2  # {END}\n", f"app.py:1: `{START}` without"),
        ("app.ts", f"/* {START} -- motivo */\nx\n", "never closed"),
        ("app.py", f"# {END}\n", f"without `{START}`"),
        ("app.py", f"# {START}: a\n# {START}: b\n# {END}\n", "inside the one opened at 1"),
        # A cópia fora da forma: o jscpd não roda com outra régua.
        (".jscpd.json", "{not json", ".jscpd.json:"),
        (".jscpd.json", "[]", "not a JSON object"),
        (".jscpd.json", '{"format": ["python"], "ignore": "**/vendor/**"}', "must be lists"),
        (".jscpd.json", '{"ignore": []}', "must be lists"),
    ],
)
def test_fails_before_the_tool(
    project: Path, name: str, text: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    write(project / name, text)
    assert run(project) == 1
    assert message in capsys.readouterr().err
    assert not (project / "received.json").exists()


def test_untracked_file_is_checked(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """O jscpd lê a pasta, não o índice: o arquivo novo, ainda fora do `git add`, também conta."""
    git(project, "add", ".")
    write(project / "new.py", f"# {START}\nx\n# {END}\n")
    assert run(project, stage=False) == 1
    assert "new.py:1" in capsys.readouterr().err


def test_without_the_copy_fails(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (project / ".jscpd.json").unlink()
    assert run(project) == 1
    assert ".jscpd.json not found" in capsys.readouterr().err


def test_missing_tool_fails(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    git(project, "add", ".")
    assert run_jscpd.main(["no-such-jscpd-binary"]) == 1
    assert "no-such-jscpd-binary not found" in capsys.readouterr().err


def test_without_command_fails(capsys: pytest.CaptureFixture[str]) -> None:
    assert run_jscpd.main([]) == 2
    assert "usage" in capsys.readouterr().err


def test_every_base_format_has_extensions() -> None:
    """A linguagem nova na cópia do padrão precisa das extensões dela no hook, ou o marcador
    nela não seria conferido."""
    base = json.loads((sync_base.ROOT / "jscpd" / "base.json").read_text(encoding="utf-8"))
    assert [name for name in base["format"] if name not in run_jscpd.FORMAT_EXTENSIONS] == []
