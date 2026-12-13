# Native Linux 2021 R1

The batch helper refuses recognizable native 2021 R1 inputs without a pin. This guarded route is for reviewed, self-contained, **native 2021 R1** text projects, not a converter. Preserve original project and result hashes, confirm all external references first, and never use a newer release as a fallback. Desktop 2021.1.0 and the client Python 3.6.8 were exercised together on Linux; the embedded runtime was IronPython 2.7.4. Do not import the client tools inside AEDT. Use one helper directory from one candidate.

1. Set `HFSS_INSTALL` to the real Linux64 directory, `HFSS_LAUNCHER=$HFSS_INSTALL/ansysedt` and the site-approved **2021** licensing environment. Verify the installation owner, launch wrapper, product.info, build, binary and script environment before trusting the executable SHA-256; never automatically learn a pin at run time. `-help` is graphical. No external `ScriptEnv.Connect` was found on the tested installation. A display-free `-ng -BatchExtract` did work.
2. Use an approved supervisor with a remote wall-time limit, a unique working directory, and no unowned GUI. Run the following against a reviewed standalone file; all output directories must be new. Set `helpers`, `pin`, `file`, `design`, `setup` and `lab` explicitly. Check the actual inventory before solving. A guard failure means **stop**, not retry without the pin.

```bash
b() { op=$1; shift; python3 -B "$helpers/batch.py" "$op" --pin-2021 "$pin" --design "$design" "$@"; }
b inspect --project "$file" --run-dir "$lab/list"
b solve --project "$file" --inventory-status "$lab/list/status.json" --setup "$setup" --cores 1 --run-dir "$lab/solve"
b inspect --project "$lab/solve/Example.aedt" --with-results --run-dir "$lab/observed"
# After reviewing both logs, variations, ports, convergence and sweep, supply an absolute spec path.
b extract-existing --project "$lab/solve/Example.aedt" --spec "$spec" --from-solve --run-dir "$lab/export"
python3 -B "$helpers/batch.py" collect "$lab/export"
```

Replace `Example.aedt` by the actual staged basename. The conservative solve requires one design, one setup, one sweep and a matching inspected input; it rejects multi-scope projects rather than guessing. Check for non-target results and explicitly review convergence. For historical solutions omit `--from-solve` and use a **different** independent staging directory. Compare complex matrices on the exact grid; do not substitute a cached result for a new solve. In the Tee trial, `0.1in` was stored as `offset='0.10000000000000001in'` in the solved variation. Use `ListVariations` verbatim. A failed empty export returned zero in the vendor process.

## Optional repeated GUI calls

The full repository includes the separately licensed Controller and IronPython Relay; the MIT core ZIP omits them. Use the [optional component guide](controller-2021.md) for packaging and `check`. For an existing window with one reviewed copy open, use `prepare-attach` → operator Run Script → `attach` → `step` → `detach`. Both routes use the same project checks and `collect` for pending steps. The native route above never imports the component. The protocol details below are for review, not an instruction to manually re-submit a pending operation.

### Dedicated launch only

The sequence below is for `doctor` and `launch` in an isolated, Controller-owned session when native repeated delivery is unavailable. `legacy_task.py` is plain in-process code, not a launcher. Stage a privately owned copy in a new directory, audit libraries, result links and permissions, then create `.reviewed-copy` there to attest review. Use its real absolute path, never a shared directory. The marker is not a security boundary. Stage any referenced documentation if a modal prompt would block playback. Use a dedicated X11 display with a window manager. Verify Controller readiness, start ticks and Relay ID **on every submission**. The tested Controller runs IronPython in isolated namespaces. For each task submit the source followed by `result = run_legacy(oDesktop, request)` with a literal request, for example:

```python
request = dict(action='open', pid=PID, install=INSTALL, copy_dir=DIR,
               project=DIR+'/Example.aedt', design='TeeModel', variable='offset', expect='0in')
```

Only in launch mode, send `open`, `read`, `change` (add `value`), `read` (new `expect`), `save`, `reopen`, `read`, `close` as **separate** tasks. For reopen and close attest `saved=True` only after the saved file and hash have been checked. Check session, task ID, request hash, transport `COMPLETED`, execution `RETURNED`, result and independent on-disk readback. Stale values must raise before mutation. Never close a user's project. A lease, stop or client timeout does not terminate the process. Reconcile before any retry and use a supervisor that only terminates the dedicated job tree.

Scope: a vendor Tee fixture, not a user design or arbitrary GUI attach. Trial: 3 wave ports, 41 points 8–10 GHz, ΔS 0.0086928 and 0.012624 against 0.02, both interpolating sweeps converged. This is not a physical signoff.
