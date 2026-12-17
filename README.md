# CAD-Viewer-Plot-1.0

一个给 AI Agent 用的本地 CAD（DWG/DXF）看图与**出方案本**工具。图纸只在本地解析，不上传云端。

本项目是 [NewbimAI/NewbimAI-CADViewer](https://github.com/NewbimAI/NewbimAI-CADViewer) 的 **Skill 部分增强分支**，在保留上游读图/统计/对比/测量/导出能力的基础上，新增了一套「一条指令出方案本」的出图流水线。

> **授权**：AGPL-3.0-only。基于上游 AGPL-3.0 项目修改而来，版权与署名见 [NOTICE.md](NOTICE.md) 与 [LICENSE](LICENSE)。

---

## 与上游的关系

| | 上游 | 本项目 |
|---|---|---|
| 仓库 | NewbimAI/NewbimAI-CADViewer | cooltaste/CAD-Viewer-Plot-1.0 |
| 范围 | 完整应用（Web 界面 + 服务端 + Skill） | **仅 Skill 部分**（`scripts/`、`server/`、`references/`、`shared/`） |
| 协议 | AGPL-3.0-only | AGPL-3.0-only（保持一致） |
| 核心能力 | 读图、统计、对比、测量、导出 | 全部继承 + **新增出方案本流水线与智能排序** |

感谢上游作者 **NewbimAI**（Copyright © 2026 NewbimAI）的开源工作。本项目的所有改进都建立在他们的 Skill 之上。

---

## 在 upstream 基础上优化了什么

### 1. 新增「一条指令出方案本」（`scripts/planbook.py`）

给 DWG/DXF，一条命令完成建筑/装修施工图的标准出图：

```
DWG/DXF → 识别图框 → 白底灰度 → 等比套 A3（默认）→ 编号 PNG → 合并 PDF
```

- **图框识别（标题栏数量优先）**：先按 √2 比例聚类 A 系列横版图框，再数标题栏（版权声明文字 / 图签块）。两者一致则用几何结果；不一致时以**标题栏数量为准**——因为有的设计师让两个图框共用一条边线，几何法会把它们并成一个，而标题栏数量不会骗人。无图框时自动回退成整张内容按所选纸张横版输出（四周留白 ≥1.5cm）。
- **白底灰度**：底色换纯白；AutoCAD 默认色（ACI 7，深底白线）按白底规则反转为黑；其余颜色按 `0.299R+0.587G+0.114B` 转灰度。
- **纸张套框（默认 A3 横版）**：每框等比例放入所选纸张横版、居中、留白 ≥1.5cm；默认 A3（4961×3508 @ 300dpi）。大纸张（如 A1@300dpi）会自动降 dpi 并限制长边 ≤7000px，避免爆内存。
- **输出**：`01_图名.png … N_图名.png` + `出方案本_合并.pdf`，末尾打印 `RESULT_JSON`（含 `paper` 字段）便于 Agent 汇报。

用法：

```bash
python scripts/planbook.py "图纸.dwg" --out "输出目录"
# 可选：--dpi 300 --margin-cm 1.5
#      --paper A4|A3|A2|A1  显式指定纸张（跳过交互选择）
#      --no-prompt           跳过 15 秒选择框，直接用默认 A3
#      --no-detect 整张按所选纸张  --no-sort 禁用智能排序
```

**纸张选择（默认 A3 横版）**：在真实终端运行时，会弹出 15 秒选择框，按 `1` A4 / `2` A3 / `3` A2 / `4` A1 选择，回车或超时自动用默认 **A3**；非交互环境（如 Agent 调用）不弹框，直接用 A3，需要其他幅面传 `--paper` 即可。四档均为横版：A4 29.7×21、A3 42×29.7、A2 59.4×42、A1 84.1×59.4（厘米）。

### 2. 新增智能排序引擎（`scripts/sorter.py`，默认开启）

按国内施工图出图惯例自动排定图序：

- **规则 A（单专业建筑图）**：封面 → 目录 → 设计说明 → 总平面 → 平面（一层二层…）→ 立面 → 剖面 → 大样 → 详图。
- **规则 B（多专业）**：建筑/建施 → 结构/结施 → 水电/电施 → 水施 → 暖通/暖施 → 动力/动施，每类内部按 A，一类排完再接下一类。
- **规则 C（室内设计图）**：先按楼层升序（地下→一层→二层…→屋面/阁楼），层内固定顺序：原始结构 → 墙体定位 → 平面布置 → 吊顶布置 → 地面材质 → 开关 → 电路 → 水路。
- **大样/详图**：按比例尺分母降序（`1:50` 排在 `1:10` 前）。

### 3. DWG 支持与轻量部署

- 补齐 `cadcraft-cli` 便携版挂载（DWG→DXF 转换，`--window` 局部裁切出单框）；
- 精简掉上游 GUI 主程序，只保留 CLI，减小挂载体积。

### 4. 文档增强（`SKILL.md` 第 5 节）

新增「一条指令出方案本」的模型说明，包含三条出图铁律、标题栏优先规则、智能排序规则、A3 默认与纸张选择说明，让 Agent 收到图纸即可自动执行。

---

## 目录结构（本 Skill 为平铺布局，`SKILL.md` 在第一层）

```text
CAD-Viewer-Plot-1.0/
├── SKILL.md                 ← 给模型：能力、入口、边界（含第5节出方案本）
├── skill.json               ← 机器可读清单
├── README.md                ← 本文件
├── NOTICE.md                ← 版权/署名/改动声明
├── LICENSE                  ← AGPL-3.0 全文
├── .gitignore               ← 排除图纸缓存、二进制
├── install.* / INSTALL.txt  ← 上游安装脚本
├── scripts/
│   ├── cad.mjs              ← 上游唯一 CLI 入口
│   ├── manifest.mjs
│   ├── planbook.py          ← 【新增】出方案本
│   ├── sorter.py            ← 【新增】智能排序
│   └── commands/            ← 上游 compare/measure/udo
├── server/                  ← 上游扫描器与导出模块（不含 cache）
├── references/              ← 上游命令文档
└── shared/geometry/         ← 上游几何工具
```

---

## 环境依赖

- **Node.js 20+**（上游 CLI 必需）
- **Python 3 + `ezdxf` `numpy` `Pillow`**（仅 `planbook.py` 出方案本需要）
- **`cadcraft-cli` 便携版**：上游仓库不分发转换器二进制。请从 [storytold/cadcraft releases](https://github.com/storytold/cadcraft/releases) 下载 `cadcraft-<版本>-windows-x64-portable.zip`，解压后放到 `bin/cadcraft/` 下，使 `bin/cadcraft/*/cadcraft-cli.exe` 存在。没有它时 DXF 的统计/文字/图层照常，DWG 转换与图片/PDF/出方案本导出不可用。

平台：**Windows 完整功能已实测**；macOS/Linux 仅保证 DXF 只读与导出。

---

## 安装

手动方式：把整个仓库目录注册为 Agent 的 skill（确保 `SKILL.md` 在第一层）。或使用上游安装脚本：

```bat
powershell -ExecutionPolicy Bypass -File install.ps1
```

```bash
bash install.sh
```

---

## 边界

- 只读本地文件；除非用户明确要求，不把图纸上传到任何外部服务。
- `server/cache/` 是派生缓存，不作为源码分发；`data/` 用户原图永不入库（见 `.gitignore`）。
- 本项目不含任何转换器二进制，遵守上游的闭源/第三方许可边界。

详细排障见 `references/troubleshooting.md`。
