# Site personnel d'Abel Aussant

Site statique bilingue (anglais par défaut, français sous `/fr/`), publié sur GitHub Pages.

## Organisation

| Dossier / fichier | Rôle |
| --- | --- |
| `content/` | **Tout ce qui se modifie au quotidien** : textes, publications, cours, CV |
| `static/` | Feuille de style, portrait, polices, PDF du CV (copiés tels quels) |
| `build.py` | Assemble le tout en pages HTML dans `_site/` |
| `CV/` | Sources du CV (ODT) et exports PDF |
| `.github/workflows/deploy.yml` | Publication automatique à chaque `git push` |

Le dossier `_site/` est un produit : il n'est pas versionné, ne rien y modifier à la main.

## Modifier le contenu

| Pour changer… | Ouvrir… |
| --- | --- |
| la biographie, les textes d'introduction, les intitulés | `content/texts.en.toml` et `content/texts.fr.toml` |
| les publications et communications | `content/research.toml` |
| les enseignements | `content/teaching.toml` |
| la formation, les expériences, les compétences | `content/cv.toml` |
| l'adresse du site, l'e-mail, les profils (Scholar, ORCID…) | `content/site.toml` |

Mise en forme disponible dans tous les textes : `*italique*`, `**gras**`, `[texte](https://adresse)`.
Une ligne vide sépare deux paragraphes. En français, les espaces insécables devant `: ; ? !`
et dans les guillemets sont posées automatiquement.

Une publication n'est saisie qu'une fois (dans `research.toml`) et apparaît dans les deux langues.

## Prévisualiser

```powershell
python build.py
```

```powershell
python -m http.server 4173 --directory _site
```

Puis ouvrir <http://localhost:4173>. Python 3.11 ou plus récent, rien à installer.

## Publier

Un `git push` sur la branche `main` suffit : GitHub régénère et publie le site (une à deux minutes).
Réglage à faire une seule fois dans le dépôt : **Settings → Pages → Source : « GitHub Actions »**.

## Mettre à jour le CV en PDF

Exporter l'ODT en PDF depuis LibreOffice, puis remplacer `static/cv/abel-aussant-cv-fr.pdf`
ou `static/cv/abel-aussant-cv-en.pdf` (garder ces noms : les liens du site pointent dessus).

## Référencement : à faire au moment de la mise en ligne

1. Rédiger les textes, puis passer `draft = false` dans `content/site.toml`.
   Tant que `draft = true`, les pages demandent à Google de **ne pas** les indexer.
2. Déclarer le site dans [Google Search Console](https://search.google.com/search-console),
   coller le code de vérification dans `google_site_verification` (`content/site.toml`),
   puis y soumettre `sitemap.xml`.
3. Faire pointer vers le site les pages qui comptent déjà pour Google : page du CRIS,
   profil Google Scholar (champ « page d'accueil »), ORCID, HAL, SocArXiv, réseaux sociaux.
   Ajouter ces profils dans `content/site.toml` (bloc `[[profiles]]`) : ils sont alors
   déclarés à Google comme appartenant à la même personne.
4. Si le site passe sur un nom de domaine personnel : changer `base_url` dans
   `content/site.toml`, renseigner le domaine dans Settings → Pages → Custom domain,
   puis créer chez le registraire les enregistrements DNS indiqués par GitHub.
   Aucun fichier `CNAME` à ajouter : le site est publié par GitHub Actions.
