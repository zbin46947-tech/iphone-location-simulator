"""Bootstrap launcher for iPhone Location Simulator (avoids cmd.exe UTF-8 batch issues)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
VENV_DIR = BASE_DIR / ".venv"
VENV_PY = VENV_DIR / "Scripts" / "python.exe"


def main() -> int:
    os.chdir(BASE_DIR)
    print("============================================")
    print("  iPhone 定位模拟小工具 (支持 iOS 17~27+)")
    print("============================================")
    print()

    if not VENV_PY.exists():
        print(f"[1/3] 首次运行，正在创建 Python 虚拟环境 ({sys.executable})...")
        ret = subprocess.call([sys.executable, "-m", "venv", str(VENV_DIR)])
        if ret != 0 or not VENV_PY.exists():
            print("创建虚拟环境失败，请检查 Python 3.10+ 是否已正确安装。")
            return 1

    check = subprocess.run(
        [str(VENV_PY), "-c", "import pymobiledevice3"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if check.returncode != 0:
        print("[2/3] 正在安装核心依赖 pymobiledevice3（首次可能需要 1~2 分钟）...")
        ret = subprocess.call([str(VENV_PY), "-m", "pip", "install", "-r", "requirements.txt"])
        if ret != 0:
            print("官方 PyPI 源安装失败，正在尝试清华镜像源...")
            ret = subprocess.call(
                [
                    str(VENV_PY),
                    "-m",
                    "pip",
                    "install",
                    "-i",
                    "https://pypi.tuna.tsinghua.edu.cn/simple",
                    "-r",
                    "requirements.txt",
                ]
            )
            if ret != 0:
                print("依赖安装失败，请检查网络连接。")
                return 1

    print("[3/3] 正在启动本地服务并打开浏览器 (http://127.0.0.1:8765)...")
    return subprocess.call([str(VENV_PY), str(BASE_DIR / "server.py")])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n已停止。")
        sys.exit(0)
    except Exception as exc:
        print(f"\n启动出错: {exc}")
        sys.exit(1)
