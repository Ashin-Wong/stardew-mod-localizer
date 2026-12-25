# 星露谷 Mod 汉化流水线

## ⚡ 一键开跑：把下面这段复制给 AI，等它翻完就行

先在本地有这份仓库（`git clone https://github.com/Ashin-Wong/stardew-mod-localizer`，或点右上角 **Code → Download ZIP** 解压），然后在**仓库目录里**打开任意能执行命令的 AI（Claude Code、Codex、Cursor、豆包电脑版、TRAE、ChatGPT 桌面版…），把下面整段粘进去，**只把 `<Mods 路径>` 换成你自己的 Mods 文件夹**，其它一个字都不用改。

> 代码块右上角有复制按钮，点一下就能拿走。AI 要是不能执行命令，它会退化成把命令逐条列给你，不会假装做完。

```text
你是帮我把星露谷英文 mod 汉化成中文的执行代理。工具目录就是当前仓库根目录（里面有 一键汉化.py；如果当前目录没有，先执行 git clone https://github.com/Ashin-Wong/stardew-mod-localizer 再进去），Mods 目录是 "<Mods 路径>"。直接动手不要问我确认：① 在工具目录执行 python 一键汉化.py 准备 "<Mods 路径>"；② 读 工作区/AI指令.md 并严格照它执行——note 写「官方原句」的 zh 不许改、写「记忆库」的一致优先，其余 zh 为空的 entries 翻成简体中文，{{...}}、{0}、%value、$h、#$e# 等占位符和 terms 里的官方译名一个字都不许动，只改 zh 字段，UTF-8 无 BOM 存回原路径；条目多就先 python 一键汉化.py 分段，逐批处理 工作区/批次/*.json 再 合并；③ 依次跑 润色、安装、体检，体检里哪条不通过就修哪条再重跑，直到全过，然后跑 名称 并按官方译名给出中文 mod 名执行 名称安装（默认写成「中文名（English）」）；④ GMCM 配置界面里如果还有英文选项名或英文 NPC 名字，用 dll文案.py 列表/翻译 和 powershell dll_npc_name.ps1 -Action check|patch 补掉；所有自动生成的 .bak 一个都不许删；⑤ 最后汇报：动了哪些 mod、各改多少条、体检结果、哪些写死在 content.json 改不了、哪些要重启游戏才生效。禁止改 mod 里其它文件、禁止碰 UniqueID 和 config.json；如果你不能执行命令或读写本地文件，就只输出我该逐条运行的命令和待填的 json，不许假装完成。
```

翻译质量全部交给 `工作区/AI指令.md`（工具自动生成）把关：官方译名、占位符、语气、信达雅都在里面，AI 读到的是最新规则，所以不用你手写提示词。

## 它是什么

把星露谷（Stardew Valley）的英文 mod 一键变中文：**只读你的本地文件，全部用 Python 标准库，离线可跑，改前自动备份**。

给不想一个个手改 `i18n/zh.json` 的人用。适合个人自用，也可以拿来当「AI 批量翻译 + 回填」的模板。

## 手动三步（不想交给 AI 时）

```
python 一键汉化.py 准备     # 扫描所有 mod，生成待译清单和 AI 任务书
（把 工作区/AI指令.md 整段交给任意 AI，让它按格式填 zh）
python 一键汉化.py 合并     # 回灌清单
python 一键汉化.py 安装     # 写进各 mod 的 i18n/zh.json（自动备份 .bak）
python 一键汉化.py 体检     # 回读校验：键数、占位符、读回一致
```

Windows 下也可以直接双击：`1_扫描准备.bat` → `2_安装进游戏.bat` → `3_体检.bat`。

命令行等价写法：`python 一键汉化.py 准备 / 安装 / 体检`，mods 目录可以显式传：`python 一键汉化.py 准备 "D:\Games\Stardew Valley\Mods"`；不传就按 Steam 常见路径自动找。

图文版使用手册（在线）：https://4mj4gp70x4fpr.doubao.link/app/app_17mhggjn300

## 它能处理的三类文本

| 文本在哪 | 处理方式 | 结果 |
|---|---|---|
| `i18n/zh.json`（含 `smapi-internal/i18n/zh.json`） | 生成缺的键、补中文 | 纯中文，游戏直接显示 |
| `manifest.json` 的 `Name` | 改显示名 | `NPC 地图位置（NPC Map Locations）` |
| `.dll` 里 `#US` 堆的硬编码文案（GMCM 选项名等） | `dll文案.py` 原地替换，长度前缀与堆布局不动 | 中文，剩余字节补空格 |
| GMCM 里显示内部 ID 的 NPC 名单（如 `Abigail`） | `dll_npc_name.ps1` 改 IL，读游戏官方 `Strings/NPCNames` | 阿比盖尔、亚历克斯… |

