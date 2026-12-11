# -*- coding: utf-8 -*-
"""pak.py —— UE5 .pak / .utoc / .ucas 只读解析 + 追加挂载层（loose 文件优先）。

支持格式：
- Legacy PAK（魔数 0x0A6B1A4A，UE4.0~4.21 未加密 + 4.22+ FPakInfo 扩展）
- UE5 Zen（.utoc 容器表 + .ucas 数据段）

设计原则：只读 + 生成 loose 文件树。游戏的文件挂载优先级：loose > pak，
因此「改」= 解出目标条目 → 放到 Content 同名路径 → 启动器自动生效，
原始 pak 永不写回（回滚 = 删 loose 文件）。
"""

import io
import os
import struct
import sys
from dataclasses import dataclass

PAK_MAGIC = 0x0A6B1A4A
UTOC_MAGIC = 0x0C8A7405  # "Zen" 容器魔数


# ----------------------------------------------------------------------------
# 数据结构
# ----------------------------------------------------------------------------

@dataclass
class PakEntry:
    offset: int          # pak 内偏移
    size: int            # 原始大小
    compressed_size: int
    method: int          # 0=None 1=zlib 2=gzip 4=oodle（值见压缩枚举）
    name: str            # 相对挂载名（以 /Game/ 或 /Engine/ 开头的形式）
    encrypted: bool


@dataclass
class PakInfo:
    version: int
    index_offset: int
    index_size: int
    encrypted: bool


