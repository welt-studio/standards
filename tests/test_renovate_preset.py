"""As idades mínimas do `renovate/default.json5` combinam entre si e com a do pnpm deste repo.

O pnpm conta a idade do Node do fim do dia da publicação, e o Renovate do começo: com menos de um
dia a mais que o pnpm, o Renovate propõe o Node que a instalação recusa, e o PR sai sem o lockfile.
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
