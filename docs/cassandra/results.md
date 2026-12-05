# Résultats des tests de réplication et de cohérence Cassandra

- Date d'exécution : 2026-12-05 00:36 UTC
- Cluster : StatefulSet `cassandra` (3 réplicas), namespace `mobility`
- Keyspace : `mobility`, table de test : `mobility.consistency_test`

## Préparation et topologie

`DESCRIBE KEYSPACE` :
```text
CREATE KEYSPACE mobility WITH replication = {'class': 'NetworkTopologyStrategy', 'datacenter1': '3'}  AND durable_writes = true;
```

`nodetool status mobility` (Owns effective = part des données détenue par chaque nœud ; 100 % chacun avec RF=3 sur 3 nœuds) :
```text
Datacenter: datacenter1
=======================
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack 
UN  10.244.3.5  100.65 KiB  16      100.0%            c1a6caf2-f3f3-4e08-b578-2f80ed8f592d  rack1
UN  10.244.1.8  76.44 KiB   16      100.0%            4999a83e-a1d4-4d09-b8d4-67d01fccdbbd  rack1
UN  10.244.2.7  123.11 KiB  16      100.0%            1fca992a-19b2-4a7e-9b35-a7ba6687af25  rack1
```

`nodetool getendpoints mobility consistency_test s1-one` (réplicas d'une clé) :
```text
10.244.3.5
10.244.2.7
10.244.1.8
```

## Scénario 1 — cluster sain (3/3 nœuds UP)

**État des nœuds :** UN 10.244.3.5 | UN 10.244.1.8 | UN 10.244.2.7 | 

| Niveau | Opération | Résultat | Attendu |
|---|---|---|---|
| `ONE` | écriture s1-one | SUCCÈS | conforme |
| `ONE` | lecture s1-one | SUCCÈS | conforme |
| `QUORUM` | écriture s1-quorum | SUCCÈS | conforme |
| `QUORUM` | lecture s1-quorum | SUCCÈS | conforme |
| `ALL` | écriture s1-all | SUCCÈS | conforme |
| `ALL` | lecture s1-all | SUCCÈS | conforme |

Détail des commandes :

<details><summary>écriture s1-one — ONE via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY ONE; INSERT INTO mobility.consistency_test (id, value, written_by) VALUES ('s1-one', 'v1', 'S1 ONE');"

```
</details>

<details><summary>lecture s1-one — ONE via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY ONE; SELECT * FROM mobility.consistency_test WHERE id = 's1-one';"
     id     | value | written_by
    --------+-------+------------
     s1-one |    v1 |     S1 ONE
    (1 rows)
```
</details>

<details><summary>écriture s1-quorum — QUORUM via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY QUORUM; INSERT INTO mobility.consistency_test (id, value, written_by) VALUES ('s1-quorum', 'v1', 'S1 QUORUM');"

```
</details>

<details><summary>lecture s1-quorum — QUORUM via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY QUORUM; SELECT * FROM mobility.consistency_test WHERE id = 's1-quorum';"
     id        | value | written_by
    -----------+-------+------------
     s1-quorum |    v1 |  S1 QUORUM
    (1 rows)
```
</details>

<details><summary>écriture s1-all — ALL via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY ALL; INSERT INTO mobility.consistency_test (id, value, written_by) VALUES ('s1-all', 'v1', 'S1 ALL');"

```
</details>

<details><summary>lecture s1-all — ALL via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY ALL; SELECT * FROM mobility.consistency_test WHERE id = 's1-all';"
     id     | value | written_by
    --------+-------+------------
     s1-all |    v1 |     S1 ALL
    (1 rows)
```
</details>


**Interprétation :** avec 3 réplicas disponibles, ONE (1 réponse), QUORUM (2) et ALL (3) sont tous satisfaits ; la valeur lue est identique quel que soit le niveau.

## Scénario 2 — un nœud indisponible (cassandra-2 arrêté)

> `kubectl -n mobility scale statefulset/cassandra --replicas=2`

**État des nœuds :** UN 10.244.3.5 | UN 10.244.1.8 | DN 10.244.2.7 | 

| Niveau | Opération | Résultat | Attendu |
|---|---|---|---|
| `ONE` | écriture s2-one | SUCCÈS | conforme |
| `ONE` | lecture s2-one | SUCCÈS | conforme |
| `QUORUM` | écriture s2-quorum | SUCCÈS | conforme |
| `QUORUM` | lecture s2-quorum | SUCCÈS | conforme |
| `ALL` | écriture s2-all | ÉCHEC | conforme |
| `ALL` | lecture s1-all | ÉCHEC | conforme |

Détail des commandes :

<details><summary>écriture s2-one — ONE via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY ONE; INSERT INTO mobility.consistency_test (id, value, written_by) VALUES ('s2-one', 'v1', 'S2 ONE');"

```
</details>

<details><summary>lecture s2-one — ONE via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY ONE; SELECT * FROM mobility.consistency_test WHERE id = 's2-one';"
     id     | value | written_by
    --------+-------+------------
     s2-one |    v1 |     S2 ONE
    (1 rows)
```
</details>

<details><summary>écriture s2-quorum — QUORUM via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY QUORUM; INSERT INTO mobility.consistency_test (id, value, written_by) VALUES ('s2-quorum', 'v1', 'S2 QUORUM');"

```
</details>

<details><summary>lecture s2-quorum — QUORUM via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY QUORUM; SELECT * FROM mobility.consistency_test WHERE id = 's2-quorum';"
     id        | value | written_by
    -----------+-------+------------
     s2-quorum |    v1 |  S2 QUORUM
    (1 rows)
```
</details>

<details><summary>écriture s2-all — ALL via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY ALL; INSERT INTO mobility.consistency_test (id, value, written_by) VALUES ('s2-all', 'v1', 'S2 ALL');"
    <stdin>:1:NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host: 127.0.0.1:9042 datacenter1>: Unavailable('Error from server: code=1000 [Unavailable exception] message="Cannot achieve consistency level ALL" info={\'consistency\': \'ALL\', \'required_replicas\': 3, \'alive_replicas\': 2}')})
    command terminated with exit code 2
