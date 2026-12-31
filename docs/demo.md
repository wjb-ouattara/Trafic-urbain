# Démo de 15 minutes

## Avant de commencer

**La veille**
- Faire une répétition complète et l'enregistrer en vidéo : c'est la solution de secours.
- Prévoir le chargeur et désactiver les notifications. La mise en veille est empêchée par la démo pendant qu'elle tourne.

**30 minutes avant**
1. **Brancher le PC** : sur batterie, la démo consomme environ 1 % par minute.
2. Fermer les programmes lourds (Unity, VS Code, autres onglets) : la démo a besoin de presque toute la mémoire.
3. Double-cliquer sur `start_demo.bat`. Attendre « La démo est prête » : 1 minute, 2 si Docker était fermé.
4. Placer les fenêtres : diapositives, page web, Grafana, vue 3D. On passe de l'une à l'autre avec Alt + Tab.
5. Ne rien lancer : la simulation attend, **en pause à 7 h 00**.

## Le déroulé

Le texte à dire est dans les notes des diapositives. Les temps sont ceux du chronomètre, qui part au clic sur **Reprendre**. Le numéro de chaque diapositive est en bas à droite.

| Temps | Partie | Diapositives |
|---|---|---|
| 0:00 | Introduction | 1 couverture, 2 question (0:20), 3 plan (0:45) |
| 1:00 | La ville et ses capteurs | 4 quartier, 5 capteurs (1:25), 6 vérité séparée (1:55) |
| 2:25 | La méthode et sa mise en service | 7 Docker, 8 LightGBM (2:40), 9 trajet d'une mesure (3:20), 10 Kafka (4:05), 11 Spark (4:45), 12 MySQL (5:05), 13 Airflow (5:35), 14 Pandera et Evidently (6:05), 15 DVC (6:20), 16 Jenkins (6:35), 17 GitHub Actions (6:45) |
| 6:55 | Les résultats | 18 précision, 19 effet d'un accident (7:25), 20 panne de Kafka (8:05) |
| 8:35 | La plateforme | 21 centre de contrôle, 22 Grafana (8:45) |
| **9:00** | **La plateforme, en direct** | **23 : la démonstration ci-dessous, 5 min 30** |
| 14:30 | Conclusion | 24 limites, 25 de vrais capteurs (14:45) |

**Juste avant de parler** : page web, onglet **Simulation**, cliquer sur **Reprendre** (ou **Démarrer** dans la vue 3D, puis **Réduire**), et revenir aux diapositives. La matinée avance pendant les 9 premières minutes : il est environ 8 h 30 dans la ville quand la démonstration commence.

**En retard ?** Passer vite sur DVC, Jenkins et GitHub Actions. Les diapositives 7 à 17 passent en 4 minutes 30.

### La démonstration, de 9:00 à 14:30

| Temps | Écran | À faire | À dire |
|---|---|---|---|
| 9:00 | Vue 3D | **Carrefour**, puis suivre une voiture d'un clic (Échap pour la quitter), **Twin Center**, **Nuit**, retour à **Jour**. | « C'est le vrai plan du quartier. Les décors des façades sont inventés, le trafic vient de la simulation. » |
| 10:15 | Grafana | Montrer les routes les plus chargées dans 15 minutes, la courbe d'une route, puis les deux erreurs : modèle et habitude. | « On compare la prévision faite 15 minutes avant à ce qui a vraiment été compté. » |
| 11:25 | Page web | Onglet **Simulation**, dans **Démonstration**, cliquer sur **Accident**. | « Même ville, mêmes voitures, même graine. La seule différence : un accident à 7 h 50. » |
| 11:40 | Vue 3D | **Carrefour** : l'accident arrive vers 12:25, 1 minute après le clic, et le bouchon se forme ensuite. | « Rien n'est scripté : le bouchon vient des voitures qui ne peuvent plus passer. » |
| 13:55 | Page web | Montrer les chiffres du carrefour, à côté de ceux « sans accident ». **Ne pas tarder** : l'accident est dégagé vers 14:25 et le carrefour redevient vite fluide. | « Entre 80 et 100 voitures à l'arrêt, contre moins de 10 sans l'accident, à la même minute. » |
| **14:30** | Diapositives | **Revenir quoi qu'il arrive** : la conclusion vient juste après. | Voir « Les limites » ci-dessous. |

**Si l'on clique plus tôt ou plus tard sur Accident**, tout se décale : l'accident arrive 1 minute après le clic, les chiffres se lisent entre 2 min 30 et 3 minutes après, et l'accident est dégagé 3 minutes après.

**Si la démonstration bloque** : le dire, revenir aux diapositives et passer aux limites. L'effet de l'accident a déjà été montré, diapositive 19.

### Seulement si le jury le demande

