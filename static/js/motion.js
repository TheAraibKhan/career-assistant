/* Scroll reveal and the home page example. Content stays visible without this file. */
(function () {
  var still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (still || !('IntersectionObserver' in window)) return;

  var watcher = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (entry.isIntersecting) {
        entry.target.classList.add('in');
        watcher.unobserve(entry.target);
      }
    });
  }, { threshold: 0.15 });
  document.querySelectorAll('[data-reveal]').forEach(function (el) {
    el.classList.add('reveal');
    watcher.observe(el);
  });

  // Home example: tick the tasks one by one, once.
  var tasks = Array.prototype.slice.call(document.querySelectorAll('[data-demo-task]'));
  if (!tasks.length) return;
  tasks.forEach(function (t) { t.classList.remove('is-done'); });
  tasks.forEach(function (task, i) {
    window.setTimeout(function () { task.classList.add('is-done'); }, 1400 + i * 900);
  });
})();
