# -*- coding: utf-8 -*-
"""
星露谷 Mod 汉化 · 一键版
=========================
把「扫 Mods → 生成待译清单 → AI 填中文 → 装进游戏」串成三条命令，
不需要懂 json、不需要开编辑器。

    python 一键汉化.py 准备 "E:\\steam\\steamapps\\common\\Stardew Valley\\Mods"
    python 一键汉化.py 分段          # 条目多，切成 AI 好吞的小批（默认每批 30 条）
    python 一键汉化.py 合并          # AI 填完批次，回灌进清单
    python 一键汉化.py 安装
    python 一键汉化.py 体检
    python 一键汉化.py 撤销          # 后悔了，把 zh.json 换回改之前的
    python 一键汉化.py 自检          # 证明只用标准库、术语表是否齐

真·大数据 mod（上千条对话）走「分段 → AI 逐批翻 → 合并 → 安装」；
小 mod 直接「准备 → 安装」就行。全程只用 Python 标准库，不装任何依赖。

也可以双击同目录的 1_扫描准备.bat / 2_安装进游戏.bat。

产物都放在脚本旁边的「工作区」里：
    工作区\\清单\\<Mod名>__todo.json    ← 给 AI（或自己）填 zh 的文件
    工作区\\报告\\汉化现状.csv          ← 每个 mod 缺多少、属于哪一类
    工作区\\AI指令.md                  ← 可以直接整段丢给本地 AI 的任务说明
    工作区\\安装记录.csv               ← 每次写盘改了什么、备份在哪

原理：星露谷 SMAPI 的 mod 只认自己 i18n 目录下的 <语言>.json，
所以「汉化包」最终必须落到每个 mod 的 i18n\\zh.json 才生效。
本脚本做的就是这一步，并且先备份、先校验占位符。
"""

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
import time


def _init_console():
    """Windows 控制台默认 GBK 代码页，✓ ✗ 这类符号会直接抛 UnicodeEncodeError。
    打包成 exe 双击运行时尤其明显：先把输出切到 UTF-8，再兜底 replace。"""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
            ctypes.windll.kernel32.SetConsoleCP(65001)
        except Exception:
            pass
    for name in ("stdout", "stderr"):
        s = getattr(sys, name, None)
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


_init_console()

