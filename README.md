# 绝区零一条龙 · macOS

面向 Apple Silicon Mac 和 PlayCover 的源码维护版。游戏使用前台键鼠模式，任务和体力计划在一条龙界面中配置。

## 版本来源

| 上游 | 本版采用的提交 | 合入方式 |
| --- | --- | --- |
| [pokemc32ryan / ZenlessZoneZero-OneDragon-mac](https://github.com/pokemc32ryan/ZenlessZoneZero-OneDragon-mac) | [41cba8b](https://github.com/pokemc32ryan/ZenlessZoneZero-OneDragon-mac/commit/41cba8bd985f77590f4d421865ded07dff83c326) · 2026-11-30 | 以此为基础，沿用 PlayCover 窗口截图、虚拟鼠标、音频采集和 macOS 启动脚本 |
| [OneDragon-Anything / ZenlessZoneZero-OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon) | [e637675](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon/commit/e637675144b19398d38911453e51c533e3114a76) · 2026-12-14 | 选择性同步游戏数据、战斗模板、日常逻辑和界面修复，保留 Mac 的输入和启动方式 |

仓库从独立源码快照开始。首次发布的来源见[与 Mac 基线的逐文件对照](docs/develop/macos_changes.md)。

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

- 选择同名窗口中面积最大的有效候选。点击前复核前台窗口和鼠标位置，失焦时取消操作。登录页遇到消费确认或安全验证时停止。
- 对活跃度、丽都城募和丽都周纪做连续两帧检查，领取后再看结果。键鼠模式下等待咖啡动画结束。实战模拟室单次最多选五张卡。
- 在 Mac 实例 01 的「设置 → 通知设置」和应用通知页加入「整轮合并推送」，默认开启。完整一条龙结束后，已配置的 QQ 机器人按完成、失败和未核实项目汇总。关闭后从下一轮恢复逐项通知。其他渠道和独立单项运行沿用各自配置。
- Dock 使用「绝区零一条龙」和带留白的项目图标。隐藏不适用于 Mac 的 Windows 启动器更新提示。

## 在界面调整体力计划

打开「一条龙 → 体力计划」选择关卡、队伍、卡数和计划次数。日常与单独运行共用每行的已运行次数。勾选「每日重置」后，游戏换日首次执行时清零。

- **固定次数**按列表顺序执行。更改目标只重置该行，修改次数和排序保留进度。
- **目标来源**可以选列表库存，或跟随游戏里已经设置的特训角色。选择角色时核对名称，未选目标、名字不符和识别失败会停止。不会改写游戏里的培养方案。
- **目标库存**在模拟室和专业挑战室填写材料全名、目标持有量。支持多个目标依次执行。**默认副本**最多选一项，确认达标后用剩余普通电量刷这一项。留空就停。关闭循环，恢复电量选「不使用」。
- **多倍活动**优先。相同的巡防关卡共用当天次数。模拟室可开启按游戏日轮换代理人经验、音擎经验和丁尼。只想按列表打时关闭活动。
- **整轮通知**汇总本轮关卡次数和手册电量变化。未读到结算时会提示核对。定时调用方可复用 [scheduled_items](src/zzz_od/application/charge_plan/plan_policy.py) 校验界面配置。详见[体力计划说明](docs/develop/zzz/application/charge_plan.md#在界面分配余电)。

## 启动与更新

1. 准备 Python 3.11.9 或更高的 3.11 版本、uv、Git、Xcode Command Line Tools 及 Karabiner-DriverKit-VirtualHIDDevice 8.7.0。参阅 [macOS 运行说明](docs/develop/macos_support.md)。
2. 在仓库根目录执行 `uv sync --frozen`，然后双击 `启动一条龙.command`。按系统提示授权虚拟鼠标、屏幕录制和辅助功能。请以普通用户运行图形界面。
3. 核对游戏窗口、键鼠布局、编队、体力和通知配置。先单独测试识别和领奖，再启用耗电任务。部分领奖检查按 PlayCover 国服标准路径、简体中文和 1920 × 1080 标准画面设计。
4. 更新本分支请从本仓库执行 `git pull --ff-only`。程序内的代码源保留上游地址，强制更新可能覆盖本版修改。

## 发布范围

- 仅提供源码和通用资源。账号、通知凭据、个人计划、定时编排、第三方私有插件、系统服务、运行截图和结算记录均不随仓库分发。首次启动需自行配置。QQ 汇总按任务状态报告。
- 保留上游驱动授权流程。源码包不含游戏安装包、预配置的游戏客户端或编译好的游戏插件。[上游键鼠插件](https://github.com/pokemc32ryan/ZenlessZoneZero-OneDragon-mac/blob/41cba8bd985f77590f4d421865ded07dff83c326/tools/macos/libUnityDesktopMode.dylib) 需另行获取。第三方插件和自动化操作可能带来账号风险。
- 独立的服务端示例读取环境变量 `ZZZ_DATABASE_URI`，桌面程序无需配置。上游自动构建、镜像和发布工作流未启用。
- 本快照已做离线回归和通知界面测试。未用该快照实机消耗体力或向真实 QQ 账号发消息。

继承 [GNU GPL v3](LICENSE)。感谢 [Mac 和原项目贡献者](contributors.yaml)。另见[上游项目说明](.github/UPSTREAM.md)。
