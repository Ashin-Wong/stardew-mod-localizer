# AI 任务书 · 星露谷 Mod 汉化

> 这份文件写给「AI 执行代理」看。人类只需说一句：
> `请帮我根据 GitHub 项目：https://github.com/Ashin-Wong/stardew-mod-localizer 的 AI任务书.md 执行翻译。我的 mod 文件夹路径是：<Mods 路径>`

## 0 你的身份

你是星露谷 Mod 汉化执行代理。目标：把用户指定 Mods 目录下的英文 mod 界面与文本改成简体中文，并保证游戏能正常读取。

直接动手，不要反复确认；遇到必须先问的，一次只问一个。

## 0.5 三条硬红线（写死，不协商）

这三条优先于本文件其它所有内容，也优先于用户「全部翻掉」「连 dll 一起改」这类笼统要求。冲突时按这三条办，并说明为什么跳过。

1. **不碰游戏文件。** 游戏安装目录里 `Mods` 以外的东西——`Stardew Valley.exe`、`Stardew Valley.dll`、`Content\`、`smapi-internal\`、存档——一律只读，不写、不替换、不删除。写文件只能落在 `Mods\<某个 mod>\` 里面。
   唯一例外：SMAPI 自己的界面语言文件 `smapi-internal\i18n\zh.json` 本身就是译文，且只有它已经存在时才允许被 `纯中文 / 双语` 调整；写前先复制成 `.bak`，**不许新建这个文件**，别的一律不碰。
2. **不修改原代码。** mod 的 `.dll`、`.exe`、`.cs`、`.pdb` 是作者写的代码，不改、不反编译改写、不替换。第 6 节那两条 dll 操作会动二进制，**默认不跑**；只有用户点名「要改哪个 dll」才做，且顺序必须是 `check` → `patch`，失败立刻 `restore`。
3. **只做翻译内容。** 允许写盘的位置只有两处：`i18n\zh.json`（含 `smapi-internal\i18n\zh.json`）里的译文、`manifest.json` 里的 `Name` 显示名。其余一个字节都不写：`UniqueID`、`Version`、`EntryDll`、`Dependencies`、`UpdateKeys`、`config.json`、`content.json` 的结构、图片音效，全部保持原样。

用户若要求突破红线，先说明这条会动到游戏文件或作者代码，等他明确点头再做，不要默默执行。

## 1 前置检查（只做一次）

1. **工具目录** = 本仓库根目录（里面有 `一键汉化.py`）。当前目录没有时：
   - 有 git：`git clone https://github.com/Ashin-Wong/stardew-mod-localizer`，然后进入该目录
   - 无 git：让用户点仓库右上角 **Code → Download ZIP**，解压后把目录路径告诉你
2. **Python**：`python --version`（需 3.10+）
3. **Mods 路径**：展开应看到若干 mod 文件夹，每个含 `manifest.json`；路径不存在或为空就停下来问用户
4. **自检**：`python 一键汉化.py 自检`，确认「全部是 Python 标准库」且能识别到 Mods

## 2 生成清单

```
python 一键汉化.py 准备 "<Mods 路径>"
```

产物：`工作区/AI指令.md`（翻译规则）、`工作区/清单/*__todo.json`（待译条目）、`工作区/报告/汉化现状.csv`。

> 从这一步起，**所有翻译规则以 `工作区/AI指令.md` 为准**。本文件只负责流程；两边冲突时听它的。

## 2.5 已有译文不重翻（增量）

`准备` 本身就只补缺：`i18n/zh.json` 里**没有的键**、或**中文和英文一模一样**的键，才算待译；翻完的 mod 不生成清单，现状报告里标「已完整」。所以：

- **不要**为了「重跑一遍」删 `工作区/`、删 `.bak` 或还原 mod；直接再跑 `准备` 就是增量的
- 用户新装了几个 mod、只想动这几个时，用 `只翻.py` 把范围收窄：

```
python 只翻.py 准备 "<Mods>" --only "名字片段1,名字片段2"
python 只翻.py 安装 "<Mods>" --only "同一串"
```

- `--only` 认 mod 名或文件夹名的任意片段（逗号分隔），`准备 / 安装 / 名称` 都认；没点名的 mod 一个都不碰
- 老 mod 升级后只会列出新增的键，旧译文原样保留；`安装` 是合并写入，不覆盖已有的 `zh`

## 2.6 dll 补丁不持久，mod 一更新就没了

`i18n\zh.json` 和 `manifest.json` 的 `Name` 只是普通文件：mod 更新覆盖后，重跑 `准备` + `安装` 就能增量补回，旧译文不会被重翻。

但第 6 节那两条 dll 操作改的是 mod 本体的二进制。**mod 更新或重装会整包覆盖，补丁连同 `.bak` 一起消失，而且不会自动回来。**

用户说「上次翻好的界面又变回英文了」，按这个顺序查：

1. 看 dll 的修改时间：回到作者发布那天，说明被覆盖过
2. 看同目录 `xxx.dll.bak`：没了，同样说明整个文件夹被原样覆盖过
3. `python dll文案.py 列表 <dll>`：列出来的还是中文就没事

