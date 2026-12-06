# Captures d'écran du rendu (06/12/2026)

| Fichier | Contenu |
|---|---|
| `01-dashboard.png` | Dashboard métier déployé sur le VPS (http://209.38.104.1:30080) |
| `02-dashboard-batterie-critique.png` | Filtre « Batterie < 20 % uniquement » |
| `03-fiche-vehicule-historique.png` | Sélection d'un véhicule critique depuis la liste « À recharger » |
| `04-jenkins-stage-view.png` | Jenkins : Stage View (builds #2 et #3 réussis ; #3 a déployé sur le VPS) |
| `05-jenkins-build-3-console-verification.png` | Console du build #3 : déploiement VPS, images `3-54ff900`, Vérification OK |
| `05-jenkins-build-2-console-verification.png` | Console du build #2 : stage Vérification OK |
| `06-sonarqube-projet.png` | SonarQube : Quality Gate Passed, couverture 96,4 %, duplication 0 % |
| `07-sonarqube-quality-gate.png` | Conditions du Quality Gate « Urban Mobility » |
| `08-dockerhub-depots.png` | Docker Hub : les 3 dépôts `darrelng/urban-mobility-*` |
| `09-dockerhub-tags-backend.png` | Tags versionnés `<build>-<sha>` + `latest` |
| `10-grafana-supervision.png` | Grafana (VPS, port 30030) : API/ETL/PostgreSQL/Cassandra UP, 3 nœuds Cassandra prêts, 0 pod non prêt, latence, ETL |
| `11-prometheus-targets.png` | Prometheus (VPS, port 30090) : toutes les cibles UP (cAdvisor, kube-state-metrics, ETL, API) |
| `12-prometheus-alerts.png` | Règles d'alerte Prometheus |
| `15-kubectl-vps.png` / `.txt` | VPS DigitalOcean (K3s) : nœud, deployments, StatefulSets, pods, services, PVC |
| `16-dashboard-vps.png` | Dashboard servi par le VPS |
