# Linux AEDT 2021 R1 · Controller distribution check

2026-12-13 · **Scope:** the vendor Tee example on one Linux installation of AEDT
2021.1.0, CPython 3.6.8, embedded IronPython 2.7, private local storage and a
separate X11 display with a window manager. No user project or vendor software
is included. The [license boundaries](../hfss/LICENSING.md) apply to both the
repository and the generated packages.

**中文摘要**：使用完整包、仓库源码各做一轮独立专用 GUI 回归，每轮十次请求，
九次正常返回，一次按预期拒绝错误旧值。首次使用新 HOME 时人工核对了启动提示；
已初始化的私有 HOME 不需要这一步。另用不含 Controller 的核心包对第一轮保存的
副本做一次新的单核求解。此结果不代表可以接管已有 GUI，也不代表已验证任意历史工程。

## What was exercised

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

## GUI acceptance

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

## Native solve acceptance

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