**绝不碰**：`UniqueID`、存档、别的 mod 的文件、任何 `config.json` 里的值。

## 常用命令

| 命令 | 作用 |
|---|---|
| `准备` | 扫描 mod，生成清单 + AI 任务书 + 现状报告 |
| `分段` / `合并` | 条目多时切成小批（默认 30 条/批），逐批翻完再合并，避免一次吞太多翻串 |
| `安装` | 写 `i18n/zh.json`，自动留 `.bak`；`--dry-run` 只校验不写盘 |
| `纯中文` | 把以前写进去的「中文 / English」尾巴清干净 |
| `双语 --bilingual auto` | 想让 i18n 也带英文时用（一般不需要） |
| `名称` / `名称安装` | 收集 / 写入中文 mod 名，默认写成「中文名（English）」 |
| `体检` | 回读校验键数、占位符、编码 |
| `撤销` | 用 `.bak` 把 `zh.json` 与名称还原 |
| `自检` | 证明只用标准库、能不能找到 Mods |

dll 相关是独立脚本，用法见文件头注释：

```
python dll文案.py 列表  <某个.dll>                  # 看有哪些字符串、每条能放几个字
python dll文案.py 翻译  <某个.dll>  对照表.json      # 原地换中文，自动 .bak
python dll文案.py 还原  <某个.dll>
powershell dll_npc_name.ps1 -Action check|patch|restore -Dll <NPCMapLocations.dll>
```

## 关于「带不带英文」

只看一件事：**这个位置能不能直接改语言文件**。

- 能改（`i18n/zh.json`）→ 纯中文，不带英文
- 不能改（`manifest.json` 的 `Name`、`.dll` 的 `#US`）→ 中文名（English）或保留原文对照

原因很实际：同一句里塞两种语言会把 GMCM 的按钮行撑出边框；而 dll 的 `#US` 条目容量按原文分配，中文塞满后根本没有多余字节放英文。

## 可选数据文件（本仓库不附带）

以下两个文件由**游戏本体的官方文本**整理而来，版权属于游戏作者，所以不随仓库分发：

- `术语表.csv`：官方译名词表（形如 `Raccoon,浣熊先生`）
- `官方对照.csv`：官方整句中英对照（第 1 步「整句直接照抄官方译文」用）

没有它们也能正常跑：`准备` 会跳过官方库匹配，所有条目直接进 AI 翻译。如果你自己整理了一份，放在脚本同目录、用上面这两个文件名，就会被自动读进去。

## 合规与风险

- 只改你**自己机器上**的 mod 文件，改前一律留 `.bak`，`撤销` 可回滚
- 不随附、不重分发任何 mod 的代码或资源；改过的 `.dll` 请不要对外分发
- 翻出来的中文仅供个人使用；想公开发布译文，先看该 mod 作者的许可（不少 mod 不允许转载译文）
- 改 `.dll` 属于非官方手段：mod 升级会整包覆盖，需要重打补丁

## 目录结构

```
一键汉化.py          命令行主入口（准备/安装/体检/名称都在这里）
汉化流水线.py        内核：扫描、抽取、写入、校验、双语规则
dll文案.py          .dll 里 #US 堆的字符串原地替换
dll_npc_name.ps1    GMCM 里 NPC 名单显示英文时改 IL，读游戏官方名
*.bat               双击即用的三个入口
examples/           三个假 mod，可用来验证流程（python 一键汉化.py 自检 examples\Mods）
工作区/             运行产物（清单、批次、记忆库、报告），已 gitignore
```

## 许可

MIT，见 [LICENSE](LICENSE)。作者署名可以自行替换成你的名字或 GitHub 昵称。

---

### English

A small, dependency-free toolkit that localizes Stardew Valley mods into Chinese. It fills `i18n/zh.json`, rewrites `manifest.json` display names, patches hard-coded `#US` strings inside mod DLLs in place, and fixes NPC lists that show internal IDs in Generic Mod Config Menu. Every write is backed up first. Python standard library only, works offline, Windows-focused.

**Fastest path**: clone the repo, open any command-capable AI agent in the repo folder, paste the prompt block at the top of this README, replace `<Mods 路径>` with your Mods folder, and let it run. Official game text tables are **not** bundled (they belong to the game's authors); supply your own `术语表.csv` / `官方对照.csv` if you have them. Licensed MIT.
