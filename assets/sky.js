/* The header sky: colour follows the real sun over Dublin, clouds and rain follow the weather code. */
window.SKY = (function () {
  var LAT = 53.35, LON = -6.26, RAD = Math.PI / 180;

  // Low-precision solar position (NOAA approximation): good to well under a degree.
  function sun(date) {
    var d = date.getTime() / 86400000 + 2440587.5 - 2451545;
    var g = (357.529 + 0.98560028 * d) * RAD;
    var q = 280.459 + 0.98564736 * d;
    var l = (q + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * RAD;
    var e = 23.439 * RAD;
    var ra = Math.atan2(Math.cos(e) * Math.sin(l), Math.cos(l));
    var dec = Math.asin(Math.sin(e) * Math.sin(l));
    var gmst = (18.697374558 + 24.06570982441908 * d) * 15;
    var h = (gmst + LON) * RAD - ra;
    h = Math.atan2(Math.sin(h), Math.cos(h)); // -PI..PI, 0 at solar noon
    var alt = Math.asin(Math.sin(LAT * RAD) * Math.sin(dec) + Math.cos(LAT * RAD) * Math.cos(dec) * Math.cos(h));
    return { alt: alt / RAD, hour: h / RAD };
  }
  function phase(alt) { return alt > 6 ? 'day' : alt > -8 ? 'twilight' : 'night'; }

  function paint(date, code) {
    var sky = document.getElementById('sky'), orb = document.getElementById('sky-orb');
    if (!sky || !orb) return;
    var s = sun(date), p = phase(s.alt);
    sky.setAttribute('data-phase', p);
    var wet = code !== null && code >= 51 && !(code >= 71 && code <= 77) && code !== 85 && code !== 86;
    var cloud = code === null || code < 2 ? 'clear' : code === 2 ? 'some' : 'full';
    sky.setAttribute('data-cloud', cloud);
    sky.classList.toggle('is-wet', wet);
    // The sun tracks east to west across the right of the sky, clear of the text. At night it is the moon, parked.
    var x = p === 'night' ? 0.72 : Math.min(1, Math.max(0, (s.hour + 125) / 250));
    var y = p === 'night' ? 0.72 : Math.min(1, Math.max(0, s.alt / 60));
    orb.style.left = (50 + x * 44) + '%';
    orb.style.bottom = (16 + y * 58) + '%';
  }
  return { sun: sun, phase: phase, paint: paint };
})();
