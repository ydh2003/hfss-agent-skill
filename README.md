# hfss-agent-skill

通过 SSH 在 Linux 上盘点、编辑、求解和检查 Ansys HFSS 工程。不要求常驻自建服务。

## 安装与使用

下载本仓库，将整个 `hfss/` 复制到项目或用户的 `.agents/skills/`。在客户端选择 `$hfss`，给出 SSH alias、安装 profile 和目标工程。服务器需已安装相应 AEDT 及授权。不要上传私有配置到公共仓库。

1. 按[配置说明](hfss/references/profiles.md)准备环境，将完整 `hfss/scripts/` 放到服务器同一目录。`aedt.sh` 用配套 Python 检查绑定；`batch.py` 使用 CPython 3.10+。
2. [原生批处理](hfss/references/batch.md)：`inspect` 盘点设计、端口与分析，`solve` 只请求指定 nominal setup，`extract-existing` 核对结果回执、网格与端口。`status/collect` 不触发新求解。
3. [指定 gRPC 会话](hfss/references/grpc.md)：普通脚本须同时传 `--start-ticks --project-file --design`，自行打开并校验工程的脚本使用 `--opens-project`。仅有连接回执不是任务成功。`variables.py` 支持成组核对、改参和读回。

## 后续本地验证

Linux AEDT 2026 R1 已在厂商 Tee 示例上完成单核自动 HPC 定向求解、指定 variation 的三端口导出和关联校验。详见[批处理选项](hfss/references/batch.md)。独立 Python 3.13 + PyAEDT 使用本地 UDS 重连同一进程、修改副本并保存重开，见[交互路线](hfss/references/grpc.md)。同一安装上还验证了 PyAEDT-MCP 的 stdio 连接、项目和设计枚举、配置导出与保留进程断开。不是 2024 R1 或 MCP 全功能验收。

## v0.2.0-alpha.1 验证边界

针对 Linux 2024 R1，独立副本上的只读盘点已验证。未求解副本导出报错时 AEDT 也可能返回 0，因此必须核验产物。目标 setup 名称可识别；许可连接曾阻止完整求解。不要把原生许可、收敛、真实 gRPC 编辑或成功网络导出当作已在你的安装上验证。使用 `python -B -m unittest discover -s tests` 运行不需要 AEDT 的测试。

[Skill 入口](hfss/SKILL.md) · [MIT](LICENSE)
