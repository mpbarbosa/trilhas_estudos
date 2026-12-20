"""Modo público do app: o que renderiza o site publicado (ADR-0023).

Cada guarda da ADR tem aqui um teste com o nome dela: nenhuma rota que aceite `POST`,
nenhuma leitura de percurso, todo caminho interno sob o caminho-base, e nenhum link
para rota que o site não tem. Os testes percorrem o site a partir da raiz, como um
visitante, em vez de listar páginas à mão: página que ninguém liga, ou link para rota
que não existe, é exatamente o que uma lista à mão não vê.
"""

from __future__ import annotations

import json
from collections import deque
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import pytest
from starlette.routing import Route
from starlette.testclient import TestClient

import fabrica
from trilhas.catalogo.carregar import carregar
from trilhas.catalogo.compilar import compilar
from trilhas.percurso import Repositorio, concluir_etapa
from trilhas.web.app import criar_app, validar_raiz

HOJE = date(2026, 10, 12)
RAIZ = "/trilhas_estudos"

# Um percurso no disco, ao lado do lock, como no repositório. O modo público tem de
# ignorá-lo: estar no disco não é estar publicado.
PERCURSO = """
versao_schema: 1
estudante:
  id: est:teste
  nome: Estudante de Teste
perfil:
  competencias_dominadas: []
matriculas:
  - trilha: trilha:dados/fundamentos
    rev: 1
    iniciada_em: 2026-10-01
    estado: em_andamento
progresso:
  - etapa: etapa:dados/sql-select
    rev: 1
    estado: em_andamento
    iniciada_em: 2026-10-05
"""


class _Atributos(HTMLParser):
    """Recolhe `href`, `src` e `action`, e os formulários com o método de cada um."""

    def __init__(self) -> None:
        super().__init__()
        self.caminhos: list[str] = []
        self.metodos: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for nome, valor in attrs:
            if nome in ("href", "src", "action") and valor is not None:
                self.caminhos.append(valor)
        if tag == "form":
            self.metodos.append((dict(attrs).get("method") or "get").lower())


def _atributos(html: str) -> _Atributos:
    leitor = _Atributos()
    leitor.feed(html)
    return leitor


@pytest.fixture
def lock(tmp_path: Path, fixture_catalogo: Path) -> Path:
    catalogo, problemas = carregar(fixture_catalogo)
    assert not problemas
    destino = tmp_path / "catalogo.lock.json"
    destino.write_text(json.dumps(compilar(catalogo), ensure_ascii=False), encoding="utf-8")
    pasta = tmp_path / "percurso"
    pasta.mkdir()
    (pasta / "est-teste.yaml").write_text(PERCURSO, encoding="utf-8")
    # Um fato no log, não só o YAML: o estado da etapa vem da projeção do log
    # (ADR-0008), e sem fato nenhum o vazamento do percurso não teria o que mostrar.
    with Repositorio.em_diretorio(pasta) as repo:
        repo.anexar("est:teste", concluir_etapa(fabrica.etapa("etapa:dados/sql-select")))
    return destino


@pytest.fixture
def publico(lock: Path) -> TestClient:
    return TestClient(criar_app(lock=lock, hoje=lambda: HOJE, publico=True, raiz=RAIZ))


@pytest.fixture
def site(publico: TestClient) -> dict[str, str]:
    """O site inteiro, percorrido a partir da raiz: caminho do app → HTML.

    Segue só o que a página liga. Âncora, link externo e estático não são páginas; a
    exportação da obra é Markdown e se confere à parte.
    """
    paginas: dict[str, str] = {}
    fila = deque(["/"])
    while fila:
        caminho = fila.popleft()
        if caminho in paginas:
            continue
        resposta = publico.get(caminho)
        assert resposta.status_code == 200, f"{caminho} → {resposta.status_code}"
        paginas[caminho] = resposta.text
        for valor in _atributos(resposta.text).caminhos:
            if not valor.startswith(RAIZ + "/"):
                continue
            alvo = valor.removeprefix(RAIZ).split("#")[0]
            if alvo.startswith("/estatico/") or alvo.endswith("/exportar.md"):
                continue
            fila.append(alvo)
    return paginas


def test_modo_publico_nao_registra_rota_que_aceite_post(publico: TestClient) -> None:
    """A escrita não é escondida: ela não existe no app que gera o site."""
    rotas = [r for r in publico.app.routes if isinstance(r, Route)]  # type: ignore[attr-defined]
    assert rotas
    for rota in rotas:
        assert "POST" not in (rota.methods or set()), rota.path
    caminhos = {r.path for r in rotas}
    assert "/desligar" not in caminhos
    assert "/catalogo/diagnostico" not in caminhos


def test_post_no_modo_publico_nao_grava_no_percurso(publico: TestClient, lock: Path) -> None:
    """Mesmo com percurso no disco e `Origin` de navegador, o POST não chega a handler."""
    antes = sorted(p.name for p in (lock.parent / "percurso").iterdir())
    resposta = publico.post(
        "/etapa/etapa:dados/sql-select",
        data={"acao": "concluir"},
        headers={"origin": "http://testserver"},
    )
    assert resposta.status_code == 405
    assert publico.post("/desligar").status_code == 404
    assert sorted(p.name for p in (lock.parent / "percurso").iterdir()) == antes


