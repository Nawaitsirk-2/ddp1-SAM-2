"""Lembar jawaban & kertas soal ber-QR, pengenalan QR pada hasil scan,
penggantian nama otomatis (StudentName_NPM_CodeOfTeachingAssistant), dan
pengurutan dokumen ke folder tugas masing-masing mahasiswa.

Alur:
1. Asdos mengunggah file kertas soal (PDF/gambar) atau membuat lembar jawaban kosong;
   sistem menanamkan QR unik pengenal tiap mahasiswa ke dalam salinan kertas soal.
2. Mahasiswa mengerjakan kuis pada kertas soal tersebut.
3. Asdos memindai semua kertas soal (dengan ADF atau file satuan) lalu mengunggahnya.
   Sistem membaca QR tiap halaman, mengganti nama file menjadi:
       StudentName_NPM_CodeOfTeachingAssistant.pdf
   dan menyortirnya ke folder tugas untuk masing-masing mahasiswa:
       quiz_docs/<FolderTugas>/<FolderMahasiswa>/<StudentName>_<NPM>_<KodeAsdos>.pdf
4. Jika file tidak memuat QR sama sekali, nama file dicocokkan dengan NPM/username
   sebagai cadangan dan tetap diganti namanya serta disortir otomatis.
"""
import io
import os
import re
import zipfile
from dataclasses import dataclass, field

import numpy as np
import pymupdf
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils.crypto import constant_time_compare, salted_hmac

from accounts.models import User, log_activity

from . import qr
from .models import QuizDocument
from .naming import (
    assignment_folder_name,
    formatted_paper_filename,
    get_ta_code,
    qr_sheets_name,
    student_folder_name,
)

PREFIX = 'KD'
_SALT = 'kuis-digital.qr-lembar'

QR_POSITIONS = ('top_right', 'top_left', 'bottom_right', 'bottom_left', 'header_band')
STAMP_PAGE_MODES = ('all', 'first')


# ---------------------------------------------------------------- payload
def _sig(quiz_id, student_id):
    return salted_hmac(_SALT, f'{quiz_id}:{student_id}').hexdigest()[:8]


def make_payload(quiz_id, student_id):
    return f'{PREFIX}:{quiz_id}:{student_id}:{_sig(quiz_id, student_id)}'


def parse_payload(text):
    """Kembalikan (quiz_id, student_id) jika QR sah, selain itu None."""
    if not text:
        return None
    parts = text.strip().split(':')
    if len(parts) != 4 or parts[0] != PREFIX or not parts[1].isdigit() or not parts[2].isdigit():
        return None
    q, s = int(parts[1]), int(parts[2])
    return (q, s) if constant_time_compare(parts[3], _sig(q, s)) else None


# ---------------------------------------------------------------- lembar jawaban & kertas soal ber-QR
NAVY = (0x14 / 255, 0x2B / 255, 0x4F / 255)
RED = (0xE6 / 255, 0x39 / 255, 0x46 / 255)
GREY = (0.45, 0.50, 0.58)
LINE = (0.82, 0.86, 0.91)


def draw_qr(page, rect, text):
    """Gambar QR sebagai vektor (tajam saat dicetak) di dalam rect."""
    m = qr.encode(text)
    n = m.shape[0] + 8                                  # quiet zone 4 modul
    cell = min(rect.width, rect.height) / n
    shape = page.new_shape()
    shape.draw_rect(pymupdf.Rect(rect.x0, rect.y0, rect.x0 + cell * n, rect.y0 + cell * n))
    shape.finish(color=None, fill=(1, 1, 1))
    for y, row in enumerate(m):
        for x, v in enumerate(row):
            if v:
                x0, y0 = rect.x0 + (x + 4) * cell, rect.y0 + (y + 4) * cell
                shape.draw_rect(pymupdf.Rect(x0, y0, x0 + cell + 0.05, y0 + cell + 0.05))
    shape.finish(color=None, fill=(0, 0, 0))
    shape.commit()


