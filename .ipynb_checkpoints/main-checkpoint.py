"""agentic-fisc — API REST fiscale + agent LangChain connecté aux serveurs MCP.

Prérequis :
    - OPENAI_API_KEY dans l'environnement
    - les 2 serveurs MCP lancés :
        uv run python mcp-server1/mcp_server1.py     (port 8001)
        uv run python mcp-server2/mcp_server2.py     (port 8002)

Lancer :  uv run uvicorn main:app --reload
Docs   :  http://127.0.0.1:8000/docs
"""

import json
from contextlib import asynccontextmanager
from typing import Any, Literal
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.sessions import Connection
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel, Field

load_dotenv()


# --- Configuration ---------------------------------------------------------

MCP_SERVERS: dict[str, Connection] = {
    "creer-facture": {
        "url": "http://127.0.0.1:8001/mcp",
        "transport": "streamable_http",
    },
    "decl-tva": {
        "url": "http://127.0.0.1:8002/mcp",
        "transport": "streamable_http",
    },
}

MODEL = "openai:gpt-4o"
MAX_TOKENS = 16_000

SYSTEM_PROMPT = (
    "Tu es un assistant fiscal francophone. Pour toute donnée chiffrée — opérations, "
    "TVA, régime, déclaration — appelle systématiquement l'outil correspondant plutôt "
    "que de répondre de mémoire, et cite les montants qu'il retourne. Les dates sont "
    "au format JJ/MM/AAAA. Si une information manque pour appeler un outil, demande-la."
)


# --- Cycle de vie : récupération des outils MCP ------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Interroge chaque serveur MCP au démarrage et construit l'agent."""
    client = MultiServerMCPClient(MCP_SERVERS)

    tools: list[BaseTool] = []
    erreurs: dict[str, str] = {}
    # Serveur par serveur, pour qu'un serveur éteint n'empêche pas les autres.
    for serveur in MCP_SERVERS:
        try:
            tools += await client.get_tools(server_name=serveur)
        except Exception as exc:  # noqa: BLE001 - un serveur MCP absent ne doit pas bloquer l'app
            erreurs[serveur] = f"{type(exc).__name__}: {exc}"

    app.state.mcp_client = client
    app.state.mcp_erreurs = erreurs
    app.state.outils = {t.name: t for t in tools}
    app.state.agent = create_agent(
        init_chat_model(MODEL, max_tokens=MAX_TOKENS),
        tools,
        system_prompt=SYSTEM_PROMPT,
        checkpointer=InMemorySaver(),
    )
    yield


app = FastAPI(title="agentic-fisc", version="0.1.0", lifespan=lifespan)


# --- Appel direct d'un outil MCP (sans passer par le modèle) -----------------


def _texte(resultat: object) -> str:
    """Aplatit les blocs de contenu renvoyés par un outil MCP en texte."""
    if isinstance(resultat, list):
        return "".join(b.get("text", "") for b in resultat if isinstance(b, dict))
    return str(resultat)


async def _appeler_outil(nom: str, arguments: dict) -> dict[str, Any]:
    """Invoque un outil MCP par son nom et renvoie sa réponse en JSON.

    Un outil qui renvoie un dict est sérialisé en JSON par MCP : on le restitue
    tel quel. Un outil qui renvoie du texte est encapsulé dans {"resultat": ...}.
    """
    outil = app.state.outils.get(nom)
    if outil is None:
        raise HTTPException(
            status_code=503,
            detail=f"Outil MCP '{nom}' indisponible. Erreurs de connexion : {app.state.mcp_erreurs}",
        )

    texte = _texte(await outil.ainvoke(arguments))
    try:
        charge = json.loads(texte)
    except json.JSONDecodeError:
        return {"resultat": texte}
    return charge if isinstance(charge, dict) else {"resultat": charge}


# --- Modèles de requête ----------------------------------------------------


class OperationCreate(BaseModel):
    """Opération complète à enregistrer — reprend la signature de l'outil MCP `add_operation`.

    Le régime et les montants de TVA sont attendus déjà calculés : les obtenir
    d'abord via GET /operations/regime_prediction et GET /operations/calcul_tva,
    ou laisser POST /agent/chat enchaîner les trois étapes automatiquement.
    """

    operation: str = Field(description="Libellé de l'opération.", examples=["Vente de marchandises"])
    prix_unitaire: float = Field(gt=0, description="Prix unitaire hors taxes.")
    quantite: float = Field(gt=0, description="Quantité facturée.")
    montant_ht: float = Field(gt=0, description="Montant total hors taxes.")
    montant_tva: float = Field(ge=0, description="Montant de TVA (issu de calcul_tva).")
    montant_ttc: float = Field(gt=0, description="Montant TTC (issu de calcul_tva).")
    taux_tva: float = Field(default=20.0, ge=0, description="Taux de TVA en pourcentage.")
    regime: str = Field(description="Régime fiscal (issu de regime_prediction).")
    partenaire: str = Field(description="Nom du partenaire : fournisseur si achat, client si vente.")
    type_operation: Literal["achat", "vente"]
    date_operation: str = Field(description="Date au format JJ/MM/AAAA.", examples=["12/01/2026"])
    facture_id: str = Field(description="Identifiant de la facture.")
    ice: str = Field(description="Identifiant Commun de l'Entreprise du partenaire.")
    raison_sociale: str = Field(description="Raison sociale du partenaire.")


