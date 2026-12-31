/** Light or dark page. The choice is kept in the browser. */

const KEY = "theme";

export function savedTheme(storage = globalThis.localStorage) {
  try {
    return storage.getItem(KEY) === "dark" ? "dark" : "light";
  } catch {
    return "light";             // storage refused by the browser
  }
}

export function applyTheme(theme, storage = globalThis.localStorage) {
  document.documentElement.dataset.theme = theme;
  try {
    storage.setItem(KEY, theme);
  } catch { /* the choice is only lost when the page closes */ }
}
