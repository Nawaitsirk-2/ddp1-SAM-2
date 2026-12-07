"""Generator denah tempat duduk ujian (3 ruang ujian dummy, pola kursi ular/serpentine)
dan perender denah PDF cetak.

Aturan utama:
- Setiap kursi pada denah HANYA menampilkan nomor urut (roll number) mahasiswa.
- Penomoran kursi mengikuti pola ular mulai dari pojok kanan bawah (dekat Area Meja Dosen):
  baris paling bawah kanan->kiri (1..cols), baris berikutnya kiri->kanan, dst.
"""
import math
import random
import re

import pymupdf
from django.db import transaction

from accounts.models import User, log_activity

from .models import ExamRoom, SeatingAssignment

DEFAULT_EXAM_ROOMS = [
    ('A2.08', 'RUANG KELAS A2.08', 6, 5),   # Kapasitas 30 (sesuai contoh denah)
    ('A2.09', 'RUANG KELAS A2.09', 5, 4),   # Kapasitas 20
    ('A3.01', 'RUANG KELAS A3.01', 4, 4),   # Kapasitas 16
]


def ensure_default_exam_rooms():
    """Pastikan 3 ruang ujian dummy selalu tersedia di database."""
    rooms = []
    for code, name, rows, cols in DEFAULT_EXAM_ROOMS:
        room, _ = ExamRoom.objects.get_or_create(
            code=code,
            defaults={'name': name, 'rows': rows, 'cols': cols},
        )
        rooms.append(room)
    return list(ExamRoom.objects.all().order_by('code'))


def ensure_student_roll_numbers(students):
    """Pastikan setiap mahasiswa pada daftar memiliki roll_number unik (mis. R001)."""
    missing = [s for s in students if not (s.roll_number or '').strip()]
    if not missing:
        return
    existing = set(
        rn.upper()
        for rn in User.objects.exclude(roll_number__isnull=True).exclude(roll_number='').values_list('roll_number', flat=True)
    )
    max_num = 0
    for rn in existing:
        m = re.match(r'^R(\d+)$', rn)
        if m:
            max_num = max(max_num, int(m.group(1)))
    next_num = max_num + 1
    for st in missing:
        while f'R{next_num:03d}' in existing:
            next_num += 1
        code = f'R{next_num:03d}'
        st.roll_number = code
        st.save(update_fields=['roll_number'])
        existing.add(code)
        next_num += 1


def serpentine_grid(rows, cols):
    """Kembalikan matriks [rows][cols] nomor kursi (baris atas ke bawah, kolom kiri ke kanan)
    mengikuti pola ular mulai dari pojok kanan bawah (kursi 1)."""
    grid = [[0] * cols for _ in range(rows)]
    seat = 1
    for r_from_bottom in range(rows):
        r_idx = rows - 1 - r_from_bottom
        col_order = range(cols - 1, -1, -1) if (r_from_bottom % 2 == 0) else range(cols)
        for c_idx in col_order:
            grid[r_idx][c_idx] = seat
            seat += 1
    return grid


def _ordered_seat_slots(room, occupied_seats, spacing='adjacent'):
    """Daftar nomor kursi tersedia di `room`, mendukung jarak selang-seling (checkerboard)."""
    grid = serpentine_grid(room.rows, room.cols)
    if spacing != 'alternate':
        return [s for s in range(1, room.capacity + 1) if s not in occupied_seats]

    # Mode selang-seling: prioritaskan pola papan catur (r+c genap), lalu sisa kursi jika masih dibutuhkan.
    primary, secondary = [], []
    for r_from_bottom in range(room.rows):
        r_idx = room.rows - 1 - r_from_bottom
        col_order = range(room.cols - 1, -1, -1) if (r_from_bottom % 2 == 0) else range(room.cols)
        for c_idx in col_order:
            seat = grid[r_idx][c_idx]
            if seat in occupied_seats:
                continue
            if (r_idx + c_idx) % 2 == 0:
                primary.append(seat)
            else:
                secondary.append(seat)
    return primary + secondary


