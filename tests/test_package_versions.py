"""Os pacotes publicados (`eslint/`, `prettier/`, `tsconfig/`, `vitest/`) têm a mesma versão: a do
standards, que o workflow `Release` lê daqui para criar a tag `v<versão>` (README, "Versão e
publicação"). Este teste reprova o pacote que ficar para trás. `uv run pytest` na raiz deste repo.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# O workflow `Release` lê a versão do primeiro (`eslint/package.json`).
PACKAGES = ("eslint", "prettier", "tsconfig", "vitest")


def version(package: str) -> object:
    manifest: object = json.loads((ROOT / package / "package.json").read_text(encoding="utf-8"))
    return manifest.get("version") if isinstance(manifest, dict) else None


def test_packages_share_one_version() -> None:
    versions = {package: version(package) for package in PACKAGES}
    assert len(set(versions.values())) == 1, versions


def test_published_packages_are_the_listed_ones() -> None:
    published = sorted(path.parent.name for path in ROOT.glob("*/package.json"))
    assert published == sorted(PACKAGES)
