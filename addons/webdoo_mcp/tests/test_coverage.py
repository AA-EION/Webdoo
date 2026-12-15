# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Cobertura total: cada módulo de Webdoo expone sus funciones por MCP y las
herramientas del constructor hacen lo mismo que el editor."""
import os

from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged

from odoo.addons.webdoo_mcp.tools import TOOLS, installed_tools

# Módulos de Webdoo sin herramientas propias, y dónde está su cobertura.
COVERED_ELSEWHERE = {
    'webdoo_backend': "the dashboard only shows data that other tools return (usage_report, website_visit_stats, "
                      "website_health_check, deploy_status)",
    'webdoo_performance': "its only setting (webdoo_page_cache_minutes) is in settings_get / settings_set",
}


@tagged('post_install', '-at_install')
class TestWebdooMcpCoverage(TransactionCase):

    def test_every_webdoo_module_declares_tools(self):
        """Un módulo webdoo_* nuevo debe declarar sus herramientas MCP (o explicar aquí dónde están)."""
        addons = os.path.dirname(get_module_path('webdoo_mcp'))
        modules = sorted(name for name in os.listdir(addons) if name.startswith('webdoo_')
                         and os.path.isfile(os.path.join(addons, name, '__manifest__.py')))
        with_tools = {tool.module for tool in TOOLS.values()}
        for module in modules:
            with self.subTest(module=module):
                self.assertTrue(module in with_tools or module in COVERED_ELSEWHERE,
                                f"{module} has no MCP tools; declare them with @mcp_tool (see doc/webdoo/mcp.md)")

    def test_builder_areas_are_covered(self):
        """Lo que el editor y la administración pueden hacer tiene herramienta."""
        tools = installed_tools(self.env)
        expected = [
            # diseño y temas
            'website_list_themes', 'website_apply_theme', 'website_get_design', 'website_set_design',
            'website_set_header_footer_options', 'website_set_logo',
            # bloques
            'website_list_block_types', 'website_list_blocks', 'website_insert_block', 'website_move_block',
            'website_remove_block', 'website_set_text', 'website_set_image', 'website_set_link',
            'website_set_block_options', 'website_set_animation',
            # sitio
            'website_add_language', 'website_set_translations', 'website_save_redirect', 'website_list_media',
            'website_set_robots', 'website_set_settings',
            # administración
            'users_save', 'mcp_save_policy', 'mcp_revoke_client', 'settings_set', 'company_set', 'mail_save_server',
            'modules_install', 'modules_save_source',
        ]
        missing = [name for name in expected if name not in tools]
        self.assertFalse(missing, f"missing MCP tools: {missing}")