def _exe_dir():
    """打包成 exe 时，工作区落在 exe 旁边，而不是临时解包目录。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _res_dir():
    """内核 .py 跟着 exe 一起打进去；直接跑源码时就是脚本目录。"""
    return getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))


HERE = _exe_dir()
CORE_PATH = os.path.join(_res_dir(), "汉化流水线.py")
GLOSSARY = os.path.join(HERE, "术语表.csv")
PARALLEL = os.path.join(HERE, "官方对照.csv")
WORKSPACE = os.path.join(HERE, "工作区")
LIST_DIR = os.path.join(WORKSPACE, "清单")          # 运行时按 Mods 目录切子目录
NAME_DIR = os.path.join(WORKSPACE, "名称")          # 同上
REPORT_DIR = os.path.join(WORKSPACE, "报告")
POLISH_DIR = os.path.join(WORKSPACE, "润色")
POLISH_CSV = os.path.join(WORKSPACE, "润色清单.csv")
LOG_CSV = os.path.join(WORKSPACE, "安装记录.csv")
AI_DOC = os.path.join(WORKSPACE, "AI指令.md")
PACKAGE_DIR = os.path.join(WORKSPACE, "安装包")      # 同上
BATCH_DIR = os.path.join(WORKSPACE, "批次")
MEMORY_CSV = os.path.join(WORKSPACE, "记忆库.csv")
BATCH_SIZE = 30
LOCALE = "zh"

def _mods_candidates():
    """环境变量优先，其次常见 Steam 安装位置，最后脚本同目录下的 Mods。全部为通用位置，不含任何个人目录。"""
    cands = []
    for env in ("STARDEW_MODS", "SDV_MODS_DIR", "STARDEW_DIR"):
        v = os.environ.get(env)
        if not v:
            continue
        cands.append(v)
        cands.append(os.path.join(v, "Mods"))
    for drive in ("C", "D", "E", "F", "G"):
        for sub in (
            r":\Program Files (x86)\Steam\steamapps\common\Stardew Valley\Mods",
            r":\Program Files\Steam\steamapps\common\Stardew Valley\Mods",
            r":\Steam\steamapps\common\Stardew Valley\Mods",
            r":\SteamLibrary\steamapps\common\Stardew Valley\Mods",
        ):
            cands.append(drive + sub)
    cands.append(os.path.join(HERE, "Mods"))
    return cands


STEAM_GUESSES = _mods_candidates()


# 输出兜底：PowerShell 的 `| Select-Object -First N`、Linux 的 `| head` 会提前关闭管道，
# 直接 print 会抛 OSError，这里吞掉，不影响已写盘的结果。
PROG = "星露谷Mod汉化.exe" if getattr(sys, "frozen", False) else "python 一键汉化.py"


def out(*a, **k):
    if a and PROG != "python 一键汉化.py":
        a = tuple(x.replace("python 一键汉化.py", PROG) if isinstance(x, str) else x for x in a)
    try:
        print(*a, **k)
    except (BrokenPipeError, OSError, UnicodeEncodeError):
        pass


# ---------------------------------------------------------------- 载入流水线内核
def load_core():
    if not os.path.isfile(CORE_PATH):
        sys.exit(f"找不到内核文件：{CORE_PATH}\n请把 汉化流水线.py 和本文件放在同一个文件夹。")
    spec = importlib.util.spec_from_file_location("hanhua_core", CORE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def safe(name):
    return re.sub(r"[^\w\u4e00-\u9fff.-]+", "_", name).strip("_") or "mod"


def guess_mods():
    for p in STEAM_GUESSES:
        if os.path.isdir(p):
            return p
    return ""


GAME_MARKS = ("Stardew Valley.exe", "StardewModdingAPI.exe", "StardewModdingAPI.dll", "Content")


def game_root_of(mods_root):
    """Mods 的上一级就是游戏根（便携版、移动硬盘、非 Steam 版都成立）。认不出返回空串。"""
    if not mods_root:
        return ""
    cur = os.path.abspath(mods_root)
    for _ in range(3):
        parent = os.path.dirname(cur)
        if not parent or parent == cur:
            break
        cur = parent
        if any(os.path.exists(os.path.join(cur, m)) for m in GAME_MARKS):
            return cur
    return ""


def game_root_note(mods_root):
    root = game_root_of(mods_root)
    if root:
        return f"游戏目录：{root}（从 Mods 往上认出来的）"
    return "提示：Mods 的上级没看到游戏本体，路径可能填错了；要是游戏装在别处，直接把 Mods 文件夹整个拖到 exe 上最省事。"


def only_parts(only):
    return [x.strip().lower() for x in (only or "").replace("，", ",").split(",") if x.strip()]


def only_filter(mods, only):
    """--only：只保留「mod 名 / 目录名」里含指定片段的 mod（逗号分隔多个，任一命中即保留）。"""
    parts = only_parts(only)
    if not parts:
        return mods
    keep = []
    for path, man in mods:
        tag = f"{man.get('Name') or ''} {os.path.basename(path)}".lower()
        if any(s in tag for s in parts):
            keep.append((path, man))
    if not keep:
        sys.exit(f"--only 没匹配到任何 mod：{only}（用 mod 名或文件夹名的一部分，别带路径）")
    return keep


def ask_mods(given, follow_list=True):
    path = given or guess_mods()
    # 没带路径时别死认 Steam 默认路径：准备过的那套 Mods 才是有清单的那套
    if not given and follow_list and path and os.path.isdir(path) and not has_list_files(path):
        others = [p for _, p in other_list_dirs()]
        others = [p for p in dict.fromkeys(others) if os.path.isdir(p)]
        if len(others) == 1:
            out(f"没传路径，沿用上次那套 Mods：{others[0]}")
            path = others[0]
    if not (path and os.path.isdir(path)):
        out("没找到 Mods 文件夹。请把 Mods 文件夹拖到这个窗口里，然后回车：")
        try:
            raw = input("> ").strip().strip('"').strip("'")
        except EOFError:  # 非交互环境（AI/脚本调用）：别甩 traceback
            sys.exit("没读到路径就退出了（当前不是手动输入的环境）。"
                     f"请把路径写在命令后面，例如：{PROG} 准备 \"D:\\Steam\\steamapps\\common\\Stardew Valley\\Mods\"")
        if not raw:
            sys.exit("没输入路径，退出。")
        if not os.path.isdir(raw):
            sys.exit(f"这个路径不存在：{raw}")
        path = raw
    scope_workspace(path)
    return path


def list_key(mods_root):
    return hashlib.md5(os.path.normcase(os.path.abspath(mods_root)).encode("utf-8")).hexdigest()[:8]


def list_dir_of(mods_root):
    return os.path.join(WORKSPACE, "清单", list_key(mods_root))


def has_list_files(mods_root):
    d = list_dir_of(mods_root)
    if not os.path.isdir(d):
        return False
    return any(f.endswith(("__todo.json", "__zh.json")) for f in os.listdir(d))


def scope_workspace(mods_root):
    """清单/名称/翻译包按 Mods 目录分开存，换一套 Mods 不会互相覆盖。
    目录名用路径的短哈希，不落任何真实路径（方便公开分享）。"""
    global LIST_DIR, NAME_DIR, PACKAGE_DIR, BATCH_DIR
    key = list_key(mods_root)
    LIST_DIR = os.path.join(WORKSPACE, "清单", key)
    NAME_DIR = os.path.join(WORKSPACE, "名称", key)
    PACKAGE_DIR = os.path.join(WORKSPACE, "翻译包", key)
    BATCH_DIR = os.path.join(WORKSPACE, "批次", key)
    for d in (LIST_DIR, NAME_DIR):
        os.makedirs(d, exist_ok=True)


def other_list_dirs():
    """别的 Mods 目录留下的清单，返回 [(清单目录, 那个 Mods 路径)]，方便提示用户带对路径。"""
    out_list = []
    root = os.path.join(WORKSPACE, "清单")
    if not os.path.isdir(root):
        return out_list
    for key in sorted(os.listdir(root)):
        d = os.path.join(root, key)
        if not os.path.isdir(d) or os.path.normcase(d) == os.path.normcase(LIST_DIR):
            continue
        for fn in os.listdir(d):
            if not fn.endswith(("__todo.json", "__zh.json")):
                continue
            try:
                meta = json.load(open(os.path.join(d, fn), encoding="utf-8")).get("meta", {})
            except Exception:  # noqa: BLE001
                continue
            if meta.get("dir"):
                out_list.append((d, mods_root_of(meta["dir"])))
                break
    return out_list


def mods_root_of(path):
    """清单里记的是 mod 目录，提示用户时得还原成 Mods 根目录。"""
    cur = path
    for _ in range(4):
        if os.path.basename(cur.rstrip("\\/")).lower() == "mods":
            return cur
        parent = os.path.dirname(cur.rstrip("\\/"))
        if not parent or parent == cur:
            break
        cur = parent
    return path


# ---------------------------------------------------------------- 第 1 步：官方中文库
def norm(s):
    return re.sub(r"\s+", " ", (s or "").strip()).lower()


def has_cjk(s):
    return any("\u4e00" <= ch <= "\u9fff" for ch in s or "")


def load_parallel():
    """星露谷官方中文对照库（1.1 万条）：整句对得上就直接用官方译文，这是第 1 步的底本。
    跳过事件脚本那种超长串、跳过原文与译文相同的行（官方也没翻的）。"""
    table = {}
    if not os.path.isfile(PARALLEL):
        return table
    with open(PARALLEL, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            en = norm(row.get("英文原文"))
            zh = (row.get("官方中文") or "").strip()
            if not en or not zh or en == norm(zh) or len(en) > 300 or not has_cjk(zh):
                continue
            table.setdefault(en, zh)
    return table


# ---------------------------------------------------------------- 译文记忆库
def load_memory():
    """英文原文 → 中文译文。同一句话在别的 mod 里翻过，就照旧复用，跨 mod 叫法才一致。"""
    mem = {}
    if not os.path.isfile(MEMORY_CSV):
        return mem
    with open(MEMORY_CSV, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            en, zh = (row.get("英文") or "").strip(), (row.get("中文") or "").strip()
            if en and zh:
                mem[en] = zh
    return mem


def save_memory(pairs):
    if not pairs:
        return
    old = {}
    if os.path.isfile(MEMORY_CSV):
        with open(MEMORY_CSV, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                en, zh = (row.get("英文") or "").strip(), (row.get("中文") or "").strip()
                if en and zh:
                    old[en] = (zh, row.get("Mod", ""), row.get("时间", ""))
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    for en, (zh, mod) in pairs.items():
        if zh and zh != en:
            old[en] = (zh, mod, now)
    os.makedirs(os.path.dirname(MEMORY_CSV), exist_ok=True)
    with open(MEMORY_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["英文", "中文", "Mod", "时间"])
        for en, (zh, mod, t) in old.items():
            w.writerow([en, zh, mod, t])


# ---------------------------------------------------------------- 准备
def cmd_prepare(args):
    core = load_core()
    mods_root = ask_mods(args.mods, follow_list=False)
    gloss = core.load_glossary(args.glossary)
    mods = core.find_mods(mods_root)
    if not mods:
        sys.exit(f"{mods_root} 下没有找到任何 mod（要含 manifest.json）。")
    mods = only_filter(mods, getattr(args, "only", ""))
    out(game_root_note(mods_root))

    os.makedirs(LIST_DIR, exist_ok=True)
    os.makedirs(REPORT_DIR, exist_ok=True)

    # 清掉指向已不存在 mod 的旧清单（只删 dir 不存在的，别动用户正在填的）
    for fn in os.listdir(LIST_DIR):
        if not fn.endswith("__todo.json"):
            continue
        fp = os.path.join(LIST_DIR, fn)
        try:
            d = json.load(open(fp, encoding="utf-8")).get("meta", {}).get("dir", "")
        except Exception:  # noqa: BLE001
            continue
        if d and not os.path.isdir(d):
            os.remove(fp)
            out(f"  （清掉过期清单：{os.path.basename(fp)}）")

    rows, todo_total, todo_mods, need_pkg = [], 0, [], []
    mem = load_memory()
    par = load_parallel()
    mem_hit = par_hit = 0
    broken = []
    for path, man in mods:
        info = core.classify(path, man)
        i, cp = info["i18n"], info["cp"]
        name = info["name"]
        base = safe(name)
        # 读不动的文件别装没事：静默跳过会让新用户以为「已经全中文了」
        if man.get("_error"):
            broken.append((name, f"manifest.json 读不动（{man['_error']}）"))
        dp = os.path.join(path, "i18n", "default.json")
        if i["has_i18n"] and os.path.isfile(dp):
            try:
                core.load_json(dp)
            except Exception as exc:  # noqa: BLE001
                broken.append((name, f"i18n/default.json 不是合法 JSON（{exc}）"))
        rows.append([name, os.path.basename(path), info["uid"], info["version"], info["kind"],
                     i["default_keys"], i["zh_keys"], info["need"],
                     cp["i18n_tokens"], len(cp["inline"]), info["action"]])

        entries = []
        if i["default_keys"] and info["need"]:
            default = core.load_json(os.path.join(path, "i18n", "default.json"))
            zh = {}
            zp = os.path.join(path, "i18n", LOCALE + ".json")
            if os.path.isfile(zp):
                try:
                    zh = core.load_json(zp)
                except Exception:  # noqa: BLE001
                    zh = {}
            for k in i["todo"] + i["leftover"]:
                en = str(default.get(k, ""))
                off = par.get(norm(en), "")
                memo = mem.get(en, "")
                if off:
                    par_hit += 1
                elif memo:
                    mem_hit += 1
                entries.append({
                    "key": k, "en": en,
                    "suggest": core.suggest(gloss, en),
                    "terms": core.hit_terms(gloss, en),
                    "zh": off or memo,
                    "note": ("官方原句" if off else ("记忆库" if memo else
                             ("缺键" if k in i["todo"] else "跟英文一样没翻"))),
                })
        if entries:
            payload = {
                "meta": {"mod": name, "uid": info["uid"], "dir": path,
                         "total_keys": i["default_keys"], "already_zh": len(zh),
                         "extracted": len(entries),
                         "填法": "把每条 entries[].zh 填成中文，其它字段不要动"},
                "entries": entries,
            }
            core.dump_json(os.path.join(LIST_DIR, base + "__todo.json"), payload)
            todo_total += len(entries)
            todo_mods.append(name)

        if cp["is_cp"] and cp["inline"]:
            need_pkg.append((name, len(cp["inline"])))

    csv_path = os.path.join(REPORT_DIR, "汉化现状_筛选.csv" if only_parts(getattr(args, "only", "")) else "汉化现状.csv")
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Mod", "目录名", "UniqueID", "版本", "类型", "总键数", "已有中文键",
                    "待译键", "CP占位用量", "CP写死条数", "建议动作"])
        w.writerows(rows)

    write_ai_doc(mods_root, todo_total, todo_mods, need_pkg)

    out("")
    out("=" * 62)
    out(f"扫了 {len(mods)} 个 mod：{todo_total} 条要翻，涉及 {len(todo_mods)} 个 mod")
    if par_hit:
        out(f"  第 1 步 官方库命中 {par_hit} 条（整句有官方译文，直接照抄）")
    if mem_hit:
        out(f"  第 1.5 步 记忆库命中 {mem_hit} 条（以前翻过的同句）")
    left = todo_total - par_hit - mem_hit
    if left:
        out(f"  第 2 步 交给 AI 的：{left} 条（转成通俗中文，第 3 步再润）")
    if todo_mods:
        out("  待译：" + "、".join(todo_mods[:6]) + ("…" if len(todo_mods) > 6 else ""))
    if need_pkg:
        out("  另有 %d 个内容包把文本写死在 content.json 里，本工具不自动改：" % len(need_pkg))
        for n, c in need_pkg[:4]:
            out(f"    · {n}（{c} 条）")
    if broken:
        merged = {}
        for n, why in broken:
            merged.setdefault(n, []).append(why)
        out("  有 %d 个 mod 的文件读不动，这次不碰它们：" % len(merged))
        for n, whys in list(merged.items())[:4]:
            out(f"    · {n} — " + "；".join(whys))
        out("    （多半是被别的工具改坏了或者存成了 GBK；先在游戏里看还是英文，就把那个 JSON 修回 UTF-8 再跑）")
    out("=" * 62)
    out(f"清单目录：{LIST_DIR}")
    out(f"现状报告：{csv_path}")
    out(f"AI 任务书：{AI_DOC}")
    if todo_total == 0:
        out("")
        if broken:
            out("能读的 mod 都没啥要翻的了；上面那几个读不动的先修一下再看。")
        else:
            out("没有要翻的东西：该有中文的 mod 都已经齐了。想检查质量就运行： python 一键汉化.py 体检")
        return 0
    out("")
    if todo_total > BATCH_SIZE:
        out(f"条目不少（{todo_total} 条 > 每批 {BATCH_SIZE} 条），建议走分批，免得 AI 一次吞太多翻串：")
        out("  python 一键汉化.py 分段      # 切成批次，每批 30 条")
        out("  → 让 AI 逐批填 zh → python 一键汉化.py 合并")
        out("  → python 一键汉化.py 安装")
    else:
        out("下一步二选一：")
        out("  A. 把 AI指令.md 和一个 __todo.json 发给豆包/本地 AI，让它填好 zh 字段再放回来")
        out("  B. 自己打开 __todo.json，把 zh 改成中文")
        out("")
        out("填完后运行： python 一键汉化.py 安装")
    return 0


def write_ai_doc(mods_root, todo_total, todo_mods, need_pkg):
    doc = f"""# 星露谷 Mod 汉化任务书

