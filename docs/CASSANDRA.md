# Cassandra : réplication et cohérence

## Déploiement (`k8s/base/cassandra.yaml`)

| Élément | Configuration |
|---|---|
| StatefulSet `cassandra` | 3 réplicas (`cassandra-0..2`), `podManagementPolicy: OrderedReady` (un nœud rejoint l'anneau à la fois) |
| Stockage | `volumeClaimTemplates` : 1 PVC `data-cassandra-N` de 2 Gi par pod, conservé lors des redémarrages |
| Service headless `cassandra` | `clusterIP: None`, `publishNotReadyAddresses: true` → DNS stables `cassandra-N.cassandra.mobility.svc.cluster.local` (seeds, pairs) |
| Service `cassandra-client` | point d'accès CQL load-balancé |
| Seeds | `cassandra-0`, `cassandra-1` |
| Topologie | `GossipingPropertyFileSnitch`, DC `datacenter1`, rack `rack1`, 16 vnodes par nœud |
| Placement | anti-affinité *preferred* par `kubernetes.io/hostname` (1 nœud Cassandra par worker) |
| Disponibilité | `PodDisruptionBudget maxUnavailable: 1` (QUORUM préservé lors d'un drain), `preStop: nodetool drain` |
| Ressources | heap 512 Mo, requests 1 Gi / limits 1,5 Gi, probes TCP 9042 (readiness) et 7000 (liveness) |

## Keyspace

Créé par l'ETL au démarrage (`data_pipeline/storage/cassandra.py`, `CASSANDRA_REPLICATION_FACTOR=3`) :

```sql
CREATE KEYSPACE IF NOT EXISTS mobility
  WITH replication = {'class': 'NetworkTopologyStrategy', 'datacenter1': 3};
```

`NetworkTopologyStrategy` fixe le nombre de réplicas **par datacenter** (prêt pour un second DC) ;
avec 3 nœuds et RF = 3, **chaque nœud possède une copie de chaque partition** (`nodetool status mobility`
affiche *Owns (effective)* = 100 % pour chacun ; `nodetool getendpoints` liste 3 IP pour une clé).

## Facteur de réplication vs niveau de cohérence

- **RF (Replication Factor)** : propriété du *keyspace* — combien de copies de chaque donnée existent dans
  le cluster (ici 3). Il détermine la durabilité et la tolérance aux pannes.
- **CL (Consistency Level)** : propriété de *chaque requête* — combien de réplicas doivent répondre pour que
  la lecture/écriture soit considérée réussie.

| CL | Réponses requises (RF=3) | Tolère | Usage dans le projet |
|---|---|---|---|
| ONE / LOCAL_ONE | 1 | 2 nœuds perdus | lecture de l'historique véhicule (`CASSANDRA_READ_CONSISTENCY`) |
| QUORUM / LOCAL_QUORUM | 2 (⌊RF/2⌋+1) | 1 nœud perdu | écritures des snapshots (`CASSANDRA_WRITE_CONSISTENCY`) |
| ALL | 3 | aucun | non utilisé (démonstration) |

Règle de cohérence forte : **R + W > RF**. QUORUM + QUORUM (2 + 2 > 3) garantit qu'une lecture voit la
dernière écriture acquittée ; ONE + ONE (1 + 1 ≤ 3) ne le garantit pas. Choix du projet : écriture
LOCAL_QUORUM (une donnée acquittée existe sur 2 nœuds) et lecture LOCAL_ONE (historique consultatif, latence
minimale, disponible même avec 2 nœuds perdus).

> Les niveaux de cohérence ne remplacent pas une stratégie applicative : Cassandra résout les conflits
> en *last-write-wins* (horodatage d'écriture). Ici chaque snapshot est une nouvelle ligne
> (`bike_id`, `snapshot_ts`) écrite par un unique collecteur : il n'y a pas d'écritures concurrentes sur
> une même cellule.

## Protocole des tests (`cassandra/scenarios.sh`)

Exécution : `cassandra/scenarios.sh all` (cluster de test). Les pannes sont simulées en réduisant le
StatefulSet (`kubectl scale statefulset/cassandra --replicas=2|1`) : les pods disparaissent, le gossip
marque les nœuds `DN`, les PVC sont conservés ; le retour se fait par `--replicas=3`.

| Scénario | Nœuds UP | Opérations | Attendu |
|---|---|---|---|
| 1 — cluster sain | 3 | écriture + lecture en ONE, QUORUM, ALL | tout réussit, valeurs identiques |
| 2 — un nœud indisponible | 2 | idem | ONE ✔, QUORUM ✔, ALL ✘ (`Unavailable`) |
| 3 — retour du nœud | 3 | hints en attente, `nodetool status`, `nodetool repair`, lecture ALL des clés écrites pendant la panne | réintégration `UN`, données convergées, ALL ✔ |
| 4 — deux nœuds indisponibles | 1 | idem | ONE ✔, QUORUM ✘, ALL ✘ |
| 5 — cohérence | 2 puis 3 | `v1` en ALL ; panne + hints désactivés ; `v2` en ONE ; retour ; lectures ONE / QUORUM / ALL depuis le nœud en retard | ONE peut lire `v1` (obsolète) ; QUORUM lit `v2` et répare (read repair) |

Pour chaque opération le script consigne la commande, le niveau de cohérence, l'état des nœuds
(`nodetool status`), le résultat et la conformité à l'attendu : voir
[cassandra/results.md](cassandra/results.md).
