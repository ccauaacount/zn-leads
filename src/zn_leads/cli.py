"""Interface de linha de comando do ZN Leads."""

import argparse
import csv
import sqlite3
import sys
from collections.abc import Sequence
from contextlib import closing, suppress
from pathlib import Path

from zn_leads import __version__
from zn_leads.database import DEFAULT_DB_PATH, connect, list_pending, mark_done
from zn_leads.importer import ImportFileError, ImportResult, import_leads_from_csv

PROGRAM_NAME = "zn-leads"
DESCRIPTION = (
    "ZN Leads: ferramenta de terminal para a ZN Agency "
    "organizar leads de prospecção."
)


def positive_id(value: str) -> int:
    """Converte o argumento de ID em um inteiro positivo."""
    try:
        lead_id = int(value)
    except ValueError:
        lead_id = 0
    if lead_id <= 0:
        raise argparse.ArgumentTypeError("o ID deve ser um inteiro positivo")
    return lead_id


def build_parser() -> argparse.ArgumentParser:
    """Cria o parser de argumentos com seus subcomandos."""
    parser = argparse.ArgumentParser(prog=PROGRAM_NAME, description=DESCRIPTION)
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    # Opções compartilhadas: todo subcomando que usa o banco herda --db.
    database_options = argparse.ArgumentParser(add_help=False)
    database_options.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"arquivo SQLite dos leads (padrão: {DEFAULT_DB_PATH})",
    )

    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")

    import_parser = subparsers.add_parser(
        "import",
        parents=[database_options],
        help="importa leads de um CSV com as colunas company,email",
        description="Importa leads de um CSV com cabeçalho company,email.",
    )
    import_parser.add_argument(
        "csv_file", type=Path, metavar="ARQUIVO.CSV", help="caminho do arquivo CSV"
    )
    # Cada subcomando registra a função que o executa.
    import_parser.set_defaults(handler=run_import)

    pending_parser = subparsers.add_parser(
        "pending", parents=[database_options], help="lista os leads pendentes"
    )
    pending_parser.set_defaults(handler=run_pending)

    done_parser = subparsers.add_parser(
        "done", parents=[database_options], help="marca um lead como atendido"
    )
    done_parser.add_argument("id", type=positive_id, metavar="ID", help="ID do lead")
    done_parser.set_defaults(handler=run_done)

    export_parser = subparsers.add_parser(
        "export", parents=[database_options], help="exporta os leads pendentes para CSV"
    )
    export_parser.add_argument(
        "csv_file", type=Path, metavar="ARQUIVO.CSV", help="caminho do novo arquivo CSV"
    )
    export_parser.set_defaults(handler=run_export)

    return parser


def print_import_summary(csv_file: Path, db_path: Path, result: ImportResult) -> None:
    """Mostra o resultado da importação no terminal."""
    print(f"Arquivo: {csv_file}")
    print(f"Banco de dados: {db_path}")
    print(f"Importados: {result.imported}")
    print(f"Duplicados (ignorados): {result.duplicates}")
    print(f"Linhas inválidas: {len(result.invalid_rows)}")
    for row in result.invalid_rows:
        print(f"  - linha {row.line_number}: {row.reason}")


def run_import(args: argparse.Namespace) -> int:
    """Executa o subcomando import. Retorna o código de saída."""
    # Checa antes de abrir o banco para não criar um .db vazio por causa
    # de um erro de digitação no caminho do CSV.
    if not args.csv_file.is_file():
        print(
            f"Erro: arquivo CSV não encontrado (ou não é um arquivo): {args.csv_file}",
            file=sys.stderr,
        )
        return 1

    try:
        # closing() fecha a conexão no fim; o "with" do sqlite3 sozinho não fecha.
        with closing(connect(args.db)) as connection:
            result = import_leads_from_csv(args.csv_file, connection)
    except ImportFileError as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1
    print_import_summary(args.csv_file, args.db, result)
    return 0


def run_pending(args: argparse.Namespace) -> int:
    with closing(connect(args.db)) as connection:
        leads = list_pending(connection)
    if not leads:
        print("Nenhum lead pendente.")
        return 0

    print("ID\tEmpresa\tE-mail")
    for lead_id, company, email in leads:
        print(f"{lead_id}\t{company}\t{email}")
    return 0


def run_done(args: argparse.Namespace) -> int:
    with closing(connect(args.db)) as connection:
        result = mark_done(connection, args.id)
    if result == "missing":
        print(f"Lead de ID {args.id} não encontrado.", file=sys.stderr)
        return 1
    if result == "already_done":
        print(f"Lead de ID {args.id} já está atendido.", file=sys.stderr)
        return 1

    print(f"Lead de ID {args.id} marcado como atendido.")
    return 0


def run_export(args: argparse.Namespace) -> int:
    with closing(connect(args.db)) as connection:
        leads = list_pending(connection)

    destination = args.csv_file
    try:
        csv_file = destination.open("x", encoding="utf-8", newline="")
    except FileExistsError:
        print(f"Erro: o arquivo de destino já existe: {destination}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Erro ao gravar o CSV {destination}: {error}", file=sys.stderr)
        return 1

    try:
        with csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(("company", "email"))
            writer.writerows((company, email) for _, company, email in leads)
    except (OSError, UnicodeError, csv.Error) as error:
        with suppress(OSError):
            destination.unlink()
        print(f"Erro ao gravar o CSV {destination}: {error}", file=sys.stderr)
        return 1

    print(f"Exportados: {len(leads)}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada do comando zn-leads. Retorna o código de saída."""
    parser = build_parser()
    args = parser.parse_args(argv)

    handler = getattr(args, "handler", None)
    if handler is None:
        # Nenhum subcomando informado: mostra a ajuda.
        parser.print_help()
        return 0
    try:
        return handler(args)
    except sqlite3.Error as error:
        print(f"Erro no banco de dados ({args.db}): {error}", file=sys.stderr)
        return 1
