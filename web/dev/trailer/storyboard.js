// The trailer's storyboard: shots, camera moves and the words on screen. Every number shown comes from web/data at
// render time (see `gatherFacts` below); nothing here is hard-coded data. The words are Québec French.
//
// To re-render with the site's name, edit CONFIG and press Render again.
export const CONFIG = {
  title: "Le Québec",
  subtitle: "comme un jeu de stratégie · données publiques réelles",
  url: "quebecciv", // shown big on the end card ("" shows the cta line instead)
  cta: "Source ouverte · lien ci-dessous", // shown on the end card instead while url is empty ("" hides the line)
};

import {
  titleCard, endCard, caption, chip, lensLegend, cityPanel, siteBubbles, pulseRing, vignette, darken,
  win, smooth, lerp, clamp01,
} from "./overlays.js";
import { badgeOf, cityDistricts } from "../../js/ext/cityView/districts.js";
import { EARN_MIX } from "../../js/earnings.js";

export const FPS = 30;
export const W = 1920, H = 1080;
const FADE = 0.45; // crossfade between shots, s

// The places the shots fly to (ids from cities.json, wonders.json). Positions are read from the data, never typed here.
const CITY_MONTREAL = "24462", CITY_QUEBEC = "24421", CITY_SAGUENAY = "24408";
const TERRAIN_WONDER = "parc-gaspesie"; // the Chic-Chocs: mountains and coast for the terrain shot

// --- number formatting (Québec French: decimal comma, no-break spaces) ----------------------------------------------
const NB = "\u00a0";
const fr = (v, d = 0) => v.toLocaleString("fr-CA", { minimumFractionDigits: d, maximumFractionDigits: d });
const money = (v) => (v >= 1e12 ? `${fr(v / 1e12, 2)}${NB}billions de $` : v >= 1e9 ? `${fr(v / 1e9, v < 1e11 ? 1 : 0)}${NB}G$` : `${fr(v / 1e6)}${NB}M$`);
const people = (v) => (v >= 1e6 ? `${fr(v / 1e6, 1)}${NB}millions d’habitants` : `${fr(Math.round(v / 1e3))}${NB}k habitants`);
const peopleShort = (v) => (v >= 1e6 ? `${fr(v / 1e6, 1)}${NB}M` : `${fr(Math.round(v / 1e3))}${NB}k`);
const dollars = (v) => `${fr(Math.round(v))}${NB}$`;
const pct = (v) => `${fr(v * 100)}${NB}%`;
const mw = (v) => `${fr(Math.round(v))}${NB}MW`;
const stripParen = (s) => String(s || "").replace(/\s*\(.*?\)\s*/g, " ").replace(/\s+/g, " ").trim();
// Short on-screen names for the sources (the full titles are in sources.json and the app's Almanach).
const SHORT = {
  etopo: "NOAA ETOPO1", nrcan_landcover: "RNCan · couverture terrestre 2020", statcan_census_cd: "Statistique Canada · Recensement de 2021",
  statcan_population: "Statistique Canada · estimations de population", statcan_industry: "Statistique Canada · Recensement de 2021",
  isq_gdp: "ISQ · PIB régional", hydroquebec_stations: "Hydro-Québec", cehq_dams: "Répertoire des barrages du Québec",
  cra_sipr: "Agence du revenu du Canada",
};
function srcLabel(s) {
  if (!s) return "";
  return SHORT[s.id] || stripParen(s.title);
}

// --- camera -----------------------------------------------------------------------------------------------------
/** Interpolate two camera keys: position linearly, zoom geometrically (so a zoom feels even). */
function camAt(a, b, k) {
  return { x: lerp(a.x, b.x, k), y: lerp(a.y, b.y, k), rpx: Math.exp(lerp(Math.log(a.rpx), Math.log(b.rpx), k)) };
}
/** A zoom between two keys that keeps the ground under the moving point steady (no swing): the position follows
 *  1/zoom, not time. */
