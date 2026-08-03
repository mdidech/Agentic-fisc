"""MCP server 1 — « créer facture ».

Lancer :  uv run python mcp-server1/mcp_server1.py
Endpoint : http://127.0.0.1:8001/mcp  (transport streamable-http)
"""

import json
import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import joblib
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Enum,
    Numeric,
    String,
    create_engine,
    func,
)
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "model" / "regime_clf.joblib"
REFERENTIEL_PATH = BASE_DIR / "referentiel" / "regles_tva.json"

load_dotenv(BASE_DIR / ".env")

model=joblib.load(MODEL_PATH)
referentiel = json.loads(REFERENTIEL_PATH.read_text(encoding="utf-8"))


DATABASE_URL = URL.create(
    "mysql+pymysql",
    username=os.getenv("MYSQL_USER", "root"),
    password=os.getenv("MYSQL_PASSWORD", ""),
    host=os.getenv("MYSQL_HOST", "127.0.0.1"),
    port=int(os.getenv("MYSQL_PORT", "3306")),
    database=os.getenv("MYSQL_DATABASE", "assistant_fisc"),
    query={"charset": "utf8mb4"},
)

# pool_pre_ping : le serveur MCP peut rester inactif plus longtemps que le
# `wait_timeout` de MySQL, la connexion est testée avant réutilisation.
engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=3600)
Session = sessionmaker(engine)


class Base(DeclarativeBase):
    pass


class Operation(Base):
    """Une ligne d'opération facturée. Montants en Numeric : pas d'arrondi flottant."""

    __tablename__ = "operations"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)

    operation: Mapped[str] = mapped_column(String(255))
    type_operation: Mapped[str] = mapped_column(Enum("achat", "vente", name="type_operation"))
    date_operation: Mapped[date] = mapped_column(Date, index=True)  # lire_operations filtre dessus

    prix_unitaire: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    quantite: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    montant_ht: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    taux_tva: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("20.00"))
    montant_tva: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    montant_ttc: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    regime: Mapped[str] = mapped_column(String(32))  # TAUX_20 | TAUX_10 | EXO_91 | EXO_92

    facture_id: Mapped[str] = mapped_column(String(64), index=True)
    partenaire: Mapped[str] = mapped_column(String(255))  # fournisseur si achat, client si vente
    raison_sociale: Mapped[str] = mapped_column(String(255))
    ice: Mapped[str] = mapped_column(String(15))

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


def _dec(valeur: float) -> Decimal:
    """Convertit un float en Decimal sans traîner l'imprécision binaire (0.1 → 0.1)."""
    return Decimal(str(valeur))


mcp = FastMCP(
    name="creer-facture",
    instructions=(
        "Outils de facturation fiscale : enregistrement d'opérations en base, "
        "prédiction du régime fiscal et calcul de TVA."
    ),
    host="127.0.0.1",
    port=8001,
)


