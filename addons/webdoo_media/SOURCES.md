# Sources

Written for Webdoo. No code was copied; these public documents were studied:

| What | Source | License / terms |
| --- | --- | --- |
| Openverse image search and detail API (anonymous use, `license_type`) | api.openverse.org/v1 documentation | API free to use; each image has its own CC license, stored on the attachment |
| Wikimedia Commons search (`generator=search`, `imageinfo`, `extmetadata`) and the User-Agent policy | MediaWiki Action API documentation, Wikimedia User-Agent policy | API free to use; each file has its own free license |
| Iconify search, collections and SVG API | iconify.design API documentation (the API server is MIT and can be self-hosted) | each icon set has its own open source license; only permissive ones are offered |
| How the image dialog talks to its library and makes SVGs follow the theme | Odoo's `html_editor` (`image_selector.js`, `controllers/main.py`), LGPL-3 | same routes and answer shape, overridden by inheritance |
