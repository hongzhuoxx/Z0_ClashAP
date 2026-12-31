<p align="center">
  <img src="assets/store_icon_256.png" width="128" height="128" alt="Z0_ClashAP Icon" />
</p>

<h1 align="center">Z0_ClashAP</h1>

<p align="center">
  专为 <strong>M5Stack Cardputer Zero</strong> 打造的 Clash Meta (mihomo) + Wi-Fi 热点便携软路由一体化应用<br />
  <em>All-in-one Clash Meta (mihomo) transparent proxy &amp; Wi-Fi AP hotspot manager for M5Stack Cardputer Zero (320×170 LCD)</em>
</p>

---

> **分支说明**：`cardputer-zero` 分支是日常使用的 v0.1.11（后台服务以 root 运行）。本分支 `store-nonroot` 是面向 Cardputer Zero 官方商店的 **v0.1.10 非 root 版本**：
>
> - 不再安装 `/etc/sudoers.d/clashap`，桌面入口不再通过 `sudo -n` 启动，APPLaunch 以桌面普通用户直接运行界面；
> - `clashap-mihomo.service` 与 `clashap-web.service` 都以专用系统用户 `clashap` 运行；
> - `clashap-mihomo.service` 是非 root 控制守护进程，通过 `AmbientCapabilities=CAP_NET_ADMIN CAP_NET_BIND_SERVICE CAP_NET_RAW` 启动 mihomo 子进程，TUN、自动路由和 fake-ip DNS 继续可用；
> - 机身界面、网页端和 `clashap-ctl` 通过 `/run/clashap/control.sock` 请求守护进程开关代理和热点，连接方身份由 `SO_PEERCRED` 校验；
> - 安装时写入 `/etc/polkit-1/rules.d/49-clashap.rules`，允许 `clashap` 用户通过 NetworkManager 开关热点；卸载时删除该规则；
> - 从 0.1.4 升级会保留 `/etc/clashap/settings.json`、`user_config.yaml`（订阅）以及升级前代理的开关状态；
> - 图标改为翡翠绿 + 暖金色，便于和 v0.1.4 区分。

## 界面预览 / Screenshots

| 总览 (Dashboard) | 节点选择与测速 (Nodes) |
| :---: | :---: |
| ![总览](assets/screenshots/preview_dashboard.png) | ![节点](assets/screenshots/preview_nodes.png) |
| **本机与已连设备 IP (Devices)** | **热点与配置 (Config)** |
| ![设备](assets/screenshots/preview_devices.png) | ![配置](assets/screenshots/preview_config.png) |

## 核心特性 / Features

- **原生 320×170 中英文小屏 UI**：直接渲染至 `/dev/fb0`（自动适配 RGB565 / RGB888 / XRGB8888），内置中文字库，专为 Cardputer Zero 46 键实体键盘优化。
- **前后台完全分离**：通过 `systemd` 托管 `clashap-mihomo.service` 和 `clashap-web.service`，由 `NetworkManager` 管理热点。在 APPLaunch 中打开应用配置完毕后直接按 `Esc` 退出，**代理和热点继续在后台稳定运行**。
- **四大功能页**：
  1. **总览**：一键开关 Clash Meta 代理（实时 ↑/↓ 速率）、一键开关 Wi-Fi 热点、切换代理模式（规则 / 全局 / 直连），底部显示本机 IP 与已连设备数。
  2. **节点**：直连本地 `mihomo` 控制接口（`127.0.0.1:9090`），列出全部策略组（手动选择 / 自动选择 / 故障转移 / GLOBAL），支持切组、切节点与延迟测速。
  3. **设备**：实时查看本机各网卡 IP（网口 / Wi-Fi / 热点）及已连入热点的终端列表（IP + 主机名 / MAC）。
  4. **配置**：查看热点 SSID、密码、热点 IP 与上行网卡，一键重载配置或更新订阅。
- **单包开箱即用**：内置 `mihomo v1.19.36` (linux-arm64) 核心与离线 `geoip.metadb` / `geosite.dat` 数据库，无外网环境下也能正常加载 `GEOIP` / `GEOSITE` 规则；合并配置时完整保留订阅原生的 `dns`（含 `proxy-server-nameserver` 等字段），并兼容 Clash YAML、Base64 与常见节点链接列表。
- **手机/电脑中英文网页管理端（端口 `8088`）**：免在掌机小键盘输入长链接，浏览器打开 `http://<Cardputer-IP>:8088`（连热点时为 `http://10.42.0.1:8088`）即可粘贴订阅、切换节点与测速、修改热点 SSID/密码、查看已连设备 IP。

> **升级说明**：应用显示名称为 `Z0_ClashAP`，Debian 底层包名保持为 `clashap`、配置目录保持为 `/etc/clashap/`，直接安装新版 `.deb` 即可原地无损升级，保留已保存的订阅与设置。

## 按键说明 / Keybindings

| 按键 | 功能 |
| :--- | :--- |
| `1` – `4` 或 `Z` / `C` | 切换页面（总览 / 节点 / 设备 / 配置） |
| `F` / `X`（或方向键 ↑ / ↓） | 上下移动选项 / 滚动列表 |
| `Enter` | 开关代理或热点 / 切换选中节点 / 启动代理 |
| `G` | 节点页切换策略组 |
| `T` 或 `Space` | 节点页测试延迟 |
| `R` | 设备页手动刷新 IP 与已连设备列表 |
| `L` | 切换中文 / English（任意页面） |
| `Esc` 或 `Ctrl+Q` | 退出界面（后台代理与热点继续运行） |

