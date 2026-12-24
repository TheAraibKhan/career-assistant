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
      btn.setAttribute('aria-label', theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode');
      btn.setAttribute('title', theme === 'dark' ? 'Light mode' : 'Dark mode');
      const svg = btn.querySelector('svg');
      if (svg) {
        svg.innerHTML = theme === 'dark'
          ? '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>'
          : '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>';
      }
    });
  }

  applyTheme(getPreferredTheme());

  // Toast notifications
  function toast(message, type) {
    let stack = document.getElementById('toast-stack');
    if (!stack) {
      stack = document.createElement('div');
      stack.id = 'toast-stack';
      stack.className = 'toast-stack';
      stack.setAttribute('aria-live', 'polite');
      document.body.appendChild(stack);
    }
    const el = document.createElement('div');
    el.className = 'toast ' + (type || 'info');
    el.textContent = message;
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
      if (!loadedHistory) {
        loadedHistory = true;
        loadHistory();
      }
      if (input) setTimeout(function () { input.focus(); }, 120);
    }

    function closeDrawer() {
      drawer.classList.remove('open');
      backdrop.classList.remove('open');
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

    // Clear local cache on logout clicks
    document.querySelectorAll('a[href*="/auth/logout"]').forEach(function (link) {
      link.addEventListener('click', clearLocalUserCache);
    });

    // Public mobile menu toggle
    const navToggle = document.getElementById('mobile-nav-toggle');
    const siteNav = document.getElementById('site-nav');
    if (navToggle && siteNav) {
      navToggle.addEventListener('click', function () {
        siteNav.classList.toggle('open');
      });
    }

    // Workspace mobile sidebar toggle
    const sideToggle = document.getElementById('sidebar-toggle');
    const sidebar = document.getElementById('app-sidebar');
    if (sideToggle && sidebar) {
      sideToggle.addEventListener('click', function () {
        sidebar.classList.toggle('open');
      });
      document.addEventListener('click', function (e) {
        if (window.innerWidth <= 820 && sidebar.classList.contains('open') && !sidebar.contains(e.target) && !sideToggle.contains(e.target)) {
          sidebar.classList.remove('open');
        }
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
