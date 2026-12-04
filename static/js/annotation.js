/* ==========================================================================
   Kuis Digital — Ruang Koreksi & Penampil Anotasi PDF
   Format JSON anotasi dipertahankan:
     pen / hl   : { t, c, w, p: [[x, y], ...] }
     check/cross: { t, c, x, y }
     text       : { t: 'text', c, x, y, s }
   Koordinat dinormalisasi [0..1].
   ========================================================================== */
(() => {
  const root = document.getElementById('wsRoot');
  if (!root) return;

  const cfg = {
    editable: root.dataset.editable === 'true',
    total: parseInt(root.dataset.total || '1', 10),
    annUrl: root.dataset.annUrl,
    csrf: root.dataset.csrf,
    imgTpl: root.dataset.imgTpl,
  };
  const imgUrl = n => cfg.imgTpl.replace(/0\.png$/, `${n}.png`);

  const stage = document.getElementById('stage');
  const cv = document.getElementById('cv');
  const ctx = cv.getContext('2d');
  const loadingEl = document.getElementById('wsLoading');
  const pageInput = document.getElementById('pageInput');
  const prevBtn = document.getElementById('prev');
  const nextBtn = document.getElementById('next');
  const zoomVal = document.getElementById('zoomVal');
  const statusEl = document.getElementById('status');

  const MARK = 0.025;
  const TXT = 0.02;
  const CHECK = [[-0.5, 0], [-0.15, 0.5], [0.6, -0.6]];
  const CROSS = [[[-0.5, -0.5], [0.5, 0.5]], [[-0.5, 0.5], [0.5, -0.5]]];

  let page = 0;
  let zoom = 1;
  let tool = cfg.editable ? 'pen' : 'pan';
  let activeColor = '#e11d48';
  let activeWidth = 0.004;
  let img = new Image();
  let showAnn = true;
  let data = {};
  let undo = {};
  let redo = {};
  let dirty = new Set();
  let cur = null;

  // Panning state
  let panning = null;

  const objs = () => (data[page] = data[page] || []);
  const setStatus = (text, tone = '') => {
    if (!statusEl) return;
    statusEl.className = `save-state ${tone}`;
    statusEl.innerHTML = text;
  };
  const updateHistoryButtons = () => {
    const uBtn = document.getElementById('btnUndo');
    const rBtn = document.getElementById('btnRedo');
    if (uBtn) uBtn.disabled = !(undo[page] && undo[page].length);
    if (rBtn) rBtn.disabled = !(redo[page] && redo[page].length);
  };
  const snap = () => {
    (undo[page] = undo[page] || []).push(JSON.stringify(objs()));
    redo[page] = [];
    dirty.add(page);
    setStatus('<i class="bi bi-dot"></i>Belum disimpan', 'dirty');
    updateHistoryButtons();
  };

  function line(pts, W, H) {
    ctx.beginPath();
    pts.forEach(([x, y], i) => (i ? ctx.lineTo(x * W, y * H) : ctx.moveTo(x * W, y * H)));
    ctx.stroke();
  }

  function draw() {
    if (!cv.width || !cv.height) return;
    const W = cv.width, H = cv.height;
    ctx.clearRect(0, 0, W, H);
    if (img.complete && img.naturalWidth) ctx.drawImage(img, 0, 0, W, H);
    if (!showAnn) return;

    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    const list = cur ? objs().concat([cur]) : objs();
    for (const o of list) {
      ctx.strokeStyle = o.c;
      ctx.fillStyle = o.c;
      ctx.globalAlpha = o.t === 'hl' ? 0.35 : 1;
      if (o.t === 'pen' || o.t === 'hl') {
        ctx.lineWidth = o.w * W;
        const p = o.p.length === 1 ? [o.p[0], [o.p[0][0] + 0.0001, o.p[0][1]]] : o.p;
        line(p, W, H);
      } else if (o.t === 'check' || o.t === 'cross') {
        ctx.lineWidth = 0.004 * W;
        const s = MARK * W, cx = o.x * W, cy = o.y * H;
        for (const l of (o.t === 'check' ? [CHECK] : CROSS)) {
          ctx.beginPath();
          l.forEach(([dx, dy], i) => (i ? ctx.lineTo(cx + dx * s, cy + dy * s) : ctx.moveTo(cx + dx * s, cy + dy * s)));
          ctx.stroke();
        }
      } else if (o.t === 'text') {
        ctx.font = `600 ${TXT * W}px "Plus Jakarta Sans", system-ui, sans-serif`;
        ctx.fillText(o.s, o.x * W, o.y * H);
      }
      ctx.globalAlpha = 1;
    }
  }

  function applyZoom() {
    if (!cv.width) return;
    const baseW = cv.width / (window.devicePixelRatio || 1);
    cv.style.width = `${Math.round(baseW * zoom)}px`;
    cv.style.height = 'auto';
    if (zoomVal) zoomVal.textContent = `${Math.round(zoom * 100)}%`;
  }

  function fitWidth() {
    if (!cv.width || !stage) return;
    const avail = Math.max(240, stage.clientWidth - 40);
    const baseW = cv.width / (window.devicePixelRatio || 1);
    zoom = Math.min(2.5, Math.max(0.35, avail / baseW));
    applyZoom();
  }

  function updatePageControls() {
    if (pageInput) pageInput.value = page + 1;
    if (prevBtn) prevBtn.disabled = page <= 0;
    if (nextBtn) nextBtn.disabled = page >= cfg.total - 1;
    updateHistoryButtons();
  }

  function loadPage() {
    updatePageControls();
    if (loadingEl) loadingEl.style.display = 'grid';
    img = new Image();
    img.onload = () => {
      cv.width = img.naturalWidth;
      cv.height = img.naturalHeight;
      if (loadingEl) loadingEl.style.display = 'none';
      if (zoom === 1 && stage && cv.width / (window.devicePixelRatio || 1) > stage.clientWidth - 36) {
        fitWidth();
      } else {
        applyZoom();
      }
      draw();
    };
    img.onerror = () => {
      if (loadingEl) loadingEl.textContent = 'Gagal memuat halaman.';
    };
    img.src = imgUrl(page);
  }

  const pos = e => {
    const r = cv.getBoundingClientRect();
    return [
      Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)),
      Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)),
    ];
  };

  function near(o, x, y) {
    const W = cv.width, H = cv.height, th = 0.022 * W;
    const pts = o.p ? o.p : [[o.x, o.y]];
    for (let i = 0; i < pts.length; i++) {
      for (const f of [0, 0.5]) {
        const a = pts[i], b = pts[i + 1] || a;
        const px = a[0] + (b[0] - a[0]) * f;
        const py = a[1] + (b[1] - a[1]) * f;
        if (Math.hypot((px - x) * W, (py - y) * H) < th) return true;
      }
    }
    return false;
  }

  function setTool(nextTool) {
    tool = nextTool;
    document.querySelectorAll('#tools [data-tool]').forEach(b => {
      b.classList.toggle('active', b.dataset.tool === nextTool);
    });
    stage.classList.remove('tool-pen', 'tool-hl', 'tool-check', 'tool-cross', 'tool-text', 'tool-eraser', 'tool-pan');
    stage.classList.add(`tool-${nextTool}`);
  }

  // Modal dialog untuk input komentar teks (pengganti window.prompt)
  const textDlg = document.getElementById('textDialog');
  const textInput = document.getElementById('textDialogInput');
  const textForm = document.getElementById('textDialogForm');
  const textCancel = document.getElementById('textDialogCancel');
  let pendingTextPos = null;

  function askComment(x, y) {
    if (!textDlg || typeof textDlg.showModal !== 'function') {
      const s = window.prompt('Tulis komentar:');
      if (s && s.trim()) {
        snap();
        objs().push({ t: 'text', c: activeColor, x, y, s: s.trim().slice(0, 300) });
        draw();
      }
      return;
    }
    pendingTextPos = [x, y];
    textInput.value = '';
    textDlg.showModal();
    setTimeout(() => textInput.focus(), 30);
  }

  if (textForm) {
    textForm.addEventListener('submit', e => {
      e.preventDefault();
      const s = textInput.value.trim();
      if (s && pendingTextPos) {
        snap();
        objs().push({ t: 'text', c: activeColor, x: pendingTextPos[0], y: pendingTextPos[1], s: s.slice(0, 300) });
        draw();
      }
      pendingTextPos = null;
      textDlg.close();
    });
  }
  if (textCancel && textDlg) {
    textCancel.addEventListener('click', () => { pendingTextPos = null; textDlg.close(); });
  }

  if (cfg.editable) {
    setTool('pen');
    document.querySelectorAll('#tools [data-tool]').forEach(b => {
      b.addEventListener('click', () => setTool(b.dataset.tool));
    });

    // Swatch warna
    const colorPicker = document.getElementById('colorPicker');
    document.querySelectorAll('.swatch[data-color]').forEach(sw => {
      sw.addEventListener('click', () => {
        activeColor = sw.dataset.color;
        if (colorPicker) colorPicker.value = activeColor;
        document.querySelectorAll('.swatch[data-color]').forEach(x => x.classList.toggle('active', x === sw));
      });
    });
    if (colorPicker) {
      colorPicker.addEventListener('input', () => {
        activeColor = colorPicker.value;
        document.querySelectorAll('.swatch[data-color]').forEach(x => x.classList.remove('active'));
      });
    }

    const widthSel = document.getElementById('width');
    if (widthSel) widthSel.addEventListener('change', () => { activeWidth = parseFloat(widthSel.value); });

    cv.addEventListener('pointerdown', e => {
      if (tool === 'pan') {
        panning = { x: e.clientX, y: e.clientY, sl: stage.scrollLeft, st: stage.scrollTop };
        cv.setPointerCapture(e.pointerId);
        return;
      }
      const [x, y] = pos(e);
      if (tool === 'pen' || tool === 'hl') {
        cv.setPointerCapture(e.pointerId);
        cur = {
          t: tool,
          c: tool === 'hl' ? '#facc15' : activeColor,
          w: tool === 'hl' ? 0.02 : activeWidth,
          p: [[x, y]],
        };
      } else if (tool === 'check' || tool === 'cross') {
        snap();
        objs().push({ t: tool, c: activeColor, x, y });
      } else if (tool === 'text') {
        askComment(x, y);
        return;
      } else if (tool === 'eraser') {
        const list = objs();
        for (let i = list.length - 1; i >= 0; i--) {
          if (near(list[i], x, y)) {
            snap();
            list.splice(i, 1);
            break;
          }
        }
      }
      draw();
    });

    cv.addEventListener('pointermove', e => {
      if (panning) {
        stage.scrollLeft = panning.sl - (e.clientX - panning.x);
        stage.scrollTop = panning.st - (e.clientY - panning.y);
        return;
      }
      if (!cur) return;
      cur.p.push(pos(e));
      draw();
    });

    const endStroke = () => {
      if (panning) { panning = null; return; }
      if (!cur) return;
      const o = cur;
      cur = null;
      snap();
      objs().push(o);
      draw();
    };
    cv.addEventListener('pointerup', endStroke);
    cv.addEventListener('pointercancel', endStroke);

    const doUndo = () => {
      const u = undo[page] || [];
      if (!u.length) return;
      (redo[page] = redo[page] || []).push(JSON.stringify(objs()));
      data[page] = JSON.parse(u.pop());
      dirty.add(page);
      setStatus('<i class="bi bi-dot"></i>Belum disimpan', 'dirty');
      updateHistoryButtons();
      draw();
    };
    const doRedo = () => {
      const r = redo[page] || [];
      if (!r.length) return;
      (undo[page] = undo[page] || []).push(JSON.stringify(objs()));
      data[page] = JSON.parse(r.pop());
      dirty.add(page);
      setStatus('<i class="bi bi-dot"></i>Belum disimpan', 'dirty');
      updateHistoryButtons();
      draw();
    };
    document.getElementById('btnUndo')?.addEventListener('click', doUndo);
    document.getElementById('btnRedo')?.addEventListener('click', doRedo);

    const saveAnnotations = async () => {
      const pages = {};
      dirty.forEach(p => { pages[p] = data[p] || []; });
      if (!Object.keys(pages).length) {
        setStatus('<i class="bi bi-check2"></i>Tidak ada perubahan', '');
        return;
      }
      setStatus('<span class="spinner"></span>Menyimpan…', '');
      const r = await fetch(cfg.annUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': cfg.csrf },
        body: JSON.stringify({ pages }),
      });
      const j = await r.json().catch(() => ({}));
      if (r.ok && j.ok) {
        dirty.clear();
        setStatus('<i class="bi bi-check-circle-fill"></i>Tersimpan', 'ok');
      } else {
        setStatus(`<i class="bi bi-exclamation-circle"></i>Gagal: ${j.error || r.status}`, 'err');
      }
    };
    document.getElementById('btnSave')?.addEventListener('click', saveAnnotations);

    // Pintasan papan ketik
    document.addEventListener('keydown', e => {
      if (textDlg?.open || ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); saveAnnotations(); }
      else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && !e.shiftKey) { e.preventDefault(); doUndo(); }
      else if ((e.ctrlKey || e.metaKey) && (e.key.toLowerCase() === 'y' || (e.shiftKey && e.key.toLowerCase() === 'z'))) { e.preventDefault(); doRedo(); }
      else if (e.key === '1') setTool('pen');
      else if (e.key === '2') setTool('hl');
      else if (e.key === '3') setTool('check');
      else if (e.key === '4') setTool('cross');
      else if (e.key === '5') setTool('text');
      else if (e.key === '6') setTool('eraser');
    });

    window.addEventListener('beforeunload', e => {
      if (dirty.size) { e.preventDefault(); e.returnValue = ''; }
    });
  } else {
    const toggleAnn = document.getElementById('showAnn');
    if (toggleAnn) toggleAnn.addEventListener('change', e => { showAnn = e.target.checked; draw(); });
  }

  document.getElementById('zIn')?.addEventListener('click', () => { zoom = Math.min(4, zoom * 1.2); applyZoom(); });
  document.getElementById('zOut')?.addEventListener('click', () => { zoom = Math.max(0.35, zoom / 1.2); applyZoom(); });
  document.getElementById('zFit')?.addEventListener('click', fitWidth);
  prevBtn?.addEventListener('click', () => { if (page > 0) { page--; loadPage(); } });
  nextBtn?.addEventListener('click', () => { if (page < cfg.total - 1) { page++; loadPage(); } });
  pageInput?.addEventListener('change', () => {
    const target = Math.min(cfg.total, Math.max(1, parseInt(pageInput.value || '1', 10))) - 1;
    if (target !== page) { page = target; loadPage(); } else { pageInput.value = page + 1; }
  });

  fetch(cfg.annUrl)
    .then(r => r.json())
    .then(j => {
      for (const [k, v] of Object.entries(j.pages || {})) data[+k] = v;
      loadPage();
    })
    .catch(() => loadPage());
})();
