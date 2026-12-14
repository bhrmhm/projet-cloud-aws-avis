import json
import urllib.parse
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

s3 = boto3.client("s3")

STATE_KEY = "processed/state.json"
SUMMARY_KEY = "processed/summary.json"


def lire_json(bucket, key):
    objet = s3.get_object(Bucket=bucket, Key=key)
    return json.loads(objet["Body"].read().decode("utf-8"))


def ecrire_json(bucket, key, donnees):
    s3.put_object(
        Bucket=bucket,
        Key=key,
        Body=json.dumps(donnees, ensure_ascii=False, indent=2).encode("utf-8"),
        ContentType="application/json",
    )


def charger_state(bucket):
    try:
        return lire_json(bucket, STATE_KEY)
    except ClientError as erreur:
        if erreur.response["Error"]["Code"] in ("NoSuchKey", "404"):
            return {}
        raise


def extraire_liste(contenu):
    if isinstance(contenu, dict):
        return contenu.get("reviews", [])
    if isinstance(contenu, list):
        return contenu
    return []


def nettoyer(avis):
    identifiant = str(avis.get("id", "")).strip()
    texte = " ".join(str(avis.get("texte") or "").split())
    if not identifiant or not texte:
        return None
    return {
        "id": identifiant,
        "auteur": str(avis.get("auteur", "")),
        "langue": avis.get("langue"),
        "texte": texte,
        "date": avis.get("date"),            # already "YYYY-MM-DD" from the scraper
        "recommande": int(avis.get("note", 0)) == 1,
    }


def calculer_summary(state, fichier):
    avis = list(state.values())
    total = len(avis)
    positifs = sum(1 for a in avis if a["recommande"])
    return {
        "total_avis_uniques": total,
        "avis_positifs": positifs,
        "avis_negatifs": total - positifs,
        "pourcentage_positifs": round(100 * positifs / total, 1) if total else 0,
        "dernier_fichier_traite": fichier,
        "mis_a_jour_le": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
    }


def lambda_handler(event, context):
    for record in event["Records"]:
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])
        avis_lus = 0
        nouveaux = 0
        ignores = 0
        erreurs = []
        total = None

        try:
            liste = extraire_liste(lire_json(bucket, key))
            avis_lus = len(liste)
            state = charger_state(bucket)

            for brut in liste:
                try:
                    propre = nettoyer(brut)
                except (ValueError, TypeError, AttributeError) as e:
                    erreurs.append(f"avis illisible : {e}")
                    continue
                if propre["id"] not in state:
                    state[propre["id"]] = propre
                    nouveaux += 1
                elif propre is None:
                    ignores += 1
                    continue

            if nouveaux > 0:
                ecrire_json(bucket, STATE_KEY, state)
            ecrire_json(bucket, SUMMARY_KEY, calculer_summary(state, key))
            total = len(state)

        except Exception as e:
            erreurs.append(f"{type(e).__name__} : {e}")

        print(json.dumps({
            "fichier": key,
            "avis_lus": avis_lus,
            "nouveaux_avis": nouveaux,
            "avis_ignores": ignores,
            "total_avis_uniques": total,
            "nb_erreurs": len(erreurs),
            "erreurs": erreurs[:10],
            "statut": "OK" if not erreurs else "ERREUR",
        }, ensure_ascii=False))

    return {"statusCode": 200}