'use strict';

(() => {
  const root = document.documentElement;
  const sidebar = document.getElementById('stu-sidebar');
  const toggle = document.getElementById('stu-nav-toggle');
  const theme = document.getElementById('stu-theme');
  const presentation = document.getElementById('stu-present');
  const mobile = matchMedia('(max-width: 900px)');
  const dark = matchMedia('(prefers-color-scheme: dark)');
  const links = [...sidebar.querySelectorAll('[data-destination]')];
  const sectionLinks = [...document.querySelectorAll('.stu-section-links a')];
  const pageLink = links.find(link => link.hasAttribute('aria-current'));
  const locationText = document.getElementById('stu-location');
  const pageLabel = locationText.textContent;
  const modes = ['system', 'light', 'dark'];

  function read(key) {
    try { return localStorage.getItem(key); } catch { return null; }
  }

  function write(key, value) {
    try { localStorage.setItem(key, value); } catch { /* Keep this tab usable. */ }
  }

  let collapsed = read('studio-navigation') === 'closed';
  let mobileOpen = false;
  let presenting = false;

  function updateNavigation() {
    const visible = !presenting && (mobile.matches ? mobileOpen : !collapsed);
    if (!visible && sidebar.contains(document.activeElement)) toggle.focus();
    sidebar.hidden = !visible;
    toggle.disabled = presenting;
    toggle.setAttribute('aria-expanded', String(visible));
    presentation.setAttribute('aria-pressed', String(presenting));
    root.toggleAttribute('data-presentation', presenting);
  }

  function updateTheme() {
    root.dataset.theme = theme.value === 'system' ? (dark.matches ? 'dark' : 'light') : theme.value;
  }

  function updateLocation() {
    const fragment = location.hash;
    let navigationHash = fragment;
    if (location.pathname === '/overview') {
      const section = document.getElementById(fragment.slice(1))?.closest('.ov-section');
      navigationHash = section ? `#${section.id}` : '';
    }
    const current = links.find(link => link.pathname === location.pathname && link.hash && link.hash === navigationHash) || pageLink;
    for (const link of links) {
      if (link === current) link.setAttribute('aria-current', link.hash ? 'location' : 'page');
      else link.removeAttribute('aria-current');
    }
    locationText.textContent = current === pageLink ? pageLabel : current?.querySelector('.stu-nav-label').textContent || pageLabel;
    const defaultSection = sectionLinks.find(link => link.pathname === location.pathname);
    for (const link of sectionLinks) {
      const active = fragment ? (link.pathname === location.pathname && link.hash === fragment) : link === defaultSection;
      if (active) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    }
  }

  toggle.hidden = theme.hidden = presentation.hidden = false;
  const savedTheme = read('studio-theme');
  theme.value = modes.includes(savedTheme) ? savedTheme : 'system';
  updateTheme();
  updateNavigation();
  updateLocation();

  toggle.addEventListener('click', () => {
    if (mobile.matches) mobileOpen = !mobileOpen;
    else {
      collapsed = !collapsed;
      write('studio-navigation', collapsed ? 'closed' : 'open');
    }
    updateNavigation();
    if (mobile.matches && mobileOpen) links[0]?.focus();
  });
  theme.addEventListener('change', () => {
    write('studio-theme', theme.value);
    updateTheme();
  });
  mobile.addEventListener('change', updateNavigation);
  dark.addEventListener('change', updateTheme);
  window.addEventListener('hashchange', updateLocation);
  presentation.addEventListener('click', () => {
    presenting = !presenting;
    updateNavigation();
  });
  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    if (presenting) {
      presenting = false;
      updateNavigation();
      presentation.focus();
    } else if (mobile.matches && mobileOpen) {
      mobileOpen = false;
      updateNavigation();
      toggle.focus();
    }
  });
  sidebar.addEventListener('click', event => {
    const link = event.target.closest('a');
    if (mobile.matches && link?.pathname === location.pathname && link.hash) {
      mobileOpen = false;
      updateNavigation();
    }
  });
})();
