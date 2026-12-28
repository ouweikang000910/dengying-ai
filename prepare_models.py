"""Prepare verified CPU weights for source downloads and the bundled Windows ZIP."""
import hashlib
import os
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent / "models"
U2 = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx"
ZIP = "sam2.1_hiera_tiny_20260221.zip"
SAM = "https://huggingface.co/vietanhdev/segment-anything-2.1-onnx-models/resolve/main/" + ZIP
CHECKS = {
    "u2netp.onnx": "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8",
    ZIP: "c602cb3f6fd297312a415f885f0df3f0eef9fbb334b069c9d30e828f2ae7c69a",
    "sam21-encoder.onnx": "667384d1e686de6828b841ac8a24db0fafa2b3452494225f82eeedac56141230",
    "sam21-decoder.onnx": "c40f5aa7d37b681cd500481a85d44839fd81c93dce1e86271a2c866470d22105",
}

def valid(p):
    if not p.is_file():
        return False
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == CHECKS[p.name]

def require_valid(p):
    if not valid(p):
        raise ValueError(f"{p.name} 校验失败，请重新下载或使用含模型版。")

def fetch(url, dest):
    print("正在下载", dest.name, flush=True)
    with urlopen(url, timeout=90) as response, dest.open("wb") as out:
        while block := response.read(1024 * 1024):
            out.write(block)
            if out.tell() > 160_000_000:
                raise ValueError("下载文件大小异常")
    require_valid(dest)

def prepare():
    ROOT.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=ROOT) as tmp:
        target = ROOT / "u2netp.onnx"
        if not valid(target):
            pending = Path(tmp) / target.name
            fetch(U2, pending)
            os.replace(pending, target)
        if all(valid(ROOT / f"sam21-{part}.onnx") for part in ("encoder", "decoder")):
            return
        archive = ROOT / ZIP
        if not archive.exists():
            archive = Path(tmp) / ZIP
            fetch(SAM, archive)
        require_valid(archive)
        with ZipFile(archive) as source:
            for part in ("encoder", "decoder"):
                pending = Path(tmp) / f"sam21-{part}.onnx"
                with source.open(f"sam2.1_hiera_tiny.{part}.onnx") as src, pending.open("wb") as dst:
                    copyfileobj(src, dst)
                require_valid(pending)
                os.replace(pending, ROOT / pending.name)

if __name__ == "__main__":
    try:
        prepare()
    except Exception as exc:
        raise SystemExit(f"无法准备本地模型。{exc} 请参考 README.md 的手动安装方法。")
