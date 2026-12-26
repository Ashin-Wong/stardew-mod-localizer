<h1 align="center">🌾 星露谷 Mod 汉化流水线</h1>

<p align="center">把英文 mod 一键变中文 · 纯 Python 标准库 · 离线可跑 · 改前自动备份</p>
<p align="center">只写译文，不碰游戏文件、不改 mod 代码</p>

<p align="center">
  <a href="LICENSE"><img alt="license" src="https://img.shields.io/badge/license-MIT-2ea44f"></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-3776AB">
  <img alt="platform" src="https://img.shields.io/badge/platform-Windows-0078D4">
  <img alt="deps" src="https://img.shields.io/badge/dependencies-0-brightgreen">
  <img alt="offline" src="https://img.shields.io/badge/offline-ready-lightgrey">
</p>

## ⚡ 一句话开跑

把下面两句里第二行的尖括号换成你的 Mods 路径，整段发给任意能执行命令的 AI（Claude Code、Codex、Cursor、豆包电脑版、TRAE、ChatGPT 桌面版都行）：

```text
请帮我根据 GitHub 项目：https://github.com/Ashin-Wong/stardew-mod-localizer 的 AI任务书.md 执行翻译。
我的 mod 文件夹路径是：<粘贴你的 Mods 完整路径>
```

