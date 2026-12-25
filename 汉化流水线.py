# -*- coding: utf-8 -*-
"""
星露谷 Mod 汉化流水线（单文件，纯标准库，不改游戏本体）

四个命令：
    scan     扫描 Mods 目录，出一张「谁缺汉化、缺多少」的现状表
    extract  把每个 mod 待翻的键导出成清单（附官方术语建议）
    apply    把填好的译文写回 i18n/zh.json（四道校验 + 自动备份）
    verify   对已装 mod 的 zh.json 做出厂体检

用法示例（PowerShell）：
    python 汉化流水线.py scan
    python 汉化流水线.py extract
    python 汉化流水线.py apply
    python 汉化流水线.py verify
    python 汉化流水线.py scan --mods "D:\\其他\\Mods"

作者备注：
  * 只处理 SMAPI 的 i18n 机制（default.json / zh.json），这是绝大多数 mod 的正规做法。
  * Content Patcher 内容包若已用 {{i18n:...}} 占位，同样走这套；若文本直接写死在
    content.json 里，本工具只做统计报告，不会去改人家的 content.json（升级会覆盖，
    正确做法是另做一个覆盖包）。
"""

import argparse
import csv
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _find_mods_dir():
    """按环境变量 → 常见 Steam 盘符 → 脚本同目录 依次探测 Mods 文件夹，找不到返回空串。"""
    for env in ("STARDEW_MODS", "SDV_MODS_DIR", "STARDEW_DIR"):
        v = os.environ.get(env)
        if not v:
            continue
        for cand in (v, os.path.join(v, "Mods")):
            if os.path.isdir(cand):
                return cand
    for drive in ("C", "D", "E", "F", "G"):
        for sub in (
            r"\Program Files (x86)\Steam\steamapps\common\Stardew Valley\Mods",
            r"\Steam\steamapps\common\Stardew Valley\Mods",
            r"\SteamLibrary\steamapps\common\Stardew Valley\Mods",
            r"\Program Files\Steam\steamapps\common\Stardew Valley\Mods",
        ):
            cand = drive + ":" + sub
            if os.path.isdir(cand):
                return cand
    local = os.path.join(HERE, "Mods")
    if os.path.isdir(local):
        return local
    return ""


DEFAULT_MODS = _find_mods_dir()
DEFAULT_GLOSSARY = os.path.join(HERE, "术语表.csv")
DEFAULT_REPORT = os.path.join(HERE, "报告")
DEFAULT_TRANS = os.path.join(HERE, "待译")
LOCALE = "zh"

CJK = re.compile(r"[\u4e00-\u9fff]")
TOKEN = re.compile(r"\{\{[^{}]+\}\}|\{\d+\}|%[A-Za-z]+|\$\{[^}]*\}\$|\$[A-Za-z0-9]+|\[[^\]]*\]")
IDENT = re.compile(r"^[A-Za-z0-9_./\\|:#-]+$")


# ---------------------------------------------------------------- JSON 读取
def strip_json_extras(text):
    """去掉 // 与 /* */ 注释、结尾多余逗号（SMAPI 的 i18n 允许注释）"""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    lines = []
    for line in text.split("\n"):
        idx = 0
        while True:
            pos = line.find("//", idx)
            if pos == -1:
                break
            if line[:pos].count('"') % 2 == 0:
                line = line[:pos]
                break
            idx = pos + 2
        lines.append(line)
    text = "\n".join(lines)
    text = re.sub(r",(\s*)}", r"\1}", text)      # 去掉 } 前的结尾逗号
    text = re.sub(r",(\s*)]", r"\1]", text)      # 去掉 ] 前的结尾逗号
    return text


