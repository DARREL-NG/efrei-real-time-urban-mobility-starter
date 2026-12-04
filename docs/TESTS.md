# Tests, couverture et qualité

## Tests automatisés

| Suite | Outil | Contenu |
|---|---|---|
| `tests/etl/test_transform.py` | pytest | conversions batterie/autonomie, seuils, statuts, rejets (id, doublons, coordonnées, dates), météo, agrégats |
| `tests/etl/test_extract.py` | pytest | ré-essais et backoff, abandon, mode dégradé météo / référentiel |
| `tests/etl/test_pipeline.py` | pytest | orchestration success / partial / failed, pannes PostgreSQL et Cassandra, reconnexion paresseuse, métriques |
| `tests/etl/test_storage.py` | pytest | DDL, requêtes de chargement, keyspace RF=3, protection contre l'injection d'identifiants CQL, configuration |
| `tests/api/test_api.py` | pytest + TestClient | tous les endpoints, filtres, 404/422/503, health dégradé, métriques, OpenAPI |
| `tests/api/test_analytics_repository.py` | pytest | KPI, histogrammes (bornes), SQL paramétré, dépôts PostgreSQL / Cassandra simulés |
| `tests/test_*_api.py` | pytest | clients du starter kit |
| `frontend/src/lib/*.test.js` | Vitest | règles de couleur batterie, formats, fraîcheur, filtres → paramètres, client API (erreurs, abort) |

Les bases sont remplacées par des doublures (dépôts en mémoire, faux curseurs/sessions) : les tests sont
rapides, déterministes et exécutables dans Jenkins sans infrastructure.

```bash
python -m pytest                            # 116 tests, rapport coverage.xml + reports/junit.xml
cd frontend && npx vitest run --coverage    # 23 tests, rapport coverage/lcov.info
```

## Couverture

Résultat local (04/12/2026) : **Python 96 %** (lignes + branches), **frontend `src/lib` 100 %**.

### Périmètre exclu de la couverture (déclaré dans `sonar-project.properties`)

| Exclusion | Justification |
|---|---|
| `frontend/src/components/**`, `App.jsx`, `main.jsx` | composants de présentation (rendu Leaflet/Recharts dans le navigateur) ; toute leur logique métier est déléguée à `src/lib`, testée à 100 %. Vérifiés visuellement (captures, démo). |
| `starter/main.py` | programme de démonstration du starter kit, non utilisé par la solution |
| Lignes `# pragma: no cover` | câblage des connexions réelles (pool psycopg, `Cluster` Cassandra, boucle `main`) : vérifiés par le déploiement et les health checks |

Ces fichiers restent **analysés** par SonarQube (bugs, vulnérabilités, code smells, duplications) ;
seule la mesure de couverture les ignore.

## SonarQube et Quality Gate

Configuration : `sonar-project.properties` ; serveur et Quality Gate créés par `scripts/sonar-setup.sh`.

Quality Gate **« Urban Mobility »** associé au projet :

| Métrique | Condition d'échec |
|---|---|
| Couverture (code global) | < 80 % |
| Couverture (nouveau code) | < 80 % |
| Lignes dupliquées (global et nouveau code) | > 3 % |
| Note de fiabilité / sécurité / maintenabilité | pire que A |
| Security hotspots revus (nouveau code) | < 100 % |

Dans Jenkins, le stage **Quality Gate** appelle `waitForQualityGate abortPipeline: true` : un statut
autre que *Passed* arrête le pipeline avant toute construction ou publication d'image. L'analyse porte la
version `projectVersion = <build>-<commit>`, ce qui relie le rapport SonarQube au code analysé.
