# Selected Linux gRPC sessions

Use `bash "$helpers/aedt.sh" "$profile" doctor` to check the selected interpreter and binding. This does not check a license or live server. Use an explicitly selected gRPC-enabled session or start a dedicated session in a persistent remote shell:

```bash
bash "$helpers/aedt.sh" "$profile" launch --port "$port"
```

Only use a verified access-controlled environment. Older listeners may be unauthenticated and listen on all interfaces. Do not expose them to untrusted networks. For a qualified non-graphical build add `--non-graphical`. Identify the current user's actual AEDT PID owning the listener with `ss -ltnp`, not a wrapper PID. Never adopt or close an unrelated session.

```bash
bash "$helpers/aedt.sh" "$profile" connect --pid "$pid" --port "$port"
bash "$helpers/aedt.sh" "$profile" connect --pid "$pid" --port "$port" --start-ticks "$ticks" \
  --project-file "$absolute_copy" --design "$design" --script "$helpers/variables.py"
```

The first call inspects only. Copy the start ticks from its HFSS_SESSION record. The second prints local variable expressions. For a reviewed edit add `--arg=--edits --arg="$plan"` with an absolute JSON file such as `[{"name":"w","expect":"2mm","value":"3mm"}]`. One ChangeProperty call follows all prechecks. It is not an atomic rollback guarantee. Saving is off unless `--arg=--save` is supplied; this saves the entire project, including any unrelated dirty edits. Verify persistence independently. This helper is experimental until validated on the exact solution type.

A trusted script that opens and validates its own project may use `--opens-project` instead of `--project-file` and `--design`. The script runs as `__main__`, with `oDesktop`, `oAnsoftApplication` and only explicitly repeated `--arg` arguments. Return normally: even `sys.exit(0)` counts as early termination. Require zero process exit **and** the matching final HFSS_TASK with `state=script_completed`. HFSS_SESSION means connected only. The lock coordinates these scripts, not a human switching windows. Check the target again before every write. The client releases its connection; leave user-owned sessions running.
