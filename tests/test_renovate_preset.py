"""O que o `renovate/default.json5` repete de outro lugar deste repo continua igual a ele.

As idades mínimas: o pnpm conta a do Node do fim do dia da publicação, e o Renovate do começo. Com
menos de um dia a mais que o pnpm, o Renovate propõe o Node que a instalação recusa, e o PR sai sem
o lockfile. O limite do TypeScript: acima do que o `typescript-eslint` aceita, o ESLint tipado não
roda.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MINUTES_PER_DAY = 24 * 60
PRESET = (ROOT / "renovate" / "default.json5").read_text(encoding="utf-8")


def days(pattern: str) -> int:
    found = re.findall(pattern, PRESET, re.MULTILINE)
    assert len(found) == 1, f"default.json5: `{pattern}` casou {len(found)} vezes"
    return int(found[0])


def test_minimum_ages_match_pnpm() -> None:
    workspace = (ROOT / "pnpm-workspace.yaml").read_text(encoding="utf-8")
    pnpm = re.search(r"^minimumReleaseAge: (\d+)$", workspace, re.MULTILINE)
    assert pnpm, "pnpm-workspace.yaml: falta o `minimumReleaseAge`"
    general = days(r'^  minimumReleaseAge: "(\d+) days",$')
    assert general * MINUTES_PER_DAY == int(pnpm[1])
    assert days(r'matchDepNames: \["node"\],\s+minimumReleaseAge: "(\d+) days"') == general + 1


def test_typescript_stops_where_the_linter_stops() -> None:
    """O limite do TypeScript é o do peer do `typescript-eslint` que este repo instala."""
    lockfile = (ROOT / "pnpm-lock.yaml").read_text(encoding="utf-8")
    package = re.search(r"^  typescript-eslint@[\d.]+:\n(?:    .*\n)+", lockfile, re.MULTILINE)
    assert package, "pnpm-lock.yaml: falta o `typescript-eslint`"
    peer = re.search(r"typescript: '[^']*(<[\d.]+)'", package[0])
    assert peer, "typescript-eslint: o peer do `typescript` sem limite de cima"
    rule = re.search(r'matchPackageNames: \["typescript"\],\s+allowedVersions: "(.+)"', PRESET)
    assert rule, "default.json5: falta a regra do `typescript`"
    assert rule[1] == peer[1]
