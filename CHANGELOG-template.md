# Changelog

Todas as mudanças notáveis deste projeto serão documentadas neste arquivo.

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/),
e este projeto adere ao [Semantic Versioning](https://semver.org/lang/pt-BR/).

Este é o histórico do template. O `CHANGELOG.md` do pacote gerado vem do
`CHANGELOG.md.jinja` e não leva este arquivo.

## [Não lançado]

### Adicionado

- O pacote gerado nasce com o **kit do fetcher** (`quantilica-core` 0.40.0): a casca da
  CLI (`cli.py`) usa `quantilica.core.standalone`, o `convert` do `plugin.py` é o
  `lazy_lake_convert` de `quantilica.core.lazy_convert`, e os quatro testes de molde
  (identidade, import guard da CLI, import guard do `convert` e documentação dos dados,
  em modo estrito) vêm da classe `quantilica.core.testing.FetcherKitTests`, herdada em
  `tests/test_kit.py`. O fetcher novo não copia nada disso (FPQ-09, FPQ-10).
- O pacote gerado nasce com o **lake tipado** (ADR de 16/12/2026): `lake.py` com um
  `DatasetSpec` por dataset e `contract=` apontando para `contrato()`, que lê
  `contratos/<dataset_id>.columns.toml` por `quantilica.analytics.lake_comum`
  (`quantilica-analytics` 0.25.0), e um dataset de exemplo, `principal`, completo: entrada
  de catálogo (`annual_datasets`), contrato de colunas (string, data, decimal, inteiro e
  lógico), `DatasetSpec` com partição `ano`, página em `docs/datasets/principal.md` com a
  tabela `Variáveis` gerada do contrato, `principal.schema.json` e o CSV de exemplo.
- `tests/test_lake_tipado.py` (contrato empacotado achado por `importlib.resources`,
  nomes conformados, tipos Arrow, rodapé `quantilica.*`, cabeçalho com outra caixa,
  coluna extra, data inválida, reconversão, esquema de referência da documentação) e
  `tests/test_plugin.py` (política de frescor e saída padrão). O `conftest.py` ganha as
  fixtures `csv_principal` e `escrever_bruto`.
- O `plugin.py` declara a `freshness_policy` (`HEAD_OR_MANIFEST`, com a tabela das
  três políticas em comentário) e comenta a regra de `expected_empty_groups`.
- O `pyproject.toml` gerado ganha o teto de complexidade do ruff (D12: `C901`,
  `PLR0915`, `PLR0912` e `PLR0913`, com a lista congelada vazia).

### Alterado

- O `.github/workflows/test.yml` gerado nasce com o job do piso **bloqueante** (sem a
  linha `piso: informative`): os pisos do molde foram medidos em 3.12, 3.13 e 3.14, com e
  sem lake, e a exceção temporária deixa de ser necessária.
- Pisos do pacote gerado: `quantilica-core>=0.40.0` (também no `quantilica-core[docs]` do
  grupo `dev`), `quantilica-analytics>=0.25.1` e `polars>=1.37.0`. A suíte gerada, o
  `ruff check`, o `ruff format --check` e o `pyright` passam nos pisos
  (`uv run --isolated --no-sources --resolution lowest-direct --all-extras`) em 3.12, 3.13
  e 3.14, com e sem lake. A 0.25.1 (e não a 0.25.0) é o piso porque a 0.25.0 reexportava
  `DatasetSpec` e `SpecLakeConverter` sem marcá-los e o pyright reprovava o `lake.py`
  gerado; o `polars>=1.0.0` era piso falso (o `quantilica-analytics` já exige 1.37.0). O
  `quantilica-cli>=0.22.0` do grupo `dev` foi conferido e fica: nada do que o molde gera
  usa `FetcherApp.last_download_stats` (0.27.0); o fetcher que testa o sync com os
  contadores do download sobe o piso do `quantilica-cli` no próprio `pyproject.toml`.
- `cli.py` gerado passa a chamar `app(argv)` sem alterar `sys.argv`, a forma canônica da
  norma de CLI (FMD-17).
- O `catalog.py` gerado traz a entrada do exemplo, montada com `annual_datasets`: os
  helpers de `_catalog_base.py` deixam de ser código morto e o teste de caminho do bruto
  deixa de rodar vazio. O endereço é `exemplo.invalid`, que nunca resolve: troque pelo da
  fonte.
- `docs/README.md` gerado lista o dataset de exemplo (só com lake).
- Sem lake (`has_lake: false`), saem também o contrato, o dataset de exemplo, a página
  e o esquema dele, o CSV de exemplo e `tests/test_lake_tipado.py`; o `test_kit.py`
  desliga o teste de docs e os dois do `convert`.
- `tests_template/` confere o kit, o lake tipado, a página de exemplo (cabeçalho YAML com
  escape e ficha em dia) e roda a suíte e o pyright do pacote gerado com lake.

### Removido

- `default_output=Path("/data/<id>")` do `plugin.py` gerado: é o padrão do SDK, e a norma
  de CLI manda plugins 100% `FetcherApp` não o repetirem (FMD-17).
- Os quatro arquivos de teste copiados (`test_registry_info.py`, `test_cli_import_guard.py`,
  `test_convert_import_guard.py` e `test_docs.py`), a casca de `cli.py` e o `convert` do
  `plugin.py`: o kit os substitui.

### Corrigido

- O `.copier-answers.yml` do pacote gerado deixa de gravar o `_src_path` com o caminho
  local do template (que carregava o usuário da máquina): é sempre a URL pública
  `https://github.com/Quantilica/fetcher-template.git`. O `render.py` (`SRC_PATH`) e o
  modelo `{{ _copier_conf.answers_file }}.jinja` gravam o mesmo valor, então o
  `copier copy` de um checkout local e o `render.py` geram o mesmo arquivo. O
  `tests_template/` falha se qualquer arquivo do pacote gerado contiver `/home/`, o
  caminho do template, o home ou o usuário e a máquina de quem gerou.
- O `.github/workflows/test.yml` gerado aponta para a versão do workflow de testes
  compartilhado com o job do piso em matriz por versão do Python.
- Com `has_lake: false`, o pacote gerado deixa de trazer `src/<pacote>/lake.py`,
  `tests/test_lake.py` e `tests/test_docs.py`: os três caminhos saem no `_exclude`
  condicional, no nome renderizado e no caminho de origem com `.jinja`. O `pyproject`
  não declara o entry point `quantilica.lake` e o `plugin.py` não define `convert`.

## [0.3.1] - 2026-12-14

### Corrigido

- O grupo `dev` do pacote gerado declara `quantilica-core[docs]>=0.33.0`, que traz o
  PyYAML. Sem ele, o `tests/test_docs.py` e o `quantilica docs schema|update|check`
  quebravam com `ImportError` assim que existia uma página de dataset.
- O piso de `quantilica-analytics` no extra `analysis` sobe de `0.7.0` para `0.9.0`, a
  primeira versão com `DatasetSpec` e `SpecLakeConverter`, que o `lake.py` gerado
  importa. Com o piso antigo, a suíte do pacote recém-gerado falhava ao importar
  `DatasetSpec` nas menores versões (`--resolution lowest-direct`).
- `tests/test_convert_import_guard.py` sai com a quebra de linha final, e o
  `ruff format --check` deixa de reprovar o pacote recém-gerado.
- A docstring de `__init__.py` quebra em linhas curtas: com o nome da fonte longo, ela
  passava de 88 colunas (E501).
- A docstring de `_catalog_base.py` não passa mais de 88 colunas com ids de fonte de
  15 caracteres ou mais (E501).
- O `plugin.py` gerado fica no formato do `ruff format` também com textos de 70 a 75
  colunas em `licenca`, `orgao`, `nome` e `help`, e com aspas duplas em `orgao`; sem
  lake (`has_lake: false`), deixa de sair uma linha em branco a mais antes de `app`.
- Uma descrição com aspas duplas deixa de gerar um `pyproject.toml` inválido.

### Histórico anterior

Versões até a 0.3.0 antecedem a adoção deste changelog e estão registradas nas tags do
repositório: 0.3.0, 0.2.1 e 0.2.0.
