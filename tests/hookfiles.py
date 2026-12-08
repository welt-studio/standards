"""Os hooks dos YAMLs do pre-commit deste repo (`.pre-commit-hooks.yaml` e
`.pre-commit-config.yaml`), para os testes que conferem um contra o outro ou contra o padrão."""

import re

import sync_base


def hooks_in(name: str) -> dict[str, dict[str, str]]:
    """Os hooks de um YAML do pre-commit deste repo, com as chaves de valor simples (sem YAML na
    stdlib: cada item de lista vira um bloco, e o de `id` é um hook; vale o primeiro de cada id)."""
    text = (sync_base.ROOT / name).read_text(encoding="utf-8")
    hooks: dict[str, dict[str, str]] = {}
    for block in re.split(r"^\s*- ", text, flags=re.MULTILINE)[1:]:
        fields = dict(re.findall(r"^\s*(\w+): (.*)$", f"  {block}", flags=re.MULTILINE))
        if "id" in fields:
            hooks.setdefault(fields["id"], fields)
    return hooks


def manifest_hooks() -> dict[str, dict[str, str]]:
    return hooks_in(".pre-commit-hooks.yaml")
