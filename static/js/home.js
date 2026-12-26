(function () {
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var stage = document.querySelector('[data-resume-stage]');
  var score = document.querySelector('[data-score-count]');
  if (reduce) return;
  if (score) {
    var target = Number(score.getAttribute('data-score-count')) || 78;
    var start = performance.now();
    function count(now) {
      var progress = Math.min(1, (now - start) / 1100);
      score.textContent = String(Math.round(target * progress));
      if (progress < 1) requestAnimationFrame(count);
    }
    requestAnimationFrame(count);
  }
  if (!stage || !window.matchMedia('(hover: hover) and (pointer: fine)').matches) return;
  var frame = 0;
  stage.addEventListener('pointermove', function (event) {
    cancelAnimationFrame(frame);
    var rect = stage.getBoundingClientRect();
    var x = (event.clientX - rect.left) / rect.width - .5;
    var y = (event.clientY - rect.top) / rect.height - .5;
    frame = requestAnimationFrame(function () {
      stage.querySelector('.resume-stack').style.transform = 'rotateX(' + (-y * 8) + 'deg) rotateY(' + (x * 8) + 'deg)';
    });
  });
  stage.addEventListener('pointerleave', function () {
    cancelAnimationFrame(frame);
    stage.querySelector('.resume-stack').style.transform = '';
  });
})();
