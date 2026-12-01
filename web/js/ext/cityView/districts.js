// City View "Districts": the metro's real industry specialisation (districts.json, Census 2021 sectors) as strategy-game
// districts, plus the Encampment tier from military.json when that file exists (it has no Quebec data yet).
//
//   cityDistricts(ddata, mil, id) → [district]   the metro's districts, strongest first, each with what the dock and
//                                                the map plaques need ({id, name, short, color, icon, lq, emp, …})
//   badgeOf(ddata, id) → {label, text, color, icon, district} | null | undefined   the city-type badge
//   districtsHtml(m, ddata, mil) → HTML          the section body
//   badgeHtml(m, ddata) → HTML                   the header badge
import { esc, fixed, int, pct } from "../../format.js";
import { compact, money } from "./fmt.js";
import { icon } from "../../ui/icon.js";
import { hasIcon } from "../../icons.js";

// Icons the district catalog names (d-*) are not drawn yet; until they are, a near icon from the set stands in,
// and canvas plaques without any icon get the letter in `mark`.
const FALLBACK = {
  campus: ["y-science", "🎓"], commercial_hub: ["i-finance", "💰"], industrial_zone: ["i-manufacturing", "🏭"],
  harbor: ["i-transportation", "⚓"], theater_square: ["i-arts", "🎭"], entertainment_complex: ["i-accommodation", "🎡"],
  aerodrome: ["i-transportation", "✈️"], government_plaza: ["i-public_admin", "🏛"], encampment: [null, "⛺"],
  aqueduct: ["i-utilities", "💧"],
};
const SHORT = {
  campus: "Campus", commercial_hub: "Commerce", industrial_zone: "Industrie", harbor: "Port", theater_square: "Théâtre",
  entertainment_complex: "Loisirs", aerodrome: "Aérodrome", government_plaza: "Gouvernement", encampment: "Campement",
  aqueduct: "Aqueduc",
};
const TIER = { garrison: "Garnison", fortress: "Forteresse" };

const catCache = new WeakMap();
function catalog(ddata) {
  let m = catCache.get(ddata);
  if (!m) catCache.set(ddata, (m = new Map((ddata?.catalog || []).map((c) => [c.id, c]))));
  return m;
}

export function iconFor(id, cat) {
  if (cat?.icon && hasIcon(cat.icon)) return cat.icon;
  const f = FALLBACK[id]?.[0];
  return f && hasIcon(f) ? f : null;
}

const instCache = new WeakMap();
function installationsById(mil) {
  let m = instCache.get(mil);
  if (!m) instCache.set(mil, (m = new Map((mil?.installations || []).map((i) => [i.id, i]))));
  return m;
}

/**
 * The metro's districts: districts.json entries (strongest first), with military.json's Encampment merged in (its
 * tier label; added at the end when only military.json has one).
 */
export function cityDistricts(ddata, mil, id) {
  const cat = catalog(ddata);
  const row = ddata?.cities?.[id] || null;
  const mc = mil?.cities?.[id] || null;
  const out = [];
  for (const d of row?.districts || []) {
    const c = cat.get(d.id) || {};
    const spec = d.via === "specialty" && d.sub;
    out.push({
      ...d, name: c.name || d.id, color: c.color || "#5a6a7a", icon: iconFor(d.id, c), emoji: FALLBACK[d.id]?.[1] || "◆",
      cat: c, subName: d.sub ? c.sub?.[d.sub] || ddata.industries?.[d.sub]?.title || d.sub : null,
      // The map plaque: a speciality-qualified district is labelled by that speciality (its own LQ is the reason).
      short: spec ? c.sub?.[d.sub] || SHORT[d.id] : SHORT[d.id] || c.name || d.id,
      mapLq: spec ? d.sub_lq : d.lq,
      military: d.id === "encampment" ? mc : null,
    });
  }
  if (mc && !out.some((d) => d.id === "encampment")) {
    const c = cat.get("encampment") || {};
    out.push({
      id: "encampment", name: c.name || "Campement", color: c.color || "#8a4a3a", icon: iconFor("encampment", c), emoji: "⛺",
      cat: c, lq: null, emp: null, short: TIER[mc.tier] || "Campement", mapLq: null, military: mc, militaryOnly: true,
    });
  }
  for (const d of out) {
    if (d.military) d.tierLabel = TIER[d.military.tier] || d.military.tier;
  }
  return out;
}

/** The city-type badge; undefined while districts.json is loading, null when there is none. */
export function badgeOf(ddata, id) {
  if (!ddata) return ddata; // undefined (loading) or null (missing)
  const row = ddata.cities?.[id];
  if (!row) return null;
  if (!row.badge) return { label: "Diversifiée", text: "Aucun district ne satisfait à la règle : aucun groupe d’industries ne se démarque.", color: "#6a7484", icon: null, district: null };
  const c = catalog(ddata).get(row.badge.district) || {};
  return { ...row.badge, color: c.color || "#6a7484", icon: iconFor(row.badge.district, c), emoji: FALLBACK[row.badge.district]?.[1] };
}

