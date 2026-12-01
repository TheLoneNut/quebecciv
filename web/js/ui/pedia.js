// The Almanac (Almanach): what every number means and exactly where it comes from.
import { resolveTables } from "../terrain.js";
import { esc, fixed } from "../format.js";
import { parseHex, luminance } from "../color.js";
import { icon, glyph } from "./icon.js";

const COVER_ICON = { forest_deciduous: "l-forest", forest_evergreen: "l-forest", forest_mixed: "l-forest", cropland: "l-farmland", pasture: "l-farmland", urban: "l-developed" };
// Glyph colour that reads on a resource medallion (dark on light faces such as nuclear yellow or silver).
const inkOn = (hex) => {
  try { return /^#[0-9a-f]{6}$/i.test(hex || "") && luminance(parseHex(hex)) > 0.4 ? "#1c1710" : "#f8f0d8"; } catch { return "#f8f0d8"; }
};
const CATEGORY = { energy: "Énergie", mineral: "Minéraux", agri: "Agriculture" };
// Page keys stay English (main.js opens "Yields", the buttons carry them in data-page); these are the displayed names.
const PAGE_LABEL = {
  "About this map": "À propos de la carte",
  Yields: "Rendements",
  States: "Régions",
  Terrain: "Terrain",
  Lenses: "Lentilles",
  Resources: "Ressources",
  Sources: "Sources",
};
const SCALE_LABEL = { log: "logarithmique", linear: "linéaire" };
const num = (v) => (Number.isFinite(v) ? v.toLocaleString("fr-CA") : "–");

export function initPedia(data) {
  const modal = document.getElementById("pedia");
  const card = modal.querySelector(".modal-card");
  const nav = document.getElementById("pedia-nav");
  const body = document.getElementById("pedia-body");
  const srcName = (id) => data.sources?.find((s) => s.id === id)?.title || id || "";
  let restoreFocus = null;

  const h2 = (ic, fb, text) => `<h2>${icon(ic, fb, { size: 24 })}<span>${esc(text)}</span></h2>`;

  const pages = {
    "About this map": () => `
      ${h2("pedia", "📖", PAGE_LABEL["About this map"])}
      <p>Voici le vrai Québec, dessiné comme une carte de jeu de stratégie. Rien n'est inventé : chaque tuile, chaque ville et
      chaque chiffre provient de données publiques, listées sous <i>Sources</i>.</p>
      <h4>Comment la carte est construite</h4>
      <p>Le territoire du Québec est projeté (conique équivalente d'Albers) et découpé en ${data.world.grid.cols}×${data.world.grid.rows}
      hexagones de ${data.world.grid.radius} km de rayon (${data.world.grid.radius * 2} km d'un sommet à l'autre). Chaque hexagone appartient à la
      région administrative et à la MRC situées sous son centre : la carte compte 17 régions administratives et 98 MRC.
      Le relief vient des échantillons d'altitude (ETOPO1, NOAA) à l'intérieur de chaque hexagone.</p>
      <p>Les <b>villes</b> sont les 32 régions métropolitaines de recensement (RMR, 7) et agglomérations de recensement
      (AR, 25) de Statistique Canada, placées sur leur centre principal. Leurs chiffres couvrent toute la RMR ou l'AR, pas seulement
      la ville centrale. Pour Ottawa–Gatineau, Campbellton et Hawkesbury, seule la partie québécoise est comptée.</p>
      <p>Une donnée inconnue reste vide (« – ») : elle n'est jamais remplacée par 0. Les petits comptes du recensement sont
      arrondis au hasard à un multiple de 5, et certains sont supprimés.</p>
      <h4>Commandes</h4>
      <p>Glisser ou touches fléchées / WASD pour se déplacer · molette, +/– ou double-clic pour zoomer · cliquer sur une ville ou une région
      pour l'ouvrir · / ou ⌘K pour rechercher · L pour passer d'une lentille à l'autre · R pour afficher ou masquer les ressources ·
      ? pour tous les raccourcis · Échap pour fermer.</p>
      <p>La barre d'adresse contient toujours un lien vers ce que vous regardez (lentille, sélection et vue) : utilisez <i>Partager</i> pour
      le copier ou pour télécharger une image.</p>`,
    // TODO(quebecciv): median income, median rent, home value and rent burden have no Quebec source yet (stated below).
    Yields: () => `
      ${h2("y-production", "⚙️", PAGE_LABEL.Yields)}
      <p>Les rendements du jeu Civilization associés à des mesures réelles. Les rendements fondés sur l'emploi comptent les <i>résidents</i>
      en emploi dans une industrie (là où les gens vivent, pas là où ils travaillent). <b>L'Or, c'est le PIB</b> : la production annuelle,
      comptée là où le travail se fait.</p>
      <table>${data.nation.yields.map((y) => `<tr><td class="ic" style="color:${esc(y.color)}">${glyph(y, 26)}</td><td><b style="color:${esc(y.color)}">${esc(y.label)}${y.key === "gold" ? " (PIB)" : ""}</b><br>${esc(y.description)}</td></tr>`).join("")}</table>
      <h4>D'où viennent les chiffres</h4>
      <p><b>Emplois</b> : Recensement de 2021 de Statistique Canada, personnes en emploi par secteur du SCIAN (tableau 98-10-0594-01
      pour les RMR, les AR et le Québec; tableau 98-10-0592-01 pour les MRC). La somme des MRC donne les chiffres d'une région.</p>
      <p><b>PIB (Or)</b> : Statistique Québec (ISQ), PIB régional par industrie, estimé pour 2024. Il n'existe que pour les 17 régions
      administratives et les RMR : le PIB des AR est inconnu (il reste vide, jamais 0).</p>
      <p><b>Population</b> : estimations de Statistique Canada au 1<sup>er</sup> juillet (tableaux 17-10-0148-01 pour les RMR et les AR,
      17-10-0150-01 pour les régions, 17-10-0152-01 pour les MRC, 17-10-0005-01 pour le Québec).</p>
      <h4>Conditions de vie et logement</h4>
      <p>Taux de chômage = personnes en chômage ÷ population active (Recensement de 2021). Le revenu médian, le loyer médian et la valeur
      des logements ne sont pas encore disponibles au Québec.</p>`,
    States: () => `
      ${h2("terrain", "🗺️", PAGE_LABEL.States)}
      <p>Cliquez sur un hexagone terrestre sans ville pour ouvrir sa région administrative. Les chiffres d'une région sont ses totaux, tirés des
      mêmes tableaux que ceux des villes (${esc(data.nation.vintage)}${data.nation.gdp_vintage ? `; PIB : ${esc(data.nation.gdp_vintage)}` : ""}),
      et non la somme de ses villes : les territoires ruraux comptent aussi.</p>
      <p>Les <b>rangs</b> (« n° 3 sur 17 ») comparent les 17 régions administratives; 1 est la plus grande.</p>
      <p>Les RMR et les AR à cheval sur plusieurs régions sont listées sous chaque région touchée, avec les chiffres de toute la ville.</p>
      <p>Sous les régions se trouvent les 98 MRC (et territoires équivalents). Les Îles-de-la-Madeleine, trop petites pour gagner un
      hexagone de 10 km au vote des points d’échantillonnage, occupent l’hexagone qui porte la plus grande partie de leurs îles : il
      représente tout l’archipel, et sa densité est donc plus basse que celle des îles elles-mêmes.</p>
      ${data.states ? "" : `<p class="muted">Cette version des données n'a pas de states.json : les panneaux de région n'affichent que les noms et les villes.</p>`}`,
    Terrain: () => {
      const t = data.w?.tables || resolveTables(data.world.tables);
      const hasCover = Array.isArray(data.world.cover) && data.world.cover.some((v) => v > 0);
      const row = (x) => `<tr><td class="nm">${x.color ? `<span class="swatch" style="background:${esc(x.color)}"></span>` : ""}${
        COVER_ICON[x.key] ? icon(COVER_ICON[x.key], "", { size: 15 }) + " " : ""}<b>${esc(x.name)}</b></td><td>${esc(x.rule || "")}</td></tr>`;
      return `
      ${h2("terrain", "🗺️", PAGE_LABEL.Terrain)}
      <p>Chaque hexagone fait la moyenne des échantillons d'altitude ETOPO1 (NOAA) qu'il contient. Le relief découle de l'altitude moyenne
      et de l'irrégularité (écart type) de ces échantillons; l'ombrage vient des écarts d'altitude avec les hexagones voisins,
      éclairés depuis le nord-ouest. Les lacs et les rivières viennent de Natural Earth.</p>
      <h4>${icon("l-forest", "🌲", { size: 16 })} Couverture du sol</h4>
      ${hasCover
        ? `<p>La couleur de base de chaque hexagone est son groupe de couverture du sol dominant : le plus grand groupe parmi les échantillons
           terrestres qu'il contient. De petits symboles montrent le mélange : les arbres suivent la part de forêt, et les champs, les
           roseaux, les arbustes et les touffes d'herbe marquent les terres agricoles, les milieux humides, les broussailles et les prairies.</p>
           <table>${t.cover.filter((x) => x.id > 0).map(row).join("")}</table>`
        : `<p class="muted">Cette version des données n'a pas encore de couche de couverture du sol : le territoire est coloré selon l'altitude.</p>`}
      <h4>Relief</h4>
      <table>${t.relief.map(row).join("")}</table>
      <h4>${icon("r-hydro", "💧", { size: 16 })} Eau</h4>
      <table>${t.water.filter((x) => x.id > 0).map(row).join("")}</table>
      <h4>Au-delà des frontières</h4>
      <p class="muted">Les terres voisines (Ontario, Nouveau-Brunswick, Terre-Neuve-et-Labrador, États-Unis) sont dessinées sous une brume
      légère : elles servent de contexte et ne sont pas cartographiées en détail (Natural Earth).</p>`;
    },
    Lenses: () => {
      const lenses = data.lenses?.lenses || [];
      if (!lenses.length) return `
      ${h2("layers", "▤", PAGE_LABEL.Lenses)}
      <p class="muted">Les lentilles ne sont pas encore disponibles au Québec : elles arriveront bientôt.</p>
      <p>Une lentille recolore la carte selon une seule mesure (population, revenu, langue…). Chaque hexagone est échantillonné en 7 points
      pour rattacher à chacun les données des MRC.</p>`;
      return `
      ${h2("layers", "▤", PAGE_LABEL.Lenses)}
      <p>Les lentilles recolorent la carte selon une seule mesure, calculée à partir des données des MRC${data.lenses.vintage ? ` (${esc(data.lenses.vintage)})` : ""}.
      Chaque hexagone est échantillonné en 7 points. Une MRC qui en couvre certains est présumée couvrir cette part de l'hexagone.
      Les petites MRC denses qu'aucun échantillon n'atteint sont ajoutées à l'hexagone qui contient leur centre. Les valeurs de plusieurs
      MRC dans un même hexagone sont pondérées selon la population.</p>
      <p>La légende montre combien d'hexagones tombent à chaque valeur. Survolez-la ou faites glisser pour n'afficher que cette plage sur la carte.</p>
      ${(data.lenses.groups || [{ id: null, name: "" }]).map((g) => {
        const ls = lenses.filter((l) => !g.id || l.group === g.id);
        if (!ls.length) return "";
        return `${g.name ? `<h3 class="grp">${icon(`g-${g.id}`, "", { size: 16 })} ${esc(g.name)}</h3>` : ""}${ls.map((l) => `
          <div class="lens-entry"><div class="le-ic">${glyph(l, 26)}</div><div>
          <h4>${esc(l.name)}</h4><p>${esc(l.description)}<br>
          <i class="le-ramp" style="background:linear-gradient(90deg, ${(l.ramp || []).map(esc).join(",")})"></i>
          <span class="muted">Échelle : ${esc(SCALE_LABEL[l.scale] || l.scale)}, ${num(l.domain[0])}–${num(l.domain[1])} ${esc(l.unit)}${
            l.higher_is === "good" ? " · plus élevé = mieux" : l.higher_is === "bad" ? " · plus élevé = pire" : ""}${l.source ? " · " + esc(srcName(l.source)) : ""}</span></p></div></div>`).join("")}`;
      }).join("")}`;
    },
    Resources: () => {
      const r = data.resources;
      if (!r?.types?.length) return `${h2("resources", "⛏️", PAGE_LABEL.Resources)}<p class="muted">Les ressources ne sont pas encore disponibles au Québec : elles arriveront bientôt.</p>`;
      const count = new Map();
      for (const it of r.items || []) count.set(it.type, (count.get(it.type) || 0) + 1);
      const cats = [...new Set(r.types.map((t) => t.category || "other"))];
      return `
      ${h2("resources", "⛏️", PAGE_LABEL.Resources)}
      <p>Les ressources marquent les principaux sites (centrales, mines, gisements) sur les tuiles où ils se trouvent.
      Seuls les sites significatifs sont affichés : le seuil de chaque type figure dans sa description. Une fois dézoomé, un hexagone montre sa
      ressource la mieux classée; zoomez pour en voir davantage. Appuyez sur <b>R</b> pour les afficher ou les masquer.</p>
      ${cats.map((c) => `<h4>${esc(CATEGORY[c] || c)}</h4><table class="res-table">
        <tr><th></th><th>Type</th><th>Ce qui compte</th><th>Sites</th></tr>
        ${r.types.filter((t) => (t.category || "other") === c).map((t) => `<tr>
          <td class="ic"><span class="res-ic" style="background:${esc(t.color || "#24384f")};color:${inkOn(t.color)}">${glyph(t, 20)}</span></td>
          <td class="nm"><b>${esc(t.name)}</b>${t.unit ? `<br><span class="muted">valeur en ${esc(t.unit)}</span>` : ""}</td>
          <td>${esc(t.description || "")}<br><span class="muted">Source : ${esc(srcName(t.source))}</span></td>
          <td class="num">${count.get(t.id) || 0}</td></tr>`).join("")}</table>`).join("")}`;
    },
    Sources: () => `
      ${h2("pedia", "📖", PAGE_LABEL.Sources)}
      ${data.sources?.length ? "" : `<p class="muted">La liste détaillée des sources (sources.json) n'est pas disponible dans cette version des données. Voici les sources principales.</p>
      <ul>
        <li><b>Statistique Canada</b> : Recensement de 2021 (emploi par secteur du SCIAN, tableaux 98-10-0594-01 et 98-10-0592-01);
        estimations de population au 1<sup>er</sup> juillet (tableaux 17-10-0148-01, 17-10-0150-01, 17-10-0152-01 et 17-10-0005-01);
        fichiers des limites cartographiques de 2021.</li>
        <li><b>Statistique Québec (ISQ)</b> : PIB régional par industrie, estimé pour 2024 (régions administratives et RMR seulement).</li>
        <li><b>NOAA ETOPO1</b> : relief (altitude).</li>
        <li><b>Natural Earth</b> : terres voisines, lacs et rivières.</li>
      </ul>
      <p class="muted">Contient des données de Statistique Canada, utilisées conformément à la Licence du gouvernement ouvert – Canada.</p>`}
      ${(data.sources || []).map((s) => `
        <h4>${esc(s.title)}</h4>
        <p>${esc(s.description)}<br>
        <span class="muted">${esc(s.publisher)} · ${esc(s.license)}${s.vintage ? " · " + esc(s.vintage) : ""} ·
        <a href="${esc(s.homepage)}" target="_blank" rel="noopener">page d'accueil</a></span></p>
        <table>${(s.files || []).map((f) => `<tr><td><code>${esc(f.url)}</code></td><td class="muted" style="white-space:nowrap">${esc((f.retrieved || "").slice(0, 10))}<br>${fixed((f.bytes || 0) / 1e6, 1)}\u00a0Mo</td></tr>`).join("")}</table>`).join("")}`,
  };

  const show = (name) => {
    if (!pages[name]) name = "About this map";
    body.innerHTML = pages[name]();
    body.scrollTop = 0;
    nav.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.page === name;
      b.classList.toggle("active", on);
      b.setAttribute("aria-current", on ? "page" : "false");
    });
  };
  nav.innerHTML = `<div class="hd">Almanach</div>` + Object.keys(pages).map((p) => `<button data-page="${esc(p)}">${esc(PAGE_LABEL[p] || p)}</button>`).join("");
  nav.onclick = (e) => {
    const b = e.target.closest("button[data-page]");
    if (b) show(b.dataset.page);
  };
  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    restoreFocus = null;
  };
  modal.onclick = (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  };
  // Keep Tab inside the dialog.
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href], [tabindex]:not([tabindex='-1'])")].filter((x) => x.offsetParent);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  return {
    open(page = "About this map") {
      if (modal.hidden) restoreFocus = document.activeElement;
      show(page);
      modal.hidden = false;
      (nav.querySelector("button.active") || card.querySelector("[data-close]"))?.focus();
    },
    close,
    get isOpen() {
      return !modal.hidden;
    },
  };
}
