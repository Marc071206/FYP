(() => {
  'use strict';

  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const root = document.documentElement;

  // Add reveal attributes to meaningful page blocks without changing markup/layout.
  const revealSelectors = [
    '.editorial-hero__copy', '.editorial-hero__art',
    '.editorial-intro', '.editorial-section', '.editorial-feature',
    '.editorial-cta', '.editorial-page > h1', '.editorial-page > .container',
    '.editorial-page .dashboard-container > h1',
    '.editorial-page .dashboard-container > h2',
    '.editorial-page .dashboard-container > .account-info',
    '.editorial-page .dashboard-container > .membership-card',
    '.editorial-page .dashboard-container > .points-info',
    '.editorial-page .build-card', '.editorial-page .product-card',
    '.editorial-page .form-card', '.editorial-page .summary-card',
    '.editorial-page .panel', '.editorial-page .address-card',
    '.editorial-main > .page-shell', '.editorial-main > .page-container',
    '.editorial-main > .shop-page', '.editorial-main > .cart-page',
    '.editorial-main > .checkout-page', '.editorial-main > .order-page'
  ];

  const candidates = [...new Set(revealSelectors.flatMap(selector => {
    try { return [...document.querySelectorAll(selector)]; }
    catch (_) { return []; }
  }))];

  // Avoid revealing a parent and its descendants simultaneously.
  const selected = candidates.filter((element, index) =>
    !candidates.some((other, otherIndex) => otherIndex !== index && other.contains(element))
  );

  if (!reduceMotion && 'IntersectionObserver' in window && selected.length) {
    selected.forEach((element, index) => {
      element.setAttribute('data-scroll-reveal', '');
      const delay = index % 4;
      if (delay) element.setAttribute('data-reveal-delay', String(delay));
    });
    root.classList.add('motion-ready');

    const observer = new IntersectionObserver((entries, currentObserver) => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-revealed');
          currentObserver.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });

    selected.forEach(element => observer.observe(element));
  }

  // Progress indicator.
  const progress = document.createElement('div');
  progress.className = 'scroll-progress';
  progress.setAttribute('aria-hidden', 'true');
  progress.innerHTML = '<span class="scroll-progress__bar"></span>';
  document.body.appendChild(progress);
  const progressBar = progress.firstElementChild;

  let ticking = false;
  const updateScrollEffects = () => {
    const scrollable = document.documentElement.scrollHeight - window.innerHeight;
    const amount = scrollable > 0 ? Math.min(1, Math.max(0, window.scrollY / scrollable)) : 0;
    progressBar.style.transform = `scaleX(${amount})`;

    if (!reduceMotion) {
      const art = document.querySelector('.editorial-hero__art');
      if (art && window.innerWidth > 760) {
        const offset = Math.min(28, window.scrollY * 0.045);
        art.style.setProperty('--hero-parallax-y', `${offset}px`);
      }
    }
    ticking = false;
  };

  const onScroll = () => {
    if (!ticking) {
      window.requestAnimationFrame(updateScrollEffects);
      ticking = true;
    }
  };

  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll, { passive: true });
  updateScrollEffects();
})();