function camZoom(a, b, k) {
  const rpx = Math.exp(lerp(Math.log(a.rpx), Math.log(b.rpx), k));
  const u = Math.abs(1 / b.rpx - 1 / a.rpx) < 1e-9 ? k : (1 / rpx - 1 / a.rpx) / (1 / b.rpx - 1 / a.rpx);
  return { x: lerp(a.x, b.x, u), y: lerp(a.y, b.y, u), rpx };
}
/** A flight between two far-apart keys: it rises (zooms out by up to 1 + h) mid-way, so the ground never streaks. */
function camFly(a, b, k, h = 4) {
  const c = camAt(a, b, k);
  return { ...c, rpx: c.rpx / (1 + h * Math.sin(Math.PI * k)) };
}
/** Quintic smootherstep: an even softer start and stop than smooth(). */
const smoother = (k) => { k = clamp01(k); return k * k * k * (k * (6 * k - 15) + 10); };
/** Slow-in, mostly constant speed, slow-out: for drifts that should never look parked. */
const glide = (k) => 0.35 * clamp01(k) + 0.65 * smooth(k);
/** Gentle start, peak speed early, then a long settle to rest (quartic ease-out of k^1.3). */
const easeOutQ = (k) => 1 - (1 - clamp01(k) ** 1.3) ** 4;

/** Everything the storyboard reads from the data, gathered once (so the words are checkable in one place). */
function gatherFacts(stage) {
  const { data, w } = stage;
  const g = w.grid;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (let i = 0; i < g.size; i++) {
    if (w.raw.owner[i] < 0) continue;
    const x = g.cx(i), y = g.cy(i);
    x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
  }
  const land = { x0, y0, x1, y1, cx: (x0 + x1) / 2, cy: (y0 + y1) / 2 };
  // whole-map zoom: the land fills the 1280×720 css frame with a little margin
  const css = { w: W / stage.dpr, h: H / stage.dpr };
  const homeRpx = Math.min((css.w * 0.94) / (x1 - x0 + 2 * g.R), (css.h * 0.9) / (y1 - y0 + 2 * g.R)) * g.R;
  const src = new Map(data.sources.map((s) => [s.id, s]));
  const city = (id) => {
    const c = stage.cityById.get(id);
    if (!c) throw new Error(`the trailer needs the city ${id} in cities.json`);
    return c;
  };
  // the hydroelectric stations (resources.json), biggest first
  const hydro = data.resources.items.filter((i) => i.type === "hydro").sort((a, b) => b.value - a.value);
  if (!hydro.length) throw new Error("the trailer needs the hydro stations in resources.json");
  return { land, homeRpx, src, city, css, hydro };
}

/**
 * Build the shot list. Each shot: {id, t0, t1, render(sec) → [{view, alpha}] (map layers to blend, in order),
 * overlay(ctx, sec, frame)} where sec is the shot's local time and frame = {toScreen(x, y) → output px}.
 * score.js finds the shots by id, and reads the `cues` of lenses, improvements and city (shot-local seconds).
 */
