"""Smoke do template: gera um pacote pelo ``render.py`` (sem copier nem rede).

Confere que o ``plugin.py`` declara o ``FetcherInfo`` com escape correto, que o pacote
nasce com o kit do fetcher (casca da CLI, ``convert`` e testes de molde vindos do
``quantilica-core``) e com o lake tipado (contrato de colunas, conversor por
``DatasetSpec`` e o dataset de exemplo documentado), que a suíte gerada passa e que o
``copier.yaml`` é YAML válido.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

jinja2 = pytest.importorskip("jinja2")
yaml = pytest.importorskip("yaml")

TEMPLATE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TEMPLATE))

import render  # noqa: E402


@pytest.fixture(scope="module")
def pacote(tmp_path_factory) -> Path:
    dest = tmp_path_factory.mktemp("gen")
    render.render_template(
        dest,
        source_id="zeta-norte",
        source_name="Fonte Zeta Norte",
        orgao='Órgão Zeta "ZN" \\ (ZETA)',
        homepage="https://zeta.example.gov.br/dados",
        cadencia="yearly",
        dominio="fiscal",
    )
    return dest


def test_copier_yaml_valido_com_perguntas_do_info():
    doc = yaml.safe_load((TEMPLATE / "copier.yaml").read_text(encoding="utf-8"))
    for pergunta in ("orgao", "licenca", "homepage", "cadencia", "dominio"):
        assert pergunta in doc
    assert doc["has_lake"]["default"] is True
    assert doc["cadencia"]["choices"] == [
        "daily",
        "weekly",
        "monthly",
        "quarterly",
        "yearly",
        "irregular",
    ]


def test_plugin_declara_fetcher_info(pacote: Path):
    src = (pacote / "src/zeta_norte_fetcher/plugin.py").read_text(encoding="utf-8")
    call = next(
        n
        for n in ast.walk(ast.parse(src))
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "FetcherInfo"
    )
    kw = {k.arg: ast.literal_eval(k.value) for k in call.keywords}
    assert kw["id"] == "zeta-norte"
    assert kw["nome"] == "Fonte Zeta Norte"
    assert kw["orgao"] == 'Órgão Zeta "ZN" \\ (ZETA)'
    assert kw["cadencia"] == "yearly"
    assert kw["dominio"] == "fiscal"
    assert kw["homepage"].startswith("https://")
    assert kw["licenca"]


def test_convert_vem_do_kit_e_nao_e_copiado(pacote: Path):
    """O `convert` do plugin é o `lazy_lake_convert` do core, não uma cópia local.

    O guarda do `convert` sem o extra `analysis` (ImportError acionável) mora no
    `FetcherKitTests`; o plugin só configura o pacote e o nome de instalação.
    """
    src = (pacote / "src/zeta_norte_fetcher/plugin.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    assert not [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef) and n.name == "convert"
    ]
    atribuicao = next(
        n
        for n in tree.body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id == "convert"
    )
    chamada = atribuicao.value
    assert isinstance(chamada, ast.Call)
    assert getattr(chamada.func, "id", "") == "lazy_lake_convert"
    assert ast.literal_eval(chamada.args[0]) == "zeta_norte_fetcher"
    kw = {k.arg: ast.literal_eval(k.value) for k in chamada.keywords}
    assert kw["install_name"] == "zeta-norte"
    assert "from quantilica.core.lazy_convert import lazy_lake_convert" in src
    assert "fetcher.command_convert(convert)" in src
    assert "fetcher.command_pipeline(convert)" in src


def test_cli_e_a_casca_do_kit_na_forma_canonica(pacote: Path):
    """FMD-17: `app(argv)` sem mutar `sys.argv`, e a casca é a do core."""
    cli = (pacote / "src/zeta_norte_fetcher/cli.py").read_text(encoding="utf-8")
    assert (
        "from quantilica.core.standalone import load_host_app, standalone_main" in cli
    )
    assert 'load_host_app(f"{__package__}.plugin")' in cli
    assert 'install_name="zeta-norte"' in cli
    assert "sys.argv" not in cli
    assert "_HOST_MODULES" not in cli
    assert "KeyboardInterrupt" not in cli


def test_plugin_declara_o_frescor_e_herda_a_saida_do_sdk(pacote: Path):
    """FPQ-10 e FMD-17: política de frescor explícita; sem `default_output` fixo."""
    src = (pacote / "src/zeta_norte_fetcher/plugin.py").read_text(encoding="utf-8")
    assert "freshness_policy=FreshnessPolicy.HEAD_OR_MANIFEST" in src
    assert "from quantilica.core.sync import FreshnessPolicy" in src
    assert "default_output" not in src.replace("# Sem default_output", "")
    assert "expected_empty_groups" in src  # a regra, em comentário
    teste = (pacote / "tests/test_plugin.py").read_text(encoding="utf-8")
    assert "fetcher.freshness_policy" in teste
    assert 'Path("/data/zeta-norte")' in teste


def test_testes_de_molde_vem_do_kit_e_nao_sao_copiados(pacote: Path):
    tests = pacote / "tests"
    for copia in (
        "test_registry_info.py",
        "test_cli_import_guard.py",
        "test_convert_import_guard.py",
        "test_docs.py",
    ):
        assert not (tests / copia).exists(), copia
    kit = (tests / "test_kit.py").read_text(encoding="utf-8")
    assert "from quantilica.core.testing import FetcherKitTests" in kit
    assert "class TestKit(FetcherKitTests):" in kit
    assert 'package = "zeta_norte_fetcher"' in kit
    assert 'source_id = "zeta-norte"' in kit
    assert "docs_strict = True" in kit
    assert "check_docs" not in kit


def test_kit_sem_lake_desliga_so_o_que_depende_do_lake(tmp_path: Path):
    render.render_template(
        tmp_path, source_id="zeta", source_name="Zeta", has_lake=False
    )
    kit = (tmp_path / "tests/test_kit.py").read_text(encoding="utf-8")
    assert "check_docs = False" in kit
    assert "test_convert_sem_extra_analysis_sai_com_codigo_1 = None" in kit
    assert "test_plugin_traduz_importerror_com_mensagem_acionavel = None" in kit
    for copia in ("test_registry_info", "test_cli_import_guard", "test_docs"):
        assert not (tmp_path / "tests" / f"{copia}.py").exists()
    plugin = (tmp_path / "src/zeta_fetcher/plugin.py").read_text(encoding="utf-8")
    assert "lazy_lake_convert" not in plugin


def test_dominio_vazio_nao_e_declarado(tmp_path: Path):
    render.render_template(tmp_path, source_id="zeta", source_name="Zeta", dominio="")
    src = (tmp_path / "src/zeta_fetcher/plugin.py").read_text(encoding="utf-8")
    assert "dominio=" not in src


def test_testes_do_kit_gerados_passam(pacote: Path):
    python = os.environ.get("TEMPLATE_TEST_PYTHON", sys.executable)
    res = subprocess.run(
        [
            python,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "tests/test_kit.py",
        ],
        cwd=pacote,
        env={**os.environ, "PYTHONPATH": str(pacote / "src")},
        capture_output=True,
        text=True,
    )
    if "No module named" in res.stdout + res.stderr and "quantilica" in (
        res.stdout + res.stderr
    ):
        pytest.skip("quantilica-cli/core ausentes neste interpretador")
    assert res.returncode == 0, res.stdout + res.stderr


# --- Contrato do `copier update` (infraestrutura do template) ---

SKIP_ESPERADO = [
    "src/**",
    "tests/**",
    "docs/**",
    "README.md",
    "CHANGELOG.md",
    "LICENSE",
    ".python-version",
    "pyproject.toml",
]


def _copier_doc() -> dict:
    return yaml.safe_load((TEMPLATE / "copier.yaml").read_text(encoding="utf-8"))


def test_skip_if_exists_cobre_o_que_e_do_fetcher():
    assert _copier_doc()["_skip_if_exists"] == SKIP_ESPERADO


def test_exclude_do_update_espelha_o_skip_if_exists():
    """No update, os mesmos caminhos do skip não são nem recriados (_exclude)."""
    doc = _copier_doc()
    condicional = [e for e in doc["_exclude"] if "_copier_operation" in e]
    assert len(condicional) == 1
    linhas = [
        linha.strip()
        for linha in condicional[0].splitlines()
        if linha.strip() and not linha.strip().startswith("{%")
    ]
    assert linhas == doc["_skip_if_exists"]


def test_exclude_sem_lake_cobre_o_conversor_e_a_documentacao():
    """Sem lake, os padrões excluem o conversor, o contrato e o dataset de exemplo."""
    doc = _copier_doc()
    condicional = [e for e in doc["_exclude"] if "has_lake" in e]
    assert len(condicional) == 1
    linhas = [
        linha.strip()
        for linha in condicional[0].splitlines()
        if linha.strip() and not linha.strip().startswith("{%")
    ]
    assert linhas == [
        "src/{{ package_slug }}/lake.py",
        "src/{{ package_slug }}/lake.py.jinja",
        "src/{{ package_slug }}/contratos/principal.columns.toml",
        "src/{{ package_slug }}/contratos/principal.columns.toml.jinja",
        "tests/test_lake.py",
        "tests/test_lake.py.jinja",
        "tests/test_lake_tipado.py",
        "tests/test_lake_tipado.py.jinja",
        "tests/fixtures/principal.csv",
        "docs/datasets/principal.md",
        "docs/datasets/principal.md.jinja",
        "docs/datasets/principal.schema.json",
        "docs/datasets/principal.schema.json.jinja",
    ]


def test_arquivo_de_respostas_sai_do_template(pacote: Path):
    modelo = TEMPLATE / "{{ _copier_conf.answers_file }}.jinja"
    texto = modelo.read_text(encoding="utf-8")
    # O modelo só serializa as respostas do copier, trocando o `_src_path` pela URL.
    assert "_copier_answers" in texto
    assert "|to_nice_yaml -}}" in texto
    respostas = yaml.safe_load((pacote / ".copier-answers.yml").read_text("utf-8"))
    assert respostas["_src_path"] == render.SRC_PATH
    assert respostas["_commit"]
    assert respostas["source_id"] == "zeta-norte"
    assert respostas["orgao"] == 'Órgão Zeta "ZN" \\ (ZETA)'
    assert respostas["has_lake"] is True


def test_src_path_canonico_igual_no_render_e_no_modelo_de_respostas():
    """O `copier copy` de um checkout local grava a mesma URL que o `render.py`."""
    assert render.SRC_PATH == "https://github.com/Quantilica/fetcher-template.git"
    modelo = (TEMPLATE / "{{ _copier_conf.answers_file }}.jinja").read_text("utf-8")
    assert f'_src_path="{render.SRC_PATH}"' in modelo


@pytest.mark.parametrize("has_lake", [True, False])
def test_pacote_gerado_nao_carrega_caminho_local_nem_maquina(
    tmp_path: Path, has_lake: bool
):
    """Nenhum arquivo do pacote leva o caminho do template, o usuário ou a máquina."""
    import getpass
    import socket

    render.render_template(
        tmp_path, source_id="zeta", source_name="Zeta", has_lake=has_lake
    )
    proibidos = {
        "/home/": "caminho de home",
        str(TEMPLATE): "caminho local do template",
        str(TEMPLATE.parent): "pasta do template",
        str(Path.home()): "home do usuário",
    }
    for nome in (getpass.getuser(), socket.gethostname().split(".")[0]):
        if len(nome) >= 4 and nome not in {"root", "localhost"}:
            proibidos[f"/{nome}/"] = "usuário ou máquina em caminho"
    achados = []
    for arquivo in sorted(p for p in tmp_path.rglob("*") if p.is_file()):
        bruto = arquivo.read_bytes()
        for trecho, motivo in proibidos.items():
            if trecho.encode() in bruto:
                achados.append((str(arquivo.relative_to(tmp_path)), motivo))
    assert not achados, achados


def test_hooks_do_repo_vao_executaveis(pacote: Path):
    for nome in ("pre-commit", "pre-push"):
        hook = pacote / ".githooks" / nome
        assert hook.is_file()
        assert os.access(hook, os.X_OK)


def test_licenca_com_titular_quantilica(pacote: Path):
    assert "Copyright (c) 2026 Quantilica\n" in (pacote / "LICENSE").read_text("utf-8")


def test_changelog_gerado_tem_data(pacote: Path):
    linha = next(
        ln
        for ln in (pacote / "CHANGELOG.md").read_text("utf-8").splitlines()
        if ln.startswith("## [0.1.0]")
    )
    assert linha.removeprefix("## [0.1.0] - ").count("-") == 2


def test_pyproject_gerado_no_formato_dos_repos(pacote: Path):
    import tomllib

    doc = tomllib.loads((pacote / "pyproject.toml").read_text(encoding="utf-8"))
    assert doc["tool"]["uv"]["required-version"] == ">=0.9"
    # O índice próprio vem antes do PyPI: um homônimo no PyPI nunca é o escolhido.
    assert [i["name"] for i in doc["tool"]["uv"]["index"]] == ["quantilica", "pypi"]
    assert "sources" not in doc["tool"]["uv"]
    assert not any("3.14" in c for c in doc["project"]["classifiers"])


def test_pyproject_gerado_declara_o_pyyaml_no_dev_e_os_pisos_do_kit_e_do_lake_tipado(
    pacote: Path,
):
    import tomllib

    doc = tomllib.loads((pacote / "pyproject.toml").read_text(encoding="utf-8"))
    # O teste de docs do kit e o `quantilica docs` precisam do PyYAML (extra `docs`).
    assert "quantilica-core[docs]>=0.40.0" in doc["dependency-groups"]["dev"]
    # O lake.py gerado usa quantilica.analytics.lake_comum (0.25.0) e o contrato de
    # colunas tipado (DataContract.from_toml, DatasetSpec com contract=). A 0.25.1 é o
    # piso porque a 0.25.0 não exportava DatasetSpec/SpecLakeConverter para o pyright.
    # O polars acompanha o piso do analytics (>=1.37.0): piso menor seria falso.
    analysis = doc["project"]["optional-dependencies"]["analysis"]
    assert "quantilica-analytics>=0.25.1" in analysis
    assert "polars>=1.37.0" in analysis


def test_descricao_com_aspas_gera_pyproject_valido(tmp_path: Path):
    import tomllib

    descricao = 'Coletor de "dados" abertos \\ da Fonte'
    render.render_template(
        tmp_path, source_id="zeta", source_name="Zeta", description=descricao
    )
    doc = tomllib.loads((tmp_path / "pyproject.toml").read_text(encoding="utf-8"))
    assert doc["project"]["description"] == descricao


def test_changelog_do_template_nao_vai_para_o_pacote(pacote: Path):
    assert (TEMPLATE / "CHANGELOG-template.md").is_file()
    assert "CHANGELOG-template.md" in _copier_doc()["_exclude"]
    assert not (pacote / "CHANGELOG-template.md").exists()
    # O CHANGELOG.md do pacote continua vindo do CHANGELOG.md.jinja.
    assert "## [0.1.0]" in (pacote / "CHANGELOG.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("has_lake", [True, False])
def test_arquivos_gerados_terminam_com_quebra_de_linha(tmp_path: Path, has_lake: bool):
    """Sem a quebra final, o `ruff format --check` reprova o pacote recém-gerado."""
    render.render_template(
        tmp_path, source_id="zeta", source_name="Zeta", has_lake=has_lake
    )
    for arquivo in tmp_path.rglob("*.py"):
        texto = arquivo.read_text(encoding="utf-8")
        assert texto == "" or texto.endswith("\n"), arquivo.relative_to(tmp_path)
        assert not texto.endswith("\n\n"), arquivo.relative_to(tmp_path)


def _ruff() -> list[str]:
    for comando in ([sys.executable, "-m", "ruff"], [shutil.which("ruff") or "ruff"]):
        try:
            res = subprocess.run(
                [*comando, "--version"], capture_output=True, text=True
            )
        except OSError:
            continue
        if res.returncode == 0:
            return comando
    pytest.skip("ruff ausente neste interpretador")


def _pyright() -> list[str]:
    for comando in (
        [sys.executable, "-m", "pyright"],
        [shutil.which("pyright") or "pyright"],
    ):
        try:
            res = subprocess.run(
                [*comando, "--version"], capture_output=True, text=True
            )
        except OSError:
            continue
        if res.returncode == 0:
            return comando
    pytest.skip("pyright ausente neste interpretador")


# Entradas que estouravam as 88 colunas ou saíam fora do formato do ruff: nome longo,
# id de 16 caracteres, textos de 70 a 75 colunas e aspas duplas no órgão.
ENTRADAS_DE_ESTILO = [
    {},
    {
        "source_id": "transparencia-sp",
        "source_name": (
            "Secretaria de Estado da Fazenda e Planejamento do Governo do Estado "
            "de São Paulo, Coordenadoria de Dados Abertos"
        ),
        "orgao": (
            'Secretaria da Fazenda e Planejamento do Estado de "São Paulo" (SEFAZ)'
        ),
        "licenca": (
            "Licença de Dados Abertos do Estado, versão 2.0, Decreto 61.559/2015"
        ),
        "homepage": "https://dados.exemplo.gov.br/secretaria-da-fazenda/index.html",
    },
    {"orgao": 'Órgão Zeta "ZN" \\ (ZETA)', "licenca": "L" * 15 + " texto " * 9},
]


@pytest.mark.parametrize("has_lake", [True, False])
@pytest.mark.parametrize("entrada", ENTRADAS_DE_ESTILO)
def test_pacote_gerado_passa_no_ruff(tmp_path: Path, entrada: dict, has_lake: bool):
    """`ruff check` e `ruff format --check` do pacote recém-gerado, sem ajuste."""
    ruff = _ruff()
    dados = {"source_id": "zeta", "source_name": "Fonte Zeta", **entrada}
    render.render_template(tmp_path, has_lake=has_lake, **dados)
    for args in (["check"], ["format", "--check"]):
        res = subprocess.run(
            [*ruff, *args, "--no-cache", "."],
            cwd=tmp_path,
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0, res.stdout + res.stderr


def test_test_yml_gerado_chama_o_workflow_compartilhado(pacote: Path):
    texto = (pacote / ".github/workflows/test.yml").read_text(encoding="utf-8")
    wf = yaml.safe_load(texto)
    on = wf[True]  # PyYAML lê a chave `on` como booleano
    assert on["push"]["tags"] == ["v*"]
    assert on["push"]["branches"] == ["main"]
    assert set(on) == {"push", "pull_request", "schedule", "workflow_dispatch"}
    # Os testes do fetcher leem docs/README.md e docs/datasets/*.md: o filtro não pode
    # ignorar docs/.
    for evento in ("push", "pull_request"):
        ignorados = on[evento]["paths-ignore"]
        assert "docs/**" not in ignorados
        assert not any(i.startswith("docs") for i in ignorados)
    assert wf["permissions"] == {"contents": "read"}
    assert "refs/tags/" in wf["concurrency"]["cancel-in-progress"]
    job = wf["jobs"]["test"]
    # Chamador curto: sem passos próprios nem job de zizmor (vivem no reutilizável).
    assert set(wf["jobs"]) == {"test"}
    assert "steps" not in job
    uses = job["uses"].split(" ")[0]
    assert re.fullmatch(
        r"Quantilica/\.github/\.github/workflows/python-tests\.yml@[0-9a-f]{40}", uses
    ), uses
    # Matriz completa na tag, no agendamento e no dispatch; push/PR herdam a reduzida
    # padrão do workflow compartilhado (3.12 e 3.14), sem declarar a linha.
    assert json.loads(job["with"]["python-versions"]) == ["3.12", "3.13", "3.14"]
    assert "python-versions-quick" not in job["with"]
    assert job["with"]["extras"] == "analysis"
    # O job do piso entra informativo, como exceção temporária anotada.
    assert job["with"]["piso"] == "informative"


def test_publish_yml_atesta_a_procedencia_com_permissoes_minimas(pacote: Path):
    texto = (pacote / ".github/workflows/publish.yml").read_text(encoding="utf-8")
    wf = yaml.safe_load(texto)
    assert wf[True]["push"]["tags"] == ["v*"]
    assert wf["permissions"] == {"contents": "read"}
    build, release = wf["jobs"]["build"], wf["jobs"]["release"]
    # Quem compila e atesta não escreve no repositório; quem escreve não compila.
    assert build["permissions"] == {
        "contents": "read",
        "id-token": "write",
        "attestations": "write",
    }
    assert release["permissions"] == {"contents": "write"}
    assert release["needs"] == "build"
    atesta = [
        s for s in build["steps"] if "attest-build-provenance" in s.get("uses", "")
    ]
    assert len(atesta) == 1
    assert re.fullmatch(
        r"actions/attest-build-provenance@[0-9a-f]{40}", atesta[0]["uses"]
    )
    assert "dist/*.whl" in atesta[0]["with"]["subject-path"]
    # Toda action vem fixada por SHA de commit, com a versão no comentário.
    for linha in texto.splitlines():
        if "uses:" in linha:
            assert re.search(r"@[0-9a-f]{40} # v", linha), linha
    # O METADATA (PEP 658) vai na release ao lado do wheel.
    assert "dist/*.whl.metadata" in release["steps"][1]["with"]["files"]


def test_publish_extrai_o_metadata_do_wheel(pacote: Path, tmp_path: Path):
    """O passo embutido no workflow grava `<wheel>.metadata` com o METADATA."""
    import zipfile

    wf = yaml.safe_load((pacote / ".github/workflows/publish.yml").read_text("utf-8"))
    passo = next(
        s for s in wf["jobs"]["build"]["steps"] if "PEP 658" in s.get("name", "")
    )
    assert passo["shell"] == "python"
    (tmp_path / "dist").mkdir()
    wheel = tmp_path / "dist" / "x-1.0-py3-none-any.whl"
    meta = b"Metadata-Version: 2.1\nName: x\nVersion: 1.0\n"
    with zipfile.ZipFile(wheel, "w") as z:
        z.writestr("x/__init__.py", "")
        z.writestr("x-1.0.dist-info/METADATA", meta)
    subprocess.run(
        [sys.executable, "-c", passo["run"]],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    assert (tmp_path / "dist" / (wheel.name + ".metadata")).read_bytes() == meta
    # Sem wheel, o passo falha alto (não publica release sem o metadata).
    wheel.unlink()
    r = subprocess.run([sys.executable, "-c", passo["run"]], cwd=tmp_path)
    assert r.returncode != 0


# --- Convenção do identificador de dataset ---


def _pytest_gerado(pacote: Path, *arquivos: str):
    python = os.environ.get("TEMPLATE_TEST_PYTHON", sys.executable)
    res = subprocess.run(
        [python, "-m", "pytest", "-q", "-p", "no:cacheprovider", *arquivos],
        cwd=pacote,
        env={**os.environ, "PYTHONPATH": str(pacote / "src")},
        capture_output=True,
        text=True,
    )
    saida = res.stdout + res.stderr
    if "No module named" in saida and "quantilica" in saida:
        pytest.skip("quantilica-core/analytics ausentes neste interpretador")
    return res


def test_pacote_gerado_tem_docs_dos_dados(pacote: Path):
    assert (pacote / "docs" / "README.md").is_file()
    assert (pacote / "docs" / "datasets").is_dir()
    # A conferência das páginas é do kit (assert_fetcher_docs), em modo estrito.
    kit = (pacote / "tests" / "test_kit.py").read_text(encoding="utf-8")
    assert "docs_strict = True" in kit
    assert not (pacote / "tests" / "test_docs.py").exists()
    readme = (pacote / "docs" / "README.md").read_text(encoding="utf-8")
    assert "Fonte Zeta Norte" in readme


def test_pacote_gerado_sem_base_id_e_com_id_calculado(pacote: Path):
    for rel in ("storage.py", "_catalog_base.py"):
        texto = (pacote / "src/zeta_norte_fetcher" / rel).read_text(encoding="utf-8")
        assert "base_id" not in texto
    base = (pacote / "src/zeta_norte_fetcher/_catalog_base.py").read_text("utf-8")
    assert "entry_id" in base
    storage = (pacote / "src/zeta_norte_fetcher/storage.py").read_text("utf-8")
    # O caminho é o do core (ConventionalDataRepository): o repositório do pacote não
    # reimplementa path_for_entry nem formata o token (trimestre T3, sem zero).
    assert "ConventionalDataRepository" in storage
    assert "def path_for_entry" not in storage
    assert ":02d}" not in storage


def test_pyproject_gerado_pede_core_com_identifiers(pacote: Path):
    import tomllib

    doc = tomllib.loads((pacote / "pyproject.toml").read_text(encoding="utf-8"))
    assert "quantilica-core>=0.40.0" in doc["project"]["dependencies"]
    assert "quantilica.renomeacoes" not in doc["project"].get("entry-points", {})


def test_testes_gerados_de_docs_e_catalogo_passam(pacote: Path):
    res = _pytest_gerado(pacote, "tests/test_kit.py", "tests/test_catalog.py")
    assert res.returncode == 0, res.stdout + res.stderr
    # test_docs roda em modo estrito e test_catalog cobre T3 (sem zero) de fato
    assert "passed" in res.stdout
    assert "skipped" not in res.stdout


def test_pacote_gerado_cobre_trimestre_t3_e_docs_estritos(pacote: Path):
    catalogo = (pacote / "tests" / "test_catalog.py").read_text(encoding="utf-8")
    assert "exemplo_2026-T3.csv" in catalogo
    assert '"T03" not in' in catalogo
    kit = (pacote / "tests" / "test_kit.py").read_text(encoding="utf-8")
    assert "docs_strict = True" in kit


def test_helpers_do_catalogo_geram_ids_e_arquivos_da_norma(
    pacote: Path, tmp_path: Path
):
    codigo = (
        "import sys; sys.path.insert(0, 'src')\n"
        "from pathlib import Path\n"
        "from zeta_norte_fetcher._catalog_base import (annual_datasets, make_entry,"
        " static_dataset)\n"
        "from zeta_norte_fetcher.storage import DataRepository\n"
        "from quantilica.core.lake import file_key\n"
        f"repo = DataRepository(Path({str(tmp_path)!r}))\n"
        "ents = annual_datasets('vendas', name_template='V {year}',"
        " url_template='https://x/{year}.csv', start_year=2024, end_year=2025)\n"
        "ents.append(static_dataset('cadastro', name='C', url='https://x/c.csv'))\n"
        "ents.append(static_dataset('cadastro', name='C2', url='https://x/c2.csv',"
        " slug='extra'))\n"
        "ents.append(make_entry('sida', name='S', url='u', year=2026, quarter=3))\n"
        "for e in ents:\n"
        "    nome = repo.path_for_entry(e.to_dict()).name\n"
        "    assert file_key(nome) == e.id, (nome, e.id)\n"
        "    print(e.id)\n"
    )
    res = subprocess.run(
        [os.environ.get("TEMPLATE_TEST_PYTHON", sys.executable), "-c", codigo],
        cwd=pacote,
        capture_output=True,
        text=True,
    )
    if "No module named" in res.stderr and "quantilica" in res.stderr:
        pytest.skip("quantilica-core ausente neste interpretador")
    assert res.returncode == 0, res.stdout + res.stderr
    assert res.stdout.split() == [
        "vendas_2024",
        "vendas_2025",
        "cadastro",
        "cadastro_extra",
        "sida_2026-T3",
    ]


def test_pacote_gerado_traz_o_lake_tipado(pacote: Path):
    """FPQ-10: contrato de colunas, conversor por DatasetSpec e dataset de exemplo."""
    import tomllib

    raiz = pacote / "src/zeta_norte_fetcher"
    lake = (raiz / "lake.py").read_text(encoding="utf-8")
    # O contrato empacotado e o conversor vêm das bibliotecas, sem cópia local.
    assert "from quantilica.analytics.lake_comum import load_packaged_contract" in lake
    assert "load_packaged_contract(CONTRACTS_PACKAGE, dataset_id)" in lake
    assert 'CONTRACTS_PACKAGE = "zeta_norte_fetcher"' in lake
    assert "contract=partial(contrato," in lake
    assert "SpecLakeConverter(SOURCE_ID, SPECS, version=__version__)" in lake
    for copia in ("importlib import resources", "_one_line", "@cache", "from_toml"):
        assert copia not in lake, copia

    contrato = tomllib.loads(
        (raiz / "contratos/principal.columns.toml").read_text(encoding="utf-8")
    )
    assert contrato["dataset"] == {
        "id": "principal",
        "contract_version": 2,
        "colunas_extras": "erro",
    }
    assert contrato["coluna"]
    for coluna in contrato["coluna"]:
        assert coluna["nome_na_fonte"] and coluna["tipo"] and coluna["descricao"]
    assert (
        "zeta-norte/principal"
        in (raiz / "contratos/principal.columns.toml").read_text()
    )

    # O catálogo usa os helpers (entrada do exemplo); os testes cobrem o lake tipado.
    catalogo = (raiz / "catalog.py").read_text(encoding="utf-8")
    assert "annual_datasets(" in catalogo
    assert '"principal"' in catalogo
    tipado = (pacote / "tests/test_lake_tipado.py").read_text(encoding="utf-8")
    for funcao in (
        "test_contrato_empacotado_e_achado_por_importlib_resources",
        "test_dataset_sai_com_os_nomes_e_tipos_do_contrato",
        "test_rodape_registra_esquema_contrato_e_conversor",
        "test_coluna_extra_da_fonte_falha_com_o_nome",
        "test_esquema_de_referencia_da_documentacao_e_o_que_a_conversao_grava",
    ):
        assert f"def {funcao}" in tipado
    assert (pacote / "tests/fixtures/principal.csv").is_file()
    assert (pacote / "docs/datasets/principal.schema.json").is_file()
    readme = (pacote / "docs/README.md").read_text(encoding="utf-8")
    assert "[principal](datasets/principal.md)" in readme


def test_pagina_de_exemplo_tem_cabecalho_yaml_valido_e_ficha_em_dia(pacote: Path):
    """O cabeçalho aceita aspas e barra no órgão; a ficha é a que o core geraria."""
    docs = pytest.importorskip("quantilica.core.docs")
    pagina = pacote / "docs/datasets/principal.md"
    cabecalho, _ = docs.parse_dataset_page(pagina)
    assert cabecalho.id == "principal"
    assert cabecalho.fonte == "zeta-norte"
    assert cabecalho.orgao == 'Órgão Zeta "ZN" \\ (ZETA)'
    assert cabecalho.lake_estado == "convertido"
    assert cabecalho.lake_particoes == ["ano"]
    assert docs.update_ficha(pagina) is False  # nada a regerar
    esquema = json.loads(pagina.with_suffix(".schema.json").read_text("utf-8"))
    assert esquema["fonte"] == "zeta-norte"
    assert cabecalho.lake_colunas == len(esquema["colunas"])


def test_suite_do_pacote_com_lake_passa_no_pyright_e_no_pytest(pacote: Path):
    """O mesmo que o CI faz: a suíte inteira (com o extra `analysis`) e o pyright."""
    pyright = _pyright()
    try:
        tem_analytics = (
            importlib.util.find_spec("quantilica.analytics.lake") is not None
        )
    except ModuleNotFoundError:
        tem_analytics = False
    if not tem_analytics:
        pytest.skip("quantilica-analytics ausente neste interpretador")
    res = subprocess.run(
        [*pyright, "--pythonpath", sys.executable],
        cwd=pacote,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stdout + res.stderr

    res = _pytest_gerado(pacote)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "passed" in res.stdout
    assert "skipped" not in res.stdout
    assert "failed" not in res.stdout


def test_pacote_sem_lake_nao_gera_conversor_e_passa_nas_ferramentas(tmp_path: Path):
    """Sem lake não saem o conversor, o teste dele nem o test_docs."""
    render.render_template(
        tmp_path, source_id="zeta", source_name="Fonte Zeta", has_lake=False
    )
    for rel in (
        "src/zeta_fetcher/lake.py",
        "src/zeta_fetcher/contratos/principal.columns.toml",
        "tests/test_lake.py",
        "tests/test_lake_tipado.py",
        "tests/fixtures/principal.csv",
        "docs/datasets/principal.md",
        "docs/datasets/principal.schema.json",
    ):
        assert not (tmp_path / rel).exists(), rel
    assert "principal" not in (tmp_path / "docs/README.md").read_text("utf-8")
    plugin = (tmp_path / "src/zeta_fetcher/plugin.py").read_text(encoding="utf-8")
    assert "lake" not in plugin
    import tomllib

    doc = tomllib.loads((tmp_path / "pyproject.toml").read_text(encoding="utf-8"))
    assert "quantilica.lake" not in doc["project"].get("entry-points", {})
    # Nada do pacote importa o módulo lake (o core continua sendo importado).
    for arquivo in tmp_path.rglob("*.py"):
        texto = arquivo.read_text(encoding="utf-8")
        assert "zeta_fetcher.lake" not in texto, arquivo.relative_to(tmp_path)

    ruff = _ruff()
    for args in (["check"], ["format", "--check"]):
        res = subprocess.run(
            [*ruff, *args, "--no-cache", "."],
            cwd=tmp_path,
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0, res.stdout + res.stderr

    pyright = _pyright()
    try:
        tem_quantilica = importlib.util.find_spec("quantilica.cli.sdk") is not None
    except ModuleNotFoundError:
        tem_quantilica = False
    if not tem_quantilica:
        pytest.skip("quantilica ausente neste interpretador (pyright sem os imports)")
    res = subprocess.run(
        [*pyright, "--pythonpath", sys.executable],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stdout + res.stderr

    res = _pytest_gerado(tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "passed" in res.stdout
