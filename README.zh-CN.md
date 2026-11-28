# pokeldn 中文增强版（社区分支）

> **English:** A community-maintained Chinese fork of [Decryptu/pokeldn](https://github.com/Decryptu/pokeldn),
> the ESP32-based local-wireless toolkit for Pokémon on Nintendo Switch. It keeps upstream's protocols
> and adds a built-in Simplified/Traditional Chinese pack, an in-app update channel, and a set of
> convenience features listed below. Not affiliated with Nintendo, Game Freak or The Pokémon Company.
> Licensed under AGPLv3, like upstream.

本仓库是 [Decryptu/pokeldn](https://github.com/Decryptu/pokeldn) 的社区分支（fork），由 FrozenGEE 维护。
它保留原版全部功能，并针对中文玩家补了界面汉化、应用内更新和一批便利功能。**这不是官方版本**，
一切功劳先归于原版作者；我们已经尽量把改动集中在 `pokeldn_mod/` 与少量文件里，方便跟随上游更新。

## 这是什么

pokeldn 通过一块 ESP32（或兼容的 ESP32-S3/C3/C6）板子，用电脑或手机的 USB/蓝牙与 Switch 的
**本地无线（LDN/Pia）** 通信，实现宝可梦的构建、交换、神秘礼物发送、团体战等——**不修改主机、
不需要破解**。桌面端支持 Windows / macOS / Linux，安卓支持手机 USB 直连板子。

支持的游戏（以当前 PKHeX 数据库为准）：火红/叶绿、红宝石/蓝宝石/绿宝石、Let's Go 皮卡丘/伊布、
剑/盾（含极巨大冒险）、晶灿钻石/明亮珍珠、传说 阿尔宙斯、朱/紫（含太晶团体战与活动坑）、
传说 Z-A。

## 下载与更新

- **Windows / 安卓安装包**：见本仓库 Releases；也可用应用内更新通道：
  设置 → 更新 → **立即检查**（发现新版本会直接下载；电脑端校验 SHA-256 后原地升级并重启）。
- **安卓**：更新包是 **`pokeldn-android-arm64.apk`**（文件按「系统-架构」命名，与 Windows 的
  `pokeldn-windows-x64.zip` 一致）。应用内检查到新版本会用浏览器直接下载 APK，点开安装即可；
  手机应用的显示版本为 `0.66.12-zh`，规范版本号仍是 `0.66.12`。
- 首次安装请允许「安装未知来源应用」；APK 签名与旧版本一致，可直接覆盖升级。

## 相对原版的主要改动

> 完整清单（文件级）见 [docs/mod/upstream.md](docs/mod/upstream.md) 与 [docs/mod/README.md](docs/mod/README.md)。

- **内置简体/繁体中文语言包**（社区汉化），首次启动自动选中简体中文；可在设置里切换。
- **应用内更新通道**：默认读取我们自建的 OpenList 清单（GitHub 格式的 `latest.json`），
  按平台取各自的包，支持直接下载/原地升级。
- **搜索优先的下拉框**：种类、携带道具、活动坑奖励等大列表只有输入关键词才显示，手机上不再卡顿。
- **构建表单增强**：6V / 0攻 / 0速、蛋生开关、友好度与尺寸的最小/最大、按性格分配 EV、
  Smogon 模板、全部 Technical Record、Z-A 加强招式与满 PP、极巨化等级默认 10。
- **团体战**：极巨团体战/太晶团体战表单隐藏友好度、标记、缎带、蛋生；太晶团体战 NPC 伙伴快捷组合；
  极巨大冒险种子按属性排名；活动坑宝可梦与活动太晶团体战。
- **缎带/证书**：只列该记录能戴的；小不点之证/巨大之证随体型互斥；全部/清除一键操作。
- **非法构建的固定身份**：允许非合法默认开启；非法宝可梦改用 **POKELDN**、全 5 ID、英文、标记全红；
  EV 可到 255（红框提示）。
- **神秘礼物**：一键拉满（满级/PP/记录/友好度/回忆招式/缎带）与卡片级**携带道具**框
  （全部精灵球、PP 极限药剂、全部薄荷、金/银王冠、清努力树果、新鲜开始糯米糍、巨大金珠）。
- **特性只列该宝可梦合法拥有**的特性，即使开了「允许非合法」也不会列全部特性。
- **安卓可靠性**：会话停止/再次启动不再卡死；停止中重复点启动会明确提示。
- 图标（宝可梦/道具/球/缎带）内置，首次启动后台解包；Z-A 神秘礼物数据库跟进 PKHeX master。

## 快速上手

1. 准备一块 ESP32 板（S3/C3/C6 走原生 USB，经典 ESP32 走 CP210x 数据线），
   固件可在应用内「设备」页面刷写；也支持 `在线` 模式（Wi-Fi 局域网主机）。
2. 设置里选择你的 `prod.keys`（从自己的主机导出）并填好**你的训练家**（名字/性别/ID）。
3. 选游戏 → 选工具 → 构建宝可梦 → **开始**。控制台按应用内提示操作。
4. 允许非合法功能有风险（可能让对面游戏崩溃），请先备份存档；GTS 只接收合法宝可梦。

## 从源码构建

依赖：Python 3.13、.NET 10 SDK；桌面打包还需要 Flutter 构建的 Flet 客户端与预编译的 Unicorn
（见 `docs/gui.md`，`scripts/build_client.py`、`scripts/build_unicorn.py`、`scripts/pack_app.py`）。

```sh
python scripts/pack_app.py              # dist/pokeldn，Windows/macOS/Linux 桌面包
```

安卓（`examples/android/build.py`）需要 JDK 21、Android SDK 36、NDK 27.2.12479018、Gradle 8.13–9.5：

```sh
python examples/android/build.py --release
```

## 仓库结构（本分支相关）

| 路径 | 作用 |
|---|---|
| `pokeldn_mod/` | 本分支的扩展：中文语言包、图标包、更新/导航等模块 |
| `docs/mod/` | 改动清单、上游合并指南、功能说明 |
| `services/pkhex/` | PKHeX 服务（C#，桌面与安卓共用） |
| `scripts/make_update_manifest.py` | 生成更新用 `latest.json` 与 `SHA256SUMS` |
| `gui/`、`pokeldn/` | 上游的界面与协议栈（本分支有少量改动，见 docs/mod/upstream.md） |

## 跟随上游

本分支以 **v0.66.12** 为基线。合并上游新版本的方法写在
[docs/mod/upstream.md](docs/mod/upstream.md)：按 tag 取 diff 应用到工作区，冲突时保留本分支功能。

## 许可与致谢

- 本分支与上游同为 **AGPLv3**；分发本程序或其修改版时，必须一并提供对应源码。
- [Decryptu/pokeldn](https://github.com/Decryptu/pokeldn)：原版程序与文档。
- PKHeX.Core（GPLv3）：宝可梦数据的合法性检查与事件数据库。
- 简体/繁体中文语言包：社区翻译（`community-zh-hans` / `community-zh-hant`）。
- 本项目与任天堂、Creatures、GAME FREAK、The Pokémon Company 无关；请使用你自己的游戏、
  自己导出的密钥与备份，风险自担。

## 反馈

请在 Issues 里附上问题描述与**设置 → 错误报告 → 打开记录**导出的会话记录（默认已脱敏，隐藏名字、
ID、MAC 与用户目录）。也欢迎提交 Pull Request。
