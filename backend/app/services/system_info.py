from __future__ import annotations

import platform
import shutil
import subprocess
from typing import Any

import psutil

from ..config import ROOT_DIR


def get_system_health() -> dict[str, Any]:
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage(str(ROOT_DIR))
    cpu_pct = psutil.cpu_percent(interval=None)
    gpu_info: dict[str, Any] | None = None

    if shutil.which("nvidia-smi"):
        try:
            res = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=2.0,
                check=False,
            )
            line = (res.stdout or "").strip().splitlines()
            if res.returncode == 0 and line:
                parts = [p.strip() for p in line[0].split(",")]
                if len(parts) >= 5:
                    gpu_info = {
                        "name": parts[0],
                        "vram_used_mb": float(parts[1]),
                        "vram_total_mb": float(parts[2]),
                        "util_pct": float(parts[3]),
                        "temp_c": float(parts[4]),
                        "is_nvidia": True,
                    }
        except Exception:
            gpu_info = None

    return {
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "cpu_pct": round(cpu_pct, 1),
        "cpu_cores": psutil.cpu_count(logical=True) or 0,
        "ram_used_gb": round(vm.used / (1024 ** 3), 1),
        "ram_total_gb": round(vm.total / (1024 ** 3), 1),
        "ram_pct": round(vm.percent, 1),
        "disk_free_gb": round(disk.free / (1024 ** 3), 1),
        "disk_total_gb": round(disk.total / (1024 ** 3), 1),
        "gpu": gpu_info,
    }