def answer_sheet_pdf(quiz, students, pages_per_student=1, ta_user=None):
    doc = pymupdf.open()
    section = quiz.section
    for st in students:
        payload = make_payload(quiz.pk, st.pk)
        ta_code = get_ta_code(section, st, uploader=ta_user, fallback_user=quiz.created_by)
        for i in range(pages_per_student):
            page = doc.new_page(width=595, height=842)        # A4
            page.draw_rect(pymupdf.Rect(0, 0, 595, 6), color=None, fill=NAVY)
            page.draw_rect(pymupdf.Rect(0, 6, 595, 8), color=None, fill=RED)
            page.insert_text((40, 48), 'KUIS DIGITAL · LEMBAR JAWABAN', fontsize=9, color=RED, fontname='hebo')
            page.insert_text((40, 72), quiz.title[:60], fontsize=16, color=NAVY, fontname='hebo')
            page.insert_text((40, 92), f'{section.course.code} · {section.course.name} · Kelas {section.name}'[:80],
                             fontsize=9.5, color=GREY)
            page.insert_text((40, 106), f'{section.term[:45]} · Asdos: {ta_code}', fontsize=9.5, color=GREY)
            box = pymupdf.Rect(40, 118, 440, 168)
            page.draw_rect(box, color=LINE, width=0.8)
            page.insert_text((52, 138), 'Nama', fontsize=8, color=GREY)
            page.insert_text((52, 156), st.display_name[:40], fontsize=11, color=NAVY, fontname='hebo')
            page.insert_text((300, 138), 'NPM', fontsize=8, color=GREY)
            page.insert_text((300, 156), (st.npm_nip or '-')[:20], fontsize=11, color=NAVY, fontname='hebo')
            draw_qr(page, pymupdf.Rect(462, 30, 562, 130), payload)
            page.insert_text((462, 146), f'Halaman {i + 1} dari {pages_per_student}', fontsize=8, color=GREY)
            page.insert_text((462, 158), 'Jangan coret kode QR', fontsize=7, color=RED)
            y = 200
            while y < 800:
                page.draw_line((40, y), (555, y), color=LINE, width=0.6)
                y += 24
            page.insert_text((40, 826), f'Nilai maksimum: {quiz.max_score:g} · Dokumen ini dibuat otomatis oleh Kuis Digital.',
                             fontsize=7, color=GREY)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def _draw_header_band(page, width, header_h, quiz, student, ta_code, payload, page_no, total_pages):
    """Gambar pita header baru di atas kertas soal tanpa menimpa teks soal asli."""
    section = quiz.section
    page.draw_rect(pymupdf.Rect(0, 0, width, header_h), color=None, fill=(1, 1, 1))
    page.draw_rect(pymupdf.Rect(0, 0, width, 4), color=None, fill=NAVY)
    page.draw_rect(pymupdf.Rect(0, 4, width, 6), color=None, fill=RED)
    page.draw_line((0, header_h - 0.5), (width, header_h - 0.5), color=LINE, width=0.9)

    qr_size = min(header_h - 14.0, 84.0)
    qr_x0 = width - qr_size - 16.0
    qr_y0 = (header_h - qr_size) / 2.0 + 2.0
    draw_qr(page, pymupdf.Rect(qr_x0, qr_y0, qr_x0 + qr_size, qr_y0 + qr_size), payload)

    left_x = 18.0
    page.insert_text(
        (left_x, 24),
        f'{section.course.code} · Kelas {section.name} · {quiz.title}'[:68],
        fontsize=8.5, color=RED, fontname='hebo',
    )
    page.insert_text(
        (left_x, 44),
        student.display_name[:46],
        fontsize=12.5, color=NAVY, fontname='hebo',
    )
    npm = (student.npm_nip or student.username or '-')[:24]
    page.insert_text(
        (left_x, 60),
        f'NPM: {npm}   ·   Kode Asdos: {ta_code}',
        fontsize=9.0, color=NAVY,
    )
    page.insert_text(
        (left_x, 74),
        f'Halaman {page_no} dari {total_pages}   ·   Jangan coret kode QR',
        fontsize=7.5, color=GREY,
    )


