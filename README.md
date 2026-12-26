# 绝区零一条龙 · macOS

面向 Apple Silicon Mac 和 PlayCover 的源码维护版。国服实例 01 的一条龙日常默认使用后台键鼠，任务和体力计划仍在助手里配置。

## 后台键鼠 · macOS 2026.12.21

**[安装与排错](docs/develop/macos_support.md)** · [下载双模式插件](https://github.com/qing-yi-5427/UnideskInput/releases/download/v1.0.6-dual.1/UnideskInput.dylib) · [原神 BetterGI](https://github.com/qing-yi-5427/BetterGI-macOS)

1. 在 PlayCover 给绝区零安装 `UnideskInput v1.0.6-dual.1`，移除旧键鼠插件，关闭内置键位映射。手动登录，在游戏内把界面布局设为「键鼠」，然后彻底退出游戏。
2. 在仓库根目录执行 `uv sync --frozen`，双击 `启动一条龙.command`。标题显示「后台键鼠」时，选择实例 01，在「一条龙」里勾选已适配的日常，点「开始」。助手自行启动绝区零，无需另开输入脚本或手动启动游戏。
3. 游戏窗口可被其他应用遮住，保持 Mac 亮屏解锁，不要切入、最小化、隐藏或缩放游戏。用助手的「停止」结束本轮。自己玩时退出游戏，再从 PlayCover 正常打开。

本次加入按进程独立的键鼠、按窗口截图和只读取绝区零进程的战斗音频。默认启动不需要 Karabiner 或管理员授权。后台任务只接管自己启动并核实过的游戏。遇到未适配的应用、账号确认、窗口变更或断连会停止，不会自动退到桌面键鼠。要使用原来的前台助手，请退出助手后运行 `./启动一条龙.command --foreground`。

## 版本来源

| 上游 | 本版采用的提交 | 合入方式 |
| --- | --- | --- |
| [pokemc32ryan / ZenlessZoneZero-OneDragon-mac](https://github.com/pokemc32ryan/ZenlessZoneZero-OneDragon-mac) | [41cba8b](https://github.com/pokemc32ryan/ZenlessZoneZero-OneDragon-mac/commit/41cba8bd985f77590f4d421865ded07dff83c326) · 2026-11-30 | 以此为基础，沿用 PlayCover 窗口截图、虚拟鼠标、音频采集和 macOS 启动脚本 |
| [OneDragon-Anything / ZenlessZoneZero-OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon) | [e637675](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon/commit/e637675144b19398d38911453e51c533e3114a76) · 2026-12-14 | 选择性同步游戏数据、战斗模板、日常逻辑和界面修复，保留 Mac 的输入和启动方式 |

仓库从独立源码快照开始。首次发布的来源见[与 Mac 基线的逐文件对照](docs/develop/macos_changes.md)。

## 2026-12-26 战斗与头像识别

- [挽昼强化特殊技](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon/commit/cc86c035dd3c78cccc5eae50bd8467a8a7dd92fc) 分为两种操作。有残痕时只按特殊攻击，满足续招条件时再接普通攻击。
- [角色头像](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon/commit/fd0aa86275ac351738024e71da33eba20e913353) 更新了塞维里安、菲欧妮、爱芮和简的 17 张战斗或预备编队模板。
- [连携与配队](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon/commit/49aa154d8b3a22ae8a2b642e43d983612cd62e0d) 同时检查红条和下方黑条的连续长度，减少终结技特效误触发。修复跳过连携的条件，调整诺姆、洛克茜的出手时机，同步四套预合并配置。

沿用 Mac 的后台输入和松键保护。离线验证覆盖连携识别边界、巡防截图、战斗配置加载和日常奖励回放。尚未在游戏内验证新连招。

## 2026-12-25 战斗更新

同步 [Windows 主仓 0bda271](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon/commit/0bda271ef3fb687e7ec705370147d04e7e8320d8) 的战斗逻辑和四套预合并配置，保留 Mac 后台输入、战斗音频和日常结算适配。

- 挽昼长按普攻期间每 0.5 秒重新按下，降低其他动作提前松键的影响。按残痕和失衡状态选择长按或终结技。
- 调整珂蕾妲的紧急切入条件。知更鸟的星耀值切入阈值提高到 130，限制本场重复触发紧急终结技。
- 在战斗画面中逐帧检查连携红条，提前准备连携选择，移除旧的黄色条识别流程。

已离线验证红条判定边界、角色头像、分文件与预合并模板加载。实际战斗表现待游戏内验证。

## 2026-12-21 战斗与启动更新

在上述基线上继续同步 [Windows 主仓 e637675 至 b6e6a4c](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon/compare/e637675144b19398d38911453e51c533e3114a76...b6e6a4c547bc163b0ba927e946aefc4b6549a324) 的四项更新，保留 Mac 的结算检查、未知角色处理和键鼠输入。

- [状态条修复](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon/commit/b6e6a4c547bc163b0ba927e946aefc4b6549a324)遇到没有可用像素列的画面会跳过本帧，避免战斗中断。
- [头像和状态识别优化](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon/commit/2bbf1338967bd88f535a72e588c9a84cae82e642)减少重复的模板搜索。模板性能统计默认关闭。
- [南宫羽轮换调整](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon/commit/936b3d46a570f7f15402a3eabe7f4238348d4dc9)连同[后续修复](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon/commit/9801abf0661f0961363c5c3fea91e5179bfed35d)一起合入，保留知更鸟、橘福福、洛克茜和后台锋御切入逻辑。
- 本版另修复了 macOS 启动时设置应用图标可能引发的崩溃。Dock 图标由 AppKit 设置，窗口图标仍由 Qt 管理。

测试范围及挽昼部分形态的模板限制见[战斗识别说明](docs/develop/zzz/auto_battle.md)。

## 相对 Mac 上游的改动

**从 Windows 主仓同步**

- 更新挽昼、知更鸟、卡芙卡等角色的识别资源、预备编队头像与通用战斗模板。同步知更鸟星耀值色条阈值和模板框修正。
- 更新训练关卡、别名、签到和录像店逻辑。修复部分画面区域的 Alt 标记继承和模板缺失时的处理。
- 为区域巡防、实战模拟室补齐多倍活动配置。通用体力计划按活动剩余次数和电量选择挑战次数。

**本版追加的调整**

- 前台模式选择同名窗口中面积最大的有效候选。点击前复核前台窗口和鼠标位置，失焦时取消操作。登录页遇到消费确认或安全验证时停止。
- 对活跃度、丽都城募和丽都周纪做连续两帧检查，领取后再看结果。键鼠模式下等待咖啡动画结束。实战模拟室单次最多选五张卡。
- 在 Mac 实例 01 的「设置 → 通知设置」和应用通知页加入「整轮合并推送」，默认开启。完整一条龙结束后，QQ 机器人先发送 Markdown 明细，再单独发送本轮结算长图。关闭「发送图片」后只发文字。关闭后从下一轮恢复逐项通知。其他渠道和独立单项运行沿用各自配置。
- Dock 使用「绝区零一条龙」和带留白的项目图标。隐藏不适用于 Mac 的 Windows 启动器更新提示。

## 在界面调整体力计划

打开「一条龙 → 体力计划」选择关卡、队伍、卡数和计划次数。日常与单独运行共用每行的已运行次数。勾选「每日重置」后，游戏换日首次执行时清零。

- **固定次数**按列表顺序执行。更改目标只重置该行，修改次数和排序保留进度。
- **目标来源**可以选列表库存，或跟随游戏里已经设置的特训角色。选择角色时核对名称，未选目标、名字不符和识别失败会停止。不会改写游戏里的培养方案。
- **目标库存**在模拟室和专业挑战室填写材料全名、目标持有量。支持多个目标依次执行。**默认副本**最多选一项，确认达标后用剩余普通电量刷这一项。留空就停。关闭循环，恢复电量选「不使用」。
- **多倍活动**优先。相同的巡防关卡共用当天次数。模拟室可开启按游戏日轮换代理人经验、音擎经验和丁尼。只想按列表打时关闭活动。
- **整轮通知**汇总本轮关卡次数和手册电量变化。未读到结算时会提示核对。定时调用方可复用 [scheduled_items](src/zzz_od/application/charge_plan/plan_policy.py) 校验界面配置。详见[体力计划说明](docs/develop/zzz/application/charge_plan.md#在界面分配余电)。

## 启动与更新

1. 建议使用 macOS 15.2 或更新版，准备 Python 3.11.9 或更高的 3.11 版本、uv、Git、Xcode Command Line Tools。参阅 [macOS 运行说明](docs/develop/macos_support.md)。
2. 从本仓库更新代码后，在根目录执行 `uv sync --frozen`，再双击 `启动一条龙.command`。授权实际运行程序「屏幕与系统录音」。只有显式选择前台模式才需另装 Karabiner-DriverKit-VirtualHIDDevice 8.7.0 并授予辅助功能权限。
3. 核对游戏窗口、键鼠布局、编队、体力和通知配置。先单独测试识别和领奖，再启用耗电任务。部分领奖检查按 PlayCover 国服标准路径、简体中文和 1920 × 1080 标准画面设计。
4. 更新本分支请从本仓库执行 `git pull --ff-only`。程序内的代码源保留上游地址，强制更新可能覆盖本版修改。

## 发布范围

- 仅提供源码和通用资源。账号、通知凭据、个人计划、定时编排、第三方私有插件、系统服务、运行截图和结算记录均不随仓库分发。首次启动需自行配置。QQ 汇总按任务状态报告。
- 源码包不含游戏和编译好的游戏插件。请另行安装[配套的双模式插件](https://github.com/qing-yi-5427/UnideskInput/releases/tag/v1.0.6-dual.1)。第三方插件与自动化可能带来账号风险，请遵守游戏规则。
- 独立的服务端示例读取环境变量 `ZZZ_DATABASE_URI`，桌面程序无需配置。上游自动构建、镜像和发布工作流未启用。
- 本地适配版做过两款游戏同时在后台的无消耗检查。公开版做了离线回归、输入和断流测试，未用此版本实机完成整轮战斗、消耗体力或发送真实 QQ 消息。

继承 [GNU GPL v3](LICENSE)。感谢 [Mac 和原项目贡献者](contributors.yaml)。另见[上游项目说明](.github/UPSTREAM.md)。
