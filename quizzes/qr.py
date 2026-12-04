"""QR Code tanpa dependensi tambahan (hanya numpy, yang sudah terpasang bersama PyMuPDF).

Encoder: QR standar ISO/IEC 18004, versi 3 (29x29), koreksi galat M, mode byte.
Hasilnya bisa dibaca aplikasi pemindai QR mana pun.

Decoder: dirancang untuk QR yang kita cetak sendiri pada lembar jawaban (versi 3).
Mendeteksi tiga finder pattern, memetakan grid secara affine (mendukung halaman
terbalik/miring ringan hasil scan ADF), membaca format, dan memperbaiki galat dengan
Reed-Solomon (hingga 13 codeword rusak).
"""
import numpy as np

VERSION = 3
SIZE = 17 + 4 * VERSION          # 29 modul
DATA_CW, EC_CW = 44, 26          # versi 3-M: satu blok, 44 data + 26 ECC
TOTAL_CW = DATA_CW + EC_CW
ALIGN = (22, 22)
EC_BITS = {'L': 1, 'M': 0, 'Q': 3, 'H': 2}

# ---------------------------------------------------------------- GF(256)
EXP = [0] * 512
LOG = [0] * 256
_x = 1
for _i in range(255):
    EXP[_i] = _x
    LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    EXP[_i] = EXP[_i - 255]


class QRError(Exception):
    pass


def gmul(a, b):
    return 0 if a == 0 or b == 0 else EXP[LOG[a] + LOG[b]]


def gdiv(a, b):
    if b == 0:
        raise ZeroDivisionError
    return 0 if a == 0 else EXP[(LOG[a] + 255 - LOG[b]) % 255]


def gpow(x, p):
    return EXP[(LOG[x] * p) % 255]


def ginv(x):
    return EXP[255 - LOG[x]]


def p_scale(p, x):
    return [gmul(c, x) for c in p]


def p_add(p, q):
    r = [0] * max(len(p), len(q))
    for i, c in enumerate(p):
        r[i + len(r) - len(p)] = c
    for i, c in enumerate(q):
        r[i + len(r) - len(q)] ^= c
    return r


def p_mul(p, q):
    r = [0] * (len(p) + len(q) - 1)
    for j, b in enumerate(q):
        for i, a in enumerate(p):
            r[i + j] ^= gmul(a, b)
    return r


def p_eval(p, x):
    y = p[0]
    for c in p[1:]:
        y = gmul(y, x) ^ c
    return y


def p_div(dividend, divisor):
    out = list(dividend)
    for i in range(len(dividend) - len(divisor) + 1):
        coef = out[i]
        if coef:
            for j in range(1, len(divisor)):
                if divisor[j]:
                    out[i + j] ^= gmul(divisor[j], coef)
    sep = -(len(divisor) - 1)
    return out[:sep], out[sep:]


def rs_encode(data, nsym):
    gen = [1]
    for i in range(nsym):
        gen = p_mul(gen, [1, EXP[i]])
    _, rem = p_div(list(data) + [0] * nsym, gen)
    return rem


def rs_decode(msg, nsym):
    """Perbaiki codeword (data+ECC). Mengembalikan bagian data. Implementasi BM/Forney (fcr=0)."""
    msg = list(msg)
    synd = [0] + [p_eval(msg, EXP[i]) for i in range(nsym)]
    if max(synd) == 0:
        return msg[:-nsym]
    # Berlekamp-Massey
    err_loc, old_loc = [1], [1]
    for i in range(nsym):
        k = i + 1
        delta = synd[k]
        for j in range(1, len(err_loc)):
            delta ^= gmul(err_loc[-(j + 1)], synd[k - j])
        old_loc = old_loc + [0]
        if delta:
            if len(old_loc) > len(err_loc):
                new_loc = p_scale(old_loc, delta)
                old_loc = p_scale(err_loc, ginv(delta))
                err_loc = new_loc
            err_loc = p_add(err_loc, p_scale(old_loc, delta))
    while err_loc and err_loc[0] == 0:
        del err_loc[0]
    errs = len(err_loc) - 1
    if errs * 2 > nsym:
        raise QRError('Terlalu banyak galat.')
    # Chien search
    rev = err_loc[::-1]
    n = len(msg)
    err_pos = [n - 1 - i for i in range(n) if p_eval(rev, gpow(2, i)) == 0]
    if len(err_pos) != errs:
        raise QRError('Galat tidak dapat dilokalisasi.')
    # Forney
    coef_pos = [n - 1 - p for p in err_pos]
    e_loc = [1]
    for i in coef_pos:
        e_loc = p_mul(e_loc, p_add([1], [gpow(2, i), 0]))
    _, rem = p_div(p_mul(synd[::-1], e_loc), [1] + [0] * len(e_loc))
    err_eval = rem[::-1]
    X = [gpow(2, c) for c in coef_pos]
    for i, xi in enumerate(X):
        xi_inv = ginv(xi)
        denom = 1
        for j, xj in enumerate(X):
            if j != i:
                denom = gmul(denom, 1 ^ gmul(xi_inv, xj))
        y = gmul(xi, p_eval(err_eval[::-1], xi_inv))
        if denom == 0:
            raise QRError('Galat tidak dapat diperbaiki.')
        msg[err_pos[i]] ^= gdiv(y, denom)
    if max(p_eval(msg, EXP[i]) for i in range(nsym)):
        raise QRError('Data masih rusak.')
    return msg[:-nsym]


