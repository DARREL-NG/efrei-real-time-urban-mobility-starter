# Démonstration et preuves de fonctionnement

## Déroulé proposé pour la vidéo (10 min)

| Temps | Séquence | À montrer |
|---|---|---|
| 0:00 – 1:00 | Projet & architecture | README (schéma), `docs/ARCHITECTURE.md` : flux GBFS/Open-Meteo → ETL → PostgreSQL + Cassandra → API → React |
| 1:00 – 2:45 | Dashboard métier | http://localhost:30080 : KPI, carte (couleurs batterie), clic sur un vélo (fiche + historique Cassandra), bouton **« Batterie < 20 % uniquement »**, liste « À recharger », filtres autonomie/disponibilité, période, date de dernière ingestion |
| 2:45 – 4:00 | Tests & qualité | `python -m pytest` (couverture 96 %), SonarQube http://localhost:9000 : couverture ≥ 80 %, duplication 0 %, Quality Gate **Passed**, conditions du gate |
| 4:00 – 5:45 | Jenkins | un `git push` sur `dev` → build déclenché ; stages Checkout → … → Vérification ; tag `<build>-<sha>` ; images sur Docker Hub |
| 5:45 – 7:00 | Kubernetes | `kubectl -n mobility get pods,svc,pvc -o wide` (3 Cassandra sur 3 workers), `scripts/verify.sh`, `kubectl rollout history deployment/backend`, `scripts/rollback.sh` |
| 7:00 – 9:00 | Cassandra | `nodetool status` (3 UN, Owns 100 %), `DESCRIBE KEYSPACE mobility` (RF 3), RF vs CL, `docs/cassandra/results.md` (synthèse 5 scénarios) ; en direct : `kubectl scale sts cassandra --replicas=2` puis CL ALL en échec / QUORUM OK |
| 9:00 – 10:00 | Supervision | Grafana http://localhost:30030 : dashboard « Supervision technique » (nœuds Cassandra prêts, pods, latence API, âge d'ingestion) ; différence avec le dashboard métier |

## Commandes utiles pendant la démo

```bash
kubectl -n mobility get pods -o wide
kubectl -n mobility exec cassandra-0 -- nodetool status mobility
kubectl -n mobility exec cassandra-0 -- cqlsh -e "DESCRIBE KEYSPACE mobility" | head -3
kubectl -n mobility exec cassandra-0 -- cqlsh -e "CONSISTENCY ALL; SELECT * FROM mobility.consistency_test LIMIT 3;"
kubectl -n mobility logs deploy/etl --tail=5
curl -s http://localhost:30080/api/health
curl -s "http://localhost:30080/api/kpis?battery_level=critical"
```

## Captures à joindre au rendu

- [ ] Dashboard (vue complète) et filtre « Batterie < 20 % »
- [ ] Fiche véhicule avec historique Cassandra
- [ ] Exécution Jenkins complète (Stage View) + console du stage Vérification
- [ ] SonarQube : page du projet (couverture, duplication, Quality Gate Passed)
- [ ] Docker Hub : les 3 dépôts et leurs tags
- [ ] `kubectl get pods,svc,pvc -n mobility -o wide`
- [ ] `nodetool status` et extrait de `docs/cassandra/results.md`
- [ ] Grafana : dashboard de supervision ; Prometheus : *Targets* et *Alerts*

## Résultats vérifiés (04–05/12/2026, cluster kind local)

| Élément | Résultat |
|---|---|
| Ingestion réelle | ~5 100 véhicules Dott / snapshot, ~480 critiques, météo Open-Meteo, statut `success` |
| Tests | 116 tests Python (couverture 96 %) + 23 tests Vitest (`src/lib` 100 %) |
| SonarQube | Quality Gate **Passed** — couverture 96,5 %, duplication 0,0 %, 0 bug, 0 vulnérabilité, 1 code smell, notes A |
| Jenkins | image 2.580.3 LTS (Python 3.13, Node 20, Docker CLI, kubectl, sonar-scanner), job et 5 credentials créés par JCasC, accès kind/Docker/SonarQube OK ; tests rejoués dans l'image : OK |
| Kubernetes | 12 pods Running, Cassandra 3/3 sur 3 workers distincts, `scripts/verify.sh` OK |
| Mise à jour / rollback | `dev` → `v2` (rolling update) → rollback `dev` → `v2` par tag : OK |
| Cassandra | 25 opérations sur 5 scénarios, toutes conformes ; lecture obsolète observée en ONE (scénario 5) |
