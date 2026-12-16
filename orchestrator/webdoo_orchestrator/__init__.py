# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Webdoo Orchestrator: despliega, actualiza y respalda UNA instancia de Webdoo.

Principios de seguridad:

* Solo toca lo que pertenece a su instancia: contenedores y volúmenes con la
  etiqueta ``webdoo.instance=<instancia>`` o rutas bajo las carpetas de la
  instancia. Nunca el Postgres del servidor ni volúmenes de otro software.
* API cerrada: un conjunto fijo de acciones, firmadas con HMAC, sin ejecutar
  comandos arbitrarios. Los comandos se arman como listas, nunca con shell.
* Webdoo no se actualiza a sí mismo: el código de la instancia y de sus
  módulos solo lo cambia el orquestador, con respaldo previo y vuelta atrás
  automática si la prueba de humo falla.
"""
# Versioned on its own (tags ``orchestrator-v<version>``): one orchestrator
# serves every Webdoo series, so a release of an old series never moves it back.
__version__ = '1.0.0'
