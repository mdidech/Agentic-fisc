import { useState } from "react";

import { api } from "../api.js";
import { Bouton, Champ, Erreur, Montant } from "./Ui.jsx";

const VIDE = {
  operation: "Vente de marchandises",
  type_operation: "vente",
  prix_unitaire: 250,
  quantite: 4,
  partenaire: "SARL Atlas",
  raison_sociale: "Atlas Distribution SARL",
  ice: "001234567000089",
  facture_id: "FA-2026-001",
  date_operation: "12/01/2026",
  message: "",
};

/**
 * POST /agent/chat — l'agent enchaîne régime → TVA → enregistrement.
 * C'est le seul endroit où le modèle est sollicité : les autres écrans
 * appellent les outils MCP directement.
 */
export default function NouvelleOperation() {
  const [form, setForm] = useState(VIDE);
  const [resultat, setResultat] = useState(null);
  const [erreur, setErreur] = useState(null);
  const [enCours, setEnCours] = useState(false);

  const maj = (champ) => (e) => setForm({ ...form, [champ]: e.target.value });
  const montantHt =
    (Number(form.prix_unitaire) || 0) * (Number(form.quantite) || 0);
  const role = form.type_operation === "achat" ? "fournisseur" : "client";

  async function envoyer(e) {
    e.preventDefault();
    setEnCours(true);
    setErreur(null);
    try {
      setResultat(
        await api.agent({
          ...form,
          prix_unitaire: Number(form.prix_unitaire),
          quantite: Number(form.quantite),
          message: form.message || null,
          // Conserve le fil : les envois suivants poursuivent la conversation.
          thread_id: resultat?.thread_id ?? null,
        }),
      );
    } catch (err) {
      setErreur(err.message);
      setResultat(null);
    } finally {
      setEnCours(false);
    }
  }

  return (
    <section className="carte">
      <h3>Nouvelle opération</h3>
      <p className="meta">
        L'agent détermine le régime, calcule la TVA puis enregistre l'opération.
      </p>

      <form onSubmit={envoyer}>
        <div className="ligne">
          <Champ label="Opération">
            <input
              value={form.operation}
              onChange={maj("operation")}
              required
            />
          </Champ>
          <Champ label="Type">
            <select
              value={form.type_operation}
              onChange={maj("type_operation")}
            >
              <option value="vente">Vente</option>
              <option value="achat">Achat</option>
            </select>
          </Champ>
        </div>

        <div className="ligne">
          <Champ label="Prix unitaire HT">
            <input
              type="number"
              step="0.01"
              min="0.01"
              value={form.prix_unitaire}
              onChange={maj("prix_unitaire")}
              required
            />
          </Champ>
          <Champ label="Quantité">
            <input
              type="number"
              step="0.01"
              min="0.01"
              value={form.quantite}
              onChange={maj("quantite")}
              required
            />
          </Champ>
          <Champ label="Montant HT" indice="">
            <input value={montantHt.toFixed(2)} readOnly />
          </Champ>
        </div>

        <div className="ligne">
          <Champ label={`Partenaire (${role})`}>
            <input
              value={form.partenaire}
              onChange={maj("partenaire")}
              required
            />
          </Champ>
          <Champ label="Raison sociale">
            <input
              value={form.raison_sociale}
              onChange={maj("raison_sociale")}
              required
            />
          </Champ>
        </div>

        <div className="ligne">
          <Champ label="ICE">
            <input value={form.ice} onChange={maj("ice")} required />
          </Champ>
          <Champ label="N° de facture">
            <input
              value={form.facture_id}
              onChange={maj("facture_id")}
              required
            />
          </Champ>
          <Champ label="Date" indice="JJ/MM/AAAA">
            <input
              value={form.date_operation}
              onChange={maj("date_operation")}
              pattern="\d{2}/\d{2}/\d{4}"
              required
            />
          </Champ>
        </div>

        <Champ label="Consigne libre" indice="facultatif">
          <textarea rows="2" value={form.message} onChange={maj("message")} />
        </Champ>

        <Bouton enCours={enCours}>Traiter l'opération</Bouton>
      </form>

      <Erreur>{erreur}</Erreur>

      {resultat && (
        <div className="resultat">
          <p className="texte">{resultat.reponse}</p>

          <div className="chaine">
            {(resultat.outils_appeles ?? []).length === 0 ? (
              <span className="avertissement">
                Aucun outil appelé : l'agent a répondu sans passer par MCP.
              </span>
            ) : (
              resultat.outils_appeles.map((outil, i) => (
                <span key={`${outil}-${i}`} className="etape">
                  {i + 1}. {outil}
                </span>
              ))
            )}
          </div>

          <p className="meta">
            Montant HT soumis : <Montant valeur={montantHt} /> · fil{" "}
            {resultat.thread_id?.slice(0, 8)}
          </p>
        </div>
      )}
    </section>
  );
}
