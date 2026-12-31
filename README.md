# Poubelles pour Home Assistant

Intégration avec carte incluse : bacs à sortir et à rentrer, rappels sur le téléphone, jours fériés et planning des collectes.

![Bacs, planning et réglages](images/apercu.png)

## Installation avec HACS

[![Ouvrir dans HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Zeyik77&repository=ha-poubelles&category=integration)

1. Toucher le bouton, ou dans HACS : menu ⋮ → Dépôts personnalisés, coller `https://github.com/Zeyik77/ha-poubelles`, type **Intégration**.
2. Télécharger **Poubelles**, puis redémarrer Home Assistant.
3. Paramètres → Appareils et services → Ajouter une intégration → **Poubelles**.
4. Sur un tableau de bord : Ajouter une carte → **Poubelles**. Recharger la page si elle n'apparaît pas.

Installation manuelle : copier `custom_components/poubelles` dans `/config/custom_components/`, redémarrer, puis reprendre à l'étape 3.

```yaml
type: custom:poubelles-card
compact: false   # true : en-tête et bouton seulement
```

## Jours fériés

Quand une collecte tombe un jour férié, la carte demande sa date deux semaines avant, et une notification part quatre jours avant. Sans réponse, la date habituelle est gardée. Le camion n'est pas venu ? Dans le planning, touche la collecte passée pour la reporter à la date choisie.

Chaque bac peut aussi avancer ou reporter ses collectes tout seul (réglage « Si le jour est férié »).

## Notifications

Paramètres → Appareils et services → Poubelles → Configurer : téléphones et heures, textes et apparence. Un test s'envoie depuis la carte (roue crantée → « Rappels »).

Alerte critique : la veille à 22:00, si un bac n'est toujours pas sorti, le téléphone sonne à plein volume même en silencieux. L'heure se change dans les options ; vide, il n'y a pas d'alerte. Sur iPhone, les alertes critiques doivent être autorisées pour l'application Home Assistant.

Variables des textes : `{{ poubelles }}` (« Poubelle jaune et Verre »), `{{ date }}` (« mardi 5 janvier »), `{{ jour }}` (« 2027-01-05 »), `{{ liste }}` (noms en liste) et `{{ raison }}` (férié, date déplacée). Un modèle en erreur est remplacé par le texte d'origine.

## Entités

| Entité | Contenu |
|---|---|
| `sensor.poubelles_a_faire` | `sortir`, `rentrer`, `dehors`, `attente` ou `aucune` ; attribut `names` |
| `sensor.poubelles_prochaine_collecte` | Date, attribut `bacs` |
| `binary_sensor.poubelles_a_sortir` | Au moins un bac à sortir |
| `button.poubelles_c_est_fait` | Valide ce qu'il y a à faire |
| `button.poubelles_tester_la_notification` | Envoie un exemple de rappel |
| `calendar.poubelles_collectes` | Agenda |
| `sensor.poubelles_<bac>_prochaine_collecte` | Date, attributs `jours` et `etat` |
| `binary_sensor.poubelles_<bac>_a_sortir` | À sortir maintenant |
| `switch.poubelles_<bac>_sortie` | Bac dehors pour la prochaine collecte |

`<bac>` vient du nom à la création : « Poubelle jaune » donne `jaune`.

L'événement `poubelles_rappel` part à chaque rappel (`kind` : `eve`, `reminder`, `critical`, `morning`, `back` ou `holiday` ; `bins`, `names`, `title`, `message`).

## Publier une nouvelle version

1. Changer le numéro dans `manifest.json`, `const.py` et `poubelles-card.js`, puis compléter `CHANGELOG.md`.
2. Pousser sur `main`. Si les tests passent, la version est publiée toute seule et HACS la propose.

## Licence

MIT
