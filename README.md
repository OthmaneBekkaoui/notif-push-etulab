# Notifications du planning de commits

Toutes les 5 minutes, GitHub Actions lit le salon `notification-push-etulab`, marque faits
les commits dont le message apparaît dans les embeds, puis mentionne la personne suivante dans `a-toi`.
Rien n'est fait sur etulab.

## Mise en place

1. Sur <https://discord.com/developers/applications>, onglet *Bot* : activer **Message Content Intent**
   et récupérer le token.
2. Donner au bot, dans le salon : *Voir le salon*, *Envoyer des messages*, *Voir les anciens messages*.
3. Créer le dépôt GitHub et y pousser ce dossier.
4. *Settings > Secrets and variables > Actions* : ajouter le secret `DISCORD_TOKEN`.
5. *Actions > notif > Run workflow*. Le premier lancement ne poste rien : il note le point de départ.

La première mention part après le push suivant : prévenir à la main la personne dont c'est le tour.
Chaque membre doit avoir un remote `source` (le dépôt GitHub des commits) dans son clone.

## Essayer sans rien envoyer

    python -m unittest
    python notif.py --dry-run

## À savoir

- Dépôt public : Actions est gratuit. Dépôt privé : 2 000 minutes par mois, épuisées en une semaine
  environ à ce rythme (mettre alors `*/30` dans `.github/workflows/notif.yml`).
- Les exécutions planifiées ont souvent du retard.
- `etat.json` fait foi après le premier lancement. Modifier `planning.csv` ne change plus les commits faits.
- Corriger un commit : éditer `faits` dans `etat.json`.
- Repartir de zéro : mettre à jour `planning.csv`, puis `{"faits": [], "dernier_message": null}` dans `etat.json`.
