#!/opt/3d/venv/bin/python
"""Litofanía plana + caja de luz (marco y tapa) para imprimir en la Ender 3 V2 Neo.

  litofania.py litho FOTO -o litofania.stl [--mirror] [--preview prev.png]
  litofania.py marco -o marco.stl
  litofania.py tapa  -o tapa.stl

Medidas (mm):
  Litofanía 128 x 118, imagen útil 120 x 110, borde macizo de 4 mm, espesor 0,8 (blanco) a 3,0 (negro).
  Se imprime PARADA: X = ancho, Z = alto, Y = espesor (cara plana en y=0, hacia el espectador).
  Marco 133 x 123 x 28,5: frente con ventana 120 x 110, ranura de 3,6 mm abierta arriba para deslizar
  la litofanía, ceja trasera a 45° (sin soportes) y cámara de luz hasta la tapa (~20-22 mm a la tira LED).
  Se imprime con el frente apoyado en la cama.
  Tapa a presión 6,4 mm: pestaña de 2 mm + aro de encastre de 4,4 mm, con muesca para el cable USB.
"""
import argparse, sys
import numpy as np
import manifold3d as m3
import trimesh

# ------------------------------------------------------------------ medidas
LW, LH = 128.0, 118.0          # litofanía
BORDER = 4.0
TMIN, TMAX = 0.8, 3.0
RES = 0.2                      # mm por píxel de la imagen
FW, FH, FD = 133.0, 123.0, 28.5   # marco
FRONT = 2.0                    # espesor del frente
SLOT = TMAX + 0.6              # ranura (3 mm + 0,6 de juego)
WALL = (FW - (LW + 0.6)) / 2   # pared lateral = 2,2 mm
LIP = 1.6                      # ceja trasera (retiene la litofanía)
WIN_W, WIN_H = LW - 2 * BORDER, LH - 2 * BORDER   # ventana visible 120 x 110
COVER_FLANGE, COVER_PLUG = 2.0, 4.4
PLUG_CLEAR = 0.2
USB_W, USB_H = 12.0, 7.0


def box(x0, x1, y0, y1, z0, z1):
    return m3.Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def to_trimesh(man):
    mesh = man.to_mesh()
    return trimesh.Trimesh(vertices=np.asarray(mesh.vert_properties)[:, :3], faces=np.asarray(mesh.tri_verts), process=True)


# ------------------------------------------------------------------ litofanía
def heightmap(path, mirror=False, gamma=1.0):
    from PIL import Image, ImageOps
    im = Image.open(path)
    im = ImageOps.exif_transpose(im).convert("L")
    nx, nz = int(round(WIN_W / RES)), int(round(WIN_H / RES))
    # recorte centrado a la proporción 120:110 (sin deformar)
    target = WIN_W / WIN_H
    w, h = im.size
    if w / h > target:
        nw = int(h * target); im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else:
        nh = int(w / target); im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    im = ImageOps.autocontrast(im, cutoff=0.5).resize((nx, nz), Image.LANCZOS)
    if mirror:
        im = ImageOps.mirror(im)
    a = np.asarray(im, dtype=np.float64) / 255.0
    a = a ** gamma
    return TMAX - a * (TMAX - TMIN), im      # oscuro -> grueso


def litho_mesh(thick):
    """Malla estanca: cara plana en y=0, relieve hacia +y, borde macizo de TMAX."""
    nz, nx = thick.shape
    bx, bz = int(round(BORDER / RES)), int(round(BORDER / RES))
    T = np.full((nz + 2 * bz, nx + 2 * bx), TMAX)
    T[bz:bz + nz, bx:bx + nx] = thick
    rows, cols = T.shape
    xs = np.linspace(0, LW, cols)
    zs = np.linspace(LH, 0, rows)          # fila 0 = arriba de la foto
    X, Z = np.meshgrid(xs, zs)
    front = np.stack([X, np.zeros_like(X), Z], -1).reshape(-1, 3)
    back = np.stack([X, T, Z], -1).reshape(-1, 3)
    V = np.vstack([front, back])
    n = rows * cols
    idx = np.arange(n).reshape(rows, cols)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
    F = [np.stack([a, c, b], 1), np.stack([b, c, d], 1),                 # frente (normal -y)
         np.stack([a + n, b + n, c + n], 1), np.stack([b + n, d + n, c + n], 1)]   # relieve (normal +y)
    def side(ring):
        r0, r1 = ring[:-1], ring[1:]
        return [np.stack([r0, r1, r0 + n], 1), np.stack([r1, r1 + n, r0 + n], 1)]
    top, bottom = idx[0, :], idx[-1, ::-1]
    left, right = idx[::-1, 0], idx[:, -1]
    for ring in (top, right, bottom, left):
        F += side(ring)
    F = np.vstack(F)
    m = trimesh.Trimesh(V, F, process=True)
    m.fix_normals()
    return m


