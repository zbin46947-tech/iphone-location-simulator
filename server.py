"""Local web server for simulating iPhone GPS location on Windows (iOS 17+ / 26 / 27+)."""

from __future__ import annotations

import argparse
import ctypes
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from coords import gcj02_to_wgs84, wgs84_to_gcj02

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TUNNELD_URL = "http://127.0.0.1:49151"


def is_admin() -> bool:
    if os.name != "nt":
        return os.geteuid() == 0 if hasattr(os, "geteuid") else False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def has_pymobiledevice3() -> bool:
    return importlib.util.find_spec("pymobiledevice3") is not None


def check_tunneld() -> tuple[bool, dict[str, Any]]:
    """Check if pymobiledevice3 remote tunneld is running on 127.0.0.1:49151."""
    try:
        req = urllib.request.Request(TUNNELD_URL, method="GET")
        with urllib.request.urlopen(req, timeout=1.2) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                data = json.loads(raw) if raw.strip() else {}
            except json.JSONDecodeError:
                data = {"raw": raw}
            return True, data if isinstance(data, dict) else {"tunnels": data}
    except Exception:
        return False, {}


def run_pmd3(args: list[str], timeout: int = 25) -> tuple[bool, str, str]:
    """Run a pymobiledevice3 CLI command using the current Python interpreter."""
    cmd = [sys.executable, "-m", "pymobiledevice3", *args]
    env = os.environ.copy()
    env["NO_COLOR"] = "1"
    env["TERM"] = "dumb"
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        return proc.returncode == 0, proc.stdout.strip(), proc.stderr.strip()
    except subprocess.TimeoutExpired:
        return False, "", "命令执行超时，请确认 iPhone 已解锁、信任此电脑且开启开发者模式。"
    except FileNotFoundError:
        return False, "", "未找到 Python 或 pymobiledevice3。"
    except Exception as exc:
        return False, "", str(exc)


ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def parse_json_from_output(text: str) -> Any:
    """Extract JSON payload even if CLI printed ANSI color codes or warning lines."""
    text = ANSI_ESCAPE_RE.sub("", text).strip()
    if not text:
        return []
    for idx, ch in enumerate(text):
        if ch in "[{":
            try:
                return json.loads(text[idx:])
            except json.JSONDecodeError:
                continue
    return []


