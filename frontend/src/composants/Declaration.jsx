import { useState } from "react";

import { api } from "../api.js";
import { Bouton, Champ, Erreur, Montant, Stat } from "./Ui.jsx";

const MOIS = [
  "janvier", "février", "mars", "avril", "mai", "juin",
  "juillet", "août", "septembre", "octobre", "novembre", "décembre",
];

function Ventilation({ titre, lignes }) {
  if (!lignes?.length) return null;
  return (
    <div className="ventilation">
      <h4>{titre}</h4>
      <table>
        <thead>
          <tr>
            <th>Régime</th>
            <th className="nombre">Taux</th>
            <th className="nombre">Nb</th>
            <th className="nombre">HT</th>
            <th className="nombre">TVA</th>
          </tr>
        </thead>
        <tbody>
          {lignes.map((l, i) => (
            <tr key={`${l.regime}-${l.taux_tva}-${i}`}>
              <td>{l.regime}</td>
              <td className="nombre">{l.taux_tva} %</td>
              <td className="nombre">{l.nombre}</td>
              <td className="nombre">
                <Montant valeur={l.montant_ht} devise="" />
              </td>
              <td className="nombre">
                <Montant valeur={l.montant_tva} devise="" />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** GET /declarations/tva?annee&periode&periodicite */
export default function Declaration() {
  const [annee, setAnnee] = useState(2026);
  const [periodicite, setPeriodicite] = useState("mensuelle");
  const [periode, setPeriode] = useState(1);
  const [resultat, setResultat] = useState(null);
  const [erreur, setErreur] = useState(null);
  const [enCours, setEnCours] = useState(false);

  // Le nombre de périodes dépend de la périodicité : on ramène le choix dans
  // les bornes plutôt que de laisser le backend renvoyer une erreur.
  const nombrePeriodes = periodicite === "mensuelle" ? 12 : 4;
  function changerPeriodicite(e) {
    setPeriodicite(e.target.value);
    setPeriode(1);
  }

  async function envoyer(e) {
    e.preventDefault();
    setEnCours(true);
    setErreur(null);
    try {
      setResultat(await api.declaration(annee, periode, periodicite));
    } catch (err) {
      setErreur(err.message);
      setResultat(null);
    } finally {
      setEnCours(false);
    }
  }

  return (
    <section className="carte">
      <h3>Déclaration de TVA</h3>

      <form onSubmit={envoyer}>
        <div className="ligne">
          <Champ label="Périodicité">
            <select value={periodicite} onChange={changerPeriodicite}>
              <option value="mensuelle">Mensuelle</option>
              <option value="trimestrielle">Trimestrielle</option>
            </select>
          </Champ>
          <Champ label="Période">
            <select value={periode} onChange={(e) => setPeriode(Number(e.target.value))}>
              {Array.from({ length: nombrePeriodes }, (_, i) => i + 1).map((n) => (
                <option key={n} value={n}>
                  {periodicite === "mensuelle" ? MOIS[n - 1] : `${n}${n === 1 ? "er" : "e"} trimestre`}
                </option>
              ))}
            </select>
          </Champ>
          <Champ label="Année">
            <input
              type="number"
              min="2000"
              max="2100"
              value={annee}
              onChange={(e) => setAnnee(Number(e.target.value))}
              required
            />
          </Champ>
        </div>
        <Bouton enCours={enCours}>Générer</Bouton>
      </form>

      <Erreur>{erreur}</Erreur>

      {resultat && (
        <div className="resultat">
          <h4 className="periode">{resultat.libelle_periode}</h4>
          <p className="meta">
            Du {resultat.date_debut} au {resultat.date_fin} · dépôt avant le{" "}
            <strong>{resultat.echeance_depot}</strong>
          </p>

          <div className="stats">
            <Stat label="TVA collectée" valeur={<Montant valeur={resultat.tva_collectee} />} />
            <Stat label="TVA déductible" valeur={<Montant valeur={resultat.tva_deductible} />} />
            <Stat
              label={resultat.sens === "crédit de TVA" ? "Crédit reportable" : "TVA à payer"}
              valeur={
                <Montant
                  valeur={
                    resultat.sens === "crédit de TVA"
                      ? resultat.credit_tva_reportable
                      : resultat.tva_nette_a_payer
                  }
                />
              }
              accent
            />
          </div>

          <div className="stats">
            <Stat
              label={`Chiffre d'affaires (${resultat.chiffre_affaires?.nombre ?? 0})`}
              valeur={<Montant valeur={resultat.chiffre_affaires?.montant_ht} />}
            />
            <Stat
              label={`Achats (${resultat.achats?.nombre ?? 0})`}
              valeur={<Montant valeur={resultat.achats?.montant_ht} />}
            />
          </div>

          <Ventilation titre="Ventes par régime" lignes={resultat.ventilation_ventes} />
          <Ventilation titre="Achats par régime" lignes={resultat.ventilation_achats} />
        </div>
      )}
    </section>
  );
}
