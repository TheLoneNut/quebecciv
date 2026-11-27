// Keyboard & mouse cheat-sheet.
import { icon } from "../ui/icon.js";

const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
const MOD = isMac ? "⌘" : "Ctrl";

const ROWS = [
  ["Se déplacer", [
    [["Glisser", "←↑→↓", "WASD"], "Déplacer la carte"],
    [["Molette", "+", "–"], "Zoom avant et arrière"],
    [["Double-clic"], "Zoomer sur un endroit"],
    [["Deux doigts"], "Pincer pour zoomer, glisser pour déplacer (tactile)"],
    [["Minicarte"], "Cliquer ou glisser pour s'y rendre"],
  ]],
  ["Explorer", [
    [["Clic sur une ville"], "Ouvrir la fiche de la ville"],
    [["Clic sur le territoire"], "Ouvrir cette région"],
    [["/", `${MOD} K`], "Rechercher une ville ou une région"],
    [["L", "Maj L"], "Lentille suivante / précédente"],
    [["Légende"], "Survoler ou glisser l'échelle pour n'afficher que cette plage"],
    [["R"], "Afficher ou masquer les ressources"],
  ]],
  ["Panneaux", [
    [["?"], "Cette aide"],
    [["Échap"], "Fermer l'aide, la recherche, l'Almanach, puis le panneau"],
  ]],
];

export function initHelp() {
  const modal = document.getElementById("help");
  if (!modal) return { open() {}, close() {}, get isOpen() { return false; } };
  const card = modal.querySelector(".help-card");
  let restore = null;
  card.innerHTML = `
    <button class="icon-btn help-close" data-close aria-label="Fermer l'aide">${icon("close", "✕", { size: 13 })}</button>
    <h2 id="help-title">${icon("help", "?", { size: 22 })}<span>Commandes</span></h2>
    <div class="help-cols">${ROWS.map(([title, rows]) => `
      <section><h3>${title}</h3>${rows.map(([keys, what]) => `
        <div class="help-row"><span class="keys">${keys.map((k) => `<kbd>${k}</kbd>`).join("")}</span><span>${what}</span></div>`).join("")}
      </section>`).join("")}</div>
    <p class="help-foot">Chaque chiffre provient de données publiques : ouvrez l'<b>Almanach</b> pour les sources.
      Le lien dans la barre d'adresse rouvre toujours cette vue exacte.
      Code source : <a href="https://github.com/TheLoneNut/quebecciv" target="_blank" rel="noopener">github.com/TheLoneNut/quebecciv</a> (licence MIT; voir le fichier README pour l'exécuter).</p>`;

  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restore && document.contains(restore)) restore.focus();
    restore = null;
  };
  modal.addEventListener("click", (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  });
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    e.preventDefault(); // the only focusable control is the close button
    card.querySelector("[data-close]").focus();
  });

  return {
    open() {
      if (!modal.hidden) return;
      restore = document.activeElement;
      modal.hidden = false;
      card.querySelector("[data-close]").focus();
    },
    close,
    toggle() { modal.hidden ? this.open() : close(); },
    get isOpen() { return !modal.hidden; },
  };
}