export function badgeHtml(m, ddata) {
  const b = badgeOf(ddata, m.city.id);
  if (!b) return "";
  return `<span class="cv-type${b.district ? "" : " plain"}" style="--tc:${esc(b.color)}" title="Type de ville\u00a0: ${esc(b.text || b.label)}${ddata.year ? ` (${esc(String(ddata.year))})` : ""}">
    <span class="cv-type-ic">${icon(b.icon, b.emoji || "◆", { size: 13 })}</span>${esc(b.label)}</span>`;
}

const ge = (lb) => (lb ? "≥" : "");
const signed = (x) => (x == null ? "–" : `${x >= 0 ? "+" : "−"}${fixed(Math.abs(x * 100), 1)}\u00a0%`);

function lqTag(lq, lb, tip) {
  if (lq == null) return "";
  const cls = lq >= 1.25 ? "hi" : lq <= 0.75 ? "lo" : "mid";
  return `<span class="cv-lq ${cls}" title="${esc(tip || `Spécialisation\u00a0: ${fixed(lq, 2)}× la part nationale des emplois`)}">×${ge(lb)}${fixed(lq, 1)}</span>`;
}

function districtCard(d, row, ddata, mil) {
  const nat = ddata?.national || {};
  const c = d.cat || {};
  const lb = !!d.lower_bound;
  const supTip = lb ? ` Une partie de ces données n’est pas publiée dans ${d.suppressed} MRC membre${d.suppressed === 1 ? "" : "s"} : il s’agit d’une borne inférieure.` : "";
  const facts = [];
  if (d.emp != null) {
    facts.push(`<div><span>Emplois</span><b>${ge(lb)}${compact(d.emp)}</b><small>${d.share != null ? `${pct(d.share, 1)} de la ville` : ""}</small></div>`);
  }
  if (d.avg_pay != null) {
    facts.push(`<div><span>Salaire moy.</span><b>${money(d.avg_pay)}</b><small>${row?.avg_pay != null ? `ville ${money(row.avg_pay)}` : ""}</small></div>`);
  }
  if (d.strength != null) {
    facts.push(`<div title="Emplois au-delà de la norme nationale : emplois − emplois ÷ indice de spécialisation (sert à classer les districts)"><span>Au-dessus de la norme</span><b>${ge(lb)}${compact(Math.max(0, d.strength))}</b><small>emplois</small></div>`);
  }
  let spec = "";
  if (d.sub && d.subName) {
    // the speciality's own withheld flag (districts.json sub_lower_bound; older files: the top-industries row)
    const slb = d.sub_lower_bound ?? !!(row?.top || []).find((t) => t.naics === d.sub)?.lower_bound;
    spec = `<p class="cv-dc-sub">${d.via === "specialty" ? "Admissible grâce à" : "Spécialité la plus forte"}\u00a0: <b>${esc(d.subName)}</b> ${lqTag(d.sub_lq, slb, slb ? `Spécialisation\u00a0: au moins ${fixed(d.sub_lq, 2)}× la part nationale (une partie des données n’est pas publiée : borne inférieure)` : undefined)}${
      d.sub_emp != null ? ` <small>${ge(slb)}${compact(d.sub_emp)} emplois</small>` : ""}${
      d.via === "specialty" && d.lq != null ? `<br><small>Les industries du district, prises ensemble, représentent ${fixed(d.lq, 2)}× la part nationale; cette spécialité suffit à elle seule pour satisfaire à la règle.</small>` : ""}</p>`;
  }
  let milHtml = "";
  if (d.military) {
    const mc = d.military;
    const inst = installationsById(mil);
    const names = (mc.installations || []).map((i) => inst.get(i)?.name).filter(Boolean);
    milHtml = `<div class="cv-dc-mil">
      <p><b>${esc(d.tierLabel)}</b>${mc.naval ? " (navale)" : ""}\u00a0: ${int(mc.armed_forces)} résidents dans les forces armées, ${pct(mc.share, mc.share < 0.01 ? 2 : 1)} des personnes de 16 ans et plus.</p>
      ${names.length ? `<p class="cv-dc-inst">${names.slice(0, 5).map((n) => `<span>${esc(n)}</span>`).join("")}${
        mc.installation_count > Math.min(5, names.length) ? `<small>+${mc.installation_count - Math.min(5, names.length)} autres</small>` : ""}</p>` : ""}
    </div>`;
  }
  const caveat = c.caveat ? `<p class="cv-dc-cav">${esc(c.caveat)}</p>` : "";
  const title = d.militaryOnly ? `${esc(d.name)} · ${esc(d.tierLabel)}` : d.military ? `${esc(d.name)} · ${esc(d.tierLabel)}` : esc(d.name);
  return `<div class="cv-dc" style="--dc:${esc(d.color)}" title="${esc(c.description || "")}${esc(supTip)}">
    <div class="cv-dc-h"><span class="cv-dc-hex">${icon(d.icon, d.emoji, { size: 18 })}</span>
      <div class="cv-dc-t"><b>${title}</b><small>${esc(c.description || "")}</small></div>
      ${d.lq != null ? lqTag(d.lq, lb, `Spécialisation\u00a0: la part des emplois de la ville dans ces industries est ${fixed(d.lq, 2)}× la part nationale.${supTip}`) : ""}</div>
    ${facts.length ? `<div class="cv-dc-f">${facts.join("")}</div>` : ""}
    ${spec}${milHtml}${caveat}
  </div>`;
}

