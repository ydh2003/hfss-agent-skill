# Linux AEDT 2021 R1 · Controller distribution check

2026-12-13 · **Scope:** the vendor Tee example on one Linux installation of AEDT
2021.1.0, CPython 3.6.8, embedded IronPython 2.7, private local storage and a
separate X11 display with a window manager. No user project or vendor software
is included. The [license boundaries](../hfss/LICENSING.md) apply to both the
repository and the generated packages.

## Manual handoff · 0.1.0a3+manual.1, protocol 1

**已有 GUI 手动接入通过限定实机验证。** 在普通方式打开的同一个 HFSS 进程中，两次分别从菜单运行当次生成的 `AttachHFSS.py`。读到了未保存的修改，换客户端后仍可继续操作。两次 `detach` 都保留原窗口、工程和未保存的值。`stop` 只暂停投递，不能可靠地交还界面。需要人工编辑时优先 `detach`，或按下文的原生暂停实验操作。见[手动接入步骤](../hfss/references/controller-2021.md)。

The test started an ordinary desktop with just the path to a private Tee copy,
without `-RunScript` or a preloaded Relay. A test harness drove the actual
menus and property grid on a private X11 display. It did not use a person's
working desktop. The harness is not part of the product. Each handoff used
**Tools → Run Script** once. Both sessions had the same PID and Linux start
ticks but different session and Relay IDs.

| Check | Observed outcome |
|---|---|
| First handoff | An unsaved grid edit from `0in` to `0.07in` appeared in `initial_read`. Reconnecting from a new SSH client returned the same binding. Twenty separate reads returned `0.07in`. |
| Guarded edits | A change expecting `0in` was rejected. The value was still `0.07in`. A change expecting `0.07in` succeeded and a new read returned `0.1in`. Closing the user-owned project was refused. |
| Controller `stop` | Submission stopped, but the GUI did not refresh reliably. An attempted edit to `0.09in` **did not take effect**. After transport `resume`, the read still returned `0.1in`. |
| Return control | `detach` returned a receipt; repeating it returned the same receipt. Further steps were refused. The GUI refreshed and the grid accepted `0.11in` without saving. |
| Second handoff | A new invitation read `0.11in`. During native `PauseScript` the grid accepted `0.12in`. After **Tools → Resume Script**, the very same Relay read `0.12in`. |
| Final detach | The project remained open with `0.12in` unsaved. Neither the original nor the copy changed on disk. Only after these checks was the test window closed without saving. |

There were **28 distinct queued tasks** across both handoffs: 27 guarded
steps (including the expected stale-write rejection) and one native pause.
Task IDs, request digests, session identities and results were checked.
A separate `launch` regression on the same build reproduced the ten-call
sequence, including save/reopen/readback. Native inventory passed; wrong
installation pin and wrong setup were rejected. No new solve was run for
this handoff test. No owned processes, project locks or test displays remained.
This does not qualify simultaneous editing, multiple open projects, arbitrary
windows, a network interruption mid-write or any other AEDT installation.

### Optional native pause experiment

This is a **lower-level Controller test**, not a `controller_2021.py pause`
command. Prefer `detach` for normal use. Test only with a trusted disposable
copy, a present operator, the checked full package, and a verified idle manual
session before detach. Use the `skill`, `run` and `ctl` from the guide. Set
`sid` to the verified `attach` session ID. Confirm no pending work or other
clients. The raw transport executes trusted scripts as the desktop user; do
not use it for project edits. The only submitted script here was one line:

```bash
transport() {
  python3 -I -B -S -c 'import sys; sys.path.insert(0,sys.argv.pop(1));from hfss_controller.cli import main;sys.exit(main())' \
    "$skill/optional/hfss-controller/src" --config "$run/controller.json" "$@"
}
ctl check
printf '%s\n' 'oDesktop.PauseScript("Manual review on a disposable test copy. Resume via Tools > Resume Script when done.")' > "$run/review.py"
transport submit "$sid" "$run/review.py" --idempotency-key native-pause
```