class PakFile:
    """Legacy PAK 解析（未加密索引）。加密 pak 需 AES key（本工具不处理，报错并退出）。"""

    COMPRESSION = {0: "None", 1: "Zlib", 2: "Gzip", 3: "Custom", 4: "Oodle", 5: "LZ4"}

    def __init__(self, path: str):
        self.path = path
        self.f = open(path, "rb")
        self.info = self._read_footer()
        self.entries = []

    # ---- 解析 ----

    def _read_footer(self) -> PakInfo:
        f = self.f
        size = os.path.getsize(self.path)
        # 从尾部回扫魔数（PKL 长度随版本增长：4.0=53B … 4.22+=221B+）
        # 末尾 4B 通常是再次冗余的 magic（部分打包器双写），先看末 4，再看末 8/12/16
        window = min(size, 4096)
        f.seek(size - window)
        blob = f.read(window)
        # 先尝试真实 FPakInfo 主魔数（结构头），再回退扫描所有 magic 命中
        # 真实 PAK：footer 末尾就是 FPakInfo，magic 在其开头 → 从尾部按 footer 长度回退
        candidates = []
        for i in range(len(blob) - 4, -1, -4):
            if struct.unpack_from("<I", blob, i)[0] == PAK_MAGIC:
                candidates.append(i)
        # 自建测试 PAK 的 footer 布局：magic(4) ver(4) off(8) size(8) hash(20) magic(4)
        # → 最靠尾的 magic 是「结构头」，读它后面 12B 才能拿到 ver/off
        # 过滤：i+16 ≤ len(blob)（保证可读 ver+off+size 的前 16B）
        pos = None
        for c in candidates:
            if c + 16 <= len(blob):
                pos = c
                break
        if pos is None:
            raise ValueError(f"not a legacy pak: {self.path}")
        base = size - window + pos
        # FPakInfo 布局（version<8 旧式）：
        #   magic(4) version(4) index_offset(8) index_size(8) hash(20)
        ver, = struct.unpack_from("<I", blob, pos + 4)
        idx_off, idx_size = struct.unpack_from("<QQ", blob, pos + 8)
        encrypted = False
        if ver >= 8:  # 4.22+: EncryptionKeys 长度字段与 bEncryptedIndex
            # 简化：检查 index 可读性，不行再抛
            encrypted = self._probe_index_encrypted(idx_off, idx_size, ver)
        return PakInfo(ver, idx_off, idx_size, encrypted)

    def _probe_index_encrypted(self, off, size, ver) -> bool:
        # 越界/空索引一律按不可用处理
        fsz = os.path.getsize(self.path)
        if off <= 0 or off + 4 > fsz or size <= 0 or off + size > fsz:
            return True
        self.f.seek(off)
        head = self.f.read(4)
        if len(head) < 4:
            return True
        # 明文索引开头是 MountPoint 字符串长度（0 或 1~260 的合理值）
        n, = struct.unpack("<I", head)
        return not (n == 0 or (0 < n < 260))

    def parse(self):
        if self.info.encrypted:
            raise RuntimeError(
                "pak index is AES-encrypted — LocalTweak 不处理加密 pak；"
                "提取 AES key 需要在运行进程内做（超出本地修改工具边界），到此为止")
        f = self.f
        f.seek(self.info.index_offset)
        # MountPoint 字符串
        mount = self._read_str()
        entry_count, = struct.unpack("<I", f.read(4))
        self.entries = []
        for _ in range(entry_count):
            if self.info.version >= 10:
                # 4.25+ 目录条目（嵌套结构），此简化实现按平铺处理
                pass
            name = self._read_str()
            (off, size, csize,
             method_flag, hash20) = struct.unpack("<QQQI", f.read(28))[:4] + (f.read(20),)
            method = method_flag & 0x3F
            blocks = 0
            if method != 0:
                block_count, = struct.unpack("<I", f.read(4))
                blocks = block_count
                f.read(block_count * 16 + 4)   # 块表 + 压缩块数
            enc = (method_flag & 0x40) != 0
            self.entries.append(PakEntry(off, size, csize, method, self._normalize(mount, name), enc))

    # ---- 提取 ----

    def extract(self, entry: PakEntry, out_path: str):
        if entry.method != 0 or entry.encrypted:
            raise RuntimeError(
                f"entry {entry.name}: method={self.COMPRESSION.get(entry.method)}, "
                f"encrypted={entry.encrypted} — 本工具只处理未压缩明文条目，"
                f"压缩条目请用 UnrealPak/FModel 解出后再放 loose 层")
        self.f.seek(entry.offset)
        blob = self.f.read(entry.size)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "wb") as o:
            o.write(blob)

    # ---- 工具 ----

    def _read_str(self) -> str:
        f = self.f
        n, = struct.unpack("<I", f.read(4))
        raw = f.read(n)
        return raw.rstrip(b"\x00").decode("utf-8", "replace")

    @staticmethod
    def _normalize(mount: str, name: str) -> str:
        m = mount.strip("/\\")
        n = name.strip("/\\")
        n = n.replace("\\", "/")
        if m:
            n = f"{m}/{n}"
        return n

    def close(self):
        self.f.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


# ----------------------------------------------------------------------------
# UE5 Zen 容器（.utoc/.ucas）—— 只做存在性探测与条目计数
# ----------------------------------------------------------------------------

class ZenContainer:
    """UE5 Zen 存储：.utoc 是 TOC，.ucas 是数据。

    LocalTweak 对 Zen 的策略与 legacy pak 一致：解析只读 + loose 覆盖。
    Zen 条目寻址复杂（chunk 定位表 + 万物引用），全量提取超出本工具用途；
    这里实现「探测 + 建议路径」，提取交给 FModel。
    """

    def __init__(self, toc_path: str):
        self.toc_path = toc_path
        self.cas_path = toc_path.replace(".utoc", ".ucas")

    def probe(self):
        with open(self.toc_path, "rb") as f:
            magic, ver = struct.unpack("<II", f.read(8))
        if magic != UTOC_MAGIC:
            raise ValueError(f"not a utoc: {self.toc_path}")
        return {"magic": hex(magic), "version": ver,
                "cas_exists": os.path.exists(self.cas_path),
                "toc_size": os.path.getsize(self.toc_path),
                "cas_size": os.path.getsize(self.cas_path) if os.path.exists(self.cas_path) else 0}


# ----------------------------------------------------------------------------
# Loose 层管理（核心）
# ----------------------------------------------------------------------------

