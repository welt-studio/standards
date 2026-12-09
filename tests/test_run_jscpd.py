"""Hook `jscpd` (`hooks/run_jscpd.py`): a cópia do padrão mais as exceções do projeto, cada uma com
motivo, e o marcador `jscpd:ignore-start` só com motivo. `uv run pytest` na raiz deste repo."""

import json
import sys
from pathlib import Path

import pytest

import run_jscpd
from gitrepo import git, write

# O marcador, de uma declaração só: escrito por extenso num texto com espaço antes do `#`, o próprio
# hook o leria como marcador de verdade neste arquivo.
START, END = run_jscpd.START, run_jscpd.END

BASE = {"format": ["python", "typescript"], "ignore": ["**/vendor/**"], "exitCode": 1}
# O "jscpd" de mentira: grava a config que recebeu (`-c <arquivo>`) e sai com o código pedido.
FAKE = """import json, pathlib, sys
config = json.loads(pathlib.Path(sys.argv[sys.argv.index("-c") + 1]).read_text())
pathlib.Path("received.json").write_text(json.dumps({"config": config, "args": sys.argv[1:]}))
sys.exit(int(sys.argv[1]))
"""


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    git(tmp_path, "init", "-q")
    write(tmp_path / ".jscpd.json", json.dumps(BASE))
    write(tmp_path / "fake_jscpd.py", FAKE)
    write(tmp_path / "app.py", "x = 1\n")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def run(project: Path, exit_code: int = 0) -> int:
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
    write(
        project / ".jscpd-exceptions.toml",
        '[[exception]]\npath = "crates/spike_*/**"\nreason = "espeto é medição"\n',
    )
    assert run(project) == 0
    assert received(project)["config"] == {**BASE, "ignore": ["**/vendor/**", "crates/spike_*/**"]}


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ('path = "crates/spike/**"', "missing reason"),
        ('path = "crates/spike/**"\nreason = "  "', "missing reason"),
        ('path = "crates/spike/**"\nreason = "x"\nexpires = 2027-01-31', "unknown key expires"),
        ('path = "crates/spike/x.rs"\nreason = "x"', "must be a folder"),
        ('path = "**/**"\nreason = "x"', "must be a folder"),
        ('path = "*/**"\nreason = "x"', "must be a folder"),
        ('path = "/crates/**"\nreason = "x"', "must be a folder"),
        ('path = "../outro/**"\nreason = "x"', "must be a folder"),
    ],
)
def test_bad_exception_fails_before_the_tool(
    project: Path, entry: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    write(project / ".jscpd-exceptions.toml", f"[[exception]]\n{entry}\n")
    assert run(project) == 1
    assert message in capsys.readouterr().err
    assert not (project / "received.json").exists()


def test_unknown_top_level_key_fails(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(project / ".jscpd-exceptions.toml", 'ignore = ["crates/**"]\n')
    assert run(project) == 1
    assert "unknown key ignore" in capsys.readouterr().err


def test_marker_with_reason_and_end_passes(project: Path) -> None:
    write(
        project / "app.py",
        "# jscpd:ignore-start — ADR-0013: DTO de fronteira\nx = 1\n# jscpd:ignore-end\n",
    )
    assert run(project) == 0


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("// jscpd:ignore-start\nx\n// jscpd:ignore-end\n", "without a reason"),
        ("/* jscpd:ignore-start -- motivo */\nx\n", "never closed"),
        ("# jscpd:ignore-end\n", "without `jscpd:ignore-start`"),
        (
            "# jscpd:ignore-start: a\n# jscpd:ignore-start: b\n# jscpd:ignore-end\n",
            "inside the one opened at 1",
        ),
    ],
)
def test_bad_marker_fails(
    project: Path, text: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    write(project / "app.ts", text)
    assert run(project) == 1
    assert message in capsys.readouterr().err


def test_marker_named_in_text_is_not_a_marker(project: Path) -> None:
    """O nome no meio de um texto (docstring, string) não cala o jscpd, e não é conferido."""
    write(
        project / "app.py", '"""Use `jscpd:ignore-start` com motivo."""\nS = "jscpd:ignore-end"\n'
    )
    assert run(project) == 0


def test_without_the_copy_fails(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (project / ".jscpd.json").unlink()
    assert run(project) == 1
    assert ".jscpd.json not found" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("[[exception]\n", ".jscpd-exceptions.toml:"),
        ('exception = "crates/**"\n', "must be a list of tables"),
        ("exception = [1]\n", "exception 1 is not a table"),
    ],
)
def test_unreadable_exceptions_fail(
    project: Path, text: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    write(project / ".jscpd-exceptions.toml", text)
    assert run(project) == 1
    assert message in capsys.readouterr().err


def test_missing_tool_fails(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    git(project, "add", ".")
    assert run_jscpd.main(["no-such-jscpd-binary"]) == 1
    assert "no-such-jscpd-binary not found" in capsys.readouterr().err


def test_without_command_fails(capsys: pytest.CaptureFixture[str]) -> None:
    assert run_jscpd.main([]) == 2
    assert "usage" in capsys.readouterr().err


def test_trailing_marker_without_reason_fails(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """O marcador no fim da linha, depois do código, também cala o jscpd: também leva motivo."""
    write(project / "app.py", f"x = 1  # {START}\ny = 2  # {END}\n")
    assert run(project) == 1
    assert "app.py:1: `jscpd:ignore-start` without a reason" in capsys.readouterr().err


def test_trailing_marker_with_reason_passes(project: Path) -> None:
    write(project / "app.py", f"x = 1  # {START} -- motivo\ny = 2  # {END}\n")
    assert run(project) == 0


def test_marker_inside_a_string_is_not_a_marker(project: Path) -> None:
    write(
        project / "app.ts", 'const a = "// jscpd:ignore-start";\nconst b = "# jscpd:ignore-end";\n'
    )
    assert run(project) == 0


@pytest.mark.parametrize(
    "name",
    [
        "vendor/lib/app.py",  # no `ignore` da cópia
        "spike_a/app.py",  # numa exceção do projeto
        "docs/guia.md",  # fora das linguagens do `format`
        "tools/build.rs",  # linguagem fora do `format` desta cópia
    ],
)
def test_marker_outside_what_jscpd_reads_is_not_checked(project: Path, name: str) -> None:
    write(
        project / ".jscpd-exceptions.toml",
        '[[exception]]\npath = "spike_*/**"\nreason = "espeto"\n',
    )
    write(project / name, "// jscpd:ignore-start\n# jscpd:ignore-start\nx\n")
    assert run(project) == 0


def test_untracked_file_is_checked(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """O jscpd lê a pasta, não o índice: o arquivo novo, ainda fora do `git add`, também conta."""
    git(project, "add", ".")
    write(project / "new.py", "# jscpd:ignore-start\nx\n# jscpd:ignore-end\n")
    assert run_jscpd.main([sys.executable, "fake_jscpd.py", "0"]) == 1
    assert "new.py:1" in capsys.readouterr().err


def test_file_not_in_utf8_does_not_crash(project: Path) -> None:
    (project / "latin.py").write_bytes(
        "# jscpd:ignore-start -- razão\nx = 'ç'\n# jscpd:ignore-end\n".encode("latin-1")
    )
    assert run(project) == 0


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{not json", ".jscpd.json:"),
        ("[]", "not a JSON object"),
        ('{"format": ["python"], "ignore": "**/vendor/**"}', "must be lists"),
        ('{"ignore": []}', "must be lists"),
    ],
)
def test_malformed_copy_fails(
    project: Path, text: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    write(project / ".jscpd.json", text)
    assert run(project) == 1
    assert message in capsys.readouterr().err
    assert not (project / "received.json").exists()


def test_every_base_format_has_extensions() -> None:
    """A linguagem nova na cópia do padrão precisa das extensões dela no hook, ou o marcador
    nela não seria conferido."""
    base = json.loads(
        (run_jscpd.sync_base.ROOT / "jscpd" / "base.json").read_text(encoding="utf-8")
    )
    assert [name for name in base["format"] if name not in run_jscpd.FORMAT_EXTENSIONS] == []
