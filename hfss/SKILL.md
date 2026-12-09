---
name: hfss
description: Operate Ansys HFSS or AEDT on a configured Linux server over SSH. Use for opening or editing an HFSS project, binding to a specific ScriptEnv/gRPC session, solving a setup, monitoring a native batch run, or exporting and verifying Touchstone results. Choose the AEDT installation and interface from the selected profile and task.
---

# HFSS

Use the AEDT installation and session selected by the user or project. Resolve the SSH alias before any remote operation. One SSH target can have several AEDT profiles, each with its own launcher, Python, and runtime environment. See [profile setup](references/profiles.md) for examples and a read-only SSH check.

## Choose the execution path

- For an existing project that only needs solving or extraction, use the installation's verified native batch flags. Read [batch solve and extraction](references/batch.md).
- For model edits or repeated calls against one session, use the installation's official ScriptEnv/gRPC interface where available. Read [gRPC sessions](references/grpc.md) for launch, reconnect, project/design checks, and native API use.
- For a GUI the user already opened, ask for or identify the specific gRPC-enabled session. If that GUI lacks a supported endpoint, use an explicitly selected gRPC-enabled session or a version-supported script entry point that fits the task.

The Linux AEDT 2024 R1 bundled CPython and `ScriptEnv.Connect(port)` have been observed working with an AEDT-owned gRPC session. Treat installation or API detection on a new host as static evidence until a live call succeeds. If the task uses PyAEDT, check the installed package and version against the selected AEDT build.

## Carry out the task

1. Confirm the target project, design, and setup before edits or solving. Use an isolated project copy when the task does not require changing the original. Check dependencies such as linked designs or external materials before copying.
2. Run against the selected session or a unique batch run directory. Record solver logs, the active project/design/setup, and the run-specific result paths. After a disconnect or timeout, check the task state before retrying a mutation or solve.
3. Check solver completion and convergence separately. Match the exported dataset to the requested solution and sweep, then check port count, frequency coverage and units before returning the file. See [solutions and Touchstone](references/results.md).
