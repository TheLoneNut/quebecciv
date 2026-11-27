// Hover tooltips for the map-art layers (HTML strings; every data value is escaped). Each says where the number comes
// from and the caveat that matters for it (trade values are model estimates; bases have no published headcount; the
// trade arc is a drawing aid; curated landmarks are an editorial pick).
// below are deliberately neutral until the builders exist.
import { esc, compact, int, pct, fixed, money } from "../../format.js";
import { FORT_KINDS, fortKind, WONDER_KINDS } from "../../render/art/sites.js";
import { MODE_STYLE } from "../../render/art/improvements.js";

const NBSP = "\u00a0";
const muted = (s) => `<span class="muted">${s}</span>`;
const num = (n, d = 1) => (n == null || !Number.isFinite(n) ? "–" : compact(n));
const sign = (x) => (x > 0 ? "+" : x < 0 ? "−" : "±");

// Money in Canadian dollars (the data keeps the "usd" id): "310 G$".
function usd(n) {
  if (n == null || !Number.isFinite(n)) return "–";
  return money(n);
}

const HUB_NAME = { M: "Aéroport majeur", N: "Autre aéroport" };

export const tips = {
  port(p, m) {
    const lines = [`<b>${esc(p.name)}</b> ${muted(`${esc(p.type || "Port")}${p.state ? `, région ${esc(p.state)}` : ""}`)}`];
    if (p.designation) lines.push(esc(p.designation));
    if (p.tons != null) lines.push(`<b>${num(p.tons)}</b> tonnes`);
    lines.push(muted("Le tonnage n'est pas publié en données ouvertes."));
    return lines.join("<br>");
  },
  airport(a) {
    const lines = [`<b>${esc(a.id)} · ${esc(a.name)}</b> ${muted(a.state ? `région ${esc(a.state)}` : "")}`];
    lines.push(esc(HUB_NAME[a.hub] || "Aéroport"));
    if (a.runways != null) lines.push(`${num(a.runways)} piste${a.runways > 1 ? "s" : ""}${a.runway_m ? ` · la plus longue : ${num(a.runway_m)}${NBSP}m` : ""}`);
    if (a.customs) lines.push("Service douanier");
    if (a.enplanements != null) lines.push(`<b>${num(a.enplanements)}</b> embarquements`);
    lines.push(muted("Le nombre de passagers n'est pas publié en données ouvertes."));
    return lines.join("<br>");
  },
  fort(f, m) {
    const comp = m.data.military?.components?.find((c) => c.id === f.component);
    const name = comp?.name || FORT_KINDS[fortKind(f.component)]?.name || "Site de défense";
    const tier = { major: "Installation majeure", base: "Base", site: "Site" }[f.tier] || "";
    const status = { act: "", semi: " · semi-actif", care: " · garde et entretien" }[f.status] ?? "";
    const lines = [
      `<b>${esc(f.name)}</b> ${muted(esc(f.state || ""))}`,
      `${esc(name)}${f.joint ? " · base interarmées" : ""} · ${esc(tier)}${esc(status)}`,
    ];
    if (f.area_km2 != null) lines.push(`Périmètre : ${int(f.area_km2)}${NBSP}km²`);
    lines.push(muted("Taille selon la superficie du périmètre : aucun effectif par base n'est publié."));
    return lines.join("<br>");
  },
  range(r, m) {
    const comp = m.data.military?.components?.find((c) => c.id === r.component);
    return [
      `<b>${esc(r.name)}</b> ${muted(esc(r.state || ""))}`,
      `Terrain à accès restreint · ${esc(comp?.name || "")} · ${int(r.area_km2)}${NBSP}km²`,
      muted("L'un des 30 plus grands périmètres de défense, dessiné sur les hexagones qu'il couvre."),
    ].join("<br>");
  },
  wonder(x, m) {
    const k = WONDER_KINDS[x.kind]?.name || "Merveille";
    const rule = m.data.wonders?.rules?.find((r) => r.id === x.rule);
    const mt = x.metrics || {};
    const lines = [`<b>${esc(x.name)}</b> ${muted(esc(x.state ? `région ${x.state}` : ""))}`];
    if (x.curated) {
      lines.push(`${esc(k)} · choix éditorial (sélection manuelle, non classé selon les données)`);
      if (mt.classified) lines.push(`Immeuble patrimonial classé en ${esc(mt.classified)}${mt.municipality ? ` · ${esc(mt.municipality)}` : ""}`);
    } else {
      const by = x.rule === "heritage_site" ? "la superficie du site" : "la superficie légale";
      lines.push(`${esc(k)} · n° ${esc(x.rank)} selon ${by}`);
      if (mt.area_km2 != null) lines.push(`<b>${num(mt.area_km2)}</b>${NBSP}km²${mt.created ? ` · créé en ${esc(mt.created)}` : ""}${mt.declared ? ` · déclaré en ${esc(mt.declared)}` : ""}`);
      if (mt.municipality) lines.push(esc(mt.municipality));
    }
    if (rule?.text) lines.push(muted(esc(rule.text)));
    return lines.join("<br>");
  },
  route(rt, m) {
    const r = rt.route;
    const t = m.data.trade || {};
    const a = rt.a?.short || rt.a?.name || r.a, b = rt.b?.short || rt.b?.name || r.b;
    const modes = Object.entries(r.modes || {}).filter(([, v]) => v >= 0.05).sort((p, q) => q[1] - p[1])
      .map(([k, v]) => `${esc(MODE_STYLE[k]?.label || k)} ${Math.round(v * 100)}${NBSP}%`).join(" · ");
    const com = t.commodities?.[r.top_commodity];
    const lines = [
      `<b>${esc(a)} ⇄ ${esc(b)}</b> ${muted(`route commerciale n° ${esc(r.rank)}`)}`,
      `<b>${usd(r.value_musd * 1e6)}</b> de fret par an, ${num(r.tons_k * 1e3)} tonnes (estimation ${esc(t.year ?? "")})`,
    ];
    if (modes) lines.push(modes);
    if (com) lines.push(`Principal produit : ${esc(com)}`);
    lines.push(muted("Les deux sens sont additionnés. Dessinée comme un arc entre la plus grande ville de chaque zone : les données donnent l'origine et la destination du fret, pas son trajet."));
    return lines.join("<br>");
  },
};
