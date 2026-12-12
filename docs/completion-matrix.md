# État de livraison

| Exigence | État | Preuve ou limite |
| --- | --- | --- |
| Missions persistantes, graphe, pause, arrêt et extension du plan | Implémenté et testé | SQLite, reprise après ajout de preuve en pause, test d'arrêt pendant une requête |
| Paramètres par agent et analyse structurée | Implémenté avec transport simulé | Groq, local et distant compatibles Chat Completions. Test du contrat HTTP Groq sans compte réel. |
| Orchestration par le modèle | Partiel | Analyse l'objectif et priorise des tâches autorisées déjà créées. Les dépendances et le périmètre restent déterministes. |
| Inventaire d'actifs et services | Partiel | Import d'observations. Champs structurés pour port, protocole, service, version et état. Aucun diagnostic réseau intégré. |
| Vérification, preuves et niveau de confiance | Partiel | Conflits d'état, identifiants de preuve et validation opérateur par source distincte testés. Applicabilité CVE, scores CVSS justifiés et priorisation complète exigent une vérification externe. |
| Mémoires et recherche documentaire | Partiel | Quatre catégories de mémoire persistantes, classement lexical, citations dans Replay. PDF textuels, PPTX, Markdown et texte. Les documents scannés nécessitent une extraction préalable. |
| Gouvernance et autorisations | Implémenté et testé pour la revue hors ligne | Exclusions immuables, motif, expiration, proposition liée à ses paramètres. Le serveur suppose un opérateur local et un stockage de confiance. |
| Exploitation et post-exploitation | Dépend du travail manuel en laboratoire | Les agents examinent les observations importées. L'application ne réalise aucune intrusion, extraction, élévation de privilèges ou action sur la cible. |
| Rapport et audit | Partiel | PDF de synthèse, JSON complet, provenance, décisions, hypothèses et validation. Captures probantes, CVSS évalués, preuves d'impact et dossier académique complet restent à fournir. |
| Interface et supervision | Implémenté et testé | Quatre sections, sélection d'un agent, événements SSE, latence et jetons si retournés par le fournisseur. |
| Ablation mesurée | Implémenté avec calcul testé, aucun résultat fournisseur | CLI sur trois cas synthétiques. Comparaison de quatre variantes, petite taille, pas de validation de l'efficacité en laboratoire. |
| Environnement d'examen et annexes authentiques | Travail manuel | Reconstitution autorisée, preuves d'observation, captures, configuration déployée et registre complet. Aucun artefact de preuve fabriqué. |

## Plan de dossier académique

Le répertoire `submission/` indique où déposer les résultats du laboratoire. Les fiches techniques, le schéma et les instructions figurent dans [la documentation d'architecture](implementation.md). La correspondance avec les quatre documents de cours reste disponible dans [la couverture académique](academic-coverage.md).
