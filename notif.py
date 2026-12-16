"""Lit les notifications de push dans Discord et mentionne la personne suivante."""
import argparse
import csv
import html
import json
import os
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

API = "https://discord.com/api/v10"
SALON = "1578041114160791723"
USER_AGENT = "DiscordBot (https://github.com, 1.0) notif-planning"
DOSSIER = Path(__file__).resolve().parent
PLANNING = DOSSIER / "planning.csv"
ETAT = DOSSIER / "etat.json"
FIN = "Tous les commits du planning sont faits"
MEMBRES = {
    "Othmane": "762425537532395560",
    "Saban": "656541916640575527",
    "Josua": "899380279871934486",
    "Jawad": "369441531003797504",
}


def lire_token():
    token = os.environ.get("DISCORD_TOKEN", "").strip()
    # Un espace au milieu ferait afficher l'en-tête, donc le token, dans la trace d'erreur.
    if len(token.split()) > 1:
        sys.exit("DISCORD_TOKEN contient des espaces ou des retours à la ligne.")
    return token


def api(methode, chemin, corps=None):
    """Appelle l'API Discord. Réessaie sur 429, et sur erreur serveur ou réseau pour les GET."""
    requete = urllib.request.Request(
        API + chemin,
        data=None if corps is None else json.dumps(corps).encode("utf-8"),
        method=methode,
        headers={
            "Authorization": "Bot " + lire_token(),
            "User-Agent": USER_AGENT,
            "Content-Type": "application/json",
        },
    )
    for essai in range(1, 6):
        try:
            with urllib.request.urlopen(requete, timeout=30) as reponse:
                return json.load(reponse)
        except urllib.error.HTTPError as erreur:
            detail = erreur.read().decode("utf-8", "replace")
            if erreur.code == 429 and essai < 5:
                try:
                    attente = float(json.loads(detail)["retry_after"])
                except (ValueError, KeyError, TypeError):
                    attente = float(erreur.headers.get("Retry-After") or 5)
            # Un POST n'est pas rejoué sur 5xx : le message a pu partir quand même.
            elif erreur.code >= 500 and methode == "GET" and essai < 5:
                attente = 2 ** essai
            else:
                sys.exit(f"Erreur Discord {erreur.code} sur {methode} {chemin} : {detail[:300]}")
        except (urllib.error.URLError, TimeoutError) as erreur:
            if methode != "GET" or essai == 5:
                sys.exit(f"Erreur réseau sur {methode} {chemin} : {erreur}")
            attente = 2 ** essai
        time.sleep(attente + 0.5)


def lire_planning(chemin=PLANNING):
    with open(chemin, encoding="utf-8-sig", newline="") as fichier:
        lignes = [l for l in csv.DictReader(fichier) if (l["N°"] or "").strip()]
    return sorted(lignes, key=lambda l: int(l["N°"]))


def normaliser(texte):
    """Efface les différences d'apostrophes, d'échappement, d'espaces et d'Unicode."""
    texte = unicodedata.normalize("NFC", html.unescape(texte))
    texte = texte.replace("\\", "").replace("’", "'")
    return " ".join(texte.split())


def texte_embeds(message):
    morceaux = []
    for embed in message.get("embeds", []):
        morceaux += [embed.get("title", ""), embed.get("description", "")]
        for champ in embed.get("fields", []):
            morceaux += [champ.get("name", ""), champ.get("value", "")]
    return normaliser("\n".join(morceaux))


def trouver_commits(messages, planning, faits, id_bot=None):
    """Numéros non faits dont le message apparaît dans un des embeds."""
    trouves = set()
    for message in messages:
        if message.get("author", {}).get("id") == id_bot or not message.get("embeds"):
            continue
        texte = texte_embeds(message)
        for ligne in planning:
            numero = int(ligne["N°"])
            if numero not in faits and normaliser(ligne["Message"]) in texte:
                trouves.add(numero)
    return sorted(trouves)


def annonce(planning, faits):
    """Message à poster : le prochain commit non fait, ou la fin du planning."""
    ligne = next((l for l in planning if int(l["N°"]) not in faits), None)
    if ligne is None:
        return FIN
    return (
        f"<@{MEMBRES[ligne['Membre'].strip()]}>, à toi : commit n°{int(ligne['N°'])} `{ligne['Message']}`\n"
        "```bash\n"
        f"ID={ligne['ID commit'].strip()[-7:]}\n"
        "git pull --ff-only &&\n"
        "git fetch source &&\n"
        "git cherry-pick $ID &&\n"
        "git commit --amend --reset-author --no-edit &&\n"
        "git --no-pager log -2 --format='%an | %ad | %s'\n"
        "```\n"
        "Vérifie ton nom et le message, puis `git push`."
    )


def poster(contenu):
    mentions = [i for i in MEMBRES.values() if f"<@{i}>" in contenu]
    api("POST", f"/channels/{SALON}/messages",
        {"content": contenu, "allowed_mentions": {"parse": [], "users": mentions}})


def nouveaux_messages(apres):
    """Tous les messages postérieurs à `apres`, du plus ancien au plus récent."""
    messages = []
    while True:
        page = api("GET", f"/channels/{SALON}/messages?after={apres}&limit=100")
        page.sort(key=lambda m: int(m["id"]))
        messages += page
        if len(page) < 100:
            return messages
        apres = page[-1]["id"]


def sauver(etat):
    ETAT.write_text(json.dumps(etat, indent=2) + "\n", encoding="utf-8")


def executer(dry_run=False):
    planning = lire_planning()
    etat = json.loads(ETAT.read_text(encoding="utf-8")) if ETAT.exists() else {}
    depart = etat.get("dernier_message")

    if not lire_token():
        if not dry_run:
            sys.exit("Le secret DISCORD_TOKEN est absent.")
        faits = set(etat.get("faits", []))
        print(f"[dry-run sans token, Discord non lu] {len(faits)} commits faits. "
              "Prochaine annonce possible :\n")
        print(annonce(planning, faits))
        return

    if depart is None:
        dernier = api("GET", f"/channels/{SALON}/messages?limit=1")
        etat = {
            "faits": [int(l["N°"]) for l in planning if l["Fait"].strip() == "Yes"],
            "dernier_message": dernier[0]["id"] if dernier else "0",
        }
        if dry_run:
            print("[dry-run] État qui serait initialisé :", json.dumps(etat))
        else:
            sauver(etat)
            print(f"État initialisé : {len(etat['faits'])} commits déjà faits.")
        return

    messages = nouveaux_messages(depart)
    if not messages:
        print("Aucun nouveau message.")
        return

    id_bot = api("GET", "/users/@me")["id"]
    faits = set(etat["faits"])
    trouves = trouver_commits(messages, planning, faits, id_bot)
    faits.update(trouves)
    avec_embed = sum(1 for m in messages if m.get("embeds"))
    print(f"{len(messages)} nouveau(x) message(s), dont {avec_embed} avec embed.")
    print("Commits reconnus :", ", ".join(map(str, trouves)) or "aucun")

    if dry_run:
        if trouves:
            print("[dry-run] Message qui serait posté :\n" + annonce(planning, faits))
        return

    # L'état n'est sauvé qu'après l'envoi : un échec sera repris à la prochaine exécution.
    if trouves:
        poster(annonce(planning, faits))
    sauver({"faits": sorted(faits), "dernier_message": messages[-1]["id"]})


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parseur = argparse.ArgumentParser(description=__doc__)
    parseur.add_argument("--dry-run", action="store_true",
                         help="affiche ce qui serait fait, sans rien envoyer ni écrire")
    executer(parseur.parse_args().dry_run)