生成时间：{time.strftime('%Y-%m-%d %H:%M')}
游戏 Mods 目录：{mods_root}
待译总量：{todo_total} 条，共 {len(todo_mods)} 个 mod

必须是三步走：

- **第 1 步 官方库对照**：`note` 写着「官方原句」的条目，`zh` 已经是游戏官方译文，**原样保留，不要改**。
  这些是星露谷本体 1.1 万条官方中英对照里整句命中的，改了反而跟游戏里其他文本对不上。
- **第 1.5 步 记忆库**：`note` 写着「记忆库」的，是以前翻过的同一句话，一致优先，除非明显错。
- **第 2 步 AI 翻译**：其余 `zh` 为空的，由你翻成中文。官方术语一律照 `terms`，
  没有官方译法的按语境自己定，别生造冷僻词。
- **第 3 步 通俗化**：翻完跑 `python 一键汉化.py 润色`，脚本会挑出翻译腔、太长、漏译的句子，
  你再把那些句子改成玩家一眼读懂的大白话——意思不变、占位符不动。

## 给 AI 的话（整段复制即可）

你是星露谷 Mod 汉化译者。清单文件在 `工作区/清单/*__todo.json`，
结构是 `{{"meta": ..., "entries": [{ {"key","en","suggest","terms","zh"}}]}}`。

请只做一件事：把 `zh` 还空着的条目填成简体中文（`note` 是「官方原句」的不要动），
其它字段一个字都不要改，
然后把整份文件原样保存回同一路径（UTF-8，不要加 BOM）。

必须遵守的 6 条：

1. **`{{{{...}}}}`、`%value`、`{{0}}`、`$h`、`$s`、`$u`、`$l`、`@`、`#$e#`、`#$b#` 原样保留**，
   位置也不动。少一个游戏就报红字。
2. **`terms` 里给出的词，必须用它的中文**，不许自己换说法。这是游戏官方译名
   （例如 Raccoon→浣熊先生、Junimo→祝尼魔、Starfruit→星之果实）。
3. 数字两边各留一个半角空格：`12 个`、`3 天`。
4. 标点用中文全角：`，。：！？` 和 `……`、`——`；不要用 `...`。
5. 语气跟官方一致：村民对话口语化、简短；道具描述用书面陈述句；
   配置项（`config.*`）用「是否……」「……的值」这种说明书语气。
6. 专有品牌词保留拉丁字母（Joja 不译成「乔家」），玩家可选的名字 `@` 不动。

如果某条实在不该翻（纯占位符、纯路径），`zh` 就照抄 `en`，安装时会被自动跳过。

## 翻译标准：信 · 达 · 雅

- **信（准确）**：意思不许增删，专有名词照 `terms`，数字、条件、否定不能翻反。
- **达（通顺）**：按中文语序重写句子，不要「英文语序 + 中文词」的硬译；
  长句拆成两三句，游戏对话框一行别超过 40 个汉字。
- **雅（贴人物）**：村民要有人味——阿比盖尔跳胼、谢恩丧气、卡洛琳温柔、齐先生端着；
  系统提示冷静克制；道具描述像图鉴。同一句英文在不同 mod 里要保持同一说法。

分批流程（条目多的时候用，避免一次吞太多翻串）：

```
python 一键汉化.py 分段      # 切批次，默认每批 30 条，越小的批次译文越稳
（AI 一次只处理 工作区\\批次\\xxx__pNN.json，填 zh 存回原路径）
python 一键汉化.py 合并      # 回灌进清单
python 一键汉化.py 安装
```

`工作区\\记忆库.csv` 是自动长起来的译文库：装过一次的句子，下次遇到同样的英文会自动预填，
保证跨 mod 叫法一致，也省掉重复翻译。

## 不许做的事

- 不要改 mod 目录里的任何文件，只改清单 json。
- 不要新增或删除 entries。
- 不要输出解释、不要加 markdown 代码块，只交回 json 文件。

## 内容包提醒

以下 mod 把文本直接写在 content.json 里，没有 i18n 机制，改不了源文件
（作者升级会覆盖），需要单独做 Content Patcher 覆盖包，本任务书不包含：