@transaction.atomic
def generate_seating(quiz, rooms, students, assigned_by,
                     order_mode='random', distribution='balanced', spacing='adjacent', rng=None):
    """Tetapkan kursi ujian untuk daftar `students` pada `rooms` terpilih.
    Hanya mengganti penempatan mahasiswa dalam `students` agar penugasan asdos lain tetap aman."""
    rooms = list(rooms)
    students = list(students)
    if not rooms:
        raise ValueError('Pilih minimal satu ruang ujian.')
    if not students:
        raise ValueError('Tidak ada mahasiswa bimbingan untuk ditempatkan.')

    ensure_student_roll_numbers(students)

    # Hapus penempatan lama milik mahasiswa dalam kelompok ini untuk kuis ini
    student_ids = [s.pk for s in students]
    SeatingAssignment.objects.filter(quiz=quiz, student_id__in=student_ids).delete()

    # Kursi yang sudah dipakai oleh mahasiswa lain (mis. dari kelompok asdos lain di kuis yang sama)
    taken_by_room = {}
    for room_id, seat_no in SeatingAssignment.objects.filter(quiz=quiz, room__in=rooms).values_list('room_id', 'seat_number'):
        taken_by_room.setdefault(room_id, set()).add(seat_no)

    slots_by_room = {
        r.pk: _ordered_seat_slots(r, taken_by_room.get(r.pk, set()), spacing=spacing)
        for r in rooms
    }
    total_free = sum(len(v) for v in slots_by_room.values())
    if total_free < len(students):
        raise ValueError(
            f'Kapasitas kursi tersedia ({total_free}) tidak mencukupi untuk {len(students)} mahasiswa. '
            'Pilih ruang tambahan.'
        )

    ordered = list(students)
    if order_mode == 'roll_asc':
        ordered.sort(key=lambda u: ((u.roll_number or '').upper(), u.npm_nip or '', u.username))
    else:
        gen = rng if rng is not None else random.Random()
        gen.shuffle(ordered)

    # Bagi mahasiswa ke ruang-ruang terpilih
    room_buckets = {r.pk: [] for r in rooms}
    if distribution == 'balanced' and len(rooms) > 1:
        # Round-robin merata ke semua ruang yang masih memiliki kursi kosong
        idx = 0
        for st in ordered:
            placed = False
            for _ in range(len(rooms)):
                r = rooms[idx % len(rooms)]
                idx += 1
                if len(room_buckets[r.pk]) < len(slots_by_room[r.pk]):
                    room_buckets[r.pk].append(st)
                    placed = True
                    break
            if not placed:
                raise ValueError('Kapasitas ruang tidak mencukupi.')
    else:
        # Isi ruang satu per satu secara berurutan
        r_idx = 0
        for st in ordered:
            while r_idx < len(rooms) and len(room_buckets[rooms[r_idx].pk]) >= len(slots_by_room[rooms[r_idx].pk]):
                r_idx += 1
            room_buckets[rooms[r_idx].pk].append(st)

    created = []
    for r in rooms:
        free_slots = slots_by_room[r.pk]
        for st, seat_no in zip(room_buckets[r.pk], free_slots):
            created.append(SeatingAssignment(
                quiz=quiz,
                room=r,
                student=st,
                seat_number=seat_no,
                assigned_by=assigned_by,
            ))
    SeatingAssignment.objects.bulk_create(created)

    room_codes = ', '.join(r.code for r in rooms if room_buckets[r.pk])
    log_activity(
        assigned_by,
        'Generate denah duduk',
        f'{quiz.title}: {len(created)} mahasiswa ditempatkan di ruang {room_codes}',
    )
    return created


