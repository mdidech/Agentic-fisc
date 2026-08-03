"""MCP server 2 — « déclaration TVA ».

Lancer :  uv run python mcp-server2/mcp_server2.py
Endpoint : http://127.0.0.1:8002/mcp  (transport streamable-http)
"""

import os
from calendar import monthrange
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from sqlalchemy import MetaData, Table, create_engine, func, select
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError


BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")


DATABASE_URL = URL.create(
    "mysql+pymysql",
    username=os.getenv("MYSQL_USER", "root"),
    password=os.getenv("MYSQL_PASSWORD", ""),
    host=os.getenv("MYSQL_HOST", "127.0.0.1"),
    port=int(os.getenv("MYSQL_PORT", "3306")),
    database=os.getenv("MYSQL_DATABASE", "assistant_fisc"),
    query={"charset": "utf8mb4"},
)

engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=3600)

_metadata = MetaData()
_operations: Table | None = None

DETAIL_MAX = 200


def _table() -> Table:
    """Reflète la table `operations`, au premier appel seulement.

    La réflexion est différée pour que le serveur démarre même si MySQL est
    indisponible : l'erreur remonte alors dans la réponse de l'outil.
    """
    global _operations
    if _operations is None:
        _operations = Table("operations", _metadata, autoload_with=engine)
    return _operations


def _jour(valeur: str) -> date:
    """Convertit une date JJ/MM/AAAA. Lève ValueError si le format est mauvais."""
    return datetime.strptime(valeur, "%d/%m/%Y").date()


def _nombre(valeur: Decimal | None) -> float:
    """Decimal → float, pour que le résultat soit sérialisable en JSON."""
    return round(float(valeur or 0), 2)


# --- Périodes de déclaration -------------------------------------------------

MOIS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]

# Nombre de périodes dans l'année et nombre de mois couverts par chacune.
PERIODICITES = {"mensuelle": (12, 1), "trimestrielle": (4, 3)}


def _bornes(annee: int, periode: int, periodicite: str) -> tuple[date, date, str]:
    """Bornes et libellé d'une période déclarative.

    Une déclaration porte sur une période légale entière, pas sur un intervalle
    libre : c'est le mois ou le trimestre qui détermine les dates, jamais l'inverse.
    """
    _, mois_par_periode = PERIODICITES[periodicite]

    premier_mois = (periode - 1) * mois_par_periode + 1
    dernier_mois = premier_mois + mois_par_periode - 1

    debut = date(annee, premier_mois, 1)
    fin = date(annee, dernier_mois, monthrange(annee, dernier_mois)[1])

    if periodicite == "mensuelle":
        libelle = f"{MOIS[premier_mois - 1]} {annee}"
    else:
        libelle = f"{periode}er trimestre {annee}" if periode == 1 else f"{periode}e trimestre {annee}"
    return debut, fin, libelle


def _echeance(fin: date) -> date:
    """Dernier jour du mois suivant la période — échéance de télédéclaration.

    Art. 110/111 du CGI : la déclaration est déposée avant l'expiration du mois
    qui suit la période déclarée.
    """
    mois_suivant = fin.month % 12 + 1
    annee_suivante = fin.year + (1 if fin.month == 12 else 0)
    return date(annee_suivante, mois_suivant, monthrange(annee_suivante, mois_suivant)[1])


mcp = FastMCP(
    name="decl-tva",
    instructions=(
        "Outils de déclaration de TVA : lecture des opérations sur une période "
        "et génération de la déclaration correspondante."
    ),
    host="127.0.0.1",
    port=8002,
)