def _draw_corner_badge(page, width, height, student, ta_code, payload, position):
    """Tempel lencana QR (latar putih + border tipis + identitas mahasiswa) di pojok kertas soal."""
    qr_size = min(88.0, max(62.0, min(width, height) * 0.145))
    pad = 4.5
    label_h = 22.0
    badge_w = qr_size + 2 * pad
    badge_h = qr_size + label_h + 2 * pad
    margin = 12.0

    if position == 'top_left':
        bx0, by0 = margin, margin
    elif position == 'bottom_left':
        bx0, by0 = margin, max(margin, height - badge_h - margin)
    elif position == 'bottom_right':
        bx0, by0 = max(margin, width - badge_w - margin), max(margin, height - badge_h - margin)
    else:  # top_right (default)
        bx0, by0 = max(margin, width - badge_w - margin), margin

    badge = pymupdf.Rect(bx0, by0, bx0 + badge_w, by0 + badge_h)
    page.draw_rect(badge, color=LINE, fill=(1, 1, 1), width=0.8)
    qr_rect = pymupdf.Rect(bx0 + pad, by0 + pad, bx0 + pad + qr_size, by0 + pad + qr_size)
    draw_qr(page, qr_rect, payload)

    npm = (student.npm_nip or student.username or '-')[:16]
    text_y1 = qr_rect.y1 + 9.0
    text_y2 = qr_rect.y1 + 18.0
    page.insert_text((bx0 + pad, text_y1), student.display_name[:20], fontsize=6.2, color=NAVY, fontname='hebo')
    page.insert_text((bx0 + pad, text_y2), f'{npm} · {ta_code}'[:24], fontsize=5.6, color=GREY)


def _append_student_question_paper(out_doc, src_doc, quiz, student, ta_user=None,
                                   position='top_right', stamp_pages='all'):
    """Tambahkan salinan kertas soal yang sudah ditanami QR untuk satu mahasiswa ke out_doc."""
    if position not in QR_POSITIONS:
        position = 'top_right'
    if stamp_pages not in STAMP_PAGE_MODES:
        stamp_pages = 'all'

    payload = make_payload(quiz.pk, student.pk)
    ta_code = get_ta_code(quiz.section, student, uploader=ta_user, fallback_user=quiz.created_by)
    total_pages = src_doc.page_count

    for idx in range(total_pages):
        src_rect = src_doc[idx].rect
        w, h = float(src_rect.width), float(src_rect.height)
        should_stamp = (stamp_pages == 'all') or (idx == 0)

        if should_stamp and position == 'header_band':
            header_h = max(84.0, min(98.0, w * 0.16))
            out_page = out_doc.new_page(width=w, height=h + header_h)
            out_page.show_pdf_page(pymupdf.Rect(0, header_h, w, h + header_h), src_doc, idx)
            _draw_header_band(out_page, w, header_h, quiz, student, ta_code, payload, idx + 1, total_pages)
        else:
            out_page = out_doc.new_page(width=w, height=h)
            out_page.show_pdf_page(pymupdf.Rect(0, 0, w, h), src_doc, idx)
            if should_stamp:
                _draw_corner_badge(out_page, w, h, student, ta_code, payload, position)


def question_paper_qr_pdf(quiz, source_bytes, source_filename, students, ta_user=None,
                          position='top_right', stamp_pages='all'):
    """Hasilkan satu PDF gabungan berisi kertas soal ber-QR untuk seluruh mahasiswa terpilih."""
    src_doc = open_upload_as_pdf(source_bytes, source_filename)
    out_doc = pymupdf.open()
    try:
        for st in students:
            _append_student_question_paper(
                out_doc, src_doc, quiz, st,
                ta_user=ta_user, position=position, stamp_pages=stamp_pages,
            )
        return out_doc.tobytes(garbage=3, deflate=True)
    finally:
        out_doc.close()
        src_doc.close()


def question_paper_qr_zip(quiz, source_bytes, source_filename, students, ta_user=None,
                          position='top_right', stamp_pages='all'):
    """Hasilkan arsip ZIP berisi kertas soal ber-QR terpisah per mahasiswa di folder:
    SubjectName_ClassName_NameOfQuiz_QRsheets/<StudentFolder>/<StudentName>_<NPM>_<TACode>.pdf."""
    src_doc = open_upload_as_pdf(source_bytes, source_filename)
    qr_dir = qr_sheets_name(quiz)
    buf = io.BytesIO()
    try:
        with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
            for st in students:
                per_student = pymupdf.open()
                try:
                    _append_student_question_paper(
                        per_student, src_doc, quiz, st,
                        ta_user=ta_user, position=position, stamp_pages=stamp_pages,
                    )
                    pdf_bytes = per_student.tobytes(garbage=3, deflate=True)
                finally:
                    per_student.close()
                stud_dir = student_folder_name(st)
                fname = formatted_paper_filename(quiz, st, uploader=ta_user, ext='.pdf')
                zf.writestr(f'{qr_dir}/{stud_dir}/{fname}', pdf_bytes)
        return buf.getvalue()
    finally:
        src_doc.close()


