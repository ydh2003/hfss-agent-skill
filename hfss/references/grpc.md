# Selected Linux gRPC sessions

This is not a universal 2021 R1 attachment recipe. Where `ScriptEnv.Connect` is absent, use [native batch](legacy-2021.md) or, only for repeated GUI requests, the [optional licensed Controller](controller-2021.md).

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

## Optional PyAEDT route for local Linux UDS

The TCP ownership check in `session.py` deliberately does not accept a Unix socket. Do not disable it or expose a TCP listener to work around this. In a separate CPython 3.13 environment, PyAEDT 1.11.0 plus Typer 0.29.3 worked with Linux AEDT 2026.1.0 using local secure gRPC (UDS). Set `ANSYSEM_ROOT261` for this exact installation. Keep vendor Python unmodified. Use the same account on the host running AEDT.

1. Start an isolated non-graphical instance only after confirming local secure transport for this build. Use `pyaedt --json session list` to identify the dedicated PID, version and port identifier. Recheck OS ownership, process start time and installation. Do not select the first process or assume older builds use UDS.
2. On this dedicated instance use `pyaedt --json project open "$copy" --port "$port"` then `pyaedt --json project list --port "$port"`. The open response can echo the requested path, so this alone does not prove identity.
3. In a separate process use `Desktop(version='2026.1', new_desktop=False, close_on_exit=False, non_graphical=True, aedt_process_id=pid, port=port)` from `ansys.aedt.core`. Recheck `app.odesktop.GetProcessID()`, `GetActiveProject()` path plus name and active design against the expected copy before editing. Reuse `variables.change(design, edits)` for a group of local edits. Validate saves independently by reopening only a dedicated copy. In `finally`, release your client with `app.release_desktop(close_projects=False, close_on_exit=False)`. Confirm the session still exists. Only an owner may terminate its own test session.

This is a tested alternative, not a new required dependency. Installing PyAEDT does not establish that PyAEDT-MCP, its graphics dependencies or a live MCP connection work on that host.

PyAEDT 1.11.0 CLI specifics: `pyaedt --json export config --port "$port" --project Tee --design TeeModel --output "$new_json"` returned setup and boundary data. `pyaedt --json run task.py --port "$port"` in ordinary CPython mode ran a child interpreter; it did **not** inject a bound desktop. Supply the verified PID and port to your trusted child explicitly and recheck the project there. In a separate test `Hfss.export_touchstone` with the solved `offset` variation and 50-ohm renormalization matched native BatchExtract over all 369 complex values (maximum absolute difference below 2e-15). This does not establish compatibility for other builds or mixed-mode data.

## Optional PyAEDT-MCP via stdio

A Linux 2026 R1 qualification used CPython 3.13.18, `ansys-aedt-mcp==0.6.1`, `pyaedt==1.11.0` and a separate virtual environment. Use a host-approved interpreter and package source. Run `ansys-aedt-mcp --transport stdio` in the selected host environment; do not start an HTTP listener. Pass the selected `ANSYSEM_ROOT261` explicitly to the child. The test client initially omitted this variable and got a false negative from `check_aedt_installed`. Do not forward the entire shell or save private variables in a shared configuration.

1. Start with no implicit connection. Call `check_aedt_installed`, `check_aedt_status`; match the dedicated session's PID and port to the prior independent check. Do not rely on discovery order.
2. `connect_to_aedt` takes the explicit port, version, non-graphical flag, project and design names. Omit `app_type` on attach: in this version it can create a design. Validate `list_projects` and `list_designs`. Names alone are not path bindings. Use a private copy and independently check its path before writes.
3. `export_config` to a new absolute JSON path returned the requested setup in the test. Call `disconnect_from_aedt` with `close_projects=false` and `close_desktop=false` and check the original process again. The test client reconnected via the CLI before retiring its own desktop. No live user session was adopted.

This verifies discovery, attach, inspection and configuration export, not arbitrary MCP tool execution. The server can execute code: use it only with trusted clients and scripts. A second Linux host with glibc 2.17 could run PyAEDT but could not resolve the graphics dependency `pdf-oxide` with binary wheels alone. Do not replace shared libraries for this optional route.