def quote_bare_keys(text):
    """给不带引号的键名补上引号（不少 mod 的 i18n 写成 `Key: "..."`）"""
    out = []
    i, n = 0, len(text)
    in_str = False
    while i < n:
        ch = text[i]
        if in_str:
            if ch == "\\":
                out.append(text[i:i + 2])
                i += 2
                continue
            if ch == '"':
                in_str = False
            out.append(ch)
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch in "{,":
            out.append(ch)
            i += 1
            while i < n and text[i] in " \t\r\n":
                out.append(text[i])
                i += 1
            m = re.match(r"[A-Za-z_][A-Za-z0-9_.\-]*", text[i:])
            if m:
                key = m.group(0)
                after = i + len(key)
                j = after
                while j < n and text[j] in " \t":
                    j += 1
                if j < n and text[j] == ":":
                    out.append('"' + key + '"')
                    i = after
                    continue
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def load_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.loads(quote_bare_keys(strip_json_extras(f.read())))


def dump_json(path, data):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
        f.write("\n")


# ---------------------------------------------------------------- 找 mod
def find_mods(root):
    """遍历 Mods 目录，返回 [(目录绝对路径, manifest 字典)]，最多下潜 4 层"""
    found = []
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        return found
    base_depth = root.rstrip("\\/").count(os.sep)
    for cur, dirs, files in os.walk(root):
        if cur.rstrip("\\/").count(os.sep) - base_depth > 4:
            dirs[:] = []
            continue
        if "manifest.json" in files:
            try:
                man = load_json(os.path.join(cur, "manifest.json"))
            except Exception as exc:  # noqa: BLE001
                man = {"Name": os.path.basename(cur), "_error": str(exc)}
            found.append((cur, man))
    return found


def rel(root, path):
    return os.path.relpath(path, os.path.abspath(root))


# ---------------------------------------------------------------- 现状统计
def needs_translation(text):
    """这条文案到底需不需要翻？纯占位符（如 {{percent}}%）不算"""
    rest = TOKEN.sub("", str(text))
    return len(re.sub(r"[^A-Za-z]", "", rest)) >= 2


def is_untranslated(zh_value, en_value):
    """译文跟英文原文一模一样、或整个没中文，算没翻"""
    zv, ev = str(zh_value).strip(), str(en_value).strip()
    if not needs_translation(ev):
        return False
    if zv == ev:
        return True
    return not CJK.search(zv) and re.search(r"[A-Za-z]", zv)


def i18n_state(mod_dir):
    """返回 dict：有无 default、语种、待译键、英文残留键"""
    d = os.path.join(mod_dir, "i18n")
    state = {"has_i18n": os.path.isdir(d), "default_keys": 0, "locales": 0,
             "has_zh": False, "zh_keys": 0, "todo": [], "leftover": []}
    if not state["has_i18n"]:
        return state
    files = [f for f in os.listdir(d) if f.lower().endswith(".json")]
    state["locales"] = len(files)
    default_path = os.path.join(d, "default.json")
    if not os.path.isfile(default_path):
        return state
    try:
        default = load_json(default_path)
    except Exception:  # noqa: BLE001
        return state
    state["default_keys"] = len(default)

    zh_path = os.path.join(d, LOCALE + ".json")
    zh = {}
    if os.path.isfile(zh_path):
        state["has_zh"] = True
        try:
            zh = load_json(zh_path)
        except Exception:  # noqa: BLE001
            zh = {}
    state["zh_keys"] = len(zh)

    for k, v in default.items():
        if k not in zh:
            if needs_translation(v):
                state["todo"].append(k)
            continue
        if is_untranslated(zh[k], v):
            state["leftover"].append(k)
    return state


def cp_state(mod_dir):
    """Content Patcher 内容包：统计 {{i18n:}} 用量与 content.json 里写死的文本"""
    content = os.path.join(mod_dir, "content.json")
    state = {"is_cp": os.path.isfile(content), "i18n_tokens": 0, "inline": []}
    if not state["is_cp"]:
        return state
    try:
        raw = open(content, encoding="utf-8-sig").read()
    except Exception:  # noqa: BLE001
        return state
    state["i18n_tokens"] = raw.count("{{i18n:")

    def walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, f"{path}/{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")
        elif isinstance(node, str):
            s = node.strip()
            if len(s) < 4 or not re.search(r"[A-Za-z]", s):
                return
            if s.startswith("{{") or IDENT.match(s) or s.startswith("data/"):
                return
            if not (" " in s or len(s) >= 8):
                return
            state["inline"].append((path, s))
    try:
        walk(json.loads(strip_json_extras(raw)), "")
    except Exception:  # noqa: BLE001
        pass
    return state


