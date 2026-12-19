# Mind the Gap : cahier des charges (v0.3, questions ouvertes tranchées)

> Document de conception, en français. Documentation en anglais : [docs/en/](en/) · Design document, in French. English docs: [docs/en/](en/).

## 1. Objectif
Un **professeur particulier d'anglais oral**, propre à chaque utilisateur :
1. il propose une séance adaptée (type de travail + thème choisis) ;
2. il écoute, transcrit et corrige (grammaire, vocabulaire, ponctuation de la transcription, prononciation) ;
3. il retient les erreurs de chacun et fait retravailler en priorité ses points faibles.

Chaque utilisateur a **son propre parcours, privé**. Le logiciel, lui, s'améliore avec l'usage, uniquement à partir de **statistiques anonymes et agrégées** (voir § 8).

## 2. Architecture

```
 GitHub Pages (HTTPS)                         Serveur (mon Mac, puis un VPS)
 ┌─────────────────────────────┐   HTTPS     ┌──────────────────────────────────────┐
 │ client/ : PWA statique      │ ─────────▶  │ server/ : API Python (FastAPI)       │
 │ - micro, séances, révisions │  JSON +     │  ├─ Auth : invitations, mots de passe,│
 │ - login mot de passe/passkey│  audio      │  │   passkeys (Face ID / Touch ID)     │
 │ - adresse du serveur réglée │ ◀─────────  │  ├─ Transcription : Whisper local      │
 │   dans l'appli              │             │  ├─ Correction/exercices : Claude API │
 └─────────────────────────────┘             │  ├─ Modèle de l'apprenant (par user)  │
                                             │  ├─ E-mails (SMTP)                    │
                                             │  └─ SQLite                            │
                                             └──────────────────────────────────────┘
```

### Dépôt GitHub (un seul dépôt, deux dossiers)
```
mind-the-gap/
├─ client/   HTML/CSS/JS sans framework ni build, publié sur GitHub Pages par une GitHub Action
├─ server/   Python + FastAPI, lancé avec uv ; Dockerfile pour le futur VPS
├─ docs/     SPEC.md, documentation, schémas
└─ .github/  workflow de publication du client
```
- GitHub Pages gratuit impose un **dépôt public** (sinon GitHub Pro). Donc **aucun secret ni donnée personnelle dans le dépôt** : clés API, SMTP, e-mail de l'admin passent par un fichier `.env` non versionné.

### Joindre le serveur depuis le client (point bloquant à trancher)
Le client est servi en **HTTPS** par GitHub Pages. Un navigateur **refuse** qu'une page HTTPS appelle un serveur en HTTP simple (« contenu mixte »), surtout sur iPhone : tous les navigateurs iOS utilisent le moteur de Safari, qui bloque ces appels. Chrome commence à autoriser certains appels vers le réseau local après une demande de permission, mais ce n'est pas fiable sur iPhone.
**Le serveur doit donc avoir une adresse HTTPS avec un certificat valide**, même sur le LAN. Options :

| Option | Accès | Effort | Remarque |
|---|---|---|---|
| **Tailscale (recommandé)** | Mes appareils, depuis n'importe où | Faible : app Tailscale sur Mac et iPhone, `tailscale serve` donne `https://mon-mac.xxx.ts.net` | Pas exposé sur Internet. Les autres utilisateurs doivent rejoindre mon réseau Tailscale (invitation), sinon ils n'y accèdent pas. |
| Cloudflare Tunnel | Tout Internet | Moyen : un nom de domaine chez Cloudflare | Nécessaire dès qu'on invite des gens hors de mon réseau ; le serveur devient public, donc l'auth doit être solide. |
| Certificat local (mkcert) | LAN seulement | Pénible : installer un certificat racine sur chaque téléphone | Déconseillé. |

Conséquence : « joignable uniquement depuis le même LAN » n'est pas un objectif réaliste avec un client sur GitHub Pages.
**Décision : Tailscale pour la phase Mac** (serveur exposé via `tailscale serve` en `https://<mac>.<tailnet>.ts.net`). Passage à un VPS (HTTPS via Caddy) ou à un tunnel public quand des utilisateurs hors de mon réseau Tailscale arrivent.

Autres conséquences du client et du serveur sur deux domaines différents :
- **CORS** : le serveur n'autorise que l'origine du client (`https://<compte>.github.io`).
- **Pas de cookies de session** (Safari bloque les cookies tiers) : jeton d'accès court (15 min) + jeton de renouvellement, envoyés dans l'en-tête `Authorization`.

## 3. Comptes et authentification
### Rôles
- **Admin** : l'adresse définie par `ADMIN_EMAIL` dans la configuration du serveur. Crée, désactive, supprime des comptes ; déclenche une réinitialisation ; voit les statistiques **agrégées** (pas le contenu des séances des autres).
- **Utilisateur** : rôle par défaut. Identifiant = e-mail.

### Cycle de vie d'un compte
1. **Création par l'admin** (e-mail, prénom, langue maternelle : sert à anticiper les erreurs typiques, pas à choisir la langue des explications).
2. **E-mail d'invitation** envoyé par le serveur (SMTP configurable) avec un lien vers le client : `https://<compte>.github.io/mind-the-gap/#invite=<jeton>`. Jeton à usage unique, valable 72 h, stocké haché. Le jeton est dans le fragment (`#`) pour ne pas apparaître dans les journaux. L'admin peut aussi **copier le lien** à la main (utile si l'e-mail n'arrive pas).
3. **Premier passage** : le client affiche le mot de passe **généré par le serveur** (aléatoire, ~20 caractères, affiché une seule fois) dans un formulaire que Safari / le trousseau iCloud propose d'enregistrer. Puis il propose : « Activer Face ID / Touch ID » (création d'une passkey). Ensuite, accueil en 3 questions : langue des explications (anglais / français), thèmes, anglais américain ou britannique ; puis test de positionnement et proposition des statistiques anonymes.
4. **Connexion** : passkey (Face ID / Touch ID / empreinte Android) en priorité, mot de passe en secours.
5. **Mot de passe oublié** : lien « Réinitialiser », qui envoie par e-mail un lien à usage unique (30 min) ; un nouveau mot de passe aléatoire est généré et affiché une fois. L'admin peut aussi déclencher une réinitialisation. **Pas de changement libre** du mot de passe (choix assumé).
6. **Désactivation / suppression** par l'admin ; **suppression de mes données** par l'utilisateur lui-même (RGPD).

### Passkeys (Face ID / Touch ID) : faisable, coût raisonnable
- Standard WebAuthn, géré par le navigateur ; côté serveur, bibliothèque Python `webauthn`.
- **Décision : pas de domaine perso, le client reste sur `https://<compte>.github.io/mind-the-gap/`.** HTTPS gratuit, rien à configurer.
- La passkey est liée au domaine du client (`<compte>.github.io`). Si on passe un jour à un domaine perso, chacun recrée sa passkey en un Face ID ; le mot de passe reste valable entre-temps. Coût jugé acceptable pour quelques utilisateurs.

### Sécurité
- Mots de passe hachés (Argon2id), jetons d'invitation et de réinitialisation hachés, limitation des tentatives de connexion, e-mails de réinitialisation identiques que le compte existe ou non.
- Le client ne charge **aucun script tiers** (le jeton stocké dans le navigateur reste à l'abri).

## 4. Isolation des données (« cours particulier »)
- Toute donnée d'apprentissage (transcriptions, erreurs, fiches, progression) porte l'identifiant de son utilisateur ; chaque requête serveur est filtrée sur l'utilisateur connecté. Des tests automatiques vérifient qu'un utilisateur ne peut jamais lire les données d'un autre.
- **Audio** : supprimé juste après la transcription (par défaut). Option « garder mes enregistrements » pour réécouter ses progrès.
- **Claude API** : les transcriptions sont envoyées à Anthropic pour être corrigées. À mentionner clairement à l'invitation (mention d'information RGPD).
- L'admin ne voit **pas** le contenu des séances des autres utilisateurs.

## 5. Types de séances (fondés sur la recherche)
Cadre retenu : les **quatre volets** de Paul Nation (2007), selon lequel un apprentissage efficace équilibre, à parts à peu près égales :
**input centré sur le sens** (écouter / lire pour comprendre), **production centrée sur le sens** (parler pour dire quelque chose), **étude de la langue** (vocabulaire, grammaire, prononciation explicites) et **fluidité** (utiliser vite ce qu'on sait déjà).
Une appli qui ne fait que « raconter + corriger » couvre bien un volet et demi ; les types ci-dessous couvrent les quatre.

| Type de séance | Volet | En pratique | Appui |
|---|---|---|---|
| **Séance du jour** (par défaut) | les 4 | ~15 min composées par l'appli : révisions dues + un exercice sur le point le plus faible + une prise de parole | Équilibre des quatre volets ; répétition espacée |
| **Raconter** | production | Sujet du thème choisi, je parle 1-3 min, retour détaillé | Hypothèse de l'output (Swain) : produire fait remarquer ses lacunes |
| **Fluidité 4/3/2** | fluidité | Je raconte la même chose en 4 min, puis 3, puis 2 ; l'appli mesure débit, pauses, hésitations | Technique 4/3/2 (Maurice 1983, reprise par Nation) ; répétition de tâche (Bygate) |
| **Conversation / jeu de rôle** | production + input | Dialogue tour par tour avec l'IA dans une situation du thème (réunion, négociation, hôtel, entretien) | Interaction et négociation du sens (Long) ; apprentissage par tâches (Ellis) |
| **Écouter et reformuler** | input + production | L'appli lit un court texte ou dialogue du thème (synthèse vocale), questions de compréhension, puis je résume à l'oral | Input compréhensible ; on ne retient que ce qu'on comprend (~95-98 % de mots connus, Hu & Nation 2000) |
| **Prononciation** | étude de la langue | Paires minimales, accent de mot, intonation, *shadowing* (répéter en même temps qu'un modèle) sur **mes** mots difficiles | Instruction de la prononciation efficace (méta-analyse Lee, Jang & Plonsky 2015) ; viser l'**intelligibilité**, pas l'accent natif (Derwing & Munro) |
| **Vocabulaire et expressions** | étude de la langue | Mots et **expressions toutes faites** (collocations) du thème : rappel actif, puis réemploi à l'oral dans une phrase | Répétition espacée (Cepeda et al. 2006) ; test de rappel (Roediger & Karpicke 2006) ; approche lexicale |
| **Grammaire ciblée** | étude de la langue | Micro-exercices **uniquement** sur mes erreurs récurrentes (ex. present perfect / prétérit) | *Focus on form* sur les erreurs réelles |

### Façon de corriger (vaut pour tous les types)
- **D'abord inviter à se corriger**, puis donner la correction : la méta-analyse de Lyster & Saito (2010) trouve les « incitations à l'autocorrection » plus efficaces que la simple reformulation.
- **3 à 5 corrections prioritaires** par séance (celles qui gênent la compréhension ou qui reviennent), le reste en « détails ». Trop de corrections d'un coup noient l'apprenant.
- Explications courtes, avec la règle et un exemple. En anglais, elles sont rédigées en anglais simple adapté au niveau (c'est aussi de l'input).
- **Réglage « Langue des explications »** : anglais ou français, **sans valeur par défaut** : la question est posée au premier login (« Tu préfères les explications en anglais ou en français ? »), avant le test de positionnement. Modifiable ensuite dans les réglages.
- Quelle que soit la langue choisie, un bouton « expliquer en français » ponctuel reste disponible sur une correction qu'on ne comprend pas.
- Selon la langue maternelle, pistes connues priorisées dès le départ ; pour les francophones (Swan & Smith, *Learner English*) : /h/, /θ ð/, /ɪ/ vs /iː/, accent tonique, present perfect, faux amis (*actually*, *eventually*, *library*…), *since/for*.

### Test de positionnement
Au premier login : 3 minutes de parole + quelques questions, qui donnent un niveau CECRL estimé (A2 … C1) et un premier profil d'erreurs.

## 5 bis. Parcours et écrans

### Navigation (mobile d'abord)
Barre d'onglets en bas, 4 entrées, réglages dans l'en-tête (roue crantée) :

| Onglet | Contenu |
|---|---|
| **Aujourd'hui** (accueil) | La *séance du jour* prête à lancer, nombre de fiches dues, série de jours, reprise d'une séance interrompue |
| **Séances** | Les 7 autres types de séance, chacun avec le thème en cours (modifiable d'un geste) et une durée indicative |
| **Réviser** | Fiches dues (pastille avec le nombre) |
| **Progrès** | Niveau CECRL estimé, compétences en vert / orange / rouge, débit de parole, historique des séances (transcriptions relisibles) |

La langue de l'interface suit le réglage « langue des explications » (anglais ou français).

### Squelette commun à toutes les séances
1. **En-tête** : type de séance, puce du thème, étapes (ex. 2/3), bouton ✕ (quitter : la progression déjà faite est gardée).
2. **Consigne** : affichée et lue à voix haute (selon réglage), bouton ▶ pour la réentendre.
3. **Prise de parole** :
   - gros bouton micro au centre : **appui pour démarrer, appui pour arrêter** (pas d'appui maintenu, fatigant sur 3 min) ;
   - pendant l'enregistrement : onde sonore, chronomètre, bouton « recommencer » ;
   - lien discret **« Écrire plutôt »** (transports, open space) : même analyse, sans la partie prononciation.
4. **Attente** : indicateur bref ; la première réponse (réplique, ou passages soulignés de « À toi de corriger ») arrive en moins de 2 s ; l'analyse détaillée suit quelques secondes plus tard (§ 9 quater).
5. **Retour**, toujours dans cet ordre :
   1. **« À toi de corriger »** : ma transcription, les passages fautifs soulignés *sans* la correction ; je peux redire la phrase ou toucher « Voir la correction ». (Autocorrection d'abord, cf. § 5.)
   2. **Corrections prioritaires (3 à 5)** : carte par erreur : ma phrase → phrase corrigée, puce de catégorie, explication courte, ▶ et 🐢, bouton « Je pense que c'était correct » (contestation, sert au § 8). Chaque erreur devient une fiche de révision automatiquement.
   3. **Version plus naturelle** de tout le passage, avec ▶.
   4. **Prononciation** : mots douteux en puces ; toucher = écouter le modèle puis réessayer le mot.
   5. **Points positifs** (2-3 éléments concrets).
   6. **Détails** (replié) : erreurs mineures non prioritaires.
6. **Fin de séance** : durée, mots prononcés, débit (mots/min), fiches créées, compétences qui ont bougé, et la suggestion suivante (« Demain : prononciation de /ɪ/ »).

### Déroulé par type de séance

**Séance du jour** (~15 min, composée par l'appli)
- Écran d'aperçu : liste des 2 à 4 étapes (ex. « Révisions : 6 fiches → Prononciation : /ɪ/ vs /iː/ → Raconter : thème Tech ») ; chaque étape peut être passée.
- Enchaîne les écrans des types ci-dessous, puis une seule fin de séance.

**Raconter** (~5 min)
- Carte sujet : titre, 2-3 questions pour guider, 3 expressions utiles *cachées par défaut* (bouton « Un coup de pouce »).
- 30 s de préparation facultative (compte à rebours, passable), puis 1 à 3 min de parole.
- Retour complet, puis **« Redis-le mieux »** : même sujet une seconde fois en réemployant les corrections ; l'appli compare les deux essais (erreurs corrigées, débit).

**Fluidité 4/3/2** (~10 min)
- Même sujet en 3 tours : 4 min, 3 min, 2 min, minuteur bien visible ; changement de tour signalé par un son.
- **Aucune correction entre les tours** (on travaille la vitesse, pas la justesse).
- Fin : petit graphique débit / pauses / hésitations par tour, puis 1 ou 2 remarques seulement.

**Conversation / jeu de rôle** (~5-10 min)
- Carte scénario : situation, mon rôle, rôle de l'IA, **objectif** (ex. « obtenir une remise de 10 % sur le contrat »).
- Écran façon messagerie : bulles de l'IA (texte + voix), je réponds au micro ; bouton « Aide » (propose une phrase de départ).
- Les erreurs sont **signalées discrètement** (petit point sur ma bulle, consultable au toucher) sans couper la conversation.
- Fin : objectif atteint ou non, corrections prioritaires de toute la conversation, expressions utiles pour la prochaine fois.

**Écouter et reformuler** (~5-8 min)
- Lecteur audio, texte caché, **vitesse bien en vue** (puces 0,8× / 1× / 1,2× + réglage fin), retour arrière de 5 s.
- 2-3 questions de compréhension auxquelles je réponds à l'oral, puis « Résume ce que tu as entendu ».
- Ensuite le texte apparaît ; je touche les mots inconnus pour les ajouter à mes fiches.

**Prononciation** (~5 min)
- Cibles tirées de mon profil (sons, accent de mot, mots ratés).
- Étape 1 *écouter* : paire minimale entendue, je choisis (*ship* ou *sheep* ?).
- Étape 2 *dire* : mot, puis phrase ; résultat par mot ✅ / ⚠️ ; accent de mot visualisé (syllabe accentuée en gros).
- Étape 3 *shadowing* : phrase jouée, je la répète juste après (ou en même temps), à vitesse réglable.

**Vocabulaire et expressions** (~5 min)
- Fiche : définition simple en anglais ou phrase à trou (ou traduction si le français est choisi) ; je **dis** le mot (rappel actif).
- Puis « Fais une phrase avec » : je l'emploie à l'oral, retour court.
- La note de révision (à revoir / difficile / bon / facile) est déduite de la justesse et du temps de réponse ; je peux la corriger d'un geste.

**Grammaire ciblée** (~5 min)
- Carte règle très courte (2-3 lignes + 1 exemple), uniquement sur une de mes erreurs récurrentes.
- 5 à 8 micro-exercices oraux : transformer une phrase (« au present perfect »), corriger une phrase fautive, (si français choisi) traduire une phrase courte.
- Retour immédiat après chaque item.

### Réviser (onglet)
Mélange des fiches dues, tous types confondus (mots, expressions, phrases, sons), ~5 min ; bouton « Plus tard » qui garde les fiches pour la prochaine ouverture.

### Premier login et réglages
- Premier login : voir § 3 (mot de passe, Face ID, 3 questions d'accueil, test de positionnement, statistiques).
- **Réglages** : langue des explications, lecture automatique, lire aussi les explications, vitesse de la voix, vitesse des modèles de prononciation, accent US/UK, thèmes et registre, durée de séance par défaut, statistiques anonymes, adresse du serveur, passkeys (ajouter / supprimer), télécharger / supprimer mes données, se déconnecter.

### Écran admin (V1 minimal)
Liste des comptes (statut : invité, actif, désactivé), créer un compte, copier le lien d'invitation, réinitialiser, désactiver ; coût Claude du mois par utilisateur et plafond.

### États d'erreur
- Serveur injoignable : bandeau « Serveur injoignable. Vérifie que Tailscale est actif et que le Mac est allumé. » + bouton « Réessayer » ; ce qui a été enregistré localement est renvoyé automatiquement.
- Micro refusé : explication pas à pas pour l'autoriser dans Safari / Chrome.
- Plafond atteint : bandeau discret « Mode économique ce mois-ci ».

## 6. Thèmes (quel anglais je veux perfectionner)
Fondés sur les **domaines du CECRL** (Conseil de l'Europe : personnel, public, professionnel, éducatif) et sur l'**analyse des besoins** de l'apprentissage par tâches : on apprend mieux sur les situations qu'on vivra vraiment. D'où deux réglages au lieu d'une seule liste :

**A. Domaine** (1 à 3 au choix, pondérables) :
- Vie quotidienne et sociale (parler de soi, amis, loisirs, actualité)
- Voyage et séjours (transport, hôtel, restaurant, imprévus)
- Monde professionnel général (réunions, appels, e-mails, small talk, présentations)
- Business et management (négociation, vente, conduite de projet, recrutement)
- Finance et économie
- Tech, IT et télécoms (expliquer une architecture, un incident, un produit technique)
- Démarches et vie à l'étranger (administration, santé, logement)
- Études et examens (TOEIC, IELTS, TOEFL : format et vocabulaire)

**B. Situations / compétences de communication** (transversales, l'appli les varie) : raconter, décrire, expliquer un processus, argumenter et donner son avis, négocier, présenter, réagir à l'improviste, petite conversation.

Plus deux réglages : **registre** (soutenu / courant) et **variété** (anglais américain / britannique) pour les modèles de prononciation.

Le vocabulaire de chaque domaine s'appuie sur des listes de fréquence publiées (General Service List, Academic Word List de Coxhead, Business Service List) plutôt que sur des mots au hasard.

## 7. Modèle de l'apprenant (privé, par utilisateur)
- **Compétences** : une maîtrise par compétence de la taxonomie (§ 7.1), mise à jour après chaque séance (§ 7.2).
- **Fiches** : chaque erreur concrète devient une fiche (mot, expression, phrase, son), planifiée par **FSRS**, l'algorithme de répétition espacée libre utilisé par Anki. FSRS commence avec des réglages standards, puis **ajuste ses paramètres sur mon propre historique** une fois assez de révisions faites : c'est la première vraie « auto-amélioration », strictement personnelle.
- **Choix des séances** : les compétences les plus faibles et les fiches dues orientent le sujet et les exercices.
- **Progression** : écran par compétence (vert / orange / rouge), débit de parole, mots appris, niveau CECRL estimé dans le temps.

### 7.1 Taxonomie des compétences et des erreurs
Une liste **fixe et versionnée** (fichier `server/taxonomy.yaml`), dont Claude doit choisir les identifiants (sortie structurée : il ne peut pas inventer de catégorie). Une nouvelle catégorie n'entre que par une nouvelle version validée par l'admin (§ 8). Inspirations : codes d'erreurs du Cambridge Learner Corpus (Nicholls 2003) et outil ERRANT (Bryant et al. 2017) pour la grammaire et le lexique, descripteurs du CECRL pour la phonologie, la fluidité et le discours, *English Grammar Profile* (O'Keeffe & Mark 2017) pour le niveau CECRL auquel chaque structure est normalement maîtrisée.

Chaque erreur relevée est décrite sur **4 axes** :
1. **Compétence** (où) : identifiant de la liste ci-dessous ;
2. **Opération** (quoi) : mot manquant, mot en trop, mauvais mot / mauvaise forme, mauvais ordre ;
3. **Gravité** : *bloque la compréhension* / *gêne* / *mineure* ;
4. **Origine probable** : transfert de la langue maternelle (calque du français) ou erreur de développement ; sert aux explications (« en français on dit… »).

**G. Grammaire**
| Id | Compétence | Exemples d'erreurs typiques d'un francophone |
|---|---|---|
| `g.tense.perfect` | Present perfect vs prétérit | *I have seen him yesterday* |
| `g.tense.duration` | Durée : *for / since*, present perfect continu | *I work here since 2019* |
| `g.tense.simple_cont` | Simple vs continu | *I am thinking it's good* |
| `g.tense.future` | Futurs (*will*, *going to*, présent continu) | *I will see him tomorrow, it's planned* |
| `g.tense.conditional` | Conditionnels et *if* | *If I would know…* |
| `g.tense.reported` | Concordance, discours rapporté | |
| `g.verb.form` | Conjugaison (-s, irréguliers, participes) | *he go*, *I have went* |
| `g.verb.pattern` | Verbe + -ing / to / base | *suggest to do*, *avoid to go* |
| `g.verb.modal` | Modaux | *I must to go*, *can to* |
| `g.question_neg` | Questions, négations, auxiliaire *do* | *You know him?*, *I no like* |
| `g.passive` | Passif | |
| `g.agreement` | Accord sujet-verbe | *the people is* |
| `g.noun.count` | Dénombrable / indénombrable, pluriel | *informations*, *advices* |
| `g.article` | Articles *a / the / ∅* | *The life is hard* |
| `g.determiner` | Quantifieurs, possessifs | *much people*, *the my* |
| `g.pronoun` | Pronoms | *it* pour une personne |
| `g.preposition` | Prépositions (lieu, temps, dépendantes) | *depend of*, *at the morning* |
| `g.word_order` | Ordre des mots (adverbes, adjectifs) | *I like very much coffee* |
| `g.comparison` | Comparatifs, superlatifs | *more big* |
| `g.clause` | Relatives, subordonnées, connecteurs | *the man which* |

**L. Vocabulaire**
| Id | Compétence | Exemples |
|---|---|---|
| `l.word_choice` | Mauvais mot | *make a question* |
| `l.false_friend` | Faux amis | *actually* (= en fait), *eventually*, *library* |
| `l.collocation` | Collocations | *do a mistake*, *strong rain* |
| `l.phrasal` | Verbes à particule | *put on / put off* |
| `l.word_form` | Formation des mots | *economic / economical*, *interested / interesting* |
| `l.register` | Registre (trop familier / trop soutenu) | |
| `l.range` | Variété : mots de base surutilisés | *very good, very big, thing, do* |
| `l.domain` | Vocabulaire du thème choisi | lié aux listes de fréquence (§ 6) |

**P. Prononciation** (priorisée selon l'intelligibilité et la « charge fonctionnelle » : on travaille d'abord les sons dont la confusion change le sens)
| Id | Compétence | Exemples |
|---|---|---|
| `p.vowel.i` | /ɪ/ vs /iː/ | *ship / sheep*, *live / leave* |
| `p.vowel.other` | Autres voyelles (/æ/ /ʌ/ /ɑː/, /ʊ/ /uː/), diphtongues | *hat / hut*, *full / fool* |
| `p.vowel.schwa` | Voyelles réduites, schwa | *banana* |
| `p.cons.th` | /θ/ /ð/ | *three → tree / free*, *this → zis* |
| `p.cons.h` | /h/ omis ou ajouté | *I 'ate it* (*hate*) |
| `p.cons.r` | /r/ anglais | |
| `p.cons.final` | Finales : -ed (/t d ɪd/), -s, consonnes finales | *work-ed* en deux syllabes |
| `p.word_stress` | Accent de mot (le français accentue la fin) | *deVElopment*, *PHOtograph / phoTOgraphy* |
| `p.sentence_stress` | Rythme, mots accentués et formes faibles | *I CAN go* vs *I c'n go* |
| `p.intonation` | Intonation (questions, listes, emphase) | |
| `p.word` | Mot précis mal prononcé | niveau « fiche », rattaché à l'un des sons ci-dessus |

**F. Fluidité** (mesurée, pas « fautive »)
| Id | Mesure |
|---|---|
| `f.rate` | Débit (mots par minute, sans les hésitations) |
| `f.pauses` | Pauses silencieuses longues, en milieu de phrase |
| `f.fillers` | Hésitations (*euh, hum*, « euh » français) |
| `f.repairs` | Reprises et autocorrections |
| `f.run_length` | Longueur moyenne des segments sans pause |

**D. Discours et pragmatique**
| Id | Compétence |
|---|---|
| `d.coherence` | Organisation, liens logiques (*however, so, because*) |
| `d.task` | Répondre vraiment à la consigne, atteindre l'objectif (jeu de rôle) |
| `d.politeness` | Formules de politesse, adoucissement (*Could you…*, *I was wondering*) |
| `d.interaction` | Relancer, demander de répéter, gérer les tours de parole |

**W. Écrit** (uniquement en mode « Écrire plutôt »)
| Id | Compétence |
|---|---|
| `w.punctuation` | Ponctuation |
| `w.spelling` | Orthographe |
| `w.capitalisation` | Majuscules (*monday, english*) |

> Ponctuation à l'oral : elle n'existe pas dans la parole ; celle de la transcription est ajoutée par Whisper. Elle n'est donc **jamais notée à l'oral**, seulement en mode écrit. La correction de la ponctuation porte donc sur ce que l'utilisateur écrit.

### 7.2 Calcul de la maîtrise et des priorités
- **Preuves positives aussi** : à chaque analyse, Claude relève les erreurs *et* les **emplois corrects** des compétences en jeu (ex. un present perfect bien utilisé). Sans cela, la maîtrise ne ferait que baisser.
- **Maîtrise** par compétence : probabilité entre 0 et 1, mise à jour à chaque occasion observée (réussite ou erreur, pondérée par la gravité), selon un modèle de traçage des connaissances simple (type BKT). Affichage : rouge < 0,6, orange 0,6-0,85, vert > 0,85, et « pas assez de données » sous 5 occasions.
- **Point de départ** : le test de positionnement, plus des valeurs initiales plus basses sur les pièges connus de la langue maternelle (ex. `p.cons.th`, `g.tense.perfect`, `l.false_friend` pour un francophone).
- **Priorité** d'une compétence = (1 − maîtrise) × fréquence récente × gravité moyenne × poids pédagogique (charge fonctionnelle pour les sons, niveau CECRL visé pour la grammaire, lien avec mes thèmes pour le vocabulaire). Les 3 premières orientent la *séance du jour* et les exercices.
- **Fiches** : une erreur concrète (`p.word` « router », une collocation, une phrase) devient une fiche FSRS rattachée à sa compétence ; réussir la fiche est aussi une preuve positive pour la compétence.
- **Oubli** : une compétence non observée depuis longtemps voit sa maîtrise redescendre doucement, ce qui la fait revenir dans les séances.

## 7 bis. Réponses à l'oral et à l'écrit, vitesse réglable
L'appli répond **toujours à l'écrit et, en plus, à l'oral** (lecture automatique activable/désactivable).

**Ce qui est lu à voix haute**
- en anglais : le sujet, les répliques de la conversation, les textes d'écoute, la version corrigée et la version « plus naturelle », les modèles de prononciation ;
- les explications des corrections : **non lues par défaut** (réglage « lire aussi les explications »), dans la langue choisie pour les explications.
- Chaque phrase affichée a un bouton ▶ pour la réécouter, et un bouton 🐢 pour l'écouter une fois au ralenti.

**Vitesse**
- Réglage global de **0,5× à 2×** (pas de 0,1), appliqué à toute la voix de l'appli, sans déformer la hauteur de la voix. Mémorisé par utilisateur.
- Réglage séparé pour les **modèles de prononciation** (souvent utiles plus lents), et le 🐢 ponctuel ci-dessus.
- L'exercice *Écouter et reformuler* peut proposer d'augmenter progressivement la vitesse au fil des séances (entraînement de l'oreille à un débit natif).

**Voix**
- **Synthèse vocale neuronale locale sur le serveur** (modèle libre, type Kokoro) : voix naturelles, choix **américain / britannique**, gratuite, aucune donnée envoyée à un tiers. Le serveur produit un fichier audio que le client lit à la vitesse choisie.
- **Secours** : voix intégrées du navigateur (si le serveur de voix est indisponible), qualité variable selon l'appareil.

**Réactivité (le point qui agace)**
- Objectif : **moins de 2 s** entre la fin de ma prise de parole et le début de la réponse (réplique de conversation, ou premier retour « À toi de corriger »). L'analyse détaillée, plus lente, arrive ensuite (§ 9 quater).
- Moyens : la réponse de Claude est reçue en continu (streaming) et **chaque phrase est lue dès qu'elle est prête**, sans attendre la fin ; le texte s'affiche au fur et à mesure ; la correction détaillée arrive en second, après la réponse principale.
- Pas de pause artificielle entre les phrases ; l'utilisateur peut couper la voix ou passer à la suite à tout moment.

## 8. Amélioration du logiciel (« le modèle qui s'auto-améliore »)
Soyons clairs : on n'entraîne pas un modèle d'IA. Ce qui s'améliore, ce sont **les consignes données à Claude, la banque d'exercices et les réglages pédagogiques**. Et cela ne doit pas se faire seul sans contrôle, sinon la qualité peut dériver.
- **Signaux collectés (anonymes, agrégés)** : taux de réussite par type d'exercice et par niveau, fiches qui ne « prennent » jamais, corrections contestées par l'utilisateur (bouton « je pense que c'était correct »), durée et abandon des séances. **Aucun texte de transcription** dans ces statistiques.
- **Boucle d'amélioration** : une nouvelle version des consignes (prompts) ou d'un exercice est testée sur un jeu d'exemples de référence (évaluation automatique), puis activée par l'admin. Chaque correction garde la version de consigne qui l'a produite.
- **Consentement** : participation aux statistiques anonymes **désactivée par défaut**. Elle est proposée une fois après le premier login (« Aider à améliorer l'appli ? »), avec explication de ce qui est collecté ; modifiable à tout moment dans les réglages. Sans accord, aucune statistique de cet utilisateur n'est enregistrée, même anonyme.

## 9. Limites techniques assumées
- **Whisper corrige parfois les fautes en transcrivant** (il « normalise » vers un anglais correct, ce qu'une étude sur la parole d'apprenants a observé de façon marquée). Risque : des erreurs passent inaperçues. Parades : réglages pour une transcription mot à mot, conservation des hésitations, et, pour les exercices de prononciation, comparaison avec la phrase attendue (on sait ce que l'utilisateur devait dire).
- **La prononciation est estimée, pas mesurée finement** : confiance de Whisper par mot + écart avec la phrase attendue. Une notation phonème par phonème (Azure Speech, payant) reste une évolution possible.
- **Serveur sur le Mac** : l'appli ne marche que quand le Mac est allumé et réveillé.

## 9 bis. Coûts de l'IA et plafonds
- **L'API Claude est facturée à part** de l'abonnement claude.ai / Claude Code : compte sur la Claude Console, paiement à l'usage (crédits prépayés). L'appli ne consomme pas le quota de l'abonnement, et l'abonnement ne la paie pas.
- Transcription (Whisper) et voix (synthèse locale) : gratuites, elles tournent sur le serveur.
- **Estimation à vérifier en V1** (une séance ≈ 15 min ≈ 5 à 10 appels à Claude) :

| Répartition des modèles | Par séance | Par personne, 20 séances/mois | 5 personnes |
|---|---|---|---|
| Tout en Claude Opus 5.5 | ~0,25 à 0,60 $ | ~5 à 12 $ | ~25 à 60 $/mois |
| **Mixte (retenu)** : Opus pour l'analyse et la correction, Haiku 5.5 pour les répliques de conversation et la génération d'exercices | ~0,10 à 0,25 $ | ~2 à 5 $ | ~10 à 25 $/mois |

- **Décision : mixte.** Claude Opus 5.5 (`claude-opus-5-5`) pour l'analyse des prises de parole, les corrections et le test de positionnement ; Claude Haiku 5.5 (`claude-haiku-5-5`) pour les répliques de conversation, la génération d'exercices et de sujets, et le mode économique.
- Le mixte améliore aussi la **réactivité** : Haiku répond nettement plus vite, utile pour l'objectif « moins de 2 s » en conversation. Le choix du modèle est un réglage serveur par type d'appel, comparé sur des exemples de référence avant d'être adopté.
- **Mise en cache des consignes** (prompt caching) : les longues consignes fixes ne sont facturées en plein qu'une fois par période, ce qui réduit le coût d'entrée.
- **Plafonds** : budget mensuel par utilisateur (réglé par l'admin, par défaut 5 $), alerte à 80 %, au-delà l'appli passe en mode économique (Haiku seul) au lieu de bloquer ; plafond global côté Claude Console en filet de sécurité. Chaque appel enregistre ses jetons consommés, et l'écran admin affiche le coût par utilisateur (montants seulement, pas le contenu).

## 9 ter. Exploitation

### Le MacBook comme serveur
- Machine : MacBook Pro M3 Pro, 36 Go de mémoire : largement assez pour Whisper (`medium.en`, ~2 Go) et la synthèse vocale (~1 Go) chargés en permanence.
- **Veille, le vrai point faible d'un portable** : capot fermé, le Mac dort et l'appli est injoignable. Règles :
  - le serveur lance `caffeinate -s` : pas de veille **tant que le Mac est sur secteur**, même écran éteint ;
  - capot fermé, ça ne marche que branché à un écran externe (mode « clamshell ») ; sinon, accepter que l'appli soit indisponible quand le Mac est fermé ou sur batterie ;
  - si ça devient gênant pour les proches → passage au VPS (§ 10, V3).
- **Démarrage automatique** : le serveur est un service macOS (`launchd`, agent utilisateur) qui démarre à l'ouverture de session et redémarre tout seul s'il plante.
- **Exposition** : le serveur n'écoute que sur `127.0.0.1` ; seul `tailscale serve` le publie en HTTPS sur le réseau Tailscale. Rien n'est ouvert sur la box ni sur Internet. Les proches reçoivent un partage **du Mac seul**, limité par une règle d'accès Tailscale au seul port HTTPS.

### Secrets et configuration
- Fichier `server/.env` (droits 600, jamais versionné ; `server/.env.example` dans le dépôt, sans valeurs) : clé API Claude, identifiants SMTP Brevo, secret de signature des jetons, `ADMIN_EMAIL`, origine autorisée du client, plafonds de coût.
- Analyse automatique de secrets sur le dépôt (GitHub *secret scanning*, activé d'office sur un dépôt public) et mises à jour de dépendances proposées par Dependabot.

### Sauvegardes
- Base SQLite sauvegardée **chaque nuit à chaud** (sauvegarde en ligne SQLite, sans arrêter le serveur), plus une sauvegarde avant chaque mise à jour du serveur.
- Destination : un dossier synchronisé hors du Mac (iCloud Drive ou disque externe), **chiffré** (outil `age`), car la base contient des données personnelles (transcriptions).
- Rétention : 7 quotidiennes + 4 hebdomadaires (≈ 1 mois). Une suppression de compte disparaît donc des sauvegardes au bout d'un mois au plus (mention RGPD).
- **Test de restauration** mensuel par script (restaure dans un dossier temporaire et vérifie l'intégrité) ; l'écran admin affiche la date de la dernière sauvegarde réussie.
- Les clés de chiffrement des sauvegardes et le `.env` sont aussi rangés dans un gestionnaire de mots de passe (sans eux, une sauvegarde est inutilisable).

### Mises à jour
- **Client** : publié par GitHub Actions à chaque fusion sur `main` ; numéro de version dans le service worker (comme fodmap) ; bandeau « Nouvelle version disponible, recharger ».
- **Serveur** : script `deploy.sh` : sauvegarde → `git pull` → dépendances (`uv sync`) → migrations de base → redémarrage du service → vérification de santé ; retour arrière automatique si la vérification échoue.
- **Compatibilité** : le client envoie sa version d'API ; si le serveur est trop ancien ou trop récent, message clair au lieu d'erreurs bizarres.
- **Migrations de base** : scripts numérotés et versionnés (Alembic), jamais de modification manuelle.

### Supervision et journaux
- Point de santé `/health` : modèles Whisper et voix chargés, Claude joignable, espace disque, âge de la dernière sauvegarde. Résumé visible dans l'écran admin.
- Journaux structurés avec rotation (14 jours). **Jamais de transcription, d'audio, de mot de passe ni de jeton dans les journaux** : uniquement identifiant technique, type d'appel, durée, jetons consommés, erreurs.
- Alerte e-mail à l'admin (via Brevo) en cas de : sauvegarde en échec, plafond de coût global à 80 %, erreurs répétées vers Claude.

### Côté client : résilience
- L'interface est mise en cache (service worker) : l'appli s'ouvre même serveur éteint, avec le bandeau « Serveur injoignable ».
- Un enregistrement fait pendant une coupure est gardé dans le navigateur (IndexedDB) et envoyé au retour du serveur ; les fiches de révision dues sont mises en cache pour réviser hors connexion, résultats synchronisés ensuite.

### Passage au VPS (plus tard)
- Même code en conteneurs (Docker Compose) derrière Caddy (HTTPS automatique) ; base restaurée depuis la dernière sauvegarde.
- Les passkeys **ne sont pas touchées** : elles sont liées au domaine du client (`github.io`), pas à celui du serveur. Seule l'adresse du serveur change, poussée par une mise à jour du client.
- Sur un petit VPS sans GPU, Whisper `small.en` (plus rapide, un peu moins précis) à la place de `medium.en`.

## 9 quater. Données, API et appels à Claude (technique)

### Modèle de données (SQLite)
Toute table d'apprentissage porte `user_id` ; l'accès passe par une couche d'accès aux données qui **exige** l'utilisateur connecté (pas de requête « nue »), et des tests vérifient l'étanchéité entre comptes.

| Table | Contenu principal |
|---|---|
| `users` | id, email (unique), prénom, rôle (`admin` / `user`), statut (`invited` / `active` / `disabled`), langue maternelle, dates |
| `passwords` | user_id, hachage Argon2id, date de génération |
| `passkeys` | user_id, identifiant de la clé, clé publique, compteur, nom de l'appareil, dernière utilisation |
| `auth_tokens` | user_id, type (`invite` / `reset` / `refresh`), **hachage** du jeton, expiration, date d'usage |
| `settings` | user_id, langue des explications, lecture auto, lire les explications, vitesses (voix, prononciation), accent, thèmes et poids, registre, durée de séance, consentement statistiques (+ date), budget mensuel |
| `sessions` | user_id, type, thème, situation, début / fin, statut, mesures (durée, mots, débit) |
| `turns` | session, user_id, rang, rôle (`user` / `assistant`), mode (`voice` / `text`), transcription, mots horodatés avec confiance, chemin audio (vide par défaut, audio supprimé) |
| `analyses` | tour, user_id, modèle, version de consigne, version de taxonomie, résultat JSON, jetons, coût |
| `observations` | user_id, tour, compétence, résultat (`error` / `correct`), opération, gravité, origine, texte original / corrigé, explication, prioritaire, contestée |
| `skill_states` | user_id, compétence, maîtrise, nombre d'occasions, dernière observation |
| `cards` | user_id, compétence, type (mot, expression, phrase, son, grammaire), recto / verso, observation d'origine, état FSRS (stabilité, difficulté, échéance, répétitions, oublis) |
| `reviews` | carte, user_id, note, temps de réponse, date |
| `fsrs_params` | user_id, paramètres FSRS ajustés, date d'ajustement |
| `usage` | user_id, type d'appel, modèle, jetons entrée / sortie / cache, coût, date (sert aux plafonds) |
| `stats_events` | **sans user_id** : semaine, type d'exercice, tranche de niveau, résultat, version de consigne. Alimentée seulement si consentement. |
| `prompt_versions` | nom, version, empreinte, statut (`candidate` / `active` / `retired`), score d'évaluation |
| `admin_audit` | actions de l'admin (création, réinitialisation, désactivation) |

### Audio
- Enregistrement dans le navigateur (`MediaRecorder`) : AAC sous Safari / iPhone, Opus sous Chrome / Android. Le serveur convertit (ffmpeg) en 16 kHz mono pour Whisper.
- **Envoi par morceaux pendant que je parle** (toutes les ~5 s) : le serveur transcrit au fil de l'eau, si bien qu'à l'arrêt il ne reste que le dernier morceau à traiter (gain de latence).
- Voix de l'appli : le serveur produit un petit fichier audio par phrase (MP3/AAC, lisible partout), servi par une adresse temporaire liée à l'utilisateur ; le client applique la vitesse choisie à la lecture.

### API (`/api/v1`, JSON, jeton dans l'en-tête `Authorization`)
**Authentification**
| Méthode | Chemin | Rôle |
|---|---|---|
| POST | `/auth/invite/accept` | valide le jeton d'invitation, renvoie le mot de passe généré (une fois) et les jetons de session |
| POST | `/auth/login` | e-mail + mot de passe |
| POST | `/auth/passkey/register/options`, `/auth/passkey/register/verify` | créer une passkey (connecté) |
| POST | `/auth/passkey/login/options`, `/auth/passkey/login/verify` | se connecter par Face ID / Touch ID |
| POST | `/auth/refresh`, `/auth/logout` | renouveler / révoquer |
| POST | `/auth/reset/request` | demande de réinitialisation (réponse identique que le compte existe ou non) |
| POST | `/auth/reset/confirm` | valide le lien, renvoie le nouveau mot de passe (une fois) |

**Moi**
| Méthode | Chemin | Rôle |
|---|---|---|
| GET / PATCH | `/me/settings` | réglages |
| GET | `/me/progress` | compétences, niveau CECRL estimé, mesures dans le temps |
| GET | `/me/sessions`, `/me/sessions/{id}` | historique et transcriptions |
| GET | `/me/export` | télécharger toutes mes données (JSON) |
| DELETE | `/me` | supprimer mon compte et mes données |

**Séances et révisions**
| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/today` | séance du jour proposée, fiches dues |
| POST | `/sessions` | crée une séance (type, thème) → plan, sujet ou scénario |
| WS | `/sessions/{id}/live` | canal temps réel d'une séance (voir ci-dessous) |
| POST | `/sessions/{id}/turns` | tour en mode écrit (« Écrire plutôt ») |
| POST | `/sessions/{id}/end` | clôture → résumé de fin de séance |
| POST | `/observations/{id}/contest` | « Je pense que c'était correct » |
| GET | `/reviews/due` | fiches dues |
| POST | `/reviews/{card_id}` | réponse à une fiche (audio ou texte) → note déduite, modifiable |
| GET | `/tts/{id}` | audio d'une phrase de l'appli |

**Admin** : `GET/POST /admin/users`, `POST /admin/users/{id}/invite` (renvoie aussi le lien à copier), `POST /admin/users/{id}/reset`, `POST /admin/users/{id}/disable`, `DELETE /admin/users/{id}`, `GET /admin/usage`, `GET /admin/health`, `GET/POST /admin/prompts` (V2).

**Système** : `GET /health`, `GET /version` (version d'API, pour la compatibilité client / serveur).

### Canal temps réel d'une séance (WebSocket)
- Ouverture : le client envoie d'abord son jeton d'accès, puis les messages.
- **Client → serveur** : `audio.chunk` (binaire), `audio.end`, `text.turn`, `self_correction.retry` (audio), `control.skip`, `control.stop`.
- **Serveur → client** : `transcript.partial`, `transcript.final` (avec confiance par mot), `reply.delta` (texte qui arrive), `reply.audio` (adresse de l'audio d'une phrase), `feedback.spans` (passages à autocorriger), `feedback.full` (analyse complète), `metrics` (débit, pauses), `budget.notice`, `error`.

### Appels à Claude
| Appel | Modèle | Quand | Sortie |
|---|---|---|---|
| Génération de sujet / scénario / exercices | Haiku 5.5 | début de séance | JSON |
| Réplique de conversation | Haiku 5.5 | chaque tour de jeu de rôle, en continu | texte en streaming |
| **Repérage rapide** des passages fautifs | Haiku 5.5 | dès la transcription finale | JSON : passages à souligner |
| **Analyse complète** | Opus 5.5 | en parallèle du repérage rapide | JSON (schéma ci-dessous) |
| Test de positionnement | Opus 5.5 | premier login | niveau CECRL + profil initial |

- **Latence, honnêtement** : l'analyse complète par Opus prend plusieurs secondes (à mesurer, de l'ordre de 5 à 15 s). D'où le découpage : l'étape « À toi de corriger » s'affiche en ~1-2 s grâce au repérage rapide par Haiku, et l'analyse complète arrive pendant que j'essaie de me corriger. L'objectif « moins de 2 s » vaut pour les répliques de conversation et pour ce premier retour, pas pour l'analyse détaillée.
- **Contenu envoyé** : consignes fixes + taxonomie (en cache, § 9 bis) ; résumé de mon profil (niveau, 5 compétences les plus faibles, réglages) ; la transcription avec, pour chaque mot, la confiance de Whisper ; le contexte de l'exercice (phrase attendue s'il y en a une). **Jamais** l'e-mail ni le prénom.
- **Sortie structurée** (schéma JSON imposé, identifiants de compétence limités à la taxonomie) :

```json
{
  "self_correction": [{ "span": [12, 24], "hint": "Think about the time expression." }],
  "observations": [{
    "skill_id": "g.tense.perfect",
    "outcome": "error",
    "operation": "replace",
    "severity": "noticeable",
    "origin": "l1_transfer",
    "span": [12, 24],
    "original": "we have had",
    "corrected": "we had",
    "explanation": "\"Last week\" is a finished time: use the past simple.",
    "priority": true
  }],
  "natural_version": "Last week we had a three-hour outage on the core router…",
  "pronunciation": [{ "word": "three", "skill_id": "p.cons.th", "reason": "low_confidence", "heard_as": "tree" }],
  "positives": ["Clear structure: problem, fix, lesson learned."],
  "cards": [{ "kind": "expression", "skill_id": "g.tense.duration", "front": "Une panne de trois heures", "back": "a three-hour outage" }]
}
```
- Le serveur **valide** chaque réponse (schéma + identifiants connus) ; en cas d'échec, une nouvelle tentative, puis un retour simplifié plutôt qu'une erreur.
- Les candidats de prononciation sont d'abord calculés par le serveur (mots à faible confiance, écart avec la phrase attendue) ; Claude les trie (faux positifs dus au bruit, noms propres) et les rattache à un son de la taxonomie.

### Organisation du code
```
server/
├─ app/
│  ├─ api/          routes REST et WebSocket
│  ├─ auth/         invitations, mots de passe, passkeys, jetons
│  ├─ speech/       ffmpeg, Whisper, synthèse vocale
│  ├─ tutor/        appels à Claude, consignes versionnées, validation des sorties
│  ├─ learner/      taxonomie, maîtrise, priorités, FSRS
│  ├─ data/         modèles, accès filtré par utilisateur, migrations
│  └─ ops/          santé, journaux, sauvegardes, coûts
├─ prompts/         consignes versionnées (texte)
├─ taxonomy.yaml
├─ evals/           exemples de référence pour évaluer les consignes
└─ tests/
client/
├─ index.html, styles.css, manifest.webmanifest, service-worker.js
└─ js/              api.js, auth.js, recorder.js, player.js, screens/*.js
```

### Écarts assumés en V1 (étape 2)
- **Envoi de l'audio en une fois**, à la fin de la prise de parole (pas encore par morceaux ni par WebSocket). Mesuré sur le Mac : ~1 s de transcription pour 10 s de parole (`small.en`), soit ~15-25 s pour 2-3 minutes. Le découpage par morceaux viendra si l'attente gêne.
- **Voix du navigateur** (synthèse intégrée, vitesse réglable) en attendant la voix neuronale du serveur.
- **« À toi de corriger »** : indice par passage souligné ; redire seulement le passage à l'oral viendra plus tard (en attendant, « Redis-le mieux » refait tout le sujet).

### Écarts assumés en V1 (étape 3)
- **Exercices préparés à la demande** par Claude Haiku au début de chaque séance (~5 à 11 s d'attente), d'après les erreurs des 60 derniers jours ; sans données, d'après les pièges connus de la langue maternelle. Pas encore de banque d'exercices relus ni de calcul de maîtrise (étape 5).
- **Vérification des réponses** : d'abord locale (instantanée, sans coût) ; Claude Haiku seulement si la réponse n'est pas exactement attendue (grammaire, phrase libre).
- **Prononciation mesurée par l'intelligibilité** : un mot compte comme réussi quand Whisper le reconnaît. Ce n'est pas une évaluation phonétique : Whisper est peu fiable sur un mot court isolé (il entend par exemple « think » pour « sink »), d'où le travail des paires minimales à l'écoute seulement. Une vraie notation phonétique (GOP / modèle de phonèmes) viendra plus tard si besoin.

### Écarts assumés en V1 (étape 4)
- **Fluidité** : 4/3/2 minutes, ou 2/1,5/1 si la durée de séance choisie est sous 10 min. Les tours sont envoyés en arrière-plan pendant qu'on enchaîne ; pas de minuterie de préparation.
- **Écouter et reformuler** : lecture par la voix du navigateur, phrase par phrase. « Retour arrière de 5 s » est remplacé par « Phrase précédente », car la synthèse vocale ne permet pas de se déplacer dans le temps. Textes monologues seulement (pas encore de dialogue à deux voix).
- **Conversation** : réplique de Claude Haiku d'un bloc (pas de streaming), en général 1 à 3 s. L'erreur signalée sur une bulle est la plus importante seulement ; le bilan final (Opus) reprend toutes les répliques de l'apprenant en un seul texte.

## 10. Phasage proposé
1. **V1 (moi seul, Mac + Tailscale)** : **tout le cœur pédagogique** : auth complète (invitation, mot de passe, passkey) ; **les 8 types de séance** et tous les thèmes ; test de positionnement ; réponses orales et écrites avec vitesse réglable ; fiches FSRS ; progression. Construite dans cet ordre, pour pouvoir l'utiliser tôt :
   1. socle : auth, réglages, enregistrement + transcription, voix ;
   2. *Raconter* + correction + fiches ;
   3. *Vocabulaire*, *Prononciation*, *Grammaire ciblée* ;
   4. *Fluidité 4/3/2*, *Écouter et reformuler*, *Conversation / jeu de rôle* ;
   5. *Séance du jour*, test de positionnement, écran Progression.
2. **V2** : statistiques anonymes (sur accord) et boucle d'évaluation des consignes ; écran admin complet.
3. **V3** : ouverture aux proches (partage Tailscale), e-mails Brevo en production, VPS si le Mac éteint devient gênant.

## 11. Questions ouvertes
1. ~~Accès réseau~~ : **tranché, Tailscale** pour la phase Mac.
2. ~~Domaine~~ : **tranché, `github.io`** (domaine perso possible plus tard, au prix d'une passkey à recréer).
3. ~~E-mails~~ : **tranché, service d'envoi (Brevo de préférence)**. Resend exige un domaine vérifié pour écrire à d'autres que soi ; Brevo accepte une simple adresse d'expéditeur vérifiée. Sans domaine perso, la délivrabilité est moins bonne (risque de spam) : le lien d'invitation copiable par l'admin reste le plan B. Le serveur parle SMTP standard, donc changer de service = changer la configuration.
4. ~~Statistiques~~ : **tranché, uniquement après accord explicite** (désactivées par défaut).
5. ~~Volume~~ : **tranché, quelques proches** (moins de 10 personnes). Conséquences : SQLite suffit ; le Mac peut rester le serveur tant qu'il est allumé ; les proches accèdent au serveur via le **partage d'appareil Tailscale** (ils installent Tailscale avec leur propre compte, je partage uniquement le Mac) ; budget Claude : voir § 9 bis. Le VPS ne devient utile que si le Mac éteint devient gênant.

## Références
- Nation, P. (2007). *The four strands*. Innovation in Language Learning and Teaching 1(1), 2-13.
- Nation, I.S.P. & Newton, J. (2009). *Teaching ESL/EFL Listening and Speaking* (technique 4/3/2).
- Lyster, R. & Saito, K. (2010). *Oral feedback in classroom SLA: a meta-analysis*. Studies in Second Language Acquisition 32, 265-302.
- Lee, J., Jang, J. & Plonsky, L. (2015). *The effectiveness of second language pronunciation instruction: a meta-analysis*. Applied Linguistics.
- Munro, M. & Derwing, T. (1995). *Foreign accent, comprehensibility, and intelligibility*. Language Learning 45.
- Cepeda, N. et al. (2006). *Distributed practice in verbal recall tasks*. Psychological Bulletin 132.
- Roediger, H. & Karpicke, J. (2006). *Test-enhanced learning*. Psychological Science 17.
- Hu, M. & Nation, P. (2000). *Unknown vocabulary density and reading comprehension*. Reading in a Foreign Language 13.
- Swain, M. (1985/1995). Hypothèse de l'output. Long, M. (1996). Hypothèse de l'interaction. Ellis, R. (2003). *Task-based Language Learning and Teaching*.
- Swan, M. & Smith, B. (2001). *Learner English* (chapitre sur les francophones).
- Conseil de l'Europe (2020). *CECRL, volume complémentaire* (domaines et niveaux).
- Ye, J., Su, J. & Cao, Y. (2022). *A stochastic shortest path algorithm for optimizing spaced repetition scheduling*. KDD (origine de FSRS).
- Étude sur la transcription de la parole d'apprenants par Whisper, LET Journal of Central Japan (vol. 35).
- Nicholls, D. (2003). *The Cambridge Learner Corpus: error coding and analysis*. Corpus Linguistics 2003.
- Bryant, C., Felice, M. & Briscoe, T. (2017). *Automatic annotation and evaluation of error types for grammatical error correction* (ERRANT). ACL.
- O'Keeffe, A. & Mark, G. (2017). *The English Grammar Profile of learner competence*. International Journal of Corpus Linguistics 22(4).
- Corbett, A. & Anderson, J. (1995). *Knowledge tracing* (BKT). User Modeling and User-Adapted Interaction 4.