class LocationController:
    """Manages active simulated location and optional keep-alive loop."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.active_wgs84: tuple[float, float] | None = None
        self.active_gcj02: tuple[float, float] | None = None
        self.active_udid: str = ""
        self.keep_alive: bool = False
        self.last_updated: float | None = None
        self.last_error: str = ""
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "active": self.active_wgs84 is not None,
                "wgs84": (
                    {"lat": round(self.active_wgs84[0], 6), "lon": round(self.active_wgs84[1], 6)}
                    if self.active_wgs84
                    else None
                ),
                "gcj02": (
                    {"lat": round(self.active_gcj02[0], 6), "lon": round(self.active_gcj02[1], 6)}
                    if self.active_gcj02
                    else None
                ),
                "udid": self.active_udid,
                "keep_alive": self.keep_alive,
                "last_updated": self.last_updated,
                "last_error": self.last_error,
            }

    def _apply_once(self, wgs_lat: float, wgs_lon: float, udid: str) -> tuple[bool, str]:
        tunneld_ok, _ = check_tunneld()
        lat_str = f"{wgs_lat:.6f}"
        lon_str = f"{wgs_lon:.6f}"

        cmd = ["developer", "dvt", "simulate-location", "set"]
        if tunneld_ok:
            cmd.extend(["--tunnel", udid if udid else ""])
        elif udid:
            cmd.extend(["--udid", udid])
        cmd.extend(["--", lat_str, lon_str])

        ok, out, err = run_pmd3(cmd, timeout=25)
        if ok:
            return True, out or "定位修改成功"

        # If direct mode failed and tunneld wasn't running, provide clear guidance.
        combined = (err or out or "未知错误").strip()
        if not tunneld_ok and ("tunnel" in combined.lower() or "rsd" in combined.lower() or "connect" in combined.lower()):
            combined += "\n提示：iOS 17/26/27 需要先点击上方「启动隧道服务 (管理员)」后再修改定位。"
        return False, combined

    def set_location(
        self,
        lat: float,
        lon: float,
        coord_type: str = "gcj02",
        udid: str = "",
        keep_alive: bool = True,
    ) -> tuple[bool, str, dict[str, Any]]:
        if not has_pymobiledevice3():
            return False, "未安装 pymobiledevice3，请先运行 start.bat 或执行 pip install pymobiledevice3。", self.get_state()

        if coord_type == "gcj02":
            wgs_lat, wgs_lon = gcj02_to_wgs84(lat, lon)
            gcj_lat, gcj_lon = lat, lon
        else:
            wgs_lat, wgs_lon = lat, lon
            gcj_lat, gcj_lon = wgs84_to_gcj02(lat, lon)

        ok, msg = self._apply_once(wgs_lat, wgs_lon, udid)
        if not ok:
            with self._lock:
                self.last_error = msg
            return False, msg, self.get_state()

        with self._lock:
            self.active_wgs84 = (wgs_lat, wgs_lon)
            self.active_gcj02 = (gcj_lat, gcj_lon)
            self.active_udid = udid
            self.keep_alive = keep_alive
            self.last_updated = time.time()
            self.last_error = ""

        self._restart_keep_alive_if_needed()
        return True, msg, self.get_state()

    def clear_location(self, udid: str = "") -> tuple[bool, str, dict[str, Any]]:
        self._stop_keep_alive()
        if not has_pymobiledevice3():
            return False, "未安装 pymobiledevice3。", self.get_state()

        target_udid = udid or self.active_udid
        tunneld_ok, _ = check_tunneld()
        cmd = ["developer", "dvt", "simulate-location", "clear"]
        if tunneld_ok:
            cmd.extend(["--tunnel", target_udid if target_udid else ""])
        elif target_udid:
            cmd.extend(["--udid", target_udid])

        ok, out, err = run_pmd3(cmd, timeout=20)
        with self._lock:
            self.active_wgs84 = None
            self.active_gcj02 = None
            self.keep_alive = False
            self.last_updated = time.time()
            self.last_error = "" if ok else (err or out)

        if ok:
            return True, "已恢复真实定位", self.get_state()
        return False, (err or out or "恢复定位失败"), self.get_state()

    def _stop_keep_alive(self) -> None:
        self._stop_event.set()
        self._thread = None

    def _restart_keep_alive_if_needed(self) -> None:
        self._stop_event.set()
        with self._lock:
            should_run = self.keep_alive and self.active_wgs84 is not None
        if not should_run:
            return
        self._stop_event = threading.Event()
        stop_ev = self._stop_event

        def worker() -> None:
            while not stop_ev.wait(30.0):
                with self._lock:
                    if not self.keep_alive or self.active_wgs84 is None:
                        return
                    wgs_lat, wgs_lon = self.active_wgs84
                    udid = self.active_udid
                ok, msg = self._apply_once(wgs_lat, wgs_lon, udid)
                with self._lock:
                    if ok:
                        self.last_updated = time.time()
                        self.last_error = ""
                    else:
                        self.last_error = f"保活刷新失败: {msg}"

        self._thread = threading.Thread(target=worker, daemon=True)
        self._thread.start()


CONTROLLER = LocationController()


def start_tunneld_elevated() -> tuple[bool, str]:
    """Launch pymobiledevice3 remote tunneld with Administrator privileges on Windows."""
    tunneld_ok, _ = check_tunneld()
    if tunneld_ok:
        return True, "隧道服务 (tunneld) 已在运行中。"
    if not has_pymobiledevice3():
        return False, "未安装 pymobiledevice3，无法启动隧道服务。"

    if os.name == "nt":
        if is_admin():
            subprocess.Popen(
                [sys.executable, "-m", "pymobiledevice3", "remote", "tunneld"],
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
            return True, "已在新窗口启动隧道服务 (tunneld)，请等待 3~5 秒后刷新状态。"
        else:
            params = f'-m pymobiledevice3 remote tunneld'
            ret = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", sys.executable, params, str(BASE_DIR), 1
            )
            if ret > 32:
                return True, "已请求管理员权限启动隧道服务 (tunneld)，请在弹出的 UAC 窗口中点击「是」，等待几秒后刷新状态。"
            return False, f"请求管理员权限被取消或失败 (错误码: {ret})。"
    else:
        return False, "当前非 Windows 系统，请在终端手动运行: sudo python3 -m pymobiledevice3 remote tunneld"


class RequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        # Keep console output clean
        return

    def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            index_file = STATIC_DIR / "index.html"
            if not index_file.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "index.html not found")
                return
            content = index_file.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return

        if path == "/api/status":
            tunneld_ok, tunnels = check_tunneld()
            self._send_json(
                {
                    "ok": True,
                    "pymobiledevice3_installed": has_pymobiledevice3(),
                    "is_admin": is_admin(),
                    "tunneld_running": tunneld_ok,
                    "tunnels": tunnels,
                    "simulation": CONTROLLER.get_state(),
                }
            )
            return

        if path == "/api/devices":
            if not has_pymobiledevice3():
                self._send_json(
                    {
                        "ok": False,
                        "devices": [],
                        "error": "未安装 pymobiledevice3，请先运行 start.bat 安装依赖。",
                    }
                )
                return
            ok, out, err = run_pmd3(["usbmux", "list"], timeout=15)
            if not ok:
                self._send_json(
                    {
                        "ok": False,
                        "devices": [],
                        "error": err or out or "获取设备列表失败，请确认已安装 iTunes/Apple Devices 驱动并连接 iPhone。",
                    }
                )
                return
            raw_devices = parse_json_from_output(out)
            devices = []
            if isinstance(raw_devices, list):
                for item in raw_devices:
                    if not isinstance(item, dict):
                        continue
                    devices.append(
                        {
                            "udid": item.get("Identifier") or item.get("UniqueDeviceID") or "",
                            "name": item.get("DeviceName") or "iPhone",
                            "version": item.get("ProductVersion") or "未知版本",
                            "model": item.get("ProductType") or "",
                            "connection": item.get("ConnectionType") or "USB",
                        }
                    )
            self._send_json({"ok": True, "devices": devices})
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        data = self._read_json_body()

        if path == "/api/tunneld/start":
            ok, msg = start_tunneld_elevated()
            self._send_json({"ok": ok, "message": msg})
            return

        if path == "/api/developer-mode/reveal":
            if not has_pymobiledevice3():
                self._send_json({"ok": False, "message": "未安装 pymobiledevice3。"})
                return
            udid = str(data.get("udid") or "").strip()
            cmd = ["amfi", "reveal-developer-mode"]
            if udid:
                cmd.extend(["--udid", udid])
            ok, out, err = run_pmd3(cmd, timeout=25)
            self._send_json(
                {
                    "ok": ok,
                    "message": (
                        "已触发显示！现在打开手机「设置 → 隐私与安全性」，滑到最底部即可看到「开发者模式」，打开后按提示重启手机。"
                        if ok
                        else (err or out or "触发失败，请确认已安装 iTunes、解锁手机并点击「信任此电脑」。")
                    ),
                }
            )
            return

        if path == "/api/mount":
            if not has_pymobiledevice3():
                self._send_json({"ok": False, "message": "未安装 pymobiledevice3。"})
                return
            udid = str(data.get("udid") or "").strip()
            cmd = ["mounter", "auto-mount"]
            if udid:
                cmd.extend(["--udid", udid])
            ok, out, err = run_pmd3(cmd, timeout=60)
            self._send_json(
                {
                    "ok": ok,
                    "message": (out or "开发者镜像挂载成功") if ok else (err or out or "挂载失败"),
                }
            )
            return

        if path == "/api/convert":
            try:
                lat = float(data["lat"])
                lon = float(data["lon"])
                from_type = str(data.get("from", "gcj02")).lower()
                if from_type == "gcj02":
                    w_lat, w_lon = gcj02_to_wgs84(lat, lon)
                    g_lat, g_lon = lat, lon
                else:
                    w_lat, w_lon = lat, lon
                    g_lat, g_lon = wgs84_to_gcj02(lat, lon)
                self._send_json(
                    {
                        "ok": True,
                        "wgs84": {"lat": round(w_lat, 6), "lon": round(w_lon, 6)},
                        "gcj02": {"lat": round(g_lat, 6), "lon": round(g_lon, 6)},
                    }
                )
            except Exception as exc:
                self._send_json({"ok": False, "message": f"坐标格式错误: {exc}"}, status=400)
            return

        if path == "/api/location/set":
            try:
                lat = float(data["lat"])
                lon = float(data["lon"])
            except (KeyError, TypeError, ValueError):
                self._send_json({"ok": False, "message": "请输入有效的经纬度坐标。"}, status=400)
                return

            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                self._send_json({"ok": False, "message": "经纬度超出合法范围。"}, status=400)
                return

            coord_type = str(data.get("coord_type") or "gcj02").lower()
            udid = str(data.get("udid") or "").strip()
            keep_alive = bool(data.get("keep_alive", True))

            ok, msg, state = CONTROLLER.set_location(
                lat=lat,
                lon=lon,
                coord_type=coord_type,
                udid=udid,
                keep_alive=keep_alive,
            )
            self._send_json({"ok": ok, "message": msg, "simulation": state})
            return

        if path == "/api/location/clear":
            udid = str(data.get("udid") or "").strip()
            ok, msg, state = CONTROLLER.clear_location(udid=udid)
            self._send_json({"ok": ok, "message": msg, "simulation": state})
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")


def main() -> None:
    parser = argparse.ArgumentParser(description="iPhone 虚拟定位小工具")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), RequestHandler)
    url = f"http://{args.host}:{args.port}"
    print(f"[iPhone 定位小工具] 服务已启动: {url}")
    print("按 Ctrl+C 停止服务。")

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在停止服务...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