def classify(mod_dir, man):
    i18n = i18n_state(mod_dir)
    cp = cp_state(mod_dir)
    if i18n["default_keys"]:
        kind = "SMAPI-i18n"
    elif cp["is_cp"]:
        kind = "内容包CP"
    else:
        kind = "无文案/写死在代码"
    need = i18n["todo"] + i18n["leftover"]
    if i18n["default_keys"]:
        action = "可自动汉化（i18n）" if need else "已完整"
    elif cp["is_cp"] and cp["i18n_tokens"]:
        action = "可自动汉化（i18n，含 CP 占位）"
    elif cp["is_cp"] and cp["inline"]:
        action = f"文本写死 {len(cp['inline'])} 条，需做覆盖包"
    else:
        action = "无 i18n 文案，跳过"
    return {
        "name": man.get("Name") or os.path.basename(mod_dir),
        "uid": man.get("UniqueID", ""),
        "version": man.get("Version", ""),
        "kind": kind,
        "i18n": i18n,
        "cp": cp,
        "need": len(need),
        "action": action,
    }


# ---------------------------------------------------------------- 术语建议
def load_glossary(path):
    table = {}
    if not os.path.isfile(path):
        return table
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            en = (row.get("英文") or "").strip()
            zh = (row.get("官方中文") or "").strip()
            if en and zh:
                table.setdefault(en.lower(), zh)
    return table


def suggest(gloss, text):
    """整句能对上官方原句就直接给（覆盖地图/菜单这类短标签）"""
    key = text.strip().strip(".!?:;,").lower()
    return gloss.get(key, "")


def hit_terms(gloss, text):
    """在一句话里挑出官方术语，返回 [["Fishing","钓鱼"], ...]，长的优先"""
    words = re.findall(r"[A-Za-z][A-Za-z'\-]*", text)
    hits, used = [], set()
    for n in (3, 2, 1):
        for i in range(len(words) - n + 1):
            if any(j in used for j in range(i, i + n)):
                continue
            phrase = " ".join(words[i:i + n]).lower()
            if phrase in gloss and phrase not in STOPWORDS:
                hits.append([words_src(words, i, n), gloss[phrase]])
                used.update(range(i, i + n))
    return hits


STOPWORDS = {
    "you", "and", "the", "for", "are", "was", "with", "that", "this", "your", "have",
    "from", "but", "not", "all", "can", "has", "her", "his", "him", "she", "they",
    "them", "their", "our", "out", "get", "got", "one", "two", "any", "how", "who",
    "why", "what", "when", "where", "will", "would", "could", "should", "been", "being",
    "just", "only", "very", "more", "most", "some", "such", "than", "then", "there",
    "here", "its", "it's", "don't", "did", "does", "doing", "done", "had", "into",
    "over", "under", "about", "after", "before", "again", "also", "because", "while",
}


def words_src(words, i, n):
    return " ".join(words[i:i + n])


# ---------------------------------------------------------------- 命令
def cmd_scan(args):
    mods = find_mods(args.mods)
    if not mods:
        print(f"没在 {args.mods} 找到任何 mod（要含 manifest.json）")
        return 1
    rows = []
    print(f"扫描：{args.mods}")
    print(f"{'Mod':34s} {'类型':16s} {'键':>4s} {'已译':>4s} {'待译':>4s}  下一步")
    print("-" * 108)
    for path, man in mods:
        info = classify(path, man)
        i = info["i18n"]
        rows.append([
            info["name"], rel(args.mods, path), info["uid"], info["version"], info["kind"],
            i["default_keys"], i["zh_keys"], info["need"],
            info["cp"]["i18n_tokens"], len(info["cp"]["inline"]), info["action"],
        ])
        print(f"{info['name'][:33]:34s} {info['kind'][:15]:16s} {i['default_keys']:>4d} "
              f"{i['zh_keys']:>4d} {info['need']:>4d}  {info['action']}")

    os.makedirs(DEFAULT_REPORT, exist_ok=True)
    out = os.path.join(DEFAULT_REPORT, "汉化现状.csv")
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Mod", "目录", "UniqueID", "版本", "类型", "总键数", "已有中文键",
                    "待译键", "CP占位用量", "CP写死条数", "建议动作"])
        w.writerows(rows)
    print(f"\n报告已写出：{out}")
    return 0


