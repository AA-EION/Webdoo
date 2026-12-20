Contributing to Webdoo
======================

Webdoo is developed by [Issen Software Group](https://issensoftware.com) on
[GitHub](https://github.com/AA-EION/Webdoo). Questions about contributing:
[contactus@issensoftware.com](mailto:contactus@issensoftware.com).

* Open pull requests against the current version branch of
  [AA-EION/Webdoo](https://github.com/AA-EION/Webdoo). Use the pull request
  description to explain the change; there is no need to open an issue as well.
* Search for duplicates before reporting an issue, and describe the steps to
  reproduce it.
* Report security issues privately, as explained in [SECURITY.md](SECURITY.md).
* Every change to a file that comes from Odoo must be listed in
  [tools/webdoo/PATCHES.md](tools/webdoo/PATCHES.md), so that it can be kept
  when Webdoo follows a new Odoo version.
* New modules follow the [module guidelines](doc/webdoo/module-guidelines.md).

Developer Certificate of Origin
-------------------------------

Every commit must be signed off: it certifies that you wrote the change, or
have the right to submit it, under the license of the project, as stated in
the [Developer Certificate of Origin 1.1](https://developercertificate.org/).
Add the line with `git commit -s`:

```
Signed-off-by: Your Name <you@example.com>
```

The name and email must match the commit author. A pull request whose commits
are not signed off cannot be merged (the `DCO` check tells which ones).

License
-------

Contributions are published under the LGPL-3.0, the license of Webdoo (see
[LICENSE](LICENSE) and [COPYRIGHT](COPYRIGHT)). Third-party code and assets
must come with a compatible license, listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

`doc/cla/` holds the Contributor License Agreement of Odoo S.A. for
contributions to Odoo itself; it does not apply to Webdoo.

Changes that belong to Odoo itself (bugs that also exist in Odoo) are better
contributed upstream, following
[Odoo's contribution guidelines](https://github.com/odoo/odoo/wiki/Contributing).