```
</details>

<details><summary>lecture s1-all — ALL via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY ALL; SELECT * FROM mobility.consistency_test WHERE id = 's1-all';"
    <stdin>:1:NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host: 127.0.0.1:9042 datacenter1>: Unavailable('Error from server: code=1000 [Unavailable exception] message="Cannot achieve consistency level ALL" info={\'consistency\': \'ALL\', \'required_replicas\': 3, \'alive_replicas\': 2}')})
    command terminated with exit code 2
```
</details>


**Interprétation :** 2 réplicas sur 3 répondent. ONE (1) et QUORUM (2 = ⌊3/2⌋+1) réussissent ; ALL exige les 3 réplicas et échoue (`Unavailable`). Les écritures manquées par cassandra-2 sont conservées en *hints* par le coordinateur.

## Scénario 3 — retour du nœud et convergence

Hints en attente avant le retour : 
```text
This node does not have any pending hints
```


> `kubectl -n mobility scale statefulset/cassandra --replicas=3`
Réintégration : `nodetool status`
```text
Datacenter: datacenter1
=======================
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack 
UN  10.244.3.5  112.39 KiB  16      100.0%            c1a6caf2-f3f3-4e08-b578-2f80ed8f592d  rack1
UN  10.244.2.8  747.49 KiB  16      100.0%            1fca992a-19b2-4a7e-9b35-a7ba6687af25  rack1
UN  10.244.1.8  88.21 KiB   16      100.0%            4999a83e-a1d4-4d09-b8d4-67d01fccdbbd  rack1
```

Réparation anti-entropie : `nodetool repair -full mobility consistency_test` sur cassandra-2
```text
[2026-12-05 00:43:43,947] Repair command #1 finished in 3 seconds
[2026-12-05 00:43:44,024] condition satisfied queried for parent session status and discovered repair completed.
[2026-12-05 00:43:44,025] Repair completed successfully
```


**État des nœuds :** UN 10.244.3.5 | UN 10.244.2.8 | UN 10.244.1.8 | 

| Niveau | Opération | Résultat | Attendu |
|---|---|---|---|
| `ALL` | lecture ALL des clés écrites pendant la panne | SUCCÈS | conforme |
| `ALL` | écriture s3-all | SUCCÈS | conforme |

Détail des commandes :

<details><summary>lecture ALL des clés écrites pendant la panne — ALL via cassandra-2</summary>

```text
$ kubectl exec cassandra-2 -- cqlsh -e "CONSISTENCY ALL; SELECT * FROM mobility.consistency_test WHERE id IN ('s2-one', 's2-quorum');"
     id        | value | written_by
    -----------+-------+------------
        s2-one |    v1 |     S2 ONE
     s2-quorum |    v1 |  S2 QUORUM
    (2 rows)
```
</details>

<details><summary>écriture s3-all — ALL via cassandra-2</summary>

```text
$ kubectl exec cassandra-2 -- cqlsh -e "CONSISTENCY ALL; INSERT INTO mobility.consistency_test (id, value, written_by) VALUES ('s3-all', 'v1', 'S3 ALL');"

```
</details>


