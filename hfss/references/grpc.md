# Use a specific AEDT gRPC session

Run the client code on the AEDT host via SSH. For a Linux 2024 R1 installation using the bundled DesktopPlugin binding, the profile uses `HFSS_CONNECT_STYLE=port`. For bindings that document `Connect(machine, port)`, the helper can use `HFSS_CONNECT_STYLE=host-port`. Use matching Python, binding and installed edition. Use the site's supported transport for the chosen build. A plain TCP listener on older AEDT builds can be unencrypted and unauthenticated. Keep its ingress restricted to the intended environment.

1. To create a session, choose a free port and launch AEDT through the profile from a remote terminal that will stay open or an existing job/session manager. The launcher runs in the foreground, so subsequent calls go through another SSH connection. For a user-selected session already serving gRPC, use its explicit port and PID instead.

   ```bash
   bash "$helpers/aedt.sh" "$profile" launch --port "$port"
   # For a build and task that support a headless session:
   # bash "$helpers/aedt.sh" "$profile" launch --port "$port" --non-graphical
   ```

   Keep the site's normal license environment and user setup. If AEDT starts but the listener does not appear, check the launch log and GUI for first-run or license dialogs before trying another port.

2. Identify the AEDT process that owns the chosen listener. Inspect the launch log and the current user's AEDT processes. Use `ss -ltnp` or `netstat -lntp` to associate the port with a PID. Use the actual AEDT PID when a wrapper starts a child. Then connect read-only:

   ```bash
   bash "$helpers/aedt.sh" "$profile" connect --port "$port" --pid "$pid"
   ```

   Use the resulting `HFSS_SESSION` record to confirm executable directory, version, PID and process start ticks. Project and design are null in an empty session. A wrong PID, stale start value, mismatched installation or missing listener stops the helper before it runs a task script. The helper releases its client connection at the end of each successful attach.

3. Reconnect with the same PID, port and start ticks to run a trusted script. Pass the expected active project and design when the task depends on them. A script that opens its own project should check the full project path and explicitly select and verify the target design before changing it. The helper supplies `oDesktop` in the script.

   ```bash
   bash "$helpers/aedt.sh" "$profile" connect \
     --port "$port" --pid "$pid" --start-ticks "$start_ticks" \
     --project "$project" --design "$design" --script "$script_path"
   ```

   Use ordinary AEDT calls, for example `oDesktop.OpenProject(path)` for an isolated copy or `project.SetActiveDesign(name)` to select a named design. Confirm the current HFSS solution type and analysis setup. Prefer the target build's script recorder or scripting reference for object edits, setup options and solves. See [results](results.md) for completion and export.

Serialize changes against one GUI session. If a request timed out or SSH dropped, check AEDT messages, the solver and output files before a retry. When done with a task-owned session, close it from the GUI or through its job/session manager after saving any requested changes. Leave user-owned sessions available.

[Ansys Desktop API](https://aedt.docs.pyansys.com/version/stable/API/_autosummary/ansys.aedt.core.desktop.Desktop.html) · [Ansys gRPC transport modes](https://aedt.docs.pyansys.com/version/stable/Getting_started/ClientServer.html)
