// The sources of income in the CRA tax statistics (cities.json `earnings.mix`): French label and colour, in display order.
// Shared by the City View, the Explorer's city fields and the Prosperity advisor.
export const EARN_MIX = [
  { key: "employment", label: "Emploi", color: "#5aa6d6", what: "revenu d’emploi (feuillets T4, commissions)" },
  { key: "pension", label: "Pensions", color: "#c9a45c", what: "pension de la Sécurité de la vieillesse, RRQ ou RPC, régimes de retraite" },
  { key: "investment", label: "Placements", color: "#8fcf76", what: "intérêts, dividendes majorés, revenus de location, gains en capital imposables" },
  { key: "self_employment", label: "Travail indépendant", color: "#d98a2b", what: "revenus nets d’entreprise et de profession libérale" },
  { key: "benefits", label: "Prestations sociales", color: "#c46a4f", what: "assurance-emploi, aide sociale, indemnités, prestations imposables" },
  { key: "other", label: "Autres revenus", color: "#9a9aa8", what: "autres revenus imposables" },
];

// A city's mean is too noisy to rank when it rests on fewer returns than this (Campbellton's Quebec part has 2,330).
export const EARN_MIN_RETURNS = 5000;

/** Cities with a ranked mean employment income, highest first: [{id, value}]. */
export function earningsRanking(cities) {
  return (cities || [])
    .filter((c) => c.earnings?.average_employment != null && c.earnings.returns >= EARN_MIN_RETURNS)
    .map((c) => ({ id: c.id, value: c.earnings.average_employment }))
    .sort((a, b) => b.value - a.value);
}
