# Consignes d'audit

Page lue par l'auditeur seulement. Copier la demande utile, puis donner le diff et les critères du lot.

Un défaut est **majeur** s'il est reproductible, dans un usage prévu, avec une conséquence réelle. Le reste est mineur. Un verdict négatif sans défaut majeur prouvé ne bloque pas la livraison.

## Audit d'une PR

> Lecture seule. Lis le diff et les critères fournis. Ne donne aucune note. Choisis les trois endroits les plus risqués et essaie de les casser. Pour chaque défaut : fichier, ligne, scénario exact, conséquence, preuve. Classe-le majeur seulement s'il est reproductible dans un usage prévu. Signale tous les défauts en une seule fois. Dis ce que tu as lu, lancé et non vérifié. Ne t'appuie sur aucun ancien audit.

## Audit du dépôt entier

> Lecture seule, sans note. Ignore les anciens audits et les « DONE » des cahiers. Pour chaque partie : à quoi sert-elle, qui l'utilise vraiment, que perd-on si on la supprime ? Liste ce qui ne devrait plus exister et les défauts prouvés, puis les questions que seul le propriétaire peut trancher.
