# Z0_ClashAP 上架 Cardputer Zero 商店：store-nonroot 分支说明

本分支 `store-nonroot` 提供 **v0.1.10 非 root 版本**，用于通过官方商店的自动校验。日常使用的 root 版本仍保留在 `cardputer-zero` 分支（v0.1.11），互不影响。

## 相对 v0.1.4 的权限改动

| 之前被拒的规则 | v0.1.5 的处理 |
|---|---|
| 不允许打包 `/etc/sudoers.d/clashap` | 已删除该文件 |
| 维护者脚本不能出现 `/etc/sudoers` | `postinst` 中相关行已删除 |
| systemd 服务必须写非 root `User=` | 两个服务均为 `User=clashap`、`Group=clashap` |

实现方式参考了商店已上架的 Card HY2：专用系统用户 + `AmbientCapabilities`，界面不经 sudo 直接启动，本地控制通道用 `SO_PEERCRED` 校验调用者。

- `clashap-mihomo.service` 运行 `clashap-ctl supervise`，由它以子进程方式启动 mihomo，子进程继承 `CAP_NET_ADMIN CAP_NET_BIND_SERVICE CAP_NET_RAW`。
- 机身界面、网页 `:8088`、`clashap-ctl` 通过 `/run/clashap/control.sock` 开关代理和热点。
- 安装脚本创建 `/etc/polkit-1/rules.d/49-clashap.rules`，只允许用户 `clashap` 调用 NetworkManager 的热点操作。该文件不在 deb 的文件列表里，由 postinst 生成，卸载时删除。
- 桌面用户（uid 1000）通过 ACL 读写 `/etc/clashap`，以便离线查看节点和切换模式。

## 商店素材

- 图标：`assets/store_icon_256.png`（翡翠绿 + 暖金，区别于 v0.1.4 的青紫配色）
- 截图：`assets/screenshots/` 下 4 张
- 元数据：`app-builder.json`，版本 `0.1.10`
- 许可证：`GPL-3.0-only`

## 提交

1. 打开 https://dev.cardputer.cc/ ，用 GitHub 登录。
2. 上传 `clashap_0.1.10_arm64.deb`，确认网页本地检查通过。
3. 首次上架需要在 PR 评论区附真机运行视频。
