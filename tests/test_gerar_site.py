"""Geração do site publicado em disco (ADR-0023).

Os testes olham os **arquivos gerados**, não as respostas do app: o que vai para a
rede é o diretório, e é nele que um link quebrado ou um formulário de escrita teria de
ser pego. Cada garantia de `web/gerar_site.py` tem aqui um teste com o nome dela.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

import fabrica
from trilhas.catalogo.carregar import carregar
from trilhas.catalogo.compilar import compilar
from trilhas.catalogo.modelo import Status
from trilhas.web import gerar_site as modulo
from trilhas.web.__main__ import main
from trilhas.web.apresentar import site
from trilhas.web.dados import Acervo
from trilhas.web.gerar_site import MANIFESTO, GeracaoRecusada, gerar_site

HOJE = date(2026, 10, 12)
RAIZ = "/trilhas_estudos"


def _gravar_lock(destino: Path, catalogo: object) -> Path:
    destino.write_text(json.dumps(compilar(catalogo), ensure_ascii=False), encoding="utf-8")  # type: ignore[arg-type]
    return destino


@pytest.fixture
def lock(tmp_path: Path, fixture_catalogo: Path) -> Path:
    catalogo, problemas = carregar(fixture_catalogo)
    assert not problemas
    return _gravar_lock(tmp_path / "catalogo.lock.json", catalogo)


@pytest.fixture
def com_obra(tmp_path: Path) -> Path:
    """Catálogo mínimo com uma obra e uma etapa depreciada que ninguém liga."""
    catalogo = fabrica.catalogo(
        fabrica.trilha("trilha:x/t", etapas=["etapa:x/um"]),
        fabrica.etapa("etapa:x/um"),
        fabrica.etapa("etapa:x/antiga", status=Status.DEPRECIADO),
        fabrica.recurso("rec:x/livro-parte-1", "etapa:x/um", custo=90, obra="livro-de-teste"),
    )
    return _gravar_lock(tmp_path / "com-obra.lock.json", catalogo)


def _arquivos(raiz: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(raiz)): p.read_bytes() for p in sorted(raiz.rglob("*")) if p.is_file()
    }


def test_gera_as_paginas_fixas_o_404_os_estaticos_e_o_manifesto(lock: Path, tmp_path: Path) -> None:
    saida = tmp_path / "site"
    relatorio = gerar_site(lock, saida, hoje=HOJE, raiz=RAIZ)
    for arquivo in (
        "index.html",
        "acervo/index.html",
        "catalogo/index.html",
        "obras/index.html",
        "404.html",
        "estatico/estilo.css",
        "estatico/pan-zoom.js",
        MANIFESTO,
    ):
        assert (saida / arquivo).is_file(), arquivo
    assert relatorio.arquivos == len(_arquivos(saida))

    manifesto = json.loads((saida / MANIFESTO).read_text(encoding="utf-8"))
    versao = json.loads(lock.read_text(encoding="utf-8"))["catalogo_versao"]
    assert manifesto["catalogo_versao"] == versao
    assert manifesto["gerado_em"] == "2026-10-12"
    assert manifesto["raiz"] == RAIZ
    assert manifesto["paginas"] == relatorio.paginas


def test_toda_entidade_tem_pagina_inclusive_a_que_ninguem_liga(
    com_obra: Path, tmp_path: Path
) -> None:
    """Enumerar pelo snapshot pega a depreciada sem link; seguir links a perderia."""
    saida = tmp_path / "site"
    gerar_site(com_obra, saida, hoje=HOJE, raiz=RAIZ)
    assert (saida / "etapa/etapa:x/antiga/index.html").is_file()
    assert (saida / "trilha/trilha:x/t/index.html").is_file()


def test_exportacao_da_obra_e_arquivo_markdown(com_obra: Path, tmp_path: Path) -> None:
    saida = tmp_path / "site"
    gerar_site(com_obra, saida, hoje=HOJE, raiz=RAIZ)
    exportada = saida / "obra/livro-de-teste/exportar.md"
    assert exportada.is_file()
    assert exportada.read_text(encoding="utf-8").startswith("#")
    pagina = (saida / "obra/livro-de-teste/index.html").read_text(encoding="utf-8")
    assert f'href="{RAIZ}/obra/livro-de-teste/exportar.md"' in pagina


def test_nenhum_arquivo_gerado_tem_escrita(lock: Path, tmp_path: Path) -> None:
    saida = tmp_path / "site"
    gerar_site(lock, saida, hoje=HOJE, raiz=RAIZ)
    for arquivo in saida.rglob("*.html"):
        html = arquivo.read_text(encoding="utf-8").lower()
        assert 'method="post"' not in html, arquivo
        assert "/desligar" not in html, arquivo


def test_todo_link_interno_dos_arquivos_gerados_resolve(lock: Path, tmp_path: Path) -> None:
    """Confere o diretório como um servidor estático o veria, sem passar pelo app."""
    saida = tmp_path / "site"
    gerar_site(lock, saida, hoje=HOJE, raiz=RAIZ)
    arquivos = _arquivos(saida)
    paginas = {a: c.decode("utf-8") for a, c in arquivos.items() if a.endswith(".html")}
    assert site.links_quebrados(paginas, frozenset(arquivos), raiz=RAIZ) == []
    assert sum(len(site.links_internos(h)) for h in paginas.values()) > 50


def test_links_quebrados_acusa_o_que_nao_tem_arquivo() -> None:
    """A guarda acima só vale se isto ficar vermelho quando falta o arquivo."""
    paginas = {
        "index.html": (
            f'<a href="{RAIZ}/etapa/existe">ok</a>'
            f'<a href="{RAIZ}/etapa/existe#ancora">ok</a>'
            f'<link href="{RAIZ}/estatico/estilo.css">'
            '<a href="https://externo.example/x">externo</a>'
            f'<a href="{RAIZ}/etapa/falta">quebrado</a>'
            '<a href="/fora-da-raiz">quebrado</a>'
            # Sem o prefixo, mas para arquivo que existe: só a exigência da raiz o pega.
            '<a href="/etapa/existe">quebrado</a>'
        )
    }
    arquivos = frozenset({"index.html", "etapa/existe/index.html", "estatico/estilo.css"})
    quebrados = site.links_quebrados(paginas, arquivos, raiz=RAIZ)
    assert [q.link for q in quebrados] == [
        f"{RAIZ}/etapa/falta",
        "/fora-da-raiz",
        "/etapa/existe",
    ]


def test_duas_geracoes_iguais_byte_a_byte(lock: Path, tmp_path: Path) -> None:
    gerar_site(lock, tmp_path / "a", hoje=HOJE, raiz=RAIZ)
    gerar_site(lock, tmp_path / "b", hoje=HOJE, raiz=RAIZ)
    assert _arquivos(tmp_path / "a") == _arquivos(tmp_path / "b")


def test_pagina_que_nao_responde_recusa_e_nada_e_gravado(
    lock: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = site.paginas

    def com_uma_inexistente(acervo: Acervo) -> tuple[str, ...]:
        return (*original(acervo), "/etapa/etapa:nao/existe")

    monkeypatch.setattr(modulo.site, "paginas", com_uma_inexistente)
    saida = tmp_path / "site"
    with pytest.raises(GeracaoRecusada, match="etapa:nao/existe"):
        gerar_site(lock, saida, hoje=HOJE, raiz=RAIZ)
    assert not saida.exists()


def test_link_quebrado_recusa_e_o_site_anterior_fica(
    lock: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    saida = tmp_path / "site"
    gerar_site(lock, saida, hoje=HOJE, raiz=RAIZ)
    anterior = _arquivos(saida)

    original = site.paginas

    def sem_o_catalogo(acervo: Acervo) -> tuple[str, ...]:
        return tuple(c for c in original(acervo) if c != "/catalogo")

    monkeypatch.setattr(modulo.site, "paginas", sem_o_catalogo)
    with pytest.raises(GeracaoRecusada, match="link"):
        gerar_site(lock, saida, hoje=date(2026, 10, 13), raiz=RAIZ)
    assert _arquivos(saida) == anterior


def test_diretorio_alheio_com_conteudo_e_recusado(lock: Path, tmp_path: Path) -> None:
    saida = tmp_path / "alheio"
    saida.mkdir()
    (saida / "importante.txt").write_text("não é site", encoding="utf-8")
    with pytest.raises(GeracaoRecusada, match="não apago"):
        gerar_site(lock, saida, hoje=HOJE, raiz=RAIZ)
    assert (saida / "importante.txt").read_text(encoding="utf-8") == "não é site"


def test_site_anterior_e_substituido_por_inteiro(lock: Path, tmp_path: Path) -> None:
    saida = tmp_path / "site"
    gerar_site(lock, saida, hoje=HOJE, raiz=RAIZ)
    (saida / "etapa" / "sobra-de-versao-velha.html").write_text("x", encoding="utf-8")
    gerar_site(lock, saida, hoje=HOJE, raiz=RAIZ)
    assert not (saida / "etapa" / "sobra-de-versao-velha.html").exists()


def test_snapshot_ausente_recusa(tmp_path: Path) -> None:
    with pytest.raises(GeracaoRecusada, match="snapshot"):
        gerar_site(tmp_path / "nao-existe.json", tmp_path / "site", hoje=HOJE)
    assert not (tmp_path / "site").exists()


def test_cli_gera_e_recusa_com_codigo_de_saida(lock: Path, tmp_path: Path) -> None:
    saida = tmp_path / "site"
    argv = ["gerar", "--lock", str(lock), "--saida", str(saida), "--hoje", "2026-10-12"]
    assert main([*argv, "--raiz", RAIZ]) == 0
    assert (saida / "index.html").is_file()
    assert main([*argv, "--raiz", "trilhas_estudos"]) == 1  # caminho-base mal formado


@pytest.mark.parametrize(
    ("caminho", "arquivo"),
    [
        ("/", "index.html"),
        ("/acervo", "acervo/index.html"),
        ("/etapa/etapa:x/um", "etapa/etapa:x/um/index.html"),
        ("/obra/livro/exportar.md", "obra/livro/exportar.md"),
    ],
)
def test_arquivo_de_cada_caminho(caminho: str, arquivo: str) -> None:
    assert site.arquivo_de(caminho) == arquivo
