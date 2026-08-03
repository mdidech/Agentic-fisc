import { useState } from "react";

import { api } from "../api.js";
import { Bouton, Champ, Erreur, Montant, Stat } from "./Ui.jsx";

/** GET /operations/regime_prediction — prédiction du régime par le modèle. */
function Regime() {
  const [operation, setOperation] = useState("Vente de marchandises");
  const [resultat, setResultat] = useState(null);
  const [erreur, setErreur] = useState(null);
  const [enCours, setEnCours] = useState(false);

  async function envoyer(e) {
    e.preventDefault();
    setEnCours(true);
    setErreur(null);
    try {
      setResultat(await api.regime(operation));
    } catch (err) {
      setErreur(err.message);
      setResultat(null);
    } finally {
      setEnCours(false);
    }
  }

  // Le modèle sépare mal les classes proches : on le signale plutôt que
  // d'afficher une prédiction basse comme une certitude.
  const incertain = resultat && resultat.confiance < 0.5;

  return (
    <section className="carte">
      <h3>Prédiction du régime</h3>
      <form onSubmit={envoyer}>
        <Champ label="Libellé de l'opération">
          <input value={operation} onChange={(e) => setOperation(e.target.value)} required />
        </Champ>
        <Bouton enCours={enCours}>Prédire</Bouton>
      </form>

      <Erreur>{erreur}</Erreur>

      {resultat && (
        <div className="resultat">
          <div className="stats">
            <Stat label="Régime" valeur={resultat.regime_libelle ?? resultat.regime} accent />
            <Stat label="Taux" valeur={`${((resultat.taux ?? 0) * 100).toFixed(0)} %`} />
            <Stat
              label="Confiance"
              valeur={`${((resultat.confiance ?? 0) * 100).toFixed(1)} %`}
            />
          </div>

          {incertain && (
            <p className="avertissement">
              Confiance faible : les classes candidates sont proches, à vérifier manuellement.
            </p>
          )}

          <p className="mention">{resultat.mention_facture}</p>
          <p className="meta">
            {resultat.article_cgi} · droit à déduction :{" "}
            {resultat.droit_a_deduction ? "oui" : "non"}
          </p>

          {resultat.top3?.length > 1 && (
            <table>
              <thead>
                <tr>
                  <th>Régime candidat</th>
                  <th>Probabilité</th>
                </tr>
              </thead>
              <tbody>
                {resultat.top3.map((c) => (
                  <tr key={c.regime}>
                    <td>{c.regime}</td>
                    <td>{(c.proba * 100).toFixed(1)} %</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </section>
  );
}

/** GET /operations/calcul_tva */
function CalculTva() {
  const [montantHt, setMontantHt] = useState(1000);
  const [taux, setTaux] = useState(20);
  const [resultat, setResultat] = useState(null);
  const [erreur, setErreur] = useState(null);
  const [enCours, setEnCours] = useState(false);

  async function envoyer(e) {
    e.preventDefault();
    setEnCours(true);
    setErreur(null);
    try {
      setResultat(await api.tva(montantHt, taux));
    } catch (err) {
      setErreur(err.message);
      setResultat(null);
    } finally {
      setEnCours(false);
    }
  }

  return (
    <section className="carte">
      <h3>Calcul de TVA</h3>
      <form onSubmit={envoyer}>
        <div className="ligne">
          <Champ label="Montant HT">
            <input
              type="number"
              step="0.01"
              min="0"
              value={montantHt}
              onChange={(e) => setMontantHt(e.target.value)}
              required
            />
          </Champ>
          <Champ label="Taux (%)">
            <input
              type="number"
              step="0.1"
              min="0"
              value={taux}
              onChange={(e) => setTaux(e.target.value)}
              required
            />
          </Champ>
        </div>
        <Bouton enCours={enCours}>Calculer</Bouton>
      </form>

      <Erreur>{erreur}</Erreur>

      {resultat &&
        // L'outil MCP renvoie encore du texte : l'API l'encapsule dans
        // {resultat}. Le jour où il renverra un dict, la branche structurée
        // s'affichera sans changement ici.
        (resultat.resultat ? (
          <p className="resultat texte">{resultat.resultat}</p>
        ) : (
          <div className="resultat stats">
            <Stat label="HT" valeur={<Montant valeur={resultat.montant_ht} />} />
            <Stat label="TVA" valeur={<Montant valeur={resultat.montant_tva} />} />
            <Stat label="TTC" valeur={<Montant valeur={resultat.montant_ttc} />} accent />
          </div>
        ))}
    </section>
  );
}

export default function Outils() {
  return (
    <div className="colonnes">
      <Regime />
      <CalculTva />
    </div>
  );
}
