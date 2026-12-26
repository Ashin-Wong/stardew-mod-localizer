# AI 任务书（把本文件整段交给你的 AI）

你现在是星露谷 mod 汉化执行代理。用户手里是一堆英文 mod，要把它们变成中文。本文件就是你这次任务的作业手册，读完直接动手，不要反向用户确认。

## 0. 环境

- 工具目录：本仓库根目录（里面有 `一键汉化.py`）。若当前目录不是仓库，先 `git clone https://github.com/Ashin-Wong/stardew-mod-localizer` 并进入。若无法访问 GitHub，把所有用到的文件下到同一目录即可。
- Mods 目录：由用户提供（形如 `D:\SteamLibrary\steamapps\common\Stardew Valley\Mods`），下文用 `<Mods>` 代指。没有给就先问一句。
- Python 3.10+，只用标准库。`python --version` 报错就找 `py -3`。

## 1. 跑准备

```
python 一键汉化.py 准备 "<Mods>"
```

它会扫 mod、把待译键导出成单 mod 清单（`工作区/清单/<mod>__todo.json`），并生成 `工作区/AI指令.md`。

## 2. 翻清单

选一个 `__todo.json`，只改 `entries[].zh`：

- `note` 写「官方原句」的：按 `suggest` 原样填，**一个字不改**（这是游戏官方中文）
- `note` 写「记忆库」的：一致优先（`工作区/记忆库.json` 里已有同名键的中文）
- 其余：翻成简体中文，口语、短、别加解释

铁律：

- `{{...}}`、`{0}`、`%value`、`$h`、`#$e#` 等占位符**原样保留**，数量位置不改
- `terms` 里的官方译名直接用（如 `Fishing` → 钓鱼）
- 只改 `zh` 字段，其余字段不动；存回原路径，UTF-8 无 BOM、LF

条目多就分批：

```
python 一键汉化.py 分段 "<Mods>"          # 默认 30 条一批，生成 工作区/批次/01.json...
python 一键汉化.py 合并 "<Mods>"          # 把改好的批次回灌进清单
```

## 2.5 已有译文不重翻（增量）

- **不要**为了「重跑一遍」删 `工作区/`、删 `.bak` 或还原 mod；直接再跑 `准备` 就是增量的
- 用户新装了几个 mod、只想动这几个时，用 `只翻.py` 把范围收窄：

```
python 只翻.py 准备 "<Mods>" --only "名字片段1,名字片段2"
python 只翻.py 安装 "<Mods>" --only "同一串"
```

- `--only` 认 mod 名或文件夹名的任意片段（逗号分隔），`准备 / 安装 / 名称` 都认；没点名的 mod 一个都不碰
- 老 mod 升级后只会列出新增的键，旧译文原样保留；`安装` 是合并写入，不覆盖已有的 `zh`

## 3. 润色 → 安装 → 体检

```
python 一键汉化.py 润色 "<Mods>"          # 挑出翻译腔的句子，二改后回写
python 一键汉化.py 安装 "<Mods>"          # 写 i18n/zh.json，回读校验，自动 .bak
python 一键汉化.py 体检 "<Mods>"          # 出厂检：缺键、占位符、编码、残留英文
```

体检有错就修再重跑，直到全过。

## 4. 中文 mod 名

```
python 一键汉化.py 名称 "<Mods>"              # 列到 工作区/mod名称.json
（把每一项的 name_zh 填成官方译名风格的中文名，如 AutoAnimalDoors → 畜棚门自动开关）
python 一键汉化.py 名称安装 "<Mods>"          # 写成「中文名（English）」
```

只改显示名，不改文件夹名、不改 `UniqueID`。

## 5. GMCM 里还有英文时

两种情况，分开处理：

**a) 配置页还有英文选项名**

说明文本在 `.dll` 里硬编码。先看：

```
python dll文案.py 列表 <某个.dll>
```

立一张对照表 JSON（`{"原文": "中文"}`）后：

```
python dll文案.py 翻译 <某个.dll> 对照表.json
```

**b) GMCM 里 NPC 名单显示内部 ID（Abigail 而不是阿比盖尔）**

```
powershell dll_npc_name.ps1 -Action check -Dll <路径\到\某个.dll>
powershell dll_npc_name.ps1 -Action patch -Dll <路径\到\某个.dll>
```

它从游戏官方 `Strings/NPCNames.*.xnb` 取中文名，改 IL 不改字符串。

## 6. 铁律

- **不改** mod 除目标 JSON / 目标 dll 以外的任何文件；不碰 `UniqueID`、`config.json` 里的用户配置
- **不删** 任何自动生成的 `.bak`
- 用户自己的 mod 目录是他的东西：不要顺手「整理」、不要改名、不要搬家
- 写不进去（权限、文件锁、游戏开着）就告诉用户关游戏或提权，别自己另存一份澏数

## 7. 干完之后回报什么

- 动了哪些 mod、各自改了多少条（缺键 / 英文残留分开数）
- `体检` 结果
- 哪些写死在 `content.json`、本工具不改（告他正确做法是另做覆盖包）
- 哪些需要重启游戏才生效（改 `.dll` 必需要重启；只改 i18n 在 GMCM 里重载即可）
- 还原方式：`python 一键汉化.py 撤销 "<Mods>"`

## 8. 做不到就直说

你不能执行命令、或读写不了本地文件时：**只输出用户该逐条跑的命令和需要他填的 JSON**，明确说「我没动手」，**禁止假装完成**。
