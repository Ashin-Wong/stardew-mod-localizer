<h1 align="center">🌾 星露谷 Mod 汉化流水线</h1>

<p align="center">把英文 mod 一键变中文 · 纯 Python 标准库 · 离线可跑 · 改前自动备份</p>

<p align="center">
  <a href="LICENSE"><img alt="license" src="https://img.shields.io/badge/license-MIT-2ea44f"></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-3776AB">
  <img alt="platform" src="https://img.shields.io/badge/platform-Windows-0078D4">
  <img alt="deps" src="https://img.shields.io/badge/dependencies-0-brightgreen">
  <img alt="offline" src="https://img.shields.io/badge/offline-ready-lightgrey">
</p>

## ⚡ 一键开跑

1. **拿到仓库**：`git clone https://github.com/Ashin-Wong/stardew-mod-localizer`，或右上角 **Code → Download ZIP** 解压。
2. **在仓库目录里打开一个能执行命令的 AI**：Claude Code、Codex、Cursor、豆包电脑版、TRAE、ChatGPT 桌面版都行。
3. **粘贴下面整段**，只把 `<Mods 路径>` 换成你的 Mods 文件夹，剩下等它跑完、重启游戏即可。

```text
你是帮我把星露谷英文 mod 汉化成中文的执行代理。工具目录就是当前仓库根目录（里面有 一键汉化.py；如果当前目录没有，先执行 git clone https://github.com/Ashin-Wong/stardew-mod-localizer 再进去），Mods 目录是 "<Mods 路径>"。直接动手不要问我确认：① 在工具目录执行 python 一键汉化.py 准备 "<Mods 路径>"；② 读 工作区/AI指令.md 并严格照它执行——note 写「官方原句」的 zh 不许改、写「记忆库」的一致优先，其余 zh 为空的 entries 翻成简体中文，{{...}}、{0}、%value、$h、#$e# 等占位符和 terms 里的官方译名一个字都不许动，只改 zh 字段，UTF-8 无 BOM 存回原路径；条目多就先 python 一键汉化.py 分段，逐批处理 工作区/批次/*.json 再 合并；③ 依次跑 润色、安装、体检，体检里哪条不通过就修哪条再重跑，直到全过，然后跑 名称 并按官方译名给出中文 mod 名执行 名称安装（默认写成「中文名（English）」）；④ GMCM 配置界面里如果还有英文选项名或英文 NPC 名字，用 dll文案.py 列表/翻译 和 powershell dll_npc_name.ps1 -Action check|patch 补掉；所有自动生成的 .bak 一个都不许删；⑤ 最后汇报：动了哪些 mod、各改多少条、体检结果、哪些写死在 content.json 改不了、哪些要重启游戏才生效。禁止改 mod 里其它文件、禁止碰 UniqueID 和 config.json；如果你不能执行命令或读写本地文件，就只输出我该逐条运行的命令和待填的 json，不许假装完成。
```

<sub>代码块右上角可一键复制 · AI 不能执行命令时会退化成把命令列给你，不会假装完成 · 翻译规则全在工具自动生成的 `工作区/AI指令.md`，工具更新后无需改提示词</sub>

---

## 它做什么

星露谷 mod 的英文一般藏在四处，工具逐类处理：

| 位置 | 做法 | 结果 |
| --- | --- | --- |
| `i18n/zh.json`（含 `smapi-internal`） | 补缺键、写中文 | 纯中文，游戏直读 |
| `manifest.json` 的 `Name` | 改显示名 | `NPC 地图位置（NPC Map Locations）` |
| `.dll` 里 `#US` 硬编码文案 | 原地替换，长度前缀与堆布局不动 | 中文，剩余字节补空格 |
| GMCM 里显示内部 ID 的 NPC 名单 | `dll_npc_name.ps1` 改 IL，读官方 `Strings/NPCNames` | 阿比盖尔、亚历克斯… |

**绝不碰**：`UniqueID`、存档、`config.json` 里的值、别的 mod 的文件。写盘前先留 `.bak`，`撤销` 可回滚。

## 命令速查