# ------------------------------------------------------------------ marco
def marco():
    # coordenadas: x ancho, y profundidad (frente en y=0), z alto. Se imprime con y=0 en la cama.
    outer = box(0, FW, 0, FD, 0, FH)
    cx0, cx1 = WALL, FW - WALL
    cz0, cz1 = WALL, FH - WALL
    wx0, wx1 = (FW - WIN_W) / 2, (FW + WIN_W) / 2
    wz0 = WALL + BORDER                             # la litofanía apoya en el piso interior (z = WALL)
    wz1 = wz0 + WIN_H
    cut = box(wx0, wx1, -1, FRONT + 0.01, wz0, wz1)                     # ventana del frente
    cut += box(cx0, cx1, FRONT, FRONT + SLOT, cz0, FH + 1)             # ranura abierta arriba
    y_lip = FRONT + SLOT
    # ceja trasera a 45°: el hueco se abre desde la ventana hasta la cámara en LIP + chaflán
    cham = (cx1 - cx0 - WIN_W) / 2
    for i in range(12):                                                # escalonado fino = chaflán sin soportes
        t0 = i / 12; t1 = (i + 1) / 12
        y0 = y_lip + LIP + cham * t0; y1 = y_lip + LIP + cham * t1
        g = cham * t1
        cut += box(wx0 - g, wx1 + g, y0 - 0.001, y1, max(cz0, wz0 - g), min(cz1, wz1 + g))
    cut += box(wx0, wx1, y_lip - 0.01, y_lip + LIP + 0.01, wz0, wz1)  # ventana de la ceja
    cut += box(cx0, cx1, y_lip + LIP + cham, FD + 1, cz0, cz1)       # cámara de luz
    return outer - cut


def tapa():
    # se imprime con la pestaña en la cama (z=0); el aro sube 4,4 mm y entra en el marco
    pw, ph = FW - 2 * WALL - 2 * PLUG_CLEAR, FH - 2 * WALL - 2 * PLUG_CLEAR
    ox, oz = WALL + PLUG_CLEAR, WALL + PLUG_CLEAR
    flange = box(0, FW, 0, FH, 0, COVER_FLANGE)
    ring = box(ox, ox + pw, oz, oz + ph, COVER_FLANGE - 0.01, COVER_FLANGE + COVER_PLUG) - \
        box(ox + 1.8, ox + pw - 1.8, oz + 1.8, oz + ph - 1.8, 0, 20)
    # resaltes de encastre (0,3 mm) en los laterales del aro
    bumps = m3.Manifold()
    for zc in (oz + ph * 0.3, oz + ph * 0.7):
        bumps += box(ox - 0.3, ox, zc - 6, zc + 6, COVER_FLANGE + 1.8, COVER_FLANGE + 3.2)
        bumps += box(ox + pw, ox + pw + 0.3, zc - 6, zc + 6, COVER_FLANGE + 1.8, COVER_FLANGE + 3.2)
    part = flange + ring + bumps
    # muesca para el cable USB (abajo, centrada) atravesando pestaña y aro
    part -= box(FW / 2 - USB_W / 2, FW / 2 + USB_W / 2, -1, oz + USB_H, -1, 20)
    # agarre para sacar la tapa (ranura arriba en la pestaña)
    part -= box(FW / 2 - 10, FW / 2 + 10, FH - 1.2, FH + 1, 1.0, 3)
    return part


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pieza", choices=["litho", "marco", "tapa"])
    ap.add_argument("foto", nargs="?")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--mirror", action="store_true")
    ap.add_argument("--gamma", type=float, default=1.0)
    ap.add_argument("--preview")
    a = ap.parse_args()
    if a.pieza == "litho":
        if not a.foto:
            sys.exit("falta la foto")
        th, im = heightmap(a.foto, a.mirror, a.gamma)
        m = litho_mesh(th)
        if a.preview:
            # simulación de luz de fondo: transmisión ~ exp(-k * espesor)
            from PIL import Image
            tr = np.exp(-1.6 * th); tr = (tr - tr.min()) / (tr.max() - tr.min())
            Image.fromarray((np.stack([tr * 255, tr * 225, tr * 170], -1)).astype(np.uint8)).save(a.preview)
    elif a.pieza == "marco":
        m = to_trimesh(marco())
    else:
        m = to_trimesh(tapa())
    m.export(a.out)
    ext = m.bounds[1] - m.bounds[0]
    print(f"{a.pieza}: {ext[0]:.1f} x {ext[1]:.1f} x {ext[2]:.1f} mm · estanca={m.is_watertight} · "
          f"volumen={m.volume / 1000:.1f} cm³ (~{m.volume / 1000 * 1.24:.0f} g PLA macizo) · triángulos={len(m.faces)}")


