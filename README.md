# ZN Leads

A ZN Agency reúne contatos de prospecção de planilhas e listas exportadas. Com os dados espalhados, é fácil cadastrar a mesma empresa mais de uma vez ou perder o controle de quem já foi abordado. O ZN Leads centraliza os contatos em um banco SQLite e permite acompanhar os atendimentos pelo terminal.

## Fluxo de trabalho

| Comando | O que faz |
| --- | --- |
| `import <arquivo.csv>` | Importa contatos como pendentes, ignora e-mails duplicados e informa o número e o motivo de cada linha inválida. |
| `pending` | Lista ID, empresa e e-mail dos leads pendentes, em ordem de ID. |
| `done <id>` | Marca como atendido o lead pendente com o ID informado. |
| `export <arquivo.csv>` | Grava os pendentes em ordem de ID em um novo CSV UTF-8 com as colunas `company,email`. |

O CSV de entrada deve estar em UTF-8 e conter as colunas `company,email`. Todos os comandos aceitam `--db` para escolher o banco. O padrão é `zn_leads.db` na pasta atual. A exportação informa a quantidade de leads gravados, mantém apenas o cabeçalho se a lista estiver vazia e recusa um destino que já existe.

## Requisitos e instalação

Use Windows com PowerShell e Python 3.10 ou superior. Na raiz do projeto, rode:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m zn_leads --help
```

A instalação editável incorpora alterações no código sem reinstalar o pacote. O extra `dev` instala o pytest. Os comandos chamam o Python da `.venv` diretamente.

## Demonstração

Na raiz do projeto, execute o bloco inteiro. Cada execução cria uma pasta temporária nova para o banco e o CSV de saída. O arquivo `examples/leads.csv` contém contatos fictícios com domínios `.example`.

```powershell
$demo = Join-Path ([System.IO.Path]::GetTempPath()) ("zn-leads-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $demo | Out-Null
$db = Join-Path $demo "leads.db"
$csv = Join-Path $demo "pendentes.csv"

.\.venv\Scripts\python.exe -m zn_leads import examples/leads.csv --db $db
.\.venv\Scripts\python.exe -m zn_leads pending --db $db
.\.venv\Scripts\python.exe -m zn_leads done 1 --db $db
.\.venv\Scripts\python.exe -m zn_leads import examples/leads.csv --db $db
.\.venv\Scripts\python.exe -m zn_leads export $csv --db $db
Get-Content -LiteralPath $csv -Encoding UTF8
```

O trecho abaixo reúne linhas da saída real da demonstração, na ordem em que aparecem.

```text
Importados: 4
Lead de ID 1 marcado como atendido.
Importados: 0
Duplicados (ignorados): 5
Exportados: 3
company,email
Brisa Design,oi@brisa.example
Cedro Marketing,vendas@cedro.example
Faisca Tech,ola@faisca.example
```

## Testes

Rode a suíte completa no PowerShell a partir da raiz do projeto. Os testes usam bancos temporários.

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## Decisões técnicas

- **E-mail único no SQLite.** O importador remove espaços nas pontas e converte o e-mail para minúsculas. A restrição `UNIQUE` e o `ON CONFLICT DO NOTHING` mantêm a primeira empresa cadastrada e preservam o status do lead quando ele é reimportado.
- **Uma transação por importação.** Linhas com campos inválidos são relatadas e puladas. Se o leitor detectar um CSV malformado, como aspas sem fechar, a transação desfaz as inserções daquela importação e preserva os dados anteriores.

## Aprendizados e próximos passos

A distinção entre uma linha inválida e um erro de leitura do CSV define quando é possível aproveitar os registros válidos e quando é preciso desfazer a operação inteira. Reutilizar a consulta de pendentes mantém o filtro e a ordenação iguais na listagem e na exportação.

Próximos passos para o projeto incluem automatizar os testes em CI e registrar a data de atendimento para acompanhar o histórico dos contatos.
