"""Explicit Windows x64 download, pinned SHA-256 for archive and model."""

import argparse
import shutil
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from tracebench.runtime import DIGEST, LOCAL, WEIGHT, digest

BINARY = "llama-b13265-bin-win-vulkan-x64.zip"
ARCHIVE_SHA = "32cf3e7bfbfc668e908e11458a8f11dc3e00a271dda0840c1ca58402b94d4bca"
REV = "a06e946bb6b655725eafa393f4a9745d460374c9"


def fetch(name, url, expected):
    dest = LOCAL / name
    if dest.is_file() and digest(dest) == expected:
        return dest
    print("Downloading", name, flush=True)
    tmp = dest.with_suffix(".part")
    with urlopen(url, timeout=120) as stream, tmp.open("wb") as out:
        shutil.copyfileobj(stream, out, 1024**2)
    if digest(tmp) != expected:
        raise ValueError(f"SHA-256 mismatch: {name}")
    tmp.replace(dest)
    return dest


def extract(package, folder):
    folder.mkdir(parents=True, exist_ok=True)
    with ZipFile(package) as archive:
        for member in archive.infolist():
            name = Path(member.filename).name
            if name == "llama-server.exe" or name.endswith(".dll"):
                with archive.open(member) as source, (folder / name).open("wb") as out:
                    shutil.copyfileobj(source, out)
    if not (folder / "llama-server.exe").is_file():
        raise ValueError("Missing server")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mirror",
        action="store_true",
        help="Use ModelScope for the same verified weight",
    )
    args = parser.parse_args()
    LOCAL.mkdir(parents=True, exist_ok=True)
    package = fetch(
        BINARY,
        f"https://github.com/ggml-org/llama.cpp/releases/download/b13265/{BINARY}",
        ARCHIVE_SHA,
    )
    extract(package, LOCAL / "llama")
    base = (
        "https://www.modelscope.cn/models/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/master/"
        if args.mirror
        else f"https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/{REV}/"
    )
    fetch(WEIGHT, base + WEIGHT, DIGEST)
    print("Model and archive verified. Run start-agent.cmd")


if __name__ == "__main__":
    main()
