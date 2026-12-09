/**
 * Google Forms Style Job Application Client Logic
 * Handles live age calculation, Fresher/Experienced toggle,
 * Other qualification toggle, photo/resume drag-and-drop & previews,
 * and skills interactive tag management.
 */

document.addEventListener('DOMContentLoaded', function () {
  'use strict';

  // --- Helper Functions ---
  function $(id) {
    return document.getElementById(id);
  }

  function formatBytes(bytes) {
    if (bytes === 0) return '0 Bytes';
    var k = 1024;
    var sizes = ['Bytes', 'KB', 'MB', 'GB'];
    var i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  }

  function pad(n) {
    return (n < 10 ? '0' : '') + n;
  }

  // --- 1. Date of Birth & Live Age Calculation ---
  var dobInput = $('dob');
  var ageInput = $('age');

  if (dobInput && ageInput) {
    var today = new Date();
    var maxYear = today.getFullYear() - 18;
    var minYear = today.getFullYear() - 80;
    var currentMonth = pad(today.getMonth() + 1);
    var currentDay = pad(today.getDate());

    dobInput.max = maxYear + '-' + currentMonth + '-' + currentDay;
    dobInput.min = minYear + '-01-01';

    function calculateAge(dobValue) {
      if (!dobValue) return '';
      var parts = dobValue.split('-').map(Number);
      if (parts.length !== 3) return '';
      var birthDate = new Date(parts[0], parts[1] - 1, parts[2]);
      var now = new Date();

      var age = now.getFullYear() - birthDate.getFullYear();
      var monthDiff = now.getMonth() - birthDate.getMonth();
      if (monthDiff < 0 || (monthDiff === 0 && now.getDate() < birthDate.getDate())) {
        age--;
      }
      return age >= 0 && age <= 120 ? age : '';
    }

    function updateAge() {
      var calcAge = calculateAge(dobInput.value);
      ageInput.value = calcAge !== '' ? calcAge + ' years' : '';

      if (calcAge !== '' && (calcAge < 18 || calcAge > 80)) {
        dobInput.setCustomValidity('Applicants must be between 18 and 80 years old.');
      } else {
        dobInput.setCustomValidity('');
      }
    }

    dobInput.addEventListener('input', updateAge);
    dobInput.addEventListener('change', updateAge);
    if (dobInput.value) {
      updateAge();
    }
  }

  // --- 2. Phone Number Validation ---
  ['mobile', 'alternate_mobile'].forEach(function (id) {
    var el = $(id);
    if (!el) return;
    el.addEventListener('input', function () {
      var v = this.value.trim();
      if (!v && id === 'alternate_mobile') {
        this.setCustomValidity('');
        return;
      }
      var digits = v.replace(/\D/g, '');
      if (digits.length >= 10 && digits.length <= 15) {
        this.setCustomValidity('');
      } else {
        this.setCustomValidity('Please enter a valid telephone number with 10 to 15 digits.');
      }
    });
  });

  // --- 2.5 Dynamic State / Province & Dependent City Dropdowns ---
  var INDIA_LOCATIONS = {
    "Andaman and Nicobar Islands": ["Port Blair", "Bambooflat", "Car Nicobar", "Diglipur", "Garacharma", "Mayabunder", "Rangat"],
    "Andhra Pradesh": ["Adoni", "Amaravati", "Anantapur", "Bhimavaram", "Chilakaluripet", "Chittoor", "Dharmavaram", "Eluru", "Gudivada", "Guntakal", "Guntur", "Hindupur", "Kadapa", "Kakinada", "Kurnool", "Machilipatnam", "Madanapalle", "Mangalagiri", "Nandyal", "Narasaraopet", "Nellore", "Ongole", "Proddatur", "Rajamahendravaram", "Srikakulam", "Tadipatri", "Tenali", "Tirupati", "Vijayawada", "Visakhapatnam", "Vizianagaram"],
    "Arunachal Pradesh": ["Aalo", "Bomdila", "Changlang", "Itanagar", "Khonsa", "Naharlagun", "Namsai", "Pasighat", "Roing", "Seppa", "Tawang", "Tezu", "Yingkiong", "Ziro"],
    "Assam": ["Barpeta", "Bongaigaon", "Dhubri", "Dibrugarh", "Diphu", "Goalpara", "Golaghat", "Guwahati", "Hailakandi", "Jorhat", "Karimganj", "Lumding", "Mangaldoi", "Nagaon", "Nalbari", "North Lakhimpur", "Silchar", "Sivasagar", "Tezpur", "Tinsukia"],
    "Bihar": ["Arrah", "Aurangabad", "Bagaha", "Begusarai", "Bettiah", "Bhagalpur", "Bihar Sharif", "Buxar", "Chhapra", "Danapur", "Darbhanga", "Dehri", "Gaya", "Hajipur", "Jamalpur", "Jehanabad", "Katihar", "Kishanganj", "Motihari", "Munger", "Muzaffarpur", "Nawada", "Patna", "Purnia", "Saharsa", "Sasaram", "Sitamarhi", "Siwan"],
    "Chandigarh": ["Chandigarh"],
    "Chhattisgarh": ["Ambikapur", "Bhatapara", "Bhilai", "Bilaspur", "Chirmiri", "Dhamtari", "Durg", "Jagdalpur", "Kanker", "Kawardha", "Kondagaon", "Korba", "Mahasamund", "Raigarh", "Raipur", "Rajnandgaon"],
    "Dadra and Nagar Haveli and Daman and Diu": ["Amli", "Daman", "Diu", "Silvassa"],
    "Delhi": ["Central Delhi", "East Delhi", "New Delhi", "North Delhi", "North East Delhi", "North West Delhi", "Shahdara", "South Delhi", "South East Delhi", "South West Delhi", "West Delhi"],
    "Goa": ["Bicholim", "Canacona", "Curchorem", "Mapusa", "Margao", "Panaji", "Pernem", "Ponda", "Quepem", "Sanguem", "Vasco da Gama"],
    "Gujarat": ["Ahmedabad", "Amreli", "Anand", "Anjar", "Ankleshwar", "Bharuch", "Bhavnagar", "Bhuj", "Deesa", "Gandhidham", "Gandhinagar", "Godhra", "Jamnagar", "Junagadh", "Mehsana", "Morbi", "Nadiad", "Navsari", "Palanpur", "Patan", "Porbandar", "Rajkot", "Surat", "Surendranagar", "Vadodara", "Valsad", "Vapi", "Veraval"],
    "Haryana": ["Ambala", "Bahadurgarh", "Bhiwani", "Faridabad", "Fatehabad", "Gurugram", "Hansi", "Hisar", "Jind", "Kaithal", "Karnal", "Narnaul", "Palwal", "Panchkula", "Panipat", "Rewari", "Rohtak", "Sirsa", "Sonipat", "Thanesar", "Yamunanagar"],
    "Himachal Pradesh": ["Baddi", "Bilaspur", "Chamba", "Dharamshala", "Hamirpur", "Kangra", "Kullu", "Manali", "Mandi", "Nahan", "Palampur", "Paonta Sahib", "Shimla", "Solan", "Sundarnagar", "Una"],
    "Jammu and Kashmir": ["Anantnag", "Badgam", "Bandipora", "Baramulla", "Doda", "Ganderbal", "Jammu", "Kathua", "Kishtwar", "Kulgam", "Kupwara", "Pulwama", "Punch", "Rajouri", "Reasi", "Samba", "Sopore", "Srinagar", "Udhampur"],
    "Jharkhand": ["Bokaro Steel City", "Chaibasa", "Chirkunda", "Deoghar", "Dhanbad", "Dumka", "Giridih", "Godda", "Gumla", "Hazaribagh", "Jamshedpur", "Medininagar", "Phusro", "Ramgarh", "Ranchi", "Sahebganj", "Simdega"],
    "Karnataka": ["Bagalkote", "Ballari", "Belagavi", "Bengaluru", "Bhadravathi", "Bidar", "Chamarajanagar", "Chikkamagaluru", "Chitradurga", "Dandeli", "Davanagere", "Gadag", "Gangavathi", "Hassan", "Haveri", "Hospet", "Hubballi", "Kalaburagi", "Karwar", "Kolar", "Koppal", "Mandya", "Mangaluru", "Mysuru", "Raichur", "Ramanagara", "Ranibennur", "Robertsonpet", "Shivamogga", "Sirsi", "Tumakuru", "Udupi", "Vijayapura", "Yadgir"],
    "Kerala": ["Alappuzha", "Kanhangad", "Kannur", "Kasaragod", "Kayamkulam", "Kochi", "Kollam", "Kottayam", "Koyilandy", "Kozhikode", "Malappuram", "Manjeri", "Nedumangad", "Neyyattinkara", "Palakkad", "Payyanur", "Ponnani", "Thalassery", "Thiruvananthapuram", "Thrissur", "Tirur", "Vatakara"],
    "Ladakh": ["Diskit", "Kargil", "Khalatse", "Leh", "Padum"],
    "Lakshadweep": ["Agatti", "Amini", "Andrott", "Bitra", "Chetlat", "Kadmat", "Kalpeni", "Kavaratti", "Kiltan", "Minicoy"],
    "Madhya Pradesh": ["Bhind", "Bhopal", "Burhanpur", "Chhatarpur", "Chhindwara", "Damoh", "Dewas", "Guna", "Gwalior", "Hoshangabad", "Indore", "Itarsi", "Jabalpur", "Khandwa", "Khargone", "Mandsaur", "Murwara", "Neemuch", "Pithampur", "Ratlam", "Rewa", "Sagar", "Satna", "Sehore", "Shivpuri", "Singrauli", "Ujjain", "Vidisha"],
    "Maharashtra": ["Achalpur", "Ahmednagar", "Akola", "Amravati", "Barshi", "Chandrapur", "Chhatrapati Sambhajinagar", "Dhule", "Gondia", "Hinganghat", "Ichalkaranji", "Jalgaon", "Jalna", "Kolhapur", "Latur", "Mumbai", "Nagpur", "Nanded", "Nandurbar", "Nashik", "Navi Mumbai", "Osmanabad", "Panvel", "Parbhani", "Pune", "Ratnagiri", "Sangli", "Satara", "Solapur", "Thane", "Udgir", "Wardha", "Yavatmal"],
    "Manipur": ["Bishnupur", "Churachandpur", "Imphal", "Jiribam", "Kakching", "Kangpokpi", "Moreh", "Senapati", "Tamenglong", "Thoubal", "Ukhrul"],
    "Meghalaya": ["Baghmara", "Cherrapunji", "Jowai", "Mairang", "Nongpoh", "Nongstoin", "Resubelpara", "Shillong", "Tura", "Williamnagar"],
    "Mizoram": ["Aizawl", "Champhai", "Hnahthial", "Khawzawl", "Kolasib", "Lawngtlai", "Lunglei", "Mamit", "Saiha", "Saitual", "Serchhip"],
    "Nagaland": ["Chumoukedima", "Dimapur", "Kiphire", "Kohima", "Longleng", "Mokokchung", "Mon", "Peren", "Phek", "Tuensang", "Wokha", "Zunheboto"],
    "Odisha": ["Angul", "Balasore", "Bargarh", "Baripada", "Berhampur", "Bhadrak", "Bhubaneswar", "Bolangir", "Cuttack", "Dhenkanal", "Jagatsinghpur", "Jeypore", "Jharsuguda", "Kendrapara", "Paradeep", "Puri", "Rayagada", "Rourkela", "Sambalpur"],
    "Puducherry": ["Karaikal", "Mahe", "Ozhukarai", "Puducherry", "Yanam"],
    "Punjab": ["Abohar", "Amritsar", "Barnala", "Batala", "Bathinda", "Fazilka", "Firozpur", "Hoshiarpur", "Jalandhar", "Kapurthala", "Khanna", "Ludhiana", "Malerkotla", "Mansa", "Moga", "Mohali", "Muktsar", "Pathankot", "Patiala", "Phagwara", "Rajpura", "Sangrur"],
    "Rajasthan": ["Ajmer", "Alwar", "Baran", "Beawar", "Bharatpur", "Bhilwara", "Bikaner", "Bundi", "Chittorgarh", "Churu", "Dholpur", "Gangapur City", "Hanumangarh", "Hindaun", "Jaipur", "Jhunjhunu", "Jodhpur", "Kishangarh", "Kota", "Nagaur", "Pali", "Sawai Madhopur", "Sikar", "Sri Ganganagar", "Sujangarh", "Tonk", "Udaipur"],
    "Sikkim": ["Gangtok", "Geyzing", "Jorethang", "Mangan", "Namchi", "Nayabazar", "Rangpo", "Ravangla", "Singtam"],
    "Tamil Nadu": ["Ambur", "Chennai", "Coimbatore", "Cuddalore", "Dindigul", "Erode", "Hosur", "Kancheepuram", "Karaikudi", "Kumbakonam", "Madurai", "Nagapattinam", "Nagercoil", "Neyveli", "Pollachi", "Pudukkottai", "Rajapalayam", "Ranipet", "Salem", "Sivakasi", "Thanjavur", "Thoothukudi", "Tiruchirappalli", "Tirunelveli", "Tiruppur", "Tiruvannamalai", "Vellore", "Viluppuram"],
    "Telangana": ["Adilabad", "Bodhan", "Hyderabad", "Jagtial", "Kamareddy", "Karimnagar", "Khammam", "Kothagudem", "Mahbubnagar", "Mancherial", "Mandamarri", "Miryalaguda", "Nalgonda", "Nirmal", "Nizamabad", "Palwancha", "Ramagundam", "Siddipet", "Suryapet", "Warangal"],
    "Tripura": ["Agartala", "Ambassa", "Belonia", "Bishalgarh", "Dharmanagar", "Kailashahar", "Khowai", "Melaghar", "Ranirbazar", "Santirbazar", "Teliamura", "Udaipur"],
    "Uttar Pradesh": ["Agra", "Aligarh", "Amroha", "Ayodhya", "Bahraich", "Banda", "Barabanki", "Bareilly", "Budaun", "Bulandshahr", "Deoria", "Etawah", "Farrukhabad", "Fatehpur", "Firozabad", "Ghazipur", "Ghaziabad", "Gonda", "Gorakhpur", "Greater Noida", "Hapur", "Hardoi", "Hathras", "Jaunpur", "Jhansi", "Kanpur", "Khurja", "Lakhimpur", "Lalitpur", "Lucknow", "Mainpuri", "Mathura", "Maunath Bhanjan", "Meerut", "Mirzapur", "Modinagar", "Moradabad", "Muzaffarnagar", "Noida", "Orai", "Pilibhit", "Prayagraj", "Raebareli", "Rampur", "Saharanpur", "Sambhal", "Shahjahanpur", "Sitapur", "Sultanpur", "Unnao", "Varanasi"],
    "Uttarakhand": ["Almora", "Chamoli", "Dehradun", "Haldwani", "Haridwar", "Jaspur", "Kashipur", "Kotdwar", "Manglaur", "Mussoorie", "Nainital", "Pauri", "Pithoragarh", "Ramnagar", "Rishikesh", "Roorkee", "Rudrapur", "Tehri"],
    "West Bengal": ["Alipurduar", "Asansol", "Baharampur", "Balurghat", "Bankura", "Bardhaman", "Basirhat", "Cooch Behar", "Dankuni", "Darjeeling", "Dhulian", "Durgapur", "Habra", "Haldia", "Jalpaiguri", "Kalimpong", "Kharagpur", "Kolkata", "Krishnanagar", "Malda", "Midnapore", "Nabadwip", "Purulia", "Raiganj", "Ranaghat", "Shantipur", "Siliguri"]
  };

  var countryInput = $('country');
  var stateSelect = $('state');
  var manualStateInput = $('manualStateInput');
  var citySelect = $('citySelect');
  var otherCityInput = $('otherCityInput');
  var cityHidden = $('city');

  if (stateSelect && citySelect) {
    // Populate Indian states and Union Territories
    var stateNames = Object.keys(INDIA_LOCATIONS).sort();
    stateSelect.innerHTML = '<option value="">-- Select State / Union Territory --</option>';
    stateNames.forEach(function (s) {
      var opt = document.createElement('option');
      opt.value = s;
      opt.textContent = s;
      stateSelect.appendChild(opt);
    });

    function loadCitiesForState(selectedState, targetSavedCity) {
      if (!selectedState || !INDIA_LOCATIONS[selectedState]) {
        citySelect.innerHTML = '<option value="">Select State First</option>';
        citySelect.disabled = true;
        if (otherCityInput) {
          otherCityInput.style.display = 'none';
          otherCityInput.value = '';
        }
        if (cityHidden) cityHidden.value = '';
        return;
      }

      citySelect.disabled = false;
      citySelect.innerHTML = '<option value="">-- Select City --</option>';

      var cities = INDIA_LOCATIONS[selectedState].slice().sort();
      cities.forEach(function (cityName) {
        var opt = document.createElement('option');
        opt.value = cityName;
        opt.textContent = cityName;
        citySelect.appendChild(opt);
      });

      // Add "Other" option
      var otherOpt = document.createElement('option');
      otherOpt.value = 'Other';
      otherOpt.textContent = 'Other (Location not listed)';
      citySelect.appendChild(otherOpt);

      // Handle saved city selection
      if (targetSavedCity) {
        var found = cities.indexOf(targetSavedCity) !== -1;
        if (found) {
          citySelect.value = targetSavedCity;
          if (cityHidden) cityHidden.value = targetSavedCity;
          if (otherCityInput) otherCityInput.style.display = 'none';
        } else {
          citySelect.value = 'Other';
          if (otherCityInput) {
            otherCityInput.style.display = 'block';
            otherCityInput.value = targetSavedCity;
          }
          if (cityHidden) cityHidden.value = targetSavedCity;
        }
      }
    }

    // State change event
    stateSelect.addEventListener('change', function () {
      if (otherCityInput) {
        otherCityInput.value = '';
        otherCityInput.style.display = 'none';
      }
      if (cityHidden) cityHidden.value = '';
      loadCitiesForState(this.value, null);
    });

    // City dropdown change event
    citySelect.addEventListener('change', function () {
      if (this.value === 'Other') {
        if (otherCityInput) {
          otherCityInput.style.display = 'block';
          otherCityInput.focus();
          if (cityHidden) cityHidden.value = otherCityInput.value.trim();
        }
      } else {
        if (otherCityInput) {
          otherCityInput.style.display = 'none';
          otherCityInput.value = '';
        }
        if (cityHidden) cityHidden.value = this.value;
      }
    });

    // Manual city input event
    if (otherCityInput) {
      otherCityInput.addEventListener('input', function () {
        if (cityHidden) cityHidden.value = this.value.trim();
      });
    }

    // Country fallback logic
    function handleCountryChange() {
      var cVal = (countryInput ? countryInput.value.trim() : 'India').toLowerCase();
      var isIndia = !cVal || cVal === 'india';

      if (!isIndia) {
        // Fallback for non-India countries
        if (manualStateInput) {
          manualStateInput.style.display = 'block';
          stateSelect.style.display = 'none';
          stateSelect.required = false;
        }
        if (citySelect) {
          citySelect.style.display = 'none';
          citySelect.required = false;
        }
        if (otherCityInput) {
          otherCityInput.style.display = 'block';
          otherCityInput.placeholder = 'Enter city name';
        }
      } else {
        if (manualStateInput) {
          manualStateInput.style.display = 'none';
          stateSelect.style.display = 'block';
          stateSelect.required = true;
        }
        if (citySelect) {
          citySelect.style.display = 'block';
          citySelect.required = true;
        }
        if (otherCityInput && citySelect.value !== 'Other') {
          otherCityInput.style.display = 'none';
        }
      }
    }

    if (countryInput) {
      countryInput.addEventListener('input', handleCountryChange);
      countryInput.addEventListener('change', handleCountryChange);
    }

    if (manualStateInput) {
      manualStateInput.addEventListener('input', function () {
        if (stateSelect) {
          var val = this.value.trim();
          var existingOpt = stateSelect.querySelector('option[value="' + val + '"]');
          if (!existingOpt) {
            var newOpt = document.createElement('option');
            newOpt.value = val;
            newOpt.textContent = val;
            stateSelect.appendChild(newOpt);
          }
          stateSelect.value = val;
        }
      });
    }

    // Initialize saved values (e.g. from existing application record)
    var savedState = stateSelect.getAttribute('data-saved-value') || '';
    var savedCity = (citySelect.getAttribute('data-saved-value') || (cityHidden ? cityHidden.value : '')).trim();

    if (savedState) {
      stateSelect.value = savedState;
      loadCitiesForState(savedState, savedCity);
    }
  }

  // --- 3. Highest Qualification: "Other" Specification Toggle ---
  var qualSelect = $('qualification');
  var otherQualGroup = $('otherQualificationGroup');
  var otherQualInput = $('other_qualification');

  if (qualSelect && otherQualGroup && otherQualInput) {
    function toggleOtherQual() {
      if (qualSelect.value === 'Other') {
        otherQualGroup.style.display = 'block';
        otherQualInput.required = true;
      } else {
        otherQualGroup.style.display = 'none';
        otherQualInput.required = false;
        otherQualInput.value = '';
      }
    }
    qualSelect.addEventListener('change', toggleOtherQual);
    toggleOtherQual();
  }

  // --- 4. Candidate Type Toggle (Fresher vs Experienced) ---
  var expDetailsSection = $('experienceDetailsSection');
  var expYearsInput = $('experience_years');
  var companyInput = $('company_name');
  var jobTitleInput = $('job_title');
  var candidateTypeRadios = document.querySelectorAll('input[name="candidate_type"]');

  function handleCandidateType() {
    var selectedType = 'Fresher';
    candidateTypeRadios.forEach(function (radio) {
      if (radio.checked) selectedType = radio.value;
    });

    if (expDetailsSection) {
      if (selectedType === 'Experienced') {
        expDetailsSection.style.display = 'block';
        if (expYearsInput) expYearsInput.required = true;
        if (companyInput) companyInput.required = true;
        if (jobTitleInput) jobTitleInput.required = true;
      } else {
        expDetailsSection.style.display = 'none';
        if (expYearsInput) { expYearsInput.required = false; expYearsInput.value = ''; }
        if (companyInput) { companyInput.required = false; companyInput.value = ''; }
        if (jobTitleInput) { jobTitleInput.required = false; jobTitleInput.value = ''; }
        var expMonths = $('experience_months');
        if (expMonths) expMonths.value = '0';
        var notice = $('notice_period');
        if (notice) notice.value = '';
      }
    }
  }

  candidateTypeRadios.forEach(function (radio) {
    radio.addEventListener('change', handleCandidateType);
  });
  handleCandidateType();

  // --- 5. Interactive Skills Tags & Suggestions ---
  var skillsTagsContainer = $('skillsTagsContainer');
  var skillInputText = $('skillInputText');
  var addSkillBtn = $('addSkillBtn');
  var skillsHidden = $('skillsHidden');
  var currentSkills = [];

  // Initialize skills from hidden value if present (e.g. form resubmission)
  if (skillsHidden && skillsHidden.value.trim()) {
    currentSkills = skillsHidden.value.split(',')
      .map(function (s) { return s.trim(); })
      .filter(function (s) { return s.length > 0; });
    renderSkills();
  }

  function renderSkills() {
    if (!skillsTagsContainer || !skillsHidden) return;
    skillsTagsContainer.innerHTML = '';
    
    currentSkills.forEach(function (skill, index) {
      var tag = document.createElement('span');
      tag.className = 'skill-tag';
      tag.innerHTML = skill + ' <button type="button" class="skill-tag-remove" data-index="' + index + '" aria-label="Remove skill">&times;</button>';
      skillsTagsContainer.appendChild(tag);
    });

    skillsHidden.value = currentSkills.join(', ');

    // Bind remove buttons
    var removeButtons = skillsTagsContainer.querySelectorAll('.skill-tag-remove');
    removeButtons.forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        var idx = parseInt(this.getAttribute('data-index'), 10);
        currentSkills.splice(idx, 1);
        renderSkills();
      });
    });
  }

  function addSkill(name) {
    var trimmed = name.trim();
    if (!trimmed) return;
    
    // Support comma-separated batch adding
    var parts = trimmed.split(',').map(function (p) { return p.trim(); }).filter(Boolean);
    parts.forEach(function (part) {
      var lower = part.toLowerCase();
      var exists = currentSkills.some(function (s) { return s.toLowerCase() === lower; });
      if (!exists) {
        currentSkills.push(part);
      }
    });

    renderSkills();
    if (skillInputText) skillInputText.value = '';
  }

  if (addSkillBtn && skillInputText) {
    addSkillBtn.addEventListener('click', function (e) {
      e.preventDefault();
      addSkill(skillInputText.value);
    });

    skillInputText.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        e.preventDefault();
        addSkill(skillInputText.value);
      }
    });

    skillInputText.addEventListener('blur', function () {
      if (this.value && this.value.trim()) {
        addSkill(this.value);
      }
    });
  }

  // Suggestion pill clicks
  var suggestionPills = document.querySelectorAll('.suggestion-pill');
  suggestionPills.forEach(function (pill) {
    pill.addEventListener('click', function () {
      var skillName = this.getAttribute('data-skill') || this.textContent.trim();
      addSkill(skillName);
    });
  });

  // --- 6. Photograph Upload & Live Preview ---
  var photoInput = $('photo');
  var photoPreviewBox = $('photoPreviewBox');
  var photoPreviewImg = $('photoPreviewImg');
  var photoPlaceholder = $('photoPlaceholder');
  var photoSelectedBadge = $('photoSelectedBadge');
  var photoSelectedName = $('photoSelectedName');
  var photoSelectedSize = $('photoSelectedSize');
  var photoRemoveBtn = $('photoRemoveBtn');
  var photoDropzone = $('photoDropzone');

  var ALLOWED_PHOTO_EXTS = ['jpg', 'jpeg', 'png', 'webp'];
  var MAX_PHOTO_BYTES = 500 * 1024; // 500 KB

  function handlePhotoFile(file) {
    if (!file) return;

    var ext = file.name.split('.').pop().toLowerCase();
    if (ALLOWED_PHOTO_EXTS.indexOf(ext) === -1) {
      alert('Photograph must be JPG, JPEG, PNG, or WEBP.');
      clearPhoto();
      return;
    }

    if (file.size > MAX_PHOTO_BYTES) {
      alert('Photograph exceeds maximum size of 500 KB.');
      clearPhoto();
      return;
    }

    // Display image preview
    var reader = new FileReader();
    reader.onload = function (e) {
      if (photoPreviewImg) {
        photoPreviewImg.src = e.target.result;
        photoPreviewImg.style.display = 'block';
      }
      if (photoPlaceholder) {
        photoPlaceholder.style.display = 'none';
      }
    };
    reader.readAsDataURL(file);

    // Show details badge
    if (photoSelectedBadge && photoSelectedName && photoSelectedSize) {
      photoSelectedName.textContent = file.name;
      photoSelectedSize.textContent = formatBytes(file.size);
      photoSelectedBadge.style.display = 'flex';
    }
  }

  function clearPhoto() {
    if (photoInput) photoInput.value = '';
    if (photoPreviewImg) {
      photoPreviewImg.src = '';
      photoPreviewImg.style.display = 'none';
    }
    if (photoPlaceholder) photoPlaceholder.style.display = 'flex';
    if (photoSelectedBadge) photoSelectedBadge.style.display = 'none';
  }

  if (photoInput) {
    photoInput.addEventListener('change', function () {
      if (this.files && this.files[0]) {
        handlePhotoFile(this.files[0]);
      }
    });
  }

  if (photoRemoveBtn) {
    photoRemoveBtn.addEventListener('click', function (e) {
      e.preventDefault();
      clearPhoto();
    });
  }

  // --- 7. Resume Upload & File Feedback ---
  var resumeInput = $('resume');
  var resumeSelectedBadge = $('resumeSelectedBadge');
  var resumeSelectedName = $('resumeSelectedName');
  var resumeSelectedSize = $('resumeSelectedSize');
  var resumeRemoveBtn = $('resumeRemoveBtn');
  var resumeDropzone = $('resumeDropzone');

  var ALLOWED_RESUME_EXTS = ['pdf', 'doc', 'docx', 'txt', 'rtf'];
  var MAX_RESUME_BYTES = 2 * 1024 * 1024; // 2 MB

  function handleResumeFile(file) {
    if (!file) return;

    var ext = file.name.split('.').pop().toLowerCase();
    if (ALLOWED_RESUME_EXTS.indexOf(ext) === -1) {
      alert('Resume file must be PDF, DOC, DOCX, TXT, or RTF.');
      clearResume();
      return;
    }

    if (file.size > MAX_RESUME_BYTES) {
      alert('Resume file exceeds maximum size of 2 MB.');
      clearResume();
      return;
    }

    if (resumeSelectedBadge && resumeSelectedName && resumeSelectedSize) {
      resumeSelectedName.textContent = file.name;
      resumeSelectedSize.textContent = formatBytes(file.size);
      resumeSelectedBadge.style.display = 'flex';
    }
  }

  function clearResume() {
    if (resumeInput) resumeInput.value = '';
    if (resumeSelectedBadge) resumeSelectedBadge.style.display = 'none';
  }

  if (resumeInput) {
    resumeInput.addEventListener('change', function () {
      if (this.files && this.files[0]) {
        handleResumeFile(this.files[0]);
      }
    });
  }

  if (resumeRemoveBtn) {
    resumeRemoveBtn.addEventListener('click', function (e) {
      e.preventDefault();
      clearResume();
    });
  }

  // Drag and drop events for dropzones
  [
    { dropzone: photoDropzone, input: photoInput, handler: handlePhotoFile },
    { dropzone: resumeDropzone, input: resumeInput, handler: handleResumeFile }
  ].forEach(function (item) {
    if (!item.dropzone) return;

    ['dragenter', 'dragover'].forEach(function (eventName) {
      item.dropzone.addEventListener(eventName, function (e) {
        e.preventDefault();
        e.stopPropagation();
        item.dropzone.classList.add('drag-over');
      });
    });

    ['dragleave', 'drop'].forEach(function (eventName) {
      item.dropzone.addEventListener(eventName, function (e) {
        e.preventDefault();
        e.stopPropagation();
        item.dropzone.classList.remove('drag-over');
      });
    });

    item.dropzone.addEventListener('drop', function (e) {
      var dt = e.dataTransfer;
      if (dt && dt.files && dt.files.length) {
        var file = dt.files[0];
        if (item.input) {
          // Note: DataTransfer to input.files is supported in modern browsers
          try {
            item.input.files = dt.files;
          } catch (err) {}
        }
        item.handler(file);
      }
    });
  });

  // --- 8. Clear Form Button ---
  var clearFormBtn = $('clearFormBtn');
  var appForm = $('jobApplicationForm') || $('applicationForm');

  if (clearFormBtn && appForm) {
    clearFormBtn.addEventListener('click', function (e) {
      if (confirm('Are you sure you want to clear the entire form? All entered information will be lost.')) {
        appForm.reset();
        clearPhoto();
        clearResume();
        currentSkills = [];
        renderSkills();
        handleCandidateType();
        toggleOtherQual();
        if (ageInput) ageInput.value = '';
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }
    });
  }

  // --- 9. Form Submission State Guard ---
  if (appForm) {
    appForm.addEventListener('submit', function (e) {
      // Auto-add any pending text in skillInputText before validation
      if (skillInputText && skillInputText.value.trim()) {
        addSkill(skillInputText.value);
      }
      if (skillsHidden) {
        skillsHidden.value = currentSkills.join(', ');
      }

      // Validate skills is not empty
      if (!skillsHidden || !skillsHidden.value.trim() || currentSkills.length === 0) {
        e.preventDefault();
        alert('Please add at least one skill before submitting your application.');
        if (skillInputText) skillInputText.focus();
        return;
      }

      var submitBtn = $('submitApplicationBtn');
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" style="animation: spin 1s linear infinite;"><line x1="12" y1="2" x2="12" y2="6"/><line x1="12" y1="18" x2="12" y2="22"/><line x1="4.93" y1="4.93" x2="7.76" y2="7.76"/><line x1="16.24" y1="16.24" x2="19.07" y2="19.07"/><line x1="2" y1="12" x2="6" y2="12"/><line x1="18" y1="12" x2="22" y2="12"/><line x1="4.93" y1="19.07" x2="7.76" y2="16.24"/><line x1="16.24" y1="7.76" x2="19.07" y2="4.93"/></svg> Submitting Application...';
      }
    });
  }
});