{chr(10).join('- ' + n + f'（{c} 条）' for n, c in need_pkg) if need_pkg else '- 无'}
"""
    os.makedirs(os.path.dirname(AI_DOC), exist_ok=True)
    with open(AI_DOC, "w", encoding="utf-8", newline="\n") as f:
        f.write(doc)


# ---------------------------------------------------------------- 安装
def cmd_install(args):
    core = load_core()
    mods_root = ask_mods(args.mods)
    mods = core.find_mods(mods_root)
    if not mods:
        sys.exit(f"{mods_root} 下没有找到任何 mod。")

    by_base = {safe(man.get("Name") or os.path.basename(p)): (p, man) for p, man in only_filter(mods, getattr(args, "only", ""))}
    files = []
    if os.path.isdir(LIST_DIR):
        files = [f for f in os.listdir(LIST_DIR) if f.endswith(("__todo.json", "__zh.json"))]
    if not files:
        hint = "（--only 指定的 mod 可能都已经翻完了）" if only_parts(getattr(args, "only", "")) else ""
        others = other_list_dirs()
        if others:
            sys.exit(f"{LIST_DIR} 里没有清单文件，先运行 准备。{hint}\n"
                     f"  这台机器上别的 Mods 留有清单：{others[0][1]}\n"
                     f"  刚才若是那个目录，把路径带上再跑一次：{PROG} 安装 \"{others[0][1]}\"")
        sys.exit(f"{LIST_DIR} 里没有清单文件，先运行 准备。{hint}")

    logs, done, skipped = [], 0, 0
    all_pairs = {}
    for base, (path, man) in by_base.items():
        dp = os.path.join(path, "i18n", "default.json")
        if not os.path.isfile(dp):
            continue
        todo = os.path.join(LIST_DIR, base + "__todo.json")
        only = os.path.join(LIST_DIR, base + "__zh.json")
        got = {}
        if os.path.isfile(todo):
            for item in core.load_json(todo).get("entries", []):
                v = str(item.get("zh", "")).strip()
                if v and v != str(item.get("en", "")).strip():
                    got[item["key"]] = v
        if os.path.isfile(only):
            got.update(core.load_json(only))
        if not got:
            continue

        default = core.load_json(dp)
        errors, warns = [], []
        for k, zh in got.items():
            if k not in default:
                warns.append(f"{k}：default.json 里没这个键，跳过")
                continue
            e, w = core.validate_pair(k, str(default[k]), zh)
            errors += [f"{k}：{x}" for x in e]
            warns += [f"{k}：{x}" for x in w]

        name = man.get("Name", base)
        out(f"\n=== {name} ===")
        out(f"  可写入 {len(got)} 条，错误 {len(errors)}，提醒 {len(warns)}")
        for x in errors[:5]:
            out("   [错误]", x)
        for x in warns[:5]:
            out("   [提醒]", x)
        if errors:
            skipped += 1
            out("   → 没写（先改掉错误）")
            continue

        for k, v in got.items():
            if k in default and v and v != str(default[k]).strip() and not args.dry_run:
                all_pairs[str(default[k])] = (v, name)

        i18n_dir = os.path.join(path, "i18n")
        zp = os.path.join(i18n_dir, LOCALE + ".json")
        bi_mode = core.bilingual_mode(getattr(args, "bilingual", None))

        if args.package:
            out_dir = os.path.join(PACKAGE_DIR, base, "i18n")
            os.makedirs(out_dir, exist_ok=True)
            merged = {}
            if os.path.isfile(zp):
                merged = core.load_json(zp)
            merged.update({k: v for k, v in got.items() if k in default})
            packed = {k: core.bilingual(merged.get(k, default[k]), default[k], bi_mode) for k in default}
            core.dump_json(os.path.join(out_dir, LOCALE + ".json"), packed)
            with open(os.path.join(PACKAGE_DIR, base, "放这里.txt"), "w", encoding="utf-8") as f:
                f.write(f"把本文件夹里的 i18n 整个覆盖进：\n{path}\n")
            out(f"   → 翻译包已生成：{os.path.join(PACKAGE_DIR, base)}（不动原 mod）")
            logs.append([time.strftime("%Y-%m-%d %H:%M:%S"), name, "翻译包", zp, ""])
            done += 1
            continue

        if args.dry_run:
            out("   --dry-run：只校验，没写盘")
            done += 1
            continue

        merged = {}
        if os.path.isfile(zp):
            try:
                merged = core.load_json(zp)
            except Exception:  # noqa: BLE001
                merged = {}
        bak = zp + ".bak"
        had_zh = os.path.isfile(zp)   # 记住原来有没有，撤销时才知道该删还是该还原
        if os.path.isfile(zp):
            shutil.copy2(zp, bak) if not os.path.isfile(bak) else None
        merged.update({k: v for k, v in got.items() if k in default})
        ordered = {k: core.bilingual(merged.get(k, default[k]), default[k], bi_mode) for k in default}
        core.dump_json(zp, ordered)
        back = core.load_json(zp)
        assert back == ordered
        out(f"   → 已写入 {os.path.basename(zp)}（{len(ordered)} 键，读回一致"
            f"{'，备份 ' + os.path.basename(bak) if os.path.isfile(bak) else '，新建文件（原来没有 zh，无需备份）'}）")
        logs.append([time.strftime("%Y-%m-%d %H:%M:%S"), name, "写入" if had_zh else "新建",
                     rel_to(zp, mods_root),
                     os.path.basename(bak) if os.path.isfile(bak) else ""])
        done += 1

    if logs:
        new = not os.path.isfile(LOG_CSV)
        with open(LOG_CSV, "a", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["时间", "Mod", "动作", "文件", "备份"])
            w.writerows(logs)

    if all_pairs:
        save_memory(all_pairs)
        out(f"\n译文记忆库 +{len(all_pairs)} 条（{MEMORY_CSV}），下个 mod 遇到同句会自动复用")

    out("")
    out("=" * 62)
    out(f"完成：{done} 个 mod 处理成功，{skipped} 个因错误跳过")
    if done:
        out("重启游戏即可看到中文（SMAPI 每次启动读 i18n，不用重装 mod）。")
        out("想撤回：python 一键汉化.py 撤销")
    out("=" * 62)
    return 0 if skipped == 0 else 2


def rel_to(path, root):
    """记录里只存相对 Mods 的路径，避免把使用者本机的绝对路径写进 csv。"""
    try:
        r = os.path.relpath(path, root)
        return path if r.startswith("..") else r
    except ValueError:
        return path


def resolve_logged(p, root):
    """把记录里的路径还原成绝对路径；旧记录可能存的是绝对路径，也照常兼容。"""
    return p if os.path.isabs(p) else os.path.join(root, p)


# ---------------------------------------------------------------- 撤销
def cmd_undo(args):
    mods_root = ask_mods(args.mods)
    if not os.path.isfile(LOG_CSV):
        sys.exit("没有安装记录，没东西可撤。")
    restored, missing, skipped, removed = 0, 0, 0, 0
    seen = set()  # 同一个文件被装过好几次，只还原一次
    rows = list(csv.DictReader(open(LOG_CSV, encoding="utf-8-sig", newline="")))
    # 只要这个文件曾经由「新建」产生过，撤销时就该把它删掉，而不是还原成我们写的那一版
    created = {os.path.normcase(os.path.abspath(resolve_logged(r["文件"], mods_root)))
               for r in rows if r.get("动作") == "新建"}
    for row in rows:
        if row.get("动作") not in ("写入", "新建", "改名"):
            continue
        zp = resolve_logged(row["文件"], mods_root)
        key = os.path.normcase(os.path.abspath(zp))
        if key in seen:
            continue
        seen.add(key)
        # 只撤当前 Mods 目录下的东西，别误伤别的路径（例如记录里残留的其他环境）
        if os.path.normcase(os.path.abspath(zp)).find(
                os.path.normcase(os.path.abspath(mods_root))) != 0:
            skipped += 1
            continue
        label = os.path.basename(os.path.dirname(zp))
        if os.path.basename(zp) == "zh.json":
            label = os.path.basename(os.path.dirname(os.path.dirname(zp)))
        if key in created and row.get("动作") != "改名":
            # 安装时这个文件本来不存在：撤销 = 删掉它（连同我们留下的 .bak）
            if os.path.isfile(zp):
                os.remove(zp)
                removed += 1
                out(f"已删除 {label}（安装时新建的 zh.json，原本没有）")
            if os.path.isfile(zp + ".bak"):
                os.remove(zp + ".bak")
            continue
        bak = zp + ".bak"
        if os.path.isfile(bak):
            shutil.copy2(bak, zp)
            restored += 1
            out(f"已还原 {label}{'（名称）' if row.get('动作') == '改名' else ''}")
        elif os.path.isfile(zp):
            # 文件在、备份丢了：真丢备份，值得提示
            missing += 1
        else:
            # 文件本身也不在这个 Mods 下，就当不是这份环境的记录，静默跳过
            skipped += 1
    out(f"\n还原 {restored} 个，删除 {removed} 个新建文件，缺备份 {missing} 个"
        + (f"，跳过 {skipped} 个不在当前 Mods 的记录" if skipped else "") + "。")
    return 0


# ---------------------------------------------------------------- 体检
def cmd_check(args):
    core = load_core()
    mods_root = ask_mods(args.mods)
    args2 = argparse.Namespace(mods=mods_root)
    return core.cmd_verify(args2)


# ---------------------------------------------------------------- 重算 i18n 里的中英（默认清成纯中文）
def cmd_bilingual(args):
    """按当前模式重算每一个 zh.json：
    默认 mono = 把 i18n 里的「中文 / English」尾巴清掉，只留中文（英文原文仍在 .bak）；
    加 --bilingual auto/back 则反过来补回英文原文。
    顺带处理 SMAPI 自己的 smapi-internal\\i18n\\zh.json。"""
    core = load_core()
    mods_root = ask_mods(args.mods)
    mode = core.bilingual_mode(getattr(args, "bilingual", None))
    cleaning = mode in ("mono", "off", "zh", "cn")

    targets = []
    for path, man in core.find_mods(mods_root):
        zp = os.path.join(path, "i18n", LOCALE + ".json")
        dp = os.path.join(path, "i18n", "default.json")
        if os.path.isfile(zp) and os.path.isfile(dp):
            targets.append((man.get("Name") or os.path.basename(path), zp, dp))
    smapi_i18n = os.path.join(os.path.dirname(os.path.abspath(mods_root)), "smapi-internal", "i18n")
    if os.path.isfile(os.path.join(smapi_i18n, "default.json")):
        sp = os.path.join(smapi_i18n, LOCALE + ".json")
        if os.path.isfile(sp):
            targets.append(("SMAPI 本体", sp, os.path.join(smapi_i18n, "default.json")))

    if not targets:
        sys.exit("没找到任何已翻好的 zh.json。")

    logs, changed, same = [], 0, 0
    for name, zp, dp in targets:
        try:
            zh, default = core.load_json(zp), core.load_json(dp)
        except Exception as e:  # noqa: BLE001
            out(f"  [跳过] {name}：{e}")
            continue
        fixed, hit = {}, 0
        for k, v in zh.items():
            if k not in default:
                fixed[k] = v
                continue
            new = core.bilingual(v, default[k], mode)
            fixed[k] = new
            if new != v:
                hit += 1
        if not hit:
            same += 1
            continue
        if getattr(args, "dry_run", False):
            out(f"  · {name}：{hit} 条会调整（--dry-run，没写盘）")
            continue
        bak = zp + ".bak"
        if not os.path.isfile(bak):
            shutil.copy2(zp, bak)
        core.dump_json(zp, fixed)
        assert core.load_json(zp) == fixed
        out(f"  ✓ {name}：{hit} 条{'清成纯中文' if cleaning else '调整'}")
        logs.append([time.strftime("%Y-%m-%d %H:%M:%S"), name, "双语", rel_to(zp, mods_root),
                     os.path.basename(bak) if os.path.isfile(bak) else ""])
        changed += 1

    if logs:
        new_file = not os.path.isfile(LOG_CSV)
        with open(LOG_CSV, "a", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            if new_file:
                w.writerow(["时间", "Mod", "动作", "文件", "备份"])
            w.writerows(logs)
    out("")
    out("=" * 62)
    if cleaning:
        out(f"纯中文完成：改了 {changed} 个 mod，{same} 个本来就是纯中文。")
        if changed:
            out("重开游戏，i18n 里只会显示中文（英文原文仍在 .bak 里）。")
            out("Mod 名称和 dll 里那几条不在这条命令范围内，它们按双语/原文规则单独处理。")
    else:
        out(f"双语完成：改了 {changed} 个 mod，{same} 个本来就已经带着英文。")
        if changed:
            out("重开游戏即可看到「中文 / English」并排显示。")
    out("=" * 62)
    return 0


# ---------------------------------------------------------------- 分段（大 mod 分批翻）
def _todo_entries(payload):
    return [e for e in payload.get("entries", []) if not str(e.get("zh", "")).strip()
            or str(e.get("zh", "")).strip() == str(e.get("en", "")).strip()]


def cmd_split(args):
    ask_mods(getattr(args, "mods", ""))
    if not os.path.isdir(LIST_DIR):
        sys.exit(f"{LIST_DIR} 里没有清单，先运行 准备。")
    size = max(3, int(getattr(args, "batch", 0) or BATCH_SIZE))
    files = [f for f in os.listdir(LIST_DIR) if f.endswith("__todo.json")]
    if not files:
        sys.exit("清单为空，先运行 准备。")
    os.makedirs(BATCH_DIR, exist_ok=True)
    for old in os.listdir(BATCH_DIR):
        if old.endswith(".json"):
            os.remove(os.path.join(BATCH_DIR, old))

    made, total = 0, 0
    core = load_core()
    for fn in files:
        base = fn[: -len("__todo.json")]
        payload = core.load_json(os.path.join(LIST_DIR, fn))
        todo = _todo_entries(payload)
        if not todo:
            continue
        parts = (len(todo) + size - 1) // size
        for n in range(parts):
            chunk = todo[n * size:(n + 1) * size]
            blob = {
                "meta": {"mod": payload.get("meta", {}).get("mod", base),
                         "dir": payload.get("meta", {}).get("dir", ""),
                         "批次": f"{n + 1}/{parts}", "本批条数": len(chunk),
                         "填法": "只改 entries[].zh，其它字段不要动；整份原样存回"},
                "entries": chunk,
            }
            with open(os.path.join(BATCH_DIR, f"{base}__p{n + 1:02d}.json"), "w",
                      encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(blob, ensure_ascii=False, indent=4))
                f.write("\n")
            made += 1
        total += len(todo)

    if not made:
        out("清单里的条目都已经有中文了，不用分批。直接： python 一键汉化.py 安装")
        return 0
    out(f"切好 {made} 个批次，共 {total} 条（每批 ≤ {size} 条）")
    out(f"批次目录：{BATCH_DIR}")
    out("")
    out("让 AI 一进一出：一次只丢一个 __pNN.json，填完 zh 存回原路径；全部填完运行：")
    out("  python 一键汉化.py 合并")
    return 0


def cmd_merge(args):
    ask_mods(getattr(args, "mods", ""))
    dirs = [d for d in (BATCH_DIR, POLISH_DIR) if os.path.isdir(d)]
    if not dirs:
        sys.exit("还没有批次或润色文件，先运行： python 一键汉化.py 分段 / 润色")
    got, files = {}, []
    for d in dirs:
        for fn in os.listdir(d):
            if fn.endswith(".json"):
                files.append(os.path.join(d, fn))
    if not files:
        sys.exit("批次和润色目录都是空的，先运行 分段 或 润色。")
    need = {}
    for fp in files:
        base = os.path.basename(fp).split("__")[0]
        d = json.load(open(fp, encoding="utf-8"))
        for e in d.get("entries", []):
            zh = str(e.get("zh", "")).strip()
            if zh and zh != str(e.get("en", "")).strip():
                got.setdefault(base, {})[e["key"]] = zh
            else:
                need[base] = need.get(base, 0) + 1

    merged = 0
    for base, pairs in got.items():
        tp = os.path.join(LIST_DIR, base + "__todo.json")
        if not os.path.isfile(tp):
            continue
        payload = json.load(open(tp, encoding="utf-8"))
        for e in payload.get("entries", []):
            if e["key"] in pairs:
                e["zh"] = pairs[e["key"]]
                merged += 1
        with open(tp, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(payload, ensure_ascii=False, indent=4))
            f.write("\n")

    left = sum(need.values())
    out(f"合并 {merged} 条进清单" + (f"，还有 {left} 条仍是空的（对应批次没填）" if left else "，全齐了"))
    out("下一步： python 一键汉化.py 安装")
    return 0


# ---------------------------------------------------------------- 第 3 步：润色（通俗化）
STIFF = ["进行", "关于", "对于", "使得", "被…所", "的一个", "因此", "并且", "以及",
         "然而", "非常", "十分", "般地", "之", "所"]
HAN = re.compile(r"[\u4e00-\u9fff]")


def polish_flags(en, zh):
    """挑出「能看懂但不像人话」的句子：翻译腔、太长、半角标点、漏译/啰嗦。"""
    flags = []
    han = len(HAN.findall(zh))
    hits = [w for w in STIFF if w in zh]
    if hits:
        flags.append("翻译腔:" + "/".join(hits[:3]))
    if re.search(r"的[^，。！？；]{0,8}的[^，。！？；]{0,8}的", zh):
        flags.append("的的不休")
    if han > 40:
        flags.append(f"太长({han}字)")
    if re.search(r"[\u4e00-\u9fff][,.!?;:]", zh) or re.search(r"[,!?;:][\u4e00-\u9fff]", zh):
        flags.append("半角标点")
    words = len(re.findall(r"[A-Za-z']+", en)) or 1
    ratio = han / words
    if ratio < 0.8:
        flags.append("疑似漏译")
    elif ratio > 3.2:
        flags.append("疑似啰嗦")
    if re.search(r"[A-Za-z]{5,}", re.sub(r"\{\{.*?\}\}|\{.*?\}|%.*?%|\$\w", "", zh)):
        flags.append("英文残留")
    return flags


def cmd_polish(args):
    ask_mods(getattr(args, "mods", ""))
    if not os.path.isdir(LIST_DIR):
        sys.exit(f"{LIST_DIR} 里没有清单，先运行 准备。")
    os.makedirs(POLISH_DIR, exist_ok=True)
    for old in os.listdir(POLISH_DIR):
        if old.endswith(".json"):
            os.remove(os.path.join(POLISH_DIR, old))

    rows, made, total = [], 0, 0
    for fn in [f for f in os.listdir(LIST_DIR) if f.endswith("__todo.json")]:
        base = fn[: -len("__todo.json")]
        payload = json.load(open(os.path.join(LIST_DIR, fn), encoding="utf-8"))
        mod = payload.get("meta", {}).get("mod", base)
        picked = []
        for e in payload.get("entries", []):
            en, zh = str(e.get("en", "")), str(e.get("zh", "")).strip()
            if not zh or zh == en.strip() or not has_cjk(zh):
                continue
            flags = polish_flags(en, zh)
            if flags:
                picked.append({"key": e["key"], "en": en, "zh": zh,
                               "问题": "、".join(flags), "note": "改写成更口语、更像人说的中文，只动 zh"})
                rows.append([mod, e["key"], en, zh, "、".join(flags)])
        if picked:
            blob = {"meta": {"mod": mod, "本批条数": len(picked),
                            "填法": "把 entries[].zh 改成更通俗的中文；意思不能变，占位符不能动"},
                   "entries": picked}
            with open(os.path.join(POLISH_DIR, f"{base}__polish.json"), "w",
                      encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(blob, ensure_ascii=False, indent=4))
                f.write("\n")
            made += len(picked)
        total += 1

    if not made:
        out("润色清单是空的：现有译文没有明显翻译腔、超长或漏译，可以直接装。")
        return 0

    with open(POLISH_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Mod", "键", "英文", "现译", "问题"])
        w.writerows(rows)
    out(f"挑了 {made} 条需要通俗化，涉及 {total} 个 mod")
    out(f"润色清单：{POLISH_CSV}")
    out(f"待改文件：{POLISH_DIR}\\_*__polish.json")
    out("")
    out("让 AI 把每条 zh 改成更像人话的中文（意思不变、占位符不动），存回原路径，然后：")
    out("  python 一键汉化.py 合并     # 批次和润色都会一起回灌")
    out("  python 一键汉化.py 安装")
    return 0


# ---------------------------------------------------------------- Mod 名称汉化
NAME_DIR = os.path.join(WORKSPACE, "名称")


def read_manifest(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def mask_json_comments(raw):
    """把 // 与 /* */ 注释替换成空格（保留长度与换行，字符串内的不动）。"""
    chars = list(raw)
    i, n, in_str = 0, len(raw), False
    while i < n:
        c = raw[i]
        if in_str:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            i += 1
            continue
        if c == "/" and i + 1 < n and raw[i + 1] == "/":
            while i < n and raw[i] not in "\r\n":
                chars[i] = " "
                i += 1
            continue
        if c == "/" and i + 1 < n and raw[i + 1] == "*":
            chars[i] = chars[i + 1] = " "
            i += 2
            while i < n and not (raw[i] == "*" and i + 1 < n and raw[i + 1] == "/"):
                if raw[i] not in "\r\n":
                    chars[i] = " "
                i += 1
            if i < n:
                chars[i] = " "
                if i + 1 < n:
                    chars[i + 1] = " "
                i += 2
            continue
        i += 1
    return "".join(chars)


