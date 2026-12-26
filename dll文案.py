# -*- coding: utf-8 -*-
"""dll 文案：处理写死在 mod 程序集里的界面文字（GMCM 选项名、提示气泡）。

很多 mod 的选项名不是 i18n，而是直接写在代码里的字符串常量，编译进 .dll 的
.NET 元数据 #US 堆。本脚本能列出这些字符串，并按对照表原地换成中文。

用法：
    python dll文案.py 列表 <某个.dll> [--filter 关键词]
    python dll文案.py 翻译 <某个.dll> <对照表.json> [--dry-run]
    python dll文案.py 还原 <某个.dll>

对照表.json 形如 {"Elevator Step": "电梯跨度", ...}，键必须是 dll 里逐字相同的原文。

原理与安全线：
- 只写 #US 堆中条目的内容区，中文放前、剩余字节用空格补齐，**长度前缀与堆布局一个字节不改**，
  所以文件大小、条目偏移、其它字符串全部保持原样，运行时读到的只是「中文 + 尾随空格」。
- 改前自动留 <名字>.dll.bak，`还原` 直接拷贝回去。已存在的 .bak 不会被覆盖。
- 装不下的译文（中文 UTF-16 比英文长）会直接拒绝，不写盘。
- 只用标准库；不改 PE 头、不改 IL 指令、不碰 #Strings/#Blob。
"""
import json
import os
import shutil
import struct
import sys


def _init_console():
    """Windows 控制台默认 GBK 代码页，输出中文会乱码或抛 UnicodeEncodeError。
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

# ---------------------------------------------------------------- #US 堆定位
def locate_us(raw):
    if raw[:2] != b"MZ":
        raise SystemExit("不是 PE 文件")
    pe = struct.unpack_from("<I", raw, 0x3C)[0]
    if raw[pe:pe + 4] != b"PE\0\0":
        raise SystemExit("PE 签名不对")
    nsec = struct.unpack_from("<H", raw, pe + 6)[0]
    opt_size = struct.unpack_from("<H", raw, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", raw, opt)[0]
    if magic not in (0x10B, 0x20B):
        raise SystemExit("未知的 PE 可选头")
    dd = opt + (96 if magic == 0x10B else 112)
    cli_rva = struct.unpack_from("<I", raw, dd + 14 * 8)[0]
    if not cli_rva:
        raise SystemExit("这个 dll 没有 CLI 头（不是托管程序集）")

    secs, sec_off = [], opt + opt_size
    for i in range(nsec):
        base = sec_off + i * 40
        vsize, vaddr, rsize, raddr = struct.unpack_from("<IIII", raw, base + 8)
        secs.append((vaddr, vsize, raddr, rsize))

    def rva2off(rva):
        for vaddr, vsize, raddr, rsize in secs:
            if vaddr <= rva < vaddr + max(vsize, rsize):
                return raddr + (rva - vaddr)
        raise SystemExit("RVA 不在任何节内")

    md = rva2off(struct.unpack_from("<I", raw, rva2off(cli_rva) + 8)[0])
    if raw[md:md + 4] != b"BSJB":
        raise SystemExit("元数据签名不对")
    ver_len = struct.unpack_from("<I", raw, md + 12)[0]
    p = md + 16 + ver_len + 2
    nstreams = struct.unpack_from("<H", raw, p)[0]
    p += 2
    for _ in range(nstreams):
        off, size = struct.unpack_from("<II", raw, p)
        p += 8
        end = raw.index(b"\0", p)
        name = raw[p:end].decode()
        p = (end + 4) & ~3
        if name == "#US":
            return md + off, size
    raise SystemExit("没有 #US 堆")


def comp_u(b, i):
    b0 = b[i]
    if b0 & 0x80 == 0:
        return b0, i + 1
    if b0 & 0xC0 == 0x80:
        return ((b0 & 0x3F) << 8) | b[i + 1], i + 2
    return ((b0 & 0x1F) << 24) | (b[i + 1] << 16) | (b[i + 2] << 8) | b[i + 3], i + 4


def entries_of(us):
    """顺序遍历 #US 堆：返回 (条目起点, 内容起点, 总长, 文本)。"""
    i, out = 1, []
    while i < len(us):
        start = i
        ln, ni = comp_u(us, i)
        if ln == 0 or ni + ln > len(us):
            break
        try:
            text = us[ni:ni + ln][:-1].decode("utf-16-le")
        except Exception:
            text = None
        out.append((start, ni, ln, text))
        i = ni + ln
    return out


