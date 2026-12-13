# License boundaries / 许可范围

- **MIT** — the HFSS Skill core, including the adapter, lock file and native
  scripts. See [LICENSE](LICENSE). The repository's own build tools, tests and
  documentation outside the optional component are also MIT.
- **PolyForm Noncommercial 1.0.0** — only `optional/hfss-controller/` and its
  contents, including the Controller, IronPython Relay and schemas. This is
  source-available software, not MIT. The full repository and the combined ZIP
  include `optional/hfss-controller/LICENSE` and `optional/hfss-controller/NOTICE`.
  Preserve both when redistributing the component. Consult the full terms for
  permitted uses; contact the copyright holder for separate commercial rights.
- The core-only ZIP omits the component. No Ansys installation or license is
  supplied by either distribution.

核心及接入脚本适用 MIT。仅 `optional/hfss-controller/` 目录下的 Controller、
IronPython Relay 及其配套文件适用 PolyForm Noncommercial 1.0.0，源码可见，
不适用 MIT。分发组件时请随附该目录的 LICENSE 与 NOTICE。允许用途以许可原文为准；
如需另行取得商业使用许可，请联系著作权人。只需要 MIT 核心时，请使用不含该目录的轻量包。
