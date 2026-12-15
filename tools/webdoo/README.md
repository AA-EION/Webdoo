# Herramientas de reducción de Webdoo

| Archivo | Para qué |
| --- | --- |
| `keep.txt` | Módulos de primer nivel que Webdoo conserva |
| `exclude.txt` | Módulos auto_install que no se conservan aunque sus dependencias estén |
| `prune.py` | Calcula lo que se conserva y poda el resto (`--check`, `--apply`, `--list`) |
| `sync_upstream.sh` | Fusiona una rama de Odoo y vuelve a podar |
| `smoke_test.sh` | Instala todo lo conservado en una base nueva y falla ante errores |
| `theme_qa.py`, `theme_qa.js` | Revisión visual de los temas de Webdoo en sitios reales (contraste WCAG AA, texto sobre fotos, formas bajo el texto; escritorio y teléfono) |
| `build_3d.sh` | Empaqueta three.js y las escenas de `webdoo_3d` en `static/lib/webdoo_3d.min.js` |
| `PATCHES.md` | Cambios de Webdoo sobre archivos de Odoo, a revisar en cada fusión |

Para añadir un módulo de Odoo a Webdoo: agrégalo a `keep.txt`, recupéralo con
`git checkout odoo/<rama> -- addons/<módulo>` y corre `prune.py --check` y
`smoke_test.sh`.
