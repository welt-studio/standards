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
import json
import re
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import run_audit
import sync_base
from parsed import table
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
PACKAGE_JSON = "package.json"
MANIFESTS = (PACKAGE_JSON, "pnpm-workspace.yaml")
# Os hooks que todo projeto declara na entrada do standards, só com o `id`: a única declaração da
# lista (o `--skip` da CI também a lê). Este primeiro, porque sem ele nada daqui roda no commit.
REQUIRED_HOOKS = (HOOK, sync_base.hook_id(sync_base.JSCPD), sync_base.JSCPD, run_audit.HOOK)
# Os hooks do padrão como o pre-commit os publica: o `stages` de cada um diz que gancho o projeto
# tem de instalar.
MANIFEST = sync_base.ROOT / ".pre-commit-hooks.yaml"
# O estágio que só roda chamado à mão: não pede gancho instalado.
MANUAL_STAGE = "manual"
# O hook local que roda o ESLint nos projetos: em paralelo, o pre-commit abriria um ESLint tipado
# por CPU (cada um com o programa TypeScript inteiro, ~1,5 GB), o que já travou a máquina.
ESLINT_HOOK = "eslint"
# O script do `package.json` que roda o ESLint em todo projeto, e o comando dele: o do pacote
# `@welt-studio/eslint-config`, com um processo por `tsconfig.json` e o limite de memória do padrão.
ESLINT_SCRIPT = "lint:files"
ESLINT_BIN = "welt-eslint"
# O binário do ESLint: chamado direto, escaparia da divisão e do limite.
ESLINT_TOOL = "eslint"
# O que roda outro comando, com as opções dele que levam valor na palavra seguinte: o comando de
# verdade é o que vem depois (`pnpm -C web exec eslint .`).
LAUNCHERS: dict[str, frozenset[str]] = {
    "bash": frozenset(),
    "corepack": frozenset(),
    "cross-env": frozenset(),
    "dlx": frozenset({"--package"}),
    "env": frozenset({"-C", "--chdir", "-u", "--unset"}),
    "exec": frozenset(),
    "node": frozenset({"-r", "--require", "--import", "--env-file"}),
    "npm": frozenset({"-w", "--workspace", "--prefix"}),
    "npx": frozenset({"-p", "--package"}),
    "pnpm": frozenset({"-C", "--dir", "-F", "--filter", "--filter-prod"}),
    "pnpx": frozenset({"--package"}),
    "sh": frozenset(),
    "time": frozenset(),
    "yarn": frozenset({"--cwd"}),
}
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*=.*", re.DOTALL)
# O que separa um comando do outro, como o `shlex` o devolve (`&&`, `||`, `;`, `(`).
SHELL_SEPARATOR = re.compile(r"[;&|()]+")
# O limite de memória do Node escrito no projeto: a memória que falta é do pacote grande demais.
HEAP_FLAG = re.compile(r"--max[-_]old[-_]space[-_]size")
HEAP_PROBLEM = f"sets its own heap limit: `{ESLINT_BIN}` already has one"
# O hook local que confere a formatação, com o comando que é o mesmo em todo projeto. O ESLint do
# padrão não a confere: sem este hook, nada reprovaria o arquivo fora do formato.
PRETTIER_HOOK = "prettier"
PRETTIER_COMMAND = "pnpm exec prettier --write --ignore-unknown"
# As chaves que desligariam o hook do Prettier, ou parte dele, sem mudar o comando.
PRETTIER_REFUSED_KEYS = ("args", "exclude_types", "stages", "types_or")
# O código que o ESLint do padrão confere, e que por isso o Prettier tem de receber.
CODE_PATHSPECS = tuple(f"*.{ext}" for ext in ("ts", "tsx", "mts", "cts", "js", "jsx", "mjs", "cjs"))
# Os estágios em que o commit e a CI (`pre-commit run`) rodam; `commit` é o nome antigo.
COMMIT_STAGES = frozenset({"pre-commit", "commit"})
# A linha que abre uma entrada de `repos:`, com a url.
REPO_ITEM = re.compile(r"-[ \t]*repo:[ \t]*(?P<url>\S+)")
STANDARDS_URL = re.compile(STANDARDS_URL_PATTERN)
# Uma chave de mapeamento no começo do texto (`args:`, `entry:`).
KEY = re.compile(r"(?P<key>[A-Za-z_][\w-]*)[ \t]*:(?:[ \t]|$)")
# Um par `chave: valor` de um item em fluxo (`{id: x, args: [y]}`); o valor vai até a vírgula.
FLOW_PAIR = re.compile(r"(?P<key>[A-Za-z_][\w-]*)[ \t]*:[ \t]*(?P<value>[^,{}]*)")
# O indicador de texto em bloco (`entry: >-`): o valor é o que vem nas linhas de baixo.
BLOCK_SCALAR = re.compile(r"[|>][+\-\d]*")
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


