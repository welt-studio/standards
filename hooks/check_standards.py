#!/usr/bin/env python3
"""Hook `standards-version`: o projeto usa uma versão só do standards.

Hooks, pacotes e preset saem juntos numa tag `vX.Y.Z` (README, "Versão e publicação"). No projeto,
isso é uma entrada só do standards no `.pre-commit-config.yaml`, com todos os hooks, e na mesma tag
do `rev` os pacotes (`github:welt-studio/standards#<tag>&path:/<pasta>` nos `package.json` e
`pnpm-workspace.yaml` versionados) e os workflows reutilizáveis
(`welt-studio/standards/.github/workflows/<nome>@<tag>` nos workflows do projeto). O hook reprova a
segunda entrada, a tag por pacote da numeração antiga (`ruff-v2.2.0`) e o pacote ou workflow em
outra tag: versões misturadas rodam código compartilhado (`hooks/repo.py`, `hooks/parsed.py`) de
commits diferentes.

Também reprova a entrada do standards sem um hook obrigatório (`REQUIRED_HOOKS`), o hook obrigatório
com chave além do `id` (um `entry`, `exclude` ou `stages` próprio o desliga calado) e o hook
obrigatório declarado fora dela (o `jscpd` local de antes). Na CI o `standards.yml` roda este
script da versão do workflow, com `--skip`, declarado o hook ou não: o hook obrigatório não vai no
`skip`. O preflight de um ref do standards (no `welt-studio/renovate`) roda com `--hooks-only`: o
`rev` lá é um commit, então fica só a conferência dos hooks obrigatórios e da entrada única.
Python stdlib, sem dependências.
"""

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import run_audit
import sync_base
from repo import git_paths

HOOK = "standards-version"
CONFIG = Path(".pre-commit-config.yaml")
VERSION = re.compile(r"v\d+\.\d+\.\d+")
# A stdlib não tem YAML: a entrada é o `repo` do standards e o `rev` na linha seguinte, a ordem que
# o pre-commit escreve (`pre-commit autoupdate`) e a de todos os projetos.
# A url do standards, nas duas leituras do `.pre-commit-config.yaml` (por regex e por indentação).
STANDARDS_URL_PATTERN = r"https://github\.com/welt-studio/standards(?:\.git)?"
# A url com ou sem aspas, e a linha com ou sem `\r` (CRLF): como o pre-commit a lê.
REPO_LINE = r"^[ \t]*-[ \t]*repo:[ \t]*['\"]?" + STANDARDS_URL_PATTERN + r"['\"]?[ \t]*\r?"
REPO = re.compile(REPO_LINE + r"$", re.MULTILINE)
ENTRY = re.compile(REPO_LINE + r"\n[ \t]*rev:[ \t]*['\"]?(?P<rev>[^\s'\"#]+)", re.MULTILINE)
# O pacote (`github:...#<tag>&path:`) e o workflow reutilizável (`.../workflows/x.yml@<tag>`).
PACKAGE = re.compile(
    r"(?:github:welt-studio/standards#|welt-studio/standards/\.github/workflows/[\w.-]+@)"
    r"(?P<ref>[^&\"'\s#]+)"
)
MANIFESTS = ("package.json", "pnpm-workspace.yaml")
# Os hooks que todo projeto declara na entrada do standards, só com o `id`: a única declaração da
# lista (o `--skip` da CI também a lê). Este primeiro, porque sem ele nada daqui roda no commit.
REQUIRED_HOOKS = (HOOK, sync_base.hook_id(sync_base.JSCPD), sync_base.JSCPD, run_audit.HOOK)
# O gancho do git em que a auditoria roda: sem ele no `default_install_hook_types`, o
# `pre-commit install` não o instala e o hook obrigatório nunca roda na máquina.
PUSH_STAGE = "pre-push"
# Os estágios em que o commit e a CI (`pre-commit run`) rodam; `commit` é o nome antigo.
COMMIT_STAGES = frozenset({"pre-commit", "commit"})
# A linha que abre uma entrada de `repos:`, com a url.
REPO_ITEM = re.compile(r"-[ \t]*repo:[ \t]*(?P<url>\S+)")
STANDARDS_URL = re.compile(STANDARDS_URL_PATTERN)
# Uma chave de mapeamento no começo do texto (`args:`, `entry:`).
KEY = re.compile(r"(?P<key>[A-Za-z_][\w-]*)[ \t]*:(?:[ \t]|$)")
# Um par `chave: valor` de um item em fluxo (`{id: x, args: [y]}`); o valor vai até a vírgula.
FLOW_PAIR = re.compile(r"(?P<key>[A-Za-z_][\w-]*)[ \t]*:[ \t]*(?P<value>[^,{}]*)")
WORKFLOWS = PurePosixPath(".github/workflows")