@mcp.tool()
def add_operation(
    operation: str,
    prix_unitaire: float,
    quantite: float,
    montant_ht: float,
    montant_tva: float,
    montant_ttc: float,
    taux_tva: float,
    regime: str,
    partenaire: str,
    type_operation: str,
    date_operation: str,
    facture_id: str,
    ice: str,
    raison_sociale: str,
) -> str:
    """Enregistre une opération de facturation en base de données.

    À appeler en dernier, une fois le régime déterminé par `regime_prediction`
    et les montants obtenus via `calcul_tva`.

    Args:
        operation: Libellé de l'opération (ex. « vente de marchandises »).
        prix_unitaire: Prix unitaire hors taxes.
        quantite: Quantité facturée.
        montant_ht: Montant total hors taxes (prix unitaire × quantité).
        montant_tva: Montant de TVA, tel que retourné par `calcul_tva`.
        montant_ttc: Montant toutes taxes comprises, tel que retourné par `calcul_tva`.
        taux_tva: Taux de TVA appliqué, en pourcentage.
        regime: Régime fiscal, tel que retourné par `regime_prediction`.
        partenaire: Nom du partenaire — fournisseur si achat, client si vente.
        type_operation: « achat » ou « vente ».
        date_operation: Date de l'opération au format JJ/MM/AAAA.
        facture_id: Identifiant de la facture.
        ice: Identifiant Commun de l'Entreprise du partenaire.
        raison_sociale: Raison sociale du partenaire.
    """
    # Validations avant d'ouvrir la connexion : le modèle lit le message d'erreur
    # renvoyé et peut corriger son appel.
    if type_operation not in ("achat", "vente"):
        return f"Échec : type_operation '{type_operation}' invalide, attendu « achat » ou « vente »."
    try:
        date_sql = datetime.strptime(date_operation, "%d/%m/%Y").date()
    except ValueError:
        return f"Échec : date_operation '{date_operation}' invalide, format attendu JJ/MM/AAAA."

    ligne = Operation(
        operation=operation,
        type_operation=type_operation,
        date_operation=date_sql,
        prix_unitaire=_dec(prix_unitaire),
        quantite=_dec(quantite),
        montant_ht=_dec(montant_ht),
        taux_tva=_dec(taux_tva),
        montant_tva=_dec(montant_tva),
        montant_ttc=_dec(montant_ttc),
        regime=regime,
        facture_id=facture_id,
        partenaire=partenaire,
        raison_sociale=raison_sociale,
        ice=ice,
    )

    try:
        with Session() as session:
            session.add(ligne)
            session.commit()
            operation_id = ligne.id
    except SQLAlchemyError as exc:
        return f"Échec de l'enregistrement en base : {type(exc).__name__}: {exc}"

    return (
        f"Opération '{operation}' ({type_operation}) enregistrée en base (id {operation_id}) "
        f"sous la facture {facture_id} : {quantite} × {prix_unitaire} = {montant_ht} HT, "
        f"TVA {taux_tva} % ({montant_tva}), total {montant_ttc} TTC. "
        f"Partenaire : {raison_sociale} [{partenaire}, ICE {ice}], régime {regime}, "
        f"date {date_operation}."
    )


@mcp.tool()
def regime_prediction(operation: str) -> dict[str, Any]:
    """Prédit le régime fiscal applicable à une opération.

    Args:
        operation: Libellé de l'opération à qualifier.
    """
    ref = referentiel["regimes"]

    proba = model.predict_proba([operation])[0]
    classes = list(model.classes_)
    ranking = sorted(zip(classes, proba), key=lambda x: x[1], reverse=True)

    regime, confiance = ranking[0]
    regle = ref[regime]

    return {
        "libelle": operation,
        "regime": regime,
        "confiance": round(float(confiance), 4),
        "article_cgi": regle["article"],
        "taux": regle["taux"],
        "droit_a_deduction": regle["droit_a_deduction"],
        "mention_facture": regle["mention_facture"],
        "regime_libelle": regle["libelle"],
        "top3": [{"regime": c, "proba": round(float(p), 4)} for c, p in ranking[:3]],
    }


@mcp.tool()
def calcul_tva(montant_ht: float, taux: float = 20.0) -> dict[str, Any]:
    """Calcule la TVA et le montant TTC à partir d'un montant hors taxes.

    Args:
        montant_ht: Montant hors taxes en dirhams.
        taux: Taux de TVA en pourcentage.
    """
    tva = montant_ht * taux / 100
    ttc = montant_ht + tva
    return {
        "montant_ht": montant_ht,
        "taux": taux,
        "montant_tva": tva,
        "montant_ttc": ttc
    }


if __name__ == "__main__":
    # Crée la table si elle manque. Un échec ici (base absente, droits manquants)
    # ne doit pas empêcher regime_prediction et calcul_tva de répondre.
    try:
        Base.metadata.create_all(engine)
    except SQLAlchemyError as exc:
        print(f"[avertissement] table 'operations' non créée : {type(exc).__name__}: {exc}")

    mcp.run(transport="streamable-http")
