# Démo de 15 minutes

## Avant de commencer

**La veille**
- Faire une répétition complète et l'enregistrer en vidéo : c'est la solution de secours.
- Prévoir le chargeur et désactiver les notifications. La mise en veille est empêchée par la démo pendant qu'elle tourne.

**30 minutes avant**
1. **Brancher le PC** : sur batterie, la démo consomme environ 1 % par minute.
2. Fermer les programmes lourds (Unity, VS Code, autres onglets) : la démo a besoin de presque toute la mémoire.
3. Double-cliquer sur `start_demo.bat`. Attendre « La démo est prête » : 1 minute, 2 si Docker était fermé.
4. Placer les fenêtres : page web, Grafana, vue 3D. On passe de l'une à l'autre avec Alt + Tab.
5. Ne rien lancer : la simulation attend, **en pause à 7 h 00**.

## Le déroulé

| Temps | Écran | À faire | À dire |
|---|---|---|---|
| 0:00 | Page web | Onglet **Simulation** : cliquer sur **Reprendre** dès le début (ou **Démarrer** dans la vue 3D, puis **Réduire**), puis présenter le projet pendant que la matinée avance. | « Une ville génère beaucoup de mesures, mais elles sont bruitées, perdues ou en retard. Peut-on quand même prévoir le trafic 15 minutes à l'avance ? » |
| 1:00 | Page web | Onglet **Vue d'ensemble** : suivre du doigt le chemin d'une mesure. | « SUMO calcule tout le trafic. Chaque mesure des capteurs passe par Kafka, le modèle prédit, MySQL garde tout. Cette page surveille toute la chaîne. » |
| 2:00 | Vue 3D | **Carrefour**, puis suivre une voiture d'un clic (Échap pour la quitter), **Twin Center**, **Nuit**, retour à **Jour**. | « C'est le vrai plan du quartier. Les décors des façades sont inventés, le trafic vient de la simulation. » |
| 5:00 | Grafana | Montrer les routes les plus chargées dans 15 minutes, puis la courbe d'une route. | « Chaque mesure passe par Kafka, le modèle prédit, MySQL garde tout. » |
| 6:15 | Page web | *Facultatif, à répéter avant.* Onglet **Services** : **Arrêter** Kafka, montrer l'alerte dans **Vue d'ensemble**, puis **Démarrer** Kafka (20 secondes). | « Kafka est coupé. La simulation continue, les mesures attendent, et rien n'est perdu à son retour. » |
| 7:00 | Grafana | Montrer les deux erreurs : modèle et habitude. Pas avant : elles n'apparaissent que vers 5:10, et bougent beaucoup au début. | « On compare la prévision faite 15 minutes avant à ce qui a vraiment été compté. » |
| 8:00 | Page web | Onglet **Simulation**, dans **Démonstration**, cliquer sur **Accident**. | « Même ville, mêmes voitures, même graine. La seule différence : un accident à 7 h 50. » |
| 9:00 | Vue 3D | **Carrefour** : l'accident arrive 1 minute après le clic, le bouchon se forme ensuite. | « Rien n'est scripté : le bouchon vient des voitures qui ne peuvent plus passer. » |
| 10:45 | Page web | Montrer les chiffres du carrefour, à côté de ceux « sans accident ». **Ne pas tarder** : l'accident est dégagé vers 11:10 et le carrefour redevient fluide en 30 secondes. | « Environ 100 voitures à l'arrêt, contre 6 sans l'accident, à la même minute. » |
| 12:00 | Grafana | Lien **Historique**. | « Spark résume toutes les journées simulées. À cette taille, Python est aussi rapide : je l'ai mesuré. Spark devient utile quand les données ne tiennent plus sur une machine. » |
| 13:00 | Page web | Onglet **Vue d'ensemble**, ligne **Apprentissage**, puis **Services** : les 9 étapes d'Airflow. | « Une journée de plus, des données contrôlées, un nouveau modèle, et il ne remplace l'ancien que s'il fait mieux. » |
| 14:00 | Page web | Conclure sur les limites. | Voir ci-dessous. |

**Pour Airflow**, la page web garde le résultat de la dernière chaîne, même s'il est arrêté. Pour montrer l'outil lui-même (jamais le bouton **Mode Entraînement** pendant la présentation : il arrête la simulation) :
- la [capture d'écran d'une chaîne terminée](images/airflow.png) (le plus sûr) ;
- la vraie page : `docker compose --profile airflow up -d airflow`, puis http://localhost:8080. Il faut environ 30 secondes et 1 Go de mémoire :
  la lancer vers la 11ᵉ minute, ou avant de commencer. Le bouton **Démarrer** de l'onglet **Services** fait la même chose.

## Les limites, à dire soi-même

- Les données viennent d'un **simulateur**, pas de vrais capteurs de Casablanca.
- Le modèle ne bat que de très peu une règle simple bien faite (« comme d'habitude, corrigé selon l'affluence du jour ») :
  5,32 contre 5,34 véhicules d'erreur sur 5 journées jamais vues. La régularité du trafic simulé explique une grande partie du résultat.
- Prédire les **bouchons** eux-mêmes a été essayé puis abandonné : trop rares et trop courts ici.

## Questions probables

- **Et les prévisions pendant l'accident ?** Elles arrivent 3 minutes après le clic, mais ce scénario utilise d'autres trajets que ceux que le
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