def safe_name(name):
    return re.sub(r"[^\w\u4e00-\u9fff.-]+", "_", name).strip("_") or "mod"


def cmd_extract(args):
    gloss = load_glossary(args.glossary)
    mods = find_mods(args.mods)
    os.makedirs(args.out, exist_ok=True)
    total = 0
    for path, man in mods:
        info = classify(path, man)
        i, cp = info["i18n"], info["cp"]
        base = safe_name(info["name"])

        if i["default_keys"] and info["need"]:
            default = load_json(os.path.join(path, "i18n", "default.json"))
            zh = {}
            zp = os.path.join(path, "i18n", LOCALE + ".json")
            if os.path.isfile(zp):
                try:
                    zh = load_json(zp)
                except Exception:  # noqa: BLE001
                    zh = {}
            entries = []
            for k in i["todo"] + i["leftover"]:
                en = str(default.get(k, ""))
                entries.append({
                    "key": k,
                    "en": en,
                    "suggest": suggest(gloss, en),
                    "terms": hit_terms(gloss, en),
                    "zh": "",
                    "note": "缺键" if k in i["todo"] else "英文残留",
                })
            payload = {
                "meta": {"mod": info["name"], "uid": info["uid"], "dir": path,
                         "total_keys": i["default_keys"], "already_zh": len(zh),
                         "extracted": len(entries)},
                "entries": entries,
            }
            fp = os.path.join(args.out, base + "__todo.json")
            dump_json(fp, payload)
            print(f"[i18n] {info['name']}：待译 {len(entries)} 条 -> {os.path.basename(fp)}")
            total += len(entries)

        if cp["is_cp"] and cp["inline"]:
            payload = {
                "meta": {"mod": info["name"], "uid": info["uid"], "dir": path,
                         "warning": "这些文本写死在 content.json 里，本工具不自动改写；"
                                    "正确做法是另做一个 Content Patcher 覆盖包"},
                "entries": [{"path": p, "en": s, "suggest": suggest(gloss, s),
                             "terms": hit_terms(gloss, s), "zh": ""}
                            for p, s in cp["inline"]],
            }
            fp = os.path.join(args.out, base + "__cp-inline.json")
            dump_json(fp, payload)
            print(f"[CP ] {info['name']}：写死文本 {len(cp['inline'])} 条 -> {os.path.basename(fp)}")

    print(f"\n共导出待译条目 {total} 条，目录：{args.out}")
    print("下一步：把每个 __todo.json 里 entries[].zh 填好（或另写 <名字>__zh.json = {键: 中文}），再跑 apply")
    return 0


def tokens_of(text):
    return sorted(TOKEN.findall(text))


def validate_pair(key, en, zh):
    errors, warns = [], []
    if not str(zh).strip():
        errors.append("译文为空")
        return errors, warns
    a, b = tokens_of(en), tokens_of(zh)
    if a != b:
        errors.append(f"占位符不一致：原文 {a} / 译文 {b}")
    if not CJK.search(str(zh)) and re.search(r"[A-Za-z]", str(zh)):
        warns.append("译文里没有中文，疑似没翻")
    if str(en).count("#") != str(zh).count("#"):
        warns.append(f"# 分隔符数量不同（{str(en).count('#')} → {str(zh).count('#')}）")
    return errors, warns