class ChatRequest(BaseModel):
    """Opération à traiter par l'agent : régime → TVA → enregistrement."""

    operation: str = Field(description="Libellé de l'opération.", examples=["Vente de marchandises"])
    prix_unitaire: float = Field(gt=0, description="Prix unitaire hors taxes.")
    quantite: float = Field(gt=0, description="Quantité facturée.")
    partenaire: str = Field(description="Nom du partenaire : fournisseur si achat, client si vente.")
    date_operation: str = Field(description="Date de l'opération au format JJ/MM/AAAA.", examples=["12/01/2026"])
    facture_id: str = Field(description="Identifiant de la facture.")
    type_operation: Literal["achat", "vente"]
    ice: str = Field(description="Identifiant Commun de l'Entreprise du partenaire.")
    raison_sociale: str = Field(description="Raison sociale du partenaire.")

    message: str | None = Field(default=None, description="Consigne libre supplémentaire pour l'agent.")
    thread_id: str | None = Field(default=None, description="Pour poursuivre une conversation existante.")

    def montant_ht(self) -> float:
        """Calculé côté API : le modèle ne doit pas faire l'arithmétique."""
        return round(self.prix_unitaire * self.quantite, 2)

    def en_consigne(self) -> str:
        """Met en forme l'opération et la chaîne d'outils attendue."""
        role = "fournisseur" if self.type_operation == "achat" else "client"
        consigne = f"""Traite l'opération ci-dessous en trois étapes, dans cet ordre, \
une étape par appel d'outil :
1. `regime_prediction` pour déterminer le régime fiscal applicable.
2. `calcul_tva` pour obtenir la TVA et le montant TTC à partir du montant HT.
3. `add_operation` pour enregistrer l'opération, en y reportant le régime de \
l'étape 1 et les montants de l'étape 2.

Opération       : {self.operation}
Type            : {self.type_operation}
Prix unitaire   : {self.prix_unitaire}
Quantité        : {self.quantite}
Montant HT      : {self.montant_ht()} (déjà calculé, à utiliser tel quel)
Partenaire      : {self.partenaire} ({role})
Raison sociale  : {self.raison_sociale}
ICE             : {self.ice}
Facture         : {self.facture_id}
Date            : {self.date_operation}

Termine par un récapitulatif du régime retenu, des montants et de la confirmation \
d'enregistrement."""
        if self.message:
            consigne += f"\n\nConsigne supplémentaire : {self.message}"
        return consigne


# --- /operations -----------------------------------------------------------


@app.get("/operations/regime_prediction")
async def regime_prediction(
    operation: str = Query(..., description="Libellé de l'opération à qualifier."),
) -> dict[str, Any]:
    """Proxy vers l'outil MCP `regime_prediction` (serveur creer-facture)."""
    return await _appeler_outil("regime_prediction", {"operation": operation})


@app.get("/operations/calcul_tva")
async def calcul_tva(
    montant_ht: float = Query(..., description="Montant hors taxes en euros."),
    taux: float = Query(20.0, description="Taux de TVA en pourcentage."),
) -> dict[str, Any]:
    """Proxy vers l'outil MCP `calcul_tva` (serveur creer-facture)."""
    return await _appeler_outil("calcul_tva", {"montant_ht": montant_ht, "taux": taux})


@app.post("/operations/add")
async def add_operation(payload: OperationCreate) -> dict[str, Any]:
    """Proxy vers l'outil MCP `add_operation` (serveur creer-facture)."""
    return await _appeler_outil("add_operation", payload.model_dump())


@app.get("/operations")
async def list_operations(
    date_debut: str = Query(..., description="Date de début au format JJ/MM/AAAA."),
    date_fin: str = Query(..., description="Date de fin au format JJ/MM/AAAA."),
) -> dict[str, Any]:
    """Proxy vers l'outil MCP `lire_operations` (serveur decl-tva)."""
    return await _appeler_outil(
        "lire_operations", {"date_debut": date_debut, "date_fin": date_fin}
    )


# --- /declarations ---------------------------------------------------------


@app.get("/declarations/tva")
async def declaration_tva(
    annee: int = Query(..., description="Année de la déclaration.", examples=[2026]),
    periode: int = Query(
        ...,
        ge=1,
        le=12,
        description="Mois (1-12) si mensuelle, trimestre (1-4) si trimestrielle.",
    ),
    periodicite: Literal["mensuelle", "trimestrielle"] = Query(
        "mensuelle", description="Format de la déclaration."
    ),
) -> dict[str, Any]:
    """Proxy vers l'outil MCP `genere_declaration` (serveur decl-tva)."""
    return await _appeler_outil(
        "genere_declaration",
        {"annee": annee, "periode": periode, "periodicite": periodicite},
    )


# --- /agent ----------------------------------------------------------------


@app.post("/agent/chat")
async def agent_chat(payload: ChatRequest) -> dict[str, Any]:
    """Enchaîne régime → TVA → enregistrement via l'agent, puis renvoie son compte rendu."""
    if not app.state.outils:
        raise HTTPException(
            status_code=503,
            detail=f"Aucun serveur MCP joignable : {app.state.mcp_erreurs}",
        )

    thread_id = payload.thread_id or uuid4().hex
    resultat = await app.state.agent.ainvoke(
        {"messages": [{"role": "user", "content": payload.en_consigne()}]},
        config={"configurable": {"thread_id": thread_id}},
    )

    messages = resultat["messages"]
    reponse = messages[-1].content
    if isinstance(reponse, list):  # blocs de contenu → texte
        reponse = "".join(b.get("text", "") for b in reponse if isinstance(b, dict))

    # Trace des outils réellement appelés, pour vérifier l'ordre de la chaîne.
    outils_appeles = [
        appel["name"] for m in messages for appel in getattr(m, "tool_calls", []) or []
    ]
    return {
        "thread_id": thread_id,
        "reponse": reponse,
        "outils_appeles": outils_appeles,
    }
