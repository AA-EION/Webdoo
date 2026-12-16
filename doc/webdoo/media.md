# Free photos and icons (`webdoo_media`)

The editor's image dialog finds free pictures with no account, key or setup.

* **Free photos**: Openverse, the open index of openly licensed images
  (Wikimedia Commons, Flickr, museums). Only licenses that allow commercial use
  and changes are asked for. If Openverse does not answer (its anonymous quota
  is small), Wikimedia Commons is searched directly. With a Pexels key (AI
  engine settings, `webdoo_ai`), Pexels comes first.
* **Free icons**: Iconify, over 200 000 open source icons, monotone only and
  only from sets with a permissive license. They are drawn in the theme's
  first color and stay dynamic like Odoo's illustrations: changing the theme
  colors changes them.

Every saved picture is a public attachment with its credit (source, title,
author, license and original page) in the `webdoo_media_*` fields of
`ir.attachment`, visible in its form. The public page `/media-credits` lists
them; link it from the footer when a license (CC BY, CC BY-SA) asks for credit.

Ids sent by the browser are only ids (`openverse:<uuid>`, `wikimedia:<page id>`,
`iconify:<set>:<icon>`): the server asks the provider for the file address, so
the dialog cannot be used to fetch other addresses. Icons are cleaned (no
scripts, event handlers or outside references) before they are stored.

Self-hosting: the system parameters `webdoo_media.openverse_endpoint`,
`webdoo_media.wikimedia_endpoint` and `webdoo_media.iconify_endpoint` point to
another copy of each API (the Iconify API server is open source).

MCP: `website_search_free_media` and `website_add_free_media` (gate `files`),
then `website_set_image` with the returned `src`.