if __name__ == "__main__":
    main()


# ------------------------------------------------------------------ llavero (una pieza, para ver a contraluz/sol)
KEY_SIZE = 60.0       # marco exterior 60 x 60
KEY_RIM = 3.0         # ancho del marquito
KEY_RIM_T = 3.4       # espesor del marquito (más que la imagen: la protege)
KEY_TMIN, KEY_TMAX = 0.6, 2.2
KEY_RES = 0.12        # mm/píxel (boquilla 0,4: el detalle fino lo da la capa de 0,08-0,12)
KEY_RING_R, KEY_HOLE_R = 5.5, 2.3


def key_heightmap(path, gamma=0.85, sharpen=True, blur=0.0):
    from PIL import Image, ImageOps, ImageFilter
    im = ImageOps.exif_transpose(Image.open(path)).convert("L")
    w, h = im.size; s = min(w, h)
    im = im.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))   # cuadrado centrado
    n = int(round((KEY_SIZE - 2 * KEY_RIM) / KEY_RES))
    im = ImageOps.autocontrast(im, cutoff=1.0)
    im = im.resize((n, n), Image.LANCZOS)
    if sharpen:   # a este tamaño conviene realzar bordes (ojos, contorno del perro)
        im = im.filter(ImageFilter.UnsharpMask(radius=2, percent=90, threshold=2))
    if blur > 0:   # para imprimir ACOSTADO: suaviza el relieve y evita miles de islas diminutas
        im = im.filter(ImageFilter.GaussianBlur(blur / KEY_RES))
    a = (np.asarray(im, dtype=np.float64) / 255.0) ** gamma
    return KEY_TMAX - a * (KEY_TMAX - KEY_TMIN), im


def grid_mesh(T, w, h):
    """Malla estanca de una grilla de espesores T (fila 0 arriba): cara plana y=0, relieve +y."""
    rows, cols = T.shape
    X, Z = np.meshgrid(np.linspace(0, w, cols), np.linspace(h, 0, rows))
    V = np.vstack([np.stack([X, np.zeros_like(X), Z], -1).reshape(-1, 3), np.stack([X, T, Z], -1).reshape(-1, 3)])
    n = rows * cols; idx = np.arange(n).reshape(rows, cols)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
    F = [np.stack([a, c, b], 1), np.stack([b, c, d], 1), np.stack([a + n, b + n, c + n], 1), np.stack([b + n, d + n, c + n], 1)]
    for ring in (idx[0, :], idx[:, -1], idx[-1, ::-1], idx[::-1, 0]):
        r0, r1 = ring[:-1], ring[1:]
        F += [np.stack([r0, r1, r0 + n], 1), np.stack([r1, r1 + n, r0 + n], 1)]
    m = trimesh.Trimesh(V, np.vstack(F), process=True); m.fix_normals()
    return m


def llavero(path, gamma=0.85, acostado=False):
    th, im = key_heightmap(path, gamma, sharpen=not acostado, blur=0.25 if acostado else 0.0)
    nb = int(round(KEY_RIM / KEY_RES))
    T = np.full((th.shape[0] + 2 * nb, th.shape[1] + 2 * nb), KEY_RIM_T)
    T[nb:nb + th.shape[0], nb:nb + th.shape[1]] = th
    body = grid_mesh(T, KEY_SIZE, KEY_SIZE)
    body = m3.Manifold(m3.Mesh(vert_properties=np.asarray(body.vertices, np.float32), tri_verts=np.asarray(body.faces, np.uint32)))
    # esquinas redondeadas (r = 4 mm): intersección con un prisma de sección redondeada en el plano XZ
    cs = m3.CrossSection.square([KEY_SIZE, KEY_SIZE]).offset(-4, m3.JoinType.Round).offset(4, m3.JoinType.Round)
    prism = cs.extrude(KEY_RIM_T + 2).translate([0, 0, -1]).rotate([90, 0, 0]).translate([0, KEY_RIM_T + 1, 0])
    # rotate X+90: (x, y, z) -> (x, -z, y)  => la sección (x, y) queda en (x, z) y la extrusión en -y
    body = body ^ prism
    # argolla arriba al centro
    cyl = lambda r, h: m3.Manifold.cylinder(h, r, r, 48)
    ring = cyl(KEY_RING_R, KEY_RIM_T).rotate([-90, 0, 0]).translate([KEY_SIZE / 2, 0, KEY_SIZE + KEY_RING_R - 2.0])
    hole = cyl(KEY_HOLE_R, KEY_RIM_T + 2).rotate([-90, 0, 0]).translate([KEY_SIZE / 2, -1, KEY_SIZE + KEY_RING_R - 2.0])
    part = (body + ring) - hole
    return part, th
