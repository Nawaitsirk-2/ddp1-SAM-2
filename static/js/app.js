/* ==========================================================================
   Kuis Digital — Interaksi Umum UI
   ========================================================================== */
(() => {
  const body = document.body;

  // Sidebar mobile off-canvas
  const toggleBtn = document.getElementById('sidebarToggle');
  const backdrop = document.getElementById('sidebarBackdrop');
  const closeSidebar = () => body.classList.remove('sidebar-open');
  if (toggleBtn) toggleBtn.addEventListener('click', () => body.classList.toggle('sidebar-open'));
  if (backdrop) backdrop.addEventListener('click', closeSidebar);
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeSidebar(); });

  // Dropdown menu pengguna di topbar
  const userMenu = document.getElementById('userMenu');
  const userBtn = document.getElementById('userMenuBtn');
  if (userMenu && userBtn) {
    userBtn.addEventListener('click', e => {
      e.stopPropagation();
      const open = userMenu.classList.toggle('open');
      userBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    document.addEventListener('click', e => {
      if (!userMenu.contains(e.target)) {
        userMenu.classList.remove('open');
        userBtn.setAttribute('aria-expanded', 'false');
      }
    });
  }

  // Tombol tampilkan / sembunyikan kata sandi
  document.querySelectorAll('[data-toggle-password]').forEach(btn => {
    btn.addEventListener('click', () => {
      const target = document.getElementById(btn.dataset.togglePassword);
      if (!target) return;
      const show = target.type === 'password';
      target.type = show ? 'text' : 'password';
      btn.setAttribute('aria-label', show ? 'Sembunyikan kata sandi' : 'Tampilkan kata sandi');
      const icon = btn.querySelector('i');
      if (icon) icon.className = show ? 'bi bi-eye-slash' : 'bi bi-eye';
    });
  });

  // Loading feedback pada form submit
  document.querySelectorAll('form[data-loading]').forEach(form => {
    form.addEventListener('submit', () => {
      const btn = form.querySelector('button[type="submit"], button:not([type])');
      if (!btn || btn.classList.contains('is-loading')) return;
      btn.classList.add('is-loading');
      btn.disabled = true;
      const label = btn.querySelector('.btn-label');
      if (label && btn.dataset.loadingText) label.textContent = btn.dataset.loadingText;
      const sp = document.createElement('span');
      sp.className = 'spinner';
      sp.setAttribute('aria-hidden', 'true');
      btn.prepend(sp);
    });
  });

  // Drop-zone file picker feedback
  document.querySelectorAll('.drop-zone').forEach(zone => {
    const input = zone.querySelector('input[type="file"]');
    const out = zone.querySelector('.file-names');
    if (!input || !out) return;
    const renderNames = () => {
      const files = Array.from(input.files || []);
      out.textContent = files.length
        ? (files.length === 1 ? files[0].name : `${files.length} file dipilih: ${files.map(f => f.name).slice(0, 3).join(', ')}${files.length > 3 ? '…' : ''}`)
        : '';
    };
    input.addEventListener('change', renderNames);
    zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('drag'); });
    zone.addEventListener('dragleave', () => zone.classList.remove('drag'));
    zone.addEventListener('drop', () => zone.classList.remove('drag'));
  });

  // Tutup alert
  document.querySelectorAll('.alert-k .close-x').forEach(btn => {
    btn.addEventListener('click', () => btn.closest('.alert-k')?.remove());
  });
})();
