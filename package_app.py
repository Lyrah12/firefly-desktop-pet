"""Build one portable Windows executable from the shipped animation atlases."""
from pathlib import Path
import os
import struct
from releases import VERSION
import subprocess
import sys

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage
from motion import ATLAS, ROOT


def make_icon(path):
    icon = QImage(str(ROOT/"gestures.png")).copy(1183, 692, 320, 320)
    if icon.isNull():
        raise RuntimeError("Missing icon cell")
    sizes = (16, 24, 32, 48, 64, 128, 256)
    index = bytearray(struct.pack("<HHH",0,1,len(sizes)))
    payload = bytearray()
    for size in sizes:
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        if not icon.scaledToWidth(size, Qt.TransformationMode.SmoothTransformation).save(buf,"PNG"):
            raise RuntimeError("Icon encoding failed")
        png = bytes(buf.data())
        index.extend(struct.pack("<BBBBHHII",size%256,size%256,0,0,1,32,len(png),
                                 6+16*len(sizes)+len(payload)))
        payload.extend(png)
    path.write_bytes(index+payload)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--versioned",action="store_true",help="Keep the existing Firefly.exe alongside the new build")
    parser.add_argument("--iscc",type=Path,help="Also build a Windows installer using this Inno Setup compiler")
    args = parser.parse_args()
    if args.iscc:
        args.versioned = True
    name = f"Firefly-{VERSION}" if args.versioned else "Firefly"
    os.chdir(Path(__file__).resolve().parent)
    os.environ["PYINSTALLER_CONFIG_DIR"] = str(Path("build/cache").resolve())
    icon = Path("assets/Firefly.ico").resolve()
    make_icon(icon)
    command = [sys.executable, "-m", "PyInstaller", "--onefile", "--windowed", "--noconfirm",
               "--name", name, "--icon", str(icon), "--specpath", "build",
               "--add-data", f"{icon.resolve()}:assets", "--log-level", "WARN", "--noupx"]
    from voices import CATALOG,FOLDER,levels
    command.extend(["--add-data",f"{FOLDER.parent/'voices.json'}:assets"])
    for index in CATALOG:
        levels(index)
        command.extend(["--add-data",f"{FOLDER/str(index)}.wav:assets/voices"])
    from soundscape import ambience_file
    for kind in (1,2):
        path=ambience_file(Path("build").resolve(),kind)
        command.extend(["--add-data", f"{path}:assets"])
    for key in ATLAS:
        command.extend(["--add-data", f"{ROOT/key}.png:assets/concepts"])
    subprocess.run(command+["firefly_pet.py"], check=True)
    if args.iscc:
        subprocess.run([str(args.iscc.resolve()),f"/DVersion={VERSION}","installer.iss"],check=True)
