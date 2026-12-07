"""Fixtures compartilhadas pelos testes."""

import sqlite3
import textwrap
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from zn_leads.database import connect


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    """Caminho de um banco temporário (o pytest apaga a pasta depois)."""
    return tmp_path / "test_leads.db"


@pytest.fixture
def connection(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Conexão com um banco temporário, fechada ao fim do teste."""
    conn = connect(db_path)
    yield conn
    conn.close()


@pytest.fixture
def write_csv(tmp_path: Path) -> Callable[..., Path]:
    """Cria um CSV temporário a partir de um texto indentado."""

    def _write(content: str, name: str = "leads.csv") -> Path:
        path = tmp_path / name
        path.write_text(textwrap.dedent(content).lstrip(), encoding="utf-8")
        return path

    return _write