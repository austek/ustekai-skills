(function () {
  var KEY = 'ustekai-theme';
  var MODES = ['system', 'light', 'dark'];
  var LABELS = { system: 'System', light: 'Light', dark: 'Dark' };
  var root = document.documentElement;
  var mode = 'system';
  try { mode = localStorage.getItem(KEY) || mode; } catch (e) {}
  if (MODES.indexOf(mode) < 0) mode = 'system';

  function apply() {
    if (mode === 'system') root.removeAttribute('data-theme');
    else root.setAttribute('data-theme', mode);
  }
  apply();

  var ICONS = {
    system: '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8M12 17v4"/>',
    light: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M19.1 4.9l-1.4 1.4M6.3 17.7l-1.4 1.4"/>',
    dark: '<path d="M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10z"/>'
  };

  function choose(next) {
    mode = next;
    try { localStorage.setItem(KEY, mode); } catch (e) {}
    apply();
  }

  function option(value, group) {
    var button = document.createElement('button');
    button.type = 'button';
    button.dataset.mode = value;
    button.title = LABELS[value] + ' theme';
    button.setAttribute('aria-label', button.title);
    button.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true">' + ICONS[value] + '</svg>';
    button.addEventListener('click', function () {
      choose(value);
      press(group);
    });
    return button;
  }

  function press(group) {
    group.querySelectorAll('button').forEach(function (b) {
      b.setAttribute('aria-pressed', String(b.dataset.mode === mode));
    });
  }

  document.addEventListener('DOMContentLoaded', function () {
    var group = document.createElement('div');
    group.className = 'theme-toggle';
    group.setAttribute('role', 'group');
    group.setAttribute('aria-label', 'Theme');
    MODES.forEach(function (value) { group.appendChild(option(value, group)); });
    press(group);
    document.body.appendChild(group);
  });
})();
