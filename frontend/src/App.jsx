import { useState } from "react";

import Declaration from "./composants/Declaration.jsx";
import NouvelleOperation from "./composants/NouvelleOperation.jsx";
import Operations from "./composants/Operations.jsx";
import Outils from "./composants/Outils.jsx";

const ONGLETS = [
  { cle: "operation", libelle: "Nouvelle opération", composant: NouvelleOperation },
  { cle: "operations", libelle: "Opérations", composant: Operations },
  { cle: "declaration", libelle: "Déclaration TVA", composant: Declaration },
  { cle: "outils", libelle: "Outils", composant: Outils },
];

export default function App() {
  const [actif, setActif] = useState("operation");
  const Vue = ONGLETS.find((o) => o.cle === actif).composant;

  return (
    <div className="app">
      <header>
        <h1>agentic-fisc</h1>
        <p>Assistant fiscal — opérations, TVA et déclarations</p>
      </header>

      <nav>
        {ONGLETS.map((onglet) => (
          <button
            key={onglet.cle}
            type="button"
            className={onglet.cle === actif ? "actif" : ""}
            onClick={() => setActif(onglet.cle)}
          >
            {onglet.libelle}
          </button>
        ))}
      </nav>

      <main>
        <Vue />
      </main>
    </div>
  );
}
