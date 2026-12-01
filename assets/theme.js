/* Applies the saved theme before first paint (aiosd.theme = dark|light|auto). */
(function () {
  var t = 'auto';
  try { t = localStorage.getItem('aiosd.theme') || 'auto'; } catch (e) { /* storage blocked */ }
  if (t === 'dark' || t === 'light') document.documentElement.setAttribute('data-theme', t);
})();
