"""Leitura tipada do que o `tomllib` e o `json` devolvem: os hooks conferem config de projeto, que
pode faltar ou vir com o tipo errado, e cada valor lido passa por aqui antes de ser usado.

Os dois parsers devolvem valor sem tipo; a tabela tem chave sempre em texto (TOML e JSON não têm
outra), e o resto é conferido por quem lê. O `isinstance` estreita o valor, sem `cast`. Python
stdlib, sem dependências.
"""

import re

# Tabela de TOML ou objeto de JSON já lido.
type Table = dict[str, object]

# A versão exata, que o `version_key` sabe comparar.
EXACT_VERSION = re.compile(r"\d+\.\d+\.\d+")


def table(value: object) -> Table:
    """`value` como tabela; vazia quando falta ou é de outro tipo."""
    return value if isinstance(value, dict) else {}


def items(value: object) -> list[object]:
    """`value` como lista; vazia quando falta ou é de outro tipo."""
    return value if isinstance(value, list) else []


def version_key(version: str) -> tuple[int, ...]:
    """A versão exata (`1.98.0`) como números, para comparar: em texto, a `1.100` viria antes."""
    return tuple(int(part) for part in version.split("."))
