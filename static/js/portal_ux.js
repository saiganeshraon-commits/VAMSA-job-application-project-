/**
 * VAMSA Portal UX - Branded Cold-Start Loading, Submission Progress & Keep-Alive
 */
(function () {
  'use strict';

  var STARTUP_MESSAGES = [
    'Preparing the VAMSA Application Portal...',
    'Securing server connection & session state...',
    'Loading portal controls & datasets...',
    'Thank you for waiting — waking up server...'
  ];

  var SUBMIT_MESSAGES = [
    'Validating your application details...',
    'Optimizing photograph size for fast upload...',
    'Uploading resume & documents securely...',
    'Recording your application — please wait...'
  ];

  var KEEP_ALIVE_INTERVAL_MS = 10 * 60 * 1000; // 10 minutes
  var messageTimer = null;
  var progressTimer = null;
  var keepAliveTimer = null;
  var keepAliveInFlight = false;

  function getEls() {
    return {
      overlay: document.getElementById('vamsaLoaderOverlay'),
      heading: document.getElementById('vamsaLoaderHeading'),
      progress: document.getElementById('vamsaLoaderProgress'),
      message: document.getElementById('vamsaLoaderMessage'),
      subnote: document.getElementById('vamsaLoaderSubnote')
    };
  }

  function clearTimers() {
    if (messageTimer) {
      window.clearInterval(messageTimer);
      messageTimer = null;
    }
    if (progressTimer) {
      window.clearInterval(progressTimer);
      progressTimer = null;
    }
  }

  function hideLoader() {
    clearTimers();
    var els = getEls();
    if (!els.overlay) return;
    if (els.progress) {
      els.progress.value = 100;
    }
    els.overlay.classList.remove('is-visible');
    window.setTimeout(function () {
      if (els.overlay && !els.overlay.classList.contains('is-visible')) {
        els.overlay.hidden = true;
      }
    }, 260);
  }

  function showLoader(options) {
    var els = getEls();
    if (!els.overlay) return;

    var opts = options || {};
    var messages = Array.isArray(opts.messages) && opts.messages.length ? opts.messages : STARTUP_MESSAGES;
    var msgIdx = 0;
    var pct = typeof opts.initialProgress === 'number' ? opts.initialProgress : 18;

    clearTimers();
    els.overlay.hidden = false;
    if (els.heading) {
      els.heading.textContent = opts.heading || 'Loading VAMSA Portal';
    }
    if (els.message) {
      els.message.textContent = messages[0];
    }
    if (els.subnote) {
      els.subnote.textContent = opts.subnote || 'VAMSA Recruitment & Application Management Platform';
    }
    if (els.progress) {
      if (opts.indeterminate) {
        els.progress.removeAttribute('value');
      } else {
        els.progress.value = pct;
      }
    }

    // Trigger paint before adding visible class so opacity transitions smoothly
    window.requestAnimationFrame(function () {
      if (els.overlay) els.overlay.classList.add('is-visible');
    });

    messageTimer = window.setInterval(function () {
      msgIdx = (msgIdx + 1) % messages.length;
      if (els.message) {
        els.message.textContent = messages[msgIdx];
      }
    }, 1800);

    if (!opts.indeterminate && els.progress) {
      progressTimer = window.setInterval(function () {
        if (pct < 88) {
          pct = Math.min(88, pct + (pct < 55 ? 12 : 4));
          if (els.progress) els.progress.value = pct;
        }
      }, 320);
    }
  }

  function sendKeepAlive() {
    if (keepAliveInFlight || typeof window.fetch !== 'function') return;
    keepAliveInFlight = true;
    window.fetch('/health', {
      method: 'GET',
      cache: 'no-store',
      credentials: 'same-origin',
      keepalive: true
    }).catch(function () {
      // Quietly ignore transient offline/network interruptions
    }).finally(function () {
      keepAliveInFlight = false;
    });
  }

  function initKeepAlive() {
    if (keepAliveTimer) window.clearInterval(keepAliveTimer);
    keepAliveTimer = window.setInterval(sendKeepAlive, KEEP_ALIVE_INTERVAL_MS);
  }

  function initPortalUX() {
    // 1. Brief initial cold-start / page transition progress completion
    var els = getEls();
    if (els.overlay && document.documentElement.dataset.vamsaStartupLoaded !== '1') {
      document.documentElement.dataset.vamsaStartupLoaded = '1';
      showLoader({
        heading: 'Welcome to VAMSA',
        messages: STARTUP_MESSAGES,
        initialProgress: 45
      });
      var finishStartup = function () {
        window.setTimeout(hideLoader, 360);
      };
      if (document.readyState === 'complete') {
        finishStartup();
      } else {
        window.addEventListener('load', finishStartup, { once: true });
        window.setTimeout(hideLoader, 2500);
      }
    }

    // 2. Navigation link cold-start indicator for same-tab server transitions
    document.addEventListener('click', function (e) {
      var link = e.target && e.target.closest ? e.target.closest('a[href]') : null;
      if (!link) return;
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      var targetAttr = link.getAttribute('target');
      if (targetAttr && targetAttr !== '_self') return;
      if (link.hasAttribute('download')) return;

      var href = link.getAttribute('href') || '';
      if (!href || href.charAt(0) === '#' || href.indexOf('javascript:') === 0) return;
      if (href.indexOf('/export/csv') !== -1 || href.indexOf('/documents/download/') !== -1) return;

      try {
        var resolved = new URL(link.href, window.location.href);
        if (resolved.origin !== window.location.origin) return;
        if (resolved.pathname === window.location.pathname && resolved.search === window.location.search) return;
      } catch (err) {
        return;
      }

      showLoader({
        heading: 'Loading VAMSA Portal',
        messages: STARTUP_MESSAGES,
        initialProgress: 25
      });
    });

    // 3. Application & portal form submission loading indicator
    document.addEventListener('submit', function (e) {
      var form = e.target;
      if (!form || e.defaultPrevented) return;
      if (!form.noValidate && typeof form.checkValidity === 'function' && !form.checkValidity()) return;

      var isAppForm = form.id === 'jobApplicationForm' || form.id === 'applicationForm';
      showLoader({
        heading: isAppForm ? 'Submitting Application' : 'Processing Request',
        messages: isAppForm ? SUBMIT_MESSAGES : STARTUP_MESSAGES,
        initialProgress: 20,
        indeterminate: isAppForm
      });
    });

    // Reset loader if user returns via browser back/forward cache
    window.addEventListener('pageshow', function (e) {
      if (e.persisted) {
        hideLoader();
        var submitBtn = document.getElementById('submitApplicationBtn');
        if (submitBtn) submitBtn.disabled = false;
      }
    });

    // 4. Start 10-minute keep-alive ping
    initKeepAlive();
  }

  window.VamsaUX = {
    showLoader: showLoader,
    hideLoader: hideLoader,
    sendKeepAlive: sendKeepAlive,
    KEEP_ALIVE_INTERVAL_MS: KEEP_ALIVE_INTERVAL_MS
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initPortalUX);
  } else {
    initPortalUX();
  }
})();
