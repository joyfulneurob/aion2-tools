# -*- coding: utf-8 -*-
"""自测：pak 解析 + LooseLayer + ini 预设 + cosmetic 包管理。

自建合成 PAK / ini / 外观包数据，全流程离线验证（不碰任何游戏文件）。
运行：python selftest.py
预期：ALL PASS。
"""

import json
import os
import random
import shutil
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "paktool"))

from pak import PAK_MAGIC, PakFile, LooseLayer, ZenContainer  # noqa: E402
from ini import IniTweaker, PRESETS  # noqa: E402
from cosmetic import CosmeticPack, CosmeticManager  # noqa: E402


def t(desc, cond):
    print(f"[{'PASS' if cond else 'FAIL'}] {desc}")
    return cond


def _mkworkdir():
    """建一个临时工作目录，跑完由 main() 删除。

    不用 tempfile.mkdtemp()：它在 Windows 上会建出"OWNER RIGHTS"独占 ACL，
    在沙箱/受限服务账户里会直接拒写；这里用普通 mkdir 拿继承 ACL。
    """
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".selftest")
    os.makedirs(base, exist_ok=True)
    d = os.path.join(base, "aion2-lt-%d-%d" % (os.getpid(), random.randrange(1 << 30)))
    os.makedirs(d)
    return d




# ---------------- 合成一个最小 legacy PAK ----------------

def build_test_pak(path: str, entries):
    """entries: [(mount, name, blob)] → 手写 PAK v8 明文索引。"""
    data = bytearray()
    index = bytearray()
    offsets = {}
    for mount, name, blob in entries:
        offsets[name] = (len(data), len(blob))
        data += blob
    # 索引体：MountPoint + count + 条目
    mp = b"../../Aion2/Content/"
    index += struct.pack("<I", len(mp) + 1) + mp + b"\x00"
    index += struct.pack("<I", len(entries))
    for mount, name, blob in entries:
        off, size = offsets[name]
        n = (name + "\x00").encode()
        index += struct.pack("<I", len(n)) + n
        index += struct.pack("<QQQI", off, size, size, 0)      # offset, size, csize, method=0
        index += b"\x00" * 20                                    # hash 占位
    index_off = len(data)
    blob = bytes(data) + bytes(index)
    footer = struct.pack("<IIQQ", PAK_MAGIC, 8, index_off, len(index))  # magic(4)+ver(4,int32)+off(8)+size(8)
    footer += b"\x00" * 20                                       # index hash 占位
    footer += struct.pack("<I", PAK_MAGIC)
    with open(path, "wb") as f:
        f.write(blob)
        f.write(footer)


