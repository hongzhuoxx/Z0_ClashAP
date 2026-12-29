# Z0_ClashAP for M5Stack Cardputer Zero (`cardputer-zero`)

专为 **M5Stack Cardputer Zero**（Raspberry Pi CM0 / Debian 13 ARM64 / 320×170 ST7789v3 LCD / 46 键实体键盘）打造的 **Clash Meta (mihomo v1.19.36) + Wi-Fi AP 便携软路由** 一体化应用。

## 核心特性
- **原生 320×170 中文 LCD 界面**：直接渲染到 `/dev/fb0`（自动识别 RGB565 / RGB888 / XRGB8888），内置中文字库，适配实体键盘 `Z/C` 切页、`F/X` 上下、`Enter` 切换/确认、`Esc` 或 `Ctrl+Q` 退出（退出界面不影响后台代理与热点运行）。
- **三大功能页**：
  1. **总览**：一键开关 Clash Meta 代理（显示实时 ↑/↓ 速率）、一键开关 Wi-Fi 热点（显示 SSID 与已连设备数）、切换代理模式（规则 / 全局 / 直连）、查看 Web 管理页地址。
  2. **节点**：直连本地 mihomo API (`127.0.0.1:9090`)，支持按策略组切换节点（`G` 切组）与一键测速（`T` / `Space`）。
  3. **热点与配置**：查看热点名称/密码/IP/上行网卡，一键重载配置或更新订阅。
- **内置 TUN 透明代理 + 便携软路由**：自动合并用户订阅与 `tun` + `fake-ip DNS`（`0.0.0.0:1053` 避开 NetworkManager `dnsmasq` 53 端口冲突），Cardputer Zero 本机和连上热点的手机/电脑均自动走代理分流。
- **手机端 Web 管理页（`8088` 端口）**：在手机或电脑浏览器打开 `http://<Cardputer-IP>:8088`，可直接粘贴 Clash Meta 订阅链接、编辑 YAML、修改热点 SSID/密码、开关代理/热点及切换节点。

> 应用显示名已从 ClashAP 更名为 **Z0_ClashAP**。Debian 包名仍为 `clashap`，配置目录仍为 `/etc/clashap/`，直接安装新版即可原地升级，并保留已保存的订阅和现有服务。

## 安装方式（Cardputer Zero）
### 方式一：Type-C ADB 直连安装
1. 在 Cardputer Zero 打开 `Settings → Developer → ADB`，将左侧 `USB Switch` 拨到 **Slave**，右侧 USB-C2 连 Mac。
2. 在 Mac 终端运行：
```bash
~/GrokBot/pocketrf/platform-tools/adb push ~/GrokBot/cardputer-clash-ap/clashap_0.1.4_arm64.deb /tmp/
~/GrokBot/pocketrf/platform-tools/adb shell "sudo dpkg -i /tmp/clashap_0.1.4_arm64.deb && sudo apt-get -f install -y && rm -f /tmp/clashap_0.1.4_arm64.deb"
```

### 方式二：局域网 SSH 安装
```bash
scp ~/GrokBot/cardputer-clash-ap/clashap_0.1.4_arm64.deb pi@<Cardputer-IP>:/tmp/
ssh pi@<Cardputer-IP> "sudo dpkg -i /tmp/clashap_0.1.4_arm64.deb && rm -f /tmp/clashap_0.1.4_arm64.deb"
```

## 日常使用
1. 从 **APPLaunch** 打开 **Z0_ClashAP**。
2. 手机或电脑浏览器访问 `http://<Cardputer-IP>:8088`（如已开热点则为 `http://10.42.0.1:8088`），粘贴 Clash Meta 订阅链接并点击 **下载并应用订阅**。
3. **本机科学上网**：在「总览」页开启 `Clash Meta 代理` 即可。
4. **便携软路由（有线进 → 代理 → 热点出）**：将左侧 `USB Switch` 拨到 **Host** 并插上网线，在「总览」页同时开启 `Clash Meta 代理` 和 `Wi-Fi 热点 (AP)`（默认热点名 `CardputerAP`，默认密码 `cardputer`）。

## 查看本机 IP 与已连接设备（v0.1.1）
- 小屏「1 总览」底部一行显示本机 IP（网口 / Wi-Fi / 热点）和已连设备数；「3 设备」页上方显示本机各网卡 IP，下方列出已连接热点设备的 IP + 主机名（无主机名时显示 MAC 后三段），F/X 滚动，R 刷新，每几秒自动刷新。数字键 1~4 可直接切页。
- 手机/电脑网页 http://<本机IP>:8088 新增「本机 IP 与已连接热点设备」卡片（IP / 主机名 / MAC）。
- 命令行：sudo clashap-ctl ips。
