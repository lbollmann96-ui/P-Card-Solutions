"""Starts the website. On Replit, the Run and Publish buttons run this file.

If a required package is missing, it installs everything in
requirements.txt first, so the site starts without any extra setup.
"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent

try:
    import httpx, itsdangerous, multipart, pypdf, reportlab, starlette, uvicorn  # noqa: F401
except ImportError:
    print("Installing packages from requirements.txt ...", flush=True)
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "-r", str(HERE / "requirements.txt")])

import uvicorn  # noqa: E402

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    print(f"P-Card Solutions audit site running on port {port}", flush=True)
    uvicorn.run("app:app", host="0.0.0.0", port=port, proxy_headers=True, forwarded_allow_ips="*")
