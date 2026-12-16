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
            'website_set_block_options', 'website_set_animation', 'website_list_areas', 'website_set_rich_text',
            'website_set_embed_code', 'website_save_custom_block', 'website_list_option_values', 'website_set_video',
            'website_set_map', 'website_get_form', 'website_set_form', 'website_add_form_field',
            'website_set_form_field',
            # sitio
            'website_add_language', 'website_set_translations', 'website_save_redirect', 'website_list_media',
            'website_set_robots', 'website_set_settings',
            # administración
            'users_save', 'mcp_save_policy', 'mcp_revoke_client', 'settings_set', 'company_set', 'mail_save_server',
            'modules_install', 'modules_save_source',
        ]
        missing = [name for name in expected if name not in tools]
        self.assertFalse(missing, f"missing MCP tools: {missing}")


@tagged('post_install', '-at_install')
class TestOneMcpServer(TransactionCase):
    """Los módulos declaran herramientas; solo webdoo_mcp sirve MCP."""

    def test_no_module_serves_its_own_mcp(self):
        from odoo.tools import webdoo_mcp_policy  # noqa: PLC0415
        addons = os.path.dirname(get_module_path('webdoo_mcp'))
        for name in sorted(os.listdir(addons)):
            path = os.path.join(addons, name)
            if os.path.isfile(os.path.join(path, '__manifest__.py')):
                with self.subTest(module=name):
                    self.assertEqual(webdoo_mcp_policy.check_module_dir(path), [])

    def test_zip_with_an_mcp_server_is_refused(self):
        import io  # noqa: PLC0415
        import zipfile  # noqa: PLC0415

        from odoo.tools import webdoo_package  # noqa: PLC0415
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr('my_agent/__manifest__.py', "{'name': 'Agent', 'version': '20.0.1.0.0', "
                             "'depends': ['website'], 'external_dependencies': {'python': ['fastmcp']}}")
            archive.writestr('my_agent/__init__.py', 'from . import controllers\n')
            archive.writestr('my_agent/controllers.py', "from odoo import http\n\nclass A(http.Controller):\n"
                             "    @http.route('/mcp/agent', type='http', auth='public')\n"
                             "    def agent(self):\n        return ''\n")
        with self.assertRaises(webdoo_package.PackageError) as caught:
            webdoo_package.inspect_zip(buffer.getvalue(), series='20.0')
        text = '\n'.join(caught.exception.errors)
        self.assertIn('fastmcp', text)
        self.assertIn('/mcp/agent', text)

    def test_mcp_routes_belong_to_webdoo_mcp(self):
        from odoo.addons.webdoo_mcp.models.ir_http import (  # noqa: PLC0415
            _endpoint_module,
            only_webdoo_mcp,
        )
        routing_map = self.env['ir.http'].routing_map()
        rules = [rule for rule in routing_map.iter_rules() if rule.rule == '/mcp']
        self.assertTrue(rules)
        for rule in rules:
            self.assertEqual(_endpoint_module(rule.endpoint), 'webdoo_mcp')

        def foreign():
            pass
        foreign.__module__ = 'odoo.addons.my_agent.controllers.main'
        with self.assertLogs('odoo.addons.webdoo_mcp.models.ir_http', 'ERROR'):
            urls = [url for url, _e in only_webdoo_mcp([('/mcp', foreign), ('/mcp/oauth/token', foreign),
                                                        ('/agent', foreign)])]
        self.assertEqual(urls, ['/agent'])