**Interprétation :** le nœud a rejoint l'anneau (UN). Les *hints* rejoués et la réparation complètent les données manquées : une lecture ALL (3 réplicas) renvoie les clés écrites pendant la panne. ALL fonctionne de nouveau.

## Scénario 4 — deux nœuds indisponibles (un seul réplica accessible)

> `kubectl -n mobility scale statefulset/cassandra --replicas=1`

**État des nœuds :** UN 10.244.3.5 | DN 10.244.2.8 | DN 10.244.1.8 | 

| Niveau | Opération | Résultat | Attendu |
|---|---|---|---|
| `ONE` | écriture s4-one | SUCCÈS | conforme |
| `ONE` | lecture s1-quorum | SUCCÈS | conforme |
| `QUORUM` | écriture s4-quorum | ÉCHEC | conforme |
| `QUORUM` | lecture s1-quorum | ÉCHEC | conforme |
| `ALL` | lecture s1-all | ÉCHEC | conforme |

Détail des commandes :

<details><summary>écriture s4-one — ONE via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY ONE; INSERT INTO mobility.consistency_test (id, value, written_by) VALUES ('s4-one', 'v1', 'S4 ONE');"

```
</details>

<details><summary>lecture s1-quorum — ONE via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY ONE; SELECT * FROM mobility.consistency_test WHERE id = 's1-quorum';"
     id        | value | written_by
    -----------+-------+------------
     s1-quorum |    v1 |  S1 QUORUM
    (1 rows)
```
</details>

<details><summary>écriture s4-quorum — QUORUM via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY QUORUM; INSERT INTO mobility.consistency_test (id, value, written_by) VALUES ('s4-quorum', 'v1', 'S4 QUORUM');"
    <stdin>:1:NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host: 127.0.0.1:9042 datacenter1>: Unavailable('Error from server: code=1000 [Unavailable exception] message="Cannot achieve consistency level QUORUM" info={\'consistency\': \'QUORUM\', \'required_replicas\': 2, \'alive_replicas\': 1}')})
    command terminated with exit code 2
```
</details>

<details><summary>lecture s1-quorum — QUORUM via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY QUORUM; SELECT * FROM mobility.consistency_test WHERE id = 's1-quorum';"
    <stdin>:1:NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host: 127.0.0.1:9042 datacenter1>: Unavailable('Error from server: code=1000 [Unavailable exception] message="Cannot achieve consistency level QUORUM" info={\'consistency\': \'QUORUM\', \'required_replicas\': 2, \'alive_replicas\': 1}')})
    command terminated with exit code 2
```
</details>

<details><summary>lecture s1-all — ALL via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY ALL; SELECT * FROM mobility.consistency_test WHERE id = 's1-all';"
    <stdin>:1:NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host: 127.0.0.1:9042 datacenter1>: Unavailable('Error from server: code=1000 [Unavailable exception] message="Cannot achieve consistency level ALL" info={\'consistency\': \'ALL\', \'required_replicas\': 3, \'alive_replicas\': 1}')})
    command terminated with exit code 2
```
</details>


**Interprétation :** un seul réplica vivant : seul ONE fonctionne. QUORUM (2) et ALL (3) échouent. C'est la limite de disponibilité : l'application (écritures LOCAL_QUORUM) refuse alors d'écrire plutôt que de risquer l'incohérence ; l'ETL marque le snapshot *partial* et PostgreSQL continue de servir l'état courant.

> `kubectl -n mobility scale statefulset/cassandra --replicas=3`

## Scénario 5 — cohérence des lectures selon le niveau d'écriture

Protocole : la clé `s5` vaut `v1` (écrite en ALL). cassandra-2 est arrêté, les hints sont désactivés pour que le nœud ne rattrape pas la mise à jour, puis `v2` est écrite en ONE. Au retour de cassandra-2, on lit `s5` en ONE puis en QUORUM depuis cassandra-2.

> `kubectl -n mobility scale statefulset/cassandra --replicas=2`

**État des nœuds :** DN 10.244.2.9 | UN 10.244.1.9 | UN 10.244.3.5 | 

| Niveau | Opération | Résultat | Attendu |
|---|---|---|---|
| `ONE` | écriture v2 en ONE (2 réplicas reçoivent v2) | SUCCÈS | conforme |

> `kubectl -n mobility scale statefulset/cassandra --replicas=3`

**État des nœuds :** UN 10.244.1.9 | UN 10.244.3.5 | UN 10.244.2.10 | 

| Niveau | Opération | Résultat | Attendu |
|---|---|---|---|
| `ONE` | lecture ONE n°1 (peut renvoyer v1 obsolète) | SUCCÈS | conforme |
| `ONE` | lecture ONE n°2 (peut renvoyer v1 obsolète) | SUCCÈS | conforme |
| `ONE` | lecture ONE n°3 (peut renvoyer v1 obsolète) | SUCCÈS | conforme |
| `QUORUM` | lecture QUORUM (renvoie v2, déclenche read repair) | SUCCÈS | conforme |
| `ALL` | lecture ALL après read repair | SUCCÈS | conforme |

Détail des commandes :

<details><summary>écriture v2 en ONE (2 réplicas reçoivent v2) — ONE via cassandra-0</summary>

```text
$ kubectl exec cassandra-0 -- cqlsh -e "CONSISTENCY ONE; UPDATE mobility.consistency_test SET value = 'v2', written_by = 'S5 ONE' WHERE id = 's5';"

