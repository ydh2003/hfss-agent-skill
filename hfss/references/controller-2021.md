# Optional Controller · Linux AEDT 2021 R1

**有原生接口就用原生接口。** 批处理无需安装本组件。需要向同一 GUI 连续投递任务且目标安装缺少已验证的官方连接时，可选择下列一种模式。两者共用客户端、工程校验、队列、Relay 和结果核验。

- **已打开副本**：直接看下方「手动接入已有窗口」。在 Linux AEDT 2021.1.0 的 Tee 示例副本上已实测，不会静默接管窗口。
- **要启动专用 GUI**：按下列步骤操作。`check` 只查组件，`doctor` 做环境预检，只有 `launch` 启动 GUI。`close` 只关闭副本，不退出 GUI。

### 启动专用 GUI / Dedicated launch overview

1. **默认无需此组件。** GitHub 源码的 `hfss/` 已包含可选组件；轻量包不含组件。复制整个 `hfss/` 到 Linux 的空私有目录。使用前核对[许可范围](../LICENSING.md)：核心 MIT，Controller 和 IronPython Relay 适用 PolyForm Noncommercial 1.0.0。
2. 使用独立的 HOME、X11 显示与窗口管理器，核对 2021 安装指纹和许可。为整个专用作业树设置时限，包括脱离原终端的 GUI 进程。按下方示例将厂商 Tee 放入空目录并核查依赖后再创建 `.reviewed-copy`，不要用真实工程直接试跑。安装、工程路径及变量名和值限 ASCII。
3. `check → doctor → launch`。新 HOME 首次启动时需能查看专用桌面；在实测环境中须确认窗口快捷键提示和工程目录选项。只确认已核实的提示和私有目录，不能盲点或重复启动。收到 `binding.json` 后，使用同一 `run` 目录逐次 `step`。第 03 次错误旧值应被拒绝；第 07 次保存后独立核对原件不变及副本摘要，才可重开、读回、关闭。每个操作键只用一次。
4. 断连后有 `pending.json` 时只用 `collect` 取回结果；没有任务 ID、进程已失联或出现模态对话框时先查日志，不能重发。`stop` 只暂停投递，`close` 只关工程。最后用本机受控的作业管理工具结束专用进程树，不能按名称清理其他窗口。

## 手动接入已有窗口 / Manual Run Script (experimental)

使用完整 `hfss/` 和核对过安装指纹的 2021 R1 环境。先在空私有目录中准备独立的工程副本，核查依赖、权限、结果目录后创建 `.reviewed-copy`（下方有 Tee 准备示例）。在普通 HFSS 窗口中只打开这一个副本，选中目标设计，确认空闲。**准备接入时磁盘副本须与另一目录中的独立原件内容相同**，界面内可有未保存的修改。不要同时编辑或启动第二个 GUI。

Agent 指定同一用户的真实 AEDT PID（不是启动器）并生成脚本。用户只需在选定窗口执行一次 **Tools → Run Script → `AttachHFSS.py`**。不用 `doctor` 或 `launch`。再次接入需要新运行目录和新脚本。重连同一会话不必再点菜单；重复 `attach` 返回的是接入时的值，重新读数请用 `step read`。`save` 会保存包括用户修改在内的整个副本，不能把它当作解绑步骤。

Use the full package and a private, reviewed 2021 R1 copy with `.reviewed-copy` as below. Open only that copy in a normal desktop and select the HFSS design. At preparation the on-disk copy must match a separate original in another directory; in-memory edits are allowed. Stop editing before handoff. Use the actual same-user AEDT PID, not the launcher. Skip `doctor` and `launch`.

Set `skill` to the full `hfss/` folder, `src` and `copy` to the original and copy files, `run` to a **new** directory outside the copy directory, and `pid` to that PID. Use absolute, canonical ASCII paths, ASCII names and values, and the independently reviewed executable pin. Run one command at a time:

```bash
# In a private Linux shell with the reviewed 2021 profile loaded:
umask 077
ctl() { python3 -I -S -B "$skill/scripts/controller_2021.py" "$@"; }
ctl check
ctl prepare-attach --run-dir "$run" --pid "$pid" --source "$src" --project "$copy" \
  --design TeeModel --variable offset --pin-2021 "$HFSS_2021_SHA256"
# User runs the returned AttachHFSS.py ONCE inside the selected GUI.
ctl attach --run-dir "$run" --timeout 60
# Confirm initial_read. The following example assumes the current value is 0in.
ctl step --run-dir "$run" --key 01 read --expect 0in
ctl step --run-dir "$run" --key 02 change --expect 0in --value 0.1in
ctl step --run-dir "$run" --key 03 read --expect 0.1in
ctl detach --run-dir "$run" --timeout 15
```

