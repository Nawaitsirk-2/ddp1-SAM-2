"""Pengolahan dokumen dengan PyMuPDF: render halaman dan 'flatten' anotasi ke PDF baru."""
import re

import pymupdf

CHECK = [(-0.5, 0.0), (-0.15, 0.5), (0.6, -0.6)]      # bentuk centang (satuan: lebar halaman)
CROSS = [[(-0.5, -0.5), (0.5, 0.5)], [(-0.5, 0.5), (0.5, -0.5)]]
MARK_SIZE = 0.025
TEXT_SIZE = 0.02
MAX_OBJECTS, MAX_POINTS, MAX_TEXT = 2000, 5000, 300
_COLOR = re.compile(r'^#[0-9a-fA-F]{6}$')


def open_as_pdf(document):
    """Buka file asli (PDF atau gambar) sebagai dokumen PDF di memori. File asli tidak diubah."""
    src = pymupdf.open(document.original_file.path)
    if src.is_pdf:
        return src
    return pymupdf.open('pdf', src.convert_to_pdf())


def page_count(document):
    with open_as_pdf(document) as pdf:
        return pdf.page_count


def render_page_png(document, index):
    with open_as_pdf(document) as pdf:
        if not 0 <= index < pdf.page_count:
            raise IndexError(index)
        page = pdf[index]
        zoom = max(1.0, min(2.0, 1600 / page.rect.width))
        return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes('png')


def _num(v, lo=0.0, hi=1.0):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        raise ValueError('Koordinat tidak valid.')
    return float(v)


def clean_objects(objs):
    """Validasi ketat data anotasi dari browser; kembalikan salinan yang bersih."""
    if not isinstance(objs, list) or len(objs) > MAX_OBJECTS:
        raise ValueError('Data anotasi tidak valid atau terlalu banyak.')
    out = []
    for o in objs:
        if not isinstance(o, dict):
            raise ValueError('Objek anotasi tidak valid.')
        t, c = o.get('t'), o.get('c', '#e11d48')
        if t not in ('pen', 'hl', 'check', 'cross', 'text') or not isinstance(c, str) or not _COLOR.match(c):
            raise ValueError('Jenis atau warna anotasi tidak valid.')
        if t in ('pen', 'hl'):
            pts = o.get('p')
            if not isinstance(pts, list) or not 1 <= len(pts) <= MAX_POINTS:
                raise ValueError('Goresan tidak valid.')
            clean = {'t': t, 'c': c, 'w': _num(o.get('w'), 0.0005, 0.1),
                     'p': [[_num(p[0]), _num(p[1])] for p in pts if isinstance(p, list) and len(p) == 2]}
            if len(clean['p']) != len(pts):
                raise ValueError('Titik goresan tidak valid.')
        elif t in ('check', 'cross'):
            clean = {'t': t, 'c': c, 'x': _num(o.get('x')), 'y': _num(o.get('y'))}
        else:
            s = o.get('s')
            if not isinstance(s, str) or not s.strip() or len(s) > MAX_TEXT:
                raise ValueError('Teks komentar tidak valid.')
            clean = {'t': 'text', 'c': c, 'x': _num(o.get('x')), 'y': _num(o.get('y')), 's': s}
        out.append(clean)
    return out


def _rgb(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))


def flatten(document, objects_by_page):
    """Hasilkan PDF baru berisi dokumen asli + koreksi. Mengembalikan bytes."""
    with open_as_pdf(document) as pdf:
        for index, objs in objects_by_page.items():
            if not 0 <= index < pdf.page_count:
                continue
            page = pdf[index]
            W, H = page.rect.width, page.rect.height
            for o in objs:
                col = _rgb(o['c'])
                if o['t'] in ('pen', 'hl'):
                    pts = [pymupdf.Point(x * W, y * H) for x, y in o['p']]
                    if len(pts) == 1:
                        pts.append(pymupdf.Point(pts[0].x + 0.1, pts[0].y))
                    shape = page.new_shape()
                    shape.draw_polyline(pts)
                    shape.finish(color=col, fill=None, width=o['w'] * W, closePath=False,
                                 stroke_opacity=0.35 if o['t'] == 'hl' else 1, lineCap=1, lineJoin=1)
                    shape.commit()
                elif o['t'] in ('check', 'cross'):
                    cx, cy, s = o['x'] * W, o['y'] * H, MARK_SIZE * W
                    lines = [CHECK] if o['t'] == 'check' else CROSS
                    shape = page.new_shape()
                    for line in lines:
                        shape.draw_polyline([pymupdf.Point(cx + dx * s, cy + dy * s) for dx, dy in line])
                    shape.finish(color=col, fill=None, width=0.004 * W, closePath=False, lineCap=1, lineJoin=1)
                    shape.commit()
                else:
                    page.insert_text(pymupdf.Point(o['x'] * W, o['y'] * H), o['s'],
                                     fontsize=TEXT_SIZE * W, color=col)
        return pdf.tobytes(garbage=3, deflate=True)
