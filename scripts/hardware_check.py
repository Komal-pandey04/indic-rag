"""Inspect this machine BEFORE downloading any model, then recommend a configuration.

Run:  python scripts/hardware_check.py
Reads RAM, CPU, free disk, and GPU (via nvidia-smi or torch if present). Downloads nothing.
Recommendations are rules of thumb from approximate model sizes, not benchmarks.
"""
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from indicrag.models import REGISTRY  # noqa: E402


def ram_gb() -> float | None:
    try:
        import psutil
        return psutil.virtual_memory().total / 1e9
    except ImportError:
        pass
    try:  # Linux
        for line in open("/proc/meminfo"):
            if line.startswith("MemTotal"):
                return int(line.split()[1]) / 1e6
    except OSError:
        pass
    try:  # Windows
        import ctypes

        class M(ctypes.Structure):
            _fields_ = [("l", ctypes.c_ulong), ("p", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("a", ctypes.c_ulonglong),
                        ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong), ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong),
                        ("e", ctypes.c_ulonglong)]
        m = M(); m.l = ctypes.sizeof(M); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.total / 1e9
    except Exception:
        return None


def gpu() -> tuple[str | None, float | None]:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout.strip().splitlines()
        if out:
            name, mem = out[0].split(",")
            return name.strip(), float(mem) / 1024
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return None, None


ram = ram_gb()
gname, vram = gpu()
free = shutil.disk_usage(Path.home()).free / 1e9
print(f"OS: {platform.platform()}\nPython: {platform.python_version()}\nCPU cores: {os.cpu_count()}")
print(f"RAM: {ram:.1f} GB" if ram else "RAM: unknown")
print(f"GPU: {gname} ({vram:.1f} GB VRAM)" if gname else "GPU: none detected (CPU mode)")
print(f"Free disk (home): {free:.0f} GB")
if sys.version_info >= (3, 14):
    print("WARNING: Python 3.14 - torch/faiss/sentence-transformers wheels are often missing; use a 3.11/3.12 venv for ML.")

print("\nEstimated memory per model (fp16 / fp32, approximate):")
for s in REGISTRY.values():
    print(f"  {s.key:34s}{s.kind:10s}{s.est_memory_gb('fp16'):6.1f} / {s.est_memory_gb('fp32'):5.1f} GB")

budget = (vram if gname else (ram or 0) * 0.5)
print("\nRecommended configuration (rule of thumb):")
print("  Corpus is tiny (~160 chunks), so embedding speed is not a constraint on any machine; memory is.")
if budget >= 6 or (ram or 0) >= 12:
    print("  Embeddings : compare bge-m3, qwen3-embedding-0.6b, multilingual-e5-large-instruct ONE AT A TIME (each ~1-3 GB)")
    print("  Reranker   : bge-reranker-v2-m3, then qwen3-reranker-0.6b (load one at a time)")
else:
    print("  Embeddings : start with minilm-multilingual (baseline) and bge-m3 only; skip the others until RAM allows")
    print("  Reranker   : bge-reranker-v2-m3 only if RAM >= 8 GB")
if gname and vram >= 10:
    print("  Generation : qwen3-4b fp16 is feasible on this GPU")
elif (ram or 0) >= 16:
    print("  Generation : qwen3-4b on CPU is possible but slow; prefer a hosted LLM (ANTHROPIC_API_KEY) or retrieval-only")
else:
    print("  Generation : hosted LLM or retrieval-only; local 4B model is not recommended on this machine")
if free < 15:
    print("  DISK       : under 15 GB free - download one model at a time and delete unused ones")
print("\nNothing was downloaded.")
