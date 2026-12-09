/**
 * Jobly - Admin Recruitment Dashboard & Analytics
 * Integrates Chart.js visualizations with real database figures.
 */

document.addEventListener('DOMContentLoaded', function () {
  if (typeof Chart === 'undefined') return;

  // Chart Global Typography Defaults
  Chart.defaults.font.family = "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif";
  Chart.defaults.font.size = 12;
  Chart.defaults.color = '#64748B';
  Chart.defaults.plugins.legend.labels.usePointStyle = true;
  Chart.defaults.plugins.legend.labels.boxWidth = 8;
  Chart.defaults.plugins.tooltip.padding = 10;
  Chart.defaults.plugins.tooltip.cornerRadius = 6;

  // ----------------- Dashboard Status Donut Chart -----------------
  var statusCanvas = document.getElementById('statusDonutChart');
  if (statusCanvas && window.dashboardChartData) {
    var rawStatus = window.dashboardChartData.statuses || {};
    var labels = Object.keys(rawStatus);
    var data = Object.values(rawStatus);

    var statusColors = {
      'New': '#0369A1',
      'Under Review': '#B45309',
      'Shortlisted': '#4338CA',
      'Interview Scheduled': '#86198F',
      'Selected': '#15803D',
      'Rejected': '#B91C1C'
    };

    var bgColors = labels.map(function (k) { return statusColors[k] || '#94A3B8'; });

    new Chart(statusCanvas, {
      type: 'doughnut',
      data: {
        labels: labels.length ? labels : ['No Data'],
        datasets: [{
          data: data.length ? data : [1],
          backgroundColor: bgColors.length ? bgColors : ['#E2E8F0'],
          borderWidth: 2,
          borderColor: '#FFFFFF'
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '70%',
        plugins: {
          legend: { position: 'bottom' }
        }
      }
    });
  }

  // ----------------- Dashboard Experience Bar Chart -----------------
  var expCanvas = document.getElementById('experienceBarChart');
  if (expCanvas && window.dashboardChartData) {
    var rawExp = window.dashboardChartData.experience || {};
    var expLabels = Object.keys(rawExp);
    var expData = Object.values(rawExp);

    new Chart(expCanvas, {
      type: 'bar',
      data: {
        labels: expLabels.length ? expLabels : ['Fresher', 'Experienced'],
        datasets: [{
          label: 'Applications',
          data: expData.length ? expData : [0, 0],
          backgroundColor: ['#1D4ED8', '#64748B'],
          borderRadius: 4,
          maxBarThickness: 44
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            ticks: { precision: 0 },
            grid: { color: '#F1F5F9' }
          },
          x: {
            grid: { display: false }
          }
        },
        plugins: {
          legend: { display: false }
        }
      }
    });
  }

  // ----------------- Analytics Page Deep Dives -----------------
  var timelineCanvas = document.getElementById('timelineLineChart');
  if (timelineCanvas && window.analyticsChartData) {
    var tData = window.analyticsChartData;

    new Chart(timelineCanvas, {
      type: 'line',
      data: {
        labels: tData.dates.length ? tData.dates : ['No Activity'],
        datasets: [{
          label: 'Applications Submitted',
          data: tData.timeline_counts.length ? tData.timeline_counts : [0],
          borderColor: '#1D4ED8',
          backgroundColor: 'rgba(29, 78, 216, 0.08)',
          fill: true,
          tension: 0.3,
          pointRadius: 4,
          pointBackgroundColor: '#1D4ED8'
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            ticks: { precision: 0 },
            grid: { color: '#F1F5F9' }
          },
          x: {
            grid: { display: false }
          }
        }
      }
    });
  }

  var qualCanvas = document.getElementById('qualificationBarChart');
  if (qualCanvas && window.analyticsChartData) {
    var qData = window.analyticsChartData;

    new Chart(qualCanvas, {
      type: 'bar',
      data: {
        labels: qData.qual_labels.length ? qData.qual_labels : ['None'],
        datasets: [{
          label: 'Applicants',
          data: qData.qual_counts.length ? qData.qual_counts : [0],
          backgroundColor: '#4338CA',
          borderRadius: 4,
          maxBarThickness: 36
        }]
      },
      options: {
        indexAxis: 'y',
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: {
            beginAtZero: true,
            ticks: { precision: 0 },
            grid: { color: '#F1F5F9' }
          },
          y: {
            grid: { display: false }
          }
        },
        plugins: {
          legend: { display: false }
        }
      }
    });
  }

  var jobDistCanvas = document.getElementById('jobDistBarChart');
  if (jobDistCanvas && window.analyticsChartData) {
    var jData = window.analyticsChartData;

    new Chart(jobDistCanvas, {
      type: 'bar',
      data: {
        labels: jData.job_labels.length ? jData.job_labels : ['None'],
        datasets: [{
          label: 'Applications',
          data: jData.job_counts.length ? jData.job_counts : [0],
          backgroundColor: '#0369A1',
          borderRadius: 4,
          maxBarThickness: 40
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            ticks: { precision: 0 },
            grid: { color: '#F1F5F9' }
          },
          x: {
            grid: { display: false }
          }
        },
        plugins: {
          legend: { display: false }
        }
      }
    });
  }
});
