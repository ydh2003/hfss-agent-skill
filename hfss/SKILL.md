---
name: hfss
description: Inspect Ansys HFSS/AEDT projects, run a named setup on Linux, edit variables in a selected ScriptEnv session and export or verify Touchstone networks over SSH.
---

# HFSS

Resolve the user's SSH alias and [installation profile](references/profiles.md). Copy the **entire scripts directory** to a private directory on that host. Do not guess a running GUI from its name. Keep real configuration outside the checkout.

1. Prefer [isolated batch](references/batch.md) for inventory, solving and extraction. Inventory before changing anything. Identify the exact design, solution type, setup, sweep and variation; validate external dependencies before copying. Use a new run directory each time. For fresh exports prefer `--from-solve`; for compatible automatic solver selection check `--auto-hpc`.
2. Only for live edits or repeated interaction, use [ScriptEnv/gRPC or local PyAEDT UDS](references/grpc.md). Check PID, start ticks, installation, canonical project path and design. Work on a copy unless explicitly editing live. A normal script return is not a solve receipt.
3. Separate completion, convergence and [network verification](references/results.md). Report the evidence level, artifact and limitations. Inspect status and logs after any interruption; never blindly repeat a mutation or solve.

Linux 2024 R1 is the reference for the bundled CPython and native inventory. Verify any other build and any optional PyAEDT environment independently. Never change a vendor installation to satisfy a helper.

Older designs: [native 2021 R1 guard and dedicated GUI tasks](references/legacy-2021.md). Use a reviewed installation pin and a single-scope inventory. Never drop the guard or upgrade a project on failure.
