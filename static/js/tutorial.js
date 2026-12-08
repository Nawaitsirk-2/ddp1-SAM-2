/* ==========================================================================
   Kuis Digital — Tutorial Interaktif Asisten Dosen (Langkah 1–7)
   ========================================================================== */
(() => {
  const urlsEl = document.getElementById('taTutorialUrls');
  if (!urlsEl) return;

  let URLS = {};
  try {
    URLS = JSON.parse(urlsEl.textContent || '{}');
  } catch (_) {
    return;
  }

  const STORAGE_KEY = 'kuis_ta_tutorial_v1';
  const TOTAL_MAJOR = 7;

  // Definisi langkah terurut; pengguna bisa maju, mundur, atau melompat ke langkah 1..7.
  const STEPS = [
    {
      id: 'intro-sidebar',
      major: 0,
      badge: 'Pengantar · Navigasi Awal',
      pageKey: 'profile',
      selector: '#navTaClasses',
      sidebarTarget: true,
      title: 'Mulai dari Menu "Kelas yang Diampu"',
      body:
        '<p>Selamat datang di panduan Asisten Dosen. Semua pengelolaan kuis dimulai dari menu <strong>Kelas yang Diampu</strong> di bilah samping kiri.</p>' +
        '<div class="tutorial-hint"><i class="bi bi-cursor me-1"></i>Klik menu "Kelas yang Diampu" atau tekan Lanjut untuk membuka daftar kelas Anda.</div>',
      advanceOnClickSelector: '#navTaClasses',
    },
    {
      id: 'pick-class',
      major: 0,
      badge: 'Pengantar · Daftar Kelas',
      pageKey: 'ta_classes',
      selector: '[data-tour="manage-class-btn"]',
      title: 'Buka Menu "Kelola Kelas"',
      body:
        '<p>Di halaman <strong>Kelas yang Diampu</strong>, setiap kartu menampilkan mata kuliah, jumlah mahasiswa, jumlah kuis, dan lembar yang belum dinilai.</p>' +
        '<div class="tutorial-hint"><i class="bi bi-arrow-right-circle me-1"></i>Klik tombol <strong>Kelola Kelas</strong> untuk masuk ke Langkah 1.</div>',
      advanceOnClickSelector: '[data-tour="manage-class-btn"]',
    },
    {
      id: 'step-1-section-quizzes',
      major: 1,
      badge: 'Langkah 1 dari 7 · Isi UI Kelola Kelas',
      pageKey: 'section_detail',
      selector: '[data-tour="section-quiz-table"]',
      title: '1. Mengenal UI Menu Kelola Kelas (Daftar Kuis)',
      body:
        '<p>Saat membuka <strong>Kelola Kelas</strong>, Anda akan melihat panel <strong>Daftar Kuis</strong> beserta ringkasan progres (diunggah, dinilai, terbit).</p>' +
        '<ul>' +
        '<li><strong>Persiapan</strong>: membuat denah duduk, kertas kuis ber-QR, dan rubrik.</li>' +
        '<li><strong>Statistik</strong>: melihat distribusi nilai & ekspor CSV.</li>' +
        '<li><strong>Koreksi</strong>: mengunggah lembar jawaban, memberi anotasi, nilai, dan publikasi.</li>' +
        '</ul>',
    },
    {
      id: 'step-1-section-roster',
      major: 1,
      badge: 'Langkah 1 dari 7 · Isi UI Kelola Kelas',
      pageKey: 'section_detail',
      selector: '[data-tour="section-roster"]',
      title: '1b. Daftar Asdos & Mahasiswa Bimbingan',
      body:
        '<p>Di sisi kanan halaman Kelola Kelas, tersedia daftar <strong>Asisten Dosen Pengampu</strong> serta daftar <strong>Mahasiswa Terdaftar</strong> lengkap dengan NPM dan <strong>Roll Number</strong> ujian mereka.</p>',
    },
    {
      id: 'step-2-create-btn',
      major: 2,
      badge: 'Langkah 2 dari 7 · Buat Kuis Baru',
      pageKey: 'section_detail',
      selector: '[data-tour="create-quiz-btn"]',
      title: '2. Membuat Kuis Baru',
      body:
        '<p>Untuk menambahkan kuis baru di kelas ini, klik tombol <strong>Buat Kuis Baru</strong> di pojok kanan atas halaman kelas.</p>' +
        '<div class="tutorial-hint"><i class="bi bi-plus-circle me-1"></i>Klik "Buat Kuis Baru" atau tekan Lanjut untuk melihat formulirnya.</div>',
      advanceOnClickSelector: '[data-tour="create-quiz-btn"]',
    },
    {
      id: 'step-2-create-form',
      major: 2,
      badge: 'Langkah 2 dari 7 · Buat Kuis Baru',
      pageKey: 'quiz_create',
      selector: '[data-tour="quiz-form-card"]',
      title: '2b. Mengisi Formulir Kuis Baru',
      body:
        '<p>Isi <strong>Judul kuis</strong> (misalnya <em>Kuis 2</em>) dan <strong>Nilai maksimum</strong> (default 100), lalu tekan <strong>Simpan Kuis</strong>.</p>' +
        '<p class="mb-0 text-muted">Anda dapat menekan <em>Lanjut</em> untuk meneruskan tutorial tanpa membuat kuis baru.</p>',
    },
    {
      id: 'step-3-enter-prepare',
      major: 3,
      badge: 'Langkah 3 dari 7 · Menu Persiapan',
      pageKey: 'section_detail',
      selector: '[data-tour="quiz-prepare-btn"]',
      fallbackSelector: '[data-tour="section-quiz-table"]',
      title: '3. Akses Kelola Kuis via Tombol "Persiapan"',
      body:
        '<p>Sebelum kuis dilaksanakan, buka menu pengelolaan pra-kuis melalui tombol <strong>Persiapan</strong> pada baris kuis di halaman kelas.</p>' +
        '<div class="tutorial-hint"><i class="bi bi-grid-3x3-gap me-1"></i>Klik "Persiapan" atau tekan Lanjut untuk masuk ke halaman Persiapan Kuis.</div>',
      advanceOnClickSelector: '[data-tour="quiz-prepare-btn"]',
    },
    {
      id: 'step-3-qr-card',
      major: 3,
      badge: 'Langkah 3 dari 7 · Kuis Ber-QR',
      pageKey: 'quiz_prepare',
      selector: '[data-tour="qr-generator-card"]',
      title: '3b. Membuka Generator Kertas Kuis Ber-QR',
      body:
        '<p>Di halaman <strong>Persiapan Kuis</strong>, klik <strong>Buka Generator Kertas Kuis Ber-QR</strong> untuk menyisipkan QR unik tiap mahasiswa ke kertas soal atau mencetak lembar jawaban kosong ber-QR.</p>',
      advanceOnClickSelector: '[data-tour="qr-generator-card"] a.btn',
    },
    {
      id: 'step-3-qr-flow',
      major: 3,
      badge: 'Langkah 3 dari 7 · Alur Kuis Ber-QR',
      pageKey: 'quiz_qr',
      selector: '[data-tour="qr-options-panel"]',
      title: '3c. Alur Membuat Kuis dengan QR Code',
      body:
        '<ul>' +
        '<li><strong>Opsi 1</strong>: Unggah file kertas soal (PDF/JPG/PNG), pilih posisi QR (pojok atau pita header atas), halaman ber-QR, lalu unduh 1 PDF gabungan siap cetak atau arsip ZIP per mahasiswa.</li>' +
        '<li><strong>Opsi 2</strong>: Cetak lembar jawaban bergaris kosong ber-QR bila belum memakai file soal.</li>' +
        '<li>Saat dipindai nanti, sistem otomatis mengenali QR tiap mahasiswa dan menamai file <code class="mono">Nama_NPM_KodeAsdos.pdf</code>.</li>' +
        '</ul>',
    },
    {
      id: 'step-4-seating-settings',
      major: 4,
      badge: 'Langkah 4 dari 7 · Denah Duduk',
      pageKey: 'quiz_prepare',
      selector: '[data-tour="seating-settings"]',
      title: '4. Alur Membuat Denah Duduk Ujian',
      body:
        '<ul>' +
        '<li>Pilih <strong>Ruang ujian</strong> (bisa lebih dari 1 ruang jika mahasiswa banyak).</li>' +
        '<li>Atur <strong>Urutan penempatan</strong> (Acak / Roll Number), <strong>Distribusi antar ruang</strong>, dan <strong>Pola jarak kursi</strong> (bersebelahan / selang-seling).</li>' +
        '<li>Klik <strong>Generate Denah Tempat Duduk</strong> untuk menempatkan kursi secara otomatis.</li>' +
        '</ul>',
    },
    {
      id: 'step-4-seating-output',
      major: 4,
      badge: 'Langkah 4 dari 7 · Output Denah',
      pageKey: 'quiz_prepare',
      selector: '[data-tour="seating-output"]',
      title: '4b. Unduh Denah Excel/PDF & Privasi Roll Number',
      body:
        '<p>Setelah denah dibuat, unduh file <strong>Excel (.xlsx)</strong> atau <strong>PDF</strong> di sini.</p>' +
        '<p class="mb-0">Denah ruangan hanya menampilkan <strong>Roll Number</strong> mahasiswa di tiap kursi agar aman ditempel di pintu ruang ujian, sementara daftar lengkapnya ada pada sheet <em>Daftar Asdos</em> dan tabel referensi di bawahnya.</p>',
    },
    {
      id: 'step-5-enter-grading',
      major: 5,
      badge: 'Langkah 5 dari 7 · Menu Koreksi',
      pageKey: 'section_detail',
      selector: '[data-tour="quiz-grade-btn"]',
      fallbackSelector: '[data-tour="section-quiz-table"]',
      title: '5. Akses Kelola Kuis via Tombol "Koreksi"',
      body:
        '<p>Setelah ujian selesai dan lembar jawaban siap dikumpulkan, akses halaman koreksi melalui tombol <strong>Koreksi</strong> pada baris kuis di menu kelas.</p>' +
        '<div class="tutorial-hint"><i class="bi bi-pencil-square me-1"></i>Klik "Koreksi" atau tekan Lanjut untuk masuk ke halaman Koreksi & Penilaian.</div>',
      advanceOnClickSelector: '[data-tour="quiz-grade-btn"]',
    },
    {
      id: 'step-5-single-upload',
      major: 5,
      badge: 'Langkah 5 dari 7 · Upload Satu File',
      pageKey: 'quiz_detail',
      selector: '[data-tour="single-upload-card"]',
      title: '5b. Alur Upload Satu File Lembar Kuis',
      body:
        '<p>Gunakan panel <strong>Impor Pindai Lembar Kuis Satuan</strong> bila Anda ingin mengunggah file untuk satu mahasiswa tertentu:</p>' +
        '<ul>' +
        '<li>Pilih nama <strong>Mahasiswa</strong> pada dropdown.</li>' +
        '<li>Pilih 1 file <strong>PDF, JPG, atau PNG</strong> (maks. 10 MB) lalu klik <strong>Unggah</strong>.</li>' +
        '<li>Setelah terunggah, klik <strong>Koreksi</strong> untuk mencoret/anotasi di Ruang Koreksi atau <strong>Nilai</strong> untuk input skor & publikasi.</li>' +
        '</ul>',
    },
    {
      id: 'step-6-batch-upload',
      major: 6,
      badge: 'Langkah 6 dari 7 · Upload Batch File',
      pageKey: 'quiz_detail',
      selector: '[data-tour="batch-upload-card"]',
      title: '6. Alur Upload Batch File (Pindai Massal ADF)',
      body:
        '<p>Gunakan panel <strong>Impor Folder Pindai Massal</strong> untuk mengunggah banyak lembar sekaligus hasil pemindai ADF:</p>' +
        '<ul>' +
        '<li>Pilih atau seret hingga 30 file PDF/foto ke area unggah.</li>' +
        '<li>Centang opsi timpa bila ingin mengganti dokumen mahasiswa yang sudah ada.</li>' +
        '<li>Klik <strong>Impor Folder Pindai Massal</strong> — sistem membaca QR tiap halaman, memisahkan dokumen per mahasiswa, mengganti nama file, dan menyortirnya ke folder tugas masing-masing.</li>' +
        '</ul>',
    },
    {
      id: 'step-7-sidebar-appeals',
      major: 7,
      badge: 'Langkah 7 dari 7 · Menu Banding',
      pageKey: null,
      selector: '#navTaAppeals',
      sidebarTarget: true,
      title: '7. Masuk ke Menu Banding',
      body:
        '<p>Langkah terakhir adalah menangani pengajuan keberatan nilai dari mahasiswa melalui menu <strong>Banding</strong> di bilah samping.</p>' +
        '<div class="tutorial-hint"><i class="bi bi-inboxes me-1"></i>Klik menu "Banding" atau tekan Lanjut untuk melihat daftar banding.</div>',
      advanceOnClickSelector: '#navTaAppeals',
    },
    {
      id: 'step-7-appeal-list',
      major: 7,
      badge: 'Langkah 7 dari 7 · Daftar Banding',
      pageKey: 'appeal_list',
      selector: '[data-tour="appeal-review-btn"]',
      fallbackSelector: '[data-tour="ta-appeals-card"]',
      title: '7b. Memeriksa Pengajuan Banding Mahasiswa',
      body:
        '<p>Setelah nilai dipublikasikan, mahasiswa yang merasa ada kekeliruan penilaian dapat mengajukan banding.</p>' +
        '<p class="mb-0">Banding berstatus <em>Menunggu</em> akan tampil di sini. Klik <strong>Tinjau</strong> untuk membuka detail banding dan memutuskan hasilnya.</p>',
      advanceOnClickSelector: '[data-tour="appeal-review-btn"]',
    },
    {
      id: 'step-7-appeal-review',
      major: 7,
      badge: 'Langkah 7 dari 7 · Keputusan Banding',
      pageKey: 'review_appeal',
      selector: '[data-tour="appeal-decision-panel"]',
      title: '7c. Alur Penyelesaian Banding',
      body:
        '<ul>' +
        '<li>Periksa <strong>Alasan Banding Mahasiswa</strong>, <strong>Dokumen Asli / Ruang Koreksi</strong>, serta <strong>Riwayat Nilai Sebelumnya</strong> di panel kiri.</li>' +
        '<li>Pilih keputusan: <strong>Setujui (revisi nilai)</strong> beserta nilai baru, atau <strong>Tolak</strong>.</li>' +
        '<li>Isi <strong>Tanggapan untuk mahasiswa</strong> lalu klik <strong>Simpan Keputusan</strong>. Revisi nilai dari banding akan tercatat otomatis dalam riwayat nilai.</li>' +
        '</ul>',
    },
  ];

  // Indeks langkah awal untuk setiap nomor langkah utama (1..7)
  const MAJOR_FIRST_IDX = {};
  STEPS.forEach((st, idx) => {
    if (st.major >= 1 && MAJOR_FIRST_IDX[st.major] === undefined) {
      MAJOR_FIRST_IDX[st.major] = idx;
    }
  });

  function loadState() {
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (_) {
      return null;
    }
  }

  function saveState(state) {
    try {
      if (!state) sessionStorage.removeItem(STORAGE_KEY);
      else sessionStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch (_) {}
  }

  function normPath(url) {
    try {
      const u = new URL(url, window.location.origin);
      return u.pathname;
    } catch (_) {
      return '';
    }
  }

  function isOnStepPage(step) {
    if (!step.pageKey) return true;
    const expected = URLS[step.pageKey];
    if (!expected) return true;
    const curPath = window.location.pathname;
    const expPath = normPath(expected);
    if (curPath === expPath) {
      // Pastikan untuk ta_classes dan appeal_list jika URL target butuh ?tutorial=1
      if (expected.includes('tutorial=1') && !window.location.search.includes('tutorial=1')) {
        return false;
      }
      return true;
    }
    return false;
  }

  function goToStep(idx) {
    const clamped = Math.max(0, Math.min(STEPS.length - 1, idx));
    const step = STEPS[clamped];
    saveState({ active: true, idx: clamped });
    if (!isOnStepPage(step) && step.pageKey && URLS[step.pageKey]) {
      window.location.href = URLS[step.pageKey];
      return;
    }
    renderStep(clamped);
  }

  function endTutorial() {
    saveState(null);
    document.body.classList.remove('sidebar-open');
    document.querySelectorAll('.tutorial-shade, .tutorial-ring, .tutorial-popover').forEach(el => el.remove());
  }

  let ui = null;
  function ensureUI() {
    if (ui) return ui;
    const makeShade = () => {
      const d = document.createElement('div');
      d.className = 'tutorial-shade';
      document.body.appendChild(d);
      return d;
    };
    const top = makeShade();
    const right = makeShade();
    const bottom = makeShade();
    const left = makeShade();

    const ring = document.createElement('div');
    ring.className = 'tutorial-ring';
    document.body.appendChild(ring);

    const pop = document.createElement('div');
    pop.className = 'tutorial-popover';
    pop.setAttribute('role', 'dialog');
    pop.setAttribute('aria-live', 'polite');
    pop.innerHTML =
      '<div class="tutorial-arrow"></div>' +
      '<div class="tutorial-head">' +
        '<span class="tutorial-badge" id="tutBadge"></span>' +
        '<button type="button" class="tutorial-close" id="tutClose" title="Keluar Tutorial" aria-label="Keluar Tutorial"><i class="bi bi-x-lg"></i></button>' +
      '</div>' +
      '<div class="tutorial-stepper" id="tutStepper" aria-label="Langkah Tutorial"></div>' +
      '<h3 class="tutorial-title" id="tutTitle"></h3>' +
      '<div class="tutorial-body" id="tutBody"></div>' +
      '<div class="tutorial-foot">' +
        '<button type="button" class="btn btn-light-k btn-sm" id="tutPrev"><i class="bi bi-arrow-left"></i>Sebelumnya</button>' +
        '<div class="tutorial-foot-right">' +
          '<button type="button" class="btn btn-soft btn-sm" id="tutSkip">Lewati</button>' +
          '<button type="button" class="btn btn-primary btn-sm" id="tutNext"></button>' +
        '</div>' +
      '</div>';
    document.body.appendChild(pop);

    ui = {
      shades: { top, right, bottom, left },
      ring,
      pop,
      arrow: pop.querySelector('.tutorial-arrow'),
      badge: pop.querySelector('#tutBadge'),
      stepper: pop.querySelector('#tutStepper'),
      title: pop.querySelector('#tutTitle'),
      body: pop.querySelector('#tutBody'),
      prev: pop.querySelector('#tutPrev'),
      skip: pop.querySelector('#tutSkip'),
      next: pop.querySelector('#tutNext'),
      close: pop.querySelector('#tutClose'),
    };
    return ui;
  }

  function setShadeRect(el, t, l, w, h) {
    el.style.top = `${Math.max(0, t)}px`;
    el.style.left = `${Math.max(0, l)}px`;
    el.style.width = `${Math.max(0, w)}px`;
    el.style.height = `${Math.max(0, h)}px`;
  }

  function positionSpotlightAndPopover(targetEl, isSidebarTarget) {
    const els = ensureUI();
    const vw = window.innerWidth;
    const vh = window.innerHeight;

    if (!targetEl) {
      setShadeRect(els.shades.top, 0, 0, vw, vh);
      setShadeRect(els.shades.right, 0, 0, 0, 0);
      setShadeRect(els.shades.bottom, 0, 0, 0, 0);
      setShadeRect(els.shades.left, 0, 0, 0, 0);
      els.ring.style.display = 'none';
      els.pop.dataset.arrow = 'none';
      const pw = els.pop.offsetWidth;
      const ph = els.pop.offsetHeight;
      els.pop.style.left = `${Math.max(12, (vw - pw) / 2)}px`;
      els.pop.style.top = `${Math.max(12, (vh - ph) / 2)}px`;
      return;
    }

    els.ring.style.display = 'block';
    const raw = targetEl.getBoundingClientRect();
    const pad = 6;

    // Clamp tinggi highlight agar elemen panjang (mis. daftar mahasiswa) tetap meninggalkan ruang bagi popover
    const top = Math.max(8, raw.top - pad);
    const left = Math.max(8, raw.left - pad);
    const right = Math.min(vw - 8, raw.right + pad);
    const bottom = Math.min(vh - 8, raw.bottom + pad);
    const width = Math.max(24, right - left);
    const height = Math.max(24, bottom - top);

    setShadeRect(els.shades.top, 0, 0, vw, top);
    setShadeRect(els.shades.bottom, top + height, 0, vw, vh - (top + height));
    setShadeRect(els.shades.left, top, 0, left, height);
    setShadeRect(els.shades.right, top, left + width, vw - (left + width), height);

    els.ring.style.top = `${top}px`;
    els.ring.style.left = `${left}px`;
    els.ring.style.width = `${width}px`;
    els.ring.style.height = `${height}px`;

    // Hitung posisi terbaik popover + panah agar tidak keluar layar
    const pw = els.pop.offsetWidth;
    const ph = els.pop.offsetHeight;
    const gap = 16;

    let placement = 'bottom';
    if (isSidebarTarget && vw >= 992 && left + width + gap + pw <= vw - 12) {
      placement = 'right';
    } else if (top + height + gap + ph <= vh - 12) {
      placement = 'bottom';
    } else if (top - gap - ph >= 12) {
      placement = 'top';
    } else if (left + width + gap + pw <= vw - 12) {
      placement = 'right';
    } else if (left - gap - pw >= 12) {
      placement = 'left';
    } else {
      placement = 'inside-bottom';
    }

    let pLeft = 12;
    let pTop = 12;
    let arrowDir = 'none';
    const cx = left + width / 2;
    const cy = top + height / 2;

    if (placement === 'right') {
      pLeft = left + width + gap;
      pTop = Math.min(vh - ph - 12, Math.max(12, cy - ph / 2));
      arrowDir = 'left';
      els.arrow.style.top = `${Math.min(ph - 26, Math.max(18, cy - pTop - 7))}px`;
      els.arrow.style.left = '';
    } else if (placement === 'left') {
      pLeft = left - pw - gap;
      pTop = Math.min(vh - ph - 12, Math.max(12, cy - ph / 2));
      arrowDir = 'right';
      els.arrow.style.top = `${Math.min(ph - 26, Math.max(18, cy - pTop - 7))}px`;
      els.arrow.style.left = '';
    } else if (placement === 'bottom') {
      pLeft = Math.min(vw - pw - 12, Math.max(12, cx - pw / 2));
      pTop = top + height + gap;
      arrowDir = 'top';
      els.arrow.style.left = `${Math.min(pw - 26, Math.max(18, cx - pLeft - 7))}px`;
      els.arrow.style.top = '';
    } else if (placement === 'top') {
      pLeft = Math.min(vw - pw - 12, Math.max(12, cx - pw / 2));
      pTop = top - ph - gap;
      arrowDir = 'bottom';
      els.arrow.style.left = `${Math.min(pw - 26, Math.max(18, cx - pLeft - 7))}px`;
      els.arrow.style.top = '';
    } else {
      pLeft = Math.min(vw - pw - 12, Math.max(12, vw - pw - 20));
      pTop = Math.min(vh - ph - 12, Math.max(12, vh - ph - 20));
      arrowDir = 'none';
    }

    els.pop.dataset.arrow = arrowDir;
    els.pop.style.left = `${Math.round(pLeft)}px`;
    els.pop.style.top = `${Math.round(pTop)}px`;
  }

  let activeTarget = null;
  let activeIsSidebar = false;
  let clickAdvanceCleanup = null;

  function renderStep(idx) {
    const step = STEPS[idx];
    const els = ensureUI();

    if (clickAdvanceCleanup) {
      clickAdvanceCleanup();
      clickAdvanceCleanup = null;
    }

    // Di layar kecil, buka sidebar otomatis bila target ada di sidebar
    if (step.sidebarTarget && window.innerWidth < 992) {
      document.body.classList.add('sidebar-open');
    } else {
      document.body.classList.remove('sidebar-open');
    }

    let target = step.selector ? document.querySelector(step.selector) : null;
    if (!target && step.fallbackSelector) {
      target = document.querySelector(step.fallbackSelector);
    }

    activeTarget = target;
    activeIsSidebar = Boolean(step.sidebarTarget);

    if (target && !step.sidebarTarget) {
      target.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }

    els.badge.textContent = step.badge;
    els.title.textContent = step.title;
    els.body.innerHTML = step.body;

    // Stepper 1..7 agar pengguna dapat melewati atau melompat ke langkah angka mana pun
    els.stepper.innerHTML = '';
    for (let m = 1; m <= TOTAL_MAJOR; m++) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'tutorial-step-pill';
      if (step.major === m) btn.classList.add('active');
      else if (step.major > m) btn.classList.add('done');
      btn.textContent = String(m);
      btn.title = `Lompat ke Langkah ${m}`;
      btn.addEventListener('click', () => goToStep(MAJOR_FIRST_IDX[m]));
      els.stepper.appendChild(btn);
    }

    els.prev.disabled = idx === 0;
    const isLast = idx === STEPS.length - 1;
    els.next.innerHTML = isLast
      ? '<i class="bi bi-check2-circle"></i>Selesai'
      : 'Lanjut<i class="bi bi-arrow-right"></i>';

    const nextMajorIdx = step.major < TOTAL_MAJOR ? MAJOR_FIRST_IDX[step.major + 1] : null;
    els.skip.style.display = isLast ? 'none' : 'inline-flex';
    els.skip.textContent = nextMajorIdx !== null ? `Lewati ke ${step.major + 1}` : 'Lewati';

    els.prev.onclick = () => { if (idx > 0) goToStep(idx - 1); };
    els.next.onclick = () => { if (isLast) endTutorial(); else goToStep(idx + 1); };
    els.skip.onclick = () => {
      if (nextMajorIdx !== null) goToStep(nextMajorIdx);
      else endTutorial();
    };
    els.close.onclick = endTutorial;

    // Bila pengguna langsung mengklik tombol/menu target di halaman, lanjutkan state ke langkah berikutnya
    if (step.advanceOnClickSelector && !isLast) {
      const triggerEl = document.querySelector(step.advanceOnClickSelector);
      if (triggerEl) {
        const onTriggerClick = () => {
          saveState({ active: true, idx: idx + 1 });
        };
        triggerEl.addEventListener('click', onTriggerClick, { once: true });
        clickAdvanceCleanup = () => triggerEl.removeEventListener('click', onTriggerClick);
      }
    }

    positionSpotlightAndPopover(activeTarget, activeIsSidebar);
    setTimeout(() => positionSpotlightAndPopover(activeTarget, activeIsSidebar), 260);
  }

  const reposition = () => {
    const state = loadState();
    if (state && state.active) {
      positionSpotlightAndPopover(activeTarget, activeIsSidebar);
    }
  };
  window.addEventListener('resize', reposition);
  window.addEventListener('scroll', reposition, true);

  document.addEventListener('keydown', e => {
    const state = loadState();
    if (!state || !state.active) return;
    if (e.key === 'Escape') {
      endTutorial();
    }
  });

  // Tombol pemicu di halaman Profil Saya
  const startBtn = document.getElementById('btnStartTaTutorial');
  if (startBtn) {
    startBtn.addEventListener('click', () => {
      goToStep(0);
    });
  }

  // Lanjutkan tutorial otomatis setelah navigasi halaman
  const saved = loadState();
  if (saved && saved.active && typeof saved.idx === 'number') {
    const idx = Math.max(0, Math.min(STEPS.length - 1, saved.idx));
    const step = STEPS[idx];
    if (isOnStepPage(step)) {
      renderStep(idx);
    } else if (step.pageKey && URLS[step.pageKey]) {
      window.location.href = URLS[step.pageKey];
    }
  }
})();
