/* WMO weather code -> { text, glyph }. Glyphs use U+FE0E (text presentation), never emoji. */
window.WMO = (function () {
  var T = '︎';
  var SUN = '☀' + T, PART = '⛅' + T, CLOUD = '☁' + T, FOG = '≡',
      RAIN = '☂' + T, SNOW = '❄' + T, STORM = '⚡' + T;
  var table = {
    0: ['Clear sky', SUN], 1: ['Mainly clear', SUN], 2: ['Partly cloudy', PART], 3: ['Overcast', CLOUD],
    45: ['Fog', FOG], 48: ['Freezing fog', FOG],
    51: ['Light drizzle', RAIN], 53: ['Drizzle', RAIN], 55: ['Heavy drizzle', RAIN],
    56: ['Freezing drizzle', RAIN], 57: ['Heavy freezing drizzle', RAIN],
    61: ['Light rain', RAIN], 63: ['Rain', RAIN], 65: ['Heavy rain', RAIN],
    66: ['Freezing rain', RAIN], 67: ['Heavy freezing rain', RAIN],
    71: ['Light snow', SNOW], 73: ['Snow', SNOW], 75: ['Heavy snow', SNOW], 77: ['Snow grains', SNOW],
    80: ['Light showers', RAIN], 81: ['Showers', RAIN], 82: ['Violent showers', RAIN],
    85: ['Snow showers', SNOW], 86: ['Heavy snow showers', SNOW],
    95: ['Thunderstorm', STORM], 96: ['Thunderstorm with hail', STORM], 99: ['Thunderstorm with heavy hail', STORM]
  };
  return function (code) {
    var r = table[code];
    return r ? { text: r[0], glyph: r[1] } : { text: 'Unknown', glyph: '?' };
  };
})();
