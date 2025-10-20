import os
from pathlib import Path

APPDATA = Path(os.environ.get("APPDATA", os.path.expanduser("~")))
BASE_DIR = APPDATA / "LolSpectateLogs"
def get_base_dir():
    return BASE_DIR