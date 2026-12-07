"""Pembuat file Excel (.xlsx / OOXML) murni tanpa dependensi eksternal
untuk denah tempat duduk ujian.

Setiap ruang ujian mendapat 1 lembar kerja (worksheet) visual bergaya denah ruang:
- Kursi tersusun sesuai grid ular (serpentine) dan HANYA menampilkan roll number.
- Terdapat simbol PINTU, kotak AREA MEJA DOSEN, dan kotak judul RUANG KELAS / KAPASITAS.
- Lembar terakhir ('Daftar Asdos') memuat daftar referensi roll number mahasiswa bimbingan.
"""
import io
import re
import zipfile
from xml.sax.saxutils import escape

NS_MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
NS_REL_OFFICE = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
NS_REL_PKG = 'http://schemas.openxmlformats.org/package/2006/relationships'


def _col_letter(col_idx):
    """Konversi indeks kolom 1-based ke huruf Excel (1->A, 27->AA)."""
    out = []
    n = col_idx
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out.append(chr(65 + rem))
    return ''.join(reversed(out))


def _cell_ref(row, col):
    return f'{_col_letter(col)}{row}'


def _safe_sheet_name(name, used):
    cleaned = re.sub(r'[\\/*?:\[\]]+', '-', (name or 'Sheet').strip())[:31].strip() or 'Sheet'
    base = cleaned
    n = 2
    while cleaned.lower() in used:
        suffix = f' ({n})'
        cleaned = f'{base[:31 - len(suffix)]}{suffix}'
        n += 1
    used.add(cleaned.lower())
    return cleaned


# Style indices (selaras dengan _STYLES_XML di bawah)
STYLE_DEFAULT = 0
STYLE_CAPTION = 1         # keterangan kuis di atas denah
STYLE_CHAIR_OCC = 2       # kursi terisi: border tebal, isi abu muda, tebal tengah (ONLY roll number)
STYLE_CHAIR_EMPTY = 3     # kursi kosong: border tipis abu
STYLE_DESK = 4            # AREA MEJA DOSEN: border tebal, teks tebal wrap tengah
STYLE_DOOR = 5            # PINTU: teks kecil miring bawah
STYLE_ROOM_TITLE = 6      # RUANG KELAS ...: border kiri/kanan/atas tebal, font 14pt bold
STYLE_ROOM_CAP = 7        # KAPASITAS ...: border kiri/kanan/bawah tebal, font 13pt bold
STYLE_META = 8            # X / Y kursi terisi: muted italic centered
STYLE_TBL_HEAD = 9        # header tabel Daftar Asdos (navy + putih bold)
STYLE_TBL_CELL = 10       # sel data tabel biasa
STYLE_TBL_CENTER = 11     # sel data tabel rata tengah (No, Roll Number, Kursi)
STYLE_WALL_TOP = 12
STYLE_WALL_BOTTOM = 13
STYLE_WALL_LEFT = 14
STYLE_WALL_RIGHT = 15
STYLE_WALL_TL = 16
STYLE_WALL_TR = 17
STYLE_WALL_BL = 18
STYLE_WALL_BR = 19

_STYLES_XML = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="{NS_MAIN}">
  <fonts count="7">
    <font><sz val="11"/><name val="Calibri"/></font>
    <font><b/><sz val="10"/><color rgb="FF64748B"/><name val="Calibri"/></font>
    <font><b/><sz val="12"/><color rgb="FF111827"/><name val="Calibri"/></font>
    <font><b/><sz val="10"/><color rgb="FF111827"/><name val="Calibri"/></font>
    <font><b/><sz val="14"/><color rgb="FF111827"/><name val="Calibri"/></font>
    <font><i/><sz val="9"/><color rgb="FF64748B"/><name val="Calibri"/></font>
    <font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
  </fonts>
  <fills count="4">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF1F5F9"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF142B4F"/><bgColor indexed="64"/></patternFill></fill>
  </fills>
  <borders count="15">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="medium"><color rgb="FF111827"/></left>
      <right style="medium"><color rgb="FF111827"/></right>
      <top style="medium"><color rgb="FF111827"/></top>
      <bottom style="medium"><color rgb="FF111827"/></bottom>
      <diagonal/>
    </border>
    <border>
      <left style="thin"><color rgb="FFCBD5E1"/></left>
      <right style="thin"><color rgb="FFCBD5E1"/></right>
      <top style="thin"><color rgb="FFCBD5E1"/></top>
      <bottom style="thin"><color rgb="FFCBD5E1"/></bottom>
      <diagonal/>
    </border>
    <border>
      <left style="medium"><color rgb="FF111827"/></left>
      <right style="medium"><color rgb="FF111827"/></right>
      <top style="medium"><color rgb="FF111827"/></top>
      <bottom/>
      <diagonal/>
    </border>
    <border>
      <left style="medium"><color rgb="FF111827"/></left>
      <right style="medium"><color rgb="FF111827"/></right>
      <top/>
      <bottom style="medium"><color rgb="FF111827"/></bottom>
      <diagonal/>
    </border>
    <border>
      <left style="thin"><color rgb="FFCBD5E1"/></left>
      <right style="thin"><color rgb="FFCBD5E1"/></right>
      <top style="thin"><color rgb="FFCBD5E1"/></top>
      <bottom style="thin"><color rgb="FFCBD5E1"/></bottom>
      <diagonal/>
    </border>
    <border>
      <left/><right/>
      <top style="medium"><color rgb="FF111827"/></top>
      <bottom/><diagonal/>
    </border>
    <border>
      <left/><right/><top/>
      <bottom style="medium"><color rgb="FF111827"/></bottom>
      <diagonal/>
    </border>
    <border>
      <left style="medium"><color rgb="FF111827"/></left>
      <right/><top/><bottom/><diagonal/>
    </border>
    <border>
      <left/>
      <right style="medium"><color rgb="FF111827"/></right>
      <top/><bottom/><diagonal/>
    </border>
    <border>
      <left style="medium"><color rgb="FF111827"/></left>
      <right/>
      <top style="medium"><color rgb="FF111827"/></top>
      <bottom/><diagonal/>
    </border>
    <border>
      <left/>
      <right style="medium"><color rgb="FF111827"/></right>
      <top style="medium"><color rgb="FF111827"/></top>
      <bottom/><diagonal/>
    </border>
    <border>
      <left style="medium"><color rgb="FF111827"/></left>
      <right/><top/>
      <bottom style="medium"><color rgb="FF111827"/></bottom>
      <diagonal/>
    </border>
    <border>
      <left/>
      <right style="medium"><color rgb="FF111827"/></right>
      <top/>
      <bottom style="medium"><color rgb="FF111827"/></bottom>
      <diagonal/>
    </border>
    <border>
      <left style="dashed"><color rgb="FF111827"/></left>
      <right style="dashed"><color rgb="FF111827"/></right>
      <top style="dashed"><color rgb="FF111827"/></top>
      <bottom style="dashed"><color rgb="FF111827"/></bottom>
      <diagonal/>
    </border>
  </borders>
  <cellStyleXfs count="1">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
  </cellStyleXfs>
  <cellXfs count="20">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center"/>
    </xf>
    <xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center"/>
    </xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="2" xfId="0" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center"/>
    </xf>
    <xf numFmtId="0" fontId="3" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center" wrapText="1"/>
    </xf>
    <xf numFmtId="0" fontId="5" fillId="0" borderId="14" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center"/>
    </xf>
    <xf numFmtId="0" fontId="4" fillId="0" borderId="3" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center"/>
    </xf>
    <xf numFmtId="0" fontId="4" fillId="0" borderId="4" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center"/>
    </xf>
    <xf numFmtId="0" fontId="5" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center"/>
    </xf>
    <xf numFmtId="0" fontId="6" fillId="3" borderId="5" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center"/>
    </xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="5" xfId="0" applyBorder="1" applyAlignment="1">
      <alignment horizontal="left" vertical="center"/>
    </xf>
    <xf numFmtId="0" fontId="2" fillId="0" borderId="5" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center"/>
    </xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="6" xfId="0" applyBorder="1"/>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="7" xfId="0" applyBorder="1"/>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="8" xfId="0" applyBorder="1"/>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="9" xfId="0" applyBorder="1"/>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="10" xfId="0" applyBorder="1"/>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="11" xfId="0" applyBorder="1"/>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="12" xfId="0" applyBorder="1"/>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="13" xfId="0" applyBorder="1"/>
  </cellXfs>
  <cellStyles count="1">
    <cellStyle name="Normal" xfId="0" builtinId="0"/>
  </cellStyles>
</styleSheet>
'''


class _SheetBuilder:
    def __init__(self, show_gridlines=True):
        self.show_gridlines = show_gridlines
        self.cells = {}          # (row, col) -> (value, style_id, is_number)
        self.row_heights = {}    # row -> float pt
        self.col_widths = {}     # col -> float chars
        self.merges = []         # list of (r1, c1, r2, c2)

    def set_cell(self, row, col, value='', style=STYLE_DEFAULT, is_number=False):
        self.cells[(row, col)] = (value, style, is_number)

    def set_row_height(self, row, height):
        self.row_heights[row] = height

    def set_col_width(self, col, width):
        self.col_widths[col] = width

    def merge(self, r1, c1, r2, c2, style=None):
        if r1 == r2 and c1 == c2:
            return
        self.merges.append((r1, c1, r2, c2))
        if style is not None:
            for r in range(r1, r2 + 1):
                for c in range(c1, c2 + 1):
                    if (r, c) not in self.cells:
                        self.cells[(r, c)] = ('', style, False)

    def to_xml(self):
        parts = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            f'<worksheet xmlns="{NS_MAIN}">',
            '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>',
            f'<sheetViews><sheetView workbookViewId="0" showGridLines="{"1" if self.show_gridlines else "0"}"/></sheetViews>',
            '<sheetFormatPr defaultRowHeight="18"/>',
        ]
        if self.col_widths:
            parts.append('<cols>')
            for col in sorted(self.col_widths):
                w = self.col_widths[col]
                parts.append(f'<col min="{col}" max="{col}" width="{w:.2f}" customWidth="1"/>')
            parts.append('</cols>')

        rows_map = {}
        for (r, c), item in self.cells.items():
            rows_map.setdefault(r, {})[c] = item
        all_rows = sorted(set(rows_map.keys()) | set(self.row_heights.keys()))

        parts.append('<sheetData>')
        for r in all_rows:
            ht = self.row_heights.get(r)
            ht_attr = f' ht="{ht:.1f}" customHeight="1"' if ht is not None else ''
            parts.append(f'<row r="{r}"{ht_attr}>')
            for c in sorted(rows_map.get(r, {})):
                val, st, is_num = rows_map[r][c]
                ref = _cell_ref(r, c)
                if val == '' or val is None:
                    parts.append(f'<c r="{ref}" s="{st}"/>')
                elif is_num:
                    parts.append(f'<c r="{ref}" s="{st}"><v>{val}</v></c>')
                else:
                    parts.append(f'<c r="{ref}" s="{st}" t="inlineStr"><is><t>{escape(str(val))}</t></is></c>')
            parts.append('</row>')
        parts.append('</sheetData>')

        if self.merges:
            parts.append(f'<mergeCells count="{len(self.merges)}">')
            for r1, c1, r2, c2 in self.merges:
                parts.append(f'<mergeCell ref="{_cell_ref(r1, c1)}:{_cell_ref(r2, c2)}"/>')
            parts.append('</mergeCells>')

        parts.append('<pageMargins left="0.5" right="0.5" top="0.5" bottom="0.5" header="0.3" footer="0.3"/>')
        parts.append('<pageSetup orientation="portrait" fitToWidth="1" fitToHeight="1"/>')
        parts.append('</worksheet>')
        return ''.join(parts)


def _build_room_sheet(quiz, rg):
    """Bangun satu lembar Excel arsitektural untuk 1 ruang ujian (kursi HANYA memuat roll number)."""
    room = rg['room']
    section = quiz.section
    sb = _SheetBuilder(show_gridlines=False)

    # Struktur kolom:
    # Col 1 (A): margin luar
    # Col 2 (B): dinding kiri ruang
    # Col 3, 5, 7, ...: kolom kursi (2*c + 3)
    # Col 4, 6, 8, ...: lorong tipis antar kursi
    # Col last_wall = 2 * cols + 2: dinding kanan ruang
    wall_left = 2
    wall_right = 2 * room.cols + 2

    sb.set_col_width(1, 3.0)
    sb.set_col_width(wall_left, 3.0)
    for c_idx in range(room.cols):
        seat_col = 3 + 2 * c_idx
        sb.set_col_width(seat_col, 11.5)
        if c_idx < room.cols - 1:
            sb.set_col_width(seat_col + 1, 3.0)
    sb.set_col_width(wall_right, 3.0)

    # Baris 1: Keterangan kuis di atas ruang
    caption = f'{section.course.code} · Kelas {section.name} · {quiz.title} ({section.term})'
    sb.set_row_height(1, 22)
    sb.set_cell(1, wall_left, caption, STYLE_CAPTION)
    sb.merge(1, wall_left, 1, wall_right)

    # Baris 2: Dinding atas ruang (padding dalam)
    wall_top = 2
    sb.set_row_height(wall_top, 12)

    # Grid kursi: baris 3, 5, 7, ... (dipisah lorong baris tipis)
    cur_row = 3
    for r_idx, row_cells in enumerate(rg['rows']):
        sb.set_row_height(cur_row, 34)
        for c_idx, cell in enumerate(row_cells):
            seat_col = 3 + 2 * c_idx
            if cell['occupied']:
                sb.set_cell(cur_row, seat_col, cell['roll_number'], STYLE_CHAIR_OCC)
            else:
                sb.set_cell(cur_row, seat_col, '', STYLE_CHAIR_EMPTY)
        cur_row += 1
        sb.set_row_height(cur_row, 10)
        cur_row += 1

    # Baris depan ruang: PINTU (kiri bawah) & AREA MEJA DOSEN (kanan bawah)
    front_row = cur_row
    sb.set_row_height(front_row, 38)

    # Pintu di pojok kiri bawah
    door_c1 = 3
    door_c2 = min(5, wall_right - 3)
    sb.set_cell(front_row, door_c1, 'PINTU', STYLE_DOOR)
    sb.merge(front_row, door_c1, front_row, door_c2, style=STYLE_DOOR)

    # Area Meja Dosen di pojok kanan bawah (lebar 2 kolom kursi + lorong di antaranya)
    desk_c2 = wall_right - 1
    desk_c1 = max(door_c2 + 2, desk_c2 - 2)
    sb.set_cell(front_row, desk_c1, 'AREA MEJA\nDOSEN', STYLE_DESK)
    sb.merge(front_row, desk_c1, front_row, desk_c2, style=STYLE_DESK)

    # Baris dinding bawah ruang
    wall_bottom = front_row + 1
    sb.set_row_height(wall_bottom, 12)

    # Gambar bingkai dinding ruang (wall_top..wall_bottom, wall_left..wall_right)
    sb.set_cell(wall_top, wall_left, '', STYLE_WALL_TL)
    sb.set_cell(wall_top, wall_right, '', STYLE_WALL_TR)
    sb.set_cell(wall_bottom, wall_left, '', STYLE_WALL_BL)
    sb.set_cell(wall_bottom, wall_right, '', STYLE_WALL_BR)
    for col in range(wall_left + 1, wall_right):
        sb.set_cell(wall_top, col, '', STYLE_WALL_TOP)
        # Biarkan celah pintu terbuka tipis pada dinding bawah di posisi pintu
        if not (door_c1 <= col <= door_c2):
            sb.set_cell(wall_bottom, col, '', STYLE_WALL_BOTTOM)
    for r in range(wall_top + 1, wall_bottom):
        sb.set_cell(r, wall_left, '', STYLE_WALL_LEFT)
        sb.set_cell(r, wall_right, '', STYLE_WALL_RIGHT)

    # Jarak sebelum kotak judul ruang
    gap_row = wall_bottom + 1
    sb.set_row_height(gap_row, 12)

    # Kotak judul ruang & kapasitas di bawah denah
    title_c1 = wall_left + 1
    title_c2 = wall_right - 1
    title_row = gap_row + 1
    cap_row = title_row + 1
    meta_row = cap_row + 1

    sb.set_row_height(title_row, 28)
    sb.set_cell(title_row, title_c1, room.name.upper(), STYLE_ROOM_TITLE)
    sb.merge(title_row, title_c1, title_row, title_c2, style=STYLE_ROOM_TITLE)

    sb.set_row_height(cap_row, 26)
    sb.set_cell(cap_row, title_c1, f'KAPASITAS {room.capacity}', STYLE_ROOM_CAP)
    sb.merge(cap_row, title_c1, cap_row, title_c2, style=STYLE_ROOM_CAP)

    sb.set_row_height(meta_row, 20)
    sb.set_cell(meta_row, title_c1, f'Terisi: {rg["occupied_count"]} / {room.capacity} kursi', STYLE_META)
    sb.merge(meta_row, title_c1, meta_row, title_c2)

    return sb.to_xml()


def _build_roster_sheet(quiz, assignments):
    """Lembar referensi khusus Asisten Dosen: pemetaan Roll Number -> Mahasiswa -> Ruang & Kursi."""
    sb = _SheetBuilder(show_gridlines=True)
    widths = [6, 15, 28, 16, 22, 12, 14]
    for idx, w in enumerate(widths, start=1):
        sb.set_col_width(idx, w)

    sb.set_row_height(1, 24)
    title = f'Daftar Referensi Roll Number · {quiz.section.course.code} Kelas {quiz.section.name} · {quiz.title}'
    sb.set_cell(1, 1, title, STYLE_CAPTION)
    sb.merge(1, 1, 1, 7)

    headers = ['No', 'Roll Number', 'Nama Mahasiswa', 'NPM', 'Ruang Ujian', 'Kode Ruang', 'Nomor Kursi']
    sb.set_row_height(3, 24)
    for col, h in enumerate(headers, start=1):
        sb.set_cell(3, col, h, STYLE_TBL_HEAD)

    for idx, sa in enumerate(assignments, start=1):
        r = 3 + idx
        sb.set_row_height(r, 20)
        rn = (sa.student.roll_number or sa.student.username).upper()
        sb.set_cell(r, 1, idx, STYLE_TBL_CENTER, is_number=True)
        sb.set_cell(r, 2, rn, STYLE_TBL_CENTER)
        sb.set_cell(r, 3, sa.student.display_name, STYLE_TBL_CELL)
        sb.set_cell(r, 4, sa.student.npm_nip or '-', STYLE_TBL_CELL)
        sb.set_cell(r, 5, sa.room.name, STYLE_TBL_CELL)
        sb.set_cell(r, 6, sa.room.code, STYLE_TBL_CENTER)
        sb.set_cell(r, 7, sa.seat_number, STYLE_TBL_CENTER, is_number=True)

    return sb.to_xml()


def seating_floorplan_xlsx(quiz, room_grids, assignments=None):
    """Hasilkan file Excel (.xlsx) berisi 1 sheet denah per ruang ujian + 1 sheet Daftar Asdos."""
    sheets = []
    used_names = set()
    for rg in room_grids:
        tab_name = _safe_sheet_name(rg['room'].code, used_names)
        sheets.append((tab_name, _build_room_sheet(quiz, rg)))

    if assignments:
        tab_name = _safe_sheet_name('Daftar Asdos', used_names)
        sheets.append((tab_name, _build_roster_sheet(quiz, assignments)))

    ct_overrides = [
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    ]
    wb_sheets = []
    wb_rels = [
        f'<Relationship Id="rIdStyle" Type="{NS_REL_OFFICE}/styles" Target="styles.xml"/>',
    ]
    for idx, (name, _) in enumerate(sheets, start=1):
        ct_overrides.append(
            f'<Override PartName="/xl/worksheets/sheet{idx}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
        wb_sheets.append(f'<sheet name="{escape(name)}" sheetId="{idx}" r:id="rId{idx}"/>')
        wb_rels.append(
            f'<Relationship Id="rId{idx}" Type="{NS_REL_OFFICE}/worksheet" Target="worksheets/sheet{idx}.xml"/>'
        )

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        + ''.join(ct_overrides)
        + '</Types>'
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{NS_REL_PKG}">'
        f'<Relationship Id="rId1" Type="{NS_REL_OFFICE}/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<workbook xmlns="{NS_MAIN}" xmlns:r="{NS_REL_OFFICE}">'
        '<sheets>' + ''.join(wb_sheets) + '</sheets>'
        '</workbook>'
    )
    workbook_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{NS_REL_PKG}">'
        + ''.join(wb_rels)
        + '</Relationships>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('[Content_Types].xml', content_types)
        zf.writestr('_rels/.rels', root_rels)
        zf.writestr('xl/workbook.xml', workbook_xml)
        zf.writestr('xl/_rels/workbook.xml.rels', workbook_rels_xml)
        zf.writestr('xl/styles.xml', _STYLES_XML)
        for idx, (_, xml_body) in enumerate(sheets, start=1):
            zf.writestr(f'xl/worksheets/sheet{idx}.xml', xml_body)
    return buf.getvalue()
