/** Petits composants partagés : champs de formulaire, états de chargement, erreurs. */

export function Champ({ label, indice, children }) {
  return (
    <label className="champ">
      <span className="champ-label">{label}</span>
      {children}
      {indice && <span className="champ-indice">{indice}</span>}
    </label>
  );
}

export function Erreur({ children }) {
  if (!children) return null;
  return <p className="erreur">⚠ {children}</p>;
}

export function Bouton({ enCours, children, ...props }) {
  return (
    <button type="submit" disabled={enCours} {...props}>
      {enCours ? "…" : children}
    </button>
  );
}

/** Repli quand aucun rendu dédié n'existe : on montre la réponse brute. */
export function Json({ donnees }) {
  if (donnees == null) return null;
  return <pre className="json">{JSON.stringify(donnees, null, 2)}</pre>;
}

export function Montant({ valeur, devise = "DH" }) {
  if (valeur == null) return <>—</>;
  return <>{Number(valeur).toLocaleString("fr-FR", { minimumFractionDigits: 2 })} {devise}</>;
}

export function Stat({ label, valeur, accent }) {
  return (
    <div className={`stat${accent ? " stat-accent" : ""}`}>
      <span className="stat-label">{label}</span>
      <span className="stat-valeur">{valeur}</span>
    </div>
  );
}