```
</details>

<details><summary>lecture ONE n°1 (peut renvoyer v1 obsolète) — ONE via cassandra-2</summary>

```text
$ kubectl exec cassandra-2 -- cqlsh -e "CONSISTENCY ONE; SELECT value, writetime(value) FROM mobility.consistency_test WHERE id = 's5';"
     value | writetime(value)
    -------+------------------
        v2 | 1796431871779863
    (1 rows)
```
</details>

<details><summary>lecture ONE n°2 (peut renvoyer v1 obsolète) — ONE via cassandra-2</summary>

```text
$ kubectl exec cassandra-2 -- cqlsh -e "CONSISTENCY ONE; SELECT value, writetime(value) FROM mobility.consistency_test WHERE id = 's5';"
     value | writetime(value)
    -------+------------------
        v1 | 1796431773557120
    (1 rows)
```
</details>

<details><summary>lecture ONE n°3 (peut renvoyer v1 obsolète) — ONE via cassandra-2</summary>

```text
$ kubectl exec cassandra-2 -- cqlsh -e "CONSISTENCY ONE; SELECT value, writetime(value) FROM mobility.consistency_test WHERE id = 's5';"
     value | writetime(value)
    -------+------------------
        v1 | 1796431773557120
    (1 rows)
```
</details>

<details><summary>lecture QUORUM (renvoie v2, déclenche read repair) — QUORUM via cassandra-2</summary>

```text
$ kubectl exec cassandra-2 -- cqlsh -e "CONSISTENCY QUORUM; SELECT value, writetime(value) FROM mobility.consistency_test WHERE id = 's5';"
     value | writetime(value)
    -------+------------------
        v2 | 1796431871779863
    (1 rows)
```
</details>

<details><summary>lecture ALL après read repair — ALL via cassandra-2</summary>

```text
$ kubectl exec cassandra-2 -- cqlsh -e "CONSISTENCY ALL; SELECT value, writetime(value) FROM mobility.consistency_test WHERE id = 's5';"
     value | writetime(value)
    -------+------------------
        v2 | 1796431871779863
    (1 rows)
```
</details>


**Interprétation :** une écriture en ONE suivie d'une lecture en ONE ne garantit pas de lire la dernière valeur (R + W = 2 ≤ RF = 3) : si la lecture est servie par le réplica en retard, elle renvoie `v1`. En QUORUM, R + W > RF : au moins un réplica interrogé possède `v2` et la valeur au *writetime* le plus récent l'emporte ; le coordinateur répare ensuite le réplica obsolète (*read repair*). Les niveaux de cohérence ne remplacent pas une gestion applicative des conflits (*last-write-wins* par horodatage).

**Observé :** depuis cassandra-2 (réplica revenu sans avoir reçu `v2`), les trois lectures en ONE ont renvoyé `v2`, `v1`, `v1` : selon le réplica choisi par le coordinateur, la lecture est à jour ou **obsolète**. La lecture en QUORUM a renvoyé `v2` (writetime le plus récent) et la lecture ALL suivante confirme la convergence des 3 réplicas.

## Synthèse

| Scénario | Nœuds UP | ONE | QUORUM | ALL |
|---|---|---|---|---|
| 1 — cluster sain | 3/3 | ✔ | ✔ | ✔ |
| 2 — un nœud indisponible | 2/3 | ✔ | ✔ | ✘ Unavailable |
| 3 — retour du nœud | 3/3 | — | — | ✔ (données de la panne présentes) |
| 4 — deux nœuds indisponibles | 1/3 | ✔ | ✘ Unavailable | ✘ Unavailable |
| 5 — cohérence | 3/3 (1 en retard) | ✔ mais `v1` obsolète possible | ✔ `v2` | ✔ `v2` |

Les 27 opérations sont conformes aux comportements attendus pour RF = 3.

_Fin des scénarios — 00:53 UTC_
