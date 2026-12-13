# HFSS Agent Skill

**Give an agent a Linux HFSS project and get back a checked S-parameter file.** The skill uses native AEDT batch commands and ScriptEnv over SSH. The default workflow needs no persistent custom controller.

[简体中文](README.md) · English　|　[Quick start](#quick-start) · [Batch](hfss/references/batch.md) · [Live sessions](hfss/references/grpc.md) · [MIT core · PolyForm Noncommercial component](hfss/LICENSING.md)

![Three-port tee illustration and a simulated 41-point sweep from 8 to 10 GHz. S21 is −8.33 dB at 9 GHz.](docs/images/tee-sweep.svg)

## From a request to a three-port file

> `$hfss` Inspect a copy of Tee.aedt. Solve only Setup1 in TeeModel, check convergence and export Sweep1. Verify the port order, 50 Ω reference and all 41 frequencies.

The plot comes from a Linux AEDT 2026 R1 run. The first export failed **after a successful solve**: a blank variation did not select the solved data. Passing `offset='0in'` produced a valid `.s3p`.

| Question | Evidence in this example |
|---|---|
| Did the right setup run? | `inspect` lists definitions; `solve` requests only `TeeModel:Nominal:Setup1`. |
| Did it converge? | The log showed maximum ΔS of 0.00829 on pass 2, below the 0.02 target, and separately confirmed sweep convergence. |
| Is this the expected file? | `extract-existing` checks port labels, impedance and the full grid. `collect` rechecks the digest. Review physical reference planes separately. |

In a separate test, AEDT 2024 R1 exited with code `0` on an unsolved export. The helper rejected it based on the log. Process completion, convergence and file validation are separate checks.

## Experimental manual handoff

**Tested on a copy of the Tee example in Linux HFSS 2021 R1.** The agent prepares a script for a specific process. In that window, choose **Tools → Run Script → `AttachHFSS.py`** once. The agent can read unsaved values, use the same guarded `step` client and `detach` without saving or closing the project. Each new handoff needs a fresh script. There is no automatic takeover.

**Prefer `detach` for manual edits.** Controller `stop` pauses delivery, not the running GUI script. Native `PauseScript` followed by **Tools → Resume Script** also allowed an edit within the same session. See [instructions](hfss/references/controller-2021.md) and [live results and limits](docs/controller-2021-validation.md).

## Choose a distribution

- **MIT core ZIP:** native batch and supported official session APIs need no Controller. For Linux **2021 R1** follow the [pinned workflow](hfss/references/legacy-2021.md) instead of the unpinned quick start below. Build with `python3 -B tools/build_skill.py --output /path/to/core.zip`.
- **Full repository / combined ZIP:** the [Controller and IronPython Relay](hfss/optional/hfss-controller/) are included for repeated calls to one Linux 2021 R1 GUI where native delivery is unavailable. Launch a dedicated desktop or explicitly hand over an existing window with one reviewed copy open. Only `hfss/optional/hfss-controller/` is under [PolyForm Noncommercial 1.0.0](hfss/optional/hfss-controller/LICENSE), **not MIT**. Preserve the [NOTICE](hfss/optional/hfss-controller/NOTICE). Review [license boundaries](hfss/LICENSING.md) before use or redistribution.

Copy all of `hfss/` or build with `python3 -B tools/build_skill.py --with-controller --output /path/to/full.zip` (Python 3.10+, new output path). [Preflight and reproduce ten calls](hfss/references/controller-2021.md). No other checkout, pip install, automatic activation, version switching or arbitrary GUI attachment. Neither package supplies AEDT or its license.

## Quick start

1. Copy the entire [hfss/](hfss) folder into your client's skills directory, such as `.agents/skills/`. Supply your SSH alias, installation profile and project path.
2. On a licensed Linux AEDT host, prepare a [private profile](hfss/references/profiles.md) and copy the entire [scripts directory](hfss/scripts). Use CPython 3.10+ for general workflows; see the pinned 2021 R1 exceptions above.
3. From the repository root on the host, edit both paths and inspect a saved, closed, standalone project. This does not start a solve.

```bash
source /path/to/aedt-profile.sh
export HFSS_LAUNCHER="${HFSS_LAUNCHER:-$HFSS_INSTALL/ansysedt}"
project=/path/to/Tee.aedt
lab=$(mktemp -d)
python3 hfss/scripts/batch.py inspect --project "$project" --run-dir "$lab/list"
```

Read `inventory.designs`, then repeat with `--design TeeModel` and a new directory for port and sweep details. Definitions do not prove solutions exist. Stage external dependencies separately.

## Next steps

- [Solve one setup or export an existing result](hfss/references/batch.md). After a disconnect, use `status` before retrying.
- [Edit variables in a selected session](hfss/references/grpc.md). Check the PID, start time, project path and design before writing. Saving is opt-in.
- [Review the network](hfss/references/results.md) before using it in a circuit. See the companion [ADS Agent Interface](https://github.com/ydh2003/ads-agent-interface).

**v0.2.0-alpha.1** · The example used Direct solver settings compatible with manual HPC. The 2024 R1 test covered inventory and error detection; licensing blocked a fresh solve there. Verification covers labeled Touchstone 1.x S data with one positive real reference impedance. The offline suite `python -B -m unittest discover -s tests` exercises the noncommercial component on a simulated desktop; no AEDT is needed.

**Earlier 2021 R1 launch and solve tests:** The combined ZIP and a clean repository copy each ran ten requests on a dedicated GUI, including stale-write rejection and save/reopen/readback. A new HOME may need first-start prompts acknowledged. A separate single-core solve with the core ZIP produced a 41-point, three-port network. See [validation and limits](docs/controller-2021-validation.md) and the [later-build session guide](hfss/references/grpc.md).