def build_room_grids(quiz, rooms=None, highlight_student_id=None, only_student_ids=None):
    """Bangun data denah per ruang. Setiap kursi HANYA membawa roll_number (tanpa nama/NPM)."""
    qs = SeatingAssignment.objects.filter(quiz=quiz).select_related('room', 'student')
    if only_student_ids is not None:
        qs = qs.filter(student_id__in=only_student_ids)
    by_room = {}
    for sa in qs:
        by_room.setdefault(sa.room_id, {})[sa.seat_number] = sa

    if rooms is None:
        used_room_ids = list(by_room.keys())
        rooms = list(ExamRoom.objects.filter(pk__in=used_room_ids).order_by('code')) if used_room_ids else []
    else:
        rooms = list(rooms)

    result = []
    for room in rooms:
        seat_map = by_room.get(room.pk, {})
        raw_grid = serpentine_grid(room.rows, room.cols)
        rows_data = []
        for row in raw_grid:
            row_cells = []
            for seat_no in row:
                sa = seat_map.get(seat_no)
                roll_no = None
                is_mine = False
                if sa is not None:
                    roll_no = (sa.student.roll_number or sa.student.username).upper()
                    is_mine = (highlight_student_id is not None and sa.student_id == highlight_student_id)
                row_cells.append({
                    'seat_number': seat_no,
                    'roll_number': roll_no,
                    'occupied': sa is not None,
                    'is_mine': is_mine,
                })
            rows_data.append(row_cells)
        result.append({
            'room': room,
            'rows': rows_data,
            'occupied_count': len(seat_map),
        })
    return result


# ---------------------------------------------------------------- cetak PDF denah
BLACK = (0.05, 0.05, 0.05)
MUTED = (0.45, 0.48, 0.54)
EMPTY_BORDER = (0.76, 0.79, 0.84)
OCCUPIED_FILL = (0.96, 0.97, 1.0)


def _draw_double_door(page, x0, wall_y, door_w):
    """Gambar simbol pintu ganda melengkung pada sisi bawah ruang (sesuai referensi denah)."""
    # Hapus garis dinding di posisi pintu
    page.draw_line((x0, wall_y), (x0 + door_w, wall_y), color=(1, 1, 1), width=4.0)
    half = door_w / 2.0
    # Daun pintu kiri & kanan
    page.draw_line((x0, wall_y), (x0, wall_y - half), color=BLACK, width=1.4)
    page.draw_line((x0 + door_w, wall_y), (x0 + door_w, wall_y - half), color=BLACK, width=1.4)

    # Busur ayunan pintu kiri (dari atas ke tengah)
    left_pts = []
    for step in range(19):
        ang = math.radians(90 - step * 5)
        left_pts.append(pymupdf.Point(x0 + half * math.cos(ang), wall_y - half * math.sin(ang)))
    shape = page.new_shape()
    shape.draw_polyline(left_pts)
    shape.finish(color=BLACK, width=1.1, closePath=False)
    shape.commit()

    # Busur ayunan pintu kanan (dari atas ke tengah)
    right_pts = []
    for step in range(19):
        ang = math.radians(90 + step * 5)
        right_pts.append(pymupdf.Point(x0 + door_w + half * math.cos(ang), wall_y - half * math.sin(ang)))
    shape2 = page.new_shape()
    shape2.draw_polyline(right_pts)
    shape2.finish(color=BLACK, width=1.1, closePath=False)
    shape2.commit()


