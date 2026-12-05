/**
 * OmniDash DOM, Formatting & KaTeX Rendering Helpers.
 */

(function () {
  function escapeHtml(str) {
    if (str === null || str === undefined) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  function sanitizeHtml(html) {
    if (!html) return '';
    try {
      const temp = document.createElement('template');
      temp.innerHTML = html;
      const content = temp.content;
      const disallowedTags = ['SCRIPT', 'IFRAME', 'OBJECT', 'EMBED', 'FORM', 'INPUT', 'BUTTON'];
      disallowedTags.forEach(tag => {
        content.querySelectorAll(tag).forEach(el => el.remove());
      });
      content.querySelectorAll('*').forEach(el => {
        const attrs = Array.from(el.attributes);
        for (const attr of attrs) {
          const name = attr.name.toLowerCase();
          const val = (attr.value || '').trim().toLowerCase();
          if (name.startsWith('on') || val.startsWith('javascript:') || val.startsWith('data:text/html')) {
            el.removeAttribute(attr.name);
          }
        }
      });
      return temp.innerHTML;
    } catch (e) {
      return escapeHtml(html);
    }
  }

  function formatBytes(bytes, decimals = 1) {
    if (bytes === 0 || !bytes) return '0 B';
    const k = 1024;
    const dm = decimals < 0 ? 0 : decimals;
    const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.min(Math.floor(Math.log(bytes) / Math.log(k)), sizes.length - 1);
    return parseFloat((bytes / Math.pow(k, i)).toFixed(dm)) + ' ' + sizes[i];
  }

  function on(root, selector, event, fn) {
    const container = typeof root === 'string' ? document.querySelector(root) : (root || document);
    if (!container) return;
    container.addEventListener(event, function (e) {
      const match = e.target.closest(selector);
      if (match && container.contains(match)) {
        fn.call(match, e, match);
      }
    });
  }

  const KATEX_OPTIONS = {
    delimiters: [
      { left: "$$", right: "$$", display: true },
      { left: "$", right: "$", display: false },
      { left: "\\[", right: "\\]", display: true },
      { left: "\\(", right: "\\)", display: false },
    ],
    throwOnError: false,
    errorColor: '#ef4444',
  };

  function renderMath(targetElement) {
    const el = typeof targetElement === 'string' ? document.querySelector(targetElement) : targetElement;
    if (!el) return;
    if (typeof renderMathInElement === 'function') {
      try {
        renderMathInElement(el, KATEX_OPTIONS);
      } catch (e) {
        console.warn('KaTeX rendering error:', e);
      }
    } else {
      let attempts = 0;
      const interval = setInterval(() => {
        attempts++;
        if (typeof renderMathInElement === 'function') {
          clearInterval(interval);
          try {
            renderMathInElement(el, KATEX_OPTIONS);
          } catch (e) {
            console.warn('KaTeX rendering error:', e);
          }
        } else if (attempts > 50) {
          clearInterval(interval);
        }
      }, 100);
    }
  }

  function injectCustomCheckboxes(root) {
    const checkSvg = `<svg class="custom-check-svg" viewBox="0 0 16 16" fill="none"><path class="custom-check-path" d="M3.5 8L6.2 10.8L12.5 4.5"/></svg>`;
    const container = root || document;
    container.querySelectorAll('.custom-check-box').forEach(box => {
      if (!box.querySelector('svg')) {
        box.innerHTML = checkSvg;
      }
    });
  }

  const dom = {
    escapeHtml,
    sanitizeHtml,
    formatBytes,
    on,
    renderMath,
    injectCustomCheckboxes,
    KATEX_OPTIONS,
  };

  window.dom = dom;
  window.escapeHtml = escapeHtml;
  window.sanitizeHtml = sanitizeHtml;
  window.formatBytes = formatBytes;
  window.injectCustomCheckboxes = injectCustomCheckboxes;
})();
