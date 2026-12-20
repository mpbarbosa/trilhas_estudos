"""`trilhas-web` — sobe a interface em localhost, ou gera o site publicado.

Sem autenticação e sem exposição em rede: a interface é local e para um estudante
(ADR-0007). O que vai para a rede é o site estático de ADR-0023, não este servidor;
`--publico` sobe localmente o mesmo modo que o gera, para conferir o que será publicado,
e `trilhas-web gerar` grava esse site em disco.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .dados import NOME_DO_LOCK


def _opcao_lock(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--lock",
        type=Path,
        default=Path(NOME_DO_LOCK),
        help=f"snapshot compilado (padrão: ./{NOME_DO_LOCK})",
    )


def _gerar(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="trilhas-web gerar",
        description="Gera em disco o site publicado do catálogo (ADR-0023)",
    )
    _opcao_lock(parser)
    parser.add_argument("--saida", type=Path, required=True, help="diretório do site")
    parser.add_argument(
        "--raiz",
        default="",
        help="caminho-base do site, como /trilhas_estudos (padrão: vazio, raiz do domínio)",
    )
    parser.add_argument(
        "--hoje",
        type=date.fromisoformat,
        default=None,
        help="data da geração, AAAA-MM-DD (padrão: hoje); fixá-la torna a saída reproduzível",
    )
    args = parser.parse_args(argv)

    from .gerar_site import GeracaoRecusada, gerar_site

    try:
        relatorio = gerar_site(
            args.lock.resolve(),
            args.saida,
            hoje=args.hoje or date.today(),
            raiz=args.raiz,
        )
    except (GeracaoRecusada, ValueError) as erro:
        print(f"geração recusada, nada gravado: {erro}", file=sys.stderr)
        return 1
    print(
        f"site do catálogo v{relatorio.catalogo_versao} em {relatorio.saida}: "
        f"{relatorio.paginas} páginas, {relatorio.arquivos} arquivos"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    argumentos = sys.argv[1:] if argv is None else argv
    if argumentos[:1] == ["gerar"]:
        return _gerar(argumentos[1:])

    parser = argparse.ArgumentParser(
        prog="trilhas-web",
        description="Interface de trilhas. `trilhas-web gerar --help` para gerar o site.",
    )
    _opcao_lock(parser)
    parser.add_argument("--porta", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1", help="padrão: só localhost")
    parser.add_argument(
        "--publico",
        action="store_true",
        help="modo do site publicado (ADR-0023): só o catálogo, sem percurso nem escrita",
    )
    args = parser.parse_args(argumentos)

    try:
        import uvicorn
    except ModuleNotFoundError:
        print("extra `web` não instalado — use: uv run --extra web trilhas-web")
        return 1

    from .app import criar_app

    modo = ", modo público" if args.publico else ""
    print(f"http://{args.host}:{args.porta}  (catálogo: {args.lock}{modo})")
    app = criar_app(lock=args.lock.resolve(), publico=args.publico)
    uvicorn.run(app, host=args.host, port=args.porta)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
