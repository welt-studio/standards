"""Ferramenta rodada fora do lock (`uvx <nome>@<versão>`) tem uma versão só no repo inteiro.

O Renovate sobe todas juntas (regex do `renovate/default.json5`); este teste pega a que alguém
escrever à mão diferente das outras. O pre-commit é a exceção que aparece nos dois: os projetos com
pacote Python (e este repo) o rodam do `uv.lock` (`uv run pre-commit`), e o `standards.yml`, para o
projeto sem pacote Python, pelo `uvx`; as duas versões têm de ser a mesma. `uv run pytest` na raiz
deste repo.
"""

import re
import tomllib
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIPPED = {".git", ".venv", "node_modules"}
UVX = re.compile(r"uvx (?:--from )?(?P<name>[A-Za-z0-9_.-]+)@(?P<version>\d+(?:\.\d+)+)")


def documents() -> list[Path]:
    return [
        path
        for pattern in ("*.md", "*.yml", "*.yaml")
        for path in ROOT.rglob(pattern)
        if not SKIPPED.intersection(path.relative_to(ROOT).parts)
    ]


def test_each_tool_has_one_version() -> None:
    versions: dict[str, set[str]] = defaultdict(set)
    for path in documents():
        for match in UVX.finditer(path.read_text(encoding="utf-8")):
            versions[match["name"]].add(match["version"])
    assert {name: found for name, found in versions.items() if len(found) > 1} == {}


def test_pre_commit_without_package_is_the_locked_one() -> None:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    locked = {package["version"] for package in lock["package"] if package["name"] == "pre-commit"}
    workflow = (ROOT / ".github" / "workflows" / "standards.yml").read_text(encoding="utf-8")
    run = {match["version"] for match in UVX.finditer(workflow) if match["name"] == "pre-commit"}
    assert run, "standards.yml: o `uvx pre-commit@<versão>` do projeto sem pacote Python"
    assert run == locked, f"standards.yml roda o pre-commit {run}, e o uv.lock tem {locked}"
