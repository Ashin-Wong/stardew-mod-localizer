#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dll 补丁自动重打：按 dll补丁配置.json 里登记过的补丁逐个检查，缺的补上，已打的跳过。

只用 Python 标准库，离线可跑。所有改动都由被调用的 dll文案.py / dll_npc_name.ps1 完成，
本脚本只负责「该不该打」的判断和调度，不直接改字节。

用法：
    python dll补丁.py "<Mods 路径>"
    python dll补丁.py "<Mods 路径>" --dry-run     # 只看要打哪些，不动手
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "dll补丁配置.json")
US_TOOL = os.path.join(HERE, "dll文案.py")
NPC_TOOL = os.path.join(HERE, "dll_npc_name.ps1")


def load_config():
    if not os.path.isfile(CONFIG):
        sys.exit("找不到 dll补丁配置.json（应与本脚本同目录）")
    with open(CONFIG, encoding="utf-8") as f:
        return json.load(f).get("补丁", [])


def run(cmd):
    """跑子命令，返回 (返回码, 合并输出)。不抛异常，失败当数据。"""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except FileNotFoundError as e:
        return 1, "找不到可执行文件：%s" % e


def us_check(dll_path, table_path):
    """让 dll文案.py 自己预演一次：命中 0 = 已经是中文；命中>0 = 还有原文待换。

    用它的 --dry-run，只校验不写盘，也不会生成 .bak。
    返回 (命中条数, 总条数, 输出尾巴)
    """
    code, out = run([sys.executable, US_TOOL, "翻译", dll_path, table_path, "--dry-run"])
    hit = total = None
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("命中"):
            try:
                part = line.split("，")[0]            # 命中 24/24 条
                nums = part.replace("命中", "").replace("条", "").strip()
                hit, total = [int(x) for x in nums.split("/")]
            except ValueError:
                pass
            break
    if hit is None:
        return None, None, out.strip().splitlines()[:3]
    return hit, total, out.strip().splitlines()[:3]


def npc_needs_patch(dll_path):
    """交给 dll_npc_name.ps1 -Action check 判断，返回 (是否要打, 结论原文)。"""
    code, out = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                     "-File", NPC_TOOL, "-Action", "check", "-Dll", dll_path])
    if code != 0:
        return None, "检查失败：" + out.strip().splitlines()[-1] if out.strip() else "检查失败"
    for line in out.splitlines():
        if "结论" in line:
            if "已经是中文版" in line:
                return False, line.strip()
            if "可以 patch" in line or "还是英文" in line:
                return True, line.strip()
    return None, "没能从输出里读出结论"


def main():
    ap = argparse.ArgumentParser(description="按配置自动重打 mod 的 dll 补丁")
    ap.add_argument("mods", help="Mods 文件夹路径")
    ap.add_argument("--dry-run", action="store_true", help="只检查，不写入")
    args = ap.parse_args()

    mods = os.path.abspath(args.mods)
    if not os.path.isdir(mods):
        sys.exit("Mods 路径不存在：%s" % mods)

    jobs = load_config()
    if not jobs:
        sys.exit("dll补丁配置.json 里没有登记任何补丁")

    print("=" * 62)
    print("dll 补丁自检：%s" % mods)
    print("=" * 62)

    rows, failed = [], 0
    for job in jobs:
        kind = job.get("类型", "us")
        name = job.get("名称") or os.path.basename(job["dll"])
        dll = os.path.join(mods, job["dll"])

        if not os.path.isfile(dll):
            rows.append((name, "未装这个 mod", "跳过"))
            continue

        if kind == "us":
            table = os.path.join(HERE, job["对照表"])
            if not os.path.isfile(table):
                rows.append((name, "缺对照表 %s" % job["对照表"], "跳过"))
                continue
            hit, total, tail = us_check(dll, table)
            if hit is None:
                failed += 1
                rows.append((name, "预演没读出结果", "失败"))
                for line in tail:
                    print("    " + line)
                continue
            if hit == 0:
                rows.append((name, "已是中文（%s 条全部命中不到）" % total, "跳过"))
                continue
            if args.dry_run:
                rows.append((name, "待重打 %d/%s 条" % (hit, total), "预演"))
                continue
            code, out = run([sys.executable, US_TOOL, "翻译", dll, table])
            ok = code == 0 and "已写入" in out
            if not ok:
                failed += 1
            rows.append((name, "重打 %d 条" % hit, "完成" if ok else "失败"))
            for line in out.strip().splitlines()[:2]:
                print("    " + line)

        elif kind == "npc":
            need, why = npc_needs_patch(dll)
            if need is False:
                rows.append((name, "已是中文（IL 已改）", "跳过"))
                continue
            if need is None:
                failed += 1
                rows.append((name, why, "失败"))
                continue
            if args.dry_run:
                rows.append((name, "待改 NPC 名单显示名", "预演"))
                continue
            code, out = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                             "-File", NPC_TOOL, "-Action", "patch", "-Dll", dll])
            ok = code == 0 and "写入完成" in out
            if not ok:
                failed += 1
            rows.append((name, "改 NPC 名单显示名", "完成" if ok else "失败"))
            for line in out.strip().splitlines()[-1:]:
                print("    " + line)
        else:
            rows.append((name, "未知类型 %s" % kind, "跳过"))

    print("-" * 62)
    print("%-24s %-26s %s" % ("mod", "做了什么", "结果"))
    for name, what, res in rows:
        print("%-24s %-26s %s" % (name[:22], what[:24], res))

    done = sum(1 for r in rows if r[2] == "完成")
    skipped = sum(1 for r in rows if r[2] == "跳过")
    print("-" * 62)
    print("重打 %d 个，跳过 %d 个，失败 %d 个" % (done, skipped, failed))
    if args.dry_run:
        print("（--dry-run：只看结果，没动任何文件）")
    elif done:
        print("重启游戏后 GMCM 里就是中文（改前都留了 .bak，可 dll文案.py 还原 / dll_npc_name.ps1 -Action restore）")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
