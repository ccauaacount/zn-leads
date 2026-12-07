"""Acesso ao SQLite: conexão, criação da tabela e gravação de leads."""

import sqlite3
from pathlib import Path
from typing import Literal

DEFAULT_DB_PATH = Path("zn_leads.db")
INITIAL_STATUS = "pending"
DONE_STATUS = "done"
MAX_LEAD_ID = (1 << 63) - 1

# O UNIQUE em email é o que impede duplicatas. Ele depende de o e-mail já
# chegar normalizado (minúsculas, sem espaços), o que o importer garante.
SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id      INTEGER PRIMARY KEY,
    company TEXT NOT NULL,
    email   TEXT NOT NULL UNIQUE,
    status  TEXT NOT NULL
)
"""


def connect(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Abre (ou cria) o banco e garante que a tabela leads exista."""
    connection = sqlite3.connect(db_path)
    connection.execute(SCHEMA)
    return connection


def insert_lead(connection: sqlite3.Connection, company: str, email: str) -> bool:
    """Insere um lead como pending.

    Devolve False se o e-mail já existia; nesse caso o registro original
    é mantido sem alterações. Qualquer outro erro de restrição do banco
    levanta sqlite3.IntegrityError em vez de virar duplicata.
    """
    # ON CONFLICT(email) trata só o conflito de e-mail. Diferente de
    # INSERT OR IGNORE, não engole outras violações (como NOT NULL).
    cursor = connection.execute(
        "INSERT INTO leads (company, email, status) VALUES (?, ?, ?) "
        "ON CONFLICT(email) DO NOTHING",
        (company, email, INITIAL_STATUS),
    )
    # rowcount é 1 quando inseriu e 0 quando o DO NOTHING descartou a linha.
    return cursor.rowcount == 1


def list_pending(connection: sqlite3.Connection) -> list[tuple[int, str, str]]:
    """Lista os leads pendentes em ordem de ID."""
    return connection.execute(
        "SELECT id, company, email FROM leads WHERE status = ? ORDER BY id",
        (INITIAL_STATUS,),
    ).fetchall()


def mark_done(
    connection: sqlite3.Connection, lead_id: int
) -> Literal["done", "missing", "already_done"]:
    """Marca um lead pendente como atendido e confirma a transação."""
    if lead_id > MAX_LEAD_ID:
        return "missing"

    with connection:
        cursor = connection.execute(
            "UPDATE leads SET status = ? WHERE id = ? AND status = ?",
            (DONE_STATUS, lead_id, INITIAL_STATUS),
        )
        if cursor.rowcount == 1:
            return "done"
        existing = connection.execute(
            "SELECT 1 FROM leads WHERE id = ?", (lead_id,)
        ).fetchone()
        return "missing" if existing is None else "already_done"
