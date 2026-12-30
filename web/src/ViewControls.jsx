// What is looked at and how. Nothing here is sent to the server.

export function ViewControls({hasJunction, onView, theme, setTheme}) {
  return <section>
    <h2>Affichage</h2>
    <div className="row">
      {hasJunction && <button onClick={() => onView("junction")}>Carrefour</button>}
      <button onClick={() => onView("city")}>Toute la ville</button>
    </div>
    <div className="row">
      <button aria-pressed={theme === "light"} onClick={() => setTheme("light")}>Clair</button>
      <button aria-pressed={theme === "dark"} onClick={() => setTheme("dark")}>Sombre</button>
    </div>
  </section>;
}