@mcp.tool()
def lire_operations(date_debut: str, date_fin: str) -> dict[str, Any]:
    """Lit les opérations enregistrées entre deux dates, bornes incluses.

    Renvoie le détail des opérations et les totaux par type, ainsi que la TVA
    collectée (ventes), déductible (achats) et nette.

    Args:
        date_debut: Début de la période au format JJ/MM/AAAA.
        date_fin: Fin de la période au format JJ/MM/AAAA.
    """
    try:
        debut, fin = _jour(date_debut), _jour(date_fin)
    except ValueError:
        return {"erreur": "Dates invalides : format attendu JJ/MM/AAAA."}
    if debut > fin:
        return {"erreur": f"Période invalide : {date_debut} est postérieur à {date_fin}."}

    try:
        table = _table()
        periode = table.c.date_operation.between(debut, fin)

        with engine.connect() as connexion:
            # Totaux agrégés côté MySQL : justes même si le détail est tronqué.
            agregats = connexion.execute(
                select(
                    table.c.type_operation,
                    func.count().label("nombre"),
                    func.sum(table.c.montant_ht).label("montant_ht"),
                    func.sum(table.c.montant_tva).label("montant_tva"),
                    func.sum(table.c.montant_ttc).label("montant_ttc"),
                )
                .where(periode)
                .group_by(table.c.type_operation)
            ).all()

            lignes = connexion.execute(
                select(table)
                .where(periode)
                .order_by(table.c.date_operation, table.c.id)
                .limit(DETAIL_MAX)
            ).mappings().all()
    except SQLAlchemyError as exc:
        return {"erreur": f"Lecture impossible : {type(exc).__name__}: {exc}"}

    vide = {"nombre": 0, "montant_ht": 0.0, "montant_tva": 0.0, "montant_ttc": 0.0}
    totaux = {"achat": dict(vide), "vente": dict(vide)}
    for ligne in agregats:
        totaux[ligne.type_operation] = {
            "nombre": ligne.nombre,
            "montant_ht": _nombre(ligne.montant_ht),
            "montant_tva": _nombre(ligne.montant_tva),
            "montant_ttc": _nombre(ligne.montant_ttc),
        }

    tva_collectee = totaux["vente"]["montant_tva"]
    tva_deductible = totaux["achat"]["montant_tva"]
    nombre_total = totaux["achat"]["nombre"] + totaux["vente"]["nombre"]

    return {
        "date_debut": date_debut,
        "date_fin": date_fin,
        "nombre_operations": nombre_total,
        "totaux": totaux,
        "tva_collectee": tva_collectee,
        "tva_deductible": tva_deductible,
        "tva_nette": round(tva_collectee - tva_deductible, 2),
        "detail_tronque": nombre_total > len(lignes),
        "operations": [
            {
                "id": ligne["id"],
                "operation": ligne["operation"],
                "type_operation": ligne["type_operation"],
                "date_operation": ligne["date_operation"].strftime("%d/%m/%Y"),
                "montant_ht": _nombre(ligne["montant_ht"]),
                "taux_tva": _nombre(ligne["taux_tva"]),
                "montant_tva": _nombre(ligne["montant_tva"]),
                "montant_ttc": _nombre(ligne["montant_ttc"]),
                "regime": ligne["regime"],
                "facture_id": ligne["facture_id"],
                "partenaire": ligne["partenaire"],
                "raison_sociale": ligne["raison_sociale"],
                "ice": ligne["ice"],
            }
            for ligne in lignes
        ],
    }


