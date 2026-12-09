/**
 * Jobly - Applicant Portal JavaScript
 * Handles job bookmarking, search filters, and interactive feedback
 */

document.addEventListener('DOMContentLoaded', function () {
  // Bookmark toggle handling
  document.querySelectorAll('.btn-bookmark').forEach(function (btn) {
    btn.addEventListener('click', function (e) {
      e.preventDefault();
      e.stopPropagation();

      var jobId = this.getAttribute('data-job-id');
      if (!jobId) return;

      var button = this;
      var csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute('content');

      fetch('/api/save-job/' + jobId, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRF-Token': csrfToken || ''
        }
      })
      .then(function (res) {
        if (res.status === 401) {
          window.location.href = '/login?next=' + encodeURIComponent(window.location.pathname);
          return null;
        }
        return res.json();
      })
      .then(function (data) {
        if (!data) return;
        if (data.success) {
          if (data.saved) {
            button.classList.add('bookmarked');
            button.setAttribute('title', 'Remove from saved');
          } else {
            button.classList.remove('bookmarked');
            button.setAttribute('title', 'Save job');
          }
        }
      })
      .catch(function (err) {
        console.error('Bookmark error:', err);
      });
    });
  });
});
