"""Lembar jawaban ber-QR, pengenalan QR pada hasil scan, dan pemisahan dokumen otomatis.

Alur:
1. Asdos mengunduh lembar jawaban (PDF) — setiap halaman memuat QR unik per mahasiswa & kuis.
2. Mahasiswa mengerjakan kuis pada lembar tersebut.
3. Asdos memindai semua lembar sekaligus (mis. dengan ADF) menjadi satu/lebih PDF,
   lalu mengunggahnya di menu "Impor Scan". Sistem membaca QR tiap halaman dan
   memisahkan halaman menjadi dokumen per mahasiswa. Halaman tanpa QR ikut ke
   dokumen mahasiswa sebelumnya (lembar tambahan).
4. Jika file tidak memuat QR sama sekali, nama file dicocokkan dengan NPM/username
   (mis. 2606800001.pdf) sebagai cadangan.
"""
import os
from dataclasses import dataclass, field

import numpy as np
import pymupdf
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils.crypto import constant_time_compare, salted_hmac

from accounts.models import User, log_activity

from . import qr
from .models import QuizDocument

PREFIX = 'KD'
_SALT = 'kuis-digital.qr-lembar'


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


# ---------------------------------------------------------------- lembar jawaban
NAVY = (0x14 / 255, 0x2B / 255, 0x4F / 255)
RED = (0xE6 / 255, 0x39 / 255, 0x46 / 255)
GREY = (0.55, 0.6, 0.67)
LINE = (0.86, 0.89, 0.93)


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


def answer_sheet_pdf(quiz, students, pages_per_student=1):
    doc = pymupdf.open()
    section = quiz.section
    for st in students:
        payload = make_payload(quiz.pk, st.pk)
        for i in range(pages_per_student):
            page = doc.new_page(width=595, height=842)        # A4
            page.draw_rect(pymupdf.Rect(0, 0, 595, 6), color=None, fill=NAVY)
            page.draw_rect(pymupdf.Rect(0, 6, 595, 8), color=None, fill=RED)
            page.insert_text((40, 48), 'KUIS DIGITAL · LEMBAR JAWABAN', fontsize=9, color=RED, fontname='hebo')
            page.insert_text((40, 72), quiz.title[:60], fontsize=16, color=NAVY, fontname='hebo')
            page.insert_text((40, 92), f'{section.course.code} · {section.course.name} · Kelas {section.name}'[:80],
                             fontsize=9.5, color=GREY)
            page.insert_text((40, 106), section.term[:60], fontsize=9.5, color=GREY)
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


# ---------------------------------------------------------------- pengenalan QR
def page_gray(page, dpi):
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, :pix.width]


def read_page_qr(page):
    """Teks QR pada halaman, atau None. Dicoba pada dua resolusi."""
    for dpi in (150, 220):
        text = qr.decode_gray(page_gray(page, dpi))
        if text:
            return text
    return None


def open_upload_as_pdf(data, filename):
    ext = os.path.splitext(filename)[1].lower()
    if ext == '.pdf':
        return pymupdf.open('pdf', data)
    img = pymupdf.open(stream=data, filetype=ext.lstrip('.'))
    return pymupdf.open('pdf', img.convert_to_pdf())


# ---------------------------------------------------------------- pemisahan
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


def split_uploads(quiz, files, ta_user=None):
    """files: daftar (nama, bytes). Mengembalikan (SplitResult, dict nama->pymupdf.Document)."""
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
                    res.unassigned.append((name, i + 1, 'Mahasiswa tidak terdaftar di kelas ini'))
                    current = None
                    continue
                current = enrolled[s_id]
            if current:
                res.add(current, name, i)
            else:
                pending.append(i)
        if not found_any:
            stem = os.path.splitext(os.path.basename(name))[0].strip().lower()
            student = by_key.get(stem)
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
    """Simpan hasil pemisahan sebagai QuizDocument. Mengembalikan ringkasan."""
    summary = {'created': [], 'replaced': [], 'skipped': []}
    for seg in result.segments.values():
        data = build_segment_pdf(seg, opened)
        doc = QuizDocument.objects.filter(quiz=quiz, student=seg.student).first()
        if doc and not replace:
            summary['skipped'].append(seg.student)
            continue
        f = ContentFile(data, name='scan.pdf')
        if doc:
            doc.original_file.delete(save=False)
            doc.annotations.all().delete()             # anotasi lama tidak cocok lagi dengan file baru
            doc.original_file, doc.uploaded_by = f, user
            doc.save()
            summary['replaced'].append(seg.student)
        else:
            QuizDocument.objects.create(quiz=quiz, student=seg.student, original_file=f, uploaded_by=user)
            summary['created'].append(seg.student)
    log_activity(user, 'Impor scan', f'{quiz.title}: {len(summary["created"])} baru, '
                                     f'{len(summary["replaced"])} diganti, {len(summary["skipped"])} dilewati, '
                                     f'{len(result.unassigned)} halaman tak dikenali')
    return summary