def simple_commands(command: str) -> list[list[str]]:
    """As palavras de cada comando de uma linha de shell, separadas pelos operadores."""
    line = command.replace("\\\n", " ").replace("\n", " ; ")
    lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        words = list(lexer)
    except ValueError:  # aspas sem par: o shell também recusaria
        words = line.split()
    commands: list[list[str]] = [[]]
    for word in words:
        if SHELL_SEPARATOR.fullmatch(word):
            commands.append([])
        else:
            commands[-1].append(word)
    return commands


def without_launchers(words: list[str]) -> list[str]:
    """As palavras a partir do comando de verdade, sem as variáveis de ambiente e os `LAUNCHERS`
    com as opções deles."""
    value_options: frozenset[str] | None = None  # `None`: nenhum lançador até aqui
    index = 0
    while index < len(words):
        word = words[index]
        if value_options is not None and word.startswith("-"):
            index += 2 if word in value_options else 1
        elif ASSIGNMENT.fullmatch(word):
            index += 1
        elif (name := PurePosixPath(word).name) in LAUNCHERS:
            value_options = LAUNCHERS[name]
            index += 1
        else:
            break
    return words[index:]


def eslint_calls(command: str) -> set[str]:
    """Como uma linha de shell roda o ESLint: direto (`eslint`), pelo comando do padrão
    (`ESLINT_BIN`) ou pelo script (`ESLINT_SCRIPT`). Só conta o que está no lugar do comando: uma
    pasta ou um pacote chamado `eslint` é argumento."""
    calls: set[str] = set()
    for words in simple_commands(command):
        called = without_launchers(words)
        if not called:
            continue
        if re.search(r"\s", called[0]):  # o texto do `bash -c`
            calls |= eslint_calls(called[0])
            continue
        if called[0] == "run":
            called = [word for word in called[1:] if not word.startswith("-")]
            calls |= {ESLINT_SCRIPT} & set(called[:1])
            continue
        # O binário por qualquer caminho, com a versão do `npx eslint@10`.
        name = PurePosixPath(called[0]).name.partition("@")[0].removesuffix(".js")
        calls |= {ESLINT_TOOL, ESLINT_BIN, ESLINT_SCRIPT} & {name}
    return calls


def script_problems(path: str, text: str) -> list[str]:
    """Os scripts de um `package.json` que rodam o ESLint sem passar pelo `welt-eslint`, ou com
    limite de memória próprio."""
    try:
        scripts = table(table(json.loads(text)).get("scripts"))
    except json.JSONDecodeError as error:
        return [f"{path}: invalid JSON ({error})"]
    problems: list[str] = []
    for name, value in scripts.items():
        command = str(value)
        calls = eslint_calls(command)
        if name == ESLINT_SCRIPT and command != ESLINT_BIN:
            problems.append(f"{path}: script `{name}` must be exactly `{ESLINT_BIN}`")
        elif ESLINT_TOOL in calls:
            problems.append(
                f"{path}: script `{name}` runs `eslint` directly: call `pnpm run {ESLINT_SCRIPT}`"
            )
        elif calls and HEAP_FLAG.search(command):
            problems.append(f"{path}: script `{name}` {HEAP_PROBLEM}")
    return problems


