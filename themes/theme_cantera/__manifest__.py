# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Cantera Theme',
    'description': 'Concrete greys with a safety-orange accent, square buttons and condensed industrial headings; a project grid, numbers and the process step by step. Suited for builders, architects and engineers.',
    'category': 'Theme/Services',
    'summary': 'Construction, Architecture, Engineering, Renovation, Real estate',
    'sequence': 300,
    'version': '1.0.0',
    'depends': ['website'],
    'data': [
        'data/generate_primary_template.xml',
        'data/ir_asset.xml',
    ],
    'images': [
        'static/description/cantera_description.webp',
        'static/description/cantera_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_cover', 's_numbers_showcase', 's_process_steps', 's_images_wall', 's_text_image', 's_references', 's_call_to_action'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
