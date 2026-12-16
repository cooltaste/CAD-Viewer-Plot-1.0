# 版权与署名声明（NOTICE）

本项目 `CAD-Viewer-Plot-1.0` 是基于上游开源项目修改而成的衍生作品，依据 AGPL-3.0-only 授权分发。

## 上游来源

- **项目**：NewbimAI-CADViewer
- **仓库**：https://github.com/NewbimAI/NewbimAI-CADViewer
- **作者 / 版权所有**：NewbimAI
- **版权声明**：Copyright © 2026 NewbimAI
- **许可证**：AGPL-3.0-only（见 [LICENSE](LICENSE)）

本项目保留了上游 Skill 的绝大部分源码（`scripts/cad.mjs`、`scripts/manifest.mjs`、`scripts/commands/`、`server/`、`references/`、`shared/`、`skill.json`、安装脚本等），未作修改的部分版权归上游作者所有。

## 本项目新增与修改

- **新增**：`scripts/planbook.py`（一条指令出方案本：图框识别、白底灰度、A4 套框、PNG 编号、PDF 合并）
- **新增**：`scripts/sorter.py`（施工图智能排序规则 A/B/C）
- **修改**：`SKILL.md`（新增第 5 节「一条指令出方案本」说明）
- **修改**：`README.md`（重写为本项目门面，说明与上游关系及改动）
- **新增**：`NOTICE.md`、`.gitignore`

新增代码版权归本项目贡献者所有，并同样以 AGPL-3.0-only 授权。

## 第三方组件

`cadcraft-cli`（MIT OR Apache-2.0）等第三方组件不由本项目分发，请使用者自行从上游获取并遵守其许可。上游项目的第三方组件说明见其 `THIRD-PARTY.md`。

## 合规说明

依据 AGPL-3.0 第 5 节，分发修改版须以相同协议公开对应源码并保留版权声明。本项目以公开仓库形式提供完整源码，符合该义务。若上游作者认为署名或授权有误，请通过 GitHub issue 联系，我们将及时更正。
