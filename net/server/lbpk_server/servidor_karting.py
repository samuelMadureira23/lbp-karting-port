"""Um clique: sobe o servidor online local do Karting (o mesmo que `python -m lbpk_server` em net/server)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lbpk_server.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