# ---------------------------------------------------------------- 双语：保留英文原文
# 目标：不覆盖英文。写入 zh.json 时把中文译文和英文原文并排放在一起，
# 短句用「中文 / English」，长句另起一行，避免 GMCM 里一行太长被截断。

BILINGUAL_SEP = " / "

# 这些是最基础的界面词：翻错的可能性为零，带上英文只会把按钮挤爆。
# 命中规则=归一化后整条在词表里，或去掉 and/or/the/to/a 后每个词都在词表里。
BASIC_WORDS = {
    "ok", "okay", "yes", "no", "on", "off", "save", "cancel", "close", "back", "next",
    "prev", "previous", "done", "apply", "reset", "default", "defaults", "confirm", "exit",
    "quit", "start", "stop", "pause", "resume", "continue", "skip", "retry", "refresh",
    "edit", "add", "remove", "delete", "clear", "copy", "paste", "rename", "search",
    "select", "selected", "open", "load", "new", "help", "about", "version", "language",
    "sound", "music", "volume", "fullscreen", "windowed", "scale", "zoom", "size",
    "settings", "setting", "options", "option", "config", "configuration", "menu", "button",
    "keybind", "keybinds", "key", "keys", "enable", "enabled", "disable", "disabled",
    "true", "false", "all", "none", "always", "never", "auto", "automatic", "manual",
    "left", "right", "up", "down", "top", "bottom", "yesno", "warning", "error", "info",
    "note", "title", "name", "description", "enabled", "disabled", "unknown", "loading",
    "ready", "wait", "waiting", "slow", "fast", "normal", "high", "low", "medium",
    "control", "controls", "extra", "label", "header", "section", "category", "general",
    "advanced", "display", "visual", "gameplay", "misc", "other", "others", "hud",
    "minimap", "tooltip", "tooltips", "marker", "markers", "position", "lock", "unlock",
    "toggle", "cycle", "list", "item", "items", "value", "values", "amount", "number",
    "percent", "percentage", "mode", "type", "format", "unit", "units", "style", "theme",
    "color", "colour", "opacity", "speed", "distance", "width", "height", "offset",
    "horizontal", "vertical", "center", "centre", "align", "margin", "padding",
    "show", "hide", "hidden", "view", "use", "allow", "block", "include", "exclude",
    "filter", "filters", "sort", "order", "group", "import", "export", "print", "share",
    "send", "update", "updates", "install", "uninstall", "total", "count", "time",
}
BASIC_FILLER = {"and", "or", "the", "to", "a", "an", "of", "with", "for", "mod", "mods"}


def is_basic_ui(en):
    """这条英文是不是「基础到不可能翻错」的界面词/按钮词。"""
    text = re.sub(r"[^a-z0-9 ]", " ", str(en or "").lower())
    text = re.sub(r"\s+", " ", text).strip()
    if not text or len(text) > 24:
        return False
    if text in BASIC_WORDS:
        return True
    words = [w for w in text.split() if w not in BASIC_FILLER]
    return bool(words) and len(words) <= 3 and all(w in BASIC_WORDS for w in words)


def bilingual_mode(cli_mode=None):
    """优先级：命令行 > 环境变量 SDV_HANHUA_BILINGUAL > mono。
    默认 mono：i18n 里能直接改的地方只写中文，界面上不再出现「中文 / English」。
    只有 manifest 名称、dll 这类「不是 i18n」的地方才保留双语（由各自命令强制指定）。"""
    if cli_mode:
        return str(cli_mode).strip().lower()
    return (os.environ.get("SDV_HANHUA_BILINGUAL") or "mono").strip().lower()