`attach` returns the **initial** in-memory value, not a live refresh. Use `step read` to recheck.
A stale expected value is rejected. `step save` is explicit and saves all edits, including the operator's.
`open`, `reopen` and `close` are for launched sessions only. Collect outstanding work before detach.
`detach` returns from the Relay loop, checks its receipt and verifies the original process is still alive.
It does not save, close or quit. If a wait expires, recheck `attach` or `detach` with the same directory;
never launch a replacement, repeat the menu action or terminate a user-owned process.
After a confirmed detach, a new handoff needs a fresh run directory and script. If the copy has been
saved and no longer matches its original, preserve the edits; do not overwrite it to make the check pass.

### 交还界面 / Returning control

**正常交还用 `detach`**，核对 `detached=true` 和 `desktop_alive=true`。实测常驻脚本运行时界面可能不刷新，Controller 的 `stop` 只暂停投递，不能据此开始手动编辑。另在一次性副本上验证了原生 `oDesktop.PauseScript(...)`：确认暂停提示，手动编辑，再点 **Tools → Resume Script**。等原任务正常返回后再读回。它不是 `ctl` 的子命令。

Prefer `detach` and check both flags. The resident Run Script can leave the display stale. Controller `stop` only pauses delivery; it did **not** allow a reliable manual edit in the live test. For a temporary handback inside the same session, the native `oDesktop.PauseScript(...)` test required an operator at the GUI and **Tools → Resume Script**. It is not a `ctl` command. While paused, do not submit another task or detach. Wait for the original task to return, then use a new `step read` with the operator-confirmed value.

## Choose the distribution

| Download | Batch / official sessions | 2021 GUI (launch or manual) |
|---|---|---|
| Core ZIP | Included; no Controller dependency | Adapter and lock only. `check` fails closed without the optional runtime. |
| Full repository or `--with-controller` ZIP | Same core | Includes pinned Controller **0.1.0a3+manual.1**, protocol **1**, Relay and schemas under `hfss/optional/hfss-controller/`. Still opt-in. |

The core is MIT. Only `optional/hfss-controller/` (Controller, IronPython Relay and support files) is distributed under **PolyForm Noncommercial 1.0.0**. Read its LICENSE and preserve its NOTICE. See [license boundaries](../LICENSING.md). The runtime is included in the source tree; no second checkout, pip installation, automatic download, daemon or network port is needed. The lock pins the files individually, including license and notice. Base revision before the manual handoff patch: `891915aec1cad6b3d4a6dcf125ba3b8fc848ae34`. A matching version string alone is insufficient.

From the Skill repository root on a trusted build machine (Python 3.10+):

```bash
python3 -B tools/build_skill.py --output /path/to/new-core.zip
python3 -B tools/build_skill.py --with-controller --output /path/to/new-full.zip
```

Verify the ZIP SHA-256 against a separately trusted record. Extract to an **empty**, private directory, not over another version. Install the resulting `hfss/` folder as a unit. For GUI calls transfer that whole folder unchanged to the server, not just `scripts/`. Do not mix builds. The client rejects a missing/modified module, Relay or schema, extra source files and bytecode caches. Run with `-I -S -B` as below. Both generated ZIPs include `distribution.json` with file digests; a direct repository copy uses the component lock instead. To roll back, detach from the selected window or end your dedicated session first, then select a separate core-only directory. Do not replace files under live sessions.

## Preflight and launch (dedicated GUI only)

The target is a Linux client with standard-library CPython (historical target 3.6.8), local private POSIX storage, an authorized AEDT **2021.1.0** installation, embedded IronPython 2.7, and an existing **dedicated** X11 display with a window manager and Xauthority. Native external `ScriptEnv.Connect` was absent on the tested build. Prefer supported native live APIs if available; never fall back to another AEDT version or select a window by focus. For an existing GUI use only the explicit manual handoff above. Do not run untrusted scripts or use shared writable session storage.

Run the following as the same operator in Bash. Start inside a site-approved, time-bounded job with process-tree cleanup covering **detached child sessions**, a private HOME and a dedicated display. A timeout of the SSH client alone is insufficient. Keep secrets, licenses, logs, scripts and all project files outside the repository. Set the real `HFSS_INSTALL`, `HFSS_LAUNCHER`, license environment, `DISPLAY` and `XAUTHORITY` in the private 2021 profile. The executable pin must come from an independent installation review; see [native 2021 checks](legacy-2021.md).

```bash
set -eu
umask 077
source /path/to/private-2021-profile.sh
skill=/absolute/path/to/hfss
ctl() { python3 -I -S -B "$skill/scripts/controller_2021.py" "$@"; }
ctl check                       # component integrity only; never opens AEDT
: "${DISPLAY:?}" "${XAUTHORITY:?}" "${HFSS_INSTALL:?}" "${HFSS_LAUNCHER:?}"
: "${HFSS_2021_SHA256:?set the previously approved ansysedt.exe SHA-256}"
lab=$(mktemp -d); lab=$(cd "$lab" && pwd -P)
src=/absolute/path/to/reviewed/vendor/Tee.aedt
mkdir -m 700 "$lab/copy"
cp "$src" "$lab/copy/Tee.aedt"
chmod 600 "$lab/copy/Tee.aedt"
cp "${src%.aedt}.PDF" "$lab/copy/Tee.PDF"  # vendor companion; avoid modal prompts
cmp "$src" "$lab/copy/Tee.aedt"
```

