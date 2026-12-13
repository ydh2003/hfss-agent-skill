# HFSS Agent Skill

**让 Agent 通过 SSH 操作 Ansys HFSS，从盘点工程到交付可核验的 S 参数。** 默认使用 AEDT 原生批处理和 ScriptEnv，不需要常驻控制服务。

简体中文 · [English](README.en.md)　|　[快速开始](#快速开始) · [批处理](hfss/references/batch.md) · [交互会话](hfss/references/grpc.md) · [核心 MIT · 可选组件 PolyForm 非商业许可](hfss/LICENSING.md)

![三端口 Tee 示意图与实际仿真曲线：8 至 10 GHz 扫频 41 点，9 GHz 时 S21 为 −8.33 dB。](docs/images/tee-sweep.svg)

## 从一句请求到一份 S3P

> `$hfss` 先在副本里列出 Tee.aedt 的设计和端口。只求解 TeeModel 的 Setup1，检查收敛后导出 Sweep1。确认端口顺序、50 Ω 和全部 41 个频点，不要重跑其他设计。

图左是结构示意，右侧来自一次 Linux AEDT 2026 R1 仿真。这个例子里，**求解成功后第一次导出仍然失败了**：空的 variation 没有选中已求解的数据。指定 `offset='0in'` 后才得到有效的 `.s3p`。

| 工程师要确认什么？ | 这个例子如何核对？ |
|---|---|
| 求的是哪个模型？ | `inspect` 读取设计、激励、setup 和 sweep；`solve` 只请求 `TeeModel:Nominal:Setup1`。 |
| 结果收敛了吗？ | 单独检查日志：第 2 次自适应迭代最大 ΔS 为 0.00829，低于目标 0.02；插值扫频也有收敛记录。 |
| 文件能交给电路端吗？ | `extract-existing` 对照端口标签、阻抗和完整频率网格，`collect` 再核对文件摘要。物理参考面仍需人工确认。 |

在另一次无解测试中，AEDT 2024 R1 返回了退出码 `0`，但日志报错。工具将任务标为失败。**进程退出、数值收敛和文件有效是三件事。**

## 已有 GUI 手动接入（实验性）

**已在 Linux HFSS 2021 R1 的 Tee 示例副本上实测。** Agent 先为指定进程生成引导脚本，用户在目标窗口执行一次 **Tools → Run Script → `AttachHFSS.py`**。之后 Agent 能读到尚未保存的变量，沿用原有 `step` 校验和修改，并用 `detach` 交还窗口，不自动保存或关闭工程。每次重新接入都要生成新脚本，不能静默接管任意窗口。

**需要手动编辑时，优先用 `detach`。** Controller 的 `stop` 只暂停投递，不能保证界面刷新。实测中，原生 `PauseScript` 配合 **Tools → Resume Script** 可在不解绑的情况下交替编辑。见[操作步骤](hfss/references/controller-2021.md)和[实测范围与限制](docs/controller-2021-validation.md)。

## 选择安装包

| 场景 | 安装内容 |
|---|---|
| 盘点、限定求解、导出或官方接口交互 | 默认仓库或轻量包即可，**不依赖 Controller**。2021 R1 请先读[安装指纹与工程保护](hfss/references/legacy-2021.md)，不要照搬下方无指纹示例。 |
| Linux 2021 R1 需要连续操作同一 GUI，且官方接口无法持续投递 | 使用[可选兼容包](hfss/references/controller-2021.md)。完整复制 `hfss/`，可启动专用 GUI，或手动接入只打开一个已审核副本的现有 GUI。 |

GitHub 源码已包含 [HFSS Controller 与 IronPython Relay](hfss/optional/hfss-controller/)，无需另一个仓库、pip 安装或联网下载。**核心和接入脚本保持 MIT；仅 `hfss/optional/hfss-controller/` 适用 [PolyForm Noncommercial 1.0.0](hfss/optional/hfss-controller/LICENSE)**，随附 [NOTICE](hfss/optional/hfss-controller/NOTICE)。使用或再分发前请核对[许可范围](hfss/LICENSING.md)。组件不会自动启用，也不提供 AEDT 许可。

从仓库根目录用 Python 3.10+ 离线构建，输出文件必须不存在：

```bash
python3 -B tools/build_skill.py --output hfss-core.zip
python3 -B tools/build_skill.py --with-controller --output hfss-with-controller.zip
```

只需要 MIT 核心时解压第一份即可。交互场景可直接复制仓库中的完整 `hfss/` 或使用第二份，按[预检及十次独立请求](hfss/references/controller-2021.md)操作。

## 快速开始

1. 将整个 [hfss/](hfss) 放入支持 `SKILL.md` 的客户端的技能目录，例如 `.agents/skills/`。指定 SSH 别名、安装配置和目标工程。
2. Linux 服务器需要已授权的 AEDT。按[环境说明](hfss/references/profiles.md)准备私有配置，把完整的 [scripts/](hfss/scripts) 目录放到服务器。一般流程推荐 CPython 3.10+；已验证的 2021 R1 特定路径见上方指南。
3. 先盘点，不求解。下面在服务器的仓库根目录运行。把两个路径换成自己的配置和已保存、未打开的独立工程。

```bash
source /path/to/aedt-profile.sh
export HFSS_LAUNCHER="${HFSS_LAUNCHER:-$HFSS_INSTALL/ansysedt}"
project=/path/to/Tee.aedt
lab=$(mktemp -d)
python3 hfss/scripts/batch.py inspect --project "$project" --run-dir "$lab/list"
```

先看 `inventory.designs`，再用 `--design TeeModel` 和新目录查看端口及 sweep。**列出的定义不代表已有解。** 有外部依赖的工程需另行准备，不能只复制 `.aedt`。

## 按任务选择入口

| 需求 | 用什么 |
|---|---|
| 求解一个 setup，或只提取已有解 | [批处理与导出规格](hfss/references/batch.md) · 每次使用新目录，不自动扩大求解范围 |
| 在指定会话改一组变量 | [ScriptEnv / gRPC](hfss/references/grpc.md) · 核对 PID、启动时间、工程全路径和设计；默认不保存 |
| SSH 中断后查结果 | `status` 读记录，`collect` 复核已验证的导出；先检查再决定是否重试 |
| 将网络交给电路端 | [Touchstone 验收](hfss/references/results.md) · [配套 ADS Agent Interface](https://github.com/ydh2003/ads-agent-interface) |

**v0.2.0-alpha.1** · 上例使用支持手动 HPC 的 Direct 设置，不是任意工程的默认值。2024 R1 已验证盘点与失败识别，许可连接曾阻止新解。仅校验带端口标签、单一正实参考阻抗的 Touchstone 1.x S 参数。完整离线测试 `python -B -m unittest discover -s tests` 无需 AEDT，但会在模拟桌面上执行非商业许可组件。

## 后续本地验证

Linux AEDT 2026 R1 已在厂商 Tee 示例上完成单核自动 HPC 定向求解、指定 variation 的三端口导出和关联校验。详见[批处理选项](hfss/references/batch.md)。独立 Python 3.13 + PyAEDT 使用本地 UDS 重连同一进程、修改副本并保存重开，见[交互路线](hfss/references/grpc.md)。同一安装上还验证了 PyAEDT-MCP 的 stdio 连接、项目和设计枚举、配置导出与保留进程断开。不是 2024 R1 或 MCP 全功能验收。

**2021 R1 早期专用 GUI 与求解实测**：从完整包及仓库源码各启动一个专用 GUI，每轮在同一进程上执行十次请求，包含错误旧值拒绝、保存、重开和读回。首次使用新 HOME 可能需要确认启动提示。核心包另行完成一次单核求解，导出 41 点三端口网络。见[回归结果与限制](docs/controller-2021-validation.md)。