- **Couper Kafka** (à répéter avant) : page web, onglet **Services**, **Arrêter** Kafka, montrer l'alerte dans **Vue d'ensemble**, puis **Démarrer** Kafka (20 secondes). « La simulation continue, les mesures attendent, et rien n'est perdu à son retour. »
- **L'historique calculé par Spark** : Grafana, lien **Historique**. « À cette taille, Python est plus rapide : 23 secondes contre 41. Spark devient utile quand les données ne tiennent plus sur une machine. »
- **La dernière chaîne Airflow** : page web, onglet **Vue d'ensemble**, ligne **Apprentissage**, puis **Services** : les 9 étapes.

**Pour Airflow**, la page web garde le résultat de la dernière chaîne, même s'il est arrêté. Pour montrer l'outil lui-même (jamais le bouton **Mode Entraînement** pendant la présentation : il arrête la simulation) :
- la [capture d'écran d'une chaîne terminée](images/airflow.png) (le plus sûr) ;
- la vraie page : `docker compose --profile airflow up -d airflow`, puis http://localhost:8080. Il faut environ 30 secondes et 1 Go de mémoire :
  la lancer seulement pendant les questions, une fois la démonstration finie. Le bouton **Démarrer** de l'onglet **Services** fait la même chose.

## Les limites, à dire soi-même

- Les données viennent d'un **simulateur**, pas de vrais capteurs de Casablanca.
- Le modèle ne bat que de très peu une règle simple bien faite (« comme d'habitude, corrigé selon l'affluence du jour ») :
  5,37 contre 5,39 véhicules d'erreur sur 5 journées jamais vues. La régularité du trafic simulé explique une grande partie du résultat.
- Prédire les **bouchons** eux-mêmes a été essayé puis abandonné : trop rares et trop courts ici.

## Questions probables

- **Et les prévisions pendant l'accident ?** Elles arrivent 3 minutes après le clic, donc vers 14:25, mais ce scénario utilise d'autres trajets que ceux que le
  modèle a appris : il y est beaucoup moins fiable. Je préfère le dire que commenter ces chiffres.
- **Le modèle triche-t-il ?** Non. Il ne voit que les mesures déjà arrivées, jamais l'état réel de la ville. Il est jugé sur des journées
  qu'il n'a jamais vues.
- **Pourquoi Kafka ?** Le simulateur n'attend jamais la base. Si la prédiction s'arrête, elle reprend où elle en était, sans perte.
- **Et si Kafka lui-même tombe en panne ?** Le simulateur écrit toujours les mesures dans un fichier et garde en mémoire celles que Kafka
  n'a pas confirmées. Au retour de Kafka, elles partent dans l'ordre. Dans une vraie ville, on ajouterait plusieurs serveurs Kafka
  avec des copies, et une réserve près des capteurs.
- **Pourquoi Airflow et pas un simple script ?** Pour voir chaque étape, réessayer seulement celle qui échoue et garder l'historique.
- **Est-ce reproductible ?** Oui : même graine, même scénario et même version de SUMO donnent exactement les mêmes données.

## En cas de problème

| Problème | Solution |
|---|---|
| La page web affiche un problème | Elle dit lequel et ce qui se passe ensuite. Relancer `start_demo.bat` rouvre ce qui manque. |
| Un écran est vide ou figé | Attendre 5 secondes : la page et la vue 3D se reconnectent toutes seules. Sinon, F5 dans le navigateur. |
| La vue 3D s'est fermée | Page web, onglet **Services** : **Ouvrir** la vue 3D. La simulation continue. |
| Un service est arrêté | Page web, onglet **Services** : **Démarrer**. |
| Grafana ne montre rien | Les premières prévisions arrivent après 30 minutes simulées, soit 3 minutes. Vérifier que **Simulation** est sur « La plus récente ». |
| « ATTENTION : un ancien simulateur… » | Fermer la fenêtre du simulateur, puis relancer. |
| Kafka s'arrête | Rien à faire : la simulation continue, les mesures attendent et partent dans l'ordre dès qu'il revient. Si le simulateur s'arrête avant, elles partent à son prochain démarrage. |
| « ATTENTION : le simulateur tourne déjà, mais sans Kafka » | `stop_demo.bat`, puis `start_demo.bat`. |
| Docker ne démarre pas | Continuer : la ville et l'accident marchent sans lui. Montrer la vidéo pour les prévisions. |
| Tout est bloqué | `stop_demo.bat`, puis `start_demo.bat` : 2 minutes. Montrer la vidéo pendant ce temps. |

## Après

Double-cliquer sur `stop_demo.bat` (ou bouton **Tout arrêter**, qui garde la page ouverte). Les données sont gardées. Docker Desktop reste ouvert : le fermer à la main si besoin.
