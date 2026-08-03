import { useState } from "react";

import { api } from "../api.js";
import { Bouton, Champ, Erreur, Montant, Stat } from "./Ui.jsx";

/** GET /operations?date_debut&date_fin */
export default function Operations() {
  const [dateDebut, setDateDebut] = useState("01/01/2026");
  const [dateFin, setDateFin] = useState("31/12/2026");
  const [resultat, setResultat] = useState(null);
  const [erreur, setErreur] = useState(null);
  const [enCours, setEnCours] = useState(false);

  async function envoyer(e) {
    e.preventDefault();
    setEnCours(true);
    setErreur(null);
    try {
      setResultat(await api.operations(dateDebut, dateFin));
    } catch (err) {
      setErreur(err.message);
      setResultat(null);
    } finally {
      setEnCours(false);
    }
  }

  const lignes = resultat?.operations ?? [];

  return (
    <section className="carte">
      <h3>Opérations</h3>

      <form onSubmit={envoyer}>
        <div className="ligne">
          <Champ label="Du" indice="JJ/MM/AAAA">
            <input
              value={dateDebut}
              onChange={(e) => setDateDebut(e.target.value)}
              pattern="\d{2}/\d{2}/\d{4}"
              required
            />
          </Champ>
          <Champ label="Au" indice="JJ/MM/AAAA">
            <input
              value={dateFin}
              onChange={(e) => setDateFin(e.target.value)}
              pattern="\d{2}/\d{2}/\d{4}"
              required
            />
          </Champ>
        </div>
        <Bouton enCours={enCours}>Lister</Bouton>
      </form>

      <Erreur>{erreur}</Erreur>

      {resultat && (
        <div className="resultat">
          <div className="stats">
            <Stat label="Opérations" valeur={resultat.nombre_operations ?? 0} />
            <Stat label="TVA collectée" valeur={<Montant valeur={resultat.tva_collectee} />} />
            <Stat label="TVA déductible" valeur={<Montant valeur={resultat.tva_deductible} />} />
            <Stat label="TVA nette" valeur={<Montant valeur={resultat.tva_nette} />} accent />
          </div>

          {resultat.detail_tronque && (
            <p className="avertissement">
              Détail tronqué : les totaux ci-dessus portent bien sur toute la période.
            </p>
          )}

          {lignes.length === 0 ? (
            <p className="meta">Aucune opération sur cette période.</p>
          ) : (
            <div className="tableau-defilant">
              <table>
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Opération</th>
                    <th>Type</th>
                    <th>Partenaire</th>
                    <th>Facture</th>
                    <th className="nombre">HT</th>
                    <th className="nombre">TVA</th>
                    <th className="nombre">TTC</th>
                  </tr>
                </thead>
                <tbody>
                  {lignes.map((op) => (
                    <tr key={op.id}>
                      <td>{op.date_operation}</td>
                      <td>{op.operation}</td>
                      <td>
                        <span className={`etiquette ${op.type_operation}`}>
                          {op.type_operation}
                        </span>
                      </td>
                      <td>{op.raison_sociale ?? op.partenaire}</td>
                      <td>{op.facture_id}</td>
                      <td className="nombre">
                        <Montant valeur={op.montant_ht} devise="" />
                      </td>
                      <td className="nombre">
                        <Montant valeur={op.montant_tva} devise="" />
                      </td>
                      <td className="nombre">
                        <Montant valeur={op.montant_ttc} devise="" />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
