# Guarded batch runs

On the Linux host, source the profile and set `HFSS_LAUNCHER` to an absolute executable that accepts AEDT flags. Use a trusted self-contained, saved .aedt, not an open project. The helper copies only that file and, for extract-existing or inspect --with-results, its sibling .aedtresults. Linked designs, external libraries, archives and unusual directory conventions need separate staging. Check free space before copying results. Use CPython 3.10+, not embedded IronPython, for batch.py by default. The [guarded 2021 route](legacy-2021.md) was separately exercised on a 3.6.8 client. Read it before opening a native 2021 project; that route requires an installation pin. Each run directory must not yet exist.

```bash
source "$profile"
export HFSS_LAUNCHER="${HFSS_LAUNCHER:-$HFSS_INSTALL/ansysedt}"
python3 "$helpers/batch.py" inspect --project "$project" --run-dir "$new_listing"
python3 "$helpers/batch.py" inspect --project "$project" --design "$design" --run-dir "$new_detail"
```

Use the first call to discover designs, the second for setup/sweep and excitation metadata. These are definitions, not proof of solved data. Native `-ng -BatchExtract` is restricted; the inventory getters were exercised on Linux 2024 R1 and 2026 R1. Select one explicit nominal setup; confirm resources, license and setup scope before running. Use a scheduler or persistent shell for long work.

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

## AEDT 2026 R1: auto scheduling and linked export

A setup that chooses Direct/Iterative automatically can reject manual HPC settings. Do **not** silently change its solver type or retry. If this design and build support automatic HPC, add `--auto-hpc --cores 1` to `solve`. This sends `-Local -auto -machinelist list=localhost:-1:1:90%:0`, with the requested local core count substituted. Verify the cores and scheduling mode in the actual log. See the installed HFSS Help, Getting Started with Electronics Desktop, `-Auto` and `-MachineList`. This is not a cluster submission option.

For a new solution, point `extract-existing --from-solve` to the solved copy **in its original run directory**. The helper checks project, design, setup, the prior log, post-solve project hash and complete results file tree before extraction. It rechecks the copied inputs. Allow for the I/O cost of hashing large results. On success the export records `solve_id`, `solve_log_sha256`, `results_sha256` and `solve_evidence`. Plain `extract-existing` is still available for historical results, with no claim to a particular run. Receipts assume a trusted private directory, not signed provenance.

Linux AEDT 2026.1.0, a standalone vendor Tee example: `TeeModel:Nominal:Setup1`, `Sweep1`, `offset='0in'`, three ports `Port1` to `Port3`, 50 ohms, 41 points from 8 to 10 GHz in 50 MHz steps. The empty variation was rejected despite a successful solve; use the actual solved variation, not an assumed blank string. `evidence` counts explicit scoped adaptive and interpolating completion messages and captures the last reported pass and max delta S for this log format. The counts are not general convergence judgments: consider solution type, expected number of sweeps, final criteria and warnings. Continue to treat `converged: null` as unassessed.


For existing driven HFSS results, `inspect --design NAME --with-results` makes a separate verified copy of the sibling results and calls `Solutions.ListVariations` for each defined `LastAdaptive` and sweep. Distinguish missing/failed queries from an empty array. Use the exact solved variation string, including units and quotes, for `extract-existing`. A listed variation is not proof of convergence or freshness. On Linux 2026 R1 a two-design/two-setup test produced variations only for the selected setup's LastAdaptive and Sweep1. Other design and setup definitions were still present; file names and setup labels alone were not proof of a solve.