def eslint_script_problems(manifests: dict[str, str]) -> list[str]:
    """O ESLint dos `package.json` pelo `welt-eslint`."""
    return [
        problem
        for path, text in sorted(manifests.items())
        if PurePosixPath(path).name == PACKAGE_JSON
        for problem in script_problems(path, text)
    ]


@dataclass(frozen=True)
class Hook:
    """Um item da lista `hooks:` de uma entrada de `repos:` (`id` `None`: não dá para lê-lo), com as
    chaves além do `id`."""

    id: str | None
    fields: dict[str, str]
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
    """O texto sem as aspas; entre aspas duplas, a barra vem escapada (`"\\\\.ts$"`)."""
    text = value.strip()
    if text.startswith('"'):
        text = text.replace("\\\\", "\\")
    return text.strip("'\"")


def key_values(lines: list[Line], column: int) -> dict[str, str]:
    """As chaves na coluna `column`, cada uma com o valor inteiro: o da linha dela e o das linhas de
    baixo (texto em bloco, `entry: >-`, ou lista), juntos por espaço, ou por quebra de linha no
    texto literal (`entry: |`), em que cada linha é um comando."""
    parts: dict[str, list[str]] = {}
    literal: set[str] = set()
    current: list[str] = []
    for line in lines:
        if line.indent == column and (match := KEY.match(line.content)):
            value = line.content[match.end() :].strip()
            current = parts[match["key"]] = [] if BLOCK_SCALAR.fullmatch(value) else [value]
            if value.startswith("|"):
                literal.add(match["key"])
        else:
            current.append(line.content)
    return {
        key: unquote(("\n" if key in literal else " ").join(value)) for key, value in parts.items()
    }


def parse_item(lines: list[Line], standards: bool) -> Hook:
    """Um hook a partir das linhas do item: em bloco (`- id: x`, chaves na coluna do primeiro) ou em
    fluxo (`- {id: x, ...}`)."""
    first = lines[0].content.removeprefix("-").lstrip()
    if first.startswith("{"):
        flow = " ".join(line.content for line in lines)
        fields = {match["key"]: unquote(match["value"]) for match in FLOW_PAIR.finditer(flow)}
    else:
        column = lines[0].indent + len(lines[0].content) - len(first)
        fields = key_values([Line(column, first), *lines[1:]], column)
    hook_id = fields.pop("id", "") or None
    return Hook(hook_id, fields, standards)


def repo_hooks(entry: list[Line]) -> list[Hook]:
    """Os hooks de uma entrada de `repos:` (a linha do `- repo:` e o conteúdo dela). Um `hooks:` em
    fluxo com itens vira um hook sem `id`, que reprova."""
    repo = REPO_ITEM.fullmatch(entry[0].content)
    standards = bool(repo and STANDARDS_URL.fullmatch(unquote(repo["url"])))
    for index, line in enumerate(entry):
        if line.content.startswith("hooks:"):
            if line.content.removeprefix("hooks:").strip() not in ("", "[]"):
                return [Hook(None, {}, standards)]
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
    listed = key_list(lines, "default_stages")
    if listed is not None and not set(listed) & COMMIT_STAGES:
        return [
            (
                f"{CONFIG}: `default_stages` without `pre-commit` takes the required "
                "hooks out of the commit and the CI"
            )
        ]
    return []


def key_list(lines: list[Line], key: str, indent: int = 0) -> list[str] | None:
    """Os valores da lista `key:` na coluna `indent` (o topo, sem ela), em fluxo (`[a, b]`) ou em
    bloco; `None` sem a chave."""
    for index, line in enumerate(lines):
        if line.indent == indent and line.content.startswith(f"{key}:"):
            value = line.content.removeprefix(f"{key}:").strip()
            listed = (
                value.strip("[]").split(",")
                if value
                else [item[0].content.removeprefix("-") for item in items(block(lines, index))]
            )
            return [unquote(entry) for entry in listed if entry.strip()]
    return None