def export_sorted_papers_zip(quiz, documents):
    """Kemas seluruh dokumen unggahan kuis ke arsip ZIP dengan struktur folder:
    <FolderTugas>/<FolderMahasiswa>/<StudentName>_<NPM>_<KodeAsdos>.<ext>."""
    assign_dir = assignment_folder_name(quiz)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for doc in documents:
            if not doc.original_file:
                continue
            stud_dir = student_folder_name(doc.student)
            ext = os.path.splitext(doc.original_file.name)[1].lower() or '.pdf'
            fname = formatted_paper_filename(quiz, doc.student, uploader=doc.uploaded_by, ext=ext)
            with doc.original_file.open('rb') as fh:
                zf.writestr(f'{assign_dir}/{stud_dir}/{fname}', fh.read())
    return buf.getvalue()


# ---------------------------------------------------------------- pengenalan QR
def page_gray(page, dpi):
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, :pix.width]


def _qr_search_regions(gray):
    """Hasilkan potongan pojok & pita atas (lokal) lalu halaman penuh agar QR di kertas soal padat tetap cepat terbaca."""
    h, w = gray.shape
    cw, ch = max(1, int(w * 0.40)), max(1, int(h * 0.40))
    band_h = max(1, int(h * 0.28))
    return [
        gray[:ch, w - cw:],        # pojok kanan atas (default)
        gray[:ch, :cw],            # pojok kiri atas
        gray[h - ch:, w - cw:],    # pojok kanan bawah
        gray[h - ch:, :cw],        # pojok kiri bawah
        gray[:band_h, :],          # pita header atas
        gray,                      # seluruh halaman (cadangan)
    ]


def read_page_qr(page):
    """Teks QR pada halaman, atau None. Dicoba pada region lokal dulu lalu seluruh halaman pada dua resolusi."""
    for dpi in (150, 220):
        gray = page_gray(page, dpi)
        for region in _qr_search_regions(gray):
            text = qr.decode_gray(region)
            if text:
                return text
    return None


def open_upload_as_pdf(data, filename):
    ext = os.path.splitext(filename)[1].lower()
    if ext == '.pdf':
        return pymupdf.open('pdf', data)
    img = pymupdf.open(stream=data, filetype=ext.lstrip('.'))
    return pymupdf.open('pdf', img.convert_to_pdf())


# ---------------------------------------------------------------- pemisahan & pengurutan
@dataclass
class Segment:
    student: User
    parts: list = field(default_factory=list)       # (nama file, indeks halaman)


@dataclass
class SplitResult:
    segments: dict = field(default_factory=dict)    # student_id -> Segment
    unassigned: list = field(default_factory=list)  # (nama file, nomor halaman, alasan)
    by_filename: list = field(default_factory=list)
    pages_total: int = 0

    def add(self, student, filename, index):
        seg = self.segments.setdefault(student.pk, Segment(student))
        seg.parts.append((filename, index))


def _match_student_by_filename(filename, by_key):
    """Cocokkan nama file (NPM.pdf, username.pdf, atau Nama_NPM_KodeAsdos.pdf) ke mahasiswa."""
    stem = os.path.splitext(os.path.basename(filename))[0].strip().lower()
    if stem in by_key:
        return by_key[stem]
    tokens = [t for t in re.split(r'[\s_\-]+', stem) if t]
    for tok in tokens:
        if tok in by_key:
            return by_key[tok]
    return None


