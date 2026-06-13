// Auto-dismiss alerts after 4 seconds
document.addEventListener('DOMContentLoaded', () => {
  setTimeout(() => {
    document.querySelectorAll('.alert').forEach(a => {
      const bsAlert = new bootstrap.Alert(a);
      bsAlert.close();
    });
  }, 4000);

  // Confirm delete buttons
  document.querySelectorAll('[data-confirm]').forEach(btn => {
    btn.addEventListener('click', e => {
      if (!confirm(btn.dataset.confirm)) e.preventDefault();
    });
  });

  // Set min checkout date when checkin changes
  const ci = document.getElementById('checkIn');
  const co = document.getElementById('checkOut');
  if (ci && co) {
    ci.addEventListener('change', () => {
      co.min = ci.value;
      if (co.value && co.value <= ci.value) co.value = '';
    });
  }
});