## 中英文设置 / Language

- **首次启动**：如果还没有保存语言，Z0_ClashAP 会先显示“选择语言 / Choose language”。用 **F / X**、**Z / C** 或方向键选择 **中文** 或 **English**，按 **Enter** 确认并进入主界面。此时按 **Esc** 会暂时使用中文进入主界面，但不保存选择，下次启动仍会询问；按 **Ctrl+Q** 可直接退出界面。网页管理端在尚未选择语言时打开，也会显示同样的选择。
- **机身切换**：在任意页面按 **L**；或打开 **4 配置**（**4 Config**），选择 **语言**（**Language**）并按 **Enter**。
- **网页切换**：点击网页管理端右上角的语言切换按钮。
- **保存与同步**：选择保存在 **/etc/clashap/language.json**，机身界面与网页端自动同步，重启和升级后仍保留。已保存语言的用户不会再看到首次选择界面。
- **不翻译的内容**：订阅中的节点名称、策略组名称、自定义热点名称（SSID）和密码保持原样。
- **重置**：退出应用界面后，在设备上运行 **sudo rm /etc/clashap/language.json**，再打开应用或刷新网页，即可重新选择语言。这不会删除订阅和热点设置。

On first launch, if no language has been saved, Z0_ClashAP shows **选择语言 / Choose language**. Use **F/X**, **Z/C** or the arrow keys to select **中文** or **English**, then press **Enter**. Pressing **Esc** uses Chinese for the current session without saving, so the picker appears again next time; **Ctrl+Q** exits the interface. The web UI shows the same choice if opened before a language has been selected.

To change the language later, press **L** on any device screen, select **Language** on the **4 Config** tab and press **Enter**, or use the language button in the top-right corner of the web UI. The choice is stored in **/etc/clashap/language.json** and synchronized between the device and the web UI. Subscription node and group names, custom hotspot SSIDs, and passwords are not translated. To reset, delete that file with **sudo rm /etc/clashap/language.json** and reopen the app or refresh the web page.

## 安装方式 / Installation

从 [Releases](https://github.com/hongzhuoxx/Z0_ClashAP/releases) 下载最新的 `clashap_<version>_arm64.deb`：

### 方式一：Type-C ADB 直连安装
1. 在 Cardputer Zero 开启 `Settings → Developer → ADB`，将左侧 `USB Switch` 拨至 **Slave**，用右侧 Type-C 口连接电脑。
2. 在电脑终端执行：
```bash
adb push clashap_0.1.10_arm64.deb /tmp/
adb shell "sudo dpkg -i /tmp/clashap_0.1.10_arm64.deb && sudo apt-get -f install -y && rm -f /tmp/clashap_0.1.10_arm64.deb"
```

### 方式二：局域网 SSH 安装
```bash
scp clashap_0.1.10_arm64.deb <user>@<Cardputer-IP>:/tmp/
ssh <user>@<Cardputer-IP> "sudo dpkg -i /tmp/clashap_0.1.10_arm64.deb && sudo apt-get -f install -y && rm -f /tmp/clashap_0.1.10_arm64.deb"
```

## 快速上手 / Quick Start

1. 在 Cardputer Zero 的 **APPLaunch** 中打开 **Z0_ClashAP**。
2. 在同一局域网的手机或电脑浏览器中打开 `http://<Cardputer-IP>:8088`，粘贴你的 Clash Meta 订阅链接并点击**下载并应用订阅**。
3. **本机科学上网（Wi-Fi 上网）**：在「总览」页开启 `Clash Meta 代理` 即可（内置单 Wi-Fi 芯片联网时请勿同时开启热点）。
4. **便携软路由（有线进 → 代理 → 热点出）**：
   - 将左侧 `USB Switch` 拨至 **Host** 并插上网线；
   - 在「总览」页同时开启 `Clash Meta 代理` 与 `Wi-Fi 热点 (AP)`（默认 SSID：`CardputerAP`，默认密码：`cardputer`，可在网页端修改）；
   - 手机或电脑连接该热点即可自动走 Clash Meta 分流，并可通过 `http://10.42.0.1:8088` 随时切换节点。

### 命令行辅助工具
```bash
clashap-ctl status   # 查看代理、热点与当前 IP 状态
clashap-ctl ips      # 查看本机 IP 与已连接热点设备
clashap-ctl nodes    # 查看策略组与节点列表
```

## 从源码打包 / Build from Source

提前将 `mihomo` (linux-arm64) 放入 `vendor/mihomo`，将 `geoip.metadb` 与 `geosite.dat` 放入 `vendor/geodata/`，然后执行：

```bash
./scripts/build-deb.sh
```

## 开源协议与致谢 / License & Credits

本项目遵循 [GPL-3.0-only](LICENSE) 协议开源。

- 代理核心：[MetaCubeX/mihomo](https://github.com/MetaCubeX/mihomo) (`GPL-3.0-only`)
- 地理规则数据：[MetaCubeX/meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat)
- 中文字体：Droid Sans Fallback (`Apache-2.0`)