| 命令 | 作用 |
| --- | --- |
| `准备 <Mods>` | 扫描 mod，生成清单 + AI 任务书 + 现状报告 |
| `分段` / `合并` | 条目多时抃小批（默认 30 条），逐批翻完再回灌 |
| `安装` / `体检` | 写 `zh.json` 并回读校验（键数、占位符、编码）；`--dry-run` 只校验不写盘 |
| `名称` / `名称安装` | 收集 / 写入中文 mod 名，默认「中文名（English）」 |
| `润色` / `纯中文` | 挑出翻译腔句子供二改 / 清掉旧的中英并排尾巴 |
| `撤销` / `自检` | 用 `.bak` 还原 / 证明只用标准库、能否找到 Mods |

<details>
<summary><b>▶ 不想交给 AI：自己一步步跑</b></summary>

```
python 一键汉化.py 准备 "D:\SteamLibrary\steamapps\common\Stardew Valley\Mods"
（把 工作区/AI指令.md 整段交给任意 AI，让它按格式填 zh 存回）
python 一键汉化.py 合并
python 一键汉化.py 安装
python 一键汉化.py 体检
```

Windows 下也可直接双击 `1_扫描准备.bat` → `2_安装进游戏.bat` → `3_体检.bat`。不传 Mods 路径时按 Steam 常见路径自动找。

图文版使用手册（在线）：https://4mj4gp70x4fpr.doubao.link/app/app_17mhggjn300

</details>

<details>
<summary><b>▶ .dll 深水区：改 #US 硬编码文案</b></summary>

```
python dll文案.py 列表  <某个.dll>               # 看有哪些字符串、每条能放几个字
python dll文案.py 翻译  <某个.dll>  对照表.json   # 原地换中文，自动 .bak
python dll文案.py 还原  <某个.dll>
powershell dll_npc_name.ps1 -Action check|patch|restore -Dll <NPCMapLocations.dll>
```

`#US` 堆每条容量按原文分配，中文塞满后没多余字节放英文；mod 升级会整包覆盖，需重打补丁。

</details>

<details>
<summary><b>▶ 「带不带英文」怎么判</b></summary>

只看一件事：这个位置能不能直接改语言文件。

- 能改（`i18n/zh.json`）→ 纯中文
- 不能改（`manifest.json` 的 `Name`、`.dll` 的 `#US`）→ 中文名（English）或保留原文对照

原因：同一句里两种语言会把 GMCM 的按钮行撑出边框，`#US` 条目容量也不够。

</details>

<details>
<summary><b>▶ 可选数据文件（本仓库不附带）</b></summary>

`术语表.csv`（官方译名词表）与 `官方对照.csv`（官方整句中英对照）由**游戏本体的官方文本**整理而来，版权属于游戏作者，所以不随仓库分发。

没有它们也能跑：`准备` 会跳过官方库匹配，直接进 AI 翻译。自己整理一份放脚本同目录、用上面这两个文件名，就会被自动读进去。

</details>

<details>
<summary><b>▶ 合规与风险</b></summary>

- 只改自己机器上的 mod，改前留 `.bak`
- 不随附、不重分发任何 mod 的代码或资源；改过的 `.dll` 不要对外传
- 译文仅供个人使用；想公开发布先看 mod 作者许可（不少 mod 不允许转载译文）

</details>

<details>
<summary><b>▶ 目录结构</b></summary>

```
一键汉化.py          命令行主入口（准备/安装/体检/名称…）
汉化流水线.py        内核：扫描、抽取、写入、校验、双语规则
dll文案.py          .dll 里 #US 堆字符串的原地替换
dll_npc_name.ps1    GMCM 里 NPC 名单显示英文时改 IL
*.bat               双击即用的三个入口
examples/           三个假 mod，可跑 python 一键汉化.py 自检 examples\Mods
工作区/             运行产物（清单、批次、记忆库、报告），已 gitignore
```

</details>

## 许可

MIT，见 [LICENSE](LICENSE)。作者署名可自行替换成你的名字或 GitHub 昵称。

<details>
<summary><b>English</b></summary>

A dependency-free toolkit that localizes Stardew Valley mods into Chinese: fills `i18n/zh.json`, rewrites `manifest.json` display names, patches hard-coded `#US` strings inside mod DLLs in place, and fixes NPC lists showing internal IDs in Generic Mod Config Menu. Every write is backed up first. Python standard library only, offline-ready, Windows-focused.

**Fastest path**: clone the repo, open any command-capable AI agent in the repo folder, paste the prompt block at the top of this README, replace `<Mods 路径>` with your Mods folder, let it run. Official game text tables are **not** bundled; supply your own `术语表.csv` / `官方对照.csv`. Licensed MIT.

</details>