def entry_problems(text: str) -> tuple[list[str], list[str]]:
    """A entrada única do standards, com o `rev` logo abaixo do `repo`, e os `rev` lidos. Sem olhar
    a forma do `rev`: no preflight ele é um commit."""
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
    return problems, revs


def config_problems(text: str) -> tuple[list[str], str | None]:
    """Os problemas do `.pre-commit-config.yaml` e a versão do projeto (`None` sem uma válida): a
    entrada única, na tag `vX.Y.Z`."""
    problems, revs = entry_problems(text)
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


@dataclass(frozen=True)
class Hook:
    """Um item da lista `hooks:` de uma entrada de `repos:` (`id` `None`: não dá para lê-lo), com as
    chaves além do `id`."""

    id: str | None
    keys: frozenset[str]
    standards: bool


@dataclass(frozen=True)
class Line:
    indent: int
    content: str


def strip_comment(raw: str) -> str:
    """A linha sem o comentário: o `#` no começo ou depois de espaço, fora de aspas."""
    quote = ""
    for index, char in enumerate(raw):
        if quote:
            if char == quote:
                quote = ""
        elif char in "'\"":
            quote = char
        elif char == "#" and (index == 0 or raw[index - 1].isspace()):
            return raw[:index].rstrip()
    return raw.rstrip()


def meaningful_lines(text: str) -> list[Line]:
    """As linhas com conteúdo, sem as em branco e as só de comentário, e sem comentário no fim."""
    stripped = (strip_comment(raw) for raw in text.splitlines())
    return [Line(len(line) - len(line.lstrip()), line.strip()) for line in stripped if line.strip()]


def block(lines: list[Line], start: int) -> list[Line]:
    """O conteúdo de `lines[start]`: as linhas mais indentadas logo depois dela. De uma chave (linha
    que não é item `-`), também os itens `-` na coluna dela: o YAML aceita a lista de uma chave na
    indentação da chave, como o `pre-commit sample-config` escreve."""
    head = lines[start]
    key = not head.content.startswith("-")
    end = start + 1
    while end < len(lines) and (
        lines[end].indent > head.indent
        or (key and lines[end].indent == head.indent and lines[end].content.startswith("-"))
    ):
        end += 1
    return lines[start + 1 : end]


def items(lines: list[Line]) -> list[list[Line]]:
    """Os itens de uma lista em bloco: cada `-` na indentação do primeiro, com o conteúdo dele."""
    if not lines:
        return []
    indent = lines[0].indent
    return [
        [line, *block(lines, index)]
        for index, line in enumerate(lines)
        if line.indent == indent and line.content.startswith("-")
    ]


def unquote(value: str) -> str:
    return value.strip().strip("'\"")


def parse_item(lines: list[Line], standards: bool) -> Hook:
    """Um hook a partir das linhas do item: em bloco (`- id: x`, chaves na coluna do primeiro) ou em
    fluxo (`- {id: x, ...}`)."""
    first = lines[0].content.removeprefix("-").lstrip()
    if first.startswith("{"):
        flow = " ".join(line.content for line in lines)
        fields = {match["key"]: unquote(match["value"]) for match in FLOW_PAIR.finditer(flow)}
    else:
        column = lines[0].indent + len(lines[0].content) - len(first)
        contents = [first, *(line.content for line in lines[1:] if line.indent == column)]
        fields = {
            match["key"]: unquote(content[match.end() :])
            for content in contents
            if (match := KEY.match(content))
        }
    hook_id = fields.pop("id", "") or None
    return Hook(hook_id, frozenset(fields), standards)


def repo_hooks(entry: list[Line]) -> list[Hook]:
    """Os hooks de uma entrada de `repos:` (a linha do `- repo:` e o conteúdo dela). Um `hooks:` em
    fluxo com itens vira um hook sem `id`, que reprova."""
    repo = REPO_ITEM.fullmatch(entry[0].content)
    standards = bool(repo and STANDARDS_URL.fullmatch(unquote(repo["url"])))
    for index, line in enumerate(entry):
        if line.content.startswith("hooks:"):
            if line.content.removeprefix("hooks:").strip() not in ("", "[]"):
                return [Hook(None, frozenset(), standards)]
            return [parse_item(item, standards) for item in items(block(entry, index))]
    return []


def parse_hooks(lines: list[Line]) -> list[Hook]:
    """Os hooks de cada entrada de `repos:` (sem YAML na stdlib: pela indentação, a forma do
    pre-commit e de todos os projetos)."""
    return [
        hook
        for index, line in enumerate(lines)
        if REPO_ITEM.fullmatch(line.content)
        for hook in repo_hooks([line, *block(lines, index)])
    ]


