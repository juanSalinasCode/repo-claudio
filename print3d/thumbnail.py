#!/usr/bin/env python3
"""Agrega la miniatura que muestra la pantalla de la Ender 3 V2 Neo (firmware de fábrica) a un G-code.

  thumbnail.py archivo.gcode imagen.png [--size 200]

Formato (el mismo que el script "Create V2Neo Thumbnail" para Cura, de Ken Huffman):
  ; jpg begin 200*200 <bytes> 3 197 500
  ; <base64 en líneas de 76 caracteres>
  ; jpg end
al principio del archivo. Si el G-code ya tenía una miniatura, la reemplaza.
"""
import argparse, base64, io, re, sys
from PIL import Image


def make_block(img_path, size=200):
    im = Image.open(img_path).convert("RGB")
    w, h = im.size; s = min(w, h)
    im = im.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s)).resize((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85, progressive=False, optimize=False)   # JPG baseline: el firmware no lee progresivos
    data = buf.getvalue()
    b64 = base64.b64encode(data).decode("ascii")
    x1 = int(size / 80) + 1
    lines = [f"; jpg begin {size}*{size} {len(data)} {x1} {size - x1} 500"]
    lines += ["; " + b64[i:i + 76] for i in range(0, len(b64), 76)]
    lines += ["; jpg end", ";", ""]
    return "\n".join(lines)


def add(gcode_path, img_path, size=200):
    txt = open(gcode_path, encoding="utf-8", errors="ignore").read()
    txt = re.sub(r"; jpg begin .*?; jpg end\n;\n\n?", "", txt, flags=re.S)     # quitar miniatura previa
    open(gcode_path, "w", encoding="utf-8").write(make_block(img_path, size) + txt)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gcode"); ap.add_argument("imagen"); ap.add_argument("--size", type=int, default=200)
    a = ap.parse_args()
    add(a.gcode, a.imagen, a.size)
    print("miniatura agregada ->", a.gcode)
