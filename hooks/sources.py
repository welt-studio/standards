"""De onde vem cada dependência dos lockfiles, para o hook `audit` (`run_audit.py`).

A fonte aprovada está no `audit/sources.toml`, e a exceção do projeto no `[[source]]` do
`.audit-exceptions.toml`. Além da origem, toda dependência baixada tem de estar presa ao conteúdo: o
hash do arquivo ou o commit do git. O que este módulo não reconhece reprova, em vez de passar
calado. Python stdlib, sem dependências.
"""

import re
import tomllib
from collections.abc import Callable, Iterable, Iterator
from itertools import pairwise, takewhile
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit

import sync_base
from parsed import items, table
from yaml_lines import Line, block, meaningful_lines

APPROVED = sync_base.ROOT / "audit" / "sources.toml"
COMMIT = re.compile(r"\b[0-9a-f]{40}\b")
# O prefixo com que o Cargo diz o tipo da fonte (`git+https://...`).
CARGO_KIND = re.compile(r"^(?:registry|sparse|git)\+")
# A pasta do projeto também diz de onde o pnpm baixa: o lockfile omite a URL do pacote que está no
# endereço padrão do registro configurado.
NPMRC, WORKSPACE = ".npmrc", "pnpm-workspace.yaml"
PACKAGE_JSON, PNPM_LOCKFILE = "package.json", "pnpm-lock.yaml"
NPMRC_REGISTRY = re.compile(r"^\s*(?:@[^:=\s]+:)?registry\s*=\s*(?P<url>\S*)", re.MULTILINE)
WORKSPACE_REGISTRY = re.compile(r"^[\"']?\w*regist(?:ry|ries)[\"']?:", re.IGNORECASE)
PACKAGES = "packages:"
# Uma `resolution:` do `pnpm-lock.yaml`, também a de dentro de uma lista (os binários do Node).
RESOLUTION = re.compile(r"^(?:- +)?(?P<key>resolution:)")
FIELD = re.compile(
    r"(?:^|[{,\s])[\"']?(?P<key>type|integrity|tarball|url|repo|commit|directory)[\"']?:\s*"
    r"(?P<value>'[^']*'|\"[^\"]*\"|[^\s,}]+)"
)
# Escape, âncora e referência do YAML esconderiam um campo da leitura por linha; o pnpm não os usa.
INDIRECT = re.compile(r"[\\&*]")


class Source(NamedTuple):
    """A origem de um pacote; `pinned` é o conteúdo preso por hash ou commit."""

    package: str
    url: str
    pinned: bool


def approved_sources() -> dict[str, list[str]]:
    """O `audit/sources.toml`, que é deste repo: ilegível é bug daqui, e estoura."""
    data = tomllib.loads(APPROVED.read_text(encoding="utf-8"))
    return {tool: [str(url) for url in items(urls)] for tool, urls in data.items()}


def is_under(url: str, base: str) -> bool:
    """`url` é a `base` ou está abaixo dela: o que vem depois começa outra parte da URL, então nem
    um host nem um repositório com o mesmo começo passa."""
    base = base.rstrip("/")
    climbs = ".." in url or "%2e" in url.lower()
    return not climbs and (url == base or url.startswith((f"{base}/", f"{base}?", f"{base}#")))


def is_remote(url: str) -> bool:
    """Fora do repo: o caminho local (`file:`, pasta) já passa pela revisão do próprio projeto."""
    return ":" in url and not url.startswith(("file:", "link:"))


def deeper(lines: list[Line], column: int) -> Iterator[Line]:
    """As primeiras linhas mais recuadas que `column`. O `block` conta do `-` do item, e aqui a
    chave vizinha da `resolution:` (o `targets:`) tem de ficar de fora."""
    return takewhile(lambda line: line.indent > column, lines)


def pnpm_packages(text: str) -> Iterator[list[Line]]:
    """Cada item das seções `packages:` do lockfile (são duas: a do próprio pnpm vem antes), com as
    linhas dele. A seção que não está em bloco sai inteira, para quem lê não a reconhecer."""
    lines = meaningful_lines(text)
    for index, line in enumerate(lines):
        if line.indent or not line.content.startswith(PACKAGES):
            continue
        if line.content not in {PACKAGES, f"{PACKAGES} {{}}"}:
            yield [line]
        section = block(lines, index)
        starts = [at for at, entry in enumerate(section) if entry.indent == section[0].indent]
        for start, end in pairwise([*starts, len(section)]):
            yield section[start:end]