def printable(t):
    if t is None or not t.strip():
        return False
    if len(t) > 400:
        return False
    bad = sum(1 for ch in t if ord(ch) < 32 and ch not in "\t\r\n")
    return bad == 0


# ---------------------------------------------------------------- 子命令
def cmd_list(path, kw=None):
    if not os.path.isfile(path):
        sys.exit(f"找不到这个 dll：{path}\n（路径要指到 .dll 本身，例如 \"…\\Mods\\某mod\\SomeMod.dll\"）")
    raw = open(path, "rb").read()
    us_off, us_size = locate_us(raw)
    us = raw[us_off:us_off + us_size]
    ents = entries_of(us)
    print(f"{os.path.basename(path)}  {len(raw)} B  #US@{us_off:#x}  条目 {len(ents)}")
    shown = 0
    for start, ni, ln, text in ents:
        if not printable(text):
            continue
        if kw and kw.lower() not in text.lower():
            continue
        cap = ln - 1
        print(f"  {start:#07x} 容量 {cap:>3}B/{cap // 2:>3}字  {text[:90]!r}")
        shown += 1
    print(f"共列出 {shown} 条可读文本。上面的字数是这条能放的中文上限（含标点）。")


def cmd_patch(path, map_path, dry=False):
    if not os.path.isfile(path):
        sys.exit(f"找不到这个 dll：{path}")
    if not os.path.isfile(map_path):
        sys.exit(f"找不到对照表：{map_path}")
    mp = json.load(open(map_path, encoding="utf-8-sig"))
    if not isinstance(mp, dict) or not mp:
        raise SystemExit("对照表必须是非空 JSON 对象：{\"原文\": \"译文\"}")

    raw = bytearray(open(path, "rb").read())
    us_off, us_size = locate_us(bytes(raw))
    us = bytes(raw[us_off:us_off + us_size])
    before = entries_of(us)

    plan, missing, toobig = [], [], []
    for start, ni, ln, text in before:
        if text is None or text not in mp:
            continue
        zh = mp[text]
        cap = ln - 1
        body = zh.encode("utf-16-le")
        if len(body) > cap:
            toobig.append((text[:30], len(body), cap))
            continue
        plan.append((ni, cap, body, zh))

    for k in mp:
        if not any(t == k for _, _, _, t in before):
            missing.append(k)

    print(f"命中 {len(plan)}/{len(mp)} 条，放不下 {len(toobig)} 条，没找到 {len(missing)} 条")
    for t, need, cap in toobig:
        print(f"  [太长] {t!r} 需 {need}B，只有 {cap}B")
    for k in missing[:20]:
        print(f"  [未找到] {k[:60]!r}")
    if dry or not plan:
        return 1 if (toobig or missing) else 0

    bak = path + ".bak"
    if not os.path.isfile(bak):
        shutil.copy2(path, bak)

    for ni, cap, body, zh in plan:
        padded = body + " ".encode("utf-16-le") * ((cap - len(body)) // 2)
        padded += b"\x00" * (cap - len(padded))
        raw[us_off + ni: us_off + ni + cap] = padded

    open(path, "wb").write(bytes(raw))

    raw2 = open(path, "rb").read()
    assert len(raw2) == len(raw), "文件大小变了"
    after = entries_of(raw2[us_off:us_off + us_size])
    assert len(after) == len(before), "条目数变了"
    ok = 0
    for (s1, n1, l1, t1), (s2, n2, l2, t2) in zip(before, after):
        assert (s1, n1, l1) == (s2, n2, l2)
        if t1 in mp:
            assert t2.rstrip(" ") == mp[t1], (t1, t2)
            ok += 1
        else:
            assert t1 == t2, "别的字符串被动了"
    print(f"已写入 {ok} 条，文件 {len(raw2)} B 与条目结构均未变。备份：{bak}")
    return 0 if not (toobig or missing) else 2


def cmd_restore(path):
    bak = path + ".bak"
    if not os.path.isfile(bak):
        raise SystemExit(f"没有备份：{bak}")
    shutil.copy2(bak, path)
    print(f"已还原：{path}")


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    step = {"list": "列表", "patch": "翻译", "restore": "还原"}.get(argv[0], argv[0])
    if step == "列表" and len(argv) >= 2:
        kw = None
        if "--filter" in argv:
            kw = argv[argv.index("--filter") + 1]
        cmd_list(argv[1], kw)
        return 0
    if step == "翻译" and len(argv) >= 3:
        return cmd_patch(argv[1], argv[2], "--dry-run" in argv)
    if step == "还原" and len(argv) >= 2:
        cmd_restore(argv[1])
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