def test_modo_publico_nao_le_percurso(lock: Path, publico: TestClient) -> None:
    """O percurso no disco existe e o app local o mostra; o modo público, não."""
    local = TestClient(criar_app(lock=lock, hoje=lambda: HOJE))
    etapa = "/etapa/etapa:dados/sql-select"
    trilha = "/trilha/trilha:dados/fundamentos"
    competencia = "/competencia/comp:dados/sql-consultas"
    # O app local lê o percurso: a etapa aparece concluída, a trilha conta a conclusão,
    # e a etapa oferece as ações de registro, que exigem estudante.
    assert "estado-concluida" in local.get(etapa).text
    assert "concluída(s)" in local.get(trilha).text
    assert "post" in _atributos(local.get(etapa).text).metodos
    assert "Evidências no percurso" in local.get(competencia).text

    for consulta in ("", "?estudante=est-teste"):
        html = publico.get(etapa + consulta).text
        assert "estado-concluida" not in html
        assert "post" not in _atributos(html).metodos
        assert "Registrar progresso" not in html
        assert "Nenhum percurso" not in html
        assert "concluída(s)" not in publico.get(trilha + consulta).text
    assert "Evidências no percurso" not in publico.get(competencia).text


def test_raiz_prefixa_todo_caminho_interno(site: dict[str, str]) -> None:
    """Todo `href`, `src` e `action` que começa por `/` começa pelo caminho-base.

    Um só que escape é link quebrado no site publicado e link certo no app local — o
    defeito que só aparece depois do deploy.
    """
    assert len(site) > 5
    for caminho, html in site.items():
        for valor in _atributos(html).caminhos:
            if valor.startswith("/"):
                assert valor.startswith(RAIZ + "/"), f"{caminho}: {valor}"


def test_nenhuma_pagina_publica_tem_escrita_nem_percurso(site: dict[str, str]) -> None:
    for caminho, html in site.items():
        atributos = _atributos(html)
        assert "post" not in atributos.metodos, caminho
        assert "/desligar" not in html, caminho
        assert "estudante=" not in html, caminho


def test_raiz_do_site_e_o_acervo(site: dict[str, str]) -> None:
    """`/` é o *Agora* no app local, e pede percurso; no site, é o acervo."""
    assert "<h1>Acervo</h1>" in site["/"]
    assert site["/"] == site["/acervo"]


def test_rodape_diz_versao_e_dia_da_geracao(site: dict[str, str], lock: Path) -> None:
    versao = json.loads(lock.read_text(encoding="utf-8"))["catalogo_versao"]
    for html in site.values():
        assert f"catálogo v{versao}" in html
        assert "página gerada em 2026-10-12" in html


def test_catalogo_publico_ignora_filtro(publico: TestClient) -> None:
    """Página estática não lê `?q=`: a mesma URL não pode dizer duas coisas."""
    inteiro = publico.get("/catalogo").text
    assert publico.get("/catalogo", params={"tipo": "comp"}).text == inteiro
    assert 'class="filtro"' not in inteiro


def test_exportacao_da_obra_continua_no_site(tmp_path: Path) -> None:
    """O catálogo-fixture não tem obra; este monta uma, para o teste não passar vazio."""
    catalogo = fabrica.catalogo(
        fabrica.trilha("trilha:x/t", etapas=["etapa:x/um"]),
        fabrica.etapa("etapa:x/um"),
        fabrica.recurso("rec:x/livro-parte-1", "etapa:x/um", custo=90, obra="livro-de-teste"),
    )
    lock = tmp_path / "catalogo.lock.json"
    lock.write_text(json.dumps(compilar(catalogo), ensure_ascii=False), encoding="utf-8")
    publico = TestClient(criar_app(lock=lock, hoje=lambda: HOJE, publico=True, raiz=RAIZ))

    exportacoes = {
        valor.removeprefix(RAIZ)
        for valor in _atributos(publico.get("/obra/livro-de-teste").text).caminhos
        if valor.endswith("/exportar.md")
    }
    assert exportacoes == {"/obra/livro-de-teste/exportar.md"}
    for caminho in exportacoes:
        resposta = publico.get(caminho)
        assert resposta.status_code == 200
        assert resposta.headers["content-type"].startswith("text/markdown")


def test_app_local_sem_raiz_continua_com_caminho_da_raiz(lock: Path) -> None:
    local = TestClient(criar_app(lock=lock, hoje=lambda: HOJE))
    html = local.get("/trilha/trilha:dados/fundamentos").text
    assert 'href="/estatico/estilo.css"' in html
    assert 'href="/etapa/etapa:dados/' in html


@pytest.mark.parametrize("raiz", ["trilhas", "/trilhas/", "//trilhas", "/a//b"])
def test_caminho_base_mal_formado_e_recusado(raiz: str) -> None:
    with pytest.raises(ValueError, match="caminho-base"):
        validar_raiz(raiz)


@pytest.mark.parametrize("raiz", ["", "/trilhas_estudos", "/a/b"])
def test_caminho_base_bem_formado_passa(raiz: str) -> None:
    assert validar_raiz(raiz) == raiz
