"""Leitura do YAML por linha e indentação, para os hooks que leem config e lockfile: não há YAML na
stdlib. Vale para os arquivos em bloco que o pre-commit e o pnpm escrevem, não para o YAML inteiro.
Python stdlib, sem dependências.
"""

import re
from dataclasses import dataclass

# A chave e o valor de uma linha, com ou sem aspas na chave (`"@scope/pacote": ^1.0.0`).
MAPPING = re.compile(r"(?P<quote>[\"']?)(?P<key>[^\"']+?)(?P=quote)\s*:(?:\s+(?P<value>.*))?$")


@dataclass(frozen=True)
class Line:
    indent: int
    content: str


@dataclass(frozen=True)
class Entry:
    """Uma chave e o valor escrito na linha dela (vazio quando o conteúdo vem nas de baixo)."""

    index: int
    key: str
    value: str


def strip_comment(raw: str) -> str:
    """A linha sem o comentário: o `#` no começo ou depois de espaço, fora de aspas."""
    # O caminho comum: um lockfile tem mais de 10 mil linhas, quase todas sem `#`.
    if "#" not in raw:
        return raw.rstrip()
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


def entries(lines: list[Line], start: int, end: int, indent: int) -> list[Entry]:
    """As chaves de `lines[start:end]` na coluna `indent`, com o índice de cada uma em `lines`."""
    return [
        Entry(index, match["key"], match["value"] or "")
        for index in range(start, end)
        if lines[index].indent == indent and (match := MAPPING.match(lines[index].content))
    ]


def top_level(lines: list[Line], key: str) -> list[Entry]:
    """A chave de primeiro nível, em cada documento do arquivo (o lockfile do pnpm tem dois)."""
    return [entry for entry in entries(lines, 0, len(lines), 0) if entry.key == key]


def children(lines: list[Line], parent: Entry) -> list[Entry]:
    """As chaves diretas de `parent`."""
    start = parent.index + 1
    end = start + len(block(lines, parent.index))
    return entries(lines, start, end, lines[start].indent) if end > start else []
