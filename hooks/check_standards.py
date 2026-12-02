#!/usr/bin/env python3
"""Hook `standards-version`: o projeto usa uma versão só do standards.

Hooks, pacotes e preset saem juntos numa tag `vX.Y.Z` (README, "Versão e publicação"). No projeto,
isso é uma entrada só do standards no `.pre-commit-config.yaml`, com todos os hooks, e na mesma tag
do `rev` os pacotes (`github:welt-studio/standards#<tag>&path:/<pasta>` nos `package.json` e
`pnpm-workspace.yaml` versionados) e os workflows reutilizáveis
(`welt-studio/standards/.github/workflows/<nome>@<tag>` nos workflows do projeto). O hook reprova a
segunda entrada, a tag por pacote da numeração antiga (`ruff-v2.2.0`) e o pacote ou workflow em
outra tag: versões misturadas rodam código compartilhado (`hooks/repo.py`, `hooks/parsed.py`) de
commits diferentes. Python stdlib, sem dependências.
"""

import re
import sys
from pathlib import Path, PurePosixPath

from repo import git_paths

HOOK = "standards-version"
CONFIG = Path(".pre-commit-config.yaml")
VERSION = re.compile(r"v\d+\.\d+\.\d+")
# A stdlib não tem YAML: a entrada é o `repo` do standards e o `rev` na linha seguinte, a ordem que
# o pre-commit escreve (`pre-commit autoupdate`) e a de todos os projetos.
REPO_LINE = r"^[ \t]*-[ \t]*repo:[ \t]*https://github\.com/welt-studio/standards(?:\.git)?[ \t]*"
REPO = re.compile(REPO_LINE + r"$", re.MULTILINE)
ENTRY = re.compile(REPO_LINE + r"\n[ \t]*rev:[ \t]*['\"]?(?P<rev>[^\s'\"#]+)", re.MULTILINE)
# O pacote (`github:...#<tag>&path:`) e o workflow reutilizável (`.../workflows/x.yml@<tag>`).
PACKAGE = re.compile(
    r"(?:github:welt-studio/standards#|welt-studio/standards/\.github/workflows/[\w.-]+@)"
    r"(?P<ref>[^&\"'\s#]+)"
)
MANIFESTS = ("package.json", "pnpm-workspace.yaml")
WORKFLOWS = PurePosixPath(".github/workflows")


def config_problems(text: str) -> tuple[list[str], str | None]:
    """Os problemas do `.pre-commit-config.yaml` e a versão do projeto (`None` sem uma válida)."""
    entries = len(REPO.findall(text))
    revs = [match["rev"] for match in ENTRY.finditer(text)]
    problems: list[str] = []
    if len(revs) != entries:
        problems.append(f"{CONFIG}: o `rev` na linha logo abaixo do `repo` do standards")
    if entries > 1:
        problems.append(
            f"{CONFIG}: uma entrada só do standards, com todos os hooks (hoje {entries}, "
            f"em {', '.join(sorted(set(revs)))})"
        )
    problems.extend(
        f"{CONFIG}: `rev: {rev}` na versão única `vX.Y.Z` (a tag por pacote é da numeração antiga)"
        for rev in sorted(set(revs))
        if not VERSION.fullmatch(rev)
    )
    version = revs[0] if not problems and revs else None
    return problems, version


def package_problems(manifests: dict[str, str], version: str) -> list[str]:
    """Cada pacote do standards nos manifestos, na versão do `rev`."""
    return [
        f"{path}: `standards#{match['ref']}` na versão do `rev` do pre-commit ({version})"
        for path, text in sorted(manifests.items())
        for match in PACKAGE.finditer(text)
        if match["ref"] != version
    ]


def manifest_paths() -> list[str] | None:
    """Os `package.json`, `pnpm-workspace.yaml` e workflows versionados (`None`, com o motivo, sem
    git)."""
    pathspecs = [*(f"*{name}" for name in MANIFESTS), f"{WORKFLOWS}/*"]
    paths = git_paths(HOOK, ["ls-files", "-z", "--", *pathspecs])
    if paths is None:
        return None
    return [
        path
        for path in paths
        if (PurePosixPath(path).name in MANIFESTS or PurePosixPath(path).parent == WORKFLOWS)
        and Path(path).is_file()
    ]


def main() -> int:
    if not CONFIG.is_file():
        sys.stderr.write(f"{HOOK}: não existe: {CONFIG}\n")
        return 1
    found, version = config_problems(CONFIG.read_text(encoding="utf-8"))
    paths = manifest_paths()
    if version is not None and paths is not None:
        manifests = {path: Path(path).read_text(encoding="utf-8") for path in paths}
        found += package_problems(manifests, version)
    if found:
        sys.stderr.write(f"{HOOK}: fora da versão única do standards:\n")
        sys.stderr.writelines(f"  - {item}\n" for item in found)
    return 1 if found or paths is None else 0


if __name__ == "__main__":
    sys.exit(main())
