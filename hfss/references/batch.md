# Guarded batch runs

On the Linux host, source the profile and set `HFSS_LAUNCHER` to an absolute executable that accepts AEDT flags. Use a trusted self-contained, saved .aedt, not an open project. The helper copies only that file and, for extract-existing, its sibling .aedtresults. Linked designs, external libraries, archives and unusual directory conventions need separate staging. Check free space before copying results. Use CPython 3.10+, not embedded IronPython, for batch.py. Each run directory must not yet exist.

```bash
source "$profile"
export HFSS_LAUNCHER="${HFSS_LAUNCHER:-$HFSS_INSTALL/ansysedt}"
python3 "$helpers/batch.py" inspect --project "$project" --run-dir "$new_listing"
python3 "$helpers/batch.py" inspect --project "$project" --design "$design" --run-dir "$new_detail"
```

Use the first call to discover designs, the second for setup/sweep and excitation metadata. These are definitions, not proof of solved data. Native `-ng -BatchExtract` is restricted; the inventory getters were exercised on Linux 2024 R1 only. Select one explicit nominal setup; confirm resources, license and setup scope before running. Use a scheduler or persistent shell for long work.

```bash
python3 "$helpers/batch.py" solve --project "$project" --design "$design" --setup "$setup" --cores 1 --run-dir "$new_solve"
```

Requires a successful exit, no recognized error, normal completion and fresh per-design results. This is not convergence evidence. Review log scope, adaptive passes and achieved criteria (where applicable ExportConvergence and ExportProfile). `converged: null` is unknown. The targeted 2024 R1 command is `-ng -BatchSolve Design:Nominal:Setup project.aedt`; other versions may require a scoped copy. Do not automatically fall back to solving the entire project. In one Linux 2021 R1 environment `-ng -RunScriptAndExit` failed before playback.

Only after checking the solution, point this separate command at the solved .aedt **in the solve directory** or a previously solved project. Provide an absolute JSON spec: `{"setup":"Setup1","sweep":"Sweep1","variation":"","ports":["Port1","Port2"],"ohm":50,"freq_hz":[1000000000,2000000000]}`. Use the exact variation, expected exported labels and complete frequency grid. The example is illustrative, not universal.

```bash
python3 "$helpers/batch.py" extract-existing --project "$solved_copy" --design "$design" --spec "$spec" --run-dir "$new_export"
python3 "$helpers/batch.py" status "$new_export"
python3 "$helpers/batch.py" collect "$new_export"
```

Only driven networks, positive real renormalization and explicit Touchstone 1.x S RI/MA/DB with `! Port[1] = name` labels are supported by this verifier. Missing labels require an independently reviewed mapping, not invented names. No interpolation. Verify physical terminal order, reference plane and provenance separately. `collect` rehashes the network. Failed AEDT commands can return zero: inspect status.json, logs, receipt and artifact. A stale running state or deadline (optional --timeout seconds) is not proof of termination. Reconcile before retrying.
