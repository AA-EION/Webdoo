# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Raíz Theme',
    'description': 'Warm green and sun yellow, friendly humanist type: a banner, the mission, numbers of impact, the team, stories and a donate call to action. Suited for foundations, NGOs and community groups.',
    'category': 'Theme/Community',
    'summary': 'Nonprofit, Foundation, Community, Charity, NGO',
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
        'static/description/raiz_description.webp',
        'static/description/raiz_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_empowerment', 's_big_number', 's_image_text', 's_timeline', 's_quotes_carousel', 's_call_to_action'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