# ---------------------------------------------------------------- struktur simbol
def _function_mask():
    f = np.zeros((SIZE, SIZE), dtype=bool)
    for cx, cy in ((3, 3), (SIZE - 4, 3), (3, SIZE - 4)):
        f[max(cy - 4, 0):cy + 5, max(cx - 4, 0):cx + 5] = True
    f[6, :] = True
    f[:, 6] = True
    ax, ay = ALIGN
    f[ay - 2:ay + 3, ax - 2:ax + 3] = True
    f[8, :9] = True
    f[:9, 8] = True
    f[8, SIZE - 8:] = True
    f[SIZE - 8:, 8] = True
    return f


FUNC = _function_mask()


def _format_bits(ec, mask):
    data = (EC_BITS[ec] << 3) | mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    return ((data << 10) | rem) ^ 0x5412


FORMATS = {_format_bits(ec, m): (ec, m) for ec in EC_BITS for m in range(8)}


def _format_coords():
    """Dua salinan posisi 15 bit format, sebagai daftar (x, y) untuk bit 0..14."""
    a = [(8, i) for i in range(6)] + [(8, 7), (8, 8), (7, 8)] + [(14 - i, 8) for i in range(9, 15)]
    b = [(SIZE - 1 - i, 8) for i in range(8)] + [(8, SIZE - 15 + i) for i in range(8, 15)]
    return a, b


FMT_A, FMT_B = _format_coords()