export function buildStoryboard(stage, cfg = CONFIG) {
  const { data } = stage;
  const F = gatherFacts(stage);
  const { land, homeRpx, src, hydro } = F;
  // The framing below was designed for 25 km hexes; world distances scale with the hex size so it looks the same.
  const KS = stage.R / 25;
  const km = (v) => v * KS;
  const shots = [];
  const shot = (s) => { shots.push(s); return s; };
  const WIDE = { banners: false, resources: false, labels: false }; // whole-map look: no banners, resources or region names

  // Transitions (`trans` on the incoming shot): "dip" = through dark (only out of the title), "punch" = a quick
  // zoom-through cut between places far apart, "cut" = the camera carries on from the previous shot's last frame
  // (one continuous move across the shot boundary). Times are absolute seconds.
  const T_TERRAIN = 3.1, T_CITIES = 5.8, T_LENS = 9.8, T_IMP = 15.3, T_CITY = 19.9, T_HYDRO = 24.6, T_END = 27.4, T_OUT = 30;

  // 1. Title over the whole map, slow push-in. The map is already half lit on frame 0. --------------------------
  shot({
    id: "title", t0: 0, t1: T_TERRAIN + 0.2,
    render: (t) => [{ view: { ...camAt({ x: land.cx, y: land.cy, rpx: homeRpx * 0.98 }, { x: land.cx + km(40), y: land.cy - km(10), rpx: homeRpx * 1.1 }, t / 3.3), ...WIDE } }],
    overlay(ctx, t) {
      darken(ctx, W, H, 0.42);
      vignette(ctx, W, H, 0.85);
      titleCard(ctx, W, H, cfg, win(t, -0.5, T_TERRAIN + 0.15, 0.9, 0.4), clamp01((t + 0.4) / 1.6));
    },
  });

  // 2. Terrain: over the Chic-Chocs of the Gaspésie (a slow drift and push, ~150-200 px/s). ------------------------
  const etopo = src.get("etopo"), cover = src.get("nrcan_landcover");
  const gaspe = data.wonders.wonders.find((x) => x.id === TERRAIN_WONDER) || { x: land.cx, y: land.cy };
  const TERRAIN_T = T_CITIES - T_TERRAIN;
  shot({
    id: "terrain", t0: T_TERRAIN, trans: "dip", t1: T_CITIES,
    render: (t) => [{ view: camAt({ x: gaspe.x + km(90), y: gaspe.y - km(70), rpx: 30 }, { x: gaspe.x - km(90), y: gaspe.y + km(70), rpx: 37 }, glide(t / (TERRAIN_T + 0.2))) }],
    overlay(ctx, t) {
      caption(ctx, W, H, {
        kicker: "Relief",
        title: "Chaque hexagone vient de données réelles",
        sub: "L’altitude et la couverture du sol colorent la carte",
        source: [etopo, cover].filter(Boolean).map(srcLabel).join(" · "),
      }, win(t, 0.45, TERRAIN_T + 0.05, 0.45, 0.3), clamp01((t - 0.45) / 0.6));
    },
  });

  // 3. Cities: down the St. Lawrence from Québec into Montréal, which ends on the right third, vertically centred. --
  const mtl = F.city(CITY_MONTREAL), qc = F.city(CITY_QUEBEC);
  const CITIES_T = T_LENS - T_CITIES;
  const mtlEnd = { x: mtl.x - km(60), y: mtl.y + km(10), rpx: 62 };
  // a slow westward drift (km/s) under the whole move, so the camera never parks before the pull-out
  const DRIFT = km(-24);
  const mtlCam = (t) => {
    const c = camAt({ x: qc.x + km(90), y: qc.y - km(60), rpx: 28 }, mtlEnd, smooth(t / CITIES_T));
    return { ...c, x: c.x + DRIFT * (t - CITIES_T) };
  };
  const popYear = (mtl.growth_years || [])[1];
  shot({
    id: "cities", t0: T_CITIES, trans: "punch", t1: T_LENS,
    render: (t) => [{ view: mtlCam(t) }],
    overlay(ctx, t, frame) {
      const a = win(t, 1.3, CITIES_T - 0.05, 0.5, 0.4);
      const [sx, sy] = frame.toScreen(mtl.x, mtl.y);
      pulseRing(ctx, sx, sy, frame.cam.scale * stage.R * 1.5 * 2.2, a, t);
      caption(ctx, W, H, {
        kicker: "Villes",
        title: mtl.name,
        sub: `${money(mtl.gdp)} de PIB · ${people(mtl.population)}`,
        source: `PIB : ISQ ${mtl.gdp_year} · population : Statistique Canada${popYear ? `, ${popYear}` : ""}`,
      }, a, clamp01((t - 1.3) / 0.6));
    },
  });

  // 4. Lenses: pull out of Montréal to the whole map as the income lens washes in, then two more lenses while the
  // camera drifts west to east. ------------------------------------------------------------------------------------
  const LENSES = ["income", "french", "forest"].map((id) => stage.lensById.get(id)).filter(Boolean);
  const nLens = data.lenses.lenses.length;
  const lensFmt = stage.formatLensTick;
  const legendOf = (l) => ({ name: l.name, unit: l.unit, icon: l.icon, ramp: l.ramp, lo: lensFmt(l, 0, 0), hi: lensFmt(l, 1, 4) });
  const LENS_T = T_IMP - T_LENS, ZO = 1.0, LD = (LENS_T - ZO) / LENSES.length, LK = 0.4;
  const lensA = { x: land.cx - km(150), y: land.cy + km(20), rpx: homeRpx * 1.04 };
  const lensB = { x: land.cx + km(150), y: land.cy, rpx: homeRpx * 1.14 };
  // the pull-out starts with Montréal's drift and hands it over to the zoom
  const lensCam = (t) => {
    if (t >= ZO) return camAt(lensA, lensB, clamp01((t - ZO) / (LENS_T - ZO)));
    const c = camZoom(mtlEnd, lensA, smooth(t / ZO));
    return { ...c, x: c.x + DRIFT * t * (1 - smooth(t / ZO)) };
  };
  // which lens is up at shot time t, and how far the change to the next one has got (0..1)
  const lensAt = (t) => {
    const u = Math.max(0, t - ZO);
    const i = Math.min(LENSES.length - 1, Math.floor(u / LD));
    const k = i < LENSES.length - 1 ? smooth((u - (i + 1) * LD + LK) / LK) : 0;
    return { i, k };
  };
  shot({
    id: "lenses", t0: T_LENS, trans: "cut", t1: T_IMP,
    // musical cues (shot-local seconds, read by score.js): each new lens
    cues: LENSES.map((l, i) => (i === 0 ? 0.1 : ZO + i * LD - LK / 2)),
    render(t) {
      const cam = lensCam(t);
      if (t < ZO) {
        return [
          { view: { ...cam } },
          { view: { ...cam, lens: LENSES[0].id, ...WIDE }, alpha: smooth((t - 0.1) / (ZO - 0.2)) },
        ];
      }
      const { i, k } = lensAt(t);
      const out = [{ view: { ...cam, lens: LENSES[i].id, ...WIDE } }];
      if (k > 0) out.push({ view: { ...cam, lens: LENSES[i + 1].id, ...WIDE }, alpha: k });
      return out;
    },
    overlay(ctx, t) {
      vignette(ctx, W, H, 0.5 * smooth(t / ZO)); // carried on (fading) by the next shot
      const { i, k } = lensAt(t);
      const whole = win(t, 0.55, LENS_T - 0.05, 0.4, 0.3);
      lensLegend(ctx, W, H, legendOf(LENSES[i]), whole, k > 0 ? legendOf(LENSES[i + 1]) : null, k);
      const cur = LENSES[k > 0.5 ? i + 1 : i];
      const s = src.get(cur.source);
      caption(ctx, W, H, {
        kicker: "Lentilles",
        title: `${nLens} lentilles`,
        sub: "Colorez la carte selon le revenu, la langue, la forêt…",
        source: `${cur.name} : ${s ? srcLabel(s) : cur.source}`,
      }, whole, clamp01((t - 0.55) / 0.6));
    },
  });

  // 5. Map layers: dive from the whole map into the Québec City area, then roads, rail, ports and airports, and the
  // wonders come in one by one. -------------------------------------------------------------------------------------
  const infra = data.infrastructure, won = data.wonders;
  const IMP_T = T_CITY - T_IMP, ZI = 1.0;
  const STAGES = [
    { at: 1.05, on: { roads: true }, chip: { icon: "t-road", label: "Routes", sub: "Autoroutes et routes nationales" } },
    { at: 1.75, on: { rail: true }, chip: { icon: "t-rail", label: "Chemins de fer", sub: "Voies principales et secondaires" } },
    { at: 2.45, on: { hubs: true }, chip: { icon: "d-harbor", label: `${infra.ports.length} ports · ${infra.airports.length} aéroports`, sub: "Classés, sans tonnage ni passagers" } },
    { at: 3.15, on: { wonders: true }, chip: { icon: "w-landmark", label: `${won.wonders.length} merveilles`, sub: "Parcs nationaux, sites patrimoniaux, immeubles classés" } },
  ];
  const layersAt = (n) => Object.assign({}, ...STAGES.slice(0, n).map((s) => s.on));
  const pugA = { x: qc.x - km(55), y: qc.y + km(5), rpx: 62 };
  const pugB = { x: qc.x - km(45), y: qc.y - km(5), rpx: 72 };
  const lensV = { x: (lensB.x - lensA.x) / (LENS_T - ZO), y: (lensB.y - lensA.y) / (LENS_T - ZO) }; // the lens drift, km/s
  const impCam = (t) => {
    if (t >= ZI) return camAt(pugA, pugB, glide((t - ZI) / (IMP_T - ZI + 0.35)));
    const c = camZoom(lensB, pugA, smooth(t / ZI)), d = t * (1 - smooth(t / ZI));
    return { ...c, x: c.x + lensV.x * d, y: c.y + lensV.y * d };
  };
  shot({
    id: "improvements", t0: T_IMP, trans: "cut", t1: T_CITY,
    cues: STAGES.map((s) => s.at + 0.1), // each map layer appearing (score.js rings a bell)
    render(t) {
      const cam = impCam(t);
      if (t < ZI) {
        return [
          { view: { ...cam } },
          { view: { ...cam, lens: LENSES[LENSES.length - 1].id, ...WIDE }, alpha: 1 - smooth((t - 0.15) / (ZI - 0.3)) },
        ];
      }
      let n = 0;
      while (n < STAGES.length && t >= STAGES[n].at + 0.45) n++;
      const out = [{ view: { ...cam, layers: layersAt(n) } }];
      if (n < STAGES.length && t > STAGES[n].at) out.push({ view: { ...cam, layers: layersAt(n + 1) }, alpha: smooth((t - STAGES[n].at) / 0.45) });
      return out;
    },
    overlay(ctx, t) {
      vignette(ctx, W, H, 0.5 * (1 - smooth(t / (ZI * 0.8))));
      let y = 70;
      for (const s of STAGES) {
        const a = win(t, s.at, IMP_T - 0.1, 0.4, 0.3);
        if (a > 0) chip(ctx, 80 - (1 - smooth((t - s.at) / 0.4)) * 40, y, s.chip, a, { size: 0.9 });
        y += 86;
      }
    },
  });

  // 6. A city screen: fly north to Saguenay and open its City View. ----------------------------------------------
  const sag = F.city(CITY_SAGUENAY);
  const cv = stage.cityView(sag.id);
  const bb = cv.model.bbox;
  const badge = badgeOf(data.districts, sag.id);
  const dists = cityDistricts(data.districts, null, sag.id).slice(0, 2);
  const ce = sag.earnings, ne = data.nation.nation.earnings;
  if (!ce || !ne) throw new Error("the trailer needs the CRA earnings in cities.json and nation.json");
  // The district's own location quotient: the same number its map plaque shows (≥ when suppressed counties make
  // it a lower bound), and the leading industry inside it by name.
  const lqLine = (d) => {
    if (d.lq == null) return d.subName || "";
    const lead = d.subName ? ` · surtout ${d.subName.charAt(0).toLowerCase()}${d.subName.slice(1)}` : "";
    return `${d.lower_bound ? "≥" : ""}${fr(d.lq, 1)}×${NB}la part québécoise des emplois${lead}`;
  };
  const mixParts = (e) => EARN_MIX.map((s) => ({ share: e.mix[s.key] || 0, color: s.color }));
  const panel = {
    name: sag.name,
    full: sag.full,
    badge: badge && badge.district ? { label: badge.label, color: badge.color, icon: badge.icon } : null,
    stats: [[peopleShort(sag.population), "habitants"], [money(sag.gdp), `PIB ${sag.gdp_year}`], [dollars(ce.average_employment), "revenu d’emploi"]],
    mix: {
      note: "part du revenu total",
      rows: [
        { label: sag.name, ratio: `${pct(ce.mix.employment)} emploi`, parts: mixParts(ce) },
        { label: "Québec", ratio: `${pct(ne.mix.employment)} emploi`, parts: mixParts(ne) },
      ],
      legend: EARN_MIX.map((s) => ({ label: s.label, color: s.color })),
    },
    districts: dists.map((d) => ({ icon: d.icon, name: d.name, line: lqLine(d) })),
    source: `ARC, imposition ${ce.year} · ISQ, PIB ${sag.gdp_year} · ${stripParen(data.districts.vintage)}`,
  };
  const CITY_T = T_HYDRO - T_CITY, FLY = 1.7, CITY_IN = 0.6;
  // frame: the metro in the left part of the frame (the panel covers the right 45%)
  const mapW = (W - 820 - 56) / stage.dpr; // css px of open map on the left
  const fitRpx = Math.min((mapW * 0.8) / (bb.x1 - bb.x0), (F.css.h * 0.7) / (bb.y1 - bb.y0)) * stage.R;
  const cityCam = (rpx) => {
    const s = rpx / stage.R;
    const cx = (bb.x0 + bb.x1) / 2, cy = (bb.y0 + bb.y1) / 2;
    return { x: cx + (F.css.w / 2 - mapW / 2) / s, y: cy + 10 / s, rpx };
  };
  const sagA = cityCam(fitRpx * 0.95), sagB = cityCam(fitRpx * 1.07);
  // the flight bows west (km at mid-way), over the Laurentians, rather than along the estuary
  const inland = (c, k) => ({ ...c, x: c.x - km(330) * Math.sin(Math.PI * k) });
  shot({
    id: "city", t0: T_CITY, trans: "cut", t1: T_HYDRO,
    cues: [FLY - CITY_IN, 1.3], // the city screen opening, the panel coming up
    render(t) {
      // after the flight the camera keeps pushing in, gathering speed into the cut
      const cam = t < FLY ? inland(camFly(impCam(IMP_T), sagA, smoother(t / FLY), 4), smoother(t / FLY)) : camAt(sagA, sagB, ((u) => 0.5 * u + 0.5 * u * u)(clamp01((t - FLY) / (CITY_T - FLY))));
      const on = smooth((t - (FLY - CITY_IN)) / CITY_IN);
      const cityAnimMs = Math.max(0, t - (FLY - CITY_IN)) * 1000;
      if (on >= 1) return [{ view: { ...cam, city: sag.id, cityAnimMs } }];
      // the Québec City layers (roads, ports, …) carry over the cut and fade during the climb
      // (region names stay off during the climb: at mid-height they would fill the frame)
      const out = [{ view: { ...cam, layers: layersAt(STAGES.length) } }];
      const noNames = smooth(t / 0.35); // the region names fade out over the first frames (no pop at the cut)
      if (noNames < 1) out.push({ view: { ...cam, labels: false, layers: layersAt(STAGES.length) }, alpha: noNames });
      else out[0].view.labels = false;
      const plain = smooth((t - 0.1) / 0.6);
      if (plain > 0) out.push({ view: { ...cam, labels: false }, alpha: plain });
      if (on > 0) out.push({ view: { ...cam, city: sag.id, cityAnimMs }, alpha: on });
      return out;
    },
    overlay(ctx, t) {
      cityPanel(ctx, W, H, panel, win(t, 1.3, CITY_T + 0.3, 0.3, 0.4), clamp01((t - 1.3) / 0.7), t - 0.8);
    },
  });

  // 7. Hydroelectricity: start on the La Grande complex, pull out to all the stations. --------------------------------
  const HYDRO_T = T_END - T_HYDRO;
  const top3 = hydro.slice(0, 3);
  const lg = { x: top3.reduce((a, s) => a + s.x, 0) / top3.length, y: top3.reduce((a, s) => a + s.y, 0) / top3.length };
  const GW = hydro.reduce((a, s) => a + s.value, 0) / 1000;
  const hA = { x: lg.x, y: lg.y, rpx: 34 };
  const hEnd = { x: land.cx + km(10), y: land.cy + km(5), rpx: homeRpx * 0.98 };
  // one pull-out from the La Grande complex to the whole map, decelerating all the way through the end card (no stop
  // at the cut)
  const hydroCam = (t) => {
    const k = easeOutQ(t / (T_OUT - T_HYDRO)), z = camZoom(hA, hEnd, k), l = camAt(hA, hEnd, k);
    return { x: (z.x + l.x) / 2, y: (z.y + l.y) / 2, rpx: z.rpx }; // half anchored on the complex, half straight to the centre
  };
  const ONLY_HYDRO = ["hydro"];
  const minMw = stage.data.resources.types.find((x) => x.id === "hydro")?.description.match(/(\d+)\s*MW/)?.[1]; // the published threshold
  shot({
    id: "hydro", t0: T_HYDRO, trans: "punch", t1: T_END,
    render(t) {
      const cam = hydroCam(t);
      return [
        { view: { ...cam, resources: false } },
        { view: { ...cam, resourceTypes: ONLY_HYDRO }, alpha: smooth((t - 0.1) / 0.4) },
        { view: { ...cam, banners: false, labels: false, resourceTypes: ONLY_HYDRO }, alpha: smooth((t - 0.6) / 0.45) },
      ];
    },
    overlay(ctx, t, frame) {
      siteBubbles(ctx, hydro, frame.toScreen, t, smooth((t - 0.15) / 0.4));
      const [sx, sy] = frame.toScreen(hydro[0].x, hydro[0].y);
      pulseRing(ctx, sx, sy, 96, win(t, 0.9, HYDRO_T, 0.4, 0.4), t);
      caption(ctx, W, H, {
        kicker: "Électricité",
        title: `${hydro.length} grandes centrales hydroélectriques`,
        sub: `${fr(GW, 1)}${NB}GW · la plus puissante : ${hydro[0].name}, ${mw(hydro[0].value)}`,
        source: `Hydro-Québec${minMw ? `, centrales de ${minMw}${NB}MW et plus` : ""} · barrages : CEHQ`,
      }, win(t, 0.45, HYDRO_T - 0.05, 0.45, 0.3), clamp01((t - 0.45) / 0.6));
    },
  });

  // 8. End card: the camera keeps settling on the whole map as the stations fade and the card comes up. -------------
  shot({
    id: "end", t0: T_END, trans: "cut", t1: T_OUT,
    render(t) {
      const cam = hydroCam(HYDRO_T + t);
      return [
        { view: { ...cam, ...WIDE } },
        // the stations stay faintly lit under the card
        { view: { ...cam, banners: false, labels: false, resourceTypes: ONLY_HYDRO }, alpha: 1 - 0.6 * smooth(t / 0.9) },
      ];
    },
    overlay(ctx, t, frame) {
      siteBubbles(ctx, hydro, frame.toScreen, t + HYDRO_T, 1 - 0.7 * smooth(t / 0.7));
      darken(ctx, W, H, 0.55 * smooth(t / 0.5));
      vignette(ctx, W, H, 0.9 * smooth(t / 0.5));
      endCard(ctx, W, H, cfg, { facts: `${data.sources.length} sources de données publiques · chaque chiffre est traçable`, fallback: cfg.cta },
        smooth((t - 0.1) / 0.5), clamp01((t - 0.15) / 0.6));
    },
  });

  const duration = T_OUT;
  return { shots, duration, fps: FPS, frames: Math.round(duration * FPS), fade: FADE, cfg, facts: F, panel };
}

