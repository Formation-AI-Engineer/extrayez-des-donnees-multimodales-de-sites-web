"""Tableau de bord KPI du pipeline CheckIt.AI (étape 5, livrable L6).

    uv run streamlit run dashboard/app.py

Lit l'entrepôt avec le rôle **lecture seule** ``checkit_reader`` : KPI et alertes calculés par la
tâche ``controle_qualite`` du DAG (``checkit/kpi.py``), métriques des tâches, publications.
Pensé pour un lecteur non technique : chiffres-clés en tête, phrases simples, définitions en bas.
"""

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from PIL import Image
from sqlalchemy import text

from checkit.config import get_settings
from checkit.kpi import NOMS_SOURCES, nom_source, nom_tache
from checkit.load.warehouse import get_engine

st.set_page_config(page_title="CheckIt.AI — santé du pipeline", page_icon="📊", layout="wide")
settings = get_settings()

# Une couleur fixe par source (palette validée daltonisme, clair et sombre) : la couleur suit la
# source, jamais son rang
COULEURS_SOURCES = {"factcheck": "#2a78d6", "globalvoices": "#eb6834", "newsdata": "#1baf7a"}
COULEUR_SERIE = "#2a78d6"
FORMAT_IMAGE = 16 / 9  # vignettes d'exemple recadrées au même format : titres alignés
NOMS_LABELS = {"faux": "Faux", "trompeur": "Trompeur", "vrai": "Vrai",
               "non_verifiable": "Non vérifiable"}


@st.cache_resource
def engine():
    return get_engine("reader")


@st.cache_data(ttl=60)
def requete(sql: str, **params) -> pd.DataFrame:
    with engine().connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)


def pourcentage(x) -> str:
    return "—" if x is None or pd.isna(x) else f"{x:.0%}"


def duree(secondes) -> str:
    if secondes is None or pd.isna(secondes):
        return "—"
    minutes, s = divmod(round(secondes), 60)
    return f"{minutes} min {s:02d} s" if minutes else f"{s} s"