def pnpm_resolution(package: str, body: str) -> Source | None:
    """A origem de uma `resolution:`; `None` se ela não baixa nada de fora do registro. O que não
    tem hash nem origem sai com a URL vazia."""
    # O primeiro valor de cada campo: o do bloco de fora vem antes dos de dentro.
    fields: dict[str, str] = {}
    for field in FIELD.finditer(body):
        fields.setdefault(field["key"], field["value"].strip("'\""))
    if INDIRECT.search(body):
        return Source(package, "", pinned=False)
    # `variations` só agrupa outras `resolution:`, lidas cada uma na linha dela.
    if fields.get("type") in {"variations", "directory"}:
        return None
    url = fields.get("tarball") or fields.get("url") or fields.get("repo") or ""
    hashed = "integrity" in fields
    if hashed and not url:
        return None
    return Source(package, url, hashed or bool(COMMIT.search(fields.get("commit", url))))


def pnpm_sources(text: str) -> Iterator[Source]:
    """As `resolution:` do lockfile, em qualquer dos estilos do YAML que o pnpm e o Prettier
    escrevem. Só com o hash, o pacote é do registro (`registry_problems`)."""
    for lines in pnpm_packages(text):
        package = lines[0].content.split(": ")[0].rstrip(":").strip("'\"")
        found = False
        for number, line in enumerate(lines):
            if match := RESOLUTION.match(line.content):
                found = True
                inner = deeper(lines[number + 1 :], line.indent + match.start("key"))
                body = " ".join([line.content[match.end() :], *(below.content for below in inner)])
                if source := pnpm_resolution(package, body):
                    yield source
        if not found:
            yield Source(package, "", pinned=False)


def workspace_registries(text: str) -> Iterator[str]:
    """Os valores das chaves de registro do `pnpm-workspace.yaml`, em bloco ou em fluxo."""
    lines = meaningful_lines(text)
    for index, line in enumerate(lines):
        if line.indent == 0 and WORKSPACE_REGISTRY.match(line.content):
            for found in [line, *block(lines, index)]:
                words = re.split(r"[\s,{}]+", re.sub(r"[\"']", "", found.content))
                yield from (word for word in words if word and not word.endswith(":"))


def registry_problems(configs: Iterable[Path], allowed: list[str]) -> list[str]:
    """O registro de npm fora da lista, nos `.npmrc` e `pnpm-workspace.yaml` do projeto."""
    problems = []
    for config in configs:
        text = config.read_text(encoding="utf-8")
        if config.name == NPMRC:
            urls = [match["url"].strip("'\"") for match in NPMRC_REGISTRY.finditer(text)]
        else:
            urls = list(workspace_registries(text))
        problems += [
            f"{config}: registry not approved: {urlsplit(url).hostname or url}"
            for url in urls
            if not any(is_under(url, base) for base in allowed)
        ]
    return problems


def uv_sources(text: str) -> Iterator[Source]:
    """O índice, o git ou a URL de cada pacote, e os arquivos que o índice mandou baixar."""
    for raw in items(tomllib.loads(text).get("package")):
        entry = table(raw)
        name = str(entry.get("name"))
        source = table(entry.get("source"))
        if index := source.get("registry"):
            yield Source(name, str(index), pinned=True)
        if git := source.get("git"):
            yield Source(name, str(git), pinned=bool(COMMIT.search(str(git))))
        files = [table(file) for file in [entry.get("sdist"), *items(entry.get("wheels"))]]
        if direct := source.get("url"):
            yield Source(name, str(direct), pinned=any("hash" in file for file in files))
        for file in files:
            if url := file.get("url"):
                yield Source(name, str(url), pinned="hash" in file)


def cargo_sources(text: str) -> Iterator[Source]:
    """O `source` de cada crate; sem ele, é um membro do próprio workspace."""
    for raw in items(tomllib.loads(text).get("package")):
        entry = table(raw)
        if source := entry.get("source"):
            url = CARGO_KIND.sub("", str(source))
            pinned = "checksum" in entry or bool(COMMIT.search(url))
            yield Source(str(entry.get("name")), url, pinned)


def source_problems(
    lock: Path, read: Callable[[str], Iterable[Source]], allowed: list[str]
) -> list[str]:
    """Um problema por pacote e servidor: os vários arquivos de um pacote no mesmo lugar saem numa
    linha só, com a primeira URL."""
    problems: dict[tuple[str, str, str], str] = {}
    try:
        sources = list(read(lock.read_text(encoding="utf-8")))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        return [f"{lock}: {error}"]
    for package, url, pinned in sources:
        if not url:
            kind = "source not recognized"
        elif not is_remote(url):
            continue
        elif not any(is_under(url, base) for base in allowed):
            kind = "source not approved"
        elif not pinned:
            kind = "no hash or commit"
        else:
            continue
        detail = f"{kind}: {url}" if url else kind
        problems.setdefault((package, kind, urlsplit(url).netloc), f"{lock}: {package}: {detail}")
    return list(problems.values())
