// Page shell: flash messages fade, cards reveal as they scroll into view (no scroll hijacking)

setTimeout(() => document.querySelectorAll('.flash').forEach(el => { el.style.opacity = '0'; }), 4000);

(function reveal() {
  if (!('IntersectionObserver' in window) || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const io = new IntersectionObserver(entries => entries.forEach(e => {
    if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); }
  }), {rootMargin: '0px 0px -5% 0px'});
  const watch = () => document.querySelectorAll('.card:not(.rv)').forEach(el => {
    el.classList.add('rv');
    // already on screen: show at once, so nothing above the fold waits
    if (el.getBoundingClientRect().top < innerHeight) el.classList.add('is-in'); else io.observe(el);
  });
  watch();
  new MutationObserver(watch).observe(document.querySelector('.page-container'), {childList: true, subtree: true});
})();
