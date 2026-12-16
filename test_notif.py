import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import notif

PLANNING = [
    {"N°": "1", "Membre": "Josua", "Message": "feat(a): supprimer une vidéo qui n'est plus là", "ID commit": "aaaaaaa", "Fait": "No"},
    {"N°": "2", "Membre": "Saban", "Message": "fix(b): corriger le_calcul", "ID commit": "bbbbbbb", "Fait": "No"},
    {"N°": "3", "Membre": "Jawad", "Message": "docs(c): écrire la notice", "ID commit": "ccccccc", "Fait": "No"},
]


def push(description="", id_auteur="webhook", ident="10", **embed):
    return {"id": ident, "author": {"id": id_auteur},
            "embeds": [{"description": description, **embed}]}


class Correspondance(unittest.TestCase):
    def trouver(self, message, faits=()):
        return notif.trouver_commits([message], PLANNING, set(faits), "bot")

    def test_format_gitlab(self):
        texte = ("SABAN can pushed to branch main of projet\n"
                 "[1a2b3c4](https://exemple/c): fix(b): corriger le\\_calcul - Saban")
        self.assertEqual(self.trouver(push(texte)), [2])

    def test_titre_champs_et_apostrophe_typographique(self):
        message = push(title="feat(a): supprimer une vidéo qui n’est plus là",
                       fields=[{"name": "x", "value": "abc: docs(c): écrire la notice - J"}])
        self.assertEqual(self.trouver(message), [1, 3])

    def test_apostrophe_html(self):
        self.assertEqual(self.trouver(push("x: feat(a): supprimer une vidéo qui n&#39;est plus là")), [1])

    def test_ignore_bot_sans_embed_et_deja_fait(self):
        texte = "fix(b): corriger le_calcul"
        self.assertEqual(self.trouver(push(texte, id_auteur="bot")), [])
        self.assertEqual(self.trouver({"author": {"id": "x"}, "content": texte, "embeds": []}), [])
        self.assertEqual(self.trouver(push(texte), faits=[2]), [])

    def test_annonce(self):
        texte = notif.annonce(PLANNING, {1})
        self.assertEqual(texte, f"<@{notif.MEMBRES['Saban']}>, c'est à toi : commit n°2")
        self.assertEqual(notif.annonce(PLANNING, {1, 2, 3}), notif.FIN)


class Execution(unittest.TestCase):
    """Exécution complète avec une fausse API Discord."""

    def lancer(self, etat, messages, dry_run=False):
        envois = []

        def fausse_api(methode, chemin, corps=None):
            if methode == "POST":
                self.assertEqual(chemin, f"/channels/{notif.SALON_PING}/messages")
                envois.append(corps["content"])
                return {}
            if chemin == "/users/@me":
                return {"id": "bot"}
            return messages

        with tempfile.TemporaryDirectory() as dossier:
            fichier = Path(dossier) / "etat.json"
            fichier.write_text(json.dumps(etat), encoding="utf-8")
            with mock.patch.multiple(notif, ETAT=fichier, api=fausse_api,
                                     lire_planning=lambda: PLANNING), \
                 mock.patch.dict(os.environ, {"DISCORD_TOKEN": "faux"}), \
                 mock.patch("builtins.print"):
                notif.executer(dry_run)
            return envois, json.loads(fichier.read_text(encoding="utf-8"))

    def test_plusieurs_commits_un_seul_ping(self):
        messages = [push("fix(b): corriger le_calcul", ident="12"),
                    push("feat(a): supprimer une vidéo qui n'est plus là", ident="11")]
        envois, etat = self.lancer({"faits": [], "dernier_message": "10"}, messages)
        self.assertEqual(len(envois), 1)
        self.assertIn("commit n°3", envois[0])
        self.assertEqual(etat, {"faits": [1, 2], "dernier_message": "12"})

    def test_dry_run_n_envoie_et_n_ecrit_rien(self):
        initial = {"faits": [], "dernier_message": "10"}
        envois, etat = self.lancer(initial, [push("fix(b): corriger le_calcul", ident="11")], dry_run=True)
        self.assertEqual((envois, etat), ([], initial))

    def test_premiere_execution_sans_retraiter_l_historique(self):
        envois, etat = self.lancer({"faits": [], "dernier_message": None},
                                   [push("fix(b): corriger le_calcul", ident="99")])
        self.assertEqual(envois, [])
        self.assertEqual(etat, {"faits": [], "dernier_message": "99"})


class VraiPlanning(unittest.TestCase):
    def test_chaque_message_ne_designe_qu_un_commit(self):
        planning = notif.lire_planning()
        self.assertEqual(len(planning), 199)
        for ligne in planning:
            self.assertIn(ligne["Membre"].strip(), notif.MEMBRES)
            message = push(f"abc1234: {ligne['Message']} - Auteur")
            self.assertEqual(notif.trouver_commits([message], planning, set()), [int(ligne["N°"])])


if __name__ == "__main__":
    unittest.main()
