# -*- coding: utf-8 -*-
"""只翻.py —— 只处理你点名的 mod，其余一个都不碰。

    python 只翻.py 准备 "<Mods 路径>" --only "Automate,NPC Map"
    python 只翻.py 安装 "<Mods 路径>" --only "Automate,NPC Map"
    python 只翻.py 名称 "<Mods 路径>" --only "Automate"

--only 认 mod 名或文件夹名的任意片段（逗号分隔，任一片段命中就处理）。
它是 一键汉化.py 的前置壳：主脚本本身已经支持 --only 时直接透传，
旧版主脚本则在这里把扫描范围收窄，行为一致。
"""

import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.join(HERE, "一键汉化.py")

USAGE = (
    "用法：\n"
    '  python 只翻.py 准备 "<Mods 路径>" --only "Automate,NPC Map"\n'
    '  python 只翻.py 安装 "<Mods 路径>" --only "Automate,NPC Map"\n'
    '  python 只翻.py 名称 "<Mods 路径>" --only "Automate"\n'
    "--only 认 mod 名或文件夹名的片段，逗号分隔；没点名的 mod 一律不动。"
)


def split_only(argv):
    """从命令行里取出 --only，剩下原样交给主脚本。"""
    if "--only" in argv:
        i = argv.index("--only")
        if i + 1 >= len(argv):
            sys.exit("--only 后面要跟名字片段。\n" + USAGE)
        return argv[i + 1], argv[:i] + argv[i + 2:]
    for n, a in enumerate(argv):
        if a.startswith("--only="):
            return a.split("=", 1)[1], argv[:n] + argv[n + 1:]
    return "", argv


def main():
    if not os.path.isfile(MAIN):
        sys.exit(f"没找到 {MAIN}，请把 只翻.py 和 一键汉化.py 放在同一个文件夹。")

    only, rest = split_only(sys.argv[1:])
    if not only.strip():
        sys.exit("必须给 --only。\n" + USAGE)

    with open(MAIN, encoding="utf-8") as f:
        native = '"--only"' in f.read()

    spec = importlib.util.spec_from_file_location("yijian", MAIN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)            # 只载入函数，不会执行 main()

    if native:                               # 主脚本自己有 --only，原样透传
        sys.argv = [MAIN, *sys.argv[1:]]
        return mod.main()

    parts = [x.strip().lower() for x in only.replace("，", ",").split(",") if x.strip()]
    real_load = mod.load_core

    def load_core():
        core = real_load()
        real_find = core.find_mods

        def find_mods(root):
            mods = real_find(root)
            keep = [(p, m) for p, m in mods
                    if any(s in f"{m.get('Name') or ''} {os.path.basename(p)}".lower() for s in parts)]
            if not keep:
                sys.exit(f"--only 没匹配到任何 mod：{only}（用 mod 名或文件夹名的一部分，别带路径）")
            return keep

        core.find_mods = find_mods
        return core

    mod.load_core = load_core
    sys.argv = [MAIN] + rest
    return mod.main()


if __name__ == "__main__":
    sys.exit(main())