@mcp.tool()
def genere_declaration(annee: int, periode: int, periodicite: str = "mensuelle") -> dict[str, Any]:
    """Génère la déclaration de TVA d'un mois ou d'un trimestre.

    Calcule la TVA collectée sur les ventes, la TVA déductible sur les achats et
    la TVA nette — à payer si elle est positive, crédit reportable sinon. Le
    chiffre d'affaires est ventilé par régime et par taux.

    Args:
        annee: Année de la déclaration (ex. 2026).
        periode: Numéro du mois (1 à 12) si mensuelle, du trimestre (1 à 4) si trimestrielle.
        periodicite: « mensuelle » ou « trimestrielle ».
    """
    if periodicite not in PERIODICITES:
        return {"erreur": f"periodicite '{periodicite}' invalide : « mensuelle » ou « trimestrielle »."}

    nombre_periodes, _ = PERIODICITES[periodicite]
    if not 1 <= periode <= nombre_periodes:
        return {
            "erreur": f"periode {periode} invalide : attendu 1 à {nombre_periodes} "
                      f"pour une déclaration {periodicite}."
        }
    if not 2000 <= annee <= 2100:
        return {"erreur": f"annee {annee} hors des bornes attendues (2000-2100)."}

    debut, fin, libelle = _bornes(annee, periode, periodicite)

    try:
        table = _table()
        with engine.connect() as connexion:
            # Un seul passage : le regroupement par régime et par taux sert à la
            # fois aux totaux et à la ventilation.
            agregats = connexion.execute(
                select(
                    table.c.type_operation,
                    table.c.regime,
                    table.c.taux_tva,
                    func.count().label("nombre"),
                    func.sum(table.c.montant_ht).label("montant_ht"),
                    func.sum(table.c.montant_tva).label("montant_tva"),
                    func.sum(table.c.montant_ttc).label("montant_ttc"),
                )
                .where(table.c.date_operation.between(debut, fin))
                .group_by(table.c.type_operation, table.c.regime, table.c.taux_tva)
                .order_by(table.c.type_operation, table.c.taux_tva.desc())
            ).all()
    except SQLAlchemyError as exc:
        return {"erreur": f"Lecture impossible : {type(exc).__name__}: {exc}"}

    ventilation: dict[str, list[dict[str, Any]]] = {"vente": [], "achat": []}
    cumuls = {
        "vente": {"nombre": 0, "montant_ht": 0.0, "montant_tva": 0.0, "montant_ttc": 0.0},
        "achat": {"nombre": 0, "montant_ht": 0.0, "montant_tva": 0.0, "montant_ttc": 0.0},
    }
    for ligne in agregats:
        detail = {
            "regime": ligne.regime,
            "taux_tva": _nombre(ligne.taux_tva),
            "nombre": ligne.nombre,
            "montant_ht": _nombre(ligne.montant_ht),
            "montant_tva": _nombre(ligne.montant_tva),
        }
        ventilation[ligne.type_operation].append(detail)

        cumul = cumuls[ligne.type_operation]
        cumul["nombre"] += ligne.nombre
        cumul["montant_ht"] += _nombre(ligne.montant_ht)
        cumul["montant_tva"] += _nombre(ligne.montant_tva)
        cumul["montant_ttc"] += _nombre(ligne.montant_ttc)

    tva_collectee = round(cumuls["vente"]["montant_tva"], 2)
    tva_deductible = round(cumuls["achat"]["montant_tva"], 2)
    solde = round(tva_collectee - tva_deductible, 2)

    return {
        "periodicite": periodicite,
        "annee": annee,
        "periode": periode,
        "libelle_periode": libelle,
        "date_debut": debut.strftime("%d/%m/%Y"),
        "date_fin": fin.strftime("%d/%m/%Y"),
        "echeance_depot": _echeance(fin).strftime("%d/%m/%Y"),
        "nombre_operations": cumuls["vente"]["nombre"] + cumuls["achat"]["nombre"],
        "chiffre_affaires": {
            "nombre": cumuls["vente"]["nombre"],
            "montant_ht": round(cumuls["vente"]["montant_ht"], 2),
            "montant_ttc": round(cumuls["vente"]["montant_ttc"], 2),
        },
        "achats": {
            "nombre": cumuls["achat"]["nombre"],
            "montant_ht": round(cumuls["achat"]["montant_ht"], 2),
            "montant_ttc": round(cumuls["achat"]["montant_ttc"], 2),
        },
        "ventilation_ventes": ventilation["vente"],
        "ventilation_achats": ventilation["achat"],
        "tva_collectee": tva_collectee,
        "tva_deductible": tva_deductible,
        # Une TVA nette négative n'est pas un remboursement : c'est un crédit
        # reporté sur la période suivante.
        "tva_nette_a_payer": max(solde, 0.0),
        "credit_tva_reportable": round(-solde, 2) if solde < 0 else 0.0,
        "sens": "à payer" if solde > 0 else ("crédit de TVA" if solde < 0 else "néant"),
    }


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
