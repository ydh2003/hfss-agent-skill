# Native batch solve and extraction

Confirm `BatchSolve`, `BatchExtract` and any switches against the selected AEDT build or prior run evidence. On Linux AEDT 2021 R1, `-ng -BatchSolve` and `-ng -BatchExtract` are established routes. The `-ng -RunScriptAndExit` combination failed before script execution in that environment. Check exact-version support if another task needs a startup script.

Copy the project and required external dependencies to a unique run directory. Inspect enabled designs and setups before using `BatchSolve` on a multi-design project. Use a copy scoped to the intended designs and setups when the build's batch command solves every enabled one. Keep an untouched copy of the source when investigating a project conversion issue.

Use the site launcher with its normal environment. For the tested 2021 R1 flag ordering:

```bash
source "$profile"
aedt_launcher="${HFSS_LAUNCHER:-$HFSS_INSTALL/ansysedt}"

"$aedt_launcher" -ng -BatchSolve -monitor -LogFile "$run_dir/solve.log" \
    "$project_copy" > "$run_dir/solve.stdout" 2>&1

# After verifying completion, run an extraction script written for this build's runtime.
"$aedt_launcher" -ng -BatchExtract "$extract_script" \
    "$project_copy" > "$run_dir/extract.stdout" 2>&1
```

Check the solve exit code and logs before starting extraction. Set cores, memory, scheduler and license behavior according to the site and task. For a long solve use the site's job runner or a persistent remote shell. Preserve the run directory and solver identity for follow-up if the connection drops.

The extraction script should select the intended project and design and write an explicit artifact path. Use the build's native scripting runtime for that script. Check [results](results.md) for verification and handoff.
