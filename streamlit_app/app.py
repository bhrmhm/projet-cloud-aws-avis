import json
import os

import boto3
import pandas as pd
import streamlit as st

BUCKET = os.environ.get("BUCKET", "projet-cloud-avis-2026")
SUMMARY_KEY = "processed/summary.json"
STATE_KEY = "processed/state.json"

s3 = boto3.client("s3", region_name="eu-north-1")

st.set_page_config(page_title="Avis Steam - F1 25", page_icon="📊", layout="wide")
st.title("📊 Analyse des avis consommateurs : F1 25 (Steam)")


def lire_json(key):
    obj = s3.get_object(Bucket=BUCKET, Key=key)
    return json.loads(obj["Body"].read())


if st.button("🔄 Rafraîchir"):
    st.rerun()

try:
    summary = lire_json(SUMMARY_KEY)
    state = lire_json(STATE_KEY)
except Exception as e:
    st.error(f"Impossible de lire les résultats dans s3://{BUCKET}/processed/ : {e}")
    st.info("Lance d'abord une collecte (le scraper dépose un fichier dans raw/).")
    st.stop()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Avis uniques", summary.get("total_avis_uniques", len(state)))
c2.metric("Avis positifs", summary.get("avis_positifs", "-"))
c3.metric("Avis négatifs", summary.get("avis_negatifs", "-"))
c4.metric("% positifs", f"{summary.get('pourcentage_positifs', 0)} %")

st.caption(
    f"Dernier fichier traité : {summary.get('dernier_fichier_traite', '-')} "
    f"· mis à jour le {summary.get('mis_a_jour_le', '-')}"
)

df = pd.DataFrame(state.values())
if df.empty:
    st.warning("Aucun avis pour l'instant.")
    st.stop()

df["date"] = pd.to_datetime(df["date"], errors="coerce")
df["avis"] = df["recommande"].map({True: "👍 Recommandé", False: "👎 Non recommandé"})

g1, g2, g3 = st.columns(3)
with g1:
    st.subheader("Recommandé / non recommandé")
    st.bar_chart(df["avis"].value_counts())
with g2:
    st.subheader("Avis par langue")
    st.bar_chart(df["langue"].fillna("inconnue").value_counts())
with g3:
    st.subheader("Avis par mois")
    par_mois = df.dropna(subset=["date"]).set_index("date").resample("MS").size()
    st.line_chart(par_mois)

st.subheader("Les avis")
f1, f2 = st.columns(2)
choix = f1.multiselect("Type d'avis", sorted(df["avis"].unique()), default=sorted(df["avis"].unique()))
langues = sorted(df["langue"].fillna("inconnue").unique())
choix_langue = f2.multiselect("Langue", langues, default=langues)
recherche = st.text_input("Rechercher un mot dans les avis")

vue = df[df["avis"].isin(choix)]
vue = vue[vue["langue"].fillna("inconnue").isin(choix_langue)]
if recherche:
    vue = vue[vue["texte"].fillna("").str.contains(recherche, case=False)]

st.write(f"{len(vue)} avis affichés")
st.dataframe(
    vue.sort_values("date", ascending=False)[["date", "langue", "avis", "texte"]],
    use_container_width=True,
    hide_index=True,
)