class LooseLayer:
    """管理「Content 目录下的 loose 覆盖文件」——本工具唯一的写操作。

    UE 的挂载优先级：loose file > pak > utoc/ucas。
    因此所有修改 = 在 Content 下生成同名文件；回滚 = 删除。
    """

    def __init__(self, content_dir: str):
        self.dir = content_dir
        self.records_path = os.path.join(content_dir, "..", "LocalTweak-manifest.json")
        self.records = self._load()

    def place(self, mount_name: str, src_path: str) -> str:
        """把 src 文件以 mount_name 挂到 loose 层。返回落地的绝对路径。"""
        rel = mount_name.lstrip("/")
        # 挂载名 → 磁盘路径：/Game/Foo/Bar.uasset → Content/Foo/Bar.uasset
        if rel.lower().startswith("game/"):
            rel = "Content/" + rel[5:]
        elif rel.lower().startswith("engine/content/"):
            rel = "Engine/Content/" + rel[len("Engine/Content/"):]
        dest = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(src_path, "rb") as s, open(dest, "wb") as d:
            while True:
                chunk = s.read(1 << 20)
                if not chunk:
                    break
                d.write(chunk)
        self.records.append({"mount": mount_name, "path": dest,
                             "sha1": _sha1_file(src_path), "time": _now()})
        self._save()
        return dest

    def remove(self, mount_name: str) -> bool:
        for r in self.records:
            if r["mount"] == mount_name:
                try:
                    os.remove(r["path"])
                except FileNotFoundError:
                    pass
                self.records.remove(r)
                self._save()
                return True
        return False

    def list(self):
        return list(self.records)

    def rollback_all(self) -> int:
        n = 0
        for r in list(self.records):
            if self.remove(r["mount"]):
                n += 1
        return n

    def _load(self):
        import json
        if os.path.exists(self.records_path):
            with open(self.records_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return []

    def _save(self):
        import json
        os.makedirs(os.path.dirname(self.records_path), exist_ok=True)
        with open(self.records_path, "w", encoding="utf-8") as f:
            json.dump(self.records, f, indent=2, ensure_ascii=False)


def _sha1_file(path: str) -> str:
    import hashlib
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _now() -> str:
    import datetime
    return datetime.datetime.now().isoformat(timespec="seconds")


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------

def cli(argv):
    if len(argv) < 2:
        print(__doc__)
        return 0
    cmd = argv[1]

    if cmd == "inspect":
        p = argv[2]
        if p.lower().endswith(".utoc"):
            z = ZenContainer(p)
            print(z.probe())
        else:
            with PakFile(p) as pak:
                pak.parse()
                print(f"version={pak.info.version} entries={len(pak.entries)} encrypted={pak.info.encrypted}")
                for e in pak.entries[:50]:
                    print(f"  {e.offset:>12}  {e.size:>10}  {pak.COMPRESSION.get(e.method, '?'):>6}  {e.name}")
                if len(pak.entries) > 50:
                    print(f"  ... and {len(pak.entries) - 50} more")
        return 0

    if cmd == "extract":
        # pak.py extract <pak> <substring> <outdir>
        pak_path, needle, outdir = argv[2], argv[3], argv[4]
        with PakFile(pak_path) as pak:
            pak.parse()
            hits = [e for e in pak.entries if needle.lower() in e.name.lower()]
            if not hits:
                print(f"no entry matches '{needle}'")
                return 1
            for e in hits:
                out = os.path.join(outdir, e.name.replace("/", os.sep))
                pak.extract(e, out)
                print(f"extracted {e.name} -> {out} ({e.size} B)")
            return 0

    if cmd == "list-loose":
        layer = LooseLayer(argv[2])
        for r in layer.list():
            print(f"  {r['mount']}  ->  {r['path']}")
        return 0

    if cmd == "rollback":
        layer = LooseLayer(argv[2])
        n = layer.rollback_all()
        print(f"removed {n} loose override(s) — game files restored to stock")
        return 0

    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(cli(sys.argv))