def bilingual(zh, en, mode="auto"):
    """返回「中文 + 英文原文」的合体串。
    基础界面词只留中文；已合过的先剥再重算，所以重复跑安全、也能反向降级。"""
    zh = str(zh if zh is not None else "").strip()
    en = str(en if en is not None else "").strip()
    mode = (mode or "auto").lower()
    pure = strip_bilingual(zh, en)
    if not en or pure == en:
        return pure or en
    if mode in ("mono", "off", "zh", "cn"):
        return pure
    if not pure:
        return en
    # 基础 UI 词：取消就是取消，不必写「取消 / Cancel」，否则按钮会被挤爆
    if mode != "all" and is_basic_ui(en):
        return pure
    if mode == "slash":
        return pure + BILINGUAL_SEP + en
    if mode == "paren":
        return f"{pure}（{en}）"
    if mode == "newline":
        return f"{pure}\n{en}"
    # auto：短句一行「中文 / English」，稍长或成句的换成两行
    if "\n" in pure or "\n" in en or len(en) > 30 or len(pure) + len(en) > 56:
        return f"{pure}\n{en}"
    return pure + BILINGUAL_SEP + en


def strip_bilingual(text, en):
    """把双语串里的英文原文剥掉，只留中文（体检用）。"""
    text = str(text if text is not None else "")
    en = str(en if en is not None else "").strip()
    if not en:
        return text
    for tail in ("\n" + en, BILINGUAL_SEP + en, f"（{en}）"):
        if text.endswith(tail):
            return text[: -len(tail)].rstrip()
    return text


def cmd_apply(args):
    mods = find_mods(args.mods)
    by_base = {}
    for path, man in mods:
        by_base[safe_name(man.get("Name") or os.path.basename(path))] = (path, man)

    files = [f for f in os.listdir(args.trans) if f.endswith("__zh.json")] if os.path.isdir(args.trans) else []
    # 也支持直接在 __todo.json 里填好 zh 的情况
    todos = [f for f in os.listdir(args.trans) if f.endswith("__todo.json")] if os.path.isdir(args.trans) else []
    if not files and not todos:
        print(f"{args.trans} 里没有可用的译文文件")
        return 1

    ok_mods = 0
    bad_mods = 0
    for path, man in mods:
        base = safe_name(man.get("Name") or os.path.basename(path))
        zp = os.path.join(path, "i18n", LOCALE + ".json")
        dp = os.path.join(path, "i18n", "default.json")
        if not os.path.isfile(dp):
            continue

        merged = {}
        if os.path.isfile(zp):
            try:
                merged = load_json(zp)
            except Exception:  # noqa: BLE001
                merged = {}

        got = {}
        only_file = os.path.join(args.trans, base + "__zh.json")
        todo_file = os.path.join(args.trans, base + "__todo.json")
        if os.path.isfile(only_file):
            got.update(load_json(only_file))
        if os.path.isfile(todo_file):
            payload = load_json(todo_file)
            for item in payload.get("entries", []):
                if str(item.get("zh", "")).strip():
                    got[item["key"]] = item["zh"]
        if not got:
            continue

        default = load_json(dp)
        errors, warns = [], []
        for k, zh in got.items():
            if k not in default:
                warns.append(f"{k}：default.json 里没有这个键（跳过）")
                continue
            e, w = validate_pair(k, str(default[k]), zh)
            errors += [f"{k}：{x}" for x in e]
            warns += [f"{k}：{x}" for x in w]

        print(f"\n=== {man.get('Name', base)} ===")
        print(f"  待写入 {len(got)} 条，校验错误 {len(errors)} 个，提醒 {len(warns)} 个")
        for x in errors:
            print("  [错误]", x)
        for x in warns:
            print("  [提醒]", x)
        if errors:
            bad_mods += 1
            print("  未写入（先修好错误）")
            continue

        bi_mode = bilingual_mode(getattr(args, "bilingual", None))
        for k, zh in got.items():
            if k in default:
                merged[k] = zh
        # 全文都保留英文原文：作者原有译文也补上英文，已是双语的不会重复叠加
        ordered = {k: bilingual(merged.get(k, default[k]), default[k], bi_mode) for k in default}

        if args.dry_run:
            print("  --dry-run：只校验，不落盘")
            ok_mods += 1
            continue

        if os.path.isfile(zp) and not os.path.isfile(zp + ".bak"):
            shutil.copy2(zp, zp + ".bak")
            print("  原文件已备份 ->", os.path.basename(zp) + ".bak")
        dump_json(zp, ordered)
        back = load_json(zp)
        assert back == ordered
        print(f"  已写入 {os.path.basename(zp)}（{len(ordered)} 键，读回一致）")
        ok_mods += 1

    print(f"\n完成：成功 {ok_mods} 个，因错误跳过 {bad_mods} 个")
    return 0 if bad_mods == 0 else 2


