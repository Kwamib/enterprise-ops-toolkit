import sys
from pathlib import Path
from unittest.mock import MagicMock

# Fake the Oracle driver, so tests run without a database
sys.modules["cx_Oracle"] = MagicMock()

# Let tests import stack_modules from the folder above
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))