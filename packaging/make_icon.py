"""Generate assets/app-icon.png and assets/app.ico from app-icon.svg."""
from pathlib import Path
import struct
import sys
from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QRectF
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parent.parent / "assets"
svg_path = ROOT / "app-icon.svg"
app = QGuiApplication.instance() or QGuiApplication(sys.argv)
renderer = QSvgRenderer(QByteArray(svg_path.read_bytes()))
if not renderer.isValid():
    raise SystemExit("invalid SVG")

def render(size: int) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    painter = QPainter(image)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return image

render(1024).save(str(ROOT / "app-icon.png"))

sizes = [16, 24, 32, 48, 64, 128, 256]
blobs = []
for size in sizes:
    image = render(size)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    blobs.append((size, bytes(data)))

header = struct.pack("<HHH", 0, 1, len(blobs))
offset = 6 + 16 * len(blobs)
entries = b""
payload = b""
for size, data in blobs:
    width = 0 if size >= 256 else size
    height = 0 if size >= 256 else size
    entries += struct.pack("<BBBBHHII", width, height, 0, 0, 1, 32, len(data), offset)
    payload += data
    offset += len(data)
(ROOT / "app.ico").write_bytes(header + entries + payload)
print("wrote", ROOT / "app-icon.png", ROOT / "app.ico")
