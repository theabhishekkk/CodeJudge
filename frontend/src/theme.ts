export type Theme = 'dark' | 'light';

/** `index.html` sets the initial theme from the saved choice or the system preference. */
export function currentTheme(): Theme {
  return document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
}

export function setTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem('codejudge.theme', theme);
}