def _mask_fn(m):
    return [
        lambda x, y: (x + y) % 2 == 0,
        lambda x, y: y % 2 == 0,
        lambda x, y: x % 3 == 0,
        lambda x, y: (x + y) % 3 == 0,
        lambda x, y: (x // 3 + y // 2) % 2 == 0,
        lambda x, y: x * y % 2 + x * y % 3 == 0,
        lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
        lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
    ][m]


def _zigzag():
    """Urutan modul data (x, y) sesuai standar."""
    order = []
    right = SIZE - 1
    while right >= 1:
        if right == 6:
            right = 5
        for vert in range(SIZE):
            for j in range(2):
                x = right - j
                upward = ((right + 1) & 2) == 0
                y = SIZE - 1 - vert if upward else vert
                if not FUNC[y, x]:
                    order.append((x, y))
        right -= 2
    return order


ZIGZAG = _zigzag()


def _draw_function(m):
    for i in range(SIZE):
        m[6, i] = m[i, 6] = (i % 2 == 0)
    for cx, cy in ((3, 3), (SIZE - 4, 3), (3, SIZE - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                if 0 <= x < SIZE and 0 <= y < SIZE:
                    m[y, x] = max(abs(dx), abs(dy)) not in (2, 4)
    ax, ay = ALIGN
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            m[ay + dy, ax + dx] = max(abs(dx), abs(dy)) != 1


def _penalty(m):
    score = 0
    for grid in (m, m.T):
        for row in grid:
            run, prev = 0, None
            for v in row:
                if v == prev:
                    run += 1
                else:
                    if run >= 5:
                        score += run - 2
                    run, prev = 1, v
            if run >= 5:
                score += run - 2
            s = ''.join('1' if v else '0' for v in row)
            score += 40 * (s.count('10111010000') + s.count('00001011101'))
    blocks = m[:-1, :-1] == m[1:, :-1]
    blocks &= m[:-1, :-1] == m[:-1, 1:]
    blocks &= m[:-1, :-1] == m[1:, 1:]
    score += 3 * int(blocks.sum())
    dark = int(m.sum()) * 100 // m.size
    score += 10 * (abs(dark - 50) // 5)
    return score


def encode(text):
    """Kembalikan matriks boolean 29x29 (True = hitam)."""
    data = text.encode('utf-8')
    if len(data) > DATA_CW - 2:
        raise QRError('Teks terlalu panjang untuk QR versi 3-M.')
    bits = [0, 1, 0, 0] + [(len(data) >> i) & 1 for i in range(7, -1, -1)]
    for b in data:
        bits += [(b >> i) & 1 for i in range(7, -1, -1)]
    bits += [0] * min(4, DATA_CW * 8 - len(bits))
    bits += [0] * (-len(bits) % 8)
    cw = [int(''.join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0xEC
    while len(cw) < DATA_CW:
        cw.append(pad)
        pad ^= 0xEC ^ 0x11
    cw += rs_encode(cw, EC_CW)
    stream = [(c >> i) & 1 for c in cw for i in range(7, -1, -1)]

    best, best_score = None, None
    for mask in range(8):
        m = np.zeros((SIZE, SIZE), dtype=bool)
        _draw_function(m)
        fn = _mask_fn(mask)
        for k, (x, y) in enumerate(ZIGZAG):
            bit = stream[k] if k < len(stream) else 0
            m[y, x] = bool(bit) ^ fn(x, y)
        fmt = _format_bits('M', mask)
        for i in range(15):
            v = bool((fmt >> i) & 1)
            for x, y in (FMT_A[i], FMT_B[i]):
                m[y, x] = v
        m[SIZE - 8, 8] = True   # modul gelap tetap
        sc = _penalty(m)
        if best_score is None or sc < best_score:
            best, best_score = m, sc
    return best


# ---------------------------------------------------------------- dekoder
def _read_matrix(m):
    """Baca teks dari matriks modul 29x29 (boolean)."""
    candidates = []
    for coords in (FMT_A, FMT_B):
        raw = sum(int(m[y, x]) << i for i, (x, y) in enumerate(coords))
        for code, info in FORMATS.items():
            candidates.append((bin(code ^ raw).count('1'), info))
    dist, (ec, mask) = min(candidates, key=lambda c: c[0])
    if dist > 3 or ec != 'M':
        raise QRError('Informasi format tidak terbaca.')
    fn = _mask_fn(mask)
    bits = [int(m[y, x]) ^ int(fn(x, y)) for x, y in ZIGZAG][:TOTAL_CW * 8]
    cw = [int(''.join(map(str, bits[i:i + 8])), 2) for i in range(0, TOTAL_CW * 8, 8)]
    data = rs_decode(cw, EC_CW)
    bits = [(c >> i) & 1 for c in data for i in range(7, -1, -1)]
    mode = int(''.join(map(str, bits[:4])), 2)
    if mode != 4:
        raise QRError('Mode data tidak didukung.')
    n = int(''.join(map(str, bits[4:12])), 2)
    if 12 + n * 8 > len(bits):
        raise QRError('Panjang data tidak valid.')
    out = bytes(int(''.join(map(str, bits[12 + i * 8:20 + i * 8])), 2) for i in range(n))
    return out.decode('utf-8', errors='strict')


def _otsu(gray):
    hist = np.bincount(gray.ravel(), minlength=256).astype(float)
    total = gray.size
    sum_all = np.dot(np.arange(256), hist)
    w_b = sum_b = 0.0
    best_t, best_v = 128, -1.0
    for t in range(256):
        w_b += hist[t]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += t * hist[t]
        m_b, m_f = sum_b / w_b, (sum_all - sum_b) / w_f
        v = w_b * w_f * (m_b - m_f) ** 2
        if v > best_v:
            best_v, best_t = v, t
    return best_t


def _runs(line):
    """Panjang run dan warnanya (True = gelap) untuk satu baris boolean."""
    change = np.flatnonzero(line[1:] != line[:-1]) + 1
    starts = np.concatenate(([0], change))
    lengths = np.diff(np.concatenate((starts, [line.size])))
    return starts, lengths, line[starts]


def _pattern_hits(starts, lengths, colors):
    """Indeks run tengah yang membentuk rasio 1:1:3:1:1 (gelap-terang-gelap-terang-gelap)."""
    n = lengths.size
    if n < 5:
        return []
    L = np.stack([lengths[i:n - 4 + i] for i in range(5)]).astype(float)
    dark0 = colors[:n - 4]
    total = L.sum(axis=0)
    u = total / 7.0
    ok = dark0 & (total >= 7)
    for k, mult in enumerate((1, 1, 3, 1, 1)):
        ok &= np.abs(L[k] - u * mult) < u * mult * 0.6 + 0.5
    idx = np.flatnonzero(ok)
    return [(int(i + 2), float(u[i])) for i in idx]


def _verify_vertical(dark, cx, cy):
    col = dark[:, cx]
    starts, lengths, colors = _runs(col)
    k = int(np.searchsorted(starts, cy, side='right') - 1)
    if k < 2 or k + 2 >= lengths.size or not colors[k]:
        return None
    L = lengths[k - 2:k + 3].astype(float)
    u = L.sum() / 7.0
    for v, mult in zip(L, (1, 1, 3, 1, 1)):
        if abs(v - u * mult) >= u * mult * 0.6 + 0.5:
            return None
    return starts[k] + lengths[k] / 2.0, u


def _find_finders(dark):
    h, w = dark.shape
    pts = []
    for y in range(0, h, 2):
        starts, lengths, colors = _runs(dark[y])
        for k, u in _pattern_hits(starts, lengths, colors):
            cx = starts[k] + lengths[k] / 2.0
            v = _verify_vertical(dark, int(cx), y)
            if v:
                cy, uv = v
                # verifikasi ulang horizontal pada baris tengah
                starts2, lengths2, colors2 = _runs(dark[int(cy)])
                k2 = int(np.searchsorted(starts2, cx, side='right') - 1)
                if 2 <= k2 < lengths2.size - 2 and colors2[k2]:
                    cx = starts2[k2] + lengths2[k2] / 2.0
                pts.append((cx, cy, (u + uv) / 2.0))
    clusters = []
    for x, y, u in pts:
        for c in clusters:
            if abs(c[0] / c[3] - x) < 3 * u and abs(c[1] / c[3] - y) < 3 * u:
                c[0] += x; c[1] += y; c[2] += u; c[3] += 1
                break
        else:
            clusters.append([x, y, u, 1])
    return sorted(((c[0] / c[3], c[1] / c[3], c[2] / c[3], c[3]) for c in clusters if c[3] >= 2),
                  key=lambda c: -c[3])[:12]


def _triples(finders):
    """Kandidat (TL, TR, BL) yang cocok dengan geometri QR versi 3 (jarak 22 modul)."""
    out = []
    n = len(finders)
    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                f = [np.array(finders[t][:2]) for t in (i, j, k)]
                us = [finders[t][2] for t in (i, j, k)]
                u = sum(us) / 3
                if max(us) > 1.6 * min(us):
                    continue
                d = {(a, b): np.linalg.norm(f[a] - f[b]) for a in range(3) for b in range(3) if a < b}
                (a, b), hyp = max(d.items(), key=lambda kv: kv[1])
                tl = 3 - a - b
                s1, s2 = d[tuple(sorted((tl, a)))], d[tuple(sorted((tl, b)))]
                if abs(s1 - s2) > 0.2 * max(s1, s2) or abs(hyp - np.hypot(s1, s2)) > 0.15 * hyp:
                    continue
                if abs((s1 + s2) / 2 / u - 22) > 4:
                    continue
                pa, pb, pt = f[a], f[b], f[tl]
                v1, v2 = pa - pt, pb - pt
                if v1[0] * v2[1] - v1[1] * v2[0] > 0:
                    tr, bl = pa, pb
                else:
                    tr, bl = pb, pa
                err = abs(s1 - s2) / max(s1, s2) + abs((s1 + s2) / 2 / u - 22) / 22
                out.append((err, pt, tr, bl))
    return [t[1:] for t in sorted(out, key=lambda t: t[0])]


def _sample(gray, thr, tl, tr, bl):
    ex = (tr - tl) / (SIZE - 7)
    ey = (bl - tl) / (SIZE - 7)
    h, w = gray.shape
    m = np.zeros((SIZE, SIZE), dtype=bool)
    for r in range(SIZE):
        for c in range(SIZE):
            p = tl + ex * (c - 3) + ey * (r - 3)
            x, y = int(round(p[0])), int(round(p[1]))
            if not (1 <= x < w - 1 and 1 <= y < h - 1):
                raise QRError('QR terpotong.')
            m[r, c] = gray[y - 1:y + 2, x - 1:x + 2].mean() < thr
    return m


def decode_gray(gray):
    """Cari dan baca QR versi 3 dalam citra grayscale (numpy uint8). None jika tidak ada."""
    gray = np.asarray(gray, dtype=np.uint8)
    base = _otsu(gray)
    for thr in (base, min(base + 25, 230), max(base - 25, 30)):
        dark = gray < thr
        finders = _find_finders(dark)
        if len(finders) < 3:
            continue
        for tl, tr, bl in _triples(finders)[:6]:
            try:
                return _read_matrix(_sample(gray, thr, tl, tr, bl))
            except (QRError, UnicodeDecodeError, ZeroDivisionError, IndexError, ValueError):
                continue
    return None
