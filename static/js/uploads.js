/**
 * Jobly - Secure File Upload & Live Preview Interactions
 * Client-side validation, drag & drop, and photo / resume preview handling.
 */

document.addEventListener('DOMContentLoaded', function () {
  var $ = function (id) { return document.getElementById(id); };

  // ----------------- Photo Uploader & Live Preview -----------------
  var photoInput = $('photo');
  var photoBox = $('photoBox');
  var photoUrl = null;

  if (photoInput && photoBox) {
    photoInput.addEventListener('change', function () {
      var file = this.files[0];
      var error = '';

      if (file) {
        var ext = file.name.split('.').pop().toLowerCase();
        var allowed = ['jpg', 'jpeg', 'png', 'webp'];
        var maxBytes = 500 * 1024; // 500 KB

        if (allowed.indexOf(ext) === -1) {
          error = 'Photo must be JPG, JPEG, PNG, or WEBP.';
        } else if (file.size > maxBytes) {
          error = 'Photo must be 500 KB or smaller (selected: ' + (file.size / 1024).toFixed(0) + ' KB).';
        }
      }

      this.setCustomValidity(error);
      if (error) {
        this.reportValidity();
        return;
      }

      // Render preview
      if (photoUrl) {
        URL.revokeObjectURL(photoUrl);
        photoUrl = null;
      }

      photoBox.innerHTML = '';
      if (file) {
        var img = document.createElement('img');
        photoUrl = URL.createObjectURL(file);
        img.src = photoUrl;
        img.alt = 'Selected applicant photograph';
        photoBox.appendChild(img);

        // Update photo in review step if element exists
        var reviewPhoto = $('review_photo_img');
        if (reviewPhoto) {
          reviewPhoto.src = photoUrl;
          reviewPhoto.hidden = false;
        }
      } else {
        photoBox.textContent = 'Photo preview';
      }
    });
  }

  // ----------------- Resume Drag-and-Drop Uploader -----------------
  var resumeDropzone = $('resumeDropzone');
  var resumeInput = $('resume');
  var resumeCard = $('resumeSelectedCard');
  var resumeNameText = $('resumeSelectedName');
  var resumeSizeText = $('resumeSelectedSize');
  var resumeRemoveBtn = $('resumeRemoveBtn');

  if (resumeDropzone && resumeInput) {
    // Open file browser on dropzone click
    resumeDropzone.addEventListener('click', function (e) {
      if (e.target !== resumeRemoveBtn && !resumeRemoveBtn?.contains(e.target)) {
        resumeInput.click();
      }
    });

    // Drag-and-drop events
    ['dragenter', 'dragover'].forEach(function (eventName) {
      resumeDropzone.addEventListener(eventName, function (e) {
        e.preventDefault();
        e.stopPropagation();
        resumeDropzone.classList.add('dragover');
      });
    });

    ['dragleave', 'drop'].forEach(function (eventName) {
      resumeDropzone.addEventListener(eventName, function (e) {
        e.preventDefault();
        e.stopPropagation();
        resumeDropzone.classList.remove('dragover');
      });
    });

    resumeDropzone.addEventListener('drop', function (e) {
      var dt = e.dataTransfer;
      var files = dt.files;
      if (files && files.length > 0) {
        resumeInput.files = files;
        handleResumeFile(files[0]);
      }
    });

    resumeInput.addEventListener('change', function () {
      if (this.files && this.files[0]) {
        handleResumeFile(this.files[0]);
      }
    });

    function handleResumeFile(file) {
      var ext = file.name.split('.').pop().toLowerCase();
      var allowed = ['pdf', 'doc', 'docx', 'txt', 'rtf'];
      var maxBytes = 2 * 1024 * 1024; // 2 MB
      var error = '';

      if (allowed.indexOf(ext) === -1) {
        error = 'Resume must be PDF, DOC, DOCX, TXT, or RTF.';
      } else if (file.size > maxBytes) {
        error = 'Resume must be 2 MB or smaller.';
      }

      resumeInput.setCustomValidity(error);
      if (error) {
        resumeInput.reportValidity();
        clearResumeUI();
        return;
      }

      // Display file metadata
      if (resumeCard && resumeNameText && resumeSizeText) {
        resumeNameText.textContent = file.name;
        var sizeKb = (file.size / 1024).toFixed(1);
        resumeSizeText.textContent = sizeKb > 1024 ? (sizeKb / 1024).toFixed(2) + ' MB' : sizeKb + ' KB';
        resumeCard.hidden = false;
        resumeDropzone.style.display = 'none';
      }
    }

    function clearResumeUI() {
      resumeInput.value = '';
      if (resumeCard) resumeCard.hidden = true;
      if (resumeDropzone) resumeDropzone.style.display = 'block';
    }

    if (resumeRemoveBtn) {
      resumeRemoveBtn.addEventListener('click', function (e) {
        e.stopPropagation();
        clearResumeUI();
      });
    }
  }
});
