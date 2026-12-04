"""Kompilator .po -> .mo ringan tanpa memerlukan GNU gettext di Windows."""
import ast
import pathlib
import struct


def compile_po(po_path, mo_path):
    entries = {}
    msgid = msgstr = mode = None

    def flush():
        if msgid is not None and msgstr is not None and (msgid or not entries):
            entries[msgid] = msgstr

    for raw in pathlib.Path(po_path).read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('msgid '):
            flush()
            msgid = ast.literal_eval(line[6:])
            msgstr = ''
            mode = 'id'
        elif line.startswith('msgstr '):
            msgstr = ast.literal_eval(line[7:])
            mode = 'str'
        elif line.startswith('"'):
            s = ast.literal_eval(line)
            if mode == 'id':
                msgid += s
            elif mode == 'str':
                msgstr += s
    flush()

    keys = sorted(entries.keys())
    offsets = []
    ids = b''
    strs = b''
    for k in keys:
        v = entries[k]
        if not v and k:
            continue
        kb, vb = k.encode('utf-8'), v.encode('utf-8')
        offsets.append((len(ids), len(kb), len(strs), len(vb)))
        ids += kb + b'\x00'
        strs += vb + b'\x00'

    n = len(offsets)
    keystart = 7 * 4 + 16 * n
    valstart = keystart + len(ids)
    k_tbl = b''.join(struct.pack('II', kl, keystart + ko) for ko, kl, _, _ in offsets)
    v_tbl = b''.join(struct.pack('II', vl, valstart + vo) for _, _, vo, vl in offsets)
    hdr = struct.pack('Iiiiiii', 0x950412DE, 0, n, 28, 28 + 8 * n, 0, 0)
    pathlib.Path(mo_path).write_bytes(hdr + k_tbl + v_tbl + ids + strs)
    print(f'Compiled {n} entries -> {mo_path}')


if __name__ == '__main__':
    base = pathlib.Path(__file__).resolve().parent
    compile_po(base / 'en/LC_MESSAGES/django.po', base / 'en/LC_MESSAGES/django.mo')
