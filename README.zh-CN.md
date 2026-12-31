<p align="center">
  <img src=".github/assets/banner.png" alt="pokeldn：通过 ESP32 本地无线与 Nintendo Switch 宝可梦游戏联动的工具" width="100%">
</p>

<p align="center">
  <a href="https://github.com/FrozenGEE/pokeldn-gee/releases">下载发布版</a> ·
  <a href="docs/zh/README.md">中文文档</a> ·
  <a href="docs/zh/features.md">本分支功能与修复</a> ·
  <a href="docs/upstream/README.en.md">官方英文 README（归档）</a>
</p>

# pokeldn · GEE 中文定制分支（大肥鱼编译版）

> **GEE fork** — 本项目是 [Decryptu/pokeldn](https://github.com/Decryptu/pokeldn) 的中文定制分支，
> 目前同步到上游 **0.83.1** 的代码线，版本号 **0.83.1-gee**。许可证保持 **AGPL-3.0** 不变。
> 本分支新增了大量上游没有的功能（见下方速览和 [功能详情](docs/zh/features.md)）。
> 本分支的问题请勿反馈给上游；上游官方项目主页、英文文档与构建说明见页面底部的归档链接。

pokeldn 通过一块 ESP32 开发板（USB 或手机 USB 口，iOS 用蓝牙）和电脑/手机与 Switch、Switch 2 上的零售版宝可梦游戏通信，
**不需要在主机上安装任何东西，也不需要破解主机系统**。电脑端支持 Windows、macOS、Linux，手机端支持 Android、iPhone/iPad。
命令行工具也可以直接从源码运行。

## 本分支相对官方版的新增内容（速览）

| 功能 | 支持的游戏 | 本分支做了什么 | 详细说明 |
|---|---|---|---|
| **全图鉴交换** | Let's Go 皮卡丘/伊布、剑/盾、晶灿钻石/明亮珍珠、传说 阿尔宙斯、朱/紫、传说 Z-A（共 6 版） | 按各版本图鉴顺序，**真实地在游戏里逐只交换**合法宝可梦；支持形态/雌雄差异补充、合法形态过滤、原生异色路线、版本限定自动派生、完整道具/球/体型/标记选项、断点进度；并非静态预览 | [功能详情](docs/zh/features.md) |
| **宝可梦蛋** | 火红/叶绿、剑/盾、晶灿钻石/明亮珍珠、朱/紫（共 4 版） | 新增「生成宝可梦蛋」和「检验宝可梦蛋」两页；可生成可交换的蛋，也可在游戏里选蛋交换时实时读出蛋里是什么（物种、异色、个体值、招式等）；Let's Go 无蛋，已移除蛋页 | [功能详情](docs/zh/features.md) |
| **神秘礼物更新与分组** | 全部支持礼物/模拟礼物的版本 | 将礼物按分类分组为胶囊按钮；补齐 Z-A 官方礼物卡片；修复 BDSP、FRLG 特殊卡片；缎带按 PKHeX 规则生成；新增 GEE 训练家、Max out 开关；过滤发行专用/异常球种；修复无 HOME 追踪器的卡片无法入库等问题 | [功能详情](docs/zh/features.md) |
| **UI 与一键操作** | 全部版本（手机布局尤其优化） | 搜索优先选择框、网格分页选择器（每页 30 个）、圆形问号占位图标、单窗口、紧凑选择胶囊；交换/生成页提供 6V、0 攻、0 速、性格、特性、球、道具、性别、异色、标记预设、全蓝/全红/清除、满级、最大/最小体型、全套缎带等一键操作 | [功能详情](docs/zh/features.md) |
| **体型** | 朱/紫、剑/盾、晶灿钻石/明亮珍珠、Let's Go（9 档）；传说 Z-A（5 档，本分支新增）；传说 阿尔宙斯（高度/重量标量） | 补齐官方尺寸分级和 Z-A 体型；支持随机/最小/中等/最大或具体档位；传说/幻之宝可梦锁定唯一合法尺寸；先定体型再应用 Alpha，避免头目变型；跨 HOME 传递保持标量一致 | [功能详情](docs/zh/features.md) |
| **缎带** | 支持缎带的版本 | 隐藏 PKHeX 不允许的缎带、All/Clear 一键全选/清空、跨版本缎带过滤、传说宝可梦不自动加缎带、剑盾野生纹章仅在该次遭遇合法时出现、Z-A 不生成自带缎带；缎带面板分批渲染、乐观队列更新 | [功能详情](docs/zh/features.md) |
| **稳定性与 Bug 修复** | 全部，尤其 Android | 修复 `settings.tmp` 并发保存崩溃（全部状态文件改为原子写）、Android 全图鉴交换卡死/白屏、缎带点击无反馈与丢失、精灵/形态切换后旧数据残留、非法标记误显示、宝可梦蛋重新检查、NPC 交换数量与形态、团体战奖励等 | [功能详情](docs/zh/features.md) |
| **中文汉化** | 全部新增界面 | 内置简体/繁体中文包，覆盖本分支新增的全部页面、提示、道具/形态/物种名称；火红/叶绿 6 个内置 Mod 的名称、简介与说明均已汉化 | [功能详情](docs/zh/features.md) |

> 说明：上游 0.83.1 相对 0.82.0 的新功能（FRLG Archipelago 多人、形态图标、插件本地化、关都 3D 等）也一并包含在本分支里，
> 但属于**官方已有**的内容，这里不重复列为「本分支新增」。

## 官方版与本分支的功能对照：按游戏

当前目录共有 **8 个游戏家族、64 个工具入口**（含本地交换、在线交换、主持/加入等不同入口）。

| 游戏 | 图鉴目标数（基础 / 含多形态 / 含雌雄差异） | 宝可梦蛋 | 全图鉴交换 | 其他本分支功能 |
|---|---:|---:|---:|---|
| 火红/叶绿（FRLG） | — | ✅ 生成 + 检验 | ❌ | 6 个内置 Mod 汉化、NPC 交换、神秘礼物说明、旧版名字长度/存档验证修复 |
| 红宝石/蓝宝石/绿宝石（RSE） | — | ❌ | ❌ | 既有交换/在线交换/礼物入口保留 |
| Let's Go 皮卡丘/伊布（LGPE） | 153 / 184 / — | ❌ 已移除（游戏本无蛋） | ✅ | 礼物过滤、体型 9 档 |
| 剑/盾（SwSh） | 662 / 766 / — | ✅ 生成 + 检验 | ✅ | 神秘礼物分类补齐、Z-A 不涉及；极巨团战/巢穴增强、NPC 交换、体型 9 档、剑盾野外纹章规则 |
| 晶灿钻石/明亮珍珠（BDSP） | 491 / 535 / — | ✅ 生成 + 检验 | ✅ | 金珠替代不可携带的巨大金珠、特性膏药；礼物与 NPC 交换修复；体型 9 档 |
| 传说 阿尔宙斯（PLA） | 242 / 306 / — | ❌ | ✅ | 重量标量与高度联动、NPC/礼物页体型；Z-A 不涉及 |
| 朱/紫（SV） | 702 / 864 / — | ✅ 生成 + 检验 | ✅ | 太晶团战/集友圈增强、奖励组合、NPC 交换、体型 9 档、球种过滤 |
| 传说 Z-A（ZA） | 364 / 458 / 497 | ❌ | ✅ | 5 档体型、Alpha 与体型排序、雌雄差异补充、NPC 交易礼物、缎带规则修复 |

> 图鉴目标数是基于本仓库当前代码与 PKHeX.Core 26.12.2 的实测结果，**会随 PKHeX 数据更新而变**；界面中的
> `(已完成/总数)` 永远显示实时数量。Z-A 的 `497` 是同时开启雌雄差异补充时的目标数；关闭该项时为 `458`。

### 图鉴编号与目标顺序（重要）

- **Let's Go、剑/盾、晶灿钻石/明亮珍珠、朱/紫**：先排除只能从 HOME 传入、本作内没有原生获取途径的物种（例如剑盾排除 719、808；BDSP 排除 251、386；朱紫排除一批幻之宝可梦/限定传说等），
  再按全国图鉴编号从小到大排序，目标的 **No. 1..N 是这套带过滤列表内的顺序号**，不保证与官方全国图鉴号一一对应；
  具体成就是 `界面显示的 No.` + 物种名。
- **传说 阿尔宙斯**：按洗翠图鉴固定顺序 1..242。
- **传说 Z-A**：按 Z-A 图鉴固定顺序 1..364；多形态与雌雄差异作为补充项紧跟在对应图鉴条目后，
  条目的排序/编号使用 `图鉴号-形态号-雌雄差异号` 标记，界面会显示形态名与性别，便于定位。
- 本分支只为**该版本自身可以合法获得**的物种和形态生成目标，所以不会把跨版本传入才有的形态/物种当成目标。

## 快速开始

1. 从 [GitHub Releases](https://github.com/FrozenGEE/pokeldn-gee/releases) 下载 Windows 压缩包 / Android APK，解压/安装。
2. 按官方流程准备：`prod.keys`、一块支持的 ESP32 开发板、USB 数据线、以及 Switch / Switch 2 上的对应游戏。
3. 在应用的「设备」页刷入无线固件，在「游戏」页选择游戏和工具，按界面里的主机步骤操作。
4. 详细的上游通用操作文档见 [docs/index.md](docs/index.md)（英文，官方原版）；本分支新增的界面与功能说明全部在 [docs/zh/](docs/zh/README.md)。

> 本分支的 Windows/Android 构建脚本与上游相同：Windows 使用 `scripts/pack_app.py`（需要 .NET SDK），
> Android 使用 `examples/android/build.py --release`（需要 Android SDK/NDK、JDK 21；同时注意新版 Gradle 找不到 `python3.13`
> 时的环境变量 `POKELDN_ANDROID_BUILD_PYTHON`）。这些内容服务于自行构建者，普通用户直接使用发布包即可。

## 文档导航

- **中文文档索引与差异总览**：[docs/zh/README.md](docs/zh/README.md)
- **本分支全部新增功能与 Bug 修复（按功能 + 按游戏）**：[docs/zh/features.md](docs/zh/features.md)
- **官方英文 README（v0.83.1 原样归档）**：[docs/upstream/README.en.md](docs/upstream/README.en.md)
- **官方文档归档说明与索引**：[docs/upstream/README.md](docs/upstream/README.md)
- **官方英文文档总索引（保留原目录）**：[docs/index.md](docs/index.md)
- **旧版中文 README（0.69.1 时期，仅存档）**：[docs/archive/README.zh-CN-0.69.1.md](docs/archive/README.zh-CN-0.69.1.md)
- **全图鉴交换的原生异色路线说明（上游/本分支共用数据）**：[docs/dex_shiny_routes.md](docs/dex_shiny_routes.md)
- **发布说明与版本更新**：[.github/release-notes.md](.github/release-notes.md)

## 许可证与鸣谢

本分支与上游一样采用 **GNU Affero General Public License v3.0（AGPL-3.0）**，见 [LICENSE](LICENSE)。
允许商用，但必须遵守 AGPL-3.0 的源码公开/共享义务；不得删除上游版权与许可证声明。

pokeldn 是 [Decryptu/pokeldn](https://github.com/Decryptu/pokeldn) 的分支，后者本身又基于
[MercuryEnigma/frlg-ldn-trade](https://github.com/MercuryEnigma/frlg-ldn-trade) 和
[tornadus/frlg-ldn-trade](https://github.com/tornadus/frlg-ldn-trade)。完整的贡献者名单、致谢与商标声明见
[官方英文 README 归档](docs/upstream/README.en.md)。

> pokeldn 为非官方粉丝项目，与任天堂、The Pokémon Company、GAME FREAK 无关联。使用本工具需自备合法游戏与 prod.keys；
> 请遵守当地法律与游戏用户协议。
