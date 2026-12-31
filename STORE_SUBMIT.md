# Z0_ClashAP 上架 Cardputer Zero 商店：准备情况与提交说明

> 目前只是**准备好材料，尚未提交**。而且当前的 `clashap_0.1.11_arm64.deb` **还不能通过商店的自动校验**（原因见下文），所以先不要提交。

## 已准备好的材料

| 文件 | 说明 |
|---|---|
| `app-builder.json` | 商店元数据，按官方 `APP_BUILDER_JSON.md` 格式编写 |
| `assets/store_icon_256.png` | 256×256 商店图标 |
| `assets/screenshots/preview_dashboard.png` 等 4 张 | 320×170 截图（总览 / 节点 / 设备 / 配置） |
| `LICENSE` | GPL-3.0-only，附 mihomo、meta-rules-dat、Droid 字体的署名 |
| `scripts/gen_store_icon.py` | 重新生成商店图标的脚本 |

## 可直接复制的商店字段

- 包名 `package_name`：`clashap`（截至 2026-12-29 检查，官方商店中未被占用）。应用已更名为 **Z0_ClashAP**，但 Debian 包名仍保持 `clashap`，配置目录仍为 `/etc/clashap/`，以便从旧版原地升级并保留订阅和服务
- 应用名 `app_name` / 标题：`Z0_ClashAP`（未被占用）
- 一句话简介 `summary`：`Z0_ClashAP：Clash Meta 代理 + Wi-Fi 热点，本机科学上网，热点设备自动走代理`
- 分类 `categories`：`System Tools`、`Radio & Comms`
- 许可证 `license`：`GPL-3.0-only`
- 分享码 `share_code`：`CLAP`（未被占用；备选 `CAP0`、`CAPZ` 也未被占用）
- 权限 `permissions`：`network = true`、`background_service = true`，其余 5 项为 `false`
- 图标：`assets/store_icon_256.png`
- 截图：`assets/screenshots/` 下的 4 张
- 作者显示名 `author.display_name`：`卓哥`（可以改成你喜欢的名字）

## 需要你自己填写的字段

1. `store.author.github`：你的 GitHub 用户名。用网页 https://dev.cardputer.cc/ 或 `czdev publish` 提交时，会自动填成当前登录的 GitHub 账号，所以这一项可以不手填。
2. `store.source_repo`：源码仓库地址，例如 `https://github.com/<你的用户名>/cardputer-clash-ap`。这一项是建议填写，不填也能通过校验，但会收到一条提示。如果仓库里有订阅链接等个人信息，请不要公开。

## 本地校验结果（使用官方脚本）

- 商店元数据 `store_meta_policy.py`（含全商店分享码/标题唯一性检查）：**通过**，只有一条建议：补充 source_repo。
- 安装路径 `install_path_policy.py`：**不通过**
  - `etc/sudoers.d/clashap`：etc/ 下只能放与包名 clashap 相关的配置，sudoers.d 不符合。
- 维护者脚本检查：**不通过**
  - `postinst` 里有 `/etc/sudoers.d/clashap` 这一行，命中了“维护者脚本中出现 /etc/sudoers”的危险模式。
- 禁止以 root 运行的服务：**不通过**
  - `clashap-mihomo.service` 和 `clashap-web.service` 的 [Service] 段都没有 `User=<非 root 用户>`，官方文档明确写着“应用不允许以 root 运行”，否则发布会被拒。
- 其他检查均通过：架构 arm64、包含 APPLaunch 的 .desktop、没有 setuid/setgid 文件、没有设备文件、文件名符合 `clashap_0.1.4_arm64.deb` 格式、Maintainer 不是模板占位值。
- 体积：20,200,724 字节（约 19.3 MiB）。网页上传默认上限 80 MB，命令行上限 2 GiB，**体积没有问题**。

## 为什么暂不修改权限设计

这三项不通过都和 root 权限有关，而 Z0_ClashAP 现在能正常工作，正是靠这些 root 权限：

- APPLaunch 通过 `sudo -n` 以 root 身份启动界面，这样才能写 `/dev/fb0`、读键盘、开关代理和热点。
- mihomo 的 TUN 透明代理需要管理员权限来创建虚拟网卡、修改路由。
- 网页服务要执行 `systemctl`、`nmcli`、`iptables` 来开关代理和热点。

如果只是把 sudoers 文件和 root 服务删掉或改成普通用户，商店校验能过，但设备上的功能很可能失效。要合规，需要重新设计权限方案（例如让服务以专用用户运行并授予网络 capability，再确认普通用户能否通过 polkit 调用 NetworkManager 和 systemd），然后在真机上完整测试。这会改变目前运行顺畅的版本，v0.1.4 只更新了应用名称、图标和界面，保留了原有的权限设计，因此以上三项商店限制仍然存在。

另外，即使自动校验通过，代理/翻墙类工具在首次上架的人工审核中也可能因为合规原因被拒；首次发布还需要在 PR 评论区附上真机运行的演示视频。

## 以后提交的步骤（等权限问题解决后再做）

1. 打开 https://dev.cardputer.cc/，用 GitHub 登录。
2. 把新的 `clashap_<版本>_arm64.deb` 拖进去，等待网页本地检查。
3. 按上表填写商店信息，上传图标和 4 张截图。
4. 提交后会自动生成上架 PR；首次发布需要附演示视频，等待维护者审核。
5. 或者用命令行：在项目目录运行 `czdev publish --deb clashap_<版本>_arm64.deb`。