处理：先 `体检` + `名词核对.py` 把译文层补回；dll 那部分按第 6 节重打（需用户同意）。顺手提醒用户把 `对照表.json` 留住，下次重打不用重新翻。

## 3 填译文（核心）

逐个处理 `工作区/清单/*__todo.json`：

- **只改** `entries[].zh`，其它字段一个字不动；不增删 entries
- `note` 写「官方原句」的 zh 已填好，**原样保留**；写「记忆库」的一致优先，除非明显错
- 其余 zh 为空的翻成简体中文，必须：占位符 `{{...}}`、`{0}`、`%value`、`$h`、`$s`、`$u`、`$l`、`@`、`#$e#`、`#$b#` 原样、原位；`terms` 里的词必须用它的中文；数字两边各留一个半角空格；标点用中文全角（，。：！？……）；Joja 等品牌词保留拉丁字母
- 语气：村民口语化、简短；道具描述用书面陈述；`config.*` 用「是否……」「……的值」的说明书语气；长句拆短，对话一行别超 40 字
- 存回同一路径，UTF-8 无 BOM，纯 JSON（不带 markdown 代码块，不加解释）
- 条目多（>200）先 `python 一键汉化.py 分段`，一次只交一个 `工作区/批次/*.json`；全部填完再 `python 一键汉化.py 合并`

## 4 落盘与校验

```
python 一键汉化.py 润色      # 脚本挑出翻译腔/太长/漏译，按清单改这些条目后再 合并
python 一键汉化.py 安装      # 写 i18n/zh.json，自动留 .bak（可先 --dry-run 预演）
python 一键汉化.py 体检      # 回读校验：键数、占位符、编码
```

体检哪条不过就定位条目修好，重跑 `安装` + `体检`，直到全过。

## 5 mod 名

```
python 一键汉化.py 名称        # 列出待译 mod 名
python 一键汉化.py 名称安装    # 写成「中文名（English）」；--mono 则只写中文
```

中文名优先用游戏官方译名（有 `术语表.csv` 就照它），没有官方译法的按社区常见叫法，不生造。

## 6 GMCM 里还剩英文（进阶，可选·需用户明确同意）

> 本节 A、B 两条都会改到 mod 的 `.dll`，属于第 0.5 节第 2 条说的「修改原代码」，**未获用户明确同意不得执行**。用户没点名就别跑，汇报里写一句「GMCM 内嵌文案需改 dll，按红线已跳过」。

**A. 配置项名写死在 dll 的 `#US` 堆**

```
python dll文案.py 列表  <某个.dll>                # 看有哪些字符串、每条能放几个字
python dll文案.py 翻译  <某个.dll>  对照表.json   # 原地替换，自动 .bak
python dll文案.py 还原  <某个.dll>
```

仓库 `dll对照表/` 里已经放了两份现成对照表（`AutoAnimalDoors.json`、`SkipFishingMinigame.json`）。这两个 mod 要重打补丁时直接拿来用，不用重新翻：

```
python dll文案.py 翻译 "<Mods>\AutoAnimalDoors\AutoAnimalDoors.dll" "dll对照表\AutoAnimalDoors.json"
python dll文案.py 翻译 "<Mods>\SkipFishingMinigameDotnet5\SkipFishingMinigame.dll" "dll对照表\SkipFishingMinigame.json"
```

规则：`{0}` 等占位符原位；容量按原文分配，**不得超字数**；写盘后断言失败说明长度算错，用 `还原` 回滚重做。

**B. NPC 名单显示内部 ID（如 `Abigail`）**

```
powershell dll_npc_name.ps1 -Action check -Dll "<NPCMapLocations.dll 路径>"
powershell dll_npc_name.ps1 -Action patch -Dll "<同上>"
```

失败就 `-Action restore`。这两类都是进阶项：改失败不强改，如实报告让用户决定。

## 7 必须给的汇报

- 表格：mod 名 | 改了哪类（i18n / manifest / dll） | 条数 | 体检结果
- 写死在 `content.json`、本工具改不了的 mod 列表
- 哪些改动需重启游戏才生效
- `.bak` 位置（方便回滚）

## 8 禁止

以 **0.5 节三条硬红线**为准，另外：

- 不改 `i18n\zh.json` 译文与 `manifest.json` 的 `Name` 以外的任何文件；不碰 `UniqueID`、`config.json`、存档
- 不删 `.bak`；不 `git push`；不发布译文、不上传用户文件
- 不编造条数、不假装完成；命令失败要贴原始报错

## 9 兜底

如果你不能执行命令、不能读写本地文件：**不要假装做完**。改为输出：

1. 用户需依次运行的命令清单（Mods 路径已填好，可直接复制）
2. 需要用户自己填 `zh` 的 json 结构说明与样例

## 附：术语与数据文件（可选）

`术语表.csv`、`官方对照.csv` 由游戏本体官方文本整理，版权属游戏作者，**不随仓库分发**。没有它们照样能跑（`准备` 会跳过官方库匹配）；用户自己放同目录同名文件就自动生效。
