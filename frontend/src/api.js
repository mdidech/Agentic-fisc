const BASE = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";

/** FastAPI renvoie `detail` en chaîne (HTTPException) ou en liste (validation 422). */
function messageErreur(charge, statut) {
  const detail = charge?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((e) => `${e.loc?.slice(1).join(".")} : ${e.msg}`).join(" — ");
  }
  return `Erreur ${statut}`;
}

async function requete(chemin, options) {
  let reponse;
  try {
    reponse = await fetch(`${BASE}${chemin}`, options);
  } catch {
    throw new Error(`Backend injoignable sur ${BASE}. Lancer : uv run uvicorn main:app --reload`);
  }
  const charge = await reponse.json().catch(() => ({}));
  if (!reponse.ok) throw new Error(messageErreur(charge, reponse.status));
  // Les outils MCP signalent leurs erreurs métier dans le corps, avec un 200.
  if (charge?.erreur) throw new Error(charge.erreur);
  return charge;
}

const qs = (params) => new URLSearchParams(params).toString();

export const api = {
  regime: (operation) => requete(`/operations/regime_prediction?${qs({ operation })}`),

  tva: (montant_ht, taux) => requete(`/operations/calcul_tva?${qs({ montant_ht, taux })}`),

  operations: (date_debut, date_fin) => requete(`/operations?${qs({ date_debut, date_fin })}`),

  declaration: (annee, periode, periodicite) =>
    requete(`/declarations/tva?${qs({ annee, periode, periodicite })}`),

  agent: (payload) =>
    requete("/agent/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
};
