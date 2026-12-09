"""O hook `jscpd` publicado (`.pre-commit-hooks.yaml`) e o local deste repo: os dois rodam em todo
commit, no repo inteiro, sem filtro de arquivo que os desligue."""

import re

import pytest

from hookfiles import hooks_in, manifest_hooks

# Filtro de arquivo: com `always_run` o pre-commit o ignoraria, e as linguagens são as do `format`
# do `jscpd/base.json`, uma declaração só.
FILTERS = ("files", "exclude", "types", "types_or", "exclude_types")


@pytest.mark.parametrize("config", [".pre-commit-hooks.yaml", ".pre-commit-config.yaml"])
def test_hook_always_runs_on_the_whole_repo(config: str) -> None:
    hook = hooks_in(config)["jscpd"]
    assert (hook["always_run"], hook["pass_filenames"]) == ("true", "false")
    assert [key for key in FILTERS if key in hook] == []


def test_published_hook_runs_through_the_merge_script() -> None:
    """Do PyPI pelo `uvx`, sem Node, pelo `hooks/run_jscpd.py`, que junta a cópia e as exceções do
    projeto; a versão fica no `entry`, onde o Renovate a acha, e é a única do repo
    (`tests/test_tool_versions.py`)."""
    hook = manifest_hooks()["jscpd"]
    assert hook["language"] == "script"
    assert re.fullmatch(r"hooks/run_jscpd\.py uvx jscpd@\d+\.\d+\.\d+", hook["entry"])


def test_local_hook_is_the_published_one() -> None:
    """Este repo roda o jscpd como os projetos: o mesmo `entry`."""
    assert (
        hooks_in(".pre-commit-config.yaml")["jscpd"]["entry"] == manifest_hooks()["jscpd"]["entry"]
    )
