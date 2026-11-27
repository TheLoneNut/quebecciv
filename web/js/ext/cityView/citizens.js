// City View "Citizens" rows: the metro's people as rows of small figures (citizens.json, ACS 1-year).
//
//   citizensHtml(m, data) → HTML      the rows (placeholders for the figure canvases)
//   mountCitizens(host, m, data)       paints the figures and wires the hover / focus read-out
//
// Each row: N figures (workforce 20, ages 10, commute 10 from the file; education and origins 10, rounded here with
// the same largest-remainder method), a caption ("each figure ≈ 72K workers"), a read-out line that a hovered or
// focused figure fills ("1 in 7 workers in San Jose is an engineer, coder or scientist (US: 1 in 14)"), and a thin
// U.S. bar for comparison. A row Census left out is said so, never drawn as zeros.
import { esc, fixed, int, pct } from "../../format.js";
import { compact } from "./fmt.js";
import { CATEGORY_COLOR, figureCanvas, loadPainter } from "./figures.js";

// TODO(quebecciv): no Quebec data yet (citizens.json); the wording below is neutral until a Quebec source feeds it.
const ROWS = [
  { id: "workforce", title: "Main-d’œuvre", sub: "selon la profession", noun: ["personne en emploi", "personnes en emploi"], n: null },
  { id: "age", title: "Générations", sub: "selon l’âge", noun: ["résident", "résidents"], n: null },
  { id: "commute", title: "Trajet", sub: "comment on se rend au travail", noun: ["personne en emploi", "personnes en emploi"], n: null },
  { id: "education", title: "Scolarité", sub: "adultes de 25 ans et plus", noun: ["adulte", "adultes de 25 ans et +"], n: 10 },
  { id: "nativity", title: "Origines", sub: "lieu de naissance des résidents", noun: ["résident", "résidents"], n: 10 },
];

// [singular verb phrase, plural verb phrase] per category, for "1 personne sur 7 à X est …" / "7 personnes sur 10 … sont …".
const PHRASE = {
  workforce: {
    executive: ["est cadre ou gestionnaire", "sont cadres ou gestionnaires"],
    engineer: ["travaille en génie, en informatique ou en sciences", "travaillent en génie, en informatique ou en sciences"],
    scholar: ["travaille en enseignement, en droit, dans les arts ou les médias", "travaillent en enseignement, en droit, dans les arts ou les médias"],
    healer: ["travaille en santé", "travaillent en santé"],
    service: ["travaille en restauration, en entretien, en soins ou en protection", "travaillent en restauration, en entretien, en soins ou en protection"],
    clerk: ["travaille dans la vente ou au bureau", "travaillent dans la vente ou au bureau"],
    farmer: ["travaille en agriculture, en pêche ou en foresterie", "travaillent en agriculture, en pêche ou en foresterie"],
    builder: ["construit, installe ou répare", "construisent, installent ou réparent"],
    maker: ["travaille en usine, en transport ou en entrepôt", "travaillent en usine, en transport ou en entrepôt"],
  },
  age: {
    child: ["est un enfant (moins de 18 ans)", "sont des enfants (moins de 18 ans)"],
    young: ["est un jeune adulte (18–34 ans)", "sont de jeunes adultes (18–34 ans)"],
    midlife: ["a entre 35 et 64 ans", "ont entre 35 et 64 ans"],
    elder: ["a 65 ans ou plus", "ont 65 ans ou plus"],
  },
  commute: {
    drove_alone: ["se rend au travail seul en voiture", "se rendent au travail seuls en voiture"],
    carpool: ["fait du covoiturage pour aller travailler", "font du covoiturage pour aller travailler"],
    transit: ["prend le transport en commun pour aller travailler", "prennent le transport en commun pour aller travailler"],
    walk: ["va travailler à pied", "vont travailler à pied"],
    other: ["va travailler à vélo, en taxi, à moto ou autrement", "vont travailler à vélo, en taxi, à moto ou autrement"],
    home: ["travaille à domicile", "travaillent à domicile"],
  },
  education: {
    less_than_hs: ["n’a pas de diplôme d’études secondaires", "n’ont pas de diplôme d’études secondaires"],
    high_school: ["a un diplôme d’études secondaires, sans études postsecondaires", "ont un diplôme d’études secondaires, sans études postsecondaires"],
    some_college: ["a fait des études collégiales ou professionnelles", "ont fait des études collégiales ou professionnelles"],
    bachelors: ["a un baccalauréat (sans diplôme supérieur)", "ont un baccalauréat (sans diplôme supérieur)"],
    graduate: ["a une maîtrise, un diplôme professionnel ou un doctorat", "ont une maîtrise, un diplôme professionnel ou un doctorat"],
  },
  nativity: {
    born_in_state: ["est né dans la région où il habite", "sont nés dans la région où ils habitent"],
    other_state: ["est né ailleurs au Canada", "sont nés ailleurs au Canada"],
    native_abroad: ["est un citoyen canadien né à l’étranger", "sont des citoyens canadiens nés à l’étranger"],
    foreign_born: ["est né dans un autre pays", "sont nés dans un autre pays"],
  },
};

