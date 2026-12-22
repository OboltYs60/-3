document.addEventListener('DOMContentLoaded', function () {
    var header = document.getElementById('siteHeader');
    if (header) {
        var onScroll = function () {
            header.classList.toggle('is-scrolled', window.scrollY > 8);
        };
        onScroll();
        window.addEventListener('scroll', onScroll, { passive: true });
    }

    var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var revealItems = document.querySelectorAll('[data-reveal]');
    if (revealItems.length && 'IntersectionObserver' in window && !reduceMotion) {
        revealItems.forEach(function (el) { el.classList.add('will-reveal'); });
        var observer = new IntersectionObserver(function (entries, obs) {
            entries.forEach(function (entry) {
                if (entry.isIntersecting) {
                    entry.target.classList.add('is-visible');
                    obs.unobserve(entry.target);
                }
            });
        }, { threshold: 0.08, rootMargin: '0px 0px -30px 0px' });
        revealItems.forEach(function (el) { observer.observe(el); });
    }

    function hideToast(toast) {
        if (!toast || !toast.isConnected) return;
        toast.classList.add('is-hiding');
        setTimeout(function () { toast.remove(); }, 270);
    }
    document.querySelectorAll('.flash-toast').forEach(function (toast) {
        var closeBtn = toast.querySelector('.flash-close');
        if (closeBtn) {
            closeBtn.addEventListener('click', function () { hideToast(toast); });
        }
        setTimeout(function () { hideToast(toast); }, 7000);
    });

    var lightbox = document.getElementById('lightbox');
    if (lightbox) {
        var lightboxImg = document.getElementById('lightbox-img');
        var lightboxCaption = document.getElementById('lightbox-caption');
        var closeLightbox = function () {
            if (lightbox.open) lightbox.close();
        };
        document.querySelectorAll('[data-lightbox]').forEach(function (trigger) {
            trigger.addEventListener('click', function () {
                if (lightboxImg) lightboxImg.src = trigger.dataset.lightbox || '';
                if (lightboxCaption) {
                    lightboxCaption.textContent = '';
                    var strong = document.createElement('span');
                    strong.textContent = trigger.dataset.title || '';
                    lightboxCaption.appendChild(strong);
                    if (trigger.dataset.description) {
                        var small = document.createElement('small');
                        small.textContent = trigger.dataset.description;
                        lightboxCaption.appendChild(small);
                    }
                }
                if (typeof lightbox.showModal === 'function') {
                    lightbox.showModal();
                }
            });
        });
        lightbox.addEventListener('click', function (event) {
            if (event.target === lightbox) closeLightbox();
        });
        var lightboxCloseBtn = lightbox.querySelector('.lightbox-close');
        if (lightboxCloseBtn) lightboxCloseBtn.addEventListener('click', closeLightbox);
    }

    var weightInput = document.getElementById('weight_grams');
    if (weightInput) {
        var pricePerKg = parseFloat(weightInput.dataset.pricePerKg || '0');
        var amountEl = document.getElementById('price-preview-amount');
        var updateEstimate = function () {
            var weight = parseInt(weightInput.value || '0', 10);
            if (!Number.isFinite(weight) || weight < 0) weight = 0;
            if (amountEl) {
                var estimated = pricePerKg * weight / 1000;
                amountEl.textContent = estimated.toFixed(2).replace('.', ',') + ' ₽';
            }
        };
        weightInput.addEventListener('input', updateEstimate);
        updateEstimate();
    }

    var toTop = document.querySelector('.to-top');
    if (toTop) {
        var toggleToTop = function () {
            toTop.classList.toggle('visible', window.scrollY > 420);
        };
        toggleToTop();
        window.addEventListener('scroll', toggleToTop, { passive: true });
        toTop.addEventListener('click', function () {
            window.scrollTo({ top: 0, behavior: reduceMotion ? 'auto' : 'smooth' });
        });
    }

    document.querySelectorAll('.password-toggle').forEach(function (button) {
        var input = document.getElementById(button.dataset.passwordToggle);
        if (!input) return;
        button.addEventListener('click', function () {
            var show = input.type === 'password';
            input.type = show ? 'text' : 'password';
            var icon = button.querySelector('i');
            if (icon) {
                icon.classList.toggle('bi-eye', !show);
                icon.classList.toggle('bi-eye-slash', show);
            }
            button.setAttribute('aria-label', show ? 'Скрыть пароль' : 'Показать пароль');
            input.focus();
        });
    });
});
