# Standards

Os padrões de desenvolvimento da Welt Studio (lint, tipos, formatação, duplicação, testes,
dependências Python, scripts de instalação do pnpm e a política de versões do Renovate), declarados
uma vez para todos os projetos.

## Desenvolver este repo

O standards segue o padrão que publica, com os mesmos hooks dos projetos
(`.pre-commit-config.yaml`); os hooks `*-base` rodam os scripts deste working tree, e
as cópias que eles geram na raiz (`ruff-base.toml`, `pyright-base.json`, `.prettierignore`,
`.jscpd.json`) não se editam.

| Parte                                       | Onde                                                                                                                                    |
| ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| Scripts dos hooks (stdlib, sem dependência) | `hooks/`; testes em `tests/` (os dois em strict no Pyright)                                                                             |
| Ferramentas do Python                       | `pyproject.toml` da raiz (grupo `dev`), só ambiente de desenvolvimento: `uv sync`                                                       |
| Pacotes publicados                          | `eslint/`, `prettier/`, `tsconfig/`, `vitest/`, num workspace pnpm na raiz; o `package.json` da raiz é só o ambiente de desenvolvimento |

```sh
uv sync && pnpm install
uv run pre-commit install      # os três ganchos vêm do `default_install_hook_types`
uv run pytest                  # testes dos hooks, com a cobertura e o piso (`--cov` no `addopts`)
pnpm test                      # testes dos pacotes (ESLint, Prettier, tsconfig, Vitest)
```

O workflow `Test` roda os hooks no repo inteiro e os testes em todo push e PR, como o padrão de
pre-commit dos projetos (abaixo) pede.

Os débitos do próprio standards ficam em `docs/TECH_DEBT.md`.

## Pre-commit: o padrão dos projetos

O `.pre-commit-config.yaml` deste repo é a referência para o dos projetos. Além dos hooks de cada
padrão (seções abaixo), todo projeto tem:

```yaml
# Os três ganchos num `uv run pre-commit install` só, sem flag. A lista substitui o padrão do
# pre-commit: sem o `commit-msg`, o conventional-pre-commit nunca é instalado.
default_install_hook_types: [pre-commit, commit-msg, pre-push]
# Sem isto, todo hook vale para todos os ganchos instalados e os do commit rodam de novo na mensagem
# e no push. Quem precisa de outro estágio declara `stages:`.
default_stages: [pre-commit]

repos:
  # Testes no push, não no commit (`stages: [pre-push]`): pytest e vitest com a cobertura e o piso.
  # Teste vermelho ou cobertura abaixo do piso barram o push (decisão do PO). Cada suíte filtra pela
  # pasta dela (`files:`): push que só toca o backend não roda o vitest, e vice-versa; a CI roda tudo.
  - repo: local
    hooks:
      # `--directory`, não `--project`: o pytest acha o `[tool.pytest]` pela pasta em que roda. Da
      # raiz, com `--project`, ele roda sem a config (sem strict, sem rede bloqueada, sem cobertura).
      - id: pytest
        entry: uv run --directory backend pytest -q
        language: system
        files: ^backend/
        pass_filenames: false
        stages: [pre-push]
      - id: vitest
        entry: pnpm --filter frontend run test:coverage
        language: system
        files: ^frontend/
        pass_filenames: false
        stages: [pre-push]
  # Repos de terceiros fixados por SHA, com a versão no comentário (`pre-commit autoupdate --freeze`):
  # uma tag pode ser movida para outro código, um SHA não.
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: 3e8a8703264a2f4a69428a0aa4dcb512790b2c8c # frozen: v6.0.0
    hooks:
      - id: mixed-line-ending
        args: [--fix=lf]
      - id: check-case-conflict
      # ... os outros básicos (ver o `.pre-commit-config.yaml` deste repo)
```

- **Básicos** (`pre-commit-hooks`): espaço no fim de linha, fim de arquivo, `check-yaml`/`json`/`toml`,
  chave privada, fim de linha `lf` (`mixed-line-ending
--fix=lf`, como o Ruff e o Prettier) e dois arquivos que só diferem na caixa
  (`check-case-conflict`, que quebra o checkout no macOS e no Windows). Mais o gitleaks e o
  conventional-pre-commit (`stages: [commit-msg]`).
- **Arquivo grande e marcador de conflito vêm do standards** (hooks `large-files` e
  `merge-conflict`), não do `pre-commit-hooks`: na CI o pre-commit roda no repo inteiro, e os dois de
  lá, com as opções de fábrica, não olhariam nada. O `check-added-large-files` confere só o arquivo
  adicionado no commit (o stage da CI está vazio), e o `check-merge-conflict` só procura marcador
  durante um merge ou rebase. Os do standards são os mesmos, com `--enforce-all` (e o limite da casa,
  1.000 KB) e `--assume-in-merge` embutidos, pelo `uvx`: a opção não tem como faltar. Arquivo grande
  de propósito fica no `exclude:` do hook no projeto, com o motivo num comentário:

  ```yaml
  - repo: https://github.com/welt-studio/standards
    rev: v15.2.0
    hooks:
      - id: large-files
        exclude: (^|/)pdf\.worker\.min\.mjs$ # o motivo
      - id: merge-conflict
  ```

- **SHA com `# frozen: vX.Y.Z`** nos repos de terceiros. O gerenciador `pre-commit` do Renovate
  (ligado pelo `:enablePreCommit` do preset) lê essa forma e atualiza o SHA e o comentário juntos.
- **Testes no `pre-push`**: pytest (com `--cov` no `addopts`, ver "Testes (pytest)") e vitest
  (`vitest run --coverage`). O commit fica rápido; o push não sobe teste vermelho.
- **Auditoria no `pre-push`**: o hook `audit` do standards (obrigatório), a mesma regra da CI. Ver
  "Auditoria de dependências".
- **CI**: `uv run pre-commit run --all-files --show-diff-on-failure` (todo hook do commit no repo
  inteiro), `uv run pre-commit run --hook-stage manual gitleaks-history` e os testes com cobertura
  (`uv run pytest`, `pnpm run test:coverage`), como o `.github/workflows/test.yml` deste repo.
- **Segredo no histórico, na CI**: o hook `gitleaks` varre só o stage (`--staged`), que está vazio
  na CI, então ali o `--all-files` passa sem olhar nada. Um commit feito com `--no-verify` (ou um
  push, onde também não há stage) só é pego pelo `gitleaks-history`: o mesmo repo e `rev`, com
  `entry: gitleaks git --redact --verbose --log-opts=HEAD`, `always_run: true` e `stages: [manual]` (o bloco está no
  `.pre-commit-config.yaml` deste repo). Ele varre o histórico inteiro do `HEAD` (no PR, o merge com
  os commits dele), e por isso o checkout da CI precisa de `fetch-depth: 0`. O `--log-opts=HEAD`
  existe porque o padrão do gitleaks é `--all`: com ele, branch de rascunho que nunca vira PR reprovaria a CI. Achado legítimo (um segredo de teste, por exemplo) vai para o
  `.gitleaksignore` pelo fingerprint; um segredo real é rotacionado antes.
- **pre-commit no grupo `dev`** do pacote Python (`uv add --dev pre-commit`), rodado por
  `uv run pre-commit` (num monorepo, `uv run --project <pacote> pre-commit`). A versão dele é a do
  `uv.lock`, e o pre-commit roda no Python do `.python-version`. Os hooks `language: python` (o
  conventional-pre-commit e os básicos) herdam esse Python. Por isso não existe
  `default_language_version`: seria uma segunda declaração do Python, e o hook `python-base` a
  reprova (ver "Python").
  Quem instalou os ganchos pelo `uvx pre-commit install` reinstala com `uv run pre-commit install`:
  o gancho do git guarda o Python de quem o instalou (`INSTALL_PYTHON` em `.git/hooks/pre-commit`),
  e o antigo é o do ambiente do uvx, não o do `.python-version`.

## Versão e publicação

O standards sai numa versão só, `vX.Y.Z`, para tudo: hooks, pacotes (`@welt-studio/eslint-config`,
`tsconfig`, `prettier-config`, `vitest-config`) e as bases que os hooks copiam. Uma mudança
transversal (um helper de `hooks/`, um ignore comum) é uma versão, e não uma por pacote.

- **No projeto**, uma entrada só do standards no `.pre-commit-config.yaml`, com todos os hooks que
  ele usa, e os pacotes na mesma tag do `rev`:

  ```yaml
  - repo: https://github.com/welt-studio/standards
    rev: v15.2.0
    hooks:
      - id: standards-version
      - id: jscpd-base
      - id: jscpd
      - id: audit
      - id: ruff-base
      # ... os hooks de cada padrão (seções abaixo)
  ```

  ```json
  "@welt-studio/eslint-config": "github:welt-studio/standards#v15.2.0&path:/eslint"
  ```

  O hook `standards-version` reprova a segunda entrada, a tag por pacote da numeração antiga
  (`ruff-v2.2.0`, `eslint-v6.1.1`) e o pacote em outra tag: versões misturadas rodariam o código
  compartilhado de `hooks/` de commits diferentes. As tags antigas continuam existindo; passar para a
  versão única é um PR no projeto, à mão (o Renovate não propõe a troca de família).

  E reprova o projeto sem um **hook obrigatório** na entrada do standards: hoje `standards-version`,
  `jscpd-base`, `jscpd` e `audit` (`REQUIRED_HOOKS` do `hooks/check_standards.py`, a única lista). O hook
  obrigatório vai só com o `id`: um `entry`, `exclude`, `files` ou `stages` próprio o desligaria
  calado, um `args` afrouxaria o jscpd (`--threshold`), e até o `name` reprova (uma regra só, sem
  lista de chave inofensiva). E não se declara fora da entrada (um `jscpd` local, por exemplo). O hook também reprova o
  item de hook sem `id` legível (escreva `- id: <hook>`, em bloco) e o `default_stages` do topo sem
  `pre-commit`, que tiraria os obrigatórios do commit e da CI, e o `default_install_hook_types` sem
  o gancho de cada obrigatório que não roda no commit (lido do `stages` dele no
  `.pre-commit-hooks.yaml`: hoje o `pre-push`, onde o `audit` roda). E reprova o hook local `eslint`
  sem `require_serial: true`: em paralelo, o pre-commit abre um ESLint tipado por CPU, cada um com o
  programa TypeScript inteiro (~1,5 GB), e um `pre-commit run --all-files` já travou a máquina. Com o
  `eslint`, exige também o hook local `prettier` (ver "Prettier"). Como um projeto sem o
  `standards-version` não rodaria nada disso no commit, o `standards.yml` roda o mesmo script na
  versão do workflow, declarado o hook ou não (ver "CI dos projetos"). O Standards preflight (pré-teste antes do
  Release) roda o mesmo script com `--hooks-only`: o `rev` lá é um commit, então ele confere só os
  hooks obrigatórios e a entrada única, e reprova o projeto que a versão nova reprovaria por eles.

- **Número:** major quando algo que passava passa a reprovar (regra nova ou mais estrita, plugin que
  endurece, conferência nova num hook) e no minor do Python (3.14 → 3.15); minor para o que não
  reprova nada novo, inclusive o patch do Python; patch só para correção que não muda o que reprova.
- **Onde mora o número:** no `version` dos quatro `package.json` dos pacotes, iguais (o
  `tests/test_package_versions.py` reprova o que ficar para trás). O PR que prepara a versão sobe os
  quatro.
- **Pré-teste:** antes do Release, o **Standards preflight** do repositório privado
  `welt-studio/renovate` (Actions → "Run workflow", com o ref da `main`) roda os hooks deste commit
  no repo inteiro de cada projeto, e o type-check e os testes do JavaScript quando `vitest/` ou
  `tsconfig/` mudaram desde a última versão. Projeto vermelho ali é projeto que a versão nova
  quebraria: corrige-se antes de publicar.