def cmd_verify(args):
    mods = find_mods(args.mods)
    fail = 0
    checked = 0
    for path, man in mods:
        d = os.path.join(path, "i18n")
        if not os.path.isdir(d):
            continue
        dp, zp = os.path.join(d, "default.json"), os.path.join(d, LOCALE + ".json")
        if not os.path.isfile(zp):
            continue
        checked += 1
        name = man.get("Name", os.path.basename(path))
        problems = []
        try:
            default, zh = load_json(dp), load_json(zp)
        except Exception as exc:  # noqa: BLE001
            print(f"[失败] {name}：JSON 解析不了（{exc}）")
            fail += 1
            continue
        errors, warns = [], []
        raw = open(zp, "rb").read()
        if raw[:3] == b"\xef\xbb\xbf":
            warns.append("文件带 BOM（多数情况能读，保险起见建议存成无 BOM）")
        if b"\r\n" in raw:
            warns.append(f"CRLF 换行 {raw.count(bytes([13, 10]))} 处，建议 LF")
        missing = [k for k in default if k not in zh and needs_translation(default[k])]
        extra = [k for k in zh if k not in default]
        if missing:
            errors.append(f"缺 {len(missing)} 个键（游戏里会显示英文）")
        if extra:
            warns.append(f"多 {len(extra)} 个键（用不上）")
        for k in default:
            if k in zh:
                # 双语的先剥掉英文原文，再按占位符逐条比对
                pure = strip_bilingual(zh[k], default[k])
                e, _w = validate_pair(k, str(default[k]), pure)
                if e:
                    errors.append(f"{k}：" + "；".join(e))
        untranslated = [k for k in default
                        if k in zh and is_untranslated(strip_bilingual(zh[k], default[k]), default[k])]
        if untranslated:
            warns.append(f"{len(untranslated)} 个键跟英文一样，没翻：" + "、".join(untranslated[:3]))
        if errors:
            fail += 1
            print(f"[问题] {name}")
            for x in errors[:6]:
                print("   [错误]", x)
            for x in warns[:6]:
                print("   [提醒]", x)
        elif warns:
            print(f"[可用] {name}（{len(zh)} 键），{len(warns)} 条提醒")
            for x in warns[:6]:
                print("   [提醒]", x)
        else:
            print(f"[通过] {name}（{len(zh)} 键）")
    print(f"\n体检 {checked} 个 mod：有错误 {fail} 个，通过/可用 {checked - fail} 个")
    return 0 if fail == 0 else 2


# ---------------------------------------------------------------- 入口
def main():
    ap = argparse.ArgumentParser(description="星露谷 Mod 汉化流水线")
    ap.add_argument("command", choices=["scan", "extract", "apply", "verify"])
    ap.add_argument("--mods", default=DEFAULT_MODS, help="Mods 目录")
    ap.add_argument("--out", default=DEFAULT_TRANS, help="extract 输出目录")
    ap.add_argument("--trans", default=DEFAULT_TRANS, help="apply 读取译文的目录")
    ap.add_argument("--glossary", default=DEFAULT_GLOSSARY, help="官方术语表 csv")
    ap.add_argument("--dry-run", action="store_true", help="apply 只校验不写盘")
    ap.add_argument("--bilingual", default=None, choices=["auto", "all", "slash", "paren", "newline", "mono"],
                    help="写入时中文旁边保留英文原文的方式（默认 auto：基础词只留中文；all 全带）")
    args = ap.parse_args()
    return {"scan": cmd_scan, "extract": cmd_extract,
            "apply": cmd_apply, "verify": cmd_verify}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
