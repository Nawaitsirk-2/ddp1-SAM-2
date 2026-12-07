"""Penamaan file dan pengurutan folder otomatis per tugas & mahasiswa.

Format nama file:
    StudentName_NPM_CodeOfTeachingAssistant.<ext>

Struktur folder di MEDIA_ROOT:
    quiz_docs/<AssignmentFolder>/<StudentFolder>/<StudentName>_<NPM>_<TACode>.<ext>
"""
import os
import re


def sanitize_segment(value, fallback='item', max_len=60):
    """Bersihkan teks agar aman untuk nama file/folder di Windows & POSIX."""
    text = (value or '').strip()
    # Ganti karakter non-alfanumerik (kecuali tanda hubung) dengan underscore.
    cleaned = re.sub(r'[^A-Za-z0-9\-]+', '_', text).strip('_')
    if not cleaned:
        cleaned = re.sub(r'[^A-Za-z0-9\-]+', '_', (fallback or 'item')).strip('_') or 'item'
    return cleaned[:max_len].rstrip('_') or 'item'


def sanitize_name(value, fallback='Student', max_len=45):
    """Gabungkan kata pada nama mahasiswa tanpa spasi/underscore (mis. AdrianPratamaWijaya)."""
    text = (value or '').strip()
    cleaned = re.sub(r'[^A-Za-z0-9\-]+', '', text)
    if not cleaned:
        cleaned = re.sub(r'[^A-Za-z0-9\-]+', '', (fallback or 'Student')) or 'Student'
    return cleaned[:max_len] or 'Student'


def resolve_ta_for_student(section, student, uploader=None, fallback_user=None):
    """Temukan asisten dosen pembimbing mahasiswa pada kelas ini."""
    from academics.models import Enrollment

    enrollment = (
        Enrollment.objects
        .filter(student=student, section=section)
        .select_related('ta_assignment__asdos')
        .first()
    )
    if enrollment and enrollment.ta_assignment and enrollment.ta_assignment.asdos:
        return enrollment.ta_assignment.asdos
    if uploader is not None:
        return uploader
    return fallback_user


def get_ta_code(section, student, uploader=None, fallback_user=None):
    """Kembalikan kode personal Asisten Dosen (ta_code, mis. BIO/APP;
    cadangan npm_nip lalu username) yang sudah disanitasi."""
    ta = resolve_ta_for_student(section, student, uploader=uploader, fallback_user=fallback_user)
    if ta is None:
        return 'TA'
    raw = (getattr(ta, 'ta_code', None) or '').strip().upper() or (ta.npm_nip or '').strip() or ta.username
    return sanitize_segment(raw, fallback='TA', max_len=30)


def assignment_folder_name(quiz):
    """Nama folder tugas untuk batch file: SubjectName_ClassName_NameofQuiz (mis. DDP_A_Kuis1)."""
    subject = sanitize_name(quiz.section.course.code, fallback='COURSE', max_len=20)
    class_name = sanitize_name(quiz.section.name, fallback='SEC', max_len=12)
    quiz_name = sanitize_name(quiz.title, fallback=f'Quiz{quiz.pk}', max_len=36)
    return f'{subject}_{class_name}_{quiz_name}'


def qr_sheets_name(quiz):
    """Nama file/folder untuk kertas kuis ber-QR: SubjectName_ClassName_NameOfQuiz_QRsheets."""
    return f'{assignment_folder_name(quiz)}_QRsheets'


def student_folder_name(student):
    """Nama folder masing-masing mahasiswa di dalam folder tugas."""
    name = sanitize_name(student.display_name, fallback=student.username, max_len=40)
    npm = sanitize_segment((student.npm_nip or '').strip() or student.username, fallback=str(student.pk), max_len=24)
    return f'{name}_{npm}'


def formatted_paper_filename(quiz, student, uploader=None, ext='.pdf'):
    """Format nama file: StudentName_NPM_CodeOfTeachingAssistant.<ext>."""
    student_name = sanitize_name(student.display_name, fallback=student.username, max_len=45)
    npm = sanitize_segment((student.npm_nip or '').strip() or student.username, fallback=str(student.pk), max_len=24)
    ta_code = get_ta_code(quiz.section, student, uploader=uploader, fallback_user=quiz.created_by)
    clean_ext = (ext or '.pdf').lower()
    if not clean_ext.startswith('.'):
        clean_ext = f'.{clean_ext}'
    return f'{student_name}_{npm}_{ta_code}{clean_ext}'


def sorted_document_relpath(quiz, student, uploader=None, filename='paper.pdf'):
    """Path relatif di MEDIA_ROOT: quiz_docs/<AssignmentFolder>/<StudentFolder>/<RenamedFile>."""
    ext = os.path.splitext(filename or '')[1].lower() or '.pdf'
    assign_dir = assignment_folder_name(quiz)
    stud_dir = student_folder_name(student)
    new_name = formatted_paper_filename(quiz, student, uploader=uploader, ext=ext)
    return f'quiz_docs/{assign_dir}/{stud_dir}/{new_name}'