Submit **once** with an unused key. Record the receipt and set `tid` to its
`task_id`. Acknowledge the pause prompt in the selected window. While the task
is `RUNNING` the heartbeat may age; don't retry, detach or submit another
step. Edit the value in the grid, then select **Tools → Resume Script**.
Check `transport status "$sid" "$tid"`, then on completion inspect
`transport result "$sid" "$tid" --include-payload`. Require matching IDs and
request digest, `COMPLETED` and `RETURNED`. Use a fresh `step read` with the
confirmed value before further edits. Transport `resume` is not that menu action.

## Earlier dedicated launch and native solve · 0.1.0a3

**早期验证**：使用完整包、仓库源码各做一轮独立专用 GUI 回归，每轮十次请求，
九次正常返回，一次按预期拒绝错误旧值。首次使用新 HOME 时人工核对了启动提示；
已初始化的私有 HOME 不需要这一步。另用不含 Controller 的核心包对第一轮保存的
副本做一次新的单核求解。此结果不代表可以接管已有 GUI，也不代表已验证任意历史工程。

### What was exercised

| Input | Operation | Result |
|---|---|---|
| Core ZIP, no optional directory | Native inventory and negative checks | Recognized one DrivenModal design, one setup, one sweep and three wave ports. Wrong executable pin and wrong setup refused. GUI check reported missing component. |
| Combined ZIP, fresh HOME | Dedicated GUI via Controller 0.1.0a3, protocol 1 | The operator reviewed the window-manager warning and private project directory. The Relay then handled ten separate client calls. |
| Core ZIP, saved copy | One native `-BatchSolve` with `num=1`, then inventory, `-BatchExtract` and `collect` | Only `TeeModel:Nominal:Setup1` was requested. The export was linked to the solve, log and result tree by digest. |
| Clean Git archive, initialized private HOME | Direct `hfss/` copy, new GUI and separate project copy | Same ten calls without operator input. The final core package rechecked the previous solve and export and rejected a modified S3P copy. No second solve. |

The runtime and scripts were identical in both rounds. The only packaged change
between rounds was first-start guidance. The final combined ZIP matched the
`hfss/` source files plus a generated distribution manifest. The offline suite
also passed 20 tests, including a simulated desktop; those tests are not the
basis for the live results above.

### GUI acceptance

Follow the [ten-call sequence](../hfss/references/controller-2021.md). Within
each run all ten request hashes matched their submission and result records;
the session, process ID, process start ticks, Relay instance, project path and
design stayed fixed. The two runs used distinct processes and copies.

1. Open and read `offset=0in`. A write expecting `0.2in` failed specifically
   with a stale-value exception. The next read was still `0in` and the copy
   still matched the original file.
2. Change to `0.1in`, read back, save and verify a new file digest. Close and
   reopen the copy, read `0.1in` again, then close the project. The original
   digest did not change. No desktop messages were recorded before or after
   the calls. The intentional exception is not counted as a successful write.
3. Terminate only the dedicated job tree. The job supervisor found no remaining
   owned processes or open project locks. The solver client logged checkout
   and check-in; license-pool availability was not independently audited.

### Native solve acceptance

Follow the [pinned native workflow](../hfss/references/legacy-2021.md) on the
closed, saved copy. The first GUI session had already ended. Adaptive pass 2
had maximum ΔS 0.021586; pass 3 reached **0.012624** against a 0.02 target.
The log separately reported adaptive and interpolating sweep convergence.
`Setup1 : Sweep1` and `LastAdaptive` reported `offset='0.10000000000000001in'`.
Use the reported spelling, not the GUI display string.

The verified S3P contained Port1, Port2, Port3 in order, 50 Ω and 41 frequencies
from 8 to 10 GHz at 50 MHz intervals. At 9 GHz, S21 was **−4.813028 dB**.
Against an earlier same-parameter run on this build, the maximum absolute
complex difference was 0 across 369 exported entries (acceptance limit 1e-6).
This comparison is at exported precision, not a claim of solver determinism,
correct reference planes, or physical signoff.

This route starts its **own** desktop with a Relay; it is not external attachment
to an arbitrary desktop. The native path remains preferred whenever it suffices.
No other AEDT build, real historical design, PDK or circuit simulator was
qualified by this regression.
