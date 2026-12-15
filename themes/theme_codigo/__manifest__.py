# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Código Theme',
    'description': 'White paper, link blue and syntax magenta with monospace headings over a 3D wireframe terrain: a split intro, projects grid, skills in numbers, a timeline and contact. Suited for developers, freelancers and open-source projects.',
    'category': 'Theme/Personal',
    'summary': 'Developer, Portfolio, Open source, Documentation, Freelance',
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
        'static/description/codigo_description.webp',
        'static/description/codigo_screenshot.webp',
    ],
    'configurator_snippets': {
        'homepage': ['s_title_split', 's_mockup_image', 's_projects_grid_minimal', 's_numbers_list', 's_timeline', 's_cta_centered'],
    },
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}