def lenient_json_loads(text):
    """SMAPI 风格的宽松解析：容忍 // 与 /* */ 注释、尾逗号。"""
    t = mask_json_comments(text)
    t = re.sub(r",(\s*)}", r"\1}", t)
    t = re.sub(r",(\s*)]", r"\1]", t)
    return json.loads(t)


def rewrite_manifest_name(path, new_name):
    """只改顶层 "Name" 的值，其它字节原样保留（原缩进、注释、BOM 都不动）。"""
    with open(path, "rb") as f:
        raw_bytes = f.read()
    bom = raw_bytes.startswith(b"\xef\xbb\xbf")
    raw = raw_bytes.decode("utf-8-sig")
    masked = mask_json_comments(raw)
    m = None
    for cand in re.finditer(r'("Name"\s*:\s*)"((?:[^"\\]|\\.)*)"', raw):
        if masked[cand.start(1)] == '"':   # 落在注释里的不算
            m = cand
            break
    if not m:
        return None
    old = json.loads('"' + m.group(2) + '"')
    raw2 = raw[:m.start(2)] + json.dumps(new_name, ensure_ascii=False)[1:-1] + raw[m.end(2):]
    data = lenient_json_loads(raw2)
    assert data.get("Name") == new_name, "改写后 Name 校验失败"
    with open(path, "wb") as f:
        f.write((b"\xef\xbb\xbf" if bom else b"") + raw2.encode("utf-8"))
    return old


