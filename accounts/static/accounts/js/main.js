/* DriveGo — Client-Side Interactivity (Lucide, AJAX favourites, booking estimator) */

document.addEventListener('DOMContentLoaded', () => {
  if (window.lucide) {
    lucide.createIcons();
  }

  initSidebar();
  initNotifications();
  initAlerts();
  initFavouriteButtons();
  initGallery();
  initBookingCalculator();
  initProfilePreview();
});

function getCookie(name) {
  let value = null;
  if (document.cookie && document.cookie !== '') {
    const cookies = document.cookie.split(';');
    for (let i = 0; i < cookies.length; i += 1) {
      const cookie = cookies[i].trim();
      if (cookie.startsWith(`${name}=`)) {
        value = decodeURIComponent(cookie.substring(name.length + 1));
        break;
      }
    }
  }
  return value;
}

function formatINR(num) {
  const rounded = Math.round(Number(num) || 0);
  return `₹${rounded.toLocaleString('en-IN')}`;
}

/* Mobile Sidebar */
function initSidebar() {
  const sidebar = document.getElementById('sidebar');
  const overlay = document.getElementById('sidebarOverlay');
  const openBtn = document.getElementById('mobileMenuBtn');
  const closeBtn = document.getElementById('sidebarCloseBtn');

  if (!sidebar || !overlay) return;

  const open = () => {
    sidebar.classList.add('open');
    overlay.classList.add('open');
  };
  const close = () => {
    sidebar.classList.remove('open');
    overlay.classList.remove('open');
  };

  if (openBtn) openBtn.addEventListener('click', open);
  if (closeBtn) closeBtn.addEventListener('click', close);
  overlay.addEventListener('click', close);
}

/* Notifications Dropdown */
function initNotifications() {
  const toggleBtn = document.getElementById('notifToggleBtn');
  const dropdown = document.getElementById('notifDropdown');
  const markReadBtn = document.getElementById('markAllReadBtn');
  const badge = document.getElementById('notifBadge');

  if (!toggleBtn || !dropdown) return;

  toggleBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    dropdown.classList.toggle('open');
  });

  document.addEventListener('click', (e) => {
    if (!dropdown.contains(e.target) && !toggleBtn.contains(e.target)) {
      dropdown.classList.remove('open');
    }
  });

  if (markReadBtn) {
    markReadBtn.addEventListener('click', async (e) => {
      e.preventDefault();
      const url = markReadBtn.dataset.url;
      if (!url) return;
      try {
        const res = await fetch(url, {
          method: 'POST',
          headers: {
            'X-CSRFToken': getCookie('csrftoken'),
            'X-Requested-With': 'fetch',
          },
        });
        if (res.ok) {
          document.querySelectorAll('.notif-item.unread').forEach((el) => {
            el.classList.remove('unread');
          });
          if (badge) badge.remove();
          markReadBtn.remove();
        }
      } catch (err) {
        console.error(err);
      }
    });
  }
}

/* Dismissible Alerts */
function initAlerts() {
  document.querySelectorAll('.alert-close').forEach((btn) => {
    btn.addEventListener('click', () => {
      const alert = btn.closest('.alert');
      if (alert) alert.remove();
    });
  });
}

/* AJAX Favourite Toggle */
function initFavouriteButtons() {
  document.querySelectorAll('[data-fav-url]').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      e.preventDefault();
      const url = btn.dataset.favUrl;
      if (!url) return;
      try {
        const res = await fetch(url, {
          method: 'POST',
          headers: {
            'X-CSRFToken': getCookie('csrftoken'),
            'X-Requested-With': 'fetch',
          },
        });
        if (!res.ok) return;
        const data = await res.json();
        btn.classList.toggle('is-fav', data.is_favourite);
        btn.setAttribute(
          'aria-label',
          data.is_favourite ? 'Remove from favourites' : 'Save to favourites'
        );
        const navCount = document.getElementById('navFavouriteCount');
        if (navCount && typeof data.count === 'number') {
          navCount.textContent = data.count;
        }
      } catch (err) {
        console.error('Favourite toggle error:', err);
      }
    });
  });
}

/* Car Detail Image Gallery */
function initGallery() {
  const mainImg = document.getElementById('galleryMainImg');
  const thumbs = document.querySelectorAll('.gallery-thumb');
  if (!mainImg || thumbs.length === 0) return;

  thumbs.forEach((thumb) => {
    thumb.addEventListener('click', () => {
      const src = thumb.dataset.src;
      if (src) {
        mainImg.src = src;
        thumbs.forEach((t) => t.classList.remove('active'));
        thumb.classList.add('active');
      }
    });
  });
}