@st.cache_data
def vignette(path: str) -> Image.Image:
    """Image recadrée au centre au format ``FORMAT_IMAGE``."""
    img = Image.open(path)
    largeur, hauteur = img.size
    if largeur / hauteur > FORMAT_IMAGE:
        cible = round(hauteur * FORMAT_IMAGE)
        return img.crop(((largeur - cible) // 2, 0, (largeur + cible) // 2, hauteur))
    cible = round(largeur / FORMAT_IMAGE)
    return img.crop((0, (hauteur - cible) // 2, largeur, (hauteur + cible) // 2))


def date_lot(lot_id: str) -> str:
    return pd.to_datetime(lot_id, format="%Y%m%dT%H%M%SZ").strftime("%d/%m/%Y %H:%M")


# --- données -------------------------------------------------------------------------------
try:
    lots = requete("""
        SELECT l.lot_id, l.date_collecte, l.rapport, k.kpis, k.nb_critiques, k.nb_avertissements
        FROM lots_extraction l LEFT JOIN kpi_lots k USING (lot_id) ORDER BY l.lot_id""")
except Exception as exc:  # noqa: BLE001 — message lisible plutôt qu'une trace
    st.error(f"Entrepôt injoignable : lancer `docker compose up -d` ({exc.__class__.__name__}).")
    st.stop()
if lots.empty:
    st.info("Aucun lot chargé pour l'instant : lancer le DAG `checkit_multimodal_etl`.")
    st.stop()

st.title("📊 Santé du pipeline CheckIt.AI")
st.caption("Collecte automatique d'articles et de vérifications (texte + image) pour entraîner "
           "un détecteur de désinformation. Données mises à jour après chaque exécution.")

choix = st.selectbox("Lot (exécution du pipeline)", lots["lot_id"][::-1],
                     format_func=lambda lot: f"Collecte du {date_lot(lot)}")
lot = lots.set_index("lot_id").loc[choix]
k = lot["kpis"] if isinstance(lot["kpis"], dict) else None
if k is None:
    st.warning("Ce lot n'a pas encore été contrôlé (KPI absents).")
    st.stop()

# --- verdict et chiffres-clés ----------------------------------------------------------------
alertes = requete("SELECT gravite, message FROM alertes WHERE lot_id = :lot "
                  "ORDER BY gravite = 'critique' DESC, alerte_id", lot=choix)
if lot["nb_critiques"]:
    st.error(f"⛔ **Lot à problème** : {int(lot['nb_critiques'])} alerte(s) critique(s). "
             "Les données de ce lot sont incomplètes ou peu fiables.")
elif lot["nb_avertissements"]:
    st.warning(f"⚠️ **Lot exploitable, à surveiller** : {int(lot['nb_avertissements'])} "
               "avertissement(s).")
else:
    st.success("✅ **Lot conforme** : aucune alerte.")

total = requete("SELECT count(*) AS n FROM publications")["n"].iloc[0]
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Publications en base", f"{total:,}".replace(",", " "),
          f"+{k['nouvelles_publications']} nouvelles", delta_color="off")
c2.metric("Données exploitables", pourcentage(k["taux_valides"]),
          help="Part des éléments collectés gardés après contrôle (texte, date, langue, doublons).")
c3.metric("Sources collectées", f"{k['sources_extraites']} / {k['sources_attendues']}")
c4.metric("Images exploitables", pourcentage(k["taux_images_valides"]),
          help="Part des images proposées par les sources qui sont lisibles, assez grandes et "
               "propres à l'article.")
c5.metric("Durée de l'exécution", duree(k["duree_run_s"]))

if not alertes.empty:
    st.subheader("Alertes du lot")
    for a in alertes.itertuples():
        icone, libelle = ("⛔", "Critique") if a.gravite == "critique" else ("⚠️", "À surveiller")
        st.markdown(f"{icone} **{libelle}** — {a.message}")

# --- précision ----------------------------------------------------------------------------
st.header("Qualité des données")
col_g, col_d = st.columns(2)

historique = pd.DataFrame([
    {"Lot": date_lot(r.lot_id), "Indicateur": nom, "Valeur": r.kpis[cle]}
    for r in lots.itertuples() if isinstance(r.kpis, dict)
    for cle, nom in [("taux_valides", "Données exploitables"),
                     ("taux_images_valides", "Images exploitables"),
                     ("couverture_labels", "Publications labellisées")]
    if r.kpis.get(cle) is not None])
fig = px.line(historique, x="Lot", y="Valeur", color="Indicateur", markers=True,
              text=historique["Valeur"].map(pourcentage),
              color_discrete_sequence=list(COULEURS_SOURCES.values()),
              category_orders={"Lot": [date_lot(lot) for lot in lots["lot_id"]]},
              title="Évolution par lot")
fig.update_traces(textposition="top center", line_width=2, marker_size=9)
fig.update_layout(yaxis_tickformat=".0%", yaxis_range=[0, 1.1], yaxis_title=None,
                  xaxis_title=None, legend_title=None, legend_orientation="h")
col_g.plotly_chart(fig, width="stretch")

sources = pd.DataFrame([
    {"Lot": date_lot(r.lot_id), "Source": nom_source(s), "Publications": n}
    for r in lots.itertuples() for s, n in r.rapport["sorties"].items()])
fig = px.bar(sources, x="Lot", y="Publications", color="Source", barmode="group",
             text="Publications", title="Publications gardées par source",
             color_discrete_map={NOMS_SOURCES[s]: c for s, c in COULEURS_SOURCES.items()},
             category_orders={"Source": list(NOMS_SOURCES.values()),
                              "Lot": [date_lot(lot) for lot in lots["lot_id"]]})
fig.update_layout(xaxis_title=None, yaxis_title=None, legend_title=None,
                  legend_orientation="h", bargap=0.3)
col_d.plotly_chart(fig, width="stretch")

col_g, col_d = st.columns(2)
labels = requete("SELECT categorie, count(*) AS n FROM labels GROUP BY 1 ORDER BY 2")
labels["Verdict"] = labels["categorie"].map(NOMS_LABELS)
fig = px.bar(labels, x="n", y="Verdict", orientation="h", text="n",
             title="Verdicts des fact-checkers (toute la base)",
             color_discrete_sequence=[COULEUR_SERIE])
fig.update_layout(xaxis_title="Publications", yaxis_title=None)
col_g.plotly_chart(fig, width="stretch")
col_d.markdown(
    f"**Couverture des labels : {pourcentage(k['couverture_labels'])}** des publications du lot "
    "ont un verdict de fact-checker. Les autres (presse, média citoyen) servent au "
    "pré-entraînement mais pas d'exemples « vrai / faux ».\n\n"
    + (f"**Équilibre** : la classe la moins représentée (souvent « vrai ») pèse "
       f"{pourcentage(k['part_classe_minoritaire'])} des exemples labellisés. Sous "
       f"{pourcentage(settings.kpi_part_classe_min)}, un modèle apprend mal à la reconnaître.\n\n"
       if k["part_classe_minoritaire"] is not None
       else "**Équilibre** : aucun exemple « vrai / faux » dans ce lot.\n\n")
    + f"**Nouveautés** : {pourcentage(k.get('taux_nouveautes'))} des publications du lot "
    "n'avaient jamais été collectées.")

# --- rapidité et fiabilité -------------------------------------------------------------------
st.header("Rapidité et fiabilité")
col_g, col_d = st.columns([3, 2])
durees = pd.DataFrame([(nom_tache(t), s) for t, s in k["durees_taches_s"].items()],
                      columns=["Étape", "Secondes"]).sort_values("Secondes")
if durees.empty:
    col_g.info("Lot chargé hors Airflow : pas de mesure de durée.")
else:
    fig = px.bar(durees, x="Secondes", y="Étape", orientation="h",
                 text=durees["Secondes"].map(duree), title="Durée de chaque étape",
                 color_discrete_sequence=[COULEUR_SERIE])
    fig.update_layout(xaxis_title="Secondes", yaxis_title=None)
    col_g.plotly_chart(fig, width="stretch")

col_d.metric("Étapes réussies", pourcentage(k["taux_succes_taches"]))
if k["taches_en_echec"]:
    col_d.markdown("⛔ **En échec** : " + ", ".join(nom_tache(t)
                                                  for t in k["taches_en_echec"]))
fraicheur = k.get("fraicheur_h") or {}
if fraicheur:
    col_d.markdown("**Âge des publications à la collecte** (médiane)")
    for source, heures in fraicheur.items():
        age = f"{heures:.0f} h" if heures < 72 else f"{heures / 24:.0f} jours"
        col_d.markdown(f"- {nom_source(source)} : {age}")
    col_d.caption("Pour Google Fact Check, c'est l'âge de l'allégation vérifiée : une "
                  "vérification porte souvent sur une rumeur ancienne.")

# --- coût ----------------------------------------------------------------------------------
st.header("Coût et ressources")
c1, c2, c3, c4 = st.columns(4)
requetes = k.get("requetes_http") or {}
c1.metric("Requêtes web du lot", sum(requetes.values()) if requetes else "non mesuré",
          help="Appels aux API et téléchargements d'images, toutes sources (mesuré pour les "
               "exécutions à partir du 15/10/2026).")
credits = k.get("credits_newsdata_jour")
if credits is None:
    c2.metric("Quota NewsData du jour", "non mesuré",
              help="Mesuré pour les exécutions à partir du 15/10/2026.")
else:
    c2.metric("Quota NewsData du jour", f"{credits} / {settings.newsdata_credits_jour}")
    c2.progress(min(credits / settings.newsdata_credits_jour, 1.0))
c3.metric("Taille de la base", f"{k['volume_base_mo']:.0f} Mo")
c4.metric("Images stockées", f"{k['volume_images_mo']:.0f} Mo")
if requetes:
    st.caption("Requêtes par source : " + " · ".join(
        f"{nom_source(s)} {n}" for s, n in requetes.items()))

# --- échantillon multimodal ------------------------------------------------------------------
st.header("Exemples de publications collectées")
st.caption("Texte et image d'une même publication, telle qu'elle sera fournie au modèle. Seules "
           "les images sous licence libre sont conservées.")
exemples = requete("""
    SELECT p.titre, p.source_id, p.date_publication, p.editeur, i.fichier, l.categorie
    FROM publications p JOIN images i USING (publication_id)
    LEFT JOIN labels l USING (publication_id)
    WHERE i.valide AND i.fichier IS NOT NULL
    ORDER BY p.date_publication DESC LIMIT 4""")
for col, ex in zip(st.columns(4), exemples.itertuples(), strict=False):
    image = settings.data_path / Path(ex.fichier)
    if image.exists():
        col.image(vignette(str(image)), width="stretch")
    col.markdown(f"**{ex.titre}**")
    col.caption(f"{nom_source(ex.source_id)} · "
                f"{ex.date_publication:%d/%m/%Y} · "
                f"{NOMS_LABELS.get(ex.categorie, 'sans verdict')}")

# --- définitions ---------------------------------------------------------------------------
with st.expander("Comprendre les indicateurs"):
    st.markdown(f"""
- **Données exploitables** : part des éléments collectés gardés après nettoyage (texte assez
  long, langue gérée, date valide, pas de doublon). Alerte critique sous
  {settings.kpi_taux_valides_min:.0%}.
- **Images exploitables** : parmi les images proposées, celles qui sont lisibles, au bon format,
  assez grandes et propres à l'article (pas un logo). Alerte sous
  {settings.kpi_taux_images_valides_min:.0%}.
- **Sources collectées** : une source manquante rend le lot incomplet (alerte critique).
- **Publications labellisées** : publications dont un fact-checker a évalué la véracité ; ce sont
  les exemples d'apprentissage « vrai / faux ».
- **Durée** : alerte si une étape dure plus de {settings.kpi_duree_facteur_max:g} fois sa durée
  habituelle, avec au moins {settings.kpi_duree_ecart_min_s:.0f} s de plus.
- **Quota NewsData** : l'offre gratuite autorise {settings.newsdata_credits_jour} requêtes par
  jour ; alerte au-delà de {settings.kpi_quota_newsdata_max:.0%}.
- Une **alerte critique** fait aussi échouer l'exécution dans Airflow, pour qu'elle ne passe pas
  inaperçue.
""")
