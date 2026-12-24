/* Career Assistant — Shared Client Utilities */
(function () {
  'use strict';

  // Safe HTML escaping (prevents DOM XSS across all dynamic UI updates)
  function esc(val) {
    return String(val == null ? '' : val)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  // Theme management (Light / Dark)
  function getPreferredTheme() {
    const saved = localStorage.getItem('ca_theme');
    if (saved === 'dark' || saved === 'light') return saved;
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('ca_theme', theme);
    document.querySelectorAll('[data-theme-toggle]').forEach(function (btn) {
      const isDark = theme === 'dark';
      btn.setAttribute('aria-label', isDark ? 'Switch to light mode' : 'Switch to dark mode');
      btn.setAttribute('title', isDark ? 'Switch to light mode' : 'Switch to dark mode');
      btn.setAttribute('aria-pressed', isDark ? 'true' : 'false');
      const svg = btn.querySelector('svg');
      if (svg) {
        svg.innerHTML = isDark
          ? '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>'
          : '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>';
      }
    });
  }

  applyTheme(getPreferredTheme());

  // Accessible toast notifications (icon + soft background + coloured left edge)
  function toast(message, type) {
    let stack = document.getElementById('toast-stack');
    if (!stack) {
      stack = document.createElement('div');
      stack.id = 'toast-stack';
      stack.className = 'toast-stack';
      stack.setAttribute('aria-live', 'polite');
      document.body.appendChild(stack);
    }
    const kind = type || 'info';
    const iconSvg = kind === 'success'
      ? '<svg class="icon icon-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>'
      : kind === 'error'
      ? '<svg class="icon icon-sm" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>'
      : kind === 'warning'
      ? '<svg class="icon icon-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>'
      : '<svg class="icon icon-sm" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>';

    const el = document.createElement('div');
    el.className = 'toast ' + kind;
    el.setAttribute('role', 'status');
    el.innerHTML = iconSvg + '<span>' + esc(message) + '</span>';
    stack.appendChild(el);
    setTimeout(function () {
      el.remove();
    }, 3800);
  }

  // Fetch JSON helper
  async function apiJson(url, options) {
    const opts = Object.assign({ headers: {} }, options || {});
    if (opts.body && !(opts.body instanceof FormData) && typeof opts.body === 'object') {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(opts.body);
    }
    const res = await fetch(url, opts);
    let data = {};
    try {
      data = await res.json();
    } catch (e) {
      data = { success: false, error: 'Unexpected server response.' };
    }
    if (!res.ok && !data.error) {
      data.error = 'Request failed (' + res.status + ')';
    }
    return data;
  }

  // Clear legacy localStorage on sign-out so account switches never leak stale profile data
  function clearLocalUserCache() {
    try {
      localStorage.removeItem('careerAIState');
      localStorage.removeItem('careerAIInsights');
      localStorage.removeItem('careerAIAnalysis');
    } catch (e) {}
  }

  // Career Advisor Drawer (available on all authenticated workspace pages)
  function initAdvisorDrawer() {
    const drawer = document.getElementById('advisor-drawer');
    const backdrop = document.getElementById('drawer-backdrop');
    if (!drawer || !backdrop) return;

    const messagesEl = document.getElementById('advisor-messages');
    const form = document.getElementById('advisor-form');
    const input = document.getElementById('advisor-input');
    let loadedHistory = false;

    function openDrawer() {
      drawer.classList.add('open');
      backdrop.classList.add('open');
      drawer.setAttribute('aria-hidden', 'false');
      if (!loadedHistory) {
        loadedHistory = true;
        loadHistory();
      }
      if (input) setTimeout(function () { input.focus(); }, 120);
    }

    function closeDrawer() {
      drawer.classList.remove('open');
      backdrop.classList.remove('open');
      drawer.setAttribute('aria-hidden', 'true');
    }

    function appendBubble(text, role) {
      if (!messagesEl) return;
      const div = document.createElement('div');
      div.className = 'chat-bubble ' + (role === 'user' ? 'chat-user' : 'chat-bot');
      div.textContent = text;
      messagesEl.appendChild(div);
      messagesEl.scrollTop = messagesEl.scrollHeight;
    }

    async function loadHistory() {
      try {
        const data = await apiJson('/api/mentor/history');
        if (data.success && Array.isArray(data.history) && data.history.length > 0) {
          messagesEl.innerHTML = '';
          data.history.forEach(function (item) {
            if (item.question) appendBubble(item.question, 'user');
            if (item.response) appendBubble(item.response, 'bot');
          });
        }
      } catch (e) {}
    }

    async function sendQuestion(q) {
      const question = String(q || '').trim();
      if (!question) return;
      appendBubble(question, 'user');
      const thinking = document.createElement('div');
      thinking.className = 'chat-bubble chat-bot';
      thinking.textContent = 'Reviewing your workspace profile...';
      messagesEl.appendChild(thinking);
      messagesEl.scrollTop = messagesEl.scrollHeight;

      try {
        const res = await apiJson('/api/mentor/ask', { method: 'POST', body: { question: question } });
        thinking.remove();
        if (res.success && res.response) {
          appendBubble(res.response, 'bot');
        } else {
          appendBubble(res.error || 'Could not reach the advisor right now.', 'bot');
        }
      } catch (err) {
        thinking.remove();
        appendBubble('Network error while contacting the advisor.', 'bot');
      }
    }

    document.querySelectorAll('[data-open-advisor]').forEach(function (btn) {
      btn.addEventListener('click', openDrawer);
    });
    document.querySelectorAll('[data-close-advisor]').forEach(function (btn) {
      btn.addEventListener('click', closeDrawer);
    });
    backdrop.addEventListener('click', closeDrawer);

    document.querySelectorAll('[data-advisor-prompt]').forEach(function (chip) {
      chip.addEventListener('click', function () {
        sendQuestion(chip.getAttribute('data-advisor-prompt'));
      });
    });

    if (form) {
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        const val = input.value.trim();
        if (!val) return;
        input.value = '';
        sendQuestion(val);
      });
    }

    window.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && drawer.classList.contains('open')) {
        closeDrawer();
      }
    });
  }

  // DOM Ready bindings
  document.addEventListener('DOMContentLoaded', function () {
    // Clean legacy localStorage if redirected after logout
    const params = new URLSearchParams(window.location.search);
    if (params.get('logged_out') === '1') {
      clearLocalUserCache();
    }

    // Theme toggle buttons
    document.querySelectorAll('[data-theme-toggle]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const current = document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
        applyTheme(current === 'dark' ? 'light' : 'dark');
      });
    });

    // Header soft shadow on scroll (base.html)
    const siteHeader = document.querySelector('.site-header');
    if (siteHeader) {
      const onScroll = function () {
        siteHeader.classList.toggle('scrolled', window.scrollY > 8);
      };
      onScroll();
      window.addEventListener('scroll', onScroll, { passive: true });
    }

    // Clear local cache on logout clicks
    document.querySelectorAll('a[href*="/auth/logout"]').forEach(function (link) {
      link.addEventListener('click', clearLocalUserCache);
    });

    // Public full-height mobile menu toggle
    const navToggle = document.getElementById('mobile-nav-toggle');
    const siteNav = document.getElementById('site-nav');
    const navBackdrop = document.getElementById('mobile-nav-backdrop');
    if (navToggle && siteNav) {
      function closeMobileNav() {
        siteNav.classList.remove('open');
        navToggle.setAttribute('aria-expanded', 'false');
        if (navBackdrop) navBackdrop.classList.remove('open');
        document.body.style.overflow = '';
      }
      function toggleMobileNav() {
        const opening = !siteNav.classList.contains('open');
        siteNav.classList.toggle('open', opening);
        navToggle.setAttribute('aria-expanded', opening ? 'true' : 'false');
        if (navBackdrop) navBackdrop.classList.toggle('open', opening);
        document.body.style.overflow = opening ? 'hidden' : '';
      }
      navToggle.addEventListener('click', toggleMobileNav);
      if (navBackdrop) navBackdrop.addEventListener('click', closeMobileNav);
      siteNav.querySelectorAll('a').forEach(function (a) {
        a.addEventListener('click', closeMobileNav);
      });
      window.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && siteNav.classList.contains('open')) closeMobileNav();
      });
    }

    // Workspace sliding sidebar toggle on phones/tablets
    const sideToggle = document.getElementById('sidebar-toggle');
    const sidebar = document.getElementById('app-sidebar');
    const sideBackdrop = document.getElementById('sidebar-backdrop');
    if (sideToggle && sidebar) {
      function closeSidebar() {
        sidebar.classList.remove('open');
        sideToggle.setAttribute('aria-expanded', 'false');
        if (sideBackdrop) sideBackdrop.classList.remove('open');
      }
      sideToggle.addEventListener('click', function () {
        const opening = !sidebar.classList.contains('open');
        sidebar.classList.toggle('open', opening);
        sideToggle.setAttribute('aria-expanded', opening ? 'true' : 'false');
        if (sideBackdrop) sideBackdrop.classList.toggle('open', opening);
      });
      if (sideBackdrop) sideBackdrop.addEventListener('click', closeSidebar);
      sidebar.querySelectorAll('a').forEach(function (a) {
        a.addEventListener('click', closeSidebar);
      });
      document.addEventListener('click', function (e) {
        if (window.innerWidth <= 1024 && sidebar.classList.contains('open') && !sidebar.contains(e.target) && !sideToggle.contains(e.target)) {
          closeSidebar();
        }
      });
      window.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && sidebar.classList.contains('open')) closeSidebar();
      });
    }

    initAdvisorDrawer();
  });

  window.CA = {
    esc: esc,
    toast: toast,
    apiJson: apiJson,
    clearLocalUserCache: clearLocalUserCache,
    applyTheme: applyTheme,
  };
})();
