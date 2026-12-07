"""Testes dos subcomandos pela linha de comando."""

import csv

import pytest

from zn_leads.cli import main


def test_import_command_prints_summary(db_path, write_csv, capsys):
    csv_path = write_csv(
        """
        company,email
        Acme Studio,contact@acme.example
        Acme Again,CONTACT@acme.example
        Beta Labs,oops
        """
    )

    exit_code = main(["import", str(csv_path), "--db", str(db_path)])

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Importados: 1" in output
    assert "Duplicados (ignorados): 1" in output
    assert "Linhas inválidas: 1" in output
    assert "linha 4: e-mail inválido: 'oops'" in output


def test_import_command_reports_missing_file(db_path, capsys):
    missing = db_path.parent / "nope.csv"

    exit_code = main(["import", str(missing), "--db", str(db_path)])

    assert exit_code == 1
    assert "não encontrado" in capsys.readouterr().err
    assert not db_path.exists()  # não deve criar banco por causa de um caminho errado


def test_import_command_reports_missing_columns(db_path, write_csv, capsys):
    csv_path = write_csv(
        """
        name,phone
        Ana,123
        """
    )

    exit_code = main(["import", str(csv_path), "--db", str(db_path)])

    assert exit_code == 1
    assert "Faltando" in capsys.readouterr().err


def test_pending_lists_only_pending_leads_by_id(connection, db_path, capsys):
    with connection:
        connection.executemany(
            "INSERT INTO leads (id, company, email, status) VALUES (?, ?, ?, ?)",
            [
                (9, "Beta", "b@beta.example", "pending"),
                (5, "Done", "d@done.example", "done"),
                (2, "Acme", "a@acme.example", "pending"),
            ],
        )

    assert main(["pending", "--db", str(db_path)]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "ID\tEmpresa\tE-mail",
        "2\tAcme\ta@acme.example",
        "9\tBeta\tb@beta.example",
    ]


def test_done_persists_across_reimports(db_path, write_csv, capsys):
    csv_path = write_csv("company,email\nAcme,A@acme.example\n")
    db = ["--db", str(db_path)]
    assert main(["import", str(csv_path), *db]) == 0
    assert main(["done", "1", *db]) == 0
    assert "marcado como atendido" in capsys.readouterr().out

    assert main(["pending", *db]) == 0
    assert capsys.readouterr().out == "Nenhum lead pendente.\n"

    assert main(["import", str(csv_path), *db]) == 0
    assert "Importados: 0" in capsys.readouterr().out
    assert main(["pending", *db]) == 0
    assert capsys.readouterr().out == "Nenhum lead pendente.\n"

    assert main(["done", "1", *db]) == 1
    assert "já está atendido" in capsys.readouterr().err


@pytest.mark.parametrize("lead_id", ["1", "9223372036854775808"])
def test_done_reports_missing_lead(db_path, capsys, lead_id):
    assert main(["done", lead_id, "--db", str(db_path)]) == 1
    assert "não encontrado" in capsys.readouterr().err


@pytest.mark.parametrize("lead_id", ["0", "-1", "1.5", "abc"])
def test_done_rejects_invalid_id_before_opening_db(db_path, capsys, lead_id):
    with pytest.raises(SystemExit) as error:
        main(["done", lead_id, "--db", str(db_path)])

    assert error.value.code == 2
    assert "inteiro positivo" in capsys.readouterr().err
    assert not db_path.exists()


def test_export_writes_only_pending_leads_in_id_order(connection, db_path, capsys):
    with connection:
        connection.executemany(
            "INSERT INTO leads (id, company, email, status) VALUES (?, ?, ?, ?)",
            [
                (9, "Beta", "b@beta.example", "pending"),
                (5, "Done", "d@done.example", "done"),
                (2, 'Café, "Acme"', "a@acme.example", "pending"),
            ],
        )
    destination = db_path.parent / "pending.csv"

    assert main(["export", str(destination), "--db", str(db_path)]) == 0
    assert capsys.readouterr().out == "Exportados: 2\n"
    with destination.open(encoding="utf-8", newline="") as csv_file:
        assert list(csv.reader(csv_file)) == [
            ["company", "email"],
            ['Café, "Acme"', "a@acme.example"],
            ["Beta", "b@beta.example"],
        ]


def test_export_empty_database_writes_header(db_path, capsys):
    destination = db_path.parent / "empty.csv"

    assert main(["export", str(destination), "--db", str(db_path)]) == 0
    assert capsys.readouterr().out == "Exportados: 0\n"
    assert destination.read_text(encoding="utf-8").splitlines() == ["company,email"]


def test_export_preserves_existing_destination(db_path, capsys):
    destination = db_path.parent / "existing.csv"
    original = b"company,email\r\nAcme,a@acme.example\r\n"
    destination.write_bytes(original)

    assert main(["export", str(destination), "--db", str(db_path)]) == 1
    assert "arquivo de destino já existe" in capsys.readouterr().err
    assert destination.read_bytes() == original


def test_export_reports_write_error(db_path, capsys):
    destination = db_path.parent / "missing-directory" / "pending.csv"

    assert main(["export", str(destination), "--db", str(db_path)]) == 1
    assert "Erro ao gravar o CSV" in capsys.readouterr().err
    assert not destination.exists()
