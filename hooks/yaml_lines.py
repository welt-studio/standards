"""Leitura do YAML por linha e indentação, para os hooks que leem config e lockfile: não há YAML na
stdlib. Vale para os arquivos em bloco que o pre-commit e o pnpm escrevem, não para o YAML inteiro.
Python stdlib, sem dependências.
"""

from dataclasses import dataclass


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
