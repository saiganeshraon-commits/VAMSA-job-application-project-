/**
 * Jobly - Multi-Step Application Form Handler
 * Complete preservation of reference form field logic, enhanced with 6-step progressive disclosure.
 */

(function () {
  var $ = function (id) { return document.getElementById(id); };

  document.addEventListener('DOMContentLoaded', function () {
    var form = $('jobApplicationForm') || $('applicationForm');
    if (!form) return;

    var currentStep = 1;
    var totalSteps = 6;

    // ----------------- Age Calculation & Date Bounds -----------------
    var dobInput = $('dob');
    var ageInput = $('age');

    if (dobInput) {
      function pad(n) { return (n < 10 ? '0' : '') + n; }
      var t = new Date();
      dobInput.max = (t.getFullYear() - 18) + '-' + pad(t.getMonth() + 1) + '-' + pad(t.getDate());
      dobInput.min = (t.getFullYear() - 80) + '-01-01';

      function ageFrom(v) {
        if (!v) return '';
        var p = v.split('-').map(Number), now = new Date();
        var a = now.getFullYear() - p[0];
        if (now.getMonth() + 1 < p[1] || (now.getMonth() + 1 === p[1] && now.getDate() < p[2])) a--;
        return a >= 0 && a < 130 ? a : '';
      }

      dobInput.addEventListener('input', function () {
        var a = ageFrom(this.value);
        if (ageInput) ageInput.value = a;
        this.setCustomValidity(a !== '' && (a < 18 || a > 80) ? 'Applicants must be 18 to 80 years old.' : '');
      });

      // Initial check if prefilled
      if (dobInput.value && ageInput && !ageInput.value) {
        ageInput.value = ageFrom(dobInput.value);
      }
    }

    // ----------------- Telephone Validation -----------------
    ['mobile', 'altMobile'].forEach(function (id) {
      var el = $(id);
      if (!el) return;
      el.addEventListener('input', function () {
        var v = this.value.trim(), n = v.replace(/\D/g, '').length;
        var ok = !v || (/^\+?[\d\s\-()]+$/.test(v) && n >= 10 && n <= 15);
        this.setCustomValidity(ok ? '' : 'Enter a valid number with 10 to 15 digits.');
      });
    });

    // ----------------- Fresher vs Experienced Toggle -----------------
    var expYearsWrap = $('expYearsWrap');
    var expYearsInput = $('expYears');

    document.querySelectorAll('input[name="expType"]').forEach(function (radio) {
      radio.addEventListener('change', function () {
        var isExp = this.value === 'Experienced';
        if (expYearsWrap) expYearsWrap.hidden = !isExp;
        if (expYearsInput) {
          expYearsInput.required = isExp;
          if (!isExp) expYearsInput.value = '';
        }
      });
    });

    // Check preselected expType
    var checkedExp = document.querySelector('input[name="expType"]:checked');
    if (checkedExp && checkedExp.value === 'Experienced' && expYearsWrap) {
      expYearsWrap.hidden = false;
      if (expYearsInput) expYearsInput.required = true;
    }

    // ----------------- Step Navigation Logic -----------------
    function showStep(step) {
      currentStep = step;

      // Update panels
      document.querySelectorAll('.step-panel').forEach(function (panel) {
        var pStep = parseInt(panel.getAttribute('data-step'), 10);
        panel.classList.toggle('active', pStep === currentStep);
      });

      // Update stepper indicators
      document.querySelectorAll('.step-indicator').forEach(function (ind) {
        var iStep = parseInt(ind.getAttribute('data-step'), 10);
        ind.classList.remove('active', 'completed');
        if (iStep === currentStep) {
          ind.classList.add('active');
        } else if (iStep < currentStep) {
          ind.classList.add('completed');
        }
      });

      // Populate review panel if moving to review step
      if (currentStep === 6) {
        populateReviewSummary();
      }

      window.scrollTo({ top: form.offsetTop - 20, behavior: 'smooth' });
    }

    function validateCurrentStep() {
      var activePanel = document.querySelector('.step-panel.active');
      if (!activePanel) return true;

      // Check required inputs within the active step panel
      var requiredInputs = activePanel.querySelectorAll('input[required], select[required], textarea[required]');
      for (var i = 0; i < requiredInputs.length; i++) {
        var el = requiredInputs[i];
        if (el.type === 'radio') {
          var name = el.name;
          var anyChecked = activePanel.querySelector('input[name="' + name + '"]:checked');
          if (!anyChecked) {
            el.reportValidity();
            return false;
          }
        } else if (el.type === 'file') {
          if (!el.files || el.files.length === 0) {
            el.reportValidity();
            return false;
          }
        } else if (!el.value.trim()) {
          el.value = '';
          el.reportValidity();
          return false;
        }

        if (!el.checkValidity()) {
          el.reportValidity();
          return false;
        }
      }

      // Check experience years logic if on experience step
      if (currentStep === 4) {
        var expChecked = document.querySelector('input[name="expType"]:checked');
        if (expChecked && expChecked.value === 'Experienced' && expYearsInput) {
          var y = Number(expYearsInput.value);
          var ageVal = Number($('age') ? $('age').value : 0);
          if (ageVal > 0 && y > (ageVal - 14)) {
            expYearsInput.setCustomValidity('Years of experience is too high for your age.');
            expYearsInput.reportValidity();
            return false;
          } else {
            expYearsInput.setCustomValidity('');
          }
        }
      }

      return true;
    }

    // Step Forward buttons
    document.querySelectorAll('.btn-next-step').forEach(function (btn) {
      btn.addEventListener('click', function () {
        if (validateCurrentStep()) {
          if (currentStep < totalSteps) {
            showStep(currentStep + 1);
          }
        }
      });
    });

    // Step Backward buttons
    document.querySelectorAll('.btn-prev-step').forEach(function (btn) {
      btn.addEventListener('click', function () {
        if (currentStep > 1) {
          showStep(currentStep - 1);
        }
      });
    });

    // Jump to step from review summary edit buttons
    window.jumpToStep = function (targetStep) {
      showStep(targetStep);
    };

    // ----------------- Populate Review Summary -----------------
    function populateReviewSummary() {
      var setVal = function (id, val) {
        var el = $('review_' + id);
        if (el) el.textContent = val || '—';
      };

      setVal('fullName', $('fullName') ? $('fullName').value : '');
      setVal('dob', $('dob') ? $('dob').value : '');
      setVal('age', $('age') ? $('age').value + ' yrs' : '');
      
      var genderChecked = document.querySelector('input[name="gender"]:checked');
      setVal('gender', genderChecked ? genderChecked.value : '');

      setVal('email', $('email') ? $('email').value : '');
      setVal('mobile', $('mobile') ? $('mobile').value : '');
      setVal('altMobile', $('altMobile') ? $('altMobile').value : '');

      var address = $('address') ? $('address').value : '';
      var city = $('city') ? $('city').value : '';
      var state = $('state') ? $('state').value : '';
      var pin = $('pin') ? $('pin').value : '';
      var country = $('country') ? $('country').value : '';
      setVal('fullAddress', [address, city, state, pin, country].filter(Boolean).join(', '));

      setVal('qualification', $('qualification') ? $('qualification').value : '');
      setVal('course', $('course') ? $('course').value : '');
      setVal('college', $('college') ? $('college').value : '');
      setVal('passYear', $('passYear') ? $('passYear').value : '');

      var expChecked = document.querySelector('input[name="expType"]:checked');
      var expTypeVal = expChecked ? expChecked.value : 'Fresher';
      if (expTypeVal === 'Experienced') {
        var yrs = $('expYears') ? $('expYears').value : '';
        setVal('experience', 'Experienced (' + yrs + ' years)');
      } else {
        setVal('experience', 'Fresher');
      }

      setVal('skills', $('skillsHidden') ? $('skillsHidden').value : ($('skills') ? $('skills').value : ''));

      // Resume file name
      var resumeEl = $('resume');
      if (resumeEl && resumeEl.files && resumeEl.files[0]) {
        setVal('resumeName', resumeEl.files[0].name + ' (' + (resumeEl.files[0].size / 1024).toFixed(1) + ' KB)');
      }
    }

    // ----------------- Final Form Submit & Double Click Prevention -----------------
    form.addEventListener('submit', function (e) {
      if (!validateCurrentStep()) {
        e.preventDefault();
        return;
      }

      var consent = $('consent');
      if (consent && !consent.checked) {
        e.preventDefault();
        consent.reportValidity();
        return;
      }

      var submitBtn = $('submitApplicationBtn');
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent = 'Submitting Application...';
      }
    });

  });
})();