function topTable(row, ddata) {
  const top = row?.top || [];
  if (!top.length) return "";
  const max = Math.max(...top.map((t) => t.lq || 0), 1);
  return `<h4 class="cv-h4">Industries les plus spécialisées <span class="muted">selon l’indice de spécialisation</span></h4>
  <div class="cv-top" role="table" aria-label="Industries les plus spécialisées">
    <div class="cv-top-r cv-top-hd" role="row"><span role="columnheader">Industrie</span><span role="columnheader">Emplois</span><span role="columnheader">×QC</span><span role="columnheader">Salaire</span><span role="columnheader">1 an</span></div>
    ${top.map((t) => {
      const title = ddata.industries?.[t.naics]?.title || `SCIAN ${t.naics}`;
      const lb = !!t.lower_bound;
      return `<div class="cv-top-r" role="row" title="${esc(title)} (SCIAN ${esc(t.naics)})${lb ? `. Borne inférieure : donnée non publiée dans ${t.suppressed} MRC membre${t.suppressed === 1 ? "" : "s"}.` : ""}">
        <span role="cell" class="cv-top-n">${esc(title)}<i style="width:${((Math.log(1 + (t.lq || 0)) / Math.log(1 + max)) * 100).toFixed(1)}%"></i></span>
        <span role="cell">${ge(lb)}${compact(t.emp)}</span>
        <span role="cell"><b>${t.lq != null ? `${ge(lb)}${fixed(t.lq, 1)}` : "–"}</b></span>
        <span role="cell">${money(t.avg_pay)}</span>
        <span role="cell" class="${t.oty_pct == null ? "" : t.oty_pct >= 0 ? "good" : "bad"}">${signed(t.oty_pct)}</span></div>`;
    }).join("")}
  </div>`;
}

/** The Districts section body. ddata: districts.json (undefined while loading, null when missing). */
export function districtsHtml(m, ddata, mil) {
  if (ddata === undefined) return `<p class="muted cv-note">Chargement des districts…</p>`;
  if (!ddata) return `<p class="muted cv-note">Les données sur les districts ne sont pas disponibles.</p>`;
  const id = m.city.id;
  const row = ddata.cities?.[id] || null;
  const list = cityDistricts(ddata, mil, id);
  const b = badgeOf(ddata, id);
  let lead;
  if (!row) {
    lead = `<p class="cv-lead">Aucune donnée sur l’emploi par secteur n’est disponible pour ${esc(m.city.name)} : la ville n’a donc pas de districts.</p>`;
  } else {
    const cnt = row.counties && row.counties[0] < row.counties[1] ? ` (${row.counties[0]} secteurs sur ${row.counties[1]} publiés)` : "";
    lead = `<p class="cv-lead">${b?.district ? `<b class="cv-type-l" style="--tc:${esc(b.color)}">${esc(b.label)}</b> · ${esc(b.text || "")}. ` : ""}${
      int(row.emp)} personnes en emploi comptées${esc(cnt)}.</p>`;
  }
  const cards = list.length
    ? `<div class="cv-dcs">${list.map((d) => districtCard(d, row, ddata, mil)).join("")}</div>`
    : row ? `<p class="muted cv-note">Aucun district ne satisfait à la règle ici : les emplois de la ville sont répartis comme ceux de l’ensemble du Québec.</p>` : "";
  const milRule = mil?.rule && list.some((d) => d.military) ? `<p><b>Palier Campement</b>\u00a0: ${esc(mil.rule)}</p>` : "";
  return `${lead}
    ${cards}
    ${topTable(row, ddata)}
    <div class="cv-schematic">
      <p><b>◆ Sur la carte</b>, chaque district est une plaque posée sur un hexagone de la ville, près du centre. Les positions sont schématiques : elles montrent la spécialisation de la ville, non l’emplacement des emplois.</p>
    </div>
    <details class="cv-more cv-rule"><summary>Comment les districts sont choisis</summary>
      <p>${esc(ddata.rule?.text || "")}</p>${milRule}
      <p>Les emplois sont ceux des personnes en emploi selon leur lieu de résidence (Recensement de 2021), non selon l’emplacement de l’employeur.</p>
    </details>
    <p class="cv-note">${ddata.vintage ? `${esc(ddata.vintage)}. ` : ""}×N = indice de spécialisation; ≥ = borne inférieure (donnée d’une MRC non publiée).${
      mil && list.some((d) => d.military) ? ` Palier Campement\u00a0: ${esc(typeof mil.vintage === "object" ? [mil.vintage.installations, mil.vintage.acs].filter(Boolean).join("; ") : mil.vintage || "")}.` : ""}</p>`;
}
