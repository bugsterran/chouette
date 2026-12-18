"""`python3 -m chouette start|stop|status` — thin entry that delegates to chouette_cli.py (repo root)."""
import os
import sys

CODE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, CODE_DIR)
import chouette_cli  # noqa: E402

sys.exit(chouette_cli.main())   # asset lookup (clone vs chouette/_bundle) lives in chouette_cli