/* Live Booking Price Estimate + Server Availability Check */
function initBookingCalculator() {
  const container = document.getElementById('bookingCalculator');
  if (!container) return;

  const rate = Number(container.dataset.rate || 0);
  const availUrl = container.dataset.availUrl || '';
  const pickupInput = document.getElementById('id_pickup_date');
  const returnInput = document.getElementById('id_return_date');
  const daysEl = document.getElementById('calcDays');
  const totalEl = document.getElementById('calcTotal');
  const statusEl = document.getElementById('availabilityStatus');
  const submitBtn = document.getElementById('confirmBookingBtn');

  if (!pickupInput || !returnInput) return;

  async function update() {
    const pVal = pickupInput.value;
    const rVal = returnInput.value;
    if (pVal) {
      returnInput.min = pVal;
    }

    if (!pVal || !rVal) {
      if (daysEl) daysEl.textContent = '0 days';
      if (totalEl) totalEl.textContent = formatINR(0);
      return;
    }

    const pDate = new Date(`${pVal}T00:00:00`);
    const rDate = new Date(`${rVal}T00:00:00`);
    const diffDays = Math.round((rDate - pDate) / (1000 * 60 * 60 * 24));

    if (diffDays <= 0) {
      if (daysEl) daysEl.textContent = 'Invalid dates';
      if (totalEl) totalEl.textContent = formatINR(0);
      if (statusEl) {
        statusEl.className = 'availability-pill err';
        statusEl.textContent = 'Return date must be after pickup date.';
        statusEl.style.display = 'flex';
      }
      if (submitBtn) submitBtn.disabled = true;
      return;
    }

    if (daysEl) daysEl.textContent = `${diffDays} day${diffDays === 1 ? '' : 's'}`;
    if (totalEl) totalEl.textContent = formatINR(diffDays * rate);

    if (availUrl) {
      try {
        const res = await fetch(
          `${availUrl}?pickup_date=${encodeURIComponent(pVal)}&return_date=${encodeURIComponent(rVal)}`
        );
        if (res.ok) {
          const data = await res.json();
          if (statusEl) {
            statusEl.style.display = 'flex';
            statusEl.className = `availability-pill ${data.available ? 'ok' : 'err'}`;
            statusEl.textContent = data.message;
          }
          if (data.available && typeof data.total_price === 'number' && totalEl) {
            totalEl.textContent = formatINR(data.total_price);
          }
          if (submitBtn) submitBtn.disabled = !data.available;
        }
      } catch (err) {
        console.error(err);
      }
    }
  }

  pickupInput.addEventListener('change', update);
  returnInput.addEventListener('change', update);
  update();
}

/* Profile Picture Preview */
function initProfilePreview() {
  const fileInput = document.getElementById('id_profile_picture');
  const preview = document.getElementById('profileAvatarPreview');
  if (!fileInput || !preview) return;

  fileInput.addEventListener('change', () => {
    const file = fileInput.files && fileInput.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (e) => {
      preview.innerHTML = `<img src="${e.target.result}" alt="Profile preview">`;
    };
    reader.readAsDataURL(file);
  });
}

/* Auth Helpers (Preserved compatibility) */
function togglePassword(inputId, btn) {
  const input = document.getElementById(inputId);
  if (!input) return;
  const showing = input.type === 'text';
  input.type = showing ? 'password' : 'text';
  if (btn) {
    btn.setAttribute('aria-label', showing ? 'Show password' : 'Hide password');
  }
}

function validateLoginForm() {
  const username = document.getElementById('login-username');
  const password = document.getElementById('login-password');
  if (!username || !password) return true;
  if (username.value.trim() === '' || password.value === '') {
    alert('Please fill in both username and password.');
    return false;
  }
  return true;
}

function validateRegisterForm() {
  const password = document.getElementById('reg-password');
  const confirmPassword = document.getElementById('reg-confirm');
  if (!password || !confirmPassword) return true;
  if (password.value.length < 8) {
    alert('Password must be at least 8 characters long.');
    return false;
  }
  if (password.value !== confirmPassword.value) {
    alert('Passwords do not match.');
    return false;
  }
  return true;
}