def cmd_names(args):
    core = load_core()
    mods_root = ask_mods(args.mods)
    gloss = core.load_glossary(args.glossary)
    par = load_parallel()
    mods = only_filter(core.find_mods(mods_root), getattr(args, "only", ""))
    if not mods:
        sys.exit(f"{mods_root} 下没有找到任何 mod。")
    os.makedirs(NAME_DIR, exist_ok=True)

    rows, entries = [], []
    for path, man in mods:
        mp = os.path.join(path, "manifest.json")
        name = str(man.get("Name") or "")
        uid = str(man.get("UniqueID") or man.get("UniqueId") or "")
        author = str(man.get("Author") or "")
        if (uid.startswith("SMAPI.") or author.strip().lower() == "smapi") and not args.force:
            rows.append([os.path.basename(path), uid, name, "", len(name), "SMAPI 自带，跳过"])
            continue
        zh = has_cjk(name)
        if zh and not args.force:
            rows.append([os.path.basename(path), uid, name, "", len(name), "已是中文，跳过"])
            continue
        sug = par.get(norm(name), "") or core.suggest(gloss, name)
        terms = core.hit_terms(gloss, name)
        rows.append([os.path.basename(path), uid, name, sug, len(name), "待定名"])
        entries.append({"dir": os.path.basename(path), "manifest": rel_to(mp, mods_root), "uid": uid,
                        "en": name, "suggest": sug, "terms": terms, "zh": sug, "note": ""})

    with open(os.path.join(NAME_DIR, "名称对照.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Mod 目录", "UniqueID", "现在是", "建议名", "字数", "状态"])
        w.writerows(rows)
    payload = {"meta": {"mods_root": mods_root, "总数": len(entries),
                        "填法": "把 entries[].zh 改成中文名，其它字段不要动"},
               "entries": entries}
    with open(os.path.join(NAME_DIR, "待译.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(payload, ensure_ascii=False, indent=4))
        f.write("\n")

    out("")
    out("=" * 62)
    out(f"扫了 {len(mods)} 个 mod：{len(entries)} 个名字要汉化，{len(mods) - len(entries)} 个已是中文")
    for e in entries[:8]:
        tip = "、".join(f"{a}→{b}" for a, b in e["terms"][:3])
        out(f"  · {e['en']}  →  {e['suggest'] or '（待定）'}" + (f"　[官方术语：{tip}]" if tip else ""))
    out("=" * 62)
    out(f"对照表：{os.path.join(NAME_DIR, '名称对照.csv')}")
    out(f"待译文件：{os.path.join(NAME_DIR, '待译.json')}")
    if not entries:
        out("没有要改的名字。")
        return 0
    out("")
    out("让 AI 把每个 zh 写成中文名（不超过 20 字、不要换行、别带引号），存回原文件，然后：")
    out("  python 一键汉化.py 名称安装")
    out("（默认就是「中文名（English）」，好搜索也好认；想要纯中文： 名称安装 --mono）")
    return 0


def _name_manifest(args):
    """找名称清单：优先当前 Mods 的作用域目录，其次兼容根目录旧位置，再其次全局唯一一份。"""
    direct = os.path.join(NAME_DIR, "待译.json")
    if os.path.isfile(direct):
        return direct
    legacy = os.path.join(WORKSPACE, "名称", "待译.json")
    if os.path.isfile(legacy):
        return legacy
    base = os.path.join(WORKSPACE, "名称")
    subs = [os.path.join(base, d, "待译.json") for d in
            (os.listdir(base) if os.path.isdir(base) else [])]
    subs = [p for p in subs if os.path.isfile(p)]
    return subs[0] if len(subs) == 1 else ""


def cmd_names_install(args):
    tp = _name_manifest(args)
    if not tp:
        sys.exit("还没有名称清单，先运行： python 一键汉化.py 名称")
    payload = json.load(open(tp, encoding="utf-8"))
    core = load_core()
    bi_mode = core.bilingual_mode(getattr(args, "bilingual", None))
    meta_root = str((payload.get("meta") or {}).get("mods_root", "") or "")
    mods_root = ask_mods(getattr(args, "mods", None) or meta_root)
    logs, done, bad = [], 0, 0
    for e in payload.get("entries", []):
        zh = str(e.get("zh", "")).strip()
        mp = resolve_logged(str(e.get("manifest", "")), mods_root)
        if not zh or zh == e.get("en", "").strip():
            continue
        if not os.path.isfile(mp):
            out(f"  [跳过] manifest 不存在：{mp}")
            bad += 1
            continue
        # manifest 的 Name 不是 i18n，改不了语言文件，所以默认保留原名写成
        # 「中文名（English）」；只有显式 --mono 才写纯中文。
        explicit = str(getattr(args, "bilingual", None) or "").strip().lower()
        if explicit not in ("mono", "off", "zh", "cn"):
            zh = core.bilingual(zh, e.get("en"), "paren")
        if "\n" in zh or len(zh) > 64:
            out(f"  [跳过] {e.get('en')}：名字太长或含换行")
            bad += 1
            continue
        bak = mp + ".bak"
        if not os.path.isfile(bak):
            shutil.copy2(mp, bak)
        old = rewrite_manifest_name(mp, zh)
        if old is None:
            out(f"  [失败] {os.path.basename(os.path.dirname(mp))}：manifest 里没有 Name 字段")
            bad += 1
            continue
        out(f"  ✓ {old}  →  {zh}")
        logs.append([time.strftime("%Y-%m-%d %H:%M:%S"), zh, "改名", rel_to(mp, mods_root),
                     os.path.basename(bak) if os.path.isfile(bak) else ""])
        done += 1

    if logs:
        new = not os.path.isfile(LOG_CSV)
        with open(LOG_CSV, "a", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["时间", "Mod", "动作", "文件", "备份"])
            w.writerows(logs)
    out("")
    out("=" * 62)
    out(f"改名完成：{done} 个，跳过 {bad} 个。重开游戏，配置菜单里就是中文名了。")
    if not done and not bad and payload.get("entries"):
        out("注意：名称清单里的 zh 还是空的，先让 AI 填好再跑一次 名称安装。")
    if done:
        out("想还原： python 一键汉化.py 撤销")
    out("=" * 62)
    return 0 if bad == 0 else 2


# ---------------------------------------------------------------- 自检（标准库优先）
def cmd_selfcheck(args):
    core = load_core()
    out("=" * 62)
    out(f"Python {sys.version.split()[0]}　·　{sys.executable}")
    ok = True

    std = getattr(sys, "stdlib_module_names", None)
    mods_found, third = [], []
    for fp in (os.path.abspath(__file__), CORE_PATH):
        if not os.path.isfile(fp):
            continue
        with open(fp, encoding="utf-8") as f:
            for line in f:
                m = re.match(r"\s*(?:import|from)\s+([A-Za-z_][\w.]*)", line)
                if not m:
                    continue
                top = m.group(1).split(".")[0]
                if top in ("argparse", "csv", "importlib", "json", "os", "re", "shutil", "sys", "time"):
                    mods_found.append(top)
                elif std is None or top not in std:
                    third.append(f"{top}（{os.path.basename(fp)}）")
    used = sorted(set(mods_found))
    out(f"依赖：{'、'.join(used)}")
    if third:
        ok = False
        out("  ✗ 发现非标准库依赖：" + "、".join(sorted(set(third))))
    else:
        out("  ✓ 全部是 Python 标准库，无需 pip install，离线可跑")

    gcount = 0
    if os.path.isfile(GLOSSARY):
        with open(GLOSSARY, encoding="utf-8-sig", newline="") as f:
            gcount = max(0, sum(1 for _ in csv.reader(f)) - 1)
        out(f"  ✓ 官方术语表 {gcount:,} 条：{GLOSSARY}")
    else:
        out(f"  · 没提供官方术语表 术语表.csv（可选，不影响运行；有的话术语会跟游戏官方一致）")

    par = load_parallel()
    if par:
        out(f"  ✓ 第 1 步底本·官方中文对照 {len(par):,} 条（整句可直接照抄）")
    else:
        out(f"  · 没找到官方对照库 官方对照.csv（第 1 步会跳过，直接进 AI 翻译）")

    mem = load_memory()
    out(f"  ✓ 译文记忆库 {len(mem):,} 条（{MEMORY_CSV}）" if mem else "  · 译文记忆库还是空的，装过一次就会长起来")

    mp = ask_mods(getattr(args, "mods", ""))
    mods = core.find_mods(mp)
    out(f"  ✓ Mods 识别 {len(mods)} 个：{mp}")
    out("=" * 62)
    return 0 if ok else 1


# ---------------------------------------------------------------- 入口
def _welcome():
    """双击 exe 不给参数时的自述页，别让它默默去扫一遍。"""
    out("=" * 62)
    out("星露谷 Mod 汉化工具" + ("（免安装版）" if getattr(sys, "frozen", False) else ""))
    out("=" * 62)
    out(f'  {PROG} 自检                    看看环境和 Mods 认不认得')
    out(f'  {PROG} 准备 "<Mods 路径>"       扫一遍，列出要翻的')
    out(f'  {PROG} 安装 "<Mods 路径>"       把填好的中文写回游戏')
    out(f'  {PROG} 体检 "<Mods 路径>"       再查一遍有没有漏的')
    out("")
    out("  最省事：把 Mods 文件夹直接拖到这个 exe 上，等于自动跑一遍「准备」")
    out('  只想翻新装的那几个：后面加 --only "名字片段"')
    out("  完整说明：https://github.com/Ashin-Wong/stardew-mod-localizer")
    if getattr(sys, "frozen", False):
        try:
            input("\n按回车键关闭窗口…")
        except Exception:
            pass


def main():
    if len(sys.argv) == 1:
        _welcome()
        return 0
    # 把一个文件夹拖到 exe 图标上 = 给路径 → 直接当成「准备」
    if len(sys.argv) >= 2 and not sys.argv[1].startswith("-") and os.path.isdir(sys.argv[1]):
        sys.argv = [sys.argv[0], "准备", sys.argv[1]] + sys.argv[2:]
    ap = argparse.ArgumentParser(description="星露谷 Mod 汉化一键版")
    ap.add_argument("step", nargs="?", default="准备",
                    choices=["准备", "安装", "撤销", "体检", "自检", "分段", "合并", "润色", "名称", "名称安装",
                             "纯中文", "双语",
                             "prepare", "install", "undo", "check", "selfcheck", "split", "merge",
                             "polish", "names", "names-install", "clean", "bilingual"])
    ap.add_argument("mods", nargs="?", default="", help="Mods 文件夹路径（可省略，会自动猜 Steam 路径）")
    ap.add_argument("--glossary", default=GLOSSARY, help="官方术语表 csv")
    ap.add_argument("--package", action="store_true", help="安装时只出翻译包，不写原 mod")
    ap.add_argument("--dry-run", action="store_true", help="只校验不写盘")
    ap.add_argument("--batch", type=int, default=BATCH_SIZE, help=f"分段时每批条数（默认 {BATCH_SIZE}）")
    ap.add_argument("--force", action="store_true", help="名称：连已经是中文的也列出来重取")
    ap.add_argument("--only", default="", help="只处理 mod 名或文件夹名含该片段的 mod（逗号分隔多个），准备/安装/名称 都认")
    ap.add_argument("--keep-en", action="store_true", help="（已是默认）mod 名写成「中文名（English）」")
    ap.add_argument("--bilingual", default=None,
                    choices=["auto", "all", "slash", "paren", "newline", "mono"],
                    help="i18n 文本要不要带英文：默认 mono（纯中文）；auto/all/slash/paren/newline 才带英文")
    ap.add_argument("--mono", action="store_true", help="mod 名只写中文、不带英文（默认是「中文名（English）」）")
    args = ap.parse_args()
    if args.mono and not args.bilingual:
        args.bilingual = "mono"

    step = {"prepare": "准备", "install": "安装", "undo": "撤销", "check": "体检",
            "selfcheck": "自检", "split": "分段", "merge": "合并", "polish": "润色",
            "names": "名称", "names-install": "名称安装",
            "clean": "纯中文", "bilingual": "双语"}.get(args.step, args.step)
    if step == "纯中文" and not args.bilingual:
        args.bilingual = "mono"
    if step == "双语" and not args.bilingual:
        args.bilingual = "slash"  # 「中文 / English」并排，和命令名对得上
    return {"准备": cmd_prepare, "安装": cmd_install, "撤销": cmd_undo, "体检": cmd_check,
            "自检": cmd_selfcheck, "分段": cmd_split, "合并": cmd_merge,
            "润色": cmd_polish, "名称": cmd_names, "名称安装": cmd_names_install,
            "纯中文": cmd_bilingual, "双语": cmd_bilingual}[step](args)


if __name__ == "__main__":
    sys.exit(main())
