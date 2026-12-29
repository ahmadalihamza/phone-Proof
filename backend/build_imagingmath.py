"""Temporary Linux backport for GHSA-rr9w-vmjp-9cg9. Keep the real package version."""
import hashlib
from pathlib import Path
import subprocess
import sysconfig
import tarfile
from urllib.request import urlopen


def checked(data, expected):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Unexpected Pillow source. Review before building.")
    return data


def prepare():
    archive = Path("pillow.tar.gz")
    with urlopen("https://files.pythonhosted.org/packages/ce/a4/9cc30690a394a8305e8be4c9036aa16d0dfddadd09079860b582f562496d/pillow-13.0.0.tar.gz", timeout=90) as response:
        archive.write_bytes(checked(response.read(), "cdcd1ba258178f7356d74170c9a81ba4eab6a5d55748bc402a5a2a6fe6be3510"))
    with tarfile.open(archive) as source:
        source.extractall(filter="data")
    src = Path("pillow-13.0.0/src/_imagingmath.c")
    with urlopen("https://raw.githubusercontent.com/python-pillow/Pillow/f1d7ae17507a9131ee5f7599dd045a6ef4d40e08/src/_imagingmath.c", timeout=30) as response:
        upstream = checked(response.read(), "f0a2b2b6be3127f25d3e03abcbfc6d0fe91832d81a6ca02a19d71e7c19e00d2a")
    # Only the DIV/MOD macro hunk. The upstream branch also has unrelated changes.
    lines = src.read_bytes().splitlines(keepends=True)
    lines[85:90] = upstream.splitlines(keepends=True)[85:92]
    src.write_bytes(checked(b"".join(lines), "d697d3af7939a965bd9d1d8778b4e5a65d9393cbaa9b74f8146e1f6a3de7d1dc"))
    return src


if __name__ == "__main__":
    src = prepare()
    target = Path("unpacked/pillow-13.0.0/PIL") / ("_imagingmath" + sysconfig.get_config_var("EXT_SUFFIX"))
    if not target.is_file():
        raise RuntimeError("Unexpected wheel layout")
    subprocess.run(["cc", "-shared", "-fPIC", "-O2", "-fstack-protector-strong",
                    "-I" + sysconfig.get_path("include"), str(src), "-lm", "-o", str(target)], check=True)
