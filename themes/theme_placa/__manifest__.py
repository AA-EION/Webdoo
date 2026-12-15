# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Placa Theme',
    'description': 'Hardware and electronics lab style: circuit traces with running pulses beside the intro, solder-mask green and gold, slab monospace headings and lab photographs.',
    'category': 'Theme/Electronics',
    'summary': 'Electronics, Hardware, Repair, IoT, Engineering lab',
    'sequence': 300,
    'version': '1.0.0',
    'depends': ['website'],
    'data': [
        'data/generate_primary_template.xml',
        'data/ir_asset.xml',
        'views/images_library.xml',
        'views/homepage_customizations.xml',
    ],
    'images': [
        'static/description/placa_description.webp',
        'static/description/placa_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_striped_top', 's_services_pack', 's_process_steps', 's_numbers_inline', 's_faq_collapse', 's_cta_mobile'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
