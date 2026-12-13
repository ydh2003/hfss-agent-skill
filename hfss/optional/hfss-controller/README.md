# HFSS Controller + IronPython Relay

This optional runtime is **not covered by the Skill's MIT license**. The files in
this directory are source-available under [PolyForm Noncommercial 1.0.0](LICENSE).
Keep the license and [required notice](NOTICE) with redistributed copies. Contact
the copyright holder for commercial licensing. No AEDT or IronPython binaries,
licenses, project files, site profiles or server credentials are included.

This experimental 0.1.0a3+manual.1 build adds a one-use in-GUI handoff and
cooperative detach to the Controller 0.1.0a3 runtime, protocol 1 (base revision
`891915aec1cad6b3d4a6dcf125ba3b8fc848ae34`). The Relay is in
`src/hfss_controller/resources/hfss_relay.py`. The lock in the Skill pins each
file, including LICENSE and NOTICE. Do not mix revisions or install over a live copy.

For a dedicated Linux AEDT 2021 R1 GUI, use the [Skill guide](../../references/controller-2021.md).
Do not start the Relay directly. Only trusted, authorized users should have access
to the session directory: queued scripts run as the desktop user. The transport is
not a sandbox. Native batch operations do not import or need this directory.
