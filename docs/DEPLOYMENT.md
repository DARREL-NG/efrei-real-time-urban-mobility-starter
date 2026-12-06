# Déploiement Kubernetes

## Cible

- **Local (réalisé)** : cluster [kind](https://kind.sigs.k8s.io/) `mobility` — 1 control-plane + 3 workers
  (`k8s/kind-config.yaml`), créé par `scripts/kind-up.sh`.
- **VPS / cloud (exigé par le cahier des charges §5.7)** : la même procédure s'applique à un cluster
  K3s ; seul le kubeconfig fourni à Jenkins change (cf. « Passage sur VPS » ci-dessous).

## Ressources déployées (namespace `mobility`)

| Composant | Objet | Réplicas | Stockage | Exposition |
|---|---|---|---|---|
| Cassandra | StatefulSet + Service headless `cassandra` + Service `cassandra-client` + PDB | 3 | PVC 2 Gi par pod | interne |
| PostgreSQL | StatefulSet + Service | 1 | PVC 2 Gi | interne |
| ETL | Deployment (Recreate) + Service métriques | 1 | — | interne |
| API | Deployment (RollingUpdate, maxUnavailable 0) + Service | 2 | — | via frontend `/api` |
| Dashboard | Deployment + Service **NodePort 30080** | 2 | — | public |
| Prometheus | Deployment + RBAC + Service NodePort 30090 | 1 | PVC 2 Gi | public |
| kube-state-metrics | Deployment + RBAC | 1 | — | interne |
| Grafana | Deployment + Service NodePort 30030 | 1 | — | public |

Configuration : ConfigMap `mobility-config` (non sensible) ; Secret `mobility-secrets` créé hors Git
par `scripts/create-secrets.sh` (`k8s/base/secret.example.yaml` documente sa forme).

Chaque conteneur applicatif définit : `readinessProbe` (API : `/api/health` — retiré du Service si
PostgreSQL est KO), `livenessProbe` (API : `/api/live`, indépendante des bases), `requests`/`limits`
CPU-mémoire, `restartPolicy: Always`, utilisateur non-root, système de fichiers en lecture seule.

## Déploiement

Automatique : stages **Déploiement** et **Vérification** du pipeline Jenkins. Manuel :

```bash
export KUBECONFIG=...                              # cluster cible
POSTGRES_PASSWORD=... GRAFANA_ADMIN_PASSWORD=... scripts/create-secrets.sh
scripts/deploy.sh <dockerhub_user> <tag>          # ex. 12-1a2b3c4
scripts/verify.sh <tag>
```

`deploy.sh` génère les ConfigMaps de supervision depuis `monitoring/`, applique `kubectl kustomize k8s`
en remplaçant les images logiques par `docker.io/<user>/urban-mobility-*:<tag>`, annote la révision
(`change-cause`) puis attend chaque `rollout status`.

## Vérification

`scripts/verify.sh` affiche pods, services, PVC et endpoints, puis échoue si : un pod n'est pas Running,
une image n'est pas au tag attendu, Cassandra n'a pas 3 réplicas prêts, ou `/api/health` (appelé depuis
le cluster à travers le Service frontend) ne renvoie pas `postgres: ok`.

Accès (kind) : dashboard http://localhost:30080 · Prometheus http://localhost:30090 · Grafana http://localhost:30030.

## Mise à jour et retour arrière

- **Mise à jour** : tout commit sur `dev` validé par le Quality Gate produit un nouveau tag et un rolling
  update (API et dashboard : `maxUnavailable: 0`, aucune interruption ; ETL : `Recreate`, un seul collecteur).
- **Rollback à la révision précédente** : `scripts/rollback.sh` (`kubectl rollout undo` + attente).
- **Rollback vers une version précise** : `scripts/rollback.sh <dockerhub_user> <tag>` — tous les tags
  restent disponibles sur Docker Hub.
- Historique : `kubectl -n mobility rollout history deployment/backend` (colonne CHANGE-CAUSE = tag).
- Les données ne sont pas affectées : PostgreSQL et Cassandra sont des StatefulSets à volumes persistants ;
  les schémas sont créés en `IF NOT EXISTS` (compatibles avec une version antérieure de l'application).

## Passage sur VPS (K3s)

```bash
# Sur le VPS (Ubuntu 24.04, x86_64 — les images sont construites en amd64 —, 4 vCPU / 8–16 Go)
IP=<ip_publique_du_vps>
curl -sfL https://get.k3s.io | sh -s - --tls-san "$IP"   # certificat de l'API valide pour l'IP publique
sudo kubectl get nodes                                     # STATUS Ready
sudo ufw allow OpenSSH
sudo ufw allow from <ip_publique_de_jenkins> to any port 6443 proto tcp   # API Kubernetes : Jenkins seulement
sudo ufw allow 30080/tcp && sudo ufw allow 30030/tcp && sudo ufw allow 30090/tcp
sudo ufw enable
sudo sed "s/127.0.0.1/$IP/" /etc/rancher/k3s/k3s.yaml     # -> à copier dans jenkins/kubeconfig (poste Jenkins)
```

Côté Jenkins : sauvegarder le kubeconfig kind, remplacer `jenkins/kubeconfig` par celui du VPS, puis
`docker compose -f docker-compose.ci.yml --env-file jenkins/.env up -d --force-recreate jenkins`
(JCasC recharge le credential `kubeconfig`). Le build suivant crée le Secret, déploie et vérifie sur le
VPS ; dashboard : `http://<ip_publique>:30080`.

Le StorageClass `local-path` de K3s fournit les PVC. Sur un seul nœud, l'anti-affinité Cassandra est
« preferred » : les 3 pods cohabitent (3 nœuds Cassandra distincts, RF=3 effectif) ; avec 3 nœuds K3s, ils
sont répartis sur 3 machines.
