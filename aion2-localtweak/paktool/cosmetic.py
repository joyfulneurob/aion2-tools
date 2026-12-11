# -*- coding: utf-8 -*-
"""cosmetic.py —— 本地外观包管理（纯客户端视觉替换，零竞争优势零封禁面）。

原理（同 pak.py 的 LooseLayer）：UE 挂载优先级 loose > pak/zen，
把替换 uasset 放到 Content 同名路径即生效；卸载 = 删文件。

外观包（profile）= 一个目录 + profile.json：
    MyPack/
      profile.json     {"target": "/Game/Characters/.../Body.uasset", ...}
      Body.uasset      替换资源本体（用户提供，或从 FModel 导出修改）
      WINGS.uasset     可选多个

本模块管理：装载 / 卸载 / 多包并存 / 一键全滚。
"""

import json
import os
import shutil

try:  # 优先包内相对导入（python -m paktool.cosmetic）；直接脚本运行时回退平铺导入
    from .pak import LooseLayer, _sha1_file, _now
except ImportError:  # noqa: BLE001
    from pak import LooseLayer, _sha1_file, _now


class CosmeticPack:
    def __init__(self, pack_dir: str):
        self.dir = pack_dir
        meta = os.path.join(pack_dir, "profile.json")
        if not os.path.exists(meta):
            raise FileNotFoundError(f"pack missing profile.json: {pack_dir}")
        with open(meta, "r", encoding="utf-8") as f:
            self.meta = json.load(f)
        self.name = self.meta.get("name", os.path.basename(pack_dir))
        self.entries = self.meta.get("entries", {})   # {mount: local_file}

    def files(self):
        for mount, local in self.entries.items():
            yield mount, os.path.join(self.dir, local)

    def validate(self) -> list:
        """校验包完整性：每个条目文件存在且非空。返回错误列表（空 = 可用）。"""
        errs = []
        for mount, local in self.entries.items():
            p = os.path.join(self.dir, local)
            if not os.path.exists(p):
                errs.append(f"missing file: {p} (for {mount})")
            elif os.path.getsize(p) == 0:
                errs.append(f"empty file: {p}")
        return errs


class CosmeticManager:
    def __init__(self, content_dir: str):
        self.layer = LooseLayer(content_dir)

    def install(self, pack: CosmeticPack) -> int:
        errs = pack.validate()
        if errs:
            raise RuntimeError("pack invalid: " + "; ".join(errs))
        n = 0
        for mount, src in pack.files():
            self.layer.place(mount, src)
            n += 1
        return n

    def uninstall(self, mount_or_pack_name: str) -> int:
        # 先按包名批量（manifest 记录里带 mount），否则按单 mount
        removed = 0
        for r in list(self.layer.list()):
            if mount_or_pack_name in r["mount"]:
                if self.layer.remove(r["mount"]):
                    removed += 1
        if removed:
            return removed
        if self.layer.remove(mount_or_pack_name):
            return 1
        return 0

    def status(self):
        return self.layer.list()

    def rollback_all(self) -> int:
        return self.layer.rollback_all()

    @staticmethod
    def make_pack(src_dir: str, name: str, mapping: dict, out_dir: str = None) -> str:
        """打包工具：把 (mount, file) 映射写成一个 profile 目录。"""
        out = out_dir or os.path.join("packs", name)
        os.makedirs(out, exist_ok=True)
        entries = {}
        for mount, f in mapping.items():
            dst = os.path.join(out, os.path.basename(f))
            shutil.copyfile(f, dst)
            entries[mount] = os.path.basename(f)
        meta = {"name": name, "created": _now(), "entries": entries}
        with open(os.path.join(out, "profile.json"), "w", encoding="utf-8") as fp:
            json.dump(meta, fp, indent=2, ensure_ascii=False)
        return out