- **Publicar:** a mudança entra na `main` por PR, com a CI verde. Depois, Actions → **Release** →
  "Run workflow" na `main`: o workflow (`.github/workflows/release.yml`) lê a versão do
  `eslint/package.json`, confere que ela é maior que a última tag e que o check "Padrão e testes" do
  commit está verde, e só então cria a tag `v<versão>`. Tag `v*` só pelo workflow, nunca à mão: tag
  à mão em commit vermelho foi o que publicou a `eslint-v6.1.1` sem os hooks terem rodado. Hoje
  isso é combinado, sem trava no GitHub (ver o `docs/TECH_DEBT.md`).
- **Nos projetos:** o Renovate abre um PR por projeto que sobe o `rev` e os pacotes juntos, com o
  lockfile, e entra sozinho com a CI verde (ver "Renovate").

## ESLint: `@welt-studio/eslint-config`

Pacote em `eslint/`, instalado por tag do git (o repositório é público, então nenhum ambiente
precisa de token: máquina, CI e build Docker baixam como qualquer pacote):

```json
"@welt-studio/eslint-config": "github:welt-studio/standards#v15.2.0&path:/eslint"
```

A v5 quebra o CSS da v4: o `main.tsx` importa só o `./index.css`, e o CSS de pacote (as fontes do
`@fontsource`, por exemplo) sai do `main.tsx` e entra por `@import` no `src/index.css` (ver "CSS só
pelo `src/index.css`"). A v6.0.0 lintava o CSS (`css/use-layers`) e não serve: o leitor de CSS do
Tailwind quebra em sintaxe comum (`@apply px-3.5`), e pacotes feitos de diretivas do Tailwind não
aceitam `layer()`. A v6.1 tira esse lint e tem as mesmas regras da v5; é a última v6.1 que se usa.
A v6.1.1 traz o `eslint-plugin-import-x` 4.18.1, que deixou o `import-x/order` estrito nos imports
relativos: `../` antes de `./` (a 4.17.1 aceitava as duas ordens). O `--fix` reordena sozinho.

O lockfile guarda o commit exato da tag. Atualizar um projeto é trocar a tag e rodar `pnpm install`;
o Renovate abre esse PR sozinho quando sai uma versão nova, já com o lockfile (ver "Renovate"). Até
a v6.1.1 o pacote tinha tag própria (`eslint-vX.Y.Z`); da v7.0.0 em diante, a versão é a do
standards inteiro (ver "Versão e publicação").

```javascript
// eslint.config.mjs
import { weltConfig } from "@welt-studio/eslint-config";

export default weltConfig({
  tsconfigRootDir: import.meta.dirname,
  files: ["src/**/*.{ts,tsx}"], // com tipo (o que o tsconfig inclui)
  framework: "vite", // app Vite; sem ele, pacote/biblioteca (globais do Node)
  query: true, // usa TanStack Query
  i18n: true, // produto traduzido
});
```

**O padrão é o mesmo em todos os projetos, e não existe regra exclusiva de projeto.** O arquivo do
projeto só declara onde estão os arquivos e o que o projeto é (framework, TanStack Query,
traduzido); limite, regra e plugin vêm daqui. Precisou de uma regra nova? Ela entra neste pacote,
para todos, numa versão nova.

`files` e `untypedFiles` não podem se sobrepor: um arquivo é lintado com tipo (está num `tsconfig`)
ou sem tipo (scripts, configs de ferramenta, `.mjs`). Os sem tipo (padrão `**/*.{js,jsx,mjs,cjs}`)
recebem o padrão inteiro menos as regras que exigem tipo, com os globais do Node.

`weltConfig` aplica, nesta ordem:

| Bloco                                                            | O que pega                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| ---------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `typescript-eslint` `strictTypeChecked` + `stylisticTypeChecked` | promise sem `await`/`catch`, `async` onde se espera retorno síncrono, `any` vazando, condição sempre verdadeira; sem o `no-unsafe-class-instance-assignment`, que não segue a herança por mixin (o `StandardMaterial` do Babylon)                                                                                                                                                                                                                                                                                                                                                                                                                      |
| `@eslint-react/eslint-plugin` (`recommended-type-checked`)       | key ausente ou instável, contexto recriado a cada render, API do React usada errado (substitui o `eslint-plugin-react`, parado no ESLint 9). As regras que repetem as do plugin de hooks ficam só lá                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `eslint-plugin-react-hooks` (`recommended-latest`)               | regras dos hooks e do React Compiler                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `eslint-plugin-jsx-a11y-x` (`recommended`)                       | acessibilidade (fork do `jsx-a11y` que suporta ESLint 10)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `framework: "vite"`                                              | no código do app, globais do navegador e Fast Refresh (`eslint-plugin-react-refresh`); configs de ferramenta (`*.config.ts`) ficam com os globais do Node. Liga também a arquitetura do app (`eslint-plugin-boundaries`, ver "Arquitetura do front"). Next não é suportado: os apps são Vite                                                                                                                                                                                                                                                                                                                                                           |
| `@tanstack/eslint-plugin-query` (`query: true`)                  | chave de query incompleta, `QueryClient` instável                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| `eslint-plugin-i18next` (`i18n: true`)                           | texto visível escrito direto no JSX (entre tags ou em qualquer atributo) ou num toast (`toast("…")`, `toast.error("…")`, `description`, `toast.promise`). Ficam de fora só os atributos e chaves de objeto que são código — rota (`href`, `to`), `data-*`, `testId`, ícone (`name`, `icon`), classe (`className`, `classNames`, `cn(...)`), cor, `aria-hidden`, SVG, `type` —, locale e formato (`toLocaleString`, `Intl.*`), `toast.dismiss(id)` e os testes. Prop nova é cobrada até entrar nessa lista: erro a mais aparece, erro a menos passa calado. Vale para qualquer biblioteca de tradução, e o padrão dos projetos traduzidos é o `i18next` |
| `eslint-comments` + `linterOptions`                              | `eslint-disable` de arquivo inteiro, sem regra ou sem motivo (`-- motivo`), e diretiva que não desliga nada                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| Tamanho, complexidade e boas práticas                            | `complexity` 12, função 80 linhas, arquivo 400, `max-statements` 30, `welt/max-params` 5 (o `max-params` do ESLint só em função com corpo: assinatura de função externa, como a de um WASM, não conta; desde a v10.1.0, no lugar do `max-params`, então o `eslint-disable` e o limite citam `welt/max-params`), `max-depth` 4, `max-nested-callbacks` 3, boas práticas (entre elas, callback como arrow function: `prefer-arrow-callback`)                                                                                                                                                                                                             |
| Regras com tipo além do `strict`                                 | `switch` sobre união que esquece um caso (`switch-exhaustiveness-check`), sombra de variável, retorno inconsistente, `readonly` onde cabe, método como propriedade (`method-signature-style`), `sort()` sem comparador, import/export de tipo marcado como tipo                                                                                                                                                                                                                                                                                                                                                                                        |
| Imports (`eslint-plugin-import-x`)                               | ciclo de import (resolvendo os aliases do `tsconfig`), import duplicado, import de si mesmo, caminho com segmento inútil e a ordem (biblioteca padrão, pacotes, código do projeto, um grupo por bloco, como o `I` do Ruff). Os aliases resolvem pelos `tsconfig.json` versionados no git a partir do `tsconfigRootDir`, um por app num monorepo; um `tsconfig.json` ainda sem `git add` fica invisível, e os imports por alias dele passam sem `no-cycle` e sem arquitetura até ser versionado                                                                                                                                                         |
| O que o git ignora                                               | todo arquivo que o git ignora (`.gitignore` de qualquer pasta, `.git/info/exclude`) fica fora do lint, consultado no próprio git a partir do `tsconfigRootDir`: o lint local vê o mesmo que a CI. O que está no git e não é nosso (saída de gerador, como o `routeTree.gen.ts` do TanStack Router e as migrations, e código de terceiros, em `vendor/` ou minificado) também fica fora, pela lista comum de ignores do padrão (ver "Ignores comuns"). O `ignores` do projeto fica só para o que está no git e não deve ser lintado (código gerado ou de terceiros versionado)                                                                          |
| Comentários                                                      | espaço depois de `//`, frase em maiúscula (menos quando começa com nome de código, como `hydrateRoot`), nenhum `TODO:`/`FIXME`/`HACK:` no código (vão para o débito técnico, parking lot ou roadmap)                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| Testes (`*.test.ts(x)` ao lado do código, `e2e/`)                | sem limites de tamanho e com o literal `javascript:` liberado (é a entrada que o teste prova recusar); o resto do padrão vale. Nos unitários, `@vitest/eslint-plugin` (`it.only` esquecido, teste sem `expect`, `expect` condicional), `eslint-plugin-testing-library` (query certa, sem `container`; só a função chamada exatamente `render` conta como render, não toda função com "render" no nome) e `eslint-plugin-jest-dom` (matcher no lugar de comparar booleano)                                                                                                                                                                              |
| Prettier (`eslint-config-prettier`)                              | por último, desliga as regras que conflitam com o Prettier; `curly` religado depois dele. A formatação não é regra do ESLint: quem confere é o hook `prettier`, obrigatório no projeto com ESLint                                                                                                                                                                                                                                                                                                                                                                                                                                                      |

**Não há aviso:** toda regra é erro ou está desligada (os projetos rodam com `--max-warnings=0`, e
um aviso já reprovaria).

O pacote exporta só `weltConfig` (com tipos em `index.d.ts`): não há regra solta para reaplicar,
porque reaplicar pedaço do padrão é montar uma versão parcial dele.

`eslint`, `@eslint/js` e `typescript-eslint` são `peerDependencies` em **versão exata**: a
versão do ESLint é uma só, a deste pacote, e sobe aqui, numa versão do standards, para todos os
projetos juntos. O projeto declara os três (no `catalog` ou no `package.json`) na mesma versão, e o
hook `eslint-version` (`hooks/check_eslint.py`) lê o `pnpm-lock.yaml` e reprova a versão instalada
que divergir, venha de onde vier (na raiz, ou na pasta do `pnpm-workspace.yaml` em `args`):

```yaml
- repo: https://github.com/welt-studio/standards
  rev: v15.2.0
  hooks:
    - id: eslint-version
      args: [frontend] # só quando o workspace não está na raiz
```

Nos projetos, o Renovate não propõe os três: eles chegam com a versão do standards. Aqui, ele sobe a
declaração e o `package.json` da raiz no mesmo PR (o hook roda também neste repo). `typescript` (6)
segue como faixa: a versão é a do projeto, e o padrão exige essa major. Os plugins vêm com o pacote,
em versão fixa — o projeto não declara nem registra nenhum deles.

### Arquitetura do front

Todo app Vite (`framework: "vite"`) segue a mesma estrutura em `src/`, com a direção dos imports
travada pelo `eslint-plugin-boundaries` (decisão do PO, 2026-10-27). As regras são as do
[bulletproof-react](https://github.com/alan2207/bulletproof-react/blob/master/docs/project-structure.md),
e as rotas são as rotas por arquivo do TanStack Router, finas como no
[shadcn-admin](https://github.com/satnaing/shadcn-admin):

```
src/
  main.tsx                 # monta o app; importa o index.css
  index.css                # a porta de todo CSS: o nosso (tema) e o de pacote entram por @import
  entry-server.tsx         # só com prerender SSR (`vite build --ssr`)
  vite-env.d.ts
  app/                     # providers, instância do router, layout global, error boundary
  routes/                  # rotas por arquivo do TanStack Router (`createFileRoute`)
  routeTree.gen.ts         # gerado pelo @tanstack/router-plugin
  features/<nome>/         # um domínio: api/ components/ hooks/ stores/ types/ utils/ (só as que usa)
  components/  hooks/  lib/  stores/  types/  utils/  config/  assets/  testing/   # a base
```

| Camada                                                                                                               | Importa                                             |
| -------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------- |
| arquivos de entrada da raiz de `src/` (`main.tsx`, `entry-server.tsx`, `routeTree.gen.ts`, `vite-env.d.ts`) e `app/` | tudo                                                |
| `routes/`                                                                                                            | rotas, features e a base                            |
| `features/<nome>/`                                                                                                   | a própria feature e a base, **nunca outra feature** |
| a base                                                                                                               | só a base                                           |

- **Feature não conhece feature.** Quem junta duas é a rota ou o `app/`; o que duas usam sobe para a
  base. A página da feature fica em `features/<nome>/components/<nome>-page.tsx`, e a rota a importa
  direto: sem `index.ts` que só reexporta, que o bulletproof desaconselha (atrapalha o tree shaking
  do Vite).
- **Pasta ou arquivo de `src/` fora da lista reprova** (`boundaries/no-unknown-files`): a estrutura
  é a mesma em todos os apps. Na raiz de `src/` só ficam os arquivos de entrada da tabela e o
  `index.css`; `App.tsx` e `router.tsx` moram em `app/`.
- **CSS só pelo `src/index.css`** (decisão do PO, 2026-11-16, que revoga a de 2026-11-12). O CSS
  tem uma porta, como no bulletproof: o `main.tsx` importa só o `./index.css`, e o nosso CSS (tema e
  outros arquivos) e o de pacote entram nele por `@import`. Ele é parte da entrada, não de uma
  camada; `assets/` é para arquivo estático (imagem, fonte). A cascata e o `@layer` moram nessa
  porta. O CSS de pacote que define classe (o `material-symbols`, por exemplo) entra com
  `layer(base)`; fora de layer, ele vence as utilities do Tailwind e trava o `text-*` e o `hidden`
  no elemento. O que só declara `@font-face` (o `@fontsource`) pode entrar sem layer.

  ```css
  /* src/index.css */
  @import "tailwindcss";
  @import "@fontsource/inter/400.css";
  @import "material-symbols/outlined.css" layer(base);
  ```

  O `@import "tailwindcss"` vem primeiro: ele declara a ordem das camadas
  (`theme, base, components, utilities`), e a camada que aparece primeiro fica antes na cascata.

  Nada confere o `layer()` hoje: o ESLint não lê CSS (ver `docs/TECH_DEBT.md`).

  O Knip vê a dependência puxada por `@import` pelo plugin do Tailwind, que só liga no workspace
  cujo `package.json` declara `tailwindcss` (ou `@tailwindcss/vite`). Sem isso, ele acusa o pacote
  como sem uso e a CI reprova. Num monorepo em que o Tailwind mora num pacote compartilhado, o CSS de
  pacote vai para o CSS desse pacote.

  O ESLint não lê o CSS, mas lê o `import` de CSS do TS, e é por ele que a regra é travada:
  - `import` de `.css` fora do `main.tsx` reprova (`no-restricted-imports`);
  - no `main.tsx`, qualquer CSS que não seja o `./index.css` reprova, inclusive o de pacote
    (`no-restricted-imports`).

  O `.css` conta com ou sem o sufixo de query do Vite (`?inline`, `?url`, `?raw`), e o `import()` de
  CSS reprova em qualquer arquivo (`no-restricted-syntax`).

  Fica de fora o pacote importado sem a extensão (`import "@fontsource/inter"`). Pelo nome, não dá
  para saber se ele é CSS.

- **Rota fina:** arquivo em `src/routes/` tem no máximo 60 linhas. Ele só declara o `createFileRoute`
  (parâmetros, busca com zod, loader, guarda) e o componente vem da feature.
- **Teste fica ao lado do código** e importa da própria feature e de `testing/`.
- Pacote e biblioteca (sem `framework`) não têm essa estrutura: não têm rota nem feature.

Os padrões casam pela direita, então valem igual com o app na raiz do projeto ou num monorepo
(`apps/admin/src/...`).

**No editor, a arquitetura pode ficar calada.** O `eslint-import-resolver-typescript` 4.4.5 deixa de
usar os `tsconfig.json` (e com eles os aliases `@/…`) quando o `cwd` do ESLint difere do diretório
do processo, como na extensão ESLint do VS Code com uma pasta aberta que não é a do
`eslint.config.mjs`. Aí os imports por alias não resolvem, e o `boundaries/dependencies` e o
`import-x/no-cycle` não acusam nada no editor. Na linha de comando, no pre-commit e na CI o padrão
vale inteiro. A saída é a correção upstream (débito em `docs/TECH_DEBT.md`).

### Rodar o ESLint: `welt-eslint`

O pacote traz o comando `welt-eslint`, e todo projeto roda o ESLint por ele, no script `lint:files`:

```json
"lint:files": "welt-eslint"
```

O lint tipado abre um programa TypeScript por `tsconfig.json` e guarda todos até o processo acabar:
num monorepo, um ESLint só soma a memória de todos os pacotes (issue #36). O `welt-eslint` roda um
ESLint por `tsconfig.json`, um depois do outro, com o mesmo resultado, inclusive o ciclo de imports
entre pacotes. As opções da linha de comando (`--max-warnings=0`, `--no-warn-ignored`) e o limite de
memória de cada processo são dele, iguais em todo projeto (`eslint/cli.mjs`).

- Recebe arquivos e pastas; sem nenhum, a pasta atual. As opções do ESLint passam adiante, com o
  valor por `=` (`--ignore-pattern=docs/**`). O relatório único (`--output-file`, `--format=json` ou
  `html`) só vale com um `tsconfig.json` por vez: com mais, reprova em vez de sair pela metade.
- **Pacote que passa do limite reprova com o nome dele.** A saída é dividi-lo, cada parte com o seu
  `tsconfig.json`; o limite não sobe por projeto.
- O `standards-version` reprova o `lint:files` com outro comando, o `eslint` chamado direto num
  script ou no hook, e o `--max-old-space-size` escrito no projeto. Os scripts só são conferidos fora
  do `--hooks-only`: no preflight, o projeto ainda está na versão anterior.

### Ignores comuns

O que está no git e não é nosso para lintar, formatar ou acusar — saída de gerador (`**/*.gen.ts`,
`**/migrations/**`, `**/alembic/versions/**`) e código de terceiros (`**/vendor/**`, `**/*.min.js`,
`.mjs`, `.cjs` e `.css`) — é uma lista só para todas as ferramentas, declarada em
`eslint/ignores.json`. Ela mora no pacote de ESLint porque ele a lê em runtime, e o projeto instala
só a pasta `eslint/`. O Prettier (`prettier/ignore`), o jscpd (`jscpd/base.json`), o Ruff
(`extend-exclude`) e o Pyright (`ignore`) leem a lista em arquivo próprio, no formato deles: o
`tests/test_ignores.py` reprova se alguma divergir da declaração (fora o que é só de uma
ferramenta, como os lockfiles do Prettier). Padrão novo entra no `ignores.json` e em cada cópia,
numa versão nova.

### Mudar o pacote

1. Mudar `eslint/` (a versão sobe nos quatro pacotes, ver "Versão e publicação").
2. `pnpm test` na raiz: o fixture (`eslint/test/fixture/`, um monorepo mínimo) roda o padrão como
   um projeto que instala o pacote (montado só com o que o `files` do `eslint/package.json` publica)
   e confere o que cada arquivo reprova: feature importando feature, base importando feature, pasta
   fora da estrutura, rota grossa e ciclo que só passa por alias. Regra nova da arquitetura ganha
   caso no fixture, e módulo novo do pacote entra no `files`. O workflow `Test` roda o mesmo em todo
   push e PR, inclusive nos do Renovate que sobem os plugins. O teste confere todas as regras do
   padrão: cada caso reprova só a regra dele, e o resto do fixture passa limpo.
3. Publicar pela "Versão e publicação".

## Python: `python/.python-version` pelo hook `python-base`

A versão do Python da casa é uma só: o `python/.python-version` deste repo. O hook `python-base`
mantém o `.python-version` da pasta do pacote Python igual a ele, como o `ruff-base` faz com o
`ruff-base.toml`, e desfaz edição local. O `.python-version` da raiz deste repo é a mesma cópia.

```yaml
- repo: https://github.com/welt-studio/standards
  rev: v15.2.0
  hooks:
    - id: python-base
      args: [backend] # a pasta do pacote Python (obrigatória; `.` na raiz)
```

O hook também reprova cada segunda declaração do Python:

| Onde                                            | Por quê                                                                                               |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| `default_language_version.python` no pre-commit | os hooks já usam o Python do `uv run pre-commit`; a linha seria uma cópia que nem o Renovate atualiza |
| `requires-python` diferente de `==<minor>.*`    | o uv recusaria o Python da cópia, ou resolveria o lock para outro. Depois de trocar, `uv lock`        |
| `FROM python:` num Dockerfile versionado        | a imagem parte do uv (`ghcr.io/astral-sh/uv`), e o `uv sync` instala o Python do `.python-version`    |
| uv exato fora do lugar (ver abaixo)             | o terminal, a CI e a imagem rodariam uvs diferentes sem ninguém ver                                   |

**O uv: mínimo no terminal, exato na CI e na imagem.** O `[tool.uv] required-version` do pacote é
a mínima (`>=X.Y.Z`): no terminal vale qualquer uv a partir dela, e ela só sobe quando o projeto
passar a depender de algo de uma versão mais nova. A exata mora no `version` de cada
`astral-sh/setup-uv` dos workflows e na tag da `ghcr.io/astral-sh/uv` dos Dockerfiles, cópias que o
Renovate sobe juntas, no mesmo PR (preset). O hook reprova:

- `required-version` com `==`, outra forma ou ausente;
- `setup-uv` sem `version: "X.Y.Z"` como a primeira chave do `with:` logo abaixo do `uses:`:
  `version-file`, versão por variável ou sem aspas, ou outra chave antes dela, o Renovate não lê. O
  hook lê a versão com a regex do preset, então o que ele aceita é o que o Renovate sobe;
- a imagem por variável ou sem tag, e cópias em versões diferentes (todas listadas, com onde cada
  uma está);
- a exata menor que a mínima, que o `uv` recusaria.

Só os workflows da `.github/workflows/` são lidos: o `setup-uv` de uma action composta
(`.github/actions/*/action.yml`) nem o hook nem o Renovate leem, e o projeto o deixa no workflow.

**Migração (`python-v2.0.0`, que quebra de propósito).** Até a `python-v1.1.0` o `required-version`
era a exata (`==X.Y.Z`); a partir da `python-v2.0.0` ele reprova, e o Renovate não o sobe mais. No
PR que troca o `rev`, à mão: `required-version = "==X.Y.Z"` vira `">=X.Y.Z"` (o mesmo número), e
cada `version-file` do `setup-uv` vira `version: "X.Y.Z"`, na primeira chave do `with:` (o
`setup-uv` sem nenhum dos dois também ganha o `version`).

```yaml
- uses: astral-sh/setup-uv@1db35dd8eee11c5894872e0b383ae6c406cf738d # v10.4.0
  with:
    version: "0.13.10"
    working-directory: backend
```

**Como sobe.** O Renovate propõe o Python novo só aqui, no `python/.python-version` (a regra
"Minor do Python" do preset vale: a minor está em pausa até o PO decidir). Mergeado, sai uma versão do standards, e o
Renovate abre em cada projeto o PR que sobe o `rev`. O hook reescreve o `.python-version`, e a CI do
projeto testa no Python novo. Patch do Python (3.14.8 → 3.14.9) é minor do standards, e minor do
Python (3.14 → 3.15) é major, como a conferência nova que reprova o que passava (ver "Versão e
publicação"). No projeto, o PR do standards só entra com a CI verde: a wheel que falta (o caso do `torch`) o segura.

## Ruff: `ruff/base.toml` pelo hook `ruff-base`

O `extend` do Ruff só lê arquivo local (sem URL nem pacote), então o padrão chega ao projeto como
cópia, mantida por um hook de pre-commit deste repo (`hooks/check_ruff.py`, que copia pelo
`hooks/sync_base.py`). Depois ele reprova o que desligaria a base sem aparecer nela:

- em toda config de Ruff versionada no projeto (`ruff.toml`, `.ruff.toml`, o `[tool.ruff]` de um
  `pyproject.toml`, mesmo vazio, fora a lista comum de ignores): sem `extend` que chegue à cópia
  (direto ou por outra config do projeto), `select` próprio (regra a mais entra pelo
  `extend-select`), `exclude`/`extend-exclude`/`include`/`lint.exclude` (tirar arquivo do Ruff é da
  lista comum de ignores, não do projeto), uma regra protegida desligada por
  `ignore`/`per-file-ignores` (pelo código, por um prefixo ou pelo `ALL`) e `banned-api` redefinido
  sem os itens da base (a tabela do projeto substitui a da base inteira). As regras protegidas são o
  `TID251` (`Any` e `cast`) e o `PGH004` (sem ele, o `noqa` sem código calaria o `TID251`);
- nos `.py`, `.pyi` e `.ipynb` versionados, o `noqa` que desliga uma regra protegida na linha e o
  `noqa` de arquivo (`ruff: noqa`, `flake8: noqa`) sem códigos ou com uma delas.

```yaml
# .pre-commit-config.yaml
- repo: https://github.com/welt-studio/standards
  rev: v15.2.0
  hooks:
    - id: ruff-base
    - id: ruff
      args: [backend] # a pasta do pacote Python (obrigatória; `.` quando é a raiz)
    - id: ruff-format
      args: [backend]
```

O hook escreve `ruff-base.toml` na raiz do projeto, igual ao `ruff/base.toml` do `rev`. Se a cópia
diverge (editada à mão, ou o `rev` mudou), ele a reescreve e reprova o commit uma vez, como um
formatter. A versão do padrão fica só no `rev`.

```toml
# <pacote>/ruff.toml
extend = "../../ruff-base.toml" # caminho até a raiz do projeto

[lint.isort]
known-first-party = ["app"]
```

**Os hooks `ruff` e `ruff-format` também vêm daqui** (`hooks/run_python_tool.py`), não do projeto:
uma declaração só do comando e do filtro, que muda para todos numa tag nova. Eles rodam o Ruff do
projeto (a versão do `uv.lock` dele) nos `.py`, `.pyi` e `.ipynb` do commit que estão no pacote. O
commit que muda uma config (`ruff-base.toml`; o `ruff.toml`, o `.ruff.toml` ou o `[tool.ruff]` de um
`pyproject.toml` do pacote, inclusive de uma subpasta) ou o `uv.lock` (a versão do Ruff) roda no
pacote inteiro: o arquivo está no commit, mas o efeito dele cai em todo arquivo, e sem isso a regra
nova só aparecia na CI. O `pyproject.toml` sem `[tool.ruff]` (dependência que subiu) não dispara.

**O hook roda de dentro do pacote** (`uv run --directory <pacote>`, com os caminhos relativos a ele),
como a CI. Rodando da raiz com o arquivo pelo nome, o Ruff decide as exclusões (`extend-exclude` +
`force-exclude`) com a config padrão dele, e não com a do pacote: migrations e `vendor/` seriam
conferidos e corrigidos no commit. Passar `--config` resolveria as exclusões, mas faria o Ruff
ignorar a config de uma subpasta (`tests/ruff.toml` com `extend` da do pacote).

**O padrão é o mesmo em todos os projetos.** O `ruff.toml` do pacote só declara fatos do projeto:
`known-first-party` e, em `extend-exclude` (que soma com o do base), código gerado fora das pastas
que o base já exclui. Regra, limite e exceção vêm do base; precisou de regra nova, ela entra aqui,
para todos, numa tag nova.

| Bloco                          | O que fixa                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `required-version`             | a versão mínima do Ruff, a primeira que conhece todas as regras do padrão. A exata é a do `uv.lock` do projeto. Sem `preview`, porque uma versão patch do Ruff pode mudar o que está em preview                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `select` explícito (sem `ALL`) | a união das famílias que os projetos usavam: pycodestyle, pyflakes, isort, naming, pyupgrade, bandit, bugbear, pylint, async, timezone, pathlib, Ruff, tryceratops, logging (`LOG`), concatenação de string (`ISC001`/`ISC003`/`ISC004`), anotações, `TC`, FastAPI, Django, `noqa` sem código (`PGH004`) e sem uso (`RUF100`), `# type: ignore` sem o código da regra (`PGH003`). Desde a `ruff-v1.5.0`, também: estilo do pytest (`PT`), `breakpoint()` esquecido (`T10`), NumPy (`NPY`), `raise` (`RSE`), f-string (`FLY`), import relativo que sobe pasta (`TID252`) e mensagem de exceção numa variável (`EM`). Sem `INP`: as pastas que ela acusa (`tests/`, `scripts/`, `alembic/`) não são pacote de propósito, e o pytest no modo `importlib` não pede `__init__.py`. Sem `FA`: `from __future__ import annotations` é proibido (Python 3.14, PEP 649); `freezegun` também (relógio em teste é o `time-machine`). Desde a `ruff-v2.0.0`, o `TID251` proíbe também `Any` e `cast` (`typing`, `typing_extensions` e o `_typeshed.Incomplete`), testes incluídos: ver "Sem contorno de tipo" no Pyright |
| Limites                        | complexidade 12 (igual ao ESLint), `max-args` 5, `max-branches` 12, `max-returns` 6, `max-statements` 30 (igual ao ESLint)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| Segurança e defaults           | senha escrita no código (`S105`/`S106`) e chamada em default de argumento (`B008`) ligadas; o `Depends`, `Query`, `Path`, `Body`, `Header`, `Cookie`, `Form`, `File` e `Security` do FastAPI são liberados no `extend-immutable-calls`, que é como o FastAPI declara dependência e parâmetro de rota                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| Runtime                        | `TC001`–`TC003` desligadas: no Python 3.14 mover import "só de tipo" para `TYPE_CHECKING` quase não ganha nada, e Pydantic, SQLAlchemy e FastAPI leem anotações em runtime. Fica o contrário (`TC004`: import de runtime escondido em `TYPE_CHECKING`), com Pydantic e rotas do FastAPI marcados como runtime                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| isort                          | `alembic` sempre de terceiros (`known-third-party`): a pasta `alembic/` das migrations o fazia mudar de grupo conforme a pasta em que o Ruff roda; o projeto declara só o `known-first-party` dele                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| Exceções padrão                | testes (assert, número mágico, senha de fixture, fixture, tamanho); `@declared_attr` do SQLAlchemy como classmethod; os ignores comuns (migrations geradas, `vendor/`, minificados) ficam fora do lint e do format (`extend-exclude` + `force-exclude`), como no Prettier e no jscpd                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `[format]`                     | aspas duplas, espaço, `lf`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |

A versão do Ruff mora só no `uv.lock` do projeto: os hooks daqui chamam o `uv run`, não instalam
o Ruff.

### Mudar o padrão

Mudar `ruff/base.toml` (ou os hooks `ruff`/`ruff-format`) e publicar pela "Versão e publicação". O
`required-version` só sobe quando o padrão passa a usar uma regra que a versão mínima atual não
conhece.

### Subir o Ruff num projeto

É só o projeto: o pin `ruff==` do `pyproject.toml` e o `uv.lock`, sem tag aqui, e o Renovate faz
isso no PR semanal. O Ruff novo pode mudar o resultado do lint ou do format (as versões minor
promovem regras e mudam o estilo estável), e isso aparece na CI do próprio PR.

## CI dos projetos: `ci.yml` com os workflows deste repo

A CI de padrão e de auditoria é a mesma em todo projeto, então mora aqui, como workflow
reutilizável, e o projeto a chama na mesma versão do `rev` (o hook `standards-version` confere):

| Workflow                          | O que roda                                                                          |
| --------------------------------- | ----------------------------------------------------------------------------------- |
| `.github/workflows/standards.yml` | os hooks do commit no repo inteiro, os hooks obrigatórios e o gitleaks no histórico |
| `.github/workflows/audit.yml`     | o hook `audit` (`pnpm audit`, `pip-audit` e `cargo audit`), com as exceções         |

Cada projeto tem um `ci.yml` só, sem gatilho no push da `main`: o PR já testou o commit que entra
(merge só por squash, com a branch em dia), e rodar de novo na `main` dobrava os minutos. Um job
`changes` diz o que o PR tocou, os jobs pesados rodam só quando a parte deles mudou, e o job final
`ci` é o único check obrigatório da `main` (ruleset da organização): ele reprova quando algum job
falhou ou foi cancelado, e passa quando foram pulados. Todo dia, a rodada agendada roda só a
auditoria (um job, cerca de um minuto), e a vermelha abre uma issue: vulnerabilidade nova aparece no
mesmo dia, mesmo sem PR aberto. A primeira rodada que volta a passar fecha a issue, para a falha
seguinte avisar de novo.

Depois dos hooks, o `standards.yml` baixa o standards na versão do próprio workflow
(`job.workflow_repository` e `job.workflow_sha`) e roda o `hooks/check_standards.py` dela: os hooks
obrigatórios e a versão única valem mesmo no projeto que tirou o `standards-version` do
`.pre-commit-config.yaml`. O input `skip` (o `SKIP` do pre-commit) é só para hook que depende da
máquina: hook obrigatório nele reprova. No projeto com Rust, o workflow instala, antes dos hooks, o
compilador de cada `rust-toolchain.toml` versionado (a cópia do `rust-base`, na pasta do crate): o
`cargo fmt` e o `cargo clippy` do projeto rodam ali como no commit, sem `skip`, sem um job que repita
o comando e sem entrada nova (a pasta sai do arquivo). As dependências compiladas e o registro do
cargo ficam em cache (`Swatinem/rust-cache`) entre as rodadas da mesma PR, inclusive a vermelha; o
crate do projeto o clippy compila sempre. O cache não passa de uma PR a outra: sem CI no push da
`main`, não há cache dela para a PR nova ler.

```yaml
name: CI
on:
  pull_request:
    branches: [main]
  schedule:
    - cron: "17 0 * * *" # todo dia, 21:17 em Brasília: o GitHub atrasa horas, e ela cai de madrugada
  workflow_dispatch:
permissions:
  contents: read
concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true
jobs:
  standards:
    if: ${{ github.event_name != 'schedule' }}
    uses: welt-studio/standards/.github/workflows/standards.yml@v15.2.0
    with:
      python-package: apps/api
      pnpm-dir: .
  audit:
    uses: welt-studio/standards/.github/workflows/audit.yml@v15.2.0
    permissions: { contents: read, issues: write }
  # ... os jobs do projeto (testes, imagens), condicionados pelo `changes`
  ci:
    if: ${{ always() }}
    needs: [standards, audit]
    runs-on: ubuntu-latest
    steps:
      - if: ${{ contains(needs.*.result, 'failure') || contains(needs.*.result, 'cancelled') }}
        run: exit 1
```

### Auditoria de dependências

A auditoria é obrigatória (PO, `2026-12-02`): vulnerabilidade alta ou crítica trava o merge. Ela é o
hook `audit` (`hooks/run_audit.py`), obrigatório, que roda no **push** da máquina e, igual, no
`audit.yml` da CI (o workflow baixa o standards na versão dele e roda o mesmo script, declarado o
hook ou não). Assim nenhum push sai com vulnerabilidade conhecida, e a CI deixa de ser a primeira a
avisar. Roda em todo push (`always_run`): advisory novo aparece sem o lockfile mudar, e o push já
exige rede.

- **Pastas**: as dos lockfiles versionados. `pnpm-lock.yaml` → `pnpm audit --audit-level high`;
  `uv.lock` → `uv export` (todos os grupos e extras, sem o projeto) e `pip-audit --strict`, sem
  instalar nada; `Cargo.lock` → `cargo audit --deny yanked`. Sem lista no projeto: o `audit.yml` não
  tem `with:`.
- **Pacote fora do PyPI** (dependência git, url ou pasta, como um stub de um commit do repo oficial):
  o pip-audit não o resolve, então sai da conta, derivado do `uv.lock`, e o hook diz quais.
- **Fonte**: toda dependência dos lockfiles vem de um endereço do `audit/sources.toml` (npm, PyPI,
  PyTorch, crates.io, o Node oficial e os pacotes deste repo) e está presa por hash ou commit; o que
  não vem, ou o que o hook não reconhece, reprova (`hooks/sources.py`). O registro configurado no
  `.npmrc` ou no `pnpm-workspace.yaml` segue a mesma lista, porque o lockfile do pnpm nem sempre o diz. É o critério que deixa o
  Renovate juntar PR sozinho (PO, `2026-12-23`). Pasta e arquivo do próprio repo passam. A fonte de um
  projeto só (um commit do repositório oficial, à espera de versão) entra no mesmo
  `.audit-exceptions.toml`, com motivo e validade, e continua precisando do commit:

  ```toml
  [[source]]
  url = "https://github.com/typeddjango/djangorestframework-stubs"
  tool = "pip"
  reason = "o #1108 ainda não saiu em versão; sai com a primeira depois da 3.18.2"
  expires = 2027-03-31
  ```

- **Exceção**: um arquivo só, o `.audit-exceptions.toml` da raiz, com a vulnerabilidade em
  `[[exception]]` (chave `id`) e a fonte em `[[source]]` (chave `url`). As duas têm `tool` (`pnpm`,
  `pip` ou `cargo`), `reason` e `expires` (data, sem aspas); vencida, ela reprova a auditoria até alguém
  corrigir a dependência ou renovar com motivo novo.
- **Severidade**: o `pip-audit` e o `cargo audit` não a informam e reprovam qualquer uma. O
  `cargo audit` reprova também crate retirado do registro (`yanked`); o `cargo deny` do projeto, se
  houver, fica com licenças, bans e fontes, sem `advisories`.
- **Ferramentas**: as versões do pip-audit e do cargo-audit são as do `audit/tools.toml` (a única
  declaração; o Renovate as sobe). O pip-audit vem pelo `uv`; o pnpm é o do projeto. O cargo-audit
  é da máquina, nos projetos com `Cargo.lock`: o hook confere a versão e, faltando ou diferente, diz
  como instalar (`cargo install cargo-audit --version <versão> --locked`); na CI vem o binário pronto.
- **Limite na CI**: o `audit.yml` prepara o pnpm (e o Node) do `devEngines` da pasta do primeiro
  `pnpm-lock.yaml`, e audita as outras com ele, como antes. Projeto com duas pastas de pnpm em
  versões diferentes precisa de mudança aqui; hoje nenhum tem.

### Projeto sem pacote Python

O pre-commit é um programa Python, mesmo quando os hooks rodam Node ou Rust: nos projetos com pacote
Python, ele vem do grupo `dev` (a versão do `uv.lock`). O projeto sem pacote Python (só Rust, por
exemplo) não ganha um `pyproject.toml` só para isso:

- **Na CI**, chama o `standards.yml` sem `python-package`; o workflow roda o pre-commit pelo
  `uvx`, na versão exata do padrão (a do `uv.lock` deste repo, `tests/test_tool_versions.py`).
- **Na máquina**, o uv e o pre-commit são pré-requisitos, instalados uma vez:
  `uv tool install pre-commit` e, no repo, `pre-commit install`.
- **A mínima** fica no `.pre-commit-config.yaml`: `minimum_pre_commit_version: "4.7.0"` faz o
  pre-commit velho demais parar com uma mensagem clara. Mais novo passa, como o `required-version`
  do uv.
- **A trava** é a CI: quem não instalou os ganchos commita sem hooks, e o job `standards` reprova o
  PR (o check `ci` é obrigatório).

## Deploy dos projetos

O deploy é de cada projeto (servidor, imagens, secrets), então não há workflow do padrão para ele. O
fluxo, igual em todos, é este (o `deploy.yml` do flowbit é o modelo):

- **Dispara pela tag.** Push de tag `v*` e `workflow_dispatch` **sem inputs**, rodado da própria tag
  ("Use workflow from" → a tag). Um campo `tag` à parte deixa a CI conferir uma ref e o build
  publicar outra; um passo reprova a ref que não seja tag `v*`.
- **A tag viaja por `env:`**, nunca interpolada (`${{ … }}`) dentro de um `run:`: o nome de uma tag
  é texto de quem tem escrita no repo, e a interpolação o executaria no runner.
- **O `ci.yml` inteiro antes do build**, o mesmo que o PR roda (`workflow_call`, com tudo ligado).
- **`concurrency: prod-deploy`**, sem cancelar o deploy em andamento, e o job que toca produção no
  `environment: production`.

## Rust: `rust/` pelo hook `rust-base`

O padrão Rust (PO, `2026-12-02`) vale para os projetos Rust e para a pasta Rust dos monorepos. O
rustfmt, o clippy e o rustup não herdam config de outro arquivo, então o hook mantém três cópias na
pasta do `Cargo.toml`, como o `ruff-base` (no `rust-toolchain.toml`, menos a versão):

| Cópia                 | O que fixa                                                                                        |
| --------------------- | ------------------------------------------------------------------------------------------------- |
| `rustfmt.toml`        | 100 colunas, `use_small_heuristics = "Max"`, `style_edition = "2024"`, `lf` e os atalhos estáveis |
| `clippy.toml`         | aninhamento 5 (`excessive_nesting`); tamanho de função e argumentos no padrão do clippy (100 e 7) |
| `rust-toolchain.toml` | rustfmt e clippy no perfil mínimo, e a versão mínima do compilador (abaixo)                       |

**Versão do Rust** (PO, `2026-12-26`): o standards diz a mínima, o `channel` do
`rust/rust-toolchain.toml` deste repo, e cada projeto escolhe a sua no `channel` da cópia, exata e
da mínima para cima. O hook preserva a do projeto; ausente, abaixo da mínima ou não exata (`stable`,
`1.98`), ele escreve a mínima. Exata porque, com `stable`, um lint novo do clippy deixaria a CI
vermelha sem mudança de código. Subir o Rust é um PR do projeto, sem versão nova do
standards; subir a mínima é decisão do PO.

Os lints moram no `Cargo.toml`, que o Cargo não deixa herdar de fora. O hook confere que a tabela
de lints (`[workspace.lints]` num workspace, `[lints]` num crate só) tem cada lint de
`rust/lints.toml` com o mesmo valor: `unsafe_code` negado, os links quebrados da documentação
negados, o `clippy::pedantic` inteiro, o `excessive_nesting` em `forbid` (nem `expect` o cala) e
toda exceção com `reason`. O projeto pode acrescentar lint, não afrouxar um destes. Exceção a uma
regra do `pedantic` fica na menor função, com `#[expect(clippy::…, reason = "…")]`; jargão no doc
vai entre crases (o `doc_markdown` é do `pedantic`, e o `clippy.toml` é cópia, sem
`doc-valid-idents` por projeto).

```yaml
# .pre-commit-config.yaml
- repo: https://github.com/welt-studio/standards
  rev: v15.2.0
  hooks:
    - id: rust-base
      args: [.] # a pasta do Cargo.toml (obrigatória)
```

**MSRV** (`rust-version`, a versão mínima do Rust; PO, `2026-12-04`): o app (`publish = false`,
direto ou pelo `[workspace.package]`) não declara, porque a versão do Rust dele é uma só, a do
`rust-toolchain.toml`, e um `rust-version` ao lado seria uma segunda declaração que ninguém confere.
O crate publicado declara: é a promessa a quem usa a biblioteca com outro compilador. O hook
lê os pacotes do workspace pelo `cargo metadata` (o próprio Cargo resolve os membros, a herança do
`[workspace.package]` e o `publish`), então precisa do cargo no PATH; o compilador é o da cópia do
`rust-toolchain.toml`. Também reprova o `rust-version` do `[workspace.package]` que nenhum crate
publicado declara.

O hook não roda o clippy nem o rustfmt: o projeto roda `cargo fmt --all --check` e
`cargo clippy --all-targets -- -D warnings` em hooks do pre-commit, com o compilador da cópia. Na
CI, os mesmos hooks rodam no `standards.yml`, que instala o compilador da cópia.

O hook do pre-commit escrito em Rust (`language: rust`, como o `cargo-machete`) compila fora do
projeto, com o Rust padrão da máquina (`rustup default`), e não com o da cópia.

## Renovate: `renovate/default.json5`

A política de versões de todos os projetos, declarada uma vez. Cada projeto só a herda, com um
`renovate.json` na raiz. O Renovate roda no workflow do repositório privado `welt-studio/renovate`,
com um GitHub App da organização e saída de rede restrita a uma lista de domínios; nenhum serviço
de terceiros recebe o código:

```json
{
  "$schema": "https://docs.renovatebot.com/renovate-schema.json",
  "extends": ["github>welt-studio/standards//renovate/default.json5"]
}
```

O preset é lido do `main`, sem tag: mudar a política aqui vale para todos no merge.

O projeto que fixa num teste o hash do `.pre-commit-config.yaml` e do `ci.yml` herda também, depois
do `default.json5`, o `github>welt-studio/standards//renovate/pinned-gates.json5`: hooks e Actions vêm
num PR à parte, para a troca do hash à mão não segurar o PR agrupado.

| Regra            | O que faz                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| ---------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Calendário       | uma rodada por semana, das 21h de domingo ao fim da segunda (`America/Sao_Paulo`: o cron pede 21:17, e o GitHub inicia a rodada horas depois, de madrugada), com a manutenção do lockfile junto (num PR à parte: o Renovate nunca agrupa o lockfile). O runner roda todo dia; nos outros dias ele só corrige vulnerabilidade (o merge é o nativo do GitHub, com o `ci` verde)                                                                                                                                                                                                                                                           |
| Idade mínima     | a versão mais nova com pelo menos 7 dias de publicada (Node: 8, porque o pnpm conta do fim do dia da publicação); sem data no registro, fica retida. A trava do pnpm (`minimumReleaseAge` do `pnpm-workspace.yaml`) continua na instalação. Correção de segurança não espera, nem no Renovate nem no `security-fix` (que usa o `minimumReleaseAgeExclude` do pnpm até a versão completar a idade)                                                                                                                                                                                                                                       |
| Agrupamento      | um PR por projeto com tudo que não é major; cada major no seu (as exceções, em "PR separado")                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| Merge            | todo PR faz merge sozinho, major inclusive, no standards também, pelo auto-merge nativo do GitHub, assim que o check obrigatório fica verde (PO, `2026-12-30`). Pré-requisito: "Allow auto-merge" ligado no repositório. O PR que fica atrás da `main` é refeito pelo "Update branches" do `welt-studio/renovate`. A CI é a única trava: o que os testes não exercitam entra sem ninguém ver                                                                                                                                                                                                                                            |
| PR separado      | majors, minor de crate 0.x (no Cargo ela pode quebrar como uma major), major de Node e pnpm, e o standards: o `rev` dos hooks e os pacotes deste repo (`@welt-studio/eslint-config`, `tsconfig`, `prettier-config` e `vitest-config`) num PR só, com o lockfile                                                                                                                                                                                                                                                                                                                                                                         |
| Em pausa         | não se propõem até o PO decidir: minor do Python (depende de wheel do `torch`) e a major das imagens do PostgreSQL, do Redis e do SeaweedFS (não converte os dados do volume). O TypeScript para onde o `typescript-eslint` aceita, e o `jsdom` antes da 31.3 (`allowedVersions`; ver `docs/TECH_DEBT.md`)                                                                                                                                                                                                                                                                                                                              |
| Segurança        | dependência direta (e a indireta do Python com `uv`): o Renovate acha a falha no OSV e abre o PR na rodada diária, fora do calendário e sem a idade mínima, todas num PR só por projeto. Dependência indireta do JavaScript: o `security-fix` do runner roda o `pnpm audit --fix` todo dia e abre o PR, que também faz merge sozinho, pelo auto-merge nativo, com o `ci` verde. Auditoria que falha, regressão em relação à `main` ou `packageManager` fora de `pnpm@X.Y.Z` (ou de versão que não lê `PNPM_CONFIG_`, como o pnpm 10) derrubam o projeto na rodada, sem PR. Os alertas do Dependabot estão desligados: uma ferramenta só |
| Actions          | fixadas por SHA, com a versão num comentário                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| Fora do Renovate | os `overrides` do pnpm, que o `security-fix` cria e remove, e o `rustsec/audit-check`, preso no commit do `main` até sair release em Node 24. O Rust (o `rust-toolchain.toml` e a imagem `rust:`), que sobe à mão até os projetos chegarem à v15; a mínima é decisão do PO. Nos projetos, o Python e o ESLint (`eslint`, `@eslint/js`, `typescript-eslint`), que chegam com a versão do standards                                                                                                                                                                                                                                       |

Os gerenciadores do Renovate leem sozinhos `package.json` (inclusive `packageManager` e
`devEngines`), o `catalog` do pnpm, `pyproject.toml` e `uv.lock`, `.python-version`, Dockerfiles,
docker-compose, workflows e o `.pre-commit-config.yaml` (inclusive o `rev` fixado por SHA com
`# frozen: vX.Y.Z`, que ele atualiza junto com o comentário). O preset acrescenta, por regex, o que
eles não leem: o `version` do `astral-sh/setup-uv` nos workflows, as imagens `ghcr.io/astral-sh/uv` e
`ghcr.io/pnpm/pnpm` (o GHCR não informa data, então andam pela versão do pacote no PyPI e no npm), o
`uvx <ferramenta>@<versão>` e o `pnpm dlx --package <pacote>@<versão>` dos workflows, do
`.pre-commit-config.yaml` e do README, e os pacotes deste repo pela versão única
(`vX.Y.Z`). Esses pacotes chegam com o lockfile: o preset roda
`pnpm install --lockfile-only --ignore-scripts` no PR, o único comando que o runner permite
(`allowedCommands`), que recalcula o lockfile sem rodar código de pacote.

Regra nova no preset vale para todos; versão escrita num lugar que só um projeto usa se corrige no
projeto, não aqui. As tags das imagens do uv e do pnpm são cópias que o Renovate sobe junto da
versão exata (o `version` do `setup-uv`, o `packageManager`), e os hooks `python-base` e `pnpm-base`
reprovam a que divergir. O `[tool.uv] required-version` é a mínima do terminal e não sobe sozinho.

Conferir uma mudança no preset antes do merge (pelo pnpm: o `devEngines` deste repo recusa o `npx`):
`pnpm dlx --package renovate@45.49.11 renovate-config-validator --no-global renovate/*.json5`.

## Pyright: `pyright/base.json` pelo hook `pyright-base`

O mesmo esquema do Ruff: o `extends` do Pyright só lê arquivo local, e o hook mantém a cópia na raiz
do projeto (o `hooks/check_pyright.py` copia pelo mesmo `hooks/sync_base.py` do Ruff). Depois ele
reprova o que contornaria a base: no `pyrightconfig.json`, qualquer chave além dos fatos do projeto
(caminhos, ambiente, versão do Python, `executionEnvironments` com `root`/`extraPaths`) ou um
`extends` que não seja a cópia; nos `.py` e `.pyi` do git que o Pyright analisa (o
`include`/`exclude` do projeto, fora o `ignore` da base), o comentário `# pyright: <modo ou regra>`
e tudo o que cala um erro em vez de corrigi-lo: todo `# type: ignore` e todo `# pyright: ignore` fora
o marcador de lib sem stubs publicados (`# pyright: ignore[reportMissingTypeStubs]` no import). O
`noqa` que fura o `TID251` é do hook `ruff-base`. Pasta passada em `args` quando o
`pyrightconfig.json` não está na raiz.

**Sem contorno de tipo** (decisão do PO, 2026-11-05): `Any` e `cast` são proibidos pelo `TID251` do
padrão Ruff, testes incluídos; dado dinâmico (JSON, TOML, payload) é `object` (ou
`dict[str, object]`) estreitado com `isinstance` ou validado. Ignorar o erro é proibido pelo hook. O
que nenhuma ferramenta pega, e o review cobra: renomear para escapar de regra (a variável
`PASSWORD_…` que vira `CREDENTIAL_…` para o `S105` não ver), em vez de corrigir ou de marcar o falso
positivo com `noqa` e o motivo.

**Bibliotecas de terceiros:** o Pyright penaliza o nosso código, não a lib. Lib com pacote de stubs
mantido tem o pacote no grupo `dev` (o `reportMissingTypeStubs` reprova até ele entrar); lib sem
stubs publicados leva o marcador acima em cada import dela, que sai sozinho quando um pacote de stubs
for instalado (o `reportUnnecessaryTypeIgnoreComment` o reprova). Fora isso, não se escreve stub,
cast nem ignore para compensar tipo de lib.

```yaml
# .pre-commit-config.yaml
- repo: https://github.com/welt-studio/standards
  rev: v15.2.0
  hooks:
    - id: pyright-base
    - id: pyright
      args: [backend] # a pasta do pacote Python (obrigatória; `.` quando é a raiz)
      # pass_filenames: false # projeto sem fila do strict: o projeto inteiro em todo commit
```

O hook `pyright` também vem daqui (`hooks/run_python_tool.py`): roda o Pyright do projeto
(`uv run --project <pacote> pyright`, da raiz) nos `.py` e `.pyi` do commit que o
`pyrightconfig.json` analisa: o da raiz, ou o do pacote quando a raiz não tem (o Pyright recebe
`--project <pacote>`). O commit que muda o `pyrightconfig.json`, o `pyright-base.json` ou o `uv.lock`
(a versão do Pyright, os stubs) roda no projeto inteiro.

```jsonc
// pyrightconfig.json, na raiz do projeto: só fatos dele
{
  "extends": "./pyright-base.json",
  "include": ["backend"],
  "venvPath": "backend",
  "venv": ".venv",
}
```

| Bloco                                | O que fixa                                                                                                                                                                                                                                                         |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `typeCheckingMode`                   | `strict` em tudo, testes incluídos. A anotação de parâmetro e de retorno é do `ANN` do Ruff, que não vale nos testes                                                                                                                                               |
| `reportUnknown*`                     | a família toda desligada (`Member`, `Argument`, `Variable`, `Parameter`, `Lambda`): o `Unknown` das bibliotecas mal tipadas reprovava cada linha que as tocava. O Pyright não separa o da biblioteca do nosso: `items = []` que recebe qualquer coisa também passa |
| `reportPrivateUsage`                 | desligada: acesso a privado é do Ruff (`SLF001`), que o cobra no código e o libera nos testes                                                                                                                                                                      |
| `reportMissingParameterType`         | desligada: parâmetro sem anotação é do Ruff (`ANN001`-`ANN003`), que o cobra no código e o libera nos testes. A fixture do pytest é injetada pelo nome, e o teste roda inteiro a cada suíte: um tipo errado ali já falha no pytest                                 |
| `enableTypeIgnoreComments`           | `false`: o `# type: ignore` não vale (o erro continua aparecendo), e o hook reprova o comentário                                                                                                                                                                   |
| `reportUnnecessaryTypeIgnoreComment` | o marcador `# pyright: ignore[reportMissingTypeStubs]` que não ignora nada reprova: a lib ganhou stubs, e o marcador sai                                                                                                                                           |
| `ignore`                             | os ignores comuns (migrations geradas, `vendor/`, minificados) não são acusados (como no Ruff, no Prettier e no jscpd); quem os usa continua conferido contra os tipos deles. O projeto não declara `ignore`, que substituiria este                                |

O projeto não declara `strict` nem põe `# pyright: strict` num arquivo: no Pyright, os dois religam
toda regra do strict (nas pastas da lista, ou no arquivo), inclusive as `reportUnknown*` que a base
desliga; o hook reprova os dois. Projeto que vem da v1 apaga a lista; os testes passam a ser
cobrados pelo resto do strict (genérico sem argumento no `reportMissingTypeArgument`, a inferência
estrita de `list`/`dict`/`set`, lib sem stubs no `reportMissingTypeStubs`).

Nenhuma outra regra desligada: o projeto não declara `report*`. A versão do Pyright é o pin do
`pyproject.toml` de cada projeto, que o Renovate sobe. O hook do projeto checa os arquivos do commit
(a fatia que se commita); a CI checa o projeto inteiro e fica vermelha até a fila zerar, porque um
contrato quebrado aparece em quem chama a função, fora do commit. Os arquivos do commit são o
ponto de partida enquanto o projeto tem fila: checar tudo no commit reprovaria todo commit pelos
erros que já existem. Projeto sem fila passa a checar o projeto inteiro também no hook
(`pass_filenames: false` no hook `pyright`), como o próprio standards, que já está em zero.

**Projeto Django:** os stubs do Django são os do `django-types`, feitos para o Pyright. O
`django-stubs` depende do plugin do mypy, e sem ele todo campo de model sai `Unknown`. Os stubs do
DRF continuam os do `djangorestframework-stubs` (o `djangorestframework-types` está parado e perde o
tipo genérico do serializer). Como este puxa o `django-stubs` por dependência, e os dois se instalam
na mesma pasta, o `pyproject.toml` o exclui:

```toml
[tool.uv]
exclude-dependencies = ["django-stubs", "django-stubs-ext"]
```

No comichub, a troca levou o Pyright de 2374 para 1476 erros (2026-10-26).

## TypeScript: `@welt-studio/tsconfig`

Pacote em `tsconfig/`, instalado por tag do git como o do ESLint:

```json
"@welt-studio/tsconfig": "github:welt-studio/standards#v15.2.0&path:/tsconfig"
```

```jsonc
// tsconfig.json do projeto: só fatos dele
{
  "extends": "@welt-studio/tsconfig/base.json",
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["ES2022", "DOM"],
    "jsx": "react-jsx",
    "noEmit": true,
  },
  "include": ["src"],
}
```

A base liga, além do `strict`: `noUncheckedIndexedAccess` (acesso por índice pode ser `undefined`),
`noImplicitOverride`, `noImplicitReturns`, `noFallthroughCasesInSwitch`, `verbatimModuleSyntax`,
`isolatedModules` e `erasableSyntaxOnly` (sem `enum` nem parameter property). Variável e parâmetro
sem uso ficam com o ESLint. Módulo `ESNext` com resolução `bundler`, `skipLibCheck`.

O `tsc` checa o projeto inteiro (não há "só os arquivos do commit"): com a base adotada, a CI fica
vermelha até o projeto zerar os erros que ela acusa, que estão no índice de adequação dele.

## Prettier: `@welt-studio/prettier-config` e o hook `prettier-base`

Pacote em `prettier/`, instalado por tag do git como os outros, e declarado no `package.json` do
projeto, que não tem `.prettierrc`:

```json
"prettier": "@welt-studio/prettier-config",
"devDependencies": {
  "@welt-studio/prettier-config": "github:welt-studio/standards#v15.2.0&path:/prettier"
}
```

O estilo é o padrão do Prettier (aspas duplas, vírgula no fim em tudo, parênteses na arrow
function, `lf`), com `printWidth` 100. O plugin de GLSL vem no pacote: formata shader
(`.glsl`, `.vert`, `.frag`) e não faz nada em projeto sem shader. O `prettier` (3) é
`peerDependency`, na versão do projeto.

O `.prettierignore` fica só com o que é versionado e não se formata: os ignores comuns (saída de
gerador, `vendor/`, `*.min.*`; ver "Ignores comuns"), os lockfiles e os templates Jinja/Django. Ele não herda arquivo de pacote, então é cópia do
`prettier/ignore`, mantida pelo hook `prettier-base` (o mesmo `hooks/sync_base.py` do Ruff e do
Pyright).
Projeto em que o Prettier roda de dentro de uma pasta passa a pasta em `args`:

```yaml
# .pre-commit-config.yaml
- repo: https://github.com/welt-studio/standards
  rev: v15.2.0
  hooks:
    - id: prettier-base
      args: [frontend] # só onde o Prettier roda de `frontend/`
```

O hook do Prettier é o mesmo em todo projeto: `pnpm exec prettier --write --ignore-unknown`, nos
arquivos do commit. Na CI, ele reprova o arquivo que mudaria. É a única conferência da formatação: o
ESLint não a repete, e o `standards-version` reprova o projeto com o hook `eslint` e sem o `prettier`,
com outro comando, com chave que o desligue ou restrinja (`PRETTIER_REFUSED_KEYS` do
`hooks/check_standards.py`), com `files`/`exclude` que deixe de fora JS/TS que o ESLint recebe, ou
com o `prettier` no `skip` da CI. O ESLint é reconhecido também pelo comando, com qualquer `id`.

O projeto inteiro se formata pelo mesmo hook, nunca por `prettier .` direto:
`uv run pre-commit run prettier --all-files`. O hook só recebe arquivo versionado e respeita o
`exclude` dele; o `prettier .` lê só o `.gitignore` da pasta de onde roda (não os de subpastas) e
entraria em `dist/`, artefatos e pastas ignoradas mais abaixo.

## jscpd: `jscpd/` pelos hooks `jscpd-base` e `jscpd`

O jscpd não herda config de pacote, então o padrão chega como cópia, pelo mesmo `hooks/sync_base.py`: o
hook `jscpd-base` mantém na raiz do projeto o `.jscpd.json` (a trava). O JSON do jscpd não aceita
comentário nem chave a mais (avisa campo desconhecido a cada execução), então a cópia sai sem o
aviso de "gerado, não edite": ele fica no
comentário do bloco do hook no `.pre-commit-config.yaml` do projeto, e o hook desfaz qualquer
edição da cópia.

O hook `jscpd` roda o jscpd no repo inteiro, com essa cópia. O jscpd 5 é um binário (Rust) que sai
também no PyPI, então ele vem pelo `uvx`, na versão do standards: sem Node nem `package.json`, igual
em projeto Python, Node e Rust, e o projeto não declara o `jscpd` nas dependências dele. O Renovate
sobe a versão no standards (regex do `uvx`). Os dois hooks são obrigatórios (ver "Versão e
publicação"): o `standards-version` reprova o projeto sem eles, com chave além do `id` ou com um
`jscpd` local.

```yaml
# .pre-commit-config.yaml
- repo: https://github.com/welt-studio/standards
  rev: v15.2.0
  hooks:
    - id: jscpd-base
    - id: jscpd
```

A `jscpd-v2.0.0` tirou o relatório semântico (`.jscpd-semantic.json`), que rodava um modelo de
embeddings sobre o código (decisão do PO, `2026-11-17`). Ao subir o `rev`, o projeto apaga a cópia
velha e o script que a usava: o hook só mantém o que gera, e não apaga a cópia que deixou de gerar.

| Arquivo               | O que fixa                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `.jscpd.json` (trava) | Python, TS/TSX, JS/JSX, Rust, shader (GLSL e WGSL) e shell, no repo inteiro; qualquer clone de 6 linhas ou mais reprova (`exitCode` 1; o limite é escrito porque o jscpd até a 5.4.3, com o padrão 5, só pegava de 6 para cima, e a 5.4.4 corrigiu a conta: decisão do PO, `2026-12-26`). Fora: o que o git ignora (o jscpd lê o `.gitignore`), migrations, `*.gen.ts`, `vendor/`, `*.min.*` e `docs/` (protótipo e exemplo de documentação não são código final). Linhas de import (TS/JS e Python) não contam: dois arquivos com os mesmos imports não duplicam lógica |

**Exceção do projeto: `.jscpd-exceptions.toml`.** A régua é uma só, mas o código que não é final é
do projeto (espeto de medição, ferramenta descartável): ele lista na raiz as pastas que ficam fora da
conta, cada uma com o motivo, como o `.audit-exceptions.toml` da auditoria. O hook `jscpd`
(`hooks/run_jscpd.py`) junta a lista ao `ignore` da cópia numa config temporária, e a cópia segue
intocável. Sem validade: espeto não deixa de ser espeto. Reprova entrada sem `reason`, chave além de
`path` e `reason`, e `path` que não é uma pasta da raiz terminada em `/**` (arquivo solto se corrige
ou leva o marcador abaixo; `**/**` calaria o repo inteiro).

```toml
# .jscpd-exceptions.toml
[[exception]]
path = "crates/spike_*/**"
reason = "Espeto é medição e vai para o lixo: as rotas se repetem de propósito (CLAUDE.md, regra 2)."
```

**Marcador no código: `jscpd:ignore-start`.** Para o trecho que repete de propósito e tem decisão
escrita (a duplicação estrutural aceita). O hook reprova o marcador sem o motivo na mesma linha
(`// jscpd:ignore-start — ADR-0013: DTO de fronteira`) e o que não fecha com `jscpd:ignore-end` no
mesmo arquivo. Vale o marcador num comentário (`//`, `#`, `/*`, `*`, `<!--`), no começo da linha ou
no fim dela, depois do código, como o jscpd o lê; e só nos arquivos que o jscpd lê (linguagens do
`format`, fora do `ignore` e das exceções), versionados ou novos.

O hook roda sobre o repo inteiro (`pass_filenames: false`: a cópia que importa é a de uma função que
já existe em outro arquivo) e em todo commit (`always_run`, menos de um segundo nos projetos): um
`files:` ou `exclude:` no topo do `.pre-commit-config.yaml` vale para todos os hooks, e um que
tirasse todo arquivo desligaria o jscpd calado. As linguagens ficam só no `format` da cópia. Na subida para a `v9.0.0`,
o projeto troca o `jscpd` local pelo publicado, tira o `jscpd` das dependências e do `skip` da CI, e
o projeto que ainda não tinha jscpd (o Rust) corrige a duplicação que ele achar. Os relatórios de código morto e complexidade
(`.jscpd-health.json`) são do projeto, porque os pontos de entrada são fatos dele.

## pnpm: scripts de instalação das dependências

Nenhuma dependência roda script de instalação (`preinstall`/`install`/`postinstall`), e o projeto
só se instala pelo pnpm, que recusa a versão com menos garantia de origem que as anteriores. São três
declarações, iguais em todo projeto:

```yaml
# pnpm-workspace.yaml
strictDepBuilds: false
trustPolicy: no-downgrade
```

```json
// package.json (a versão do pnpm fica só aqui, sem o `packageManager`)
"devEngines": {
  "packageManager": { "name": "pnpm", "version": "12.19.0", "onFail": "download" }
}
```

| Regra                                                                 | Por quê                                                                                                                                                                                                                                                     |
| --------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Sem `allowBuilds`                                                     | no pnpm, pacote fora do `allowBuilds` nunca roda script. Sem lista, nada roda, em nenhuma versão (um `true` liberaria também as versões futuras: o cenário do worm Shai-Hulud). Pacote que precise mesmo do script é exceção do PO, registrada no TECH_DEBT |
| `strictDepBuilds: false`                                              | com ele ligado (o padrão), cada pacote com script teria de ser listado à mão como `false` só para a instalação não travar, inclusive os de outro sistema (o `fsevents` do macOS). Desligado, a instalação passa e avisa: `Ignored build scripts: …`         |
| `devEngines.packageManager` com a versão exata e `onFail: "download"` | `npm install` reprova (`EBADDEVENGINES`) sem instalar nada, então não há `.npmrc` a manter; o pnpm de outra versão baixa e usa a do projeto, e o `pnpm/setup` da CI instala essa mesma. Sem versão, o `pnpm/setup` 3.2 recusa o projeto                     |
| Sem `ignoreScripts` e sem `--ignore-scripts` no `pnpm install`        | já não roda script nenhum; essas formas também pulam os scripts do próprio projeto e não avisam o que foi pulado                                                                                                                                            |
| `trustPolicy: no-downgrade`                                           | o pacote que publicava com prova de origem (assinatura do CI do projeto) e passa a publicar sem ela é o sinal de conta tomada: o pnpm recusa a versão na instalação (`ERR_PNPM_TRUST_DOWNGRADE`)                                                            |

A versão recusada que for legítima entra no `trustPolicyExclude`, com o motivo em comentário e sempre
com a versão exata: o nome só, ou uma faixa, desligaria a conferência das versões futuras.

```yaml
trustPolicyExclude:
  # Publicada à mão pelo mesmo mantenedor; sai quando subir para a 5.2.0 ou mais nova.
  - reselect@5.1.1
```

O pacote que está no catálogo tem a versão só lá: todo `package.json` do workspace o declara como
`catalog:` (ou `catalog:<nome>`), em qualquer seção, inclusive a `peerDependencies`. Com faixa
própria, ele fica para trás quando o catálogo sobe, e o pnpm instala duas versões: no welt-studio, o
`"react": "^19.0.0"` do pacote de componentes deixou duas cópias do React e derrubou os testes do
frontend.

O hook `pnpm-base` (`hooks/check_pnpm.py`) trava a política: reprova o commit se faltar o
`strictDepBuilds: false`, o `trustPolicy: no-downgrade` ou o `devEngines.packageManager` completo,
ou se voltar `allowBuilds`, `onlyBuiltDependencies`, `dangerouslyAllowAllBuilds`, `ignoreScripts` ou
o `packageManager` (a segunda declaração da versão), ou se entrar `trustPolicyIgnoreAfter`,
`trustLockfile` (que pula a conferência), `sharedWorkspaceLockfile` (o lockfile único é a lista dos
pacotes a conferir) ou exceção sem versão exata ou sem motivo. Reprova também o pacote do catálogo com faixa própria (nos
`package.json` que o `pnpm-lock.yaml` lista como do workspace), o comentário antes da primeira chave do
`pnpm-workspace.yaml` com catálogo (o Renovate o apaga ao atualizar o catálogo) e a tag da imagem `ghcr.io/pnpm/pnpm` num Dockerfile
versionado que divirja da versão do `devEngines.packageManager`, por variável ou sem tag: o Renovate
sobe as duas juntas, e o hook pega a escrita à mão. Versões antigas do pnpm 12 reescrevem o
`pnpm-workspace.yaml` a cada instalação com um `allowBuilds` de placeholders, que o hook então
acusa: o `onFail: "download"` evita isso, porque o pnpm troca de versão sozinho.

```yaml
# .pre-commit-config.yaml
- repo: https://github.com/welt-studio/standards
  rev: v15.2.0
  hooks:
    - id: pnpm-base
      args: [frontend] # só onde o pnpm-workspace.yaml não está na raiz
```

O `pnpm-lock.yaml` do pnpm 12 tem dois documentos YAML (o primeiro fixa o próprio pnpm, o segundo é
o lock), e o `check-yaml` recusa arquivo assim. A flag `--allow-multiple-documents` entra **só no
lockfile**, num hook próprio: valendo para todos os YAMLs, um `---` perdido num compose ou workflow,
que só lê o primeiro documento, passaria calado.

```yaml
# .pre-commit-config.yaml (repo pre-commit-hooks)
- id: check-yaml
  exclude: (^|/)pnpm-lock\.yaml$
- id: check-yaml
  name: Check YAML syntax (pnpm-lock, multi-documento)
  alias: check-yaml-pnpm-lock
  args: [--allow-multiple-documents]
  files: (^|/)pnpm-lock\.yaml$
```

## Testes (pytest): hook `pytest-base`

O pytest não tem `extends` e não mescla configs (vale o primeiro arquivo achado), então não há
cópia: o projeto é dono do `[tool.pytest.ini_options]` e do `[tool.coverage]`, e o hook
`pytest-base` (`hooks/check_pytest.py`) reprova, com o motivo, quando falta o que o padrão exige.

```yaml
# .pre-commit-config.yaml
- repo: https://github.com/welt-studio/standards
  rev: v15.2.0
  hooks:
    - id: pytest-base
      args: [backend] # a pasta do pacote Python, quando o pyproject.toml não está na raiz
```

| Exigido                                                                                                                          | Por quê                                                                                                                |
| -------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `strict = true`                                                                                                                  | pytest 9: marker não declarado, opção de config desconhecida e `xfail` que passa viram erro                            |
| `filterwarnings` começando por `"error"`, e depois dele só a fronteira (abaixo); `addopts` sem `-W` nem `-p no:warnings`         | aviso do nosso código (depreciação, inclusive) reprova na hora; aviso que nasce dentro de lib não                      |
| `python_files = ["test_*.py"]`                                                                                                   | uma forma só de nome de arquivo de teste                                                                               |
| `addopts` com `--disable-socket` e `--allow-hosts=<hosts>`                                                                       | teste não acessa a rede; os hosts liberados (banco local) são fato do projeto                                          |
| `addopts` com `--cov` (ou `--cov=<pasta>`)                                                                                       | o `fail_under` só vale quando a cobertura roda: sem a flag no `addopts`, um `pytest` sem ela passa abaixo do piso      |
| `timeout = 60`                                                                                                                   | teste travado falha; o lento de propósito declara `@pytest.mark.timeout(...)`                                          |
| `[tool.coverage.run]` `branch = true`, `source`, sem `omit`                                                                      | a cobertura conta os dois lados de cada `if`, sobre todo o código da aplicação                                         |
| `[tool.coverage.report]` `fail_under = 80`                                                                                       | piso igual para todos (o do front é o mesmo)                                                                           |
| `[dependency-groups] dev` com `pytest-cov`, `pytest-xdist`, `pytest-randomly`, `pytest-timeout`, `pytest-socket`, `time-machine` | cobertura, paralelismo, ordem aleatória (pega teste que depende de outro), timeout, rede bloqueada, relógio controlado |
| `asyncio_default_fixture_loop_scope`, no projeto com `pytest-asyncio`                                                            | sem a chave o plugin avisa ao iniciar, e a partir do pytest 9.2 o aviso reprova antes de qualquer teste                |

O filtro de avisos do Python vale para o processo inteiro: com só `"error"`, um aviso que nasce
dentro do diffusers ou do transformers reprova teste nosso, e a saída viraria corrigir lib de
terceiro. A régua é para o nosso código, então o projeto que depende de lib que avisa declara a
fronteira, inteira (com aspas simples: são regex, e o TOML não mexe na `\`):

```toml
filterwarnings = [
    'error',                               # exigido como primeira linha
    'default',                             # aviso emitido dentro de lib: relatório, não reprova
    'error::pytest.PytestWarning',         # aviso do pytest sobre os nossos testes
    'error::ResourceWarning',              # conexão ou arquivo que não foi fechado
    'error:::(.+\.)?(test_\w*|conftest)$', # módulos de teste e conftest, em qualquer modo de import
    'error:::nebulai(\.|$)',               # um por pacote do [tool.coverage.run] source
]
```

O pytest aplica a última regra que casar. O aviso é atribuído ao módulo que o `stacklevel` aponta:
quando o nosso código chama uma API depreciada da lib, o aviso cai na nossa linha e reprova, porque
a correção é nossa. Só o que nasce dentro da lib vira relatório.

- `pytest.PytestWarning`: classe de teste que não é coletada, exceção perdida numa thread ou no
  `__del__`, teste que devolve valor. O pytest emite esses avisos sem módulo nosso, então só a
  categoria os pega.
- `ResourceWarning`: o aviso de conexão ou arquivo não fechado sai quando o coletor destrói o
  objeto, e fica com o módulo que rodava naquela hora (até o `inspect` da stdlib), não com quem
  abriu. Por módulo, um vazamento nosso iria para o relatório.
- Testes: o nome do módulo muda com o modo de import (`test_x` no `prepend` sem `__init__.py`,
  `tests.test_x` no `importlib`); a regex casa pelo nome do arquivo, que o `python_files` fixa.
- Pacotes: o módulo é regex ancorada só no início, então o `(\.|$)` é obrigatório — sem ele,
  `error:::app` pegaria a lib `apprise`. Os pacotes saem do `[tool.coverage.run] source`, que com a
  fronteira lista nomes de import (`app`, `app/core` vira `app\.core`; `.` não serve).

Depois do `"error"`, o hook aceita só isso: nada, ou essa fronteira, completa e com os pacotes do
`source` (a ordem depois do `default` é livre). Na falta, ele imprime a lista certa para colar.
Exceção por lib ou por mensagem (`ignore::DeprecationWarning:diffusers`, `ignore`) reprova, e
também `-W`/`--pythonwarnings` e `-p no:warnings` no `addopts`, que valem por cima do ini: com a
fronteira nenhuma exceção é necessária. Fica fora do alcance do hook, que só lê o `pyproject.toml`,
o `@pytest.mark.filterwarnings("ignore…")` num teste.

Fica com o projeto o que é fato dele: `testpaths`, `pythonpath`, markers, `asyncio_mode`,
`DJANGO_SETTINGS_MODULE`, o número de workers do xdist. Com o `--cov` no `addopts`, a CI e o
`pre-push` rodam só `uv run pytest` (o `--cov-report=term-missing:skip-covered` no `addopts` mostra
as linhas que faltam).

Rodar um arquivo ou um teste só: `uv run pytest --no-cov <caminho>`. Com o `--cov` no `addopts`, a
cobertura é medida em toda execução, e um teste isolado cobre pouco do código: sem o `--no-cov`, o
pytest termina com "Required test coverage of 80% not reached" e sai com falha, mesmo com todos os
testes passando. O piso vale para a suíte inteira (CI e `pre-push`). O mesmo no vitest: `vitest run
<arquivo>`, sem `--coverage`.

O hook reprova também `pyproject.toml` que não é TOML válido, com o erro do
parser. Os testes do hook ficam em `tests/test_check_pytest.py` (ver "Desenvolver este repo").

## Dependências Python (deptry): hook `deptry`

O [deptry](https://deptry.com/) compara os imports do código com as dependências do
`pyproject.toml` do pacote, como o Knip faz no JS com o `package.json`. O hook `deptry` roda
`uv run --directory <pacote> deptry .` e reprova com o que ele acusa:

| Regra    | O que reprova                                                                                                         |
| -------- | --------------------------------------------------------------------------------------------------------------------- |
| `DEP001` | import de pacote que não está declarado (funciona só porque veio como dependência de outro, ou porque sobrou no venv) |
| `DEP002` | dependência declarada que nenhum código importa                                                                       |
| `DEP003` | import direto de dependência transitiva: declarada por outro pacote, não pelo projeto                                 |
| `DEP004` | dependência do grupo `dev` importada no código da aplicação (no deploy, sem o `dev`, o import quebra)                 |

O projeto adota com o deptry no grupo `dev` (`uv add --dev deptry`; a versão é a do `uv.lock`, que
o Renovate sobe) e o hook:

```yaml
# .pre-commit-config.yaml
- repo: https://github.com/welt-studio/standards
  rev: v15.2.0
  hooks:
    - id: deptry
      args: [backend] # a pasta do pacote Python (obrigatória; `.` quando o pyproject.toml é o da raiz)
```

O hook não tem script: ele chama o `uv` direto (`language: system`). Sem o `deptry` no grupo `dev`,
o uv reprova com `Failed to spawn: deptry`. O deptry roda no ambiente do projeto (`uv run`), e não
num ambiente isolado do pre-commit, porque é pelos metadados dos pacotes instalados que ele sabe de
que distribuição vem cada import (`yaml` → `pyyaml`). Ele
roda quando o commit toca `.py`, `pyproject.toml` ou `uv.lock`, sobre o pacote inteiro
(`pass_filenames: false`): a dependência que sobra é a que o commit deixou de importar.

Exceção vai no `[tool.deptry.per_rule_ignores]` do `pyproject.toml` do pacote, só para fato do
projeto, com o motivo num comentário: pacote que nenhum código importa porque é usado por CLI, entry
point, driver ou plugin carregado por string (o `psycopg` que o Django carrega pelo `ENGINE`, o
`uvicorn` do comando de subida). O deptry reconhece como código próprio só o que está na raiz do
pacote; módulo em outra pasta (layout `src/`, ou scripts importados pelo nome, como os de `hooks/`
deste repo) vai no `known_first_party` do `[tool.deptry]`, o mesmo fato do `known-first-party` do
Ruff.

```toml
[tool.deptry.per_rule_ignores]
# O Django carrega o driver do banco pelo `ENGINE` do settings, por string.
DEP002 = ["psycopg"]
```

## Testes (vitest): `@welt-studio/vitest-config`

Pacote em `vitest/`, instalado por tag do git como os outros. O projeto só declara os aliases (e um
setup próprio, se tiver):

```typescript
// vitest.config.ts
import { weltVitestConfig } from "@welt-studio/vitest-config";
import { mergeConfig } from "vitest/config";

import viteConfig from "./vite.config";

export default mergeConfig(weltVitestConfig(), { resolve: viteConfig.resolve });
```

| O que fixa                                               | Por quê                                                                                                                                                                                                                                                                                                              |
| -------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `jsdom`, `--no-webstorage`                               | o `localStorage` do Node 25+ cobriria o do jsdom                                                                                                                                                                                                                                                                     |
| `globals: false`                                         | `describe`/`it`/`expect` importados de `"vitest"`: sem import, o `tsc` reprova                                                                                                                                                                                                                                       |
| `include: ["src/**/*.test.{ts,tsx}"]`                    | teste unitário ao lado do arquivo que testa; E2E é do Playwright                                                                                                                                                                                                                                                     |
| `sequence.shuffle`                                       | ordem aleatória                                                                                                                                                                                                                                                                                                      |
| `maxWorkers` de 2 a 3                                    | na CI de 2 núcleos o Vitest rodaria um arquivo por vez; na máquina de quem desenvolve, ocuparia quase todos os núcleos e travaria a suíte de outro projeto                                                                                                                                                           |
| `testTimeout` de 15 s                                    | o prazo pega o teste travado, não o lento: sem isolamento, o teste que estoura reprova os seguintes do mesmo processo                                                                                                                                                                                                |
| `restoreMocks`                                           | todo `vi.spyOn` volta ao original depois de cada teste: mock esquecido não vaza para o teste seguinte                                                                                                                                                                                                                |
| Cobertura v8 sobre `src/**`, piso 80 nas quatro métricas | o mesmo piso do backend, contando o código que nenhum teste importa                                                                                                                                                                                                                                                  |
| Setup                                                    | `jest-dom`, `cleanup()` entre testes (sem `globals` o Testing Library não limpa sozinho) e o servidor MSW com `onUnhandledFrame: "error"`: requisição sem handler reprova, nada sai para a rede. O projeto registra os handlers com `server.use(...)` (`import { server } from "@welt-studio/vitest-config/server"`) |

**Isolamento entre arquivos.** De fábrica, o Vitest monta um jsdom e recarrega os módulos a cada
arquivo de teste. A suíte que passa sem isso liga `weltVitestConfig({ isolate: false })`: o ambiente
é reaproveitado, e o padrão devolve antes de cada arquivo:

- o relógio (`vi.useFakeTimers`), os globais (`vi.stubGlobal`) e as variáveis de ambiente (`vi.stubEnv`);
- o `localStorage`, o `sessionStorage`, os cookies e a URL;
- os atributos do `<html>` e do `<body>` (a classe do tema, por exemplo).

O resto é do projeto: um `vi.mock` em arquivo de teste pode não pegar, porque outro arquivo já
carregou o módulo; o `vi.resetModules` deixa duas cópias do módulo; e estado guardado em módulo passa
de um arquivo para o outro. Antes de adotar, a suíte roda algumas vezes com
`vitest run --no-isolate`, porque a ordem é aleatória.

O jsdom vem do pacote. O projeto instala o `vitest` e o `@vitest/coverage-v8`, **na mesma versão**:
o `coverage-v8` exige a versão exata do `vitest` como `peerDependency`, e o Vitest avisa "Running
mixed versions is not supported" quando elas diferem (o Renovate sobe as duas no mesmo PR, pelo
grupo de monorepo do Vitest que o `config:recommended` traz). O que o teste importa (`@testing-library/react`, `@testing-library/dom`,
`@testing-library/jest-dom`, `msw`) o projeto também declara, porque o pnpm só deixa importar o que
está no `package.json` (e o Knip cobra o mesmo); os `peerDependencies` do pacote dizem as versões
aceitas, com a mesma faixa para o `vitest` e o `coverage-v8` (o teste do pacote confere). Projeto sem nenhum teste reprova na CI (`vitest run` sem arquivo
de teste sai com erro). Scripts: `test` (`vitest run`) e `test:coverage` (`vitest run --coverage`),
este na CI.