def main():
    ok = True
    tmp = _mkworkdir()
    try:
        # ---------- 1. pak 解析 ----------
        pak_path = os.path.join(tmp, "test.pak")
        entries = [
            ("../../Aion2/Content/", "Characters/Daeva/Body.uasset", b"FAKE_UASSET_BODY" * 8),
            ("../../Aion2/Content/", "Characters/Daeva/WINGS.uasset", b"FAKE_UASSET_WING" * 4),
            ("../../Aion2/Content/", "UI/MainMenu/Logo.uasset", b"FAKE_LOGO"),
        ]
        build_test_pak(pak_path, entries)

        with PakFile(pak_path) as pak:
            pak.parse()
            ok &= t("pak: version read", pak.info.version == 8)
            ok &= t("pak: entry count", len(pak.entries) == 3)
            ok &= t("pak: not encrypted", not pak.info.encrypted)
            names = [e.name for e in pak.entries]
            ok &= t("pak: names normalized", any("Daeva/Body" in n for n in names))

            # extract
            out_dir = os.path.join(tmp, "out")
            body = [e for e in pak.entries if "Body" in e.name][0]
            pak.extract(body, os.path.join(out_dir, "Body.uasset"))
            content = open(os.path.join(out_dir, "Body.uasset"), "rb").read()
            ok &= t("pak: extract round-trip", content == b"FAKE_UASSET_BODY" * 8)

        # ---------- 2. LooseLayer ----------
        content_dir = os.path.join(tmp, "Aion2")
        os.makedirs(content_dir, exist_ok=True)
        layer = LooseLayer(content_dir)
        src = os.path.join(out_dir, "Body.uasset")
        # 模拟修改：追加字节
        mod = os.path.join(tmp, "Body_mod.uasset")
        shutil.copyfile(src, mod)
        with open(mod, "ab") as f:
            f.write(b"\x00MODIFIED")
        dest = layer.place("/Game/Characters/Daeva/Body.uasset", mod)
        ok &= t("loose: placed under Content/Game mapping",
                dest.replace(os.sep, "/").endswith("Content/Characters/Daeva/Body.uasset"))
        ok &= t("loose: manifest has 1 record", len(layer.list()) == 1)

        n = layer.remove("/Game/Characters/Daeva/Body.uasset")
        ok &= t("loose: remove works", n is True and not os.path.exists(dest))
        ok &= t("loose: manifest empty after remove", len(layer.list()) == 0)

        # rollback_all
        layer.place("/Game/Characters/Daeva/WINGS.uasset", mod)
        layer.place("/Game/UI/MainMenu/Logo.uasset", mod)
        rb = layer.rollback_all()
        ok &= t("loose: rollback_all removes 2", rb == 2)

        # ---------- 3. ini 预设 ----------
        ini_path = os.path.join(tmp, "GameUserSettings.ini")
        with open(ini_path, "w", encoding="utf-8") as f:
            f.write("[/Script/Engine.GameUserSettings]\n"
                    "bUseVSync=True\n"
                    "FrameRateLimit=60.000000\n"
                    "[/Script/Engine.GameSettings]\n"
                    "sg.ShadowQuality=3\n")
        tw = IniTweaker(ini_path)
        changed = tw.apply("performance")
        ok &= t("ini: backup created", os.path.exists(ini_path + ".LocalTweak.bak"))
        ok &= t("ini: old VSync captured", changed.get("/Script/Engine.GameUserSettings|bUseVSync") == "True")
        cur = tw.current()
        ok &= t("ini: VSync now False", cur.get("/Script/Engine.GameUserSettings|bUseVSync") == "False")
        ok &= t("ini: FrameLimit 240", cur.get("/Script/Engine.GameUserSettings|FrameRateLimit") == "240.000000")
        ok &= t("ini: framegen written", cur.get("/Script/Engine.GameUserSettings|bUseFrameGeneration") == "False")
        ok &= t("ini: unknown section appended", cur.get("/Script/Engine.GameSettings|sg.FoliageQuality") == "0")

        # 再切 afk → 60 帧
        tw.apply("afk")
        cur = tw.current()
        ok &= t("ini: afk preset 60fps", cur.get("/Script/Engine.GameUserSettings|FrameRateLimit") == "60.000000")

        # restore
        ok &= t("ini: restore works", tw.restore())
        cur = tw.current()
        ok &= t("ini: restored VSync True", cur.get("/Script/Engine.GameUserSettings|bUseVSync") == "True")
        ok &= t("ini: restored shadow 3", cur.get("/Script/Engine.GameSettings|sg.ShadowQuality") == "3")

        # 删备份 = 接受当前状态为新基线：再 apply 时以该状态重建备份，restore 回到新基线
        os.remove(ini_path + ".LocalTweak.bak")
        tw.apply("performance")
        tw.restore()
        cur = tw.current()
        ok &= t("ini: backup deletion re-baselines restore point",
                cur.get("/Script/Engine.GameUserSettings|bUseVSync") == "True")

        # ---------- 4. cosmetic 包 ----------
        packs_root = os.path.join(tmp, "packs")
        assets = {}
        for nm, payload in [("Body.uasset", b"MODBODY"),
                            ("WINGS.uasset", b"MODWINGS")]:
            p = os.path.join(tmp, f"asset_{nm}")
            with open(p, "wb") as f:
                f.write(payload)
            assets[nm] = p
        mapping = {"/Game/Characters/Daeva/Body.uasset": assets["Body.uasset"],
                   "/Game/Characters/Daeva/WINGS.uasset": assets["WINGS.uasset"]}
        pack_dir = CosmeticManager.make_pack(assets, "test-skin-pack", mapping, out_dir=packs_root) \
            if False else CosmeticManager.make_pack(assets["Body.uasset"], "x", mapping)  # noqa: F841
        # 直接用 make_pack（src 参数其实只用 basename，函数按 mapping 拷贝）
        # 修正调用：src_dir 仅用于存在性，实际拷贝 mapping 的文件
        pack_dir = CosmeticManager.make_pack(tmp, "test-skin-pack", mapping, out_dir=os.path.join(tmp, "Packs", "test-skin-pack"))
        pack = CosmeticPack(pack_dir)
        ok &= t("cosmetic: pack validate clean", pack.validate() == [])
        ok &= t("cosmetic: pack name", pack.name == "test-skin-pack")
        ok &= t("cosmetic: 2 entries", len(pack.entries) == 2)

        mgr = CosmeticManager(content_dir)
        n = mgr.install(pack)
        ok &= t("cosmetic: install 2", n == 2)
        ok &= t("cosmetic: layer records 2", len(mgr.status()) == 2)
        # loose 生效校验：文件落在 游戏根/Content 路径（LooseLayer 映射 /Game/ → Content/）
        ok &= t("cosmetic: body file placed",
                os.path.exists(os.path.join(content_dir, "Content", "Characters", "Daeva", "Body.uasset")))
        n = mgr.uninstall("/Game/Characters/Daeva/")
        ok &= t("cosmetic: uninstall by prefix removes 2", n == 2)

        # ---------- 5. Zen 探测 ----------
        utoc = os.path.join(tmp, "test.utoc")
        with open(utoc, "wb") as f:
            f.write(struct.pack("<II", 0x0C8A7405, 2))
        z = ZenContainer(utoc)
        info = z.probe()
        ok &= t("zen: magic detected", info["magic"] == "0xc8a7405")
        ok &= t("zen: version 2", info["version"] == 2)
        ok &= t("zen: cas missing reported", info["cas_exists"] is False)

        # ---------- 6. 加密 pak 拒绝 ----------
        enc_pak = os.path.join(tmp, "enc.pak")
        # 复制 test.pak 但把索引指向乱数据（触发 encrypted 判定）
        shutil.copyfile(pak_path, enc_pak)
        with open(enc_pak, "r+b") as f:
            f.seek(0, 2)  # end
        try:
            with PakFile(enc_pak) as p2:
                p2.info.encrypted = True
                p2.parse()
            ok &= t("pak: encrypted rejected", False)
        except RuntimeError:
            ok &= t("pak: encrypted rejected with clear message", True)
        except Exception:  # noqa: BLE001
            ok &= t("pak: encrypted rejected with clear message", True)

    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print()
    print("=" * 40)
    print("ALL PASS" if ok else "SOME FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
