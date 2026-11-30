# iPhone Location Simulator (iOS 17–27+ Web 工具)

一个零前端构建依赖、开箱即用的 **Windows 本地可视化 iPhone GPS 定位模拟工具**，基于 [`pymobiledevice3`](https://github.com/doronz88/pymobiledevice3) 封装，支持 **iOS 17 / 18 / 26 / 27+**（已在 **iPhone 16 Pro Max · iOS 27.3** 实测通过），适用于地理位置相关功能的开发与测试。

> **Lightweight local Web UI for simulating iPhone GPS location on Windows (iOS 17–27+)**, featuring Gaode/OpenStreetMap dual map layers, automatic GCJ-02 ↔ WGS-84 coordinate conversion, one-click Developer Mode reveal, and lock-screen keep-alive.

---

## 核心功能

- **完整适配 iOS 17~27+ 隧道机制**：网页内一键以管理员权限（UAC）启动 `pymobiledevice3 remote tunneld` 隧道服务，并实时显示隧道与设备连接状态。
- **新手友好的一键引导**：
  - **一键显示「开发者模式」**：内置 `amfi reveal-developer-mode`，解决 iPhone 设置里默认找不到「开发者模式」的问题。
  - **一键挂载开发者镜像**：内置 `mounter auto-mount`，自动下载并挂载对应 iOS 版本的 Developer Disk Image。
- **双地图底图 + 自动坐标纠偏**：
  - 支持 **高德地图（GCJ-02，国内推荐）** 与 **OpenStreetMap（WGS-84，海外）** 一键切换。
  - 在国内地图选点时自动将 GCJ-02 高精度转换为标准 GPS（WGS-84）写入手机，避免几百米偏移。
- **锁屏防重置保活**：针对 iOS 17+ 锁屏约 100 秒休眠后中断定位模拟的问题，支持每 30 秒自动续期。
- **极简架构、零外部 Web 框架依赖**：后端仅使用 Python 标准库 `http.server`（`ThreadingHTTPServer`），前端为单文件 HTML + Leaflet。
- **实用交互**：支持地名搜索、直接粘贴经纬度、拖拽标点、本地收藏常用地点、一键恢复真实定位。

---

## 项目结构

```text
iphone-location-simulator/
├── server.py          # Python 本地 HTTP 后端、pymobiledevice3 调度与保活线程
├── coords.py          # WGS-84 <-> GCJ-02 高精度迭代坐标转换模块
├── launcher.py        # 跨编码启动器（自动建 .venv、安装依赖并启动服务）
├── start.bat          # Windows 一键启动脚本（纯 ASCII，避免中文编码闪退）
├── requirements.txt   # 核心依赖（仅 pymobiledevice3）
├── LICENSE            # MIT 开源协议
└── static/
    └── index.html     # 单页响应式可视化地图界面（Leaflet）
```

---

## 环境准备

1. **Windows 10 / 11** + **Python 3.10+**（建议标准 CPython，安装时勾选 `Add Python to PATH`）
2. **Apple USB 驱动**：安装 [iTunes (Windows 64-bit)](https://www.apple.com/itunes/download/win64) 或 Microsoft Store 中的 **Apple 设备（Apple Devices）**
3. **iPhone（iOS 17~27+）**：使用支持数据传输的 USB 数据线连接电脑

---

## 详细使用步骤

### 第 1 步：下载并启动工具
```bash
git clone https://github.com/<your-username>/iphone-location-simulator.git
cd iphone-location-simulator
```
双击运行 **`start.bat`**（或在终端执行 `python launcher.py`）：
- 首次运行会自动创建 `.venv` 虚拟环境并安装 `pymobiledevice3`（若官方 PyPI 源较慢会自动切换清华镜像源）。
- 启动后会自动在浏览器打开 `http://127.0.0.1:8765`。

### 第 2 步：连接 iPhone 并开启「开发者模式」（仅首次需要）
1. 用数据线将 iPhone 连接电脑，**解锁手机**，如果弹出「要信任此电脑吗？」点击 **信任** 并输入锁屏密码。
2. 在网页左侧点击 **「扫描 USB」** 确认识别到你的 iPhone。
3. 点击 **「显示开发者模式」** 按钮。
4. 打开手机 **设置 → 隐私与安全性**，滑到**最底部**进入 **「开发者模式」**，打开开关并按提示重启手机；重启解锁后在弹窗点「打开」并输密码。

### 第 3 步：启动隧道并修改定位
1. 手机重启解锁后，在网页左侧点击 **「启动隧道服务 (需管理员)」**，在 Windows 弹出的 UAC 窗口点 **「是」**（保持弹出的隧道黑框运行）。
2. 等待 3~5 秒点 **「刷新」**，确认隧道状态变为 **运行中**。
3. 在右侧地图上搜索地名或点击目标位置，点击 **「修改手机定位」** 即可生效！

### 第 4 步：使用完毕恢复真实定位
- 点击网页中的 **「恢复真实定位」**（或直接**重启 iPhone**）即可立即恢复真实 GPS。
- 手机的 **「开发者模式」** 不需要必须关闭，对日常使用、续航和系统更新均无影响；如需关闭可在 **设置 → 隐私与安全性 → 开发者模式** 中随时关闭。

---

## 常见问题与解决方案（踩坑指南）

### 1. 提示 `Failed to connect to usbmuxd socket`
- **原因**：电脑未安装或未启动 `Apple Mobile Device Service` 服务。
- **解决**：安装 **iTunes**（或微软商店的「Apple 设备」）。安装完成后，**务必把数据线拔下重新插一次**，让 Windows 重新加载苹果 USB 驱动。

### 2. 手机「设置 → 隐私与安全性」里找不到「开发者模式」
- **原因**：苹果默认会隐藏「开发者模式」入口，直到电脑发送过开发触发指令后才会显示。
- **解决**：确保 iPhone 已连上电脑并被识别，直接点击本工具网页左侧的 **「显示开发者模式」** 按钮（底层执行 `pymobiledevice3 amfi reveal-developer-mode`），然后重新进入手机 **设置 → 隐私与安全性** 滑到最底部即可看到。

### 3. 插上数据线后手机没有弹出「信任此电脑」
- **原因**：可能是以前配对过已经自动信任；或者使用了仅支持充电的数据线。
- **解决**：先点网页上的 **「扫描 USB」**，如果能看到设备说明已经配对成功无需再点信任；如果仍检测不到，请更换原装或支持数据传输的数据线，并检查 Windows 服务中 `Apple Mobile Device Service` 是否处于「正在运行」状态。

### 4. 修改定位时提示找不到 DVT 服务或 Developer Disk Image
- **原因**：当前 iOS 版本的开发者磁盘镜像尚未挂载。
- **解决**：点击网页左侧的 **「挂载开发者镜像」** 按钮（首次挂载需要联网自动下载对应 iOS 版本的镜像），提示挂载成功后再点击「修改手机定位」。

### 5. 定位修改成功后，锁屏过一会儿又变回真实位置
- **原因**：iOS 17+ 在锁屏约 100 秒进入深度休眠后会自动断开当前的 DVT 模拟定位会话。
- **解决**：勾选网页中的 **「锁屏防重置保活（每 30 秒自动续期）」**，并保持本工具网页服务和隧道窗口处于开启状态。

### 6. 在国内地图选点后，手机里显示的位置偏移了几百米
- **原因**：国内地图（高德/腾讯/苹果中国地图）使用 **GCJ-02（火星坐标系）**，而 iOS 底层 GPS 接收的是 **WGS-84**。
- **解决**：本工具已内置高精度迭代转换算法（`coords.py`）。在国内选点时请保持右下角为 **「高德地图 (国内)」** 且坐标类型为 **GCJ-02**，工具会自动转换为 WGS-84 再写入手机；在海外选点请切换为 **OpenStreetMap (海外)**。

### 7. 双击 `start.bat` 闪退或 `pip` 安装极慢
- **解决**：
  - 请确认系统已安装 Python 3.10+ 且加入环境变量（命令行运行 `python --version` 有输出）。
  - 如遇 `pip` 网络慢，可手动执行：
    ```powershell
    .venv\Scripts\python.exe -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple pymobiledevice3
    ```

---

## 免责声明

本项目仅用于 iOS 应用开发、定位功能测试及技术学习研究。请严格遵守当地法律法规及各平台服务条款，切勿用于任何违规或不当用途。

## License

[MIT License](LICENSE)