**Stop for review here.** Only use the reviewed, self-contained native Tee example with `TeeModel` active and `offset=0in`. Verify dependencies, materials, companion files, links and result destinations, ownership and permissions. Use ASCII installation and copy paths, design names, variables and values for this IronPython adapter. No other desktop for this login. The original must be a separate closed file, never a hard link or the copy itself. The marker attests manual review, not automatic isolation. Use separate new absolute paths for doctor and launch. Neither starts a solver.

```bash
: > "$lab/copy/.reviewed-copy"   # only after review
opts=(--source "$src" --project "$lab/copy/Tee.aedt" --design TeeModel \
      --variable offset --pin-2021 "$HFSS_2021_SHA256")
ctl doctor --run-dir "$lab/check" "${opts[@]}"
run="$lab/run"
ctl launch --run-dir "$run" "${opts[@]}"
```

`doctor` may run the vendor version probes. Inspect `doctor.json` and confirm the selected site environment before launch. The GUI uses the existing Controller's `-RunScript` startup and single-threaded Relay. It can take up to 460 s to become ready. **Never launch again on a timeout** without reconciling the first attempt. Record the session ID, PID, Linux start ticks and Relay instance in `binding.json`. Keep this run exclusive; no concurrent manual edits or other clients. Retain the run path across SSH sessions.

**First launch may need an operator.** With a new private HOME, the tested build showed a window-manager hotkey warning and a Directory Options dialog *before* the Relay could report ready. Arrange authorized access to that dedicated display before launch. Review the dialogs there, verify that the project directory is private and confirm only understood settings. Do not dismiss arbitrary prompts, automate blind clicks, copy an unrelated user profile or launch a second desktop. Wait for a successful launch and inspect the binding before submitting any task.

## Reproduce the ten separate calls (dedicated GUI only)

Each `step` starts a short-lived Python client, **not** another AEDT. It binds the same process and active project and sends one isolated IronPython request. Run one line at a time and check each result. The third call must fail with the specific stale-value diagnostic; a different failure is not an acceptable negative test.

```bash
step() { ctl step --run-dir "$run" --key "$1" "${@:2}"; }
step 01 open --expect 0in
step 02 read --expect 0in
if step 03 change --expect 0.2in --value 0.1in 2>"$lab/negative.txt"; then
    echo 'Unacceptable stale write' >&2; exit 1
fi
grep -F 'stale expected value rejected' "$lab/negative.txt"
step 04 read --expect 0in
cmp "$src" "$lab/copy/Tee.aedt"
step 05 change --expect 0in --value 0.1in
step 06 read --expect 0.1in
step 07 save --expect 0.1in
sha256sum "$src" "$lab/copy/Tee.aedt"
```

Compare the original against `original_sha256` and the copy against the returned `saved_sha256`. Require a changed copy. Only after the two independent checks, set `saved` to the reviewed copy hash, then:

```bash
step 08 reopen --expect 0.1in --saved-sha256 "$saved"
step 09 read --expect 0.1in
step 10 close --expect 0.1in --saved-sha256 "$saved"
sha256sum "$src" "$lab/copy/Tee.aedt"
```

Confirm the hashes still match. Each `step-KEY/` keeps the request, submission and result. Inspect captured AEDT messages as well as the script return. Only `COMPLETED` + `RETURNED` + matching session/task/hash/identity and expected before/after values are successful. A save alone does not prove persistence. These operations do not prove solve convergence; use a **separate** [batch run](batch.md) for that.

**Recovery and shutdown.** A wait limit (`--timeout`, 160 s by default) never cancels work. If `pending.json` exists, `ctl collect --run-dir "$run"` only retrieves the previous result; it never submits. Do not reuse a key, replace a failed request with another key or clear the pending record by hand. For a missing task ID, orphan, dead PID, unexpected script failure, lease or modal prompt, stop and inspect `sessions/<id>/{session.json,status/,tasks/,logs/}` and the private copy. A released lease is different from an expired one. Controller `stop` only pauses delivery. After verifying the project is closed, end the **dedicated** desktop and display via the approved job supervisor; confirm all owned processes and licenses have been released. Never kill by process name.

For offline validation, run `python3 -B -m unittest discover -s tests` at the repository root (Python 3.10+). The suite builds both editions and runs the pinned transport and Relay task functions with a simulated desktop. It exercises the noncommercial component, but needs no AEDT license, display or remote server.

Offline tests and `check` do not certify a live installation. Qualify the dedicated GUI and the native solver separately; this example is not a signoff for arbitrary historical designs.
