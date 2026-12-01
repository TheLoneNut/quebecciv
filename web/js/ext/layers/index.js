// Map-art extension: tile improvements (Interstates and major highways, railroads, ports, airports),
// military forts and restricted ground, wonders and protected land, and freight trade routes, each as a static layer
// drawn into the cached map (nothing animates; an idle map draws no frames), with a switch in the "Map" menu.
//
// Data: infrastructure.json and wonders.json (loaded eagerly by main.js right after the first frame; app.loadData
// returns the same promise). A missing file (null) leaves its layers off. Defaults: roads, rail, ports & airports and
// wonders on (roads, rail and hubs only from the region view in: see each layer's minRpx).
// The fort, restricted-ground and trade-route layers stay in the code, but military.json and trade.json have no Quebec
// data, so they are neither requested nor switchable here (their `on` flags stay undefined, i.e. off).
import { createModel } from "./model.js";
import { makeLayers } from "./layers.js";
import { tips } from "./tips.js";

const TOGGLES = [
  { id: "roads", label: "Routes", icon: "t-road", def: true, title: "Autoroutes et routes principales (Natural Earth, comme illustration de carte)", layers: ["roads"] },
  { id: "rail", label: "Chemins de fer", icon: "t-rail", def: true, title: "Lignes ferroviaires principales et secondaires (Natural Earth, comme illustration de carte)", layers: ["rail"] },
  { id: "hubs", label: "Ports et aéroports", icon: "d-harbor", def: true, title: "Principaux ports selon le tonnage, aéroports de passagers et de fret", layers: ["hubs"] },
  { id: "wonders", label: "Merveilles", icon: "w-landmark", def: true, title: "Parcs les plus visités, grandes universités de recherche et lieux choisis", layers: ["wonders", "protected", "plates"] },
];

export function install(app) {
  const model = createModel(app.w);
  const on = Object.fromEntries(TOGGLES.map((t) => [t.id, t.def]));
  const layers = makeLayers(model, on, { tips, app });
  for (const l of layers) app.registerStaticLayer(l);

  for (const t of TOGGLES) {
    app.ui.addMapToggle({
      id: t.id, label: t.label, icon: t.icon, title: t.title, default: t.def,
      get: () => on[t.id],
      set: (v) => {
        on[t.id] = !!v;
        app.requestDraw();
      },
    });
  }

  const apply = (name, data) => {
    model.setData(name, data);
    app.requestDraw();
  };
  for (const name of ["infrastructure", "wonders"]) {
    if (app.data[name] !== undefined) apply(name, app.data[name]);
    else app.loadData(name).then((d) => apply(name, d), (err) => console.warn(`map layers: ${name} failed to load`, err));
  }

  // For debugging and the gallery: the model and switches.
  app.mapArt = { model, on, layers };
}
