// Время занятия считается по серверной дате и переживает обновление страницы.
const toggle = document.querySelector('[data-show-timer]');
const timer = document.querySelector('[data-focus-timer]');
if (toggle && timer) {
  const started = Date.parse(timer.dataset.startedAt);
  function update() {
    if (!Number.isFinite(started) || !toggle.checked) return;
    const seconds = Math.max(0, Math.floor((Date.now() - started) / 1000));
    const hours = Math.floor(seconds / 3600);
    const minutes = String(Math.floor(seconds / 60) % 60).padStart(2, '0');
    const remainder = String(seconds % 60).padStart(2, '0');
    timer.textContent = `${hours ? `${hours}:` : ''}${minutes}:${remainder}`;
  }
  toggle.addEventListener('change', () => { timer.hidden = !toggle.checked; update(); });
  timer.hidden = !toggle.checked;
  update();
  setInterval(update, 1000);
}

const booking = document.querySelector('[data-booking-completion]');
if (booking) {
  const start = Date.parse(booking.dataset.bookingStart);
  function enableCompletion() {
    if (Number.isFinite(start) && Date.now() >= start) {
      booking.hidden = false;
      booking.querySelector('[data-booking-field]').name = 'complete_booking';
    }
  }
  enableCompletion();
  setInterval(enableCompletion, 1000);
}
