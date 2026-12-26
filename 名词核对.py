#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""名词核对：检查 mod 的中文文件里还有哪些没翻、哪些名词没用官方译名。

用法：
    python 名词核对.py "<Mods 路径>" [--glossary 术语表.csv] [--csv 报告.csv]

看什么：
    缺键            原文有、中文没有的键（游戏里会退回英文）
    整条未翻        中文的值里一个汉字都没有
    夹着英文        中文句子里夹的拉丁词（区分「命中官方术语」和「无对照」）
    译名不一致      原文出现官方术语，中文没用官方译名（只是提醒，不一定错）

只用 Python 标准库。术语表可选：没有就跳过与官方译名的比对。
"""
import argparse
import csv
import json
import os
import re
import sys


def _init_console():
    """Windows 控制台默认 GBK 代码页，输出中文/符号会乱码或抛 UnicodeEncodeError。
    打包成 exe、或输出被 AI/脚本接管（管道重定向）时尤其明显：先把输出切到 UTF-8。"""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
            ctypes.windll.kernel32.SetConsoleCP(65001)
        except Exception:
            pass
    for _name in ("stdout", "stderr"):
        _s = getattr(sys, _name, None)
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


_init_console()

CJK = re.compile(r"[\u4e00-\u9fff]")
PH = re.compile(r"\{\{?[^}]*\}?\}|%[a-zA-Z]|\$[a-z]|#\$[eb]#|@")
TOKEN = re.compile(r"[A-Za-z][A-Za-z'’ .]{1,40}")

# 键盘/鼠标键名：GMCM 直接显示原样，不用翻
KEYLIKE = re.compile(
    r"^(left|right)?(ctrl|control|alt|shift|tab|space|enter|escape|backspace|delete|"
    r"home|end|pageup|pagedown|insert|up|down|left|right|"
    r"num\w+|oem\w+|d\d|f\d{1,2}|mouse\w*|subtract|add|decimal|divide|multiply|capslock)$",
    re.I,
)

# 不提示的词：技术名 / 品牌 / 常见缩写
WHITE = {
    "joja", "jojamart", "junimo", "junimos", "qi", "smapi", "harmony", "mod", "mods",
    "nexus", "id", "ids", "json", "dll", "pc", "tv", "api", "ui", "npc", "n p c",
    "magic mod", "16", "console", "player", "playerid",
}


def strip_comments(s):
    out, i, n, instr = [], 0, len(s), False
    while i < n:
        c = s[i]
        if instr:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(s[i + 1]); i += 2; continue
            if c == '"':
                instr = False
            i += 1; continue
        if c == '"':
            instr = True; out.append(c); i += 1; continue
        if c == "/" and i + 1 < n and s[i + 1] == "/":
            while i < n and s[i] not in "\r\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and s[i + 1] == "*":
            j = s.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        out.append(c); i += 1
    return "".join(out)


def quote_bare_keys(s):
    """JSON5 的裸键补引号：只给 '{' ',' 之后、后面跟 ':' 的标识符加引号。"""
    out, i, n, instr = [], 0, len(s), False
    while i < n:
        c = s[i]
        if instr:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(s[i + 1]); i += 2; continue
            if c == '"':
                instr = False
            i += 1; continue
        if c == '"':
            instr = True; out.append(c); i += 1; continue
        if c in "{},":
            out.append(c); i += 1
            j = i
            while j < n and s[j] in " \t\r\n":
                j += 1
            k = j
            while k < n and (s[k].isalnum() or s[k] in "_-."):
                k += 1
            if k > j:
                m = k
                while m < n and s[m] in " \t\r\n":
                    m += 1
                if m < n and s[m] == ":" and s[j] not in "\"'":
                    out.append(s[i:j] + '"' + s[j:k] + '"')
                    i = k
                    continue
            continue
        out.append(c); i += 1
    return "".join(out)


def load_json(path):
    raw = open(path, "rb").read().decode("utf-8-sig")
    txt = strip_comments(raw)
    txt = re.sub(r",(\s*)}", r"\1}", txt)
    txt = re.sub(r",(\s*)]", r"\1]", txt)
    try:
        return json.loads(txt)
    except Exception:
        return json.loads(quote_bare_keys(txt))


# 术语表里属于「专有名词」的分类（其余多是界面句子，别拿来卡译名）
PROPER = {
    "Objects", "Furniture", "Shirts", "Pants", "Locations", "BigCraftables", "Weapons",
    "Characters", "Buildings", "NPCNames", "Tools", "Movies", "MovieConcessions",
    "FarmAnimals", "BundleNames", "EnchantmentNames", "WorldMap", "Hats", "Boots",
    "Crops", "Trees", "Monsters", "Fish", "CraftingRecipes",
}


def load_glossary(path):
    """返回 {英文: (中文, 分类)}"""
    term = {}
    if not path or not os.path.exists(path):
        return term
    with open(path, encoding="utf-8-sig") as f:
        for row in csv.reader(f):
            if len(row) >= 2 and row[0].strip() and CJK.search(row[1]):
                cat = row[3].strip() if len(row) >= 4 else ""
                term.setdefault(row[0].strip(), (row[1].strip(), cat))
    return term


def find_glossary(explicit, script_dir):
    if explicit:
        return explicit
    for nm in ("术语表.csv",):
        p = os.path.join(script_dir, nm)
        if os.path.exists(p):
            return p
    return None


def collect_whitelist(mods):
    """把各 mod 的作者、UniqueID、英文名、dll 名收进白名单，避免把 mod 名当未译词。"""
    words = set(WHITE)
    for mod in os.listdir(mods):
        mp = os.path.join(mods, mod, "manifest.json")
        if not os.path.exists(mp):
            continue
        try:
            m = load_json(mp)
        except Exception:
            continue
        for k in ("Author", "UniqueID", "UniqueId", "EntryDll", "Name"):
            v = m.get(k)
            if not isinstance(v, str):
                continue
            for w in re.split(r"[^A-Za-z0-9]+", v):
                if len(w) >= 2:
                    words.add(w.lower())
    return words


def main(argv):
    ap = argparse.ArgumentParser(description="核对 mod 中文文件里没翻的字与没用官方译名的名词")
    ap.add_argument("mods", help="Mods 文件夹路径")
    ap.add_argument("--glossary", help="官方术语表 csv（默认找脚本同目录的 术语表.csv）")
    ap.add_argument("--csv", help="把明细另存成 csv")
    args = ap.parse_args(argv)

    mods = os.path.abspath(args.mods)
    if not os.path.isdir(mods):
        print(f"找不到 Mods 目录：{mods}")
        return 2
    if getattr(sys, "frozen", False):
        script_dir = os.path.dirname(os.path.abspath(sys.executable))
    else:
        script_dir = os.path.dirname(os.path.abspath(__file__))
    gp = find_glossary(args.glossary, script_dir)
    term = load_glossary(gp)
    white = collect_whitelist(mods)
    proper = sorted(
        [t for t, (zh, cat) in term.items() if len(t) >= 4 and (not cat or cat in PROPER)],
        key=len, reverse=True,
    )

    rows = []
    scanned = 0
    for mod in sorted(os.listdir(mods)):
        i18n = os.path.join(mods, mod, "i18n")
        d = os.path.join(i18n, "default.json")
        if not os.path.exists(d):
            continue
        z = os.path.join(i18n, "zh.json")
        try:
            de = load_json(d)
        except Exception as e:
            rows.append(("读不出", mod, "default.json", str(e), ""))
            continue
        if not os.path.exists(z):
            rows.append(("缺文件", mod, "i18n/zh.json", f"原文 {len(de)} 键，没有中文文件", "跑一次 安装 就好"))
            continue
        try:
            zh = load_json(z)
        except Exception as e:
            rows.append(("读不出", mod, "zh.json", str(e), "文件坏了，跑一次 安装 覆盖"))
            continue
        scanned += 1

        for k in de:
            if k not in zh:
                en = de.get(k) if isinstance(de.get(k), str) else ""
                rows.append(("缺键", mod, k, en, "补中文"))
        for k, v in zh.items():
            if not isinstance(v, str):
                continue
            if not CJK.search(v):
                if len(v.strip()) > 3 and not PH.search(v):
                    rows.append(("整条未翻", mod, k, v, "翻成中文"))
                continue
            for m in TOKEN.finditer(PH.sub(" ", v)):
                frag = m.group(0).strip().strip(".,:;!?()[]'\"")
                if len(frag) < 3 or frag.lower() in white:
                    continue
                if KEYLIKE.match(frag.replace(" ", "")):
                    continue
                hit = term.get(frag)
                if hit is None:
                    for n in range(len(frag.split()), 1, -1):
                        sub = " ".join(frag.split()[:n])
                        if sub in term:
                            frag, hit = sub, term[sub]
                            break
                if hit and hit[0] not in v:
                    rows.append(("夹着英文", mod, k, f"{frag} → 官方「{hit[0]}」", v))
        if term:
            for k, en in de.items():
                if not isinstance(en, str):
                    continue
                cn = zh.get(k)
                if not isinstance(cn, str) or not CJK.search(cn):
                    continue
                if "{{" in en and "{{" in cn:
                    continue  # 模板值，运行时才替换，比不出对错
                for t in proper:
                    zh_official, cat = term[t]
                    if not re.search(r"(?<![A-Za-z])" + re.escape(t) + r"(?![A-Za-z])", en):
                        continue
                    # 命中最长的那个就下判断：已经在中文里用了官方译名就不算问题
                    if zh_official not in cn:
                        rows.append(("译名不一致", mod, k, f"{t}（{cat}）→ 官方「{zh_official}」", cn))
                    break

    if not gp:
        print("· 没找到 术语表.csv（可选），只做「缺键 / 整条未翻」检查，不比对官方译名\n")
    else:
        print(f"· 术语表 {len(term)} 条：{gp}\n")

    kinds = {}
    for r in rows:
        kinds[r[0]] = kinds.get(r[0], 0) + 1
    for mod in sorted({r[1] for r in rows}):
        mine = [r for r in rows if r[1] == mod]
        print(f"[{mod}] {len(mine)} 条")
        for r in mine[:12]:
            print(f"   · {r[0]}｜{r[2]}｜{r[3]}")
        if len(mine) > 12:
            print(f"   · …… 还有 {len(mine) - 12} 条，用 --csv 看全部")
    if rows:
        print(f"\n扫了 {scanned} 个 mod 的中文文件，共 {len(rows)} 条：" +
              "，".join(f"{k} {v}" for k, v in kinds.items()))
    else:
        print(f"\n扫了 {scanned} 个 mod：没发现问题。")

    if args.csv:
        with open(args.csv, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["类型", "mod", "键/位置", "问题", "现状"])
            w.writerows(rows)
        print(f"明细已写到 {os.path.abspath(args.csv)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