def published_stages() -> dict[str, list[str] | None]:
    """O `stages` de cada hook do manifesto publicado (`None`: sem a chave, o padrão do
    pre-commit)."""
    stages: dict[str, list[str] | None] = {}
    for item in items(meaningful_lines(MANIFEST.read_text(encoding="utf-8"))):
        hook = parse_item(item, standards=True)
        if hook.id is not None:
            keys = item[1:]
            stages[hook.id] = key_list(keys, "stages", keys[0].indent) if keys else None
    return stages


def install_problems(lines: list[Line]) -> list[str]:
    """O `default_install_hook_types` com o gancho de cada hook obrigatório que não roda no commit
    (pelo `stages` dele no manifesto publicado; o `manual` não pede gancho): sem ele, o
    `pre-commit install` deixa esse hook sem rodar na máquina."""
    published = published_stages()
    needed: dict[str, list[str]] = {}
    for hook_id in REQUIRED_HOOKS:
        for stage in published.get(hook_id) or []:
            if stage not in COMMIT_STAGES and stage != MANUAL_STAGE:
                needed.setdefault(stage, []).append(hook_id)
    installed = key_list(lines, "default_install_hook_types") or []
    unpublished = [
        f"{MANIFEST.name}: required hook `{hook_id}` is not published by the standards"
        for hook_id in REQUIRED_HOOKS
        if hook_id not in published
    ]
    return unpublished + [
        f"{CONFIG}: `default_install_hook_types` without `{stage}`: `pre-commit install` "
        f"leaves out the hook where the required {', '.join(f'`{h}`' for h in hook_ids)} runs"
        for stage, hook_ids in needed.items()
        if stage not in installed
    ]


def serial_problems(hooks: list[Hook]) -> list[str]:
    """Todo hook local do ESLint com `require_serial: true`."""
    return [
        (
            f"{CONFIG}: hook `{hook.id}` without `require_serial: true`: "
            "pre-commit would run one typed ESLint per CPU (~1.5 GB each)"
        )
        for hook in hooks
        if is_eslint(hook) and hook.fields.get("require_serial", "").lower() != "true"
    ]


def eslint_entry_problems(hooks: list[Hook]) -> list[str]:
    """Todo hook local do ESLint pelo script `lint:files`, sem limite de memória próprio: é o que
    garante o mesmo comando no commit, na CI e à mão."""
    problems: list[str] = []
    for hook in hooks:
        if not is_eslint(hook):
            continue
        entry = hook.fields.get("entry", "")
        if eslint_calls(entry) != {ESLINT_SCRIPT}:
            problems.append(f"{CONFIG}: hook `{hook.id}` must run `pnpm run {ESLINT_SCRIPT}`")
        if HEAP_FLAG.search(entry):
            problems.append(f"{CONFIG}: hook `{hook.id}` {HEAP_PROBLEM}")
    return problems


def is_eslint(hook: Hook) -> bool:
    """O hook local que roda o ESLint, pelo `id` ou pelo comando (qualquer `id`)."""
    runs_eslint = bool(eslint_calls(hook.fields.get("entry", "")))
    return not hook.standards and (hook.id == ESLINT_HOOK or runs_eslint)


def is_prettier(hook: Hook) -> bool:
    """O hook local do Prettier, pelo `id` ou pelo comando."""
    runs_prettier = PRETTIER_COMMAND in hook.fields.get("entry", "")
    return not hook.standards and (hook.id == PRETTIER_HOOK or runs_prettier)


def required_prettier(hooks: list[Hook]) -> list[Hook]:
    """Os hooks do Prettier que o projeto não pode afrouxar nem pular: os do projeto com ESLint."""
    if not any(is_eslint(hook) for hook in hooks):
        return []
    return [hook for hook in hooks if is_prettier(hook)]


def selects(hook: Hook, path: str) -> bool:
    """O `files` e o `exclude` do hook, como o pre-commit os aplica (`re.search`)."""
    fields = hook.fields
    return bool(re.search(fields.get("files", ""), path)) and not re.search(
        fields.get("exclude", "^$"), path
    )