// Short legend labels (the file's labels are long).
const SHORT = {
  workforce: { executive: "Cadres", engineer: "Génie et sciences", scholar: "Enseignement et arts", healer: "Santé", service: "Services",
    clerk: "Vente et bureau", farmer: "Primaire", builder: "Métiers", maker: "Fabrication et transport" },
  age: { child: "Moins de 18 ans", young: "18–34", midlife: "35–64", elder: "65+" },
  commute: { drove_alone: "Auto, seul", carpool: "Covoiturage", transit: "Transport en commun", walk: "À pied", other: "Vélo et autres", home: "À domicile" },
  education: { less_than_hs: "Sans diplôme", high_school: "Secondaire", some_college: "Collégial", bachelors: "Baccalauréat", graduate: "Cycles supérieurs" },
  nativity: { born_in_state: "Cette région", other_state: "Ailleurs au Canada", native_abroad: "Citoyens nés à l’étranger", foreign_born: "Autre pays" },
};

/** Largest-remainder rounding of counts into n figures (the pipeline's method, for rows without figures). */
export function largestRemainder(counts, keys, n) {
  const tot = keys.reduce((a, k) => a + (counts[k] || 0), 0);
  if (!(tot > 0)) return null;
  const raw = keys.map((k) => ((counts[k] || 0) / tot) * n);
  const out = raw.map(Math.floor);
  let left = n - out.reduce((a, v) => a + v, 0);
  const order = raw.map((v, j) => [v - Math.floor(v), j]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
  for (let k = 0; k < left; k++) out[order[k][1]]++;
  return Object.fromEntries(keys.map((k, j) => [k, out[j]]));
}

/** "1 sur 7", "3 sur 10", "moins de 1 sur 1 000": text (short form) and lead(noun) (subject of the sentence). */
export function oneIn(share) {
  if (share == null || !Number.isFinite(share)) return null;
  if (share <= 0) return { text: "aucun", plural: false, none: true, lead: (noun) => `Aucun ${noun[0]}` };
  if (share < 0.001) {
    return { text: `moins de 1${"\u00a0"}sur${"\u00a0"}1${"\u00a0"}000`, plural: false, lead: (noun) => `Moins de 1 ${noun[0]} sur 1${"\u00a0"}000` };
  }
  if (share >= 0.3) {
    const k = Math.round(share * 10);
    return k >= 10
      ? { text: "presque tous", plural: true, lead: (noun) => `Presque tous les ${noun[1]}` }
      : { text: `${k}${"\u00a0"}sur${"\u00a0"}10`, plural: k !== 1, lead: (noun) => `${k} ${k === 1 ? noun[0] : noun[1]} sur 10` };
  }
  const n = Math.round(1 / share);
  return { text: `1${"\u00a0"}sur${"\u00a0"}${int(n)}`, plural: false, lead: (noun) => `1 ${noun[0]} sur ${int(n)}` };
}

function sentence(rowId, key, share, natShare, cityName, noun) {
  const a = oneIn(share);
  if (!a) return "";
  const ph = PHRASE[rowId]?.[key] || ["fait partie de ce groupe", "font partie de ce groupe"];
  const us = oneIn(natShare);
  if (a.none) return `${a.lead(noun)} à ${cityName} ne fait partie de ce groupe`;
  return `${a.lead(noun)} à ${cityName} ${a.plural ? ph[1] : ph[0]}${us ? ` (Québec${"\u00a0"}: ${us.text})` : ""}`;
}

function rowModel(rowDef, row, nat, groups, figuresN) {
  const keys = (groups[rowDef.id] || []).map((g) => g.key);
  const n = figuresN[rowDef.id] ?? rowDef.n ?? 10;
  const figs = row.figures || largestRemainder(row.counts || {}, keys, n);
  const natFigs = nat?.figures || (nat ? largestRemainder(nat.counts || {}, keys, n) : null);
  return { keys, n, figs, natFigs };
}

// Specialists by row/key from the file (ratios from unrounded shares).
function specMap(city) {
  const m = new Map();
  for (const s of city?.specialists || []) m.set(`${s.row}|${s.key}`, s);
  return m;
}

/** The Citizens rows. data = citizens.json (or null / undefined while loading). */
export function citizensHtml(m, data) {
  const c = m.city;
  if (data === undefined) return `<p class="muted cv-note">Chargement du profil des citoyens…</p>`;
  if (!data || !data.cities) return `<p class="muted cv-note">Le profil des citoyens n’est pas disponible.</p>`;
  const row0 = data.cities[c.id];
  if (!row0) {
    return `<p class="muted cv-note">Aucun tableau sur les citoyens n’a été publié pour ${esc(c.name)} (${esc(data.vintage || "recensement")}) : il n’y a donc pas de données sur les citoyens ici.</p>`;
  }
  const nat = data.national || {};
  const groups = data.groups || {};
  const specs = specMap(row0);
  const label = Object.fromEntries(Object.entries(groups).map(([r, gs]) => [r, Object.fromEntries(gs.map((g) => [g.key, g.label]))]));

  // Headline: median age, degrees, foreign-born, and the "great person" call-out (the strongest specialist).
  const med = row0.age?.median, usMed = nat.age?.median;
  const ba = row0.education?.bachelors_plus, usBa = nat.education?.bachelors_plus;
  const fb = row0.nativity?.foreign_born ?? row0.nativity?.shares?.foreign_born;
  const usFb = nat.nativity?.foreign_born ?? nat.nativity?.shares?.foreign_born;
  const chip = (v, us, fmt, lbl, tip) => (v == null ? "" : `<div class="cv-cz-chip" title="${esc(tip)}"><b>${fmt(v)}</b><span>${esc(lbl)}</span>${us != null ? `<small>Québec ${fmt(us)}</small>` : ""}</div>`);
  const top = (row0.specialists || []).find((s) => s.ratio >= (data.rule?.specialist_high ?? 1.5));
  const topRow = ROWS.find((r) => r.id === top?.row);
  const great = top && topRow ? `<div class="cv-great" style="--fc:${esc(CATEGORY_COLOR[top.row]?.[top.key] || "#c9a45c")}">
      <span class="cv-great-fig" data-great="${esc(top.row)}|${esc(top.key)}" aria-hidden="true"></span>
      <div><small>Citoyens remarquables</small><b>${esc(label[top.row]?.[top.key] || top.key)}</b>
      <span>${pct(top.share, 1)} des ${esc(topRow.noun[1])} ici, ${pct(top.national, 1)} à l’échelle du Québec\u00a0: ${fixed(top.ratio, 1)}× la part du Québec.</span></div></div>` : "";

  const rows = ROWS.map((rd) => {
    const row = row0[rd.id];
    const head = `<div class="cv-cz-h"><b>${esc(rd.title)}</b><span>${esc(rd.sub)}</span></div>`;
    if (!row) {
      return `<div class="cv-cz-row missing" data-row="${rd.id}">${head}
        <p class="muted cv-note">Ce tableau n’a pas été publié pour ${esc(c.name)} (${esc(data.vintage || "recensement")}) : cette rangée est omise.</p></div>`;
    }
    const { keys, n, figs, natFigs } = rowModel(rd, row, nat[rd.id], groups, data.figures || {});
    if (!figs) return `<div class="cv-cz-row missing" data-row="${rd.id}">${head}<p class="muted cv-note">Aucun effectif pour cette rangée.</p></div>`;
    const per = row.total / n;
    const cells = [];
    for (const k of keys) {
      for (let j = 0; j < (figs[k] || 0); j++) {
        const sp = specs.get(`${rd.id}|${k}`);
        const mark = sp ? (sp.ratio >= 1 ? "up" : "down") : "";
        // One tab stop per category (its first figure), not one per figure.
        cells.push(`<span class="cv-fig${mark ? ` ${mark}` : ""}" tabindex="${j ? -1 : 0}" role="img" data-k="${esc(k)}" aria-label="${esc(label[rd.id]?.[k] || k)}"></span>`);
      }
    }
    // Legend: every category, with its share, the U.S. share and a chevron for specialists. Categories that
    // round to no figure are still listed (greyed), so nothing silently disappears.
    const legend = keys.map((k) => {
      const sh = row.shares?.[k], us = nat[rd.id]?.shares?.[k];
      const sp = specs.get(`${rd.id}|${k}`);
      const chev = sp ? `<em class="${sp.ratio >= 1 ? "up" : "down"}" title="${fixed(sp.ratio, 1)}× la part du Québec">${sp.ratio >= 1 ? "▲" : "▼"}</em>` : "";
      return `<span class="cv-cz-k${figs[k] ? "" : " zero"}" data-k="${esc(k)}" title="${esc(label[rd.id]?.[k] || k)}\u00a0: ${sh != null ? pct(sh, 1) : "–"}${us != null ? ` (Québec ${pct(us, 1)})` : ""}${figs[k] ? "" : ". Arrondi à aucune figure."}"><i style="background:${esc(CATEGORY_COLOR[rd.id]?.[k] || "#888")}"></i>${esc(SHORT[rd.id]?.[k] || k)} <small>${sh != null ? pct(sh, 0) : "–"}</small>${chev}</span>`;
    }).join("");
    // U.S. comparison bar (shares), aligned with the figures' order.
    const usBar = nat[rd.id]?.shares ? `<div class="cv-cz-us" title="Répartition au Québec, même ordre"><span>QC</span><div>${keys.map((k) => {
      const s = nat[rd.id].shares[k] || 0;
      return s > 0 ? `<i style="flex:${s};background:${esc(CATEGORY_COLOR[rd.id]?.[k] || "#888")}" title="${esc(SHORT[rd.id]?.[k] || k)}\u00a0: ${pct(s, 1)} au Québec"></i>` : "";
    }).join("")}</div></div>` : "";
    const cap = `Chaque figure ≈ ${compact(per)} ${rd.noun[1]} · ${compact(row.total)} au total${rd.n && !row.figures ? " · arrondi ici" : ""}`;
    const extra = rd.id === "age" && med != null ? ` · âge médian ${fixed(med, 1)}${usMed != null ? ` (Québec ${fixed(usMed, 1)})` : ""}` : "";
    return `<div class="cv-cz-row" data-row="${rd.id}" style="--n:${n}">${head}
      <div class="cv-figs" role="group" aria-label="${esc(rd.title)}\u00a0: ${keys.filter((k) => figs[k]).map((k) => `${figs[k]} sur ${n} ${SHORT[rd.id]?.[k] || k}`).join(", ")}">${cells.join("")}</div>
      ${usBar}
      <div class="cv-cz-out" aria-live="polite" data-default="${esc(cap + extra)}">${esc(cap + extra)}</div>
      <div class="cv-cz-legend">${legend}</div>
    </div>`;
  }).join("");

  const unreliable = row0.reliable === false
    ? `<p class="cv-warn">Agglomération (AR)\u00a0: les marges d’erreur sont élevées ici, ces chiffres sont donc approximatifs.</p>` : "";
  return `
    <div class="cv-cz-top">
      ${chip(med, usMed, (v) => fixed(v, 1), "âge médian", "Âge médian")}
      ${chip(ba, usBa, (v) => pct(v, 0), "avec un baccalauréat", "Adultes de 25 ans et plus titulaires d’un baccalauréat ou plus")}
      ${chip(fb, usFb, (v) => pct(v, 0), "nés à l’étranger", "Résidents nés dans un autre pays")}
    </div>
    ${great}
    ${unreliable}
    <div class="cv-cz${row0.reliable === false ? " unreliable" : ""}">${rows}</div>
    <p class="cv-note">${esc(data.vintage || "Recensement")}. Les figures sont arrondies (méthode du plus fort reste) pour que chaque rangée totalise 100\u00a0%; survoler ou toucher une figure affiche sa part. ▲▼ = au moins 1,5× ou au plus 0,67× la part du Québec. Le trajet ne compte que les personnes en emploi, non tous les résidents.</p>`;
}

/** Paint the figure canvases and wire the read-outs. */
export function mountCitizens(host, m, data) {
  if (!host || !data?.cities?.[m.city.id]) return;
  const row0 = data.cities[m.city.id];
  const nat = data.national || {};
  const dpr = Math.min(3, Math.max(1, Math.round((devicePixelRatio || 1) * 2) / 2));
  const paintAll = () => {
    host.querySelectorAll(".cv-cz-row[data-row]").forEach((rowEl) => {
      const rid = rowEl.dataset.row;
      rowEl.querySelectorAll(".cv-fig").forEach((el) => {
        const src = figureCanvas(rid, el.dataset.k, 36, dpr);
        const cv = document.createElement("canvas");
        cv.width = src.width;
        cv.height = src.height;
        cv.getContext("2d").drawImage(src, 0, 0);
        el.replaceChildren(cv);
      });
    });
    const g = host.querySelector("[data-great]");
    if (g) {
      const [rid, k] = g.dataset.great.split("|");
      const src = figureCanvas(rid, k, 36, dpr);
      const cv = document.createElement("canvas");
      cv.width = src.width;
      cv.height = src.height;
      cv.getContext("2d").drawImage(src, 0, 0);
      g.replaceChildren(cv);
    }
  };
  paintAll();
  // Once the citizen painter (render/art/people.js) loads, repaint the figures.
  loadPainter().then(() => { if (host.isConnected) paintAll(); });

  host.querySelectorAll(".cv-cz-row[data-row]").forEach((rowEl) => {
    const rid = rowEl.dataset.row;
    const rd = ROWS.find((r) => r.id === rid);
    const row = row0[rid];
    const out = rowEl.querySelector(".cv-cz-out");
    if (!row || !out) return;
    const show = (k) => {
      rowEl.querySelectorAll("[data-k]").forEach((el) => el.classList.toggle("lit", el.dataset.k === k));
      rowEl.classList.toggle("focus", !!k);
      if (!k) {
        out.textContent = out.dataset.default;
        out.classList.remove("on");
        return;
      }
      const sh = row.shares?.[k], us = nat[rid]?.shares?.[k];
      out.innerHTML = `${esc(sentence(rid, k, sh, us, m.city.name, rd.noun))}<small>${sh != null ? pct(sh, 1) : "–"} ici${us != null ? ` · ${pct(us, 1)} au Québec` : ""}${row.counts?.[k] != null ? ` · ≈${compact(row.counts[k])} personnes` : ""}</small>`;
      out.classList.add("on");
    };
    let pinned = null;
    rowEl.addEventListener("pointerover", (e) => {
      const el = e.target.closest("[data-k]");
      if (el && rowEl.contains(el)) show(el.dataset.k);
    });
    rowEl.addEventListener("pointerleave", () => show(pinned));
    rowEl.addEventListener("focusin", (e) => {
      const el = e.target.closest("[data-k]");
      if (el) show(el.dataset.k);
    });
    rowEl.addEventListener("focusout", () => show(pinned));
    // A tap pins the category (phones have no hover); another tap on it lets go.
    rowEl.addEventListener("click", (e) => {
      const el = e.target.closest("[data-k]");
      if (!el) return;
      pinned = pinned === el.dataset.k ? null : el.dataset.k;
      show(pinned);
    });
  });
}
