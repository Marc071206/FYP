(() => {
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const q = (selector, scope = document) => scope.querySelector(selector);
  const themeButton = q('[data-theme-toggle]');
  const themeIcon = q('[data-theme-icon]');
  const applyTheme = (theme, x = window.innerWidth - 40, y = 36, animate = false) => {
    if (animate && !reducedMotion) {
      const wipe = document.createElement('div');
      wipe.className = 'theme-transition-wipe';
      wipe.style.background = theme === 'dark' ? '#0c0f19' : '#f4f7fb';
      wipe.style.clipPath = `circle(0px at ${x}px ${y}px)`;
      document.body.append(wipe);
      requestAnimationFrame(() => {
        const animation = wipe.animate([{ clipPath: `circle(0px at ${x}px ${y}px)` }, { clipPath: `circle(150vmax at ${x}px ${y}px)` }], { duration: 650, easing: 'cubic-bezier(.2,.75,.25,1)' });
        animation.onfinish = () => wipe.remove();
      });
    }
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem('techstore-theme', theme); } catch (_) {}
    if (themeIcon) themeIcon.textContent = theme === 'dark' ? '☀' : '☾';
    if (themeButton) themeButton.setAttribute('aria-label', `Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`);
    if (!reducedMotion) { themeButton?.classList.add('theme-toggle-pop'); setTimeout(() => themeButton?.classList.remove('theme-toggle-pop'), 450); }
  };
  let savedTheme = 'dark';
  try { savedTheme = localStorage.getItem('techstore-theme') || 'dark'; } catch (_) {}
  applyTheme(savedTheme);
  themeButton?.addEventListener('click', () => {
    const rect = themeButton.getBoundingClientRect();
    applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark', rect.left + rect.width / 2, rect.top + rect.height / 2, true);
  });

  const toast = (message) => {
    let node = q('.interaction-toast');
    if (!node) { node = document.createElement('div'); node.className = 'interaction-toast'; node.setAttribute('role', 'status'); node.setAttribute('aria-live', 'polite'); document.body.append(node); }
    node.textContent = message; node.classList.add('is-visible'); clearTimeout(node._hideTimer);
    node._hideTimer = setTimeout(() => node.classList.remove('is-visible'), 1900);
  };

  const showGlobalToast = (message, type = 'success') => {
    let container = document.getElementById('toastContainer');
    if (!container) {
      container = document.createElement('div');
      container.className = 'toast-container';
      container.id = 'toastContainer';
      container.setAttribute('role', 'status');
      container.setAttribute('aria-live', 'polite');
      document.body.append(container);
    }
    const node = document.createElement('div');
    node.className = `message ${type}`;
    node.textContent = message;
    container.append(node);
    setTimeout(() => {
      node.classList.add('hide');
      setTimeout(() => {
        node.remove();
        if (container.children.length === 0) container.remove();
      }, 400);
    }, 3000);
  };
  window.showGlobalToast = showGlobalToast;

  document.querySelectorAll('#toastContainer .message').forEach((message, index) => {
    setTimeout(() => {
      message.classList.remove('show');
      message.classList.add('hide');
      setTimeout(() => {
        message.remove();
        const container = document.getElementById('toastContainer');
        if (container && container.children.length === 0) container.remove();
      }, 400);
    }, 3000 + index * 150);
  });

  // 1. Long-press confirmation for destructive actions.
  const initializeHoldConfirmForms = (scope = document) => {
    scope.querySelectorAll('form[data-hold-confirm]').forEach((form) => {
      const button = q('button[type="submit"]', form); if (!button) return;
      let timer = null, started = false, activePointer = null;
      const reset = () => {
        clearTimeout(timer); timer = null; started = false; activePointer = null;
        button.style.setProperty('--hold-progress', '0%');
        button.style.setProperty('--hold-progress-scale', '0');
        button.classList.remove('is-holding');
        if (button.dataset.holdOriginal) button.textContent = button.dataset.holdOriginal;
      };
      button.addEventListener('pointerdown', (event) => {
        if (button.disabled || (event.pointerType === 'mouse' && event.button !== 0)) return;
        if (started) return;
        started = true; activePointer = event.pointerId;
        button.dataset.holdOriginal = button.textContent.trim();
        button.classList.add('is-holding');
        try { button.setPointerCapture(event.pointerId); } catch (_) {}
        const duration = reducedMotion ? 650 : 1250, start = performance.now();
        const animate = (now) => {
          if (!started) return;
          const p = Math.min(100, (now - start) / duration * 100);
          button.style.setProperty('--hold-progress', `${p}%`);
          button.style.setProperty('--hold-progress-scale', String(p / 100));
          if (p < 100) requestAnimationFrame(animate);
        };
        requestAnimationFrame(animate);
        timer = setTimeout(() => {
          if (!started) return;
          started = false; clearTimeout(timer); timer = null;
          form.dataset.holdPassed = '1';
          button.disabled = true;
          button.style.setProperty('--hold-progress', '100%');
          button.style.setProperty('--hold-progress-scale', '1');
          button.classList.remove('is-holding'); button.classList.add('hold-confirmed');
          button.textContent = '✓ Confirmed';
          if (!reducedMotion && navigator.vibrate) navigator.vibrate(35);
          setTimeout(() => form.requestSubmit(), 180);
        }, duration);
      });
      ['pointerup','pointercancel','lostpointercapture','blur'].forEach((name) => button.addEventListener(name, () => { if (started) reset(); }));
      button.addEventListener('contextmenu', (event) => { if (started) event.preventDefault(); });
      form.addEventListener('submit', (event) => {
        if (form.dataset.holdPassed === '1') return;
        event.preventDefault();
        if (event.submitter && event.submitter.matches(':focus-visible') && confirm(form.dataset.holdMessage || 'Are you sure?')) {
          form.dataset.holdPassed = '1'; form.requestSubmit(event.submitter);
        } else toast(form.dataset.holdMessage || 'Hold the button to confirm this action.');
      }, true);
    });
  };
  initializeHoldConfirmForms();
  window.initializeHoldConfirmForms = initializeHoldConfirmForms;

  // 2. Like / wishlist burst.
  document.querySelectorAll('[data-like-burst]').forEach((button) => button.addEventListener('click', (event) => {
    const form = button.closest('form');
    if (form) {
      event.preventDefault();
      if (button.dataset.likeSubmitting === '1') return;
      button.dataset.likeSubmitting = '1';
      setTimeout(() => {
        fetch(form.action, {
          method: 'POST',
          body: new FormData(form),
          headers: { 'X-Requested-With': 'XMLHttpRequest' },
        })
          .then(async (response) => {
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Could not update your wishlist.');
            const added = data.added === true;
            button.textContent = added ? '♥' : '♡';
            button.setAttribute('aria-pressed', String(added));
            button.setAttribute(
              'aria-label',
              added
                ? `Remove ${button.dataset.productName || 'product'} from wishlist`
                : `Save ${button.dataset.productName || 'product'} to wishlist`,
            );
          })
          .catch(() => {
            showGlobalToast('Could not update your wishlist.', 'error');
          })
          .finally(() => {
            button.dataset.likeSubmitting = '';
          });
      }, reducedMotion ? 0 : 520);
    }
    button.classList.remove('like-pop'); void button.offsetWidth; button.classList.add('like-pop');
    const burst = document.createElement('span'); burst.className = 'like-particle-burst'; burst.setAttribute('aria-hidden','true');
    for (let i=0;i<8;i++) { const particle=document.createElement('i'); particle.style.setProperty('--angle',`${i*45}deg`); burst.append(particle); }
    button.append(burst); setTimeout(()=>burst.remove(),700);
  }));

  // 3. Slide-to-confirm on final checkout submission.
  document.querySelectorAll('form[data-slide-confirm]').forEach((form) => {
    const submit=q('button[type="submit"]',form); if(!submit)return;
    const slider=document.createElement('input'); slider.type='range'; slider.min='0'; slider.max='100'; slider.value='0'; slider.step='1'; slider.className='slide-confirm-range'; slider.setAttribute('aria-label','Slide all the way to place your order');
    const wrapper=document.createElement('label'); wrapper.className='slide-confirm-control'; const text=document.createElement('span'); text.textContent='Slide to place order'; wrapper.append(text,slider); submit.insertAdjacentElement('afterend',wrapper); submit.remove();
    slider.addEventListener('input',()=>{ wrapper.style.setProperty('--slide-progress',`${slider.value}%`); if(Number(slider.value)>=100){slider.disabled=true;text.textContent='Order confirmed ✓';form.dataset.slidePassed='1';setTimeout(()=>form.requestSubmit(),180);} });
    slider.addEventListener('change',()=>{if(Number(slider.value)<100){slider.value='0';wrapper.style.setProperty('--slide-progress','0%');}});
    form.addEventListener('submit',(event)=>{if(form.dataset.slidePassed!=='1')event.preventDefault();},true);
  });

  // 4. Product image flies to cart before the existing Django POST.
  const submitCartForm = (form, cart) => {
    fetch(form.action, {
      method: 'POST',
      body: new FormData(form),
      headers: { 'X-Requested-With': 'XMLHttpRequest' },
    })
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok || !data.ok) throw new Error(data.message || 'Could not add this product to your cart.');
        let badge = cart ? q('.cart-count', cart) : null;
        if (!badge && data.cart_quantity > 0 && cart) {
          badge = document.createElement('span');
          badge.className = 'cart-count';
          cart.append(' ', badge);
        }
        if (badge) {
          if (data.cart_quantity > 0) {
            badge.textContent = String(data.cart_quantity);
            badge.setAttribute('aria-label', `${data.cart_quantity} items in cart`);
            badge.classList.add('cart-count-pop');
          } else badge.remove();
        }
        showGlobalToast(data.message, 'success');
      })
      .catch((error) => {
        form.dataset.flyStarted = '';
        showGlobalToast(error.message || 'Could not add this product to your cart.', 'error');
      });
  };

  document.addEventListener('submit',(event)=>{
    const form=event.target.closest('form[data-cart-fly]'); if(!form||form.dataset.flyStarted==='1')return;
    event.preventDefault(); form.dataset.flyStarted='1';
    const image=q('.product-image-wrap img',form.closest('.product-card'))||q('[data-gallery-main]')||q('.detail-image img');
    const cart=q('.nav-cart')||q('.site-nav [href*="cart"]');
    if(image&&cart&&!reducedMotion){
      const clone=image.cloneNode(true),from=image.getBoundingClientRect(),to=cart.getBoundingClientRect(); clone.className='cart-fly-image';
      Object.assign(clone.style,{left:`${from.left}px`,top:`${from.top}px`,width:`${Math.min(from.width,100)}px`,height:`${Math.min(from.height,100)}px`}); document.body.append(clone);
      const dx=to.left+to.width/2-from.left-from.width/2, dy=to.top+to.height/2-from.top-from.height/2;
      clone.animate([
        {transform:'translate(0,0) scale(1) rotate(0deg)',opacity:1},
        {transform:`translate(${dx*.52}px,${dy*.52-95}px) scale(.62) rotate(12deg)`,opacity:.85},
        {transform:`translate(${dx}px,${dy}px) scale(.16) rotate(25deg)`,opacity:.15}
      ],{duration:560,easing:'cubic-bezier(.2,.75,.25,1)',fill:'forwards'});
      setTimeout(()=>{
        clone.remove();
        submitCartForm(form, cart);
      },560);
    } else submitCartForm(form, cart);
  },true);

  // 6. Copy feedback.
  document.querySelectorAll('[data-copy]').forEach((button)=>button.addEventListener('click',async()=>{
    const value=button.dataset.copy||'';if(!value)return;
    try{await navigator.clipboard.writeText(value);}catch(_){const field=document.createElement('textarea');field.value=value;field.style.position='fixed';field.style.opacity='0';document.body.append(field);field.select();document.execCommand('copy');field.remove();}
    const original=button.dataset.originalLabel||button.textContent;button.dataset.originalLabel=original;button.classList.add('copy-success');button.textContent='✓ Copied!';toast('Copied to clipboard');
    setTimeout(()=>{button.textContent=original;button.classList.remove('copy-success');},2000);
  }));
})();
