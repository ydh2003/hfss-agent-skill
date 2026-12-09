# hfss-agent-skill
基于 Agent 控制 Ansys HFSS 的技能包与接口。

通过 SSH 在已有 Ansys AEDT/HFSS 安装的 Linux 服务器上操作工程、连接指定的 gRPC 会话、运行原生批处理和导出 Touchstone。用户可以为不同服务器和 AEDT 安装配置各自的 profile。

## 下载和安装

用 Git 克隆本仓库，或在 GitHub 选择 **Code → Download ZIP** 后解压。

```sh
git clone https://github.com/ydh2003/hfss-agent-skill.git
```

把仓库中的整个 `hfss/` 文件夹复制到项目的 `.agents/skills/`，得到 `.agents/skills/hfss/SKILL.md`。要供当前用户的多个项目使用，可放在用户主目录下的 `.agents/skills/`。在 Codex 中输入 `$hfss`，并说明要操作的 SSH alias、AEDT 安装和目标工程。其他支持 Skill 的客户端可按其安装方式加载同一个 `hfss/` 文件夹。 [Codex Skills 文档](https://developers.openai.com/codex/skills)

## 配置和运行

1. 用示例配置自己的 SSH alias、账号和可选跳板机。连接后核对服务器和用户。 [SSH 配置示例](hfss/assets/ssh_config.example)
2. 如果需要 gRPC，把两个辅助脚本放在服务器上的同一目录。复制 AEDT profile 示例，填入所选安装的启动入口、配套 Python 和 ScriptEnv 路径。先运行 `probe`，再按任务选择启动新会话或重连指定的现有会话。 [AEDT Profile 示例](hfss/assets/aedt-profile.example.sh) · [配置与检查](hfss/references/profiles.md) · [gRPC 会话](hfss/references/grpc.md)
3. 已有工程只需求解或提取时，可使用目标版本的原生批处理。保存对应日志，并核对导出的方案、扫频范围和端口。 [原生批处理](hfss/references/batch.md) · [结果与 Touchstone](hfss/references/results.md)

客户端需要 OpenSSH。服务器需要可用的 AEDT 安装和许可证，gRPC 辅助脚本使用 Linux、Bash 和该安装的配套 CPython。已检查 AEDT 2024 R1 的实际 ScriptEnv 导入和模拟会话校验。请在自己的配置上完成一次启动、重连和求解验证。

[Skill 入口](hfss/SKILL.md) · [MIT 许可证](LICENSE)
