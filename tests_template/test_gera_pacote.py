"""Smoke do template: gera um pacote pelo ``render.py`` (sem copier nem rede).

Confere que o ``plugin.py`` declara o ``FetcherInfo`` com escape correto, que o
``tests/test_registry_info.py`` gerado passa e que o ``copier.yaml`` é YAML válido.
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


def test_convert_sem_extra_analysis_levanta_importerror(pacote: Path):
    """O `convert` do SDK só trata ImportError: outro tipo escapa com traceback."""
    src = (pacote / "src/zeta_norte_fetcher/plugin.py").read_text(encoding="utf-8")
    convert = next(
        n
        for n in ast.walk(ast.parse(src))
        if isinstance(n, ast.FunctionDef) and n.name == "convert"
    )
    levantados = [
        n.exc.func.id
        for n in ast.walk(convert)
        if isinstance(n, ast.Raise)
        and isinstance(n.exc, ast.Call)
        and isinstance(n.exc.func, ast.Name)
    ]
    assert levantados == ["ImportError"]
    guarda = pacote / "tests/test_convert_import_guard.py"
    assert "def test_convert_sem_extra_analysis_sai_com_codigo_1" in guarda.read_text()


def test_guarda_do_convert_nao_e_gerada_sem_lake(tmp_path: Path):
    render.render_template(
        tmp_path, source_id="zeta", source_name="Zeta", has_lake=False
    )
    guarda = tmp_path / "tests/test_convert_import_guard.py"
    assert "def test_" not in guarda.read_text()


def test_dominio_vazio_nao_e_declarado(tmp_path: Path):
    render.render_template(tmp_path, source_id="zeta", source_name="Zeta", dominio="")
    src = (tmp_path / "src/zeta_fetcher/plugin.py").read_text(encoding="utf-8")
    assert "dominio=" not in src


def test_teste_de_identidade_gerado_passa(pacote: Path):
    python = os.environ.get("TEMPLATE_TEST_PYTHON", sys.executable)
    res = subprocess.run(
        [
            python,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "tests/test_registry_info.py",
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
    """Sem lake, os padrões excluem o conversor no nome renderizado e no .jinja."""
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
        "tests/test_lake.py",
        "tests/test_lake.py.jinja",
        "tests/test_docs.py",
        "tests/test_docs.py.jinja",
    ]


def test_arquivo_de_respostas_sai_do_template(pacote: Path):
    modelo = TEMPLATE / "{{ _copier_conf.answers_file }}.jinja"
    assert modelo.read_text(encoding="utf-8").strip() == (
        "{{ _copier_answers|to_nice_yaml -}}"
    )
    respostas = yaml.safe_load((pacote / ".copier-answers.yml").read_text("utf-8"))
    assert respostas["_src_path"] == str(TEMPLATE)
    assert respostas["_commit"]
    assert respostas["source_id"] == "zeta-norte"
    assert respostas["orgao"] == 'Órgão Zeta "ZN" \\ (ZETA)'
    assert respostas["has_lake"] is True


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


def test_pyproject_gerado_declara_o_pyyaml_no_dev_e_o_piso_do_datasetspec(
    pacote: Path,
):
    import tomllib

    doc = tomllib.loads((pacote / "pyproject.toml").read_text(encoding="utf-8"))
    # O test_docs.py e o `quantilica docs` precisam do PyYAML (extra `docs` do core).
    assert "quantilica-core[docs]>=0.33.0" in doc["dependency-groups"]["dev"]
    # O lake.py gerado importa DatasetSpec e SpecLakeConverter, que existem a partir
    # do quantilica-analytics 0.9.0.
    analysis = doc["project"]["optional-dependencies"]["analysis"]
    assert "quantilica-analytics>=0.9.0" in analysis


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
    teste = (pacote / "tests" / "test_docs.py").read_text(encoding="utf-8")
    assert "assert_fetcher_docs" in teste
    assert "strict=True" in teste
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
    assert "quantilica-core>=0.33.0" in doc["project"]["dependencies"]
    assert "quantilica.renomeacoes" not in doc["project"].get("entry-points", {})


def test_testes_gerados_de_docs_e_catalogo_passam(pacote: Path):
    res = _pytest_gerado(pacote, "tests/test_docs.py", "tests/test_catalog.py")
    assert res.returncode == 0, res.stdout + res.stderr
    # test_docs roda em modo estrito e test_catalog cobre T3 (sem zero) de fato
    assert "passed" in res.stdout
    assert "skipped" not in res.stdout


def test_pacote_gerado_cobre_trimestre_t3_e_docs_estritos(pacote: Path):
    catalogo = (pacote / "tests" / "test_catalog.py").read_text(encoding="utf-8")
    assert "exemplo_2026-T3.csv" in catalogo
    assert '"T03" not in' in catalogo
    docs = (pacote / "tests" / "test_docs.py").read_text(encoding="utf-8")
    assert "strict=True" in docs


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


def test_pacote_sem_lake_nao_gera_conversor_e_passa_nas_ferramentas(tmp_path: Path):
    """Sem lake não saem o conversor, o teste dele nem o test_docs."""
    render.render_template(
        tmp_path, source_id="zeta", source_name="Fonte Zeta", has_lake=False
    )
    for rel in (
        "src/zeta_fetcher/lake.py",
        "tests/test_lake.py",
        "tests/test_docs.py",
    ):
        assert not (tmp_path / rel).exists(), rel
    # O guard do convert continua vazio: sem lake não há `convert` para testar.
    assert (tmp_path / "tests/test_convert_import_guard.py").read_text() == ""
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
