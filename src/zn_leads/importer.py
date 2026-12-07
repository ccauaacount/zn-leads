"""Leitura, validação e importação de leads a partir de um CSV."""

import csv
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

from zn_leads.database import insert_lead

REQUIRED_COLUMNS = ("company", "email")

# Validação propositalmente simples: algo@dominio.ext, sem espaços.
# Validar e-mail pela RFC completa é complexo e não compensa neste projeto.
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class ImportFileError(Exception):
    """Problema no arquivo como um todo (ilegível, vazio, sem as colunas)."""


@dataclass(frozen=True)
class InvalidRow:
    """Linha rejeitada, com o número da linha no arquivo e o motivo."""

    line_number: int
    reason: str


@dataclass
class ImportResult:
    """Resumo de uma importação."""

    imported: int = 0
    duplicates: int = 0
    invalid_rows: list[InvalidRow] = field(default_factory=list)


def normalize_email(email: str) -> str:
    """Remove espaços das pontas e converte para minúsculas."""
    return email.strip().lower()


def find_row_problems(company: str, email: str) -> list[str]:
    """Lista os problemas de uma linha; lista vazia significa linha válida."""
    problems = []
    if not company:
        problems.append("empresa vazia")
    if not email:
        problems.append("e-mail vazio")
    elif not EMAIL_PATTERN.fullmatch(email):
        problems.append(f"e-mail inválido: {email!r}")
    return problems


def _prepare_reader(csv_file: TextIO) -> csv.DictReader:
    """Cria o leitor e confere se o cabeçalho tem as colunas obrigatórias."""
    reader = csv.DictReader(csv_file, strict=True)
    if reader.fieldnames is None:
        raise ImportFileError("O arquivo CSV está vazio (sem cabeçalho).")

    # Cabeçalho tolerante: " Email " e "EMAIL" valem como "email".
    reader.fieldnames = [name.strip().lower() for name in reader.fieldnames]
    missing = [name for name in REQUIRED_COLUMNS if name not in reader.fieldnames]
    if missing:
        raise ImportFileError(
            f"O cabeçalho do CSV precisa ter as colunas {', '.join(REQUIRED_COLUMNS)}. "
            f"Faltando: {', '.join(missing)}. "
            f"Encontradas: {', '.join(reader.fieldnames)}."
        )
    return reader


def _import_rows(
    reader: csv.DictReader, connection: sqlite3.Connection
) -> ImportResult:
    """Valida cada linha do CSV e grava as válidas, contando o resultado."""
    result = ImportResult()
    for row in reader:
        # Linha curta no CSV vem como None; "or ''" trata esse caso.
        company = (row.get("company") or "").strip()
        email = normalize_email(row.get("email") or "")

        problems = find_row_problems(company, email)
        if problems:
            result.invalid_rows.append(InvalidRow(reader.line_num, "; ".join(problems)))
        elif insert_lead(connection, company, email):
            result.imported += 1
        else:
            result.duplicates += 1
    return result


def import_leads_from_csv(
    csv_path: Path | str, connection: sqlite3.Connection
) -> ImportResult:
    """Importa os leads válidos do CSV para o banco e devolve o resumo."""
    path = Path(csv_path)
    try:
        # utf-8-sig descarta o BOM que o Excel costuma gravar; newline="" é
        # exigido pelo módulo csv. Ao sair do "with connection", a transação
        # é confirmada (commit) ou desfeita (rollback) se houver exceção.
        with path.open(newline="", encoding="utf-8-sig") as csv_file, connection:
            reader = _prepare_reader(csv_file)
            return _import_rows(reader, connection)
    except UnicodeDecodeError:
        raise ImportFileError(
            "O arquivo não está em UTF-8. Salve o CSV como UTF-8 e tente novamente."
        ) from None
    except csv.Error as error:
        raise ImportFileError(f"CSV malformado: {error}") from error
    except OSError as error:
        raise ImportFileError(f"Não foi possível ler {path}: {error}") from error
