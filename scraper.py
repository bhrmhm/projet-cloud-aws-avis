import boto3, json
from datetime import datetime, timezone
import requests
import time

APPID = "3059520"             # appid of the F1 game (number in the Steam URL /app/<appid>/)
BUCKET = "projet-cloud-avis-2026"
MAX_AVIS = 100               # how many reviews per collection
UPLOAD = False                # set to False on your laptop
URL = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/"
LANGUES = ["english", "french"]

def convertir(r):
    """Steam review -> common format."""
    return {
        "id": r["recommendationid"],
        "auteur": r["author"]["steamid"],
        "date": datetime.fromtimestamp(r["timestamp_created"], timezone.utc).strftime("%Y-%m-%d"),
        "note": 1 if r["voted_up"] else 0,
        "texte": r["review"],
    }

def collecter():
    """collects reviews """
    avis, cursor, essais = [], "*", 0
    while len(avis) < MAX_AVIS:
        entree = {
            "appid": int(APPID),
            "filter": 1,  # recent
            "languages": LANGUES,
            "review_type": 0,  # all
            "purchase_type": 1,  # all
            "num_per_page": 100,
            "cursor": cursor,
        }
        rep = requests.get(URL, params={"input_json": json.dumps(entree)}, timeout=15)
        if rep.status_code == 429:  # rate limited: wait and retry
            essais += 1
            if essais > 5:
                raise SystemExit("Too many 429 errors, try again later")
            time.sleep(int(rep.headers.get("Retry-After", 30)))
            continue
        rep.raise_for_status()

        data = rep.json()["response"]
        reviews = data.get("reviews", [])

        if not reviews:
            break                      # no more reviews
        avis.extend(convertir(r) for r in reviews)

        nouveau_cursor = data.get("cursor")
        if not nouveau_cursor or nouveau_cursor == cursor:
            break
        cursor = nouveau_cursor        # requests encodes it in the URL for us
        time.sleep(1.5)                # don't spam Steam

    print("total matching on Steam:", data.get("total_matching"))
    return avis[:MAX_AVIS]



def envoyer_vers_s3(avis, nom_fichier, bucket):
    s3 = boto3.client("s3")  # no keys needed: the EC2 role provides credentials
    s3.put_object(
        Bucket=bucket,
        Key=f"raw/{nom_fichier}",
        Body=json.dumps(avis),
    )


def sauvegarder(avis):
    nom = f"reviews_{datetime.now().strftime('%Y-%m-%d_%H%M%S')}.json"
    with open(nom, "w", encoding="utf-8") as f:
        json.dump(avis, f, ensure_ascii=False)
    return nom


#Don't need if we use envoyer_vers_s3
def upload_vers_s3(nom_fichier):
    s3 = boto3.client("s3")            # credentials come from the EC2 role
    s3.upload_file(nom_fichier, BUCKET, f"raw/{nom_fichier}")


if __name__ == "__main__":
    avis = collecter()
    print(f"{len(avis)} reviews collected")
    nom = sauvegarder(avis)
    print(f"saved locally: {nom}")
    if UPLOAD:
        upload_vers_s3(nom)
        print(f"uploaded to s3://{BUCKET}/raw/{nom}")