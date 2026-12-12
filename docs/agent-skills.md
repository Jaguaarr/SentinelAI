# Modifier les compétences de SentinelAI

## Où se trouvent les composants

| Couche | Dossier |
| --- | --- |
| Présentation | `presentation/api/` et `presentation/web/` |
| Application | `application/` orchestre la mission et résout les réglages des agents |
| Agents | `agents/<rôle>/` contient `agent.py`, `config.yaml`, `prompt.md` et `skills/` |
| Contrats | `core/` contient les schémas, le contrat de compétence, le contexte et le graphe |
| Infrastructure | `infrastructure/` contient les fournisseurs LLM, la mémoire, SQLite, le PDF et la validation des sorties de compétences |
| Sécurité | `security/` contient les exclusions, les autorisations, les décisions et l'audit |

Le namespace `sentinel/` conserve la compatibilité avec les anciens imports et contient encore les services d'analyse, de vérification, d'indexation et d'évaluation. Le schéma SQLite et les identifiants des sept agents sont conservés.

## Changer une compétence existante

1. Ouvrir le dossier `agents/<rôle>/skills/<compétence>/`.
2. Modifier la fonction de revue. Elle reçoit un tuple de preuves déjà importées et renvoie un objet sérialisable en JSON.
3. Dans le `config.yaml` de l'agent, réordonner les noms ou retirer ceux qui ne sont plus nécessaires. Conserver au moins une compétence déclarée dans `agent.py`.
4. Redémarrer `python run.py`. Contrôler la configuration dans **Agents** et les résultats dans **Results**. Une ancienne décision conserve les résultats enregistrés au moment de son exécution.

Pour ajouter une compétence, définir une instance de `Skill` dans un nouveau module, l'importer dans le `agent.py` du rôle et ajouter son nom à la liste YAML. Le YAML active uniquement les compétences enregistrées en Python. Les modules Python sont du code de confiance maintenu localement.

Les options enregistrées depuis l'interface sont prioritaires sur `config.yaml` et `prompt.md`. Après avoir redémarré, utiliser **Restore file defaults** pour effacer le réglage enregistré et relire les valeurs du fichier. Cette action ne modifie pas le plan ou l'historique des décisions.

## Exemples de données Linux importées

- Le rôle `scanning_enumeration` analyse dans un enregistrement `service` les lignes d'une sortie Linux `ss -ltn` déjà collectée. Il conserve l'identifiant de la preuve et distingue un socket d'écoute local de la joignabilité réseau, qui reste inconnue.
- Le rôle `vulnerability_assessment` extrait dans un enregistrement `configuration` les champs descriptifs de `os-release`. Le texte est lu comme une donnée. Les substitutions et les instructions qu'il peut contenir ne sont jamais évaluées.

Le système appelle le code des compétences de revue en lecture seule. Les tâches d'impact continuent à exiger une décision humaine. L'application ne fournit pas aux agents de terminal, de SSH, d'exécution de commandes ou de modification de machines.