def split_uploads(quiz, files, ta_user=None):
    """files: daftar (nama, bytes). Mengembalikan (SplitResult, dict nama->pymupdf.Document)."""
    all_section_ids = set(User.objects.filter(enrollments__section=quiz.section).values_list('pk', flat=True))
    if ta_user is not None:
        from academics.access import ta_students
        qs = ta_students(ta_user, quiz.section)
    else:
        qs = User.objects.filter(enrollments__section=quiz.section)
    enrolled = {u.pk: u for u in qs}
    by_key = {}
    for u in enrolled.values():
        for key in (u.npm_nip, u.username):
            if key:
                by_key[key.lower()] = u
    res, opened = SplitResult(), {}
    for name, data in files:
        pdf = open_upload_as_pdf(data, name)
        opened[name] = pdf
        res.pages_total += pdf.page_count
        current, found_any, pending = None, False, []
        for i in range(pdf.page_count):
            info = parse_payload(read_page_qr(pdf[i]))
            if info:
                found_any = True
                q_id, s_id = info
                if q_id != quiz.pk:
                    res.unassigned.append((name, i + 1, 'QR milik kuis lain'))
                    current = None
                    continue
                if s_id not in enrolled:
                    reason = (
                        'Mahasiswa bukan bagian dari kelompok bimbingan Anda'
                        if s_id in all_section_ids
                        else 'Mahasiswa tidak terdaftar di kelas ini'
                    )
                    res.unassigned.append((name, i + 1, reason))
                    current = None
                    continue
                current = enrolled[s_id]
            if current:
                res.add(current, name, i)
            else:
                pending.append(i)
        if not found_any:
            student = _match_student_by_filename(name, by_key)
            if student:
                for i in range(pdf.page_count):
                    res.add(student, name, i)
                res.by_filename.append((name, student))
                continue
            res.unassigned.extend((name, i + 1, 'QR tidak ditemukan & nama file bukan NPM') for i in pending)
        else:
            res.unassigned.extend((name, i + 1, 'Halaman sebelum QR pertama') for i in pending)
    return res, opened


def build_segment_pdf(segment, opened):
    out = pymupdf.open()
    for name, index in segment.parts:
        out.insert_pdf(opened[name], from_page=index, to_page=index)
    data = out.tobytes(garbage=3, deflate=True)
    out.close()
    return data


@transaction.atomic
def apply_split(quiz, result, opened, user, replace=False):
    """Simpan hasil pemisahan sebagai QuizDocument yang sudah diganti namanya menjadi
    StudentName_NPM_CodeOfTeachingAssistant.pdf dan disortir ke folder tugas per mahasiswa."""
    summary = {'created': [], 'replaced': [], 'skipped': [], 'items': []}
    for seg in result.segments.values():
        data = build_segment_pdf(seg, opened)
        doc = QuizDocument.objects.filter(quiz=quiz, student=seg.student).first()
        if doc and not replace:
            summary['skipped'].append(seg.student)
            summary['items'].append({
                'student': seg.student,
                'document': doc,
                'status': 'skipped',
                'filename': doc.formatted_filename,
                'folder': doc.folder_path,
                'pages': len(seg.parts),
                'ta_code': doc.ta_code,
            })
            continue
        target_name = formatted_paper_filename(quiz, seg.student, uploader=user, ext='.pdf')
        f = ContentFile(data, name=target_name)
        if doc:
            doc.original_file.delete(save=False)
            doc.annotations.all().delete()             # anotasi lama tidak cocok lagi dengan file baru
            doc.uploaded_by = user
            doc.original_file = f
            doc.save()
            saved_doc = doc
            status = 'replaced'
            summary['replaced'].append(seg.student)
        else:
            saved_doc = QuizDocument.objects.create(
                quiz=quiz, student=seg.student, original_file=f, uploaded_by=user,
            )
            status = 'created'
            summary['created'].append(seg.student)
        summary['items'].append({
            'student': seg.student,
            'document': saved_doc,
            'status': status,
            'filename': saved_doc.formatted_filename,
            'folder': saved_doc.folder_path,
            'pages': len(seg.parts),
            'ta_code': saved_doc.ta_code,
        })
    log_activity(user, 'Impor scan', f'{quiz.title}: {len(summary["created"])} baru, '
                                     f'{len(summary["replaced"])} diganti, {len(summary["skipped"])} dilewati, '
                                     f'{len(result.unassigned)} halaman tak dikenali')
    return summary