def stages_problems(lines: list[Line]) -> list[str]:
    """O `default_stages` do topo sem o estágio do commit: tiraria do commit e da CI todo hook sem
    `stages` próprio, os obrigatórios inclusive."""
    listed = top_level_list(lines, "default_stages")
    if listed is not None and not set(listed) & COMMIT_STAGES:
        return [
            (
                f"{CONFIG}: `default_stages` without `pre-commit` takes the required "
                "hooks out of the commit and the CI"
            )
        ]
    return []


def top_level_list(lines: list[Line], key: str) -> list[str] | None:
    """Os valores da lista `key:` do topo, em fluxo (`[a, b]`) ou em bloco; `None` sem a chave."""
    for index, line in enumerate(lines):
        if line.indent == 0 and line.content.startswith(f"{key}:"):
            value = line.content.removeprefix(f"{key}:").strip()
            listed = (
                value.strip("[]").split(",")
                if value
                else [item[0].content.removeprefix("-") for item in items(block(lines, index))]
            )
            return [unquote(stage) for stage in listed]
    return None


def install_problems(lines: list[Line]) -> list[str]:
    """O `pre-push` no `default_install_hook_types`: é onde o hook `audit` roda."""
    installed = top_level_list(lines, "default_install_hook_types")
    if installed is not None and PUSH_STAGE in installed:
        return []
    return [
        (
            f"{CONFIG}: `default_install_hook_types` without `{PUSH_STAGE}`: `pre-commit install` "
            f"leaves out the hook where the required `{run_audit.HOOK}` runs"
        )
    ]


def hook_problems(text: str) -> list[str]:
    """Os hooks obrigatórios na entrada do standards, só com o `id`, e em nenhum outro lugar. Nem
    `args` (no jscpd afrouxaria a regra: `--threshold`, `--ignore`), nem `name`: uma regra só, sem
    lista de chave inofensiva para manter."""
    entries = len(REPO.findall(text))
    if entries > 1:
        return []  # a segunda entrada já reprova (`config_problems`); conferir uma delas engana
    if not entries:
        return [f"{CONFIG}: no standards entry (`repo: https://github.com/welt-studio/standards`)"]
    lines = meaningful_lines(text)
    hooks = parse_hooks(lines)
    declared = {hook.id for hook in hooks if hook.standards}
    problems = [
        f"{CONFIG}: hook item without a readable `id` (write it as `- id: <hook>`, in block style)"
        for hook in hooks
        if hook.id is None
    ]
    problems.extend(
        f"{CONFIG}: required hook `{hook}` missing from the standards entry"
        for hook in REQUIRED_HOOKS
        if hook not in declared
    )
    problems.extend(
        f"{CONFIG}: required hook `{hook.id}` takes no key besides `id` (found: "
        f"{', '.join(f'`{key}`' for key in sorted(hook.keys))})"
        for hook in hooks
        if hook.standards and hook.id in REQUIRED_HOOKS and hook.keys
    )
    problems.extend(
        f"{CONFIG}: required hook `{hook.id}` declared outside the standards entry "
        "(use the published one)"
        for hook in hooks
        if not hook.standards and hook.id in REQUIRED_HOOKS
    )
    return problems + stages_problems(lines) + install_problems(lines)


def skip_problems(skip: str) -> list[str]:
    """Os hooks obrigatórios no `skip` da CI (`SKIP` do pre-commit, ids separados por vírgula)."""
    skipped = {hook.strip() for hook in skip.split(",")}
    return [
        f"`skip`: required hook `{hook}` cannot be skipped"
        for hook in REQUIRED_HOOKS
        if hook in skipped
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


def report(header: str, problems: list[str]) -> None:
    if problems:
        sys.stderr.write(f"{HOOK}: {header}:\n")
        sys.stderr.writelines(f"  - {item}\n" for item in problems)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=HOOK)
    parser.add_argument("--skip", default="", help="the `skip` input of standards.yml, in the CI")
    parser.add_argument(
        "--hooks-only",
        action="store_true",
        help="only the required hooks and the single entry, for a `rev` that is not a tag "
        "(the preflight of a standards ref)",
    )
    args = parser.parse_args(argv)
    if not CONFIG.is_file():
        sys.stderr.write(f"{HOOK}: não existe: {CONFIG}\n")
        return 1
    text = CONFIG.read_text(encoding="utf-8")
    hook_issues = hook_problems(text) + skip_problems(args.skip)
    report("required hooks of the standards", hook_issues)
    if args.hooks_only:
        found = entry_problems(text)[0]
        report("outside the single entry of the standards", found)
        return 1 if found or hook_issues else 0
    found, version = config_problems(text)
    paths = manifest_paths()
    if version is not None and paths is not None:
        manifests = {path: Path(path).read_text(encoding="utf-8") for path in paths}
        found += package_problems(manifests, version)
    report("outside the single version of the standards", found)
    return 1 if found or hook_issues or paths is None else 0


if __name__ == "__main__":
    sys.exit(main())
