/**
 * MMM Bracket Scorer 2026 — Main JS
 */

document.addEventListener('DOMContentLoaded', function () {

  // --- Auto-dismiss flash alerts after 4 seconds ---
  const alerts = document.querySelectorAll('.alert.alert-dismissible');
  alerts.forEach(function (el) {
    setTimeout(function () {
      const bsAlert = bootstrap.Alert.getOrCreateInstance(el);
      if (bsAlert) bsAlert.close();
    }, 4000);
  });

  // --- Restore active tab from sessionStorage per page ---
  const pageKey = 'mmm-tab-' + window.location.pathname;

  function saveActiveTab(tabId) {
    try { sessionStorage.setItem(pageKey, tabId); } catch (e) {}
  }

  function restoreActiveTab() {
    try {
      const saved = sessionStorage.getItem(pageKey);
      if (saved) {
        const btn = document.querySelector(`button[data-bs-target="${saved}"]`);
        if (btn) {
          const tab = bootstrap.Tab.getOrCreateInstance(btn);
          tab.show();
        }
      }
    } catch (e) {}
  }

  // Listen to tab-show events and save
  document.querySelectorAll('[data-bs-toggle="tab"]').forEach(function (btn) {
    btn.addEventListener('shown.bs.tab', function (e) {
      saveActiveTab(e.target.getAttribute('data-bs-target'));
    });
  });

  restoreActiveTab();

  // --- Entry form: highlight selects that have a pick ---
  const pickSelects = document.querySelectorAll('.pick-select');
  pickSelects.forEach(function (sel) {
    function updateStyle() {
      if (sel.value && sel.value !== '0') {
        sel.classList.remove('border-secondary');
        sel.classList.add('border-info');
      } else {
        sel.classList.remove('border-info');
        sel.classList.add('border-secondary');
      }
    }
    sel.addEventListener('change', updateStyle);
    updateStyle();
  });

  // --- Confirm before navigating away from unsaved entry form ---
  const entryForm = document.getElementById('entryForm');
  if (entryForm) {
    let formDirty = false;

    entryForm.addEventListener('change', function () {
      formDirty = true;
    });

    entryForm.addEventListener('submit', function () {
      formDirty = false;
    });

    window.addEventListener('beforeunload', function (e) {
      if (formDirty) {
        e.preventDefault();
        e.returnValue = 'You have unsaved picks. Are you sure you want to leave?';
      }
    });
  }

});
