import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))                    # project modules
sys.path.insert(0, str(HERE.parents[1]))         # labs/ (for common.lab)
