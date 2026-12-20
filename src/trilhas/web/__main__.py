"""`trilhas-web` — sobe a interface em localhost.

Sem autenticação e sem exposição em rede: a interface é local e para um estudante
(ADR-0007). O que vai para a rede é o site estático de ADR-0023, não este servidor;
`--publico` sobe localmente o mesmo modo que o gera, para conferir o que será publicado.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .dados import NOME_DO_LOCK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="trilhas-web", description="Interface de trilhas")
    parser.add_argument(
        "--lock",
        type=Path,
        default=Path(NOME_DO_LOCK),
        help=f"snapshot compilado (padrão: ./{NOME_DO_LOCK})",
    )
    parser.add_argument("--porta", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1", help="padrão: só localhost")
    parser.add_argument(
        "--publico",
        action="store_true",
        help="modo do site publicado (ADR-0023): só o catálogo, sem percurso nem escrita",
    )
    args = parser.parse_args(argv)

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