def seating_floorplan_pdf(quiz, room_grids):
    """Hasilkan PDF denah ruang ujian bergaya arsitektural (1 ruang per halaman A4).
    Kursi HANYA memuat nomor urut (roll number) mahasiswa."""
    doc = pymupdf.open()
    section = quiz.section

    for rg in room_grids:
        room = rg['room']
        page = doc.new_page(width=595, height=842)  # A4

        # Keterangan singkat kuis di atas bingkai
        caption = f'{section.course.code} · Kelas {section.name} · {quiz.title} ({section.term})'
        page.insert_textbox(
            pymupdf.Rect(44, 22, 551, 44),
            caption, fontsize=9.5, color=MUTED, fontname='hebo', align=pymupdf.TEXT_ALIGN_CENTER,
        )

        # Bingkai luar
        outer = pymupdf.Rect(44, 48, 551, 796)
        page.draw_rect(outer, color=BLACK, width=2.2)

        # Dinding ruang dalam
        inner = pymupdf.Rect(84, 82, 511, 646)
        page.draw_rect(inner, color=BLACK, width=1.9)

        # Grid kursi (hanya nomor urut / roll number di dalam kursi)
        grid_x0, grid_y0 = inner.x0 + 22, inner.y0 + 20
        grid_x1, grid_y1 = inner.x1 - 22, inner.y1 - 92
        grid_w, grid_h = grid_x1 - grid_x0, grid_y1 - grid_y0
        gap_x = 18.0
        gap_y = 18.0
        chair_w = min((grid_w - gap_x * max(0, room.cols - 1)) / room.cols, 62.0)
        chair_h = min((grid_h - gap_y * max(0, room.rows - 1)) / room.rows, 52.0)

        used_w = room.cols * chair_w + max(0, room.cols - 1) * gap_x
        used_h = room.rows * chair_h + max(0, room.rows - 1) * gap_y
        start_x = grid_x0 + (grid_w - used_w) / 2.0
        start_y = grid_y0 + (grid_h - used_h) / 2.0

        for r_idx, row in enumerate(rg['rows']):
            for c_idx, cell in enumerate(row):
                cx0 = start_x + c_idx * (chair_w + gap_x)
                cy0 = start_y + r_idx * (chair_h + gap_y)
                rect = pymupdf.Rect(cx0, cy0, cx0 + chair_w, cy0 + chair_h)
                if cell['occupied']:
                    page.draw_rect(rect, color=BLACK, fill=OCCUPIED_FILL, width=1.8)
                    text_rect = pymupdf.Rect(cx0, cy0 + (chair_h - 14) / 2.0, cx0 + chair_w, cy0 + chair_h)
                    page.insert_textbox(
                        text_rect, cell['roll_number'],
                        fontsize=12, color=BLACK, fontname='hebo', align=pymupdf.TEXT_ALIGN_CENTER,
                    )
                else:
                    page.draw_rect(rect, color=EMPTY_BORDER, fill=(1, 1, 1), width=1.2)

        # Area Meja Dosen (pojok kanan bawah di dalam ruang)
        desk_w = min(155.0, max(120.0, chair_w * 2 + gap_x))
        desk_h = 54.0
        desk_rect = pymupdf.Rect(inner.x1 - 22 - desk_w, inner.y1 - 18 - desk_h, inner.x1 - 22, inner.y1 - 18)
        page.draw_rect(desk_rect, color=BLACK, fill=(1, 1, 1), width=1.8)
        page.insert_textbox(
            pymupdf.Rect(desk_rect.x0, desk_rect.y0 + 11, desk_rect.x1, desk_rect.y1),
            'AREA MEJA\nDOSEN',
            fontsize=11.5, color=BLACK, fontname='hebo', align=pymupdf.TEXT_ALIGN_CENTER,
        )

        # Pintu ganda pada sisi kiri bawah dinding ruang
        _draw_double_door(page, inner.x0 + 20, inner.y1, 68.0)

        # Kotak judul ruang & kapasitas di bawah denah
        title_box = pymupdf.Rect(140, 666, 455, 768)
        page.draw_rect(title_box, color=BLACK, fill=(1, 1, 1), width=1.9)
        page.insert_textbox(
            pymupdf.Rect(title_box.x0, title_box.y0 + 22, title_box.x1, title_box.y0 + 54),
            room.name.upper(),
            fontsize=16, color=BLACK, fontname='hebo', align=pymupdf.TEXT_ALIGN_CENTER,
        )
        page.insert_textbox(
            pymupdf.Rect(title_box.x0, title_box.y0 + 56, title_box.x1, title_box.y0 + 88),
            f'KAPASITAS {room.capacity}',
            fontsize=15, color=BLACK, fontname='hebo', align=pymupdf.TEXT_ALIGN_CENTER,
        )

    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data