/** Shots visible at absolute time T, each with its transition progress `alpha` (0..1 over the incoming shot's fade).
 * A shot stays on screen until the next one is fully in (whatever its own t1 says), and everything under a fully
 * opaque shot is dropped. Transitions (`trans` on the incoming shot): undefined = crossfade (FADE s); "dip" = through
 * dark (DIP s); "punch" = zoom-through cut (PUNCH s; main.js draws it); "cut" = none (the camera carries on). */
const DIP = 0.6, PUNCH = 0.4;
export const fadeOf = (sb, s) => s.fade ?? ({ dip: DIP, punch: PUNCH, cut: 0 }[s.trans] ?? sb.fade);
export function activeShots(sb, T) {
  const out = [];
  sb.shots.forEach((s, i) => {
    const next = sb.shots[i + 1];
    const end = next ? Math.max(s.t1, next.t0 + fadeOf(sb, next)) : s.t1;
    if (T < s.t0 || T >= end) return;
    const f = fadeOf(sb, s);
    const alpha = i === 0 || f <= 0 ? 1 : clamp01((T - s.t0) / f);
    out.push({ shot: s, alpha: s.trans ? alpha : smooth(alpha), sec: T - s.t0 });
  });
  let k = out.length - 1;
  while (k > 0 && out[k].alpha < 1) k--;
  return out.slice(k);
}
