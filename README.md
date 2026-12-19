# 绝区零一条龙 · macOS

面向 Apple Silicon Mac 和 PlayCover 的源码维护版。游戏使用前台键鼠模式，任务和体力计划在一条龙界面中配置。

## 版本来源

| 上游 | 本版采用的提交 | 合入方式 |
| --- | --- | --- |
| [pokemc32ryan / ZenlessZoneZero-OneDragon-mac](https://github.com/pokemc32ryan/ZenlessZoneZero-OneDragon-mac) | [41cba8b](https://github.com/pokemc32ryan/ZenlessZoneZero-OneDragon-mac/commit/41cba8bd985f77590f4d421865ded07dff83c326) · 2026-11-30 | 以此为基础，沿用 PlayCover 窗口截图、虚拟鼠标、音频采集和 macOS 启动脚本 |
| [OneDragon-Anything / ZenlessZoneZero-OneDragon](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon) | [e637675](https://github.com/OneDragon-Anything/ZenlessZoneZero-OneDragon/commit/e637675144b19398d38911453e51c533e3114a76) · 2026-12-14 | 选择性同步游戏数据、战斗模板、日常逻辑和界面修复，保留 Mac 的输入和启动方式 |

以上提交是本版核对过的固定版本。仓库从独立源码快照开始，详细文件来源见[与 Mac 基线的逐文件对照](docs/develop/macos_changes.md)。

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
