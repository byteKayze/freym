"""Audit and copy only the exact binary tested immediately before this CI step."""
import hashlib
import json
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys
from ci_cargo import private_roots, path_variants


def pe_imports(data):
    def u16(p):
        return struct.unpack_from("<H", data, p)[0]

    def u32(p):
        return struct.unpack_from("<I", data, p)[0]

    if data[:2] != b"MZ" or len(data) < 64:
        raise ValueError("not a PE file")
    pe = u32(60)
    if data[pe:pe+4] != b"PE\0\0" or u16(pe+4) != 0x8664:
        raise ValueError("not Windows x64")
    sections = u16(pe+6)
    optional, optional_len = pe+24, u16(pe+20)
    if not 1 <= sections <= 96 or optional_len < 128 or u16(optional) != 0x20B or u16(optional+68) != 3:
        raise ValueError("not a PE32+ console executable")
    rva, size = u32(optional+120), u32(optional+124)
    table = []
    for i in range(sections):
        p = optional+optional_len+40*i
        virtual, raw_size, raw_offset = struct.unpack_from("<III", data, p+12)
        table.append((virtual, raw_size, raw_offset))

    def locate(addr, n):
        hits = [o+(addr-v) for v,s,o in table if v <= addr and addr-v+n <= s]
        if len(hits) != 1 or hits[0]+n > len(data):
            raise ValueError("invalid PE import RVA")
        return hits[0]

    names = []
    if not rva or size < 20:
        raise ValueError("missing PE import directory")
    for pos in range(0, min(size, 4096*20), 20):
        if pos+20 > size:
            break
        offset = locate(rva+pos, 20)
        desc = struct.unpack_from("<5I", data, offset)
        if not any(desc):
            return sorted(set(names))
        namepos = locate(desc[3], 1)
        end = data.find(b"\0", namepos, min(namepos+260, len(data)))
        if end < 0:
            raise ValueError("unterminated PE import DLL name")
        name = data[namepos:end].decode("ascii")
        if not re.fullmatch(r"[A-Za-z0-9._-]+",name):
            raise ValueError("unexpected PE import DLL name")
        names.append(name)
    raise ValueError("unterminated PE import directory")


def audit_private_paths(data, sysroot):
    folded = data.lower()
    prefixes = {"/workspace/scratch/", "/workspace/shared/", "/home/agent/"}
    for path, _ in private_roots(sysroot):
        prefixes.update(path_variants(path))
    for value in sorted(prefixes):
        if not value:
            continue
        for encoding in ("utf-8", "utf-16le"):
            needle = value.encode(encoding).lower()
            if needle in folded:
                raise ValueError("private build-path prefix found in executable")


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: ci_artifact.py BINARY NEW_OUTPUT_DIR")
    source = Path(sys.argv[1])
    out = Path(sys.argv[2])
    if not source.is_file() or source.stat().st_size > 32*1024*1024:
        raise ValueError("missing or unexpectedly large native artifact")
    data = source.read_bytes()
    sysroot = subprocess.check_output(["rustc", "--print", "sysroot"], text=True).strip()
    audit_private_paths(data, sysroot)
    dependencies = {}
    if sys.platform == "win32":
        filename = "freym-windows-x64.exe"
        imports = pe_imports(data)
        external_crt = [x for x in imports if x.lower().startswith(
            ("vcruntime", "msvcp", "msvcr1", "api-ms-win-crt-", "ucrtbase")
        )]
        if external_crt:
            raise ValueError("unexpected direct dynamic VC/UCRT imports: " + ", ".join(external_crt))
        dependencies["PE_direct_imports"] = imports
        dependencies["no_direct_dynamic_vc_ucrt_imports"] = True
    elif sys.platform.startswith("linux"):
        filename = "freym-linux-x64"
        if data[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<H",data,18)[0] != 62:
            raise ValueError("not little-endian Linux x64 ELF")
        require = subprocess.check_output(["readelf","-d",str(source)],text=True)
        version = subprocess.check_output(["readelf","--version-info",str(source)],text=True)
        glibc = re.findall(r"GLIBC_(\d+(?:\.\d+)+)",version)
        dependencies["direct_needed"] = sorted(set(re.findall(r"Shared library: \[([^\]]+)\]",require)))
        dependencies["max_glibc_symbol_version"] = max(glibc,key=lambda x:tuple(map(int,x.split(".")))) if glibc else None
    else:
        raise ValueError("only native Windows/Linux CI artifact supported")
    sha = hashlib.sha256(data).hexdigest()
    evidence = {
        "commit": subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
        "lock_sha256": hashlib.sha256(Path("Cargo.lock").read_bytes()).hexdigest(),
        "rustc": subprocess.check_output(["rustc","--version"],text=True).strip(),
        "native_host": {"os": platform.system(),"release": platform.release(),
                        "version": platform.version(),"architecture": platform.machine()},
        "filename": filename, "bytes": len(data), "sha256": sha,
        "private_build_prefix_scan": "PASS",
        "dependencies": dependencies,
    }
    out.mkdir(exist_ok=False)
    shutil.copy2(source,out/filename)
    if hashlib.sha256((out/filename).read_bytes()).hexdigest()!=sha:
        raise ValueError("artifact copy SHA mismatch")
    shutil.copyfile("LICENSE", out/"LICENSE")
    shutil.copytree("licenses", out/"licenses")
    (out/"native-evidence.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(evidence,indent=2))


if __name__ == "__main__":
    main()
