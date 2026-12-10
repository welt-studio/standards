"""O ambiente comum dos testes: `uv run pytest` na raiz deste repo."""

import os

import pytest


@pytest.fixture(autouse=True)
def without_git_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Os testes rodam o git em repos de mentira (`tmp_path`), e o gancho de push passa o `GIT_DIR`
    (e outras `GIT_*`) para o hook: herdadas, elas apontariam o git do teste para o repo de verdade.
    Acontece no push de uma worktree, onde o `GIT_DIR` vem preenchido."""
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
