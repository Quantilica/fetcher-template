# Changelog

Todas as mudanças notáveis deste projeto serão documentadas neste arquivo.

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/),
e este projeto adere ao [Semantic Versioning](https://semver.org/lang/pt-BR/).

Este é o histórico do template. O `CHANGELOG.md` do pacote gerado vem do
`CHANGELOG.md.jinja` e não leva este arquivo.

## [Não lançado]

### Corrigido

- O `.github/workflows/test.yml` gerado aponta para a versão do workflow de testes
  compartilhado com o job do piso em matriz por versão do Python. O `piso` continua
  `informative`.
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
