"""Permite rodar o pacote com: python -m zn_leads."""

import sys

from zn_leads.cli import main

if __name__ == "__main__":
    # main() devolve o código de saída; sys.exit repassa esse valor ao sistema.
    sys.exit(main())