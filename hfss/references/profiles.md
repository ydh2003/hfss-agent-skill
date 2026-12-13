# Select an SSH target and AEDT installation

Use the client's OpenSSH configuration for host aliases, login names, identities and optional `ProxyJump`. Start from [the SSH example](../assets/ssh_config.example). Keep the real configuration on the client. An SSH alias identifies a login target. A separate installation profile selects the AEDT build, so the same alias can serve several builds.

On the client, inspect SSH's resolved configuration locally and connect to the selected alias. Use an absolute path with `-F` if using a separate SSH configuration file. Keep normal host-key verification enabled.

```sh
ssh -F "$ssh_config" -G "$ssh_alias"
ssh -F "$ssh_config" "$ssh_alias" 'hostname; id -un'
```

Confirm the returned identity against the project or user-provided target. Keep SSH configuration details local to the task.

## Place the helpers on the server

For 2021.1.0 use the [pinned native workflow](legacy-2021.md). If native repeated delivery is insufficient, the [optional GUI route](controller-2021.md) requires the full folder with the PolyForm Noncommercial component. Use a dedicated X11 environment for `launch`; for manual handoff the operator runs the generated script inside the selected existing GUI. Do not apply a newer profile or run the gRPC probe as a prerequisite to batch.

The client can run Windows, macOS or Linux with OpenSSH. The bundled helpers run on Linux with Bash and the selected AEDT installation's CPython. Copy [aedt.sh](../scripts/aedt.sh) and [session.py](../scripts/session.py) into the same user-owned server directory via SSH or SFTP. Start from [the installation profile](../assets/aedt-profile.example.sh) and copy it to a private shell file for each AEDT installation. The profile is executable shell content and should come from the operator.

Set `HFSS_INSTALL` to the directory reported by the selected AEDT's `GetExeDir()`. Set `HFSS_LAUNCHER` to the actual executable or an executable site wrapper that accepts the native AEDT flags. Select the matching bundled CPython, its library directory when required, and the directory containing that build's `ScriptEnv.py`. A shell launched through SSH may need the site's normal license or GUI environment sourced by the profile or launcher.

On the server, verify just the Python binding first:

```bash
bash "$helpers/aedt.sh" "$profile" probe
```

Expect an `HFSS_SESSION` record with the actual Python and ScriptEnv paths. This check imports the binding. A successful live connection and solver run provide separate evidence.

If the import fails, check the selected interpreter, Python library directory and AEDT library path together. If a site wrapper or different AEDT build is required, change the selected profile and rerun the probe. For native batch, only the launcher and its environment are needed.
