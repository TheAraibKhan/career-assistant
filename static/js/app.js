/* =====================================================================
   Career Assistant — Vanilla JS (loaded with defer)
   Strictly no innerHTML with user text. Reduced-motion friendly.
   ===================================================================== */

(function () {
  'use strict';

  var reduceMotionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
  var finePointerQuery = window.matchMedia('(pointer: fine)');
  var desktopQuery = window.matchMedia('(min-width: 900px)');

  function prefersReducedMotion() {
    return reduceMotionQuery.matches;
  }

  /* -------------------------------------------------------------------
     Theme toggle (defaults to system prefers-color-scheme when unset)
     ------------------------------------------------------------------- */
  function initThemeToggle() {
    var buttons = document.querySelectorAll('[data-theme-toggle]');
    if (!buttons.length) return;

    function isDarkNow() {
      var explicit = document.documentElement.getAttribute('data-theme');
      if (explicit === 'dark') return true;
      if (explicit === 'light') return false;
      return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    }

    function syncLabel(btn) {
      var dark = isDarkNow();
      btn.setAttribute('aria-pressed', dark ? 'true' : 'false');
      btn.setAttribute('aria-label', dark ? 'Switch to light theme' : 'Switch to dark theme');
      btn.setAttribute('title', dark ? 'Switch to light theme' : 'Switch to dark theme');
    }

    buttons.forEach(function (btn) {
      syncLabel(btn);
      btn.addEventListener('click', function () {
        var next = isDarkNow() ? 'light' : 'dark';
        document.documentElement.setAttribute('data-theme', next);
        try {
          localStorage.setItem('ca_theme', next);
        } catch (e) {
          /* storage unavailable */
        }
        buttons.forEach(syncLabel);
      });
    });
  }

  /* -------------------------------------------------------------------
     PHASE 3: Hero score count-up (0 -> 72, 1.9s..2.7s, rAF + textContent)
     ------------------------------------------------------------------- */
  function initHeroScoreCounter() {
    var scoreEl = document.getElementById('hero-sample-score');
    if (!scoreEl) return;

    var target = parseInt(scoreEl.getAttribute('data-target-score') || '72', 10);
    if (isNaN(target)) target = 72;

    // Reduced motion: keep finished score immediately
    if (prefersReducedMotion()) {
      scoreEl.textContent = String(target);
      return;
    }

    var started = false;
    scoreEl.textContent = '0';

    var delayTimer = window.setTimeout(function () {
      if (prefersReducedMotion()) {
        scoreEl.textContent = String(target);
        return;
      }
      started = true;
      var duration = 800;
      var startTime = null;

      function step(ts) {
        if (startTime === null) startTime = ts;
        var elapsed = ts - startTime;
        var progress = Math.min(1, elapsed / duration);
        var eased = 1 - Math.pow(1 - progress, 3);
        var val = Math.round(target * eased);
        scoreEl.textContent = String(val);
        if (progress < 1) {
          window.requestAnimationFrame(step);
        } else {
          scoreEl.textContent = String(target);
        }
      }
      window.requestAnimationFrame(step);
    }, 1900);

    // Safety: guarantee final value even if tab was hidden during initial timer
    window.setTimeout(function () {
      if (!started || scoreEl.textContent !== String(target)) {
        window.clearTimeout(delayTimer);
        scoreEl.textContent = String(target);
      }
    }, 3200);
  }

  /* -------------------------------------------------------------------
     PHASE 3: Pointer tilt (at most 4 deg, eased, off on touch / reduced motion)
     ------------------------------------------------------------------- */
  function initHeroPointerTilt() {
    var desk = document.querySelector('.hero-section .desk');
    var stack = desk ? desk.querySelector('.stack') : null;
    if (!desk || !stack) return;

    var baseX = 8;
    var baseY = -14;
    var maxTilt = 4;
    var curX = baseX;
    var curY = baseY;
    var targetX = baseX;
    var targetY = baseY;
    var rafId = null;
    var ready = false;

    function tiltAllowed() {
      return (
        ready &&
        finePointerQuery.matches &&
        !prefersReducedMotion() &&
        desktopQuery.matches
      );
    }

    function renderTilt() {
      var dx = targetX - curX;
      var dy = targetY - curY;
      curX += dx * 0.14;
      curY += dy * 0.14;
      stack.style.transform = 'rotateX(' + curX.toFixed(2) + 'deg) rotateY(' + curY.toFixed(2) + 'deg)';
      if (Math.abs(dx) > 0.02 || Math.abs(dy) > 0.02) {
        rafId = window.requestAnimationFrame(renderTilt);
      } else {
        rafId = null;
      }
    }

    function startLoop() {
      if (rafId === null) {
        rafId = window.requestAnimationFrame(renderTilt);
      }
    }

    // Wait for initial 0.5s settle animation before enabling pointer tilt
    window.setTimeout(function () {
      ready = true;
    }, 560);

    desk.addEventListener('pointermove', function (e) {
      if (!tiltAllowed() || e.pointerType === 'touch') return;
      var rect = desk.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      var nx = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      var ny = ((e.clientY - rect.top) / rect.height) * 2 - 1;
      nx = Math.max(-1, Math.min(1, nx));
      ny = Math.max(-1, Math.min(1, ny));
      targetX = baseX - ny * maxTilt;
      targetY = baseY + nx * maxTilt;
      startLoop();
    });

    desk.addEventListener('pointerleave', function () {
      if (!tiltAllowed()) return;
      targetX = baseX;
      targetY = baseY;
      startLoop();
    });

    function resetIfDisabled() {
      if (!desktopQuery.matches || prefersReducedMotion() || !finePointerQuery.matches) {
        targetX = baseX;
        targetY = baseY;
        curX = baseX;
        curY = baseY;
        stack.style.transform = '';
      }
    }

    window.addEventListener('resize', resetIfDisabled, { passive: true });
  }

  /* -------------------------------------------------------------------
     Toast & safe API helpers (used by secondary workspace pages)
     ------------------------------------------------------------------- */
  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function toast(message, kind) {
    var stack = document.getElementById('toast-stack');
    if (!stack) return;
    var item = document.createElement('div');
    item.className = 'toast-item' + (kind ? ' ' + kind : '');
    item.setAttribute('role', 'status');
    item.textContent = String(message || '');
    stack.appendChild(item);
    window.setTimeout(function () {
      if (item.parentNode) item.parentNode.removeChild(item);
    }, 3200);
  }

  function getCsrfToken() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute('content') || '' : '';
  }

  async function apiJson(url, opts) {
    opts = opts || {};
    var method = String(opts.method || 'GET').toUpperCase();
    var headers = Object.assign({ Accept: 'application/json' }, opts.headers || {});
    if (method !== 'GET' && method !== 'HEAD' && !headers['X-CSRFToken'] && !headers['X-CSRF-Token']) {
      var token = getCsrfToken();
      if (token) headers['X-CSRFToken'] = token;
    }
    var fetchOpts = {
      method: method,
      headers: headers,
      credentials: 'same-origin'
    };
    if (opts.body !== undefined) {
      if (opts.body instanceof FormData) {
        fetchOpts.body = opts.body;
      } else if (typeof opts.body === 'string') {
        headers['Content-Type'] = 'application/json';
        fetchOpts.body = opts.body;
      } else {
        headers['Content-Type'] = 'application/json';
        fetchOpts.body = JSON.stringify(opts.body);
      }
    }
    var resp = await fetch(url, fetchOpts);
    var data = null;
    try {
      data = await resp.json();
    } catch (e) {
      data = { success: false, error: 'Unexpected server response.' };
    }
    if (!resp.ok && data && data.success === undefined) {
      data.success = false;
    }
    return data;
  }

  function clearLocalUserCache(uid) {
    try {
      if (uid) {
        localStorage.removeItem(historyStorageKey(uid));
        return;
      }
      var keysToRemove = [];
      for (var i = 0; i < localStorage.length; i++) {
        var k = localStorage.key(i);
        if (k && k.indexOf('ca_check_history_') === 0) {
          keysToRemove.push(k);
        }
      }
      keysToRemove.forEach(function (k) {
        localStorage.removeItem(k);
      });
    } catch (e) {
      /* storage unavailable */
    }
  }

  function initCsrfForms() {
    var token = getCsrfToken();
    if (!token) return;
    var forms = document.querySelectorAll('form');
    forms.forEach(function (form) {
      var method = (form.getAttribute('method') || 'GET').toUpperCase();
      if (method !== 'POST') return;
      if (!form.querySelector('input[name="csrf_token"]')) {
        var inp = document.createElement('input');
        inp.type = 'hidden';
        inp.name = 'csrf_token';
        inp.value = token;
        form.appendChild(inp);
      }
    });
  }

  /* Sign out clears the saved resume check history, so a shared computer keeps nothing. */
  function initSignOutCleanup() {
    var forms = document.querySelectorAll('.header-signout-form');
    forms.forEach(function (form) {
      form.addEventListener('submit', function () {
        clearLocalUserCache();
      });
    });
  }

  window.CA = {
    esc: esc,
    toast: toast,
    apiJson: apiJson,
    csrfToken: getCsrfToken,
    clearLocalUserCache: clearLocalUserCache
  };

  /* -------------------------------------------------------------------
     Per-user Resume Check History (localStorage, newest first)
     ------------------------------------------------------------------- */
  function historyStorageKey(uid) {
    return 'ca_check_history_' + String(uid || 'anon');
  }

  function readCheckHistory(uid) {
    try {
      var raw = localStorage.getItem(historyStorageKey(uid));
      if (!raw) return [];
      var parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed : [];
    } catch (e) {
      return [];
    }
  }

  function writeCheckHistory(uid, list) {
    try {
      localStorage.setItem(historyStorageKey(uid), JSON.stringify(list.slice(0, 20)));
    } catch (e) {
      /* storage unavailable */
    }
  }

  function appendCheckHistory(uid, entry) {
    if (!uid || !entry || typeof entry.ats_score !== 'number') return;
    var list = readCheckHistory(uid);
    list.unshift(entry);
    writeCheckHistory(uid, list);
  }

  /* Expose for resume_lab inline script if needed */
  window.CA.history = {
    read: readCheckHistory,
    append: appendCheckHistory
  };

  /* -------------------------------------------------------------------
     PHASE 6: Paper Tray Drop Zone filename feedback
     ------------------------------------------------------------------- */
  function initPaperTray() {
    var tray = document.getElementById('paper-tray');
    var input = document.getElementById('resume-file');
    var nameEl = document.getElementById('tray-filename');
    if (!tray || !input || !nameEl) return;

    function showFileName(file) {
      if (file && file.name) {
        nameEl.textContent = 'Selected file: ' + file.name;
        nameEl.classList.add('has-file');
      } else {
        nameEl.textContent = 'No file chosen. PDF, DOCX, or TXT up to 8 MB.';
        nameEl.classList.remove('has-file');
      }
    }

    input.addEventListener('change', function () {
      var f = input.files && input.files[0] ? input.files[0] : null;
      showFileName(f);
    });

    tray.addEventListener('dragover', function (e) {
      e.preventDefault();
      tray.classList.add('is-dragover');
    });

    tray.addEventListener('dragleave', function () {
      tray.classList.remove('is-dragover');
    });

    tray.addEventListener('drop', function (e) {
      e.preventDefault();
      tray.classList.remove('is-dragover');
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
        try {
          input.files = e.dataTransfer.files;
        } catch (err) {
          /* browsers restricting programmatic FileList assignment */
        }
        showFileName(e.dataTransfer.files[0]);
      }
    });
  }

  /* -------------------------------------------------------------------
     PHASE 7: Dashboard SVG Score Trend Line & History Sync
     history is newest first; reverse for chart; draw 0..100 once when >=2
     ------------------------------------------------------------------- */
  function initDashboardHistory() {
    var root = document.getElementById('dashboard-root');
    if (!root) return;

    var uid = root.getAttribute('data-user-id');
    var serverScore = parseInt(root.getAttribute('data-server-score') || '0', 10);
    var serverDate = root.getAttribute('data-server-date') || '';
    var serverRole = root.getAttribute('data-server-role') || 'General check';
    var serverFix = root.getAttribute('data-server-fix') || '';
    if (!uid) return;

    var history = readCheckHistory(uid);

    // If server has a latest saved ATS score that isn't recorded first in local history, merge it
    if (serverScore > 0) {
      var alreadyFirst =
        history.length > 0 &&
        history[0].ats_score === serverScore &&
        (!serverDate || history[0].date === serverDate);
      if (!alreadyFirst) {
        history.unshift({
          ats_score: serverScore,
          grade: serverScore >= 80 ? 'Excellent' : serverScore >= 65 ? 'Good' : serverScore >= 45 ? 'Needs Work' : 'Critical',
          target_role: serverRole,
          next_fix: serverFix,
          date: serverDate || new Date().toISOString().slice(0, 16).replace('T', ' ')
        });
      }
    }

    if (!history.length) return;

    // Compute latest, best recent, and next fix
    var latest = history[0];
    var best = latest.ats_score;
    for (var i = 1; i < history.length; i++) {
      if (typeof history[i].ats_score === 'number' && history[i].ats_score > best) {
        best = history[i].ats_score;
      }
    }

    var emptyEl = document.getElementById('dash-empty-state');
    var headerCtaEl = document.getElementById('dash-header-cta');
    var contentEl = document.getElementById('dash-checks-content');
    if (emptyEl) emptyEl.hidden = true;
    if (headerCtaEl) headerCtaEl.hidden = false;
    if (contentEl) contentEl.hidden = false;

    var latestEl = document.getElementById('dash-latest-score');
    var bestEl = document.getElementById('dash-best-score');
    var fixEl = document.getElementById('dash-next-fix');
    if (latestEl) latestEl.textContent = String(latest.ats_score);
    if (bestEl) bestEl.textContent = String(best);
    if (fixEl) {
      var fixText = (latest.next_fix || serverFix || '').trim();
      if (fixText) fixEl.textContent = fixText;
    }

    // Populate Recent checks table using pure DOM (no innerHTML)
    var tbody = document.getElementById('recent-checks-tbody');
    if (tbody) {
      while (tbody.firstChild) tbody.removeChild(tbody.firstChild);
      history.forEach(function (item) {
        var tr = document.createElement('tr');

        var tdDate = document.createElement('td');
        tdDate.textContent = String(item.date || '—');
        tr.appendChild(tdDate);

        var tdScore = document.createElement('td');
        tdScore.className = 'tabular';
        var strong = document.createElement('strong');
        strong.textContent = String(item.ats_score) + ' / 100';
        tdScore.appendChild(strong);
        tr.appendChild(tdScore);

        var tdGrade = document.createElement('td');
        tdGrade.textContent = String(item.grade || '—');
        tr.appendChild(tdGrade);

        var tdRole = document.createElement('td');
        tdRole.textContent = String(item.target_role || 'General check');
        tr.appendChild(tdRole);

        tbody.appendChild(tr);
      });
    }

    // Draw inline SVG line chart ONLY when >= 2 checks (reversed: oldest -> newest)
    var chartSection = document.getElementById('dash-chart-section');
    var svg = document.getElementById('dash-trend-svg');
    var captionEl = document.getElementById('dash-chart-caption');

    if (history.length >= 2 && chartSection && svg) {
      chartSection.hidden = false;
      var ordered = history.slice().reverse();
      var w = 600;
      var h = 160;
      var padL = 40;
      var padR = 24;
      var padT = 16;
      var padB = 28;
      var plotW = w - padL - padR;
      var plotH = h - padT - padB;

      var ns = 'http://www.w3.org/2000/svg';
      while (svg.firstChild) svg.removeChild(svg.firstChild);

      var oldestScore = ordered[0].ats_score;
      var newestScore = ordered[ordered.length - 1].ats_score;
      var labelText =
        'ATS score trend across ' +
        ordered.length +
        ' checks, from ' +
        oldestScore +
        ' to ' +
        newestScore +
        ' out of 100.';

      var titleEl = document.createElementNS(ns, 'title');
      titleEl.textContent = labelText;
      svg.appendChild(titleEl);

      if (captionEl) captionEl.textContent = labelText;

      // Horizontal reference rules at 100, 50, 0 (scale strictly 0..100)
      [100, 50, 0].forEach(function (val) {
        var y = padT + ((100 - val) / 100) * plotH;
        var line = document.createElementNS(ns, 'line');
        line.setAttribute('x1', String(padL));
        line.setAttribute('x2', String(w - padR));
        line.setAttribute('y1', String(y));
        line.setAttribute('y2', String(y));
        line.setAttribute('class', 'chart-guide');
        svg.appendChild(line);

        var txt = document.createElementNS(ns, 'text');
        txt.setAttribute('x', '0');
        txt.setAttribute('y', String(y + 4));
        txt.setAttribute('class', 'chart-axis-text');
        txt.textContent = String(val);
        svg.appendChild(txt);
      });

      var points = ordered.map(function (item, idx) {
        var x = padL + (ordered.length === 1 ? 0 : (idx / (ordered.length - 1)) * plotW);
        var clamped = Math.max(0, Math.min(100, Number(item.ats_score) || 0));
        var y = padT + ((100 - clamped) / 100) * plotH;
        return { x: x, y: y, score: clamped };
      });

      var poly = document.createElementNS(ns, 'polyline');
      poly.setAttribute(
        'points',
        points
          .map(function (pt) {
            return pt.x.toFixed(1) + ',' + pt.y.toFixed(1);
          })
          .join(' ')
      );
      poly.setAttribute('class', 'chart-line');
      svg.appendChild(poly);

      points.forEach(function (pt, idx) {
        var dot = document.createElementNS(ns, 'circle');
        dot.setAttribute('cx', pt.x.toFixed(1));
        dot.setAttribute('cy', pt.y.toFixed(1));
        dot.setAttribute('r', idx === points.length - 1 ? '4.5' : '3.5');
        dot.setAttribute('class', idx === points.length - 1 ? 'chart-dot-last' : 'chart-dot');
        svg.appendChild(dot);
      });
    } else if (chartSection) {
      chartSection.hidden = true;
    }
  }

  /* -------------------------------------------------------------------
     Signed-in menu: collapses into one button on small screens
     ------------------------------------------------------------------- */
  function initAppMenu() {
    var toggle = document.getElementById('app-menu-toggle');
    var menu = document.getElementById('app-menu');
    if (!toggle || !menu) return;

    // Without JavaScript the menu stays visible. With it, small screens start collapsed.
    menu.classList.add('is-collapsible');
    toggle.setAttribute('aria-expanded', 'false');

    toggle.addEventListener('click', function () {
      var open = menu.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }


  /* -------------------------------------------------------------------
     Instant task toggle on /app/plan (progressive enhancement)
     ------------------------------------------------------------------- */
  function initPlanTaskToggles() {
    var forms = document.querySelectorAll('.guide-task-form[data-task-code]');
    if (!forms.length) return;

    forms.forEach(function (form) {
      form.addEventListener('submit', async function (e) {
        e.preventDefault();
        var code = form.getAttribute('data-task-code');
        var btn = form.querySelector('button[type="submit"]');
        var fd = new FormData(form);
        if (btn) btn.disabled = true;

        try {
          var resp = await fetch(form.getAttribute('action'), {
            method: 'POST',
            headers: {
              'X-Requested-With': 'XMLHttpRequest',
              'Accept': 'application/json',
              'X-CSRFToken': window.CA && window.CA.csrfToken ? window.CA.csrfToken() : ''
            },
            body: fd
          });
          var data = await resp.json();
          if (!resp.ok || !data || !data.success) {
            if (window.CA && window.CA.toast) window.CA.toast((data && data.error) || 'Could not update task.', 'error');
            return;
          }

          var isDone = Boolean(data.done);
          document.querySelectorAll('.guide-task[data-task-code="' + code + '"]').forEach(function (row) {
            row.classList.toggle('done', isDone);
            var meta = row.querySelector('.guide-task-meta');
            if (meta) meta.hidden = !isDone;
            var doneInput = row.querySelector('input[name="done"]');
            if (doneInput) doneInput.value = isDone ? '0' : '1';
            var rowBtn = row.querySelector('button[type="submit"]');
            if (rowBtn) rowBtn.textContent = isDone ? 'Mark not done' : 'Mark done';
          });

          var progLabel = document.getElementById('plan-progress-label');
          var progFill = document.getElementById('plan-progress-fill');
          if (progLabel && typeof data.done_count === 'number' && typeof data.total_count === 'number') {
            progLabel.textContent = data.done_count + ' of ' + data.total_count + ' tasks done.';
          }
          if (progFill && data.total_count > 0) {
            progFill.style.width = Math.floor((data.done_count * 100) / data.total_count) + '%';
          }
        } catch (err) {
          form.submit();
        } finally {
          if (btn) btn.disabled = false;
        }
      });
    });
  }


  /* -------------------------------------------------------------------
     Subtle 3D desk tilt on Auth sheet stack (max 2deg, desktop fine pointer only)
     ------------------------------------------------------------------- */
  function initAuthSheetTilt() {
    var desk = document.querySelector('.auth-desk');
    var stack = desk ? desk.querySelector('.auth-stack') : null;
    if (!desk || !stack) return;
    if (!finePointerQuery.matches || prefersReducedMotion() || !desktopQuery.matches) return;

    var maxTilt = 2;
    var curX = 0, curY = 0, targetX = 0, targetY = 0, rafId = null;

    function render() {
      curX += (targetX - curX) * 0.14;
      curY += (targetY - curY) * 0.14;
      stack.style.transform = 'rotateX(' + curX.toFixed(2) + 'deg) rotateY(' + curY.toFixed(2) + 'deg)';
      if (Math.abs(targetX - curX) > 0.02 || Math.abs(targetY - curY) > 0.02) {
        rafId = window.requestAnimationFrame(render);
      } else {
        rafId = null;
      }
    }

    function schedule() {
      if (!rafId) rafId = window.requestAnimationFrame(render);
    }

    desk.addEventListener('pointermove', function (e) {
      if (!finePointerQuery.matches || prefersReducedMotion() || !desktopQuery.matches) return;
      var rect = desk.getBoundingClientRect();
      var nx = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
      var ny = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
      targetY = Math.max(-maxTilt, Math.min(maxTilt, nx * maxTilt));
      targetX = Math.max(-maxTilt, Math.min(maxTilt, -ny * maxTilt));
      schedule();
    });

    desk.addEventListener('pointerleave', function () {
      targetX = 0;
      targetY = 0;
      schedule();
    });
  }


  /* -------------------------------------------------------------------
     Editorial Folio Auth: password toggle, live Caveat notes & 3D tilt
     ------------------------------------------------------------------- */
  function initFolioAuth() {
    // Password show/hide toggles
    document.querySelectorAll('[data-pw-toggle]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var inp = document.getElementById(btn.getAttribute('data-pw-toggle'));
        if (!inp) return;
        var show = inp.type === 'password';
        inp.type = show ? 'text' : 'password';
        btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
      });
    });

    function markField(input, noteEl, ok, msg, isErr) {
      input.classList.toggle('is-valid', Boolean(ok));
      input.classList.toggle('is-invalid', Boolean(isErr));
      var shell = input.closest('.folio-input-shell');
      var chk = shell ? shell.querySelector('.field-check') : null;
      if (chk) chk.classList.toggle('is-show', Boolean(ok));
      if (noteEl) {
        noteEl.textContent = msg || '';
        noteEl.classList.toggle('is-err', Boolean(isErr));
        noteEl.classList.toggle('is-show', Boolean(ok || isErr));
      }
    }

    document.querySelectorAll('[data-validate-name]').forEach(function (inp) {
      var note = document.getElementById(inp.getAttribute('data-validate-name'));
      inp.addEventListener('input', function () {
        var v = inp.value.trim();
        markField(inp, note, v.length >= 2, 'looks good', false);
      });
    });

    document.querySelectorAll('[data-validate-email]').forEach(function (inp) {
      var note = document.getElementById(inp.getAttribute('data-validate-email'));
      inp.addEventListener('input', function () {
        var ok = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(inp.value.trim());
        markField(inp, note, ok, 'valid email', false);
      });
    });

    var meter = document.querySelector('[data-pw-meter]');
    var pwField = document.querySelector('[data-strength-note]');
    var confirmField = document.querySelector('[data-confirm-for]');

    function checkConfirm() {
      if (!confirmField) return;
      var target = document.getElementById(confirmField.getAttribute('data-confirm-for'));
      var note = document.getElementById(confirmField.getAttribute('data-confirm-note'));
      if (!confirmField.value) {
        markField(confirmField, note, false, '', false);
        return;
      }
      var ok = confirmField.value.length >= 8 && target && confirmField.value === target.value;
      markField(confirmField, note, ok, ok ? 'matches' : 'does not match', !ok);
    }

    if (pwField && meter) {
      var note = document.getElementById(pwField.getAttribute('data-strength-note'));
      var spans = meter.querySelectorAll('span');
      pwField.addEventListener('input', function () {
        var v = pwField.value;
        var s = 0;
        if (v.length >= 8) s++;
        if (/[a-z]/.test(v) && /[A-Z]/.test(v)) s++;
        if (/[0-9]/.test(v)) s++;
        if (/[^A-Za-z0-9]/.test(v) || v.length >= 12) s++;
        spans.forEach(function (el, i) {
          el.className = i < s ? (s <= 1 ? 'w' : (s <= 2 ? 'f' : 's')) : '';
        });
        if (!v) {
          if (note) note.classList.remove('is-show', 'is-err');
          pwField.classList.remove('is-valid', 'is-invalid');
        } else if (s <= 1) {
          markField(pwField, note, false, 'add more characters', true);
        } else if (s === 2) {
          markField(pwField, note, true, 'fair — add a number', false);
        } else {
          markField(pwField, note, true, 'strong', false);
        }
        if (confirmField && confirmField.value) checkConfirm();
      });
    }

    if (confirmField) {
      confirmField.addEventListener('input', checkConfirm);
    }

    // Multi-layer 3D parallax folio tilt (<= 3.2deg, pauses while typing)
    var desk = document.querySelector('[data-folio-desk]');
    var stack = document.querySelector('[data-folio-stack]');
    var back = document.querySelector('[data-folio-back]');
    var mid = document.querySelector('[data-folio-mid]');
    if (!desk || !stack || prefersReducedMotion() || !finePointerQuery.matches) return;

    var wideQuery = window.matchMedia('(min-width: 720px)');
    var typing = false;
    var cx = 1.2, cy = -1.8, tx = 1.2, ty = -1.8, rafId = null;

    document.addEventListener('focusin', function (e) {
      if (e.target && e.target.matches('input')) { typing = true; tx = 0; ty = 0; schedule(); }
    });
    document.addEventListener('focusout', function () {
      typing = false;
      tx = 1.2;
      ty = -1.8;
      schedule();
    });

    function render() {
      if (!wideQuery.matches) {
        stack.style.transform = '';
        rafId = null;
        return;
      }
      cx += (tx - cx) * 0.12;
      cy += (ty - cy) * 0.12;
      stack.style.transform = 'rotateX(' + cx.toFixed(2) + 'deg) rotateY(' + cy.toFixed(2) + 'deg)';
      if (mid) mid.style.transform = 'translate3d(' + (-10 - cy * 1.6).toFixed(1) + 'px,' + (6 + cx * 1.4).toFixed(1) + 'px,-16px) rotate(' + (-1.7 - cy * 0.14).toFixed(2) + 'deg)';
      if (back) back.style.transform = 'translate3d(' + (cy * 2.2).toFixed(1) + 'px,' + (-cx * 1.8).toFixed(1) + 'px,-34px) rotate(' + (1.1 + cy * 0.12).toFixed(2) + 'deg)';
      if (Math.abs(tx - cx) > 0.02 || Math.abs(ty - cy) > 0.02) {
        rafId = window.requestAnimationFrame(render);
      } else {
        rafId = null;
      }
    }

    function schedule() {
      if (!rafId) rafId = window.requestAnimationFrame(render);
    }

    desk.addEventListener('pointermove', function (e) {
      if (!wideQuery.matches || typing || prefersReducedMotion() || !finePointerQuery.matches) return;
      var r = desk.getBoundingClientRect();
      var nx = Math.max(-1.1, Math.min(1.1, ((e.clientX - r.left) / r.width - 0.5) * 2));
      var ny = Math.max(-1.1, Math.min(1.1, ((e.clientY - r.top) / r.height - 0.5) * 2));
      ty = nx * 3.2;
      tx = -ny * 2.8;
      schedule();
    });

    desk.addEventListener('pointerleave', function () {
      if (!typing) {
        tx = 1.2;
        ty = -1.8;
        schedule();
      }
    });
  }

  /* Boot on DOMContentLoaded */
  document.addEventListener('DOMContentLoaded', function () {
    initCsrfForms();
    initSignOutCleanup();
    initThemeToggle();
    initAppMenu();
    initHeroScoreCounter();
    initHeroPointerTilt();
    initAuthSheetTilt();
    initFolioAuth();
    initPaperTray();
    initDashboardHistory();
    initPlanTaskToggles();
  });
})();