- 流程、翻译规则、校验标准、dll 进阶全在 [**AI任务书.md**](AI任务书.md)，AI 会自己读，你不需要再看。
- 本地还没有仓库没关系，任务书里会让它先 `git clone`；若它打不开 GitHub 页面，给它 raw 地址：`https://raw.githubusercontent.com/Ashin-Wong/stardew-mod-localizer/main/AI任务书.md`
- 只能聊天、不能执行命令的 AI，会退化成把命令逐条列给你，不会假装完成。
- 电脑上没有 Python：用 [**免安装 exe（最新版）**](https://github.com/Ashin-Wong/stardew-mod-localizer/releases/latest)，下载名字带 `portable-exe` 的 zip，解压即用，同样不用装任何环境。

---

## 它做什么

星露谷 mod 的英文一般藏在四处，工具逐类处理：

| 位置 | 做法 | 结果 |
| --- | --- | --- |
| `i18n/zh.json`（含 `smapi-internal`） | 补缺键、写中文 | 纯中文，游戏直读 |
| `manifest.json` 的 `Name` | 改显示名 | `NPC 地图位置（NPC Map Locations）` |
| `.dll` 里 `#US` 硬编码文案 | 原地替换，长度前缀与堆布局不动 | 中文，剩余字节补空格（要你明确点头才跑） |
| GMCM 里显示内部 ID 的 NPC 名单 | `dll_npc_name.ps1` 改 IL，读官方 `Strings/NPCNames` | 阿比盖尔、亚历克斯…（同上） |

**三条硬红线**（写死在 [AI任务书.md](AI任务书.md)，让 AI 跑也一样）：

1. **不碰游戏文件** — 游戏目录里 `Mods` 以外的东西，`Stardew Valley.exe`、`Content\`、`smapi-internal\`、存档，一律只读。唯一例外是 SMAPI 自己的界面语言文件 `smapi-internal\i18n\zh.json`（它本身就是译文，只在已存在时改、先留 `.bak`、不新建）
2. **不改原代码** — mod 的 `.dll` / `.exe` / `.cs` 不动；上面两条 dll 进阶命令默认不跑，你说要改哪个才改
3. **只做翻译内容** — 只写 `i18n\zh.json` 的译文和 `manifest.json` 的 `Name`；`UniqueID`、`config.json`、图片音效、其它任何文件一个字节都不写

写盘前先留 `.bak`，`撤销` 可回滚。

## 命令速查

| 命令 | 作用 |
| --- | --- |
| `准备 <Mods>` | 扫描 mod，生成清单 + AI 任务书 + 现状报告（只列缺的、没翻的） |
| `分段` / `合并` | 条目多时切成小批（默认 30 条），逐批翻完再回灌 |
| `安装` / `体检` | 写 `zh.json` 并回读校验（键数、占位符、编码）；`--dry-run` 只校验不写盘 |
| `名称` / `名称安装` | 收集 / 写入中文 mod 名，默认「中文名（English）」 |
| `润色` / `纯中文` / `双语` | 挑出翻译腔句子供二改 / 清成纯中文 / 补回「中文 / English」并排 |
| `撤销` / `自检` | 用 `.bak` 还原 / 证明只用标准库、能否找到 Mods |
| `只翻.py` | 只处理点名的 mod：`python 只翻.py 准备 "<Mods>" --only "Automate,NPC Map"` |

> 装完之后想再查一遍漏译：跑 `python 名词核对.py "<Mods 路径>"`。它会报四类、「缺键 / 整条未翻 / 中文里夹英文 / 与官方译名不一致」，其中最后一类只是提醒（通用词如箱子/宝箱按语境取舍）；自备 `术语表.csv` 才会比对官方译名，加 `--csv 报告.csv` 存明细。

<details>
<summary><b>▶ 后面又装了新 mod：只翻新的</b></summary>

`准备` 天生是「缺什么补什么」，不会重翻已经翻好的：

- 判定只看 `i18n/zh.json`：**没有这个键**、或**中文和英文一模一样**，才算待译
- 清单按 mod 单独生成（`工作区/清单/<mod>__todo.json`），翻完的 mod 不进清单，报告里标「已完整」
- `安装` 是合并写入，只把清单里的条目并进 `zh.json`，不动其它 mod、不覆盖已有译文

新装了 mod，重跑一遍就行：

```
python 一键汉化.py 准备 "<Mods>"      # 只列新的 / 漏的
python 一键汉化.py 安装 "<Mods>"
python 一键汉化.py 体检 "<Mods>"
```

只想动其中几个（比如刚装的这两个）：

```
python 只翻.py 准备 "<Mods>" --only "Automate,NPC Map"
python 只翻.py 安装 "<Mods>" --only "Automate,NPC Map"
python 只翻.py 名称 "<Mods>" --only "Automate"
```

`--only` 认 mod 名或文件夹名的任意片段，逗号分隔，没点名的 mod 一个都不碰。`只翻.py` 是一层薄壳，主脚本自带的 `--only` 会被它直接透传，旧版主脚本则把扫描范围收窄，两种都能用。带筛选时现状报告另存为 `汉化现状_筛选.csv`，不会盖掉全量那份。

另外两种情况：老 mod 更新版本只会补新增的键，旧译文保留；名字已经是「中文（English）」的会被 `名称` 跳过（`--force` 才重列，不建议）。

</details>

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

`dll对照表/` 里已经放好两份现成对照表：`AutoAnimalDoors.json`（24 条配置项）和 `SkipFishingMinigame.json`（16 条配置项）。这两个 mod 更新后要重打补丁，直接拿来用，不用重翻：

```
python dll文案.py 翻译 "<Mods>\AutoAnimalDoors\AutoAnimalDoors.dll" "dll对照表\AutoAnimalDoors.json"
python dll文案.py 翻译 "<Mods>\SkipFishingMinigameDotnet5\SkipFishingMinigame.dll" "dll对照表\SkipFishingMinigame.json"
```

`#US` 堆每条容量按原文分配，中文塞满后没多余字节放英文；mod 升级会整包覆盖，需重打补丁。另外写对照表时，**译文末尾不要带空格**（工具回读断言会把它判为长度不对），想要冒号就用全角「：」。

`dll_npc_name.ps1` 不需要联网、不需要装任何库：它直接用游戏自带的 `smapi-internal\Mono.Cecil.dll`，`check` 只看不改、`patch` 自动留 `.bak`、`restore` 原样还原；对已经打过补丁的 dll 再跑 `patch` 会提示「已经是中文版」并且一个字节都不动。

</details>

<details>
<summary><b>▶ 不想装 Python：用打包好的 exe</b></summary>

[**Releases → 最新版**](https://github.com/Ashin-Wong/stardew-mod-localizer/releases/latest) 里下载名字带 `portable-exe` 的 zip（约 21 MB），解压得到三个单文件 exe，电脑上不需要装 Python：

```
星露谷Mod汉化.exe 自检
星露谷Mod汉化.exe 准备 "…\Stardew Valley\Mods"
星露谷Mod汉化.exe 安装 "…\Stardew Valley\Mods"
星露谷Mod汉化.exe 体检 "…\Stardew Valley\Mods"
```

- 最省事：把游戏目录里的 `Mods` 文件夹直接拖到 exe 图标上，等于自动跑一遍「准备」；它会从 Mods 往上认出游戏本体在哪，认不出会提示路径填错
- 双击不给参数会弹出用法说明；`工作区` 就生成在 exe 旁边
- `名词核对.exe`、`dll文案.exe` 是另两个进阶工具，用法和同名 .py 一致
- 交给 AI 跑时，把命令里的 `python 一键汉化.py` 换成 `星露谷Mod汉化.exe` 即可

想自己打包：双击 `打包成exe.bat`（只在有 Python 的机器上做一次，产物给别人用就不用装 Python）。

</details>

<details>
<summary><b>▶ 换一台新电脑（第一次用，可能碰上什么）</b></summary>

下面几条都在一台「只有游戏、没有 Python、路径带中文和空格」的干净环境里实跑过：

| 情况 | 会怎样 | 怎么处理 |
| --- | --- | --- |
| 没装 Python | `.py` 双击没反应或弹 Microsoft Store | 用 exe（见上一节），别碰 `.py` |
| 游戏不在 Steam 默认目录 | 不传路径时工具会去找 `C:\Program Files (x86)\Steam\...`，找不到会问你 | 把 `Mods` **整个拖到 exe 上**，或命令里带上路径；它会从 Mods 往上认游戏本体 |
| 路径有中文 / 空格 | 正常，实测 `…\新电脑 测试\Stardew Valley\Mods` 可跑 | 路径用引号包住即可 |
| 某个 mod 的 JSON 被别的工具改坏、或存成 GBK | `准备` 会点名「有 N 个 mod 的文件读不动」并跳过，不写坏文件 | 把那个 JSON 修回 UTF-8 再跑一次；游戏里仍是英文多半就是这个原因 |
| 第一次运行 exe 被 SmartScreen / 杀软拦 | 因为没有代码签名证书，属于正常拦截 | 「更多信息 → 仍要运行」；把 exe 放到固定文件夹，`工作区` 会建在它旁边 |
| 游戏正开着 | 写入可能被占用失败 | 先退出游戏，装完再启动（SMAPI 启动时才读 i18n） |
| 提示「…里没有清单文件，先运行 准备」 | 上次用的 Mods 和这次的路径不是同一个 | 提示里会直接给出上次那个 Mods 路径，照着带上 |

</details>

<details>
<summary><b>▶ 翻好了又变回英文？先分清是哪种</b></summary>

两类东西的寿命不一样：

| 改的东西 | mod 更新 / 重装后 | 怎么补回来 |
| --- | --- | --- |
| `i18n\zh.json` 译文、`manifest.json` 的名字 | 被作者的新文件整个覆盖 | 重跑 `准备` + `安装`，缺什么补什么 |
| `.dll` 补丁（`dll文案.py`、`dll_npc_name.ps1`） | dll 被换成原版，补丁和 `.bak` 一起没了 | **不会自动回来**，得重新打一次 |

判断这个 mod 是不是被覆盖过，看三处：

1. dll 的修改时间是不是回到了作者发布那天（例如 `2024/4/28`、`2024/11/5`）
2. 同目录的 `xxx.dll.bak` 还在不在——补丁留下的备份也一起消失，基本可以确定整个文件夹被原样覆盖过
3. `python dll文案.py 列表 <某个.dll>`，看列出来的还是不是中文

处理顺序：

```
python 一键汉化.py 体检 "<Mods>"     # 译文层面有问题它会直接点名
python 名词核对.py "<Mods>"          # 再扫一遍缺键、整条没翻
（dll 那部分按 AI任务书 第 6 节重打，需要你先点头）
```

`dll文案.py 翻译` 用的那份 `对照表.json` 别删，mod 更新后拿它重跑一次就行，不用重新翻。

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

`术语表.csv`（官方译名词表，带分类列）与 `官方对照.csv`（官方整句中英对照）由**游戏本体的官方文本**整理而来，版权属于游戏作者，所以不随仓库分发。

没有它们也能跑：`准备` 会跳过官方库匹配，`名词核对.py` 只查缺键与未翻；自己整理一份放脚本同目录、用上面这两个文件名，就会被自动读进去。

</details>

<details>
<summary><b>▶ 合规与风险</b></summary>

- 只改自己机器上的 mod，改前留 `.bak`
- 只写译文和 `Name`：不碰游戏本体文件、不改 mod 代码（dll 那两条要你同意才跑）
- 不随附、不重分发任何 mod 的代码或资源；改过的 `.dll` 不要对外传
- 译文仅供个人使用；想公开发布先看 mod 作者许可（不少 mod 不允许转载译文）

</details>

<details>
<summary><b>▶ 目录结构</b></summary>

```
AI任务书.md         给 AI 执行代理看的完整流程（一句话就能开跑的关键）
一键汉化.py          命令行主入口（准备/安装/体检/名称…）
只翻.py             只处理点名的 mod（--only），其余一律不动
汉化流水线.py        内核：扫描、抽取、写入、校验、双语规则
名词核对.py          装完再跑一遍：查缺键、未翻、与官方译名不一致
dll文案.py          .dll 里 #US 堆字符串的原地替换
dll对照表/          现成可复用的 dll 对照表（AutoAnimalDoors、SkipFishingMinigame）
dll_npc_name.ps1    GMCM 里 NPC 名单显示英文时改 IL
*.bat               双击即用的三个入口；打包成exe.bat 用来自制免安装 exe
examples/           三个假 mod，可跑 python 一键汉化.py 自检 examples\Mods
工作区/             运行产物（清单、批次、记忆库、报告），已 gitignore
```

</details>

## 许可

MIT，见 [LICENSE](LICENSE)。作者署名可自行替换成你的名字或 GitHub 昵称。

<details>
<summary><b>English</b></summary>

A dependency-free toolkit that localizes Stardew Valley mods into Chinese: fills `i18n/zh.json`, rewrites `manifest.json` display names, patches hard-coded `#US` strings inside mod DLLs in place, and fixes NPC lists showing internal IDs in Generic Mod Config Menu. Every write is backed up first. Python standard library only, offline-ready, Windows-focused.

**One-liner** (two lines, just fill the second):

```text
请帮我根据 GitHub 项目：https://github.com/Ashin-Wong/stardew-mod-localizer 的 AI任务书.md 执行翻译。
我的 mod 文件夹路径是：<your Mods folder>
```

The agent reads [AI任务书.md](AI任务书.md) and does the rest. `名词核对.py` re-checks an already-localized Mods folder for missing keys, untranslated values and official-term mismatches. Runs are incremental: only missing or still-English keys are listed, existing translations are never overwritten, and `--only "name-fragment"` (via 只翻.py) limits a run to specific mods. Official game text tables are **not** bundled; supply your own `术语表.csv` / `官方对照.csv`. Licensed MIT.

</details>