def filter_problems(hook: Hook) -> list[str]:
    """As chaves que tirariam arquivo do Prettier sem aparecer no comando: só `files`, `exclude`
    (que `prettier_problems` confere contra os arquivos) e `types: [text]` passam."""
    problems = [
        f"{CONFIG}: hook `{hook.id}` takes no `{key}`: it formats every text file"
        for key in PRETTIER_REFUSED_KEYS
        if key in hook.fields
    ]
    types = set(re.findall(r"\w[\w-]*", hook.fields.get("types", "text")))
    if types != {"text"}:
        problems.append(f"{CONFIG}: hook `{hook.id}` takes only `types: [text]`")
    return problems


def prettier_problems(hooks: list[Hook], code_paths: list[str]) -> list[str]:
    """No projeto com ESLint, o hook local do Prettier com o comando do padrão, no commit e na CI,
    em todo arquivo de `code_paths` (o JS/TS versionado) que o hook do ESLint recebe."""
    eslint = [hook for hook in hooks if is_eslint(hook)]
    if not eslint:
        return []
    prettier = required_prettier(hooks)
    if not prettier:
        return [
            (
                f"{CONFIG}: hook `{eslint[0].id}` without the `{PRETTIER_HOOK}` hook: "
                "nothing else checks the formatting"
            )
        ]
    problems = [
        f"{CONFIG}: hook `{hook.id}` must run `{PRETTIER_COMMAND}`"
        for hook in prettier
        if PRETTIER_COMMAND not in hook.fields.get("entry", "")
    ]
    problems.extend(problem for hook in prettier for problem in filter_problems(hook))
    unformatted = [
        path
        for path in code_paths
        if any(selects(hook, path) for hook in eslint)
        and not any(selects(hook, path) for hook in prettier)
    ]
    if unformatted:
        problems.append(
            f"{CONFIG}: the `{PRETTIER_HOOK}` hook leaves out {len(unformatted)} file(s) that "
            f"ESLint checks (`{unformatted[0]}`): nothing else checks their formatting"
        )
    return problems


def hook_problems(text: str, code_paths: list[str]) -> list[str]:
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
        f"{', '.join(f'`{key}`' for key in sorted(hook.fields))})"
        for hook in hooks
        if hook.standards and hook.id in REQUIRED_HOOKS and hook.fields
    )
    problems.extend(
        f"{CONFIG}: required hook `{hook.id}` declared outside the standards entry "
        "(use the published one)"
        for hook in hooks
        if not hook.standards and hook.id in REQUIRED_HOOKS
    )
    return [
        *problems,
        *stages_problems(lines),
        *install_problems(lines),
        *serial_problems(hooks),
        *eslint_entry_problems(hooks),
        *prettier_problems(hooks, code_paths),
    ]


def skip_problems(skip: str, text: str) -> list[str]:
    """Os hooks obrigatórios no `skip` da CI (`SKIP` do pre-commit, ids separados por vírgula), com
    o do Prettier no projeto que tem ESLint."""
    prettier = [hook.id for hook in required_prettier(parse_hooks(meaningful_lines(text)))]
    skipped = {hook.strip() for hook in skip.split(",")}
    return [
        f"`skip`: required hook `{hook}` cannot be skipped"
        for hook in (*REQUIRED_HOOKS, *prettier)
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
    code_paths = git_paths(HOOK, ["ls-files", "-z", "--", *CODE_PATHSPECS])
    if code_paths is None:
        return 1
    hook_issues = hook_problems(text, code_paths) + skip_problems(args.skip, text)
    report("required hooks of the standards", hook_issues)
    if args.hooks_only:
        found = entry_problems(text)[0]
        report("outside the single entry of the standards", found)
        return 1 if found or hook_issues else 0
    found, version = config_problems(text)
    paths = manifest_paths()
    script_issues: list[str] = []
    if version is not None and paths is not None:
        manifests = {path: Path(path).read_text(encoding="utf-8") for path in paths}
        found += package_problems(manifests, version)
        script_issues = eslint_script_problems(manifests)
    report("outside the single version of the standards", found)
    report("ESLint outside the standards command", script_issues)
    return 1 if found or hook_issues or script_issues or paths is None else 0


if __name__ == "__main__":
    sys.exit(main())
