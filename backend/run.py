from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import uvicorn
from dotenv import load_dotenv

load_dotenv(ROOT.parent / ".env")

if __name__ == "__main__":
    host = os.getenv("AILIVE_HOST", "127.0.0.1")
    port = int(os.getenv("AILIVE_PORT", "8765"))
    reload_flag = "--reload" in sys.argv
    uvicorn.run("app.main:app", host=host, port=port, reload=reload_flag, log_level="info")
