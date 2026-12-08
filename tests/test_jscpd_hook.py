"""O hook `jscpd` publicado (`.pre-commit-hooks.yaml`) e o local deste repo: os dois rodam em todo
commit, no repo inteiro, sem filtro de arquivo que os desligue."""

import re

import pytest

import sync_base
from hookfiles import hooks_in, manifest_hooks

# Filtro de arquivo: com `always_run` o pre-commit o ignoraria, e as linguagens são as do `format`
# do `jscpd/base.json`, uma declaração só.
FILTERS = ("files", "exclude", "types", "types_or", "exclude_types")


@pytest.mark.parametrize("config", [".pre-commit-hooks.yaml", ".pre-commit-config.yaml"])
def test_hook_always_runs_on_the_whole_repo(config: str) -> None:
    hook = hooks_in(config)["jscpd"]
    assert (hook["always_run"], hook["pass_filenames"]) == ("true", "false")
    assert [key for key in FILTERS if key in hook] == []


def test_published_hook_runs_with_the_root_copy() -> None:
    """Do PyPI pelo `uvx`, sem Node, com a cópia do `sync_base.BASES` (o nome tem uma declaração
    só); a versão é a única do repo (`tests/test_tool_versions.py`)."""
    copy = re.escape(sync_base.copy_name("jscpd"))
    entry = manifest_hooks()["jscpd"]["entry"]
    assert re.fullmatch(rf"uvx jscpd@\d+\.\d+\.\d+ -c {copy} \.", entry)


def test_local_hook_is_the_published_one() -> None:
    """Este repo roda o jscpd como os projetos: o mesmo `entry`."""
    assert (
        hooks_in(".pre-commit-config.yaml")["jscpd"]["entry"] == manifest_hooks()["jscpd"]["entry"]
    )
