"""Testes das regras de importação de leads."""

import pytest

from zn_leads.importer import ImportFileError, import_leads_from_csv


def test_imports_valid_rows_with_pending_status(connection, write_csv):
    csv_path = write_csv(
        """
        company,email
        Acme Studio,contact@acme.example
        Beta Labs,hello@beta.example
        """
    )

    result = import_leads_from_csv(csv_path, connection)

    assert result.imported == 2
    assert result.duplicates == 0
    assert result.invalid_rows == []
    rows = connection.execute(
        "SELECT company, email, status FROM leads ORDER BY id"
    ).fetchall()
    assert rows == [
        ("Acme Studio", "contact@acme.example", "pending"),
        ("Beta Labs", "hello@beta.example", "pending"),
    ]


def test_normalizes_email_and_trims_company(connection, write_csv):
    # As aspas preservam os espaços nas pontas dos campos.
    csv_path = write_csv(
        """
        company,email
        "  Acme Studio  ","  Contact@Acme.EXAMPLE  "
        """
    )

    import_leads_from_csv(csv_path, connection)

    row = connection.execute("SELECT company, email FROM leads").fetchone()
    assert row == ("Acme Studio", "contact@acme.example")


def test_duplicate_email_in_database_keeps_original_record(connection, write_csv):
    first = write_csv(
        """
        company,email
        Acme Studio,contact@acme.example
        """,
        "first.csv",
    )
    second = write_csv(
        """
        company,email
        Acme Renamed," CONTACT@ACME.example "
        """,
        "second.csv",
    )

    import_leads_from_csv(first, connection)
    result = import_leads_from_csv(second, connection)

    assert result.imported == 0
    assert result.duplicates == 1
    rows = connection.execute("SELECT company, email FROM leads").fetchall()
    assert rows == [("Acme Studio", "contact@acme.example")]


def test_duplicate_email_inside_same_file_counts_once(connection, write_csv):
    csv_path = write_csv(
        """
        company,email
        Acme Studio,contact@acme.example
        Acme Again,CONTACT@acme.example
        """
    )

    result = import_leads_from_csv(csv_path, connection)

    assert result.imported == 1
    assert result.duplicates == 1


def test_reports_invalid_rows_with_line_numbers(connection, write_csv):
    csv_path = write_csv(
        """
        company,email
        Acme Studio,contact@acme.example
        ,missing@company.example
        Beta Labs,
        Gamma Co,not-an-email
        Delta Ltda
        Epsilon,ok@epsilon.example
        """
    )

    result = import_leads_from_csv(csv_path, connection)

    assert result.imported == 2  # as linhas válidas entram mesmo com inválidas no arquivo
    assert [(row.line_number, row.reason) for row in result.invalid_rows] == [
        (3, "empresa vazia"),
        (4, "e-mail vazio"),
        (5, "e-mail inválido: 'not-an-email'"),
        (6, "e-mail vazio"),  # linha curta: faltou a coluna email
    ]


def test_malformed_csv_raises_error_and_rolls_back_valid_leads(
    connection, write_csv
):
    # A segunda linha de dados abre aspas e nunca fecha. Sem strict=True o csv
    # aceitaria isso em silêncio; com ele, o erro aparece só ao ler essa linha,
    # depois de o lead válido já ter sido inserido na transação.
    csv_path = write_csv(
        """
        company,email
        Acme Studio,contact@acme.example
        "Broken Co,broken@acme.example
        """
    )

    with pytest.raises(ImportFileError, match="CSV malformado"):
        import_leads_from_csv(csv_path, connection)

    # O rollback desfez também o lead válido que veio antes do erro.
    count = connection.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
    assert count == 0


def test_missing_required_column_raises_clear_error(connection, write_csv):
    csv_path = write_csv(
        """
        company,name
        Acme Studio,Ana
        """
    )

    with pytest.raises(ImportFileError, match="Faltando: email"):
        import_leads_from_csv(csv_path, connection)


def test_empty_file_raises_clear_error(connection, write_csv):
    csv_path = write_csv("")

    with pytest.raises(ImportFileError, match="vazio"):
        import_leads_from_csv(csv_path, connection)


def test_header_is_case_insensitive_and_accepts_bom(connection, tmp_path):
    csv_path = tmp_path / "excel.csv"
    # utf-8-sig grava o BOM, como o Excel faz ao salvar "CSV UTF-8".
    csv_path.write_text("Company , EMAIL\nAcme,a@acme.example\n", encoding="utf-8-sig")

    result = import_leads_from_csv(csv_path, connection)

    assert result.imported == 1


def test_non_utf8_file_raises_clear_error(connection, tmp_path):
    csv_path = tmp_path / "ansi.csv"
    csv_path.write_bytes("company,email\nCafé Aurora,a@b.example\n".encode("cp1252"))

    with pytest.raises(ImportFileError, match="UTF-8"):
        import_leads_from_csv(csv_path, connection)