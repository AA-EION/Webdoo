#!/usr/bin/env python3
# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Webdoo themes: generate the theme modules of ``themes/`` from their specs.

Every Webdoo theme is made only of what the website builder already has:
color palettes, font stacks, header and footer templates, button and input
shapes, and the standard website snippets for the configurator's homepage.
No theme ships its own snippet, JavaScript or feature, so a site built with one
keeps working with any other theme and stays portable to Odoo.

Fonts are system font stacks (from Modern Font Stacks, CC0): nothing is loaded
from Google Fonts or any other server, and they weigh nothing.

    python3 tools/webdoo/themes.py            # (re)write themes/theme_<slug> for every spec
    python3 tools/webdoo/themes.py --check    # fail if a spec uses an unknown snippet or template

Previews for the configurator (``static/description/preview.html``) and the
screenshots are produced afterwards by ``tools/webdoo/theme_previews.py``.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
THEMES = ROOT / 'themes'
WEBSITE = ROOT / 'addons' / 'website'

# Modern Font Stacks (https://modernfontstacks.com, CC0): fonts already on the
# visitor's device, no download.
FONTS = {
    'System UI': "(system-ui, sans-serif)",
    'Neo-Grotesque': "(Inter, Roboto, 'Helvetica Neue', 'Arial Nova', 'Nimbus Sans', Arial, sans-serif)",
    'Humanist': "(Seravek, 'Gill Sans Nova', Ubuntu, Calibri, 'DejaVu Sans', source-sans-pro, sans-serif)",
    'Geometric Humanist': "(Avenir, Montserrat, Corbel, 'URW Gothic', source-sans-pro, sans-serif)",
    'Classical Humanist': "(Optima, Candara, 'Noto Sans', source-sans-pro, sans-serif)",
    'Industrial': "(Bahnschrift, 'DIN Alternate', 'Franklin Gothic Medium', 'Nimbus Sans Narrow', sans-serif-condensed, sans-serif)",
    'Rounded Sans': "(ui-rounded, 'Hiragino Maru Gothic ProN', Quicksand, Comfortaa, Manjari, 'Arial Rounded MT', 'Arial Rounded MT Bold', Calibri, source-sans-pro, sans-serif)",
    'Transitional': "(Charter, 'Bitstream Charter', 'Sitka Text', Cambria, serif)",
    'Old Style': "('Iowan Old Style', 'Palatino Linotype', 'URW Palladio L', P052, serif)",
    'Didone': "(Didot, 'Bodoni MT', 'Noto Serif Display', 'URW Palladio L', P052, Sylfaen, serif)",
    'Slab Serif': "(Rockwell, 'Rockwell Nova', 'Roboto Slab', 'DejaVu Serif', 'Sitka Small', serif)",
    'Antique': "(Superclarendon, 'Bookman Old Style', 'URW Bookman', 'URW Bookman L', 'Georgia Pro', Georgia, serif)",
    'Handwritten': "('Segoe Print', 'Bradley Hand', Chilanka, TSCu_Comic, casual, cursive)",
    'Monospace Code': "(ui-monospace, 'Cascadia Code', 'Source Code Pro', Menlo, Consolas, 'DejaVu Sans Mono', monospace)",
    'Monospace Slab': "('Nimbus Mono PS', 'Courier New', monospace)",
}

# Button / input shapes, by name.
SHAPES = {
    'square': {'btn-border-radius': '0', 'btn-border-radius-sm': '0', 'btn-border-radius-lg': '0',
               'input-border-radius': '0', 'input-border-radius-sm': '0', 'input-border-radius-lg': '0'},
    'soft': {'btn-border-radius': '.375rem', 'btn-border-radius-sm': '.25rem', 'btn-border-radius-lg': '.5rem',
             'input-border-radius': '.375rem', 'input-border-radius-sm': '.25rem', 'input-border-radius-lg': '.5rem'},
    'round': {'btn-border-radius': '.75rem', 'btn-border-radius-sm': '.5rem', 'btn-border-radius-lg': '1rem',
              'input-border-radius': '.75rem', 'input-border-radius-sm': '.5rem', 'input-border-radius-lg': '1rem'},
    'pill': {'btn-border-radius': '10rem', 'btn-border-radius-sm': '10rem', 'btn-border-radius-lg': '10rem',
             'input-border-radius': '10rem', 'input-border-radius-sm': '10rem', 'input-border-radius-lg': '10rem'},
}
PADDING = {
    'compact': {'btn-padding-y': '.375rem', 'btn-padding-x': '.75rem', 'btn-padding-y-lg': '.5rem', 'btn-padding-x-lg': '1rem'},
    'normal': {'btn-padding-y': '.5rem', 'btn-padding-x': '1.25rem', 'btn-padding-y-lg': '.75rem', 'btn-padding-x-lg': '1.75rem'},
    'large': {'btn-padding-y': '.75rem', 'btn-padding-x': '1.75rem', 'btn-padding-y-lg': '1rem', 'btn-padding-x-lg': '2.5rem'},
}


def T(slug, name, category, summary, description, palettes, font, headings, header, footer, homepage,
      shape='soft', padding='normal', links='default', underline='hover', layout='full', navbar=None,
      buttons=None, header_size=None, base_size=None):
    return dict(slug=slug, name=name, category=category, summary=summary, description=description,
                palettes=palettes, font=font, headings=headings, header=header, footer=footer,
                homepage=homepage, shape=shape, padding=padding, links=links, underline=underline,
                layout=layout, navbar=navbar or font, buttons=buttons or font, header_size=header_size,
                base_size=base_size, art=None, values={})


def S(name, cc=None, pt=None, pb=None, shape=False, title=None, height=None):
    """A homepage block and how the theme styles it, with the builder's own options only.

    cc: color combination 1-5 (o_cc1..o_cc5); pt/pb: padding (multiple of 8);
    shape: background shape ``('Wavy/01', {'c5': 'next'})`` (a color is an
    ``o-color-N`` index or 'next'/'prev' for the background of the next or
    previous block, to join them), or ``None`` to remove the block's shape;
    title: text of the block's main heading; height: 'full' or 'half' screen.
    """
    return dict(name=name, cc=cc, pt=pt, pb=pb, shape=shape, title=title, height=height)


def P(c1, c2, c3, c4, c5, dark=False, menu=1, footer=5, copyright=None):
    """A palette: c1 accent, c2 second accent, c3 light/alt background, c4 background, c5 text."""
    return dict(colors=(c1, c2, c3, c4, c5), dark=dark, menu=menu, footer=footer, copyright=copyright)


SPECS = [
    T('atelier', "Atelier", 'Theme/Fashion', "Fashion, Design, Studio, Boutique, Luxury",
      "Editorial layout with a big cover, a wall of images and a quiet palette of ivory and ink; tall "
      "Didone headings over a clean sans body. Suited for fashion brands, design studios and boutiques.",
      [P('#111111', '#b49a7a', '#f4efe8', '#fbf9f6', '#151515'), P('#2b2b2b', '#c8a96b', '#efe9df', '#ffffff', '#1d1d1d'),
       P('#e9e2d6', '#b49a7a', '#1f1f1f', '#111111', '#f4efe8', dark=True, menu=4, footer=4)],
      'Neo-Grotesque', 'Didone', 'boxed', 'minimalist',
      ['s_cover', 's_images_wall', 's_text_image', 's_title', 's_image_text', 's_cta_centered'],
      shape='square', padding='large', links='underline', underline='never'),
    T('brisa', "Brisa", 'Theme/Health and Fitness', "Spa, Wellness, Yoga, Beauty, Massage",
      "Soft sea-glass palette, rounded buttons and airy sections: a banner, features, a timeline of the "
      "visit and the opening hours. Suited for spas, yoga studios and wellness centers.",
      [P('#4f8f86', '#d9a88c', '#eef5f3', '#ffffff', '#2c3e3b'), P('#7b9e89', '#e4b7a0', '#f3f0ea', '#ffffff', '#33403a'),
       P('#6d8fa6', '#e8c6b0', '#eef3f6', '#ffffff', '#2d3a44')],
      'Humanist', 'Rounded Sans', 'default', 'centered',
      ['s_banner', 's_features', 's_text_image', 's_timeline', 's_opening_hours_alt', 's_quotes_carousel', 's_cta_box'],
      shape='pill', padding='normal'),
    T('cantera', "Cantera", 'Theme/Services', "Construction, Architecture, Engineering, Renovation, Real estate",
      "Concrete greys with a safety-orange accent, square buttons and condensed industrial headings; a "
      "project grid, numbers and the process step by step. Suited for builders, architects and engineers.",
      [P('#e36414', '#495057', '#f1f3f5', '#ffffff', '#212529'), P('#f4a261', '#2a9d8f', '#eef1f0', '#ffffff', '#22303c'),
       P('#e36414', '#adb5bd', '#2b2f33', '#1c1f22', '#f1f3f5', dark=True, menu=4, footer=4)],
      'Neo-Grotesque', 'Industrial', 'stretch', 'mega_links',
      ['s_cover', 's_numbers_showcase', 's_process_steps', 's_images_wall', 's_text_image', 's_references', 's_call_to_action'],
      shape='square', padding='large', header_size='1.05rem'),
    T('cumbre', "Cumbre", 'Theme/Travel', "Outdoor, Adventure, Hiking, Tourism, Mountain",
      "Forest green and granite, sturdy slab headings and big photo sections: a parallax, key images, the "
      "itinerary as a timeline and the reviews. Suited for tour operators, guides and outdoor gear shops.",
      [P('#2d6a4f', '#d68c45', '#eef3ee', '#ffffff', '#1b2e25'), P('#386641', '#bc4749', '#f2e8cf', '#ffffff', '#2b2d2b'),
       P('#52b788', '#d68c45', '#1e2a24', '#14201a', '#e8f1ec', dark=True, menu=4, footer=4)],
      'Humanist', 'Slab Serif', 'default', 'descriptive',
      ['s_parallax', 's_key_images', 's_text_image', 's_timeline', 's_reviews_wall', 's_cta_centered'],
      shape='soft', padding='large'),
    T('dulce', "Dulce", 'Theme/Food', "Bakery, Pastry, Cakes, Ice cream, Sweets",
      "Strawberry and cream palette, handwritten headings and pill buttons; a cover, the menu as a product "
      "list, a picture wall and opening hours. Suited for bakeries, pastry shops and ice-cream parlors.",
      [P('#d6336c', '#f6c38f', '#fff4f1', '#ffffff', '#4a2c2a'), P('#b5838d', '#ffb4a2', '#fdf1ec', '#ffffff', '#3c2a2d'),
       P('#e76f51', '#f4a261', '#fff6e9', '#ffffff', '#4a3226')],
      'Rounded Sans', 'Handwritten', 'hamburger', 'centered',
      ['s_cover', 's_product_list', 's_text_image', 's_images_wall', 's_opening_hours_alt', 's_cta_box'],
      shape='pill', padding='normal'),
    T('faro', "Faro", 'Theme/Corporate', "Consulting, Law firm, Accounting, Advisory, Corporate",
      "Deep navy and brass with transitional serif headings: a clear banner, services in three columns, "
      "numbers, the team and the FAQ. Suited for law firms, consultancies and accountants.",
      [P('#1d3557', '#b08d57', '#f1f3f6', '#ffffff', '#1b1f24'), P('#14213d', '#fca311', '#eef0f4', '#ffffff', '#111111'),
       P('#264653', '#2a9d8f', '#eef4f4', '#ffffff', '#1a2a30')],
      'Neo-Grotesque', 'Transitional', 'default', 'headline',
      ['s_banner', 's_three_columns', 's_numbers', 's_company_team', 's_faq_collapse', 's_call_to_action'],
      shape='square', padding='normal', links='border-bottom'),
    T('fogon', "Fogón", 'Theme/Food', "Restaurant, Grill, Bistro, Tapas, Catering",
      "Terracotta and charcoal with old-style serif headings: a full cover, the menu, a picture wall, "
      "reviews and a booking call to action. Suited for restaurants, grills and caterers.",
      [P('#bc4b2f', '#e9c46a', '#f7efe6', '#fffdf9', '#2b1d16'), P('#9c2f22', '#d4a373', '#f3eadf', '#ffffff', '#24160f'),
       P('#e07a5f', '#f2cc8f', '#2a211d', '#1a1411', '#f7efe6', dark=True, menu=4, footer=4)],
      'Classical Humanist', 'Old Style', 'boxed', 'call_to_action',
      ['s_cover', 's_product_list', 's_image_text', 's_images_wall', 's_reviews_wall', 's_cta_centered'],
      shape='soft', padding='large'),
    T('galeria', "Galería", 'Theme/Personal', "Artist, Portfolio, Gallery, Illustration, Creative",
      "Black, white and one bold accent; neo-grotesque type, square shapes and big images: a split intro, "
      "a masonry of works, a quote and contact. Suited for artists, illustrators and galleries.",
      [P('#ff4d00', '#111111', '#f2f2f2', '#ffffff', '#111111'), P('#0047ff', '#111111', '#f2f2f2', '#ffffff', '#111111'),
       P('#ffd400', '#ffffff', '#1a1a1a', '#0d0d0d', '#f2f2f2', dark=True, menu=4, footer=4)],
      'Neo-Grotesque', 'Neo-Grotesque', 'hamburger', 'minimalist',
      ['s_split_intro', 's_images_wall', 's_text_block', 's_quotes_carousel', 's_cta_centered'],
      shape='square', padding='normal', underline='always'),
    T('huerta', "Huerta", 'Theme/Retail', "Organic, Farm, Market, Grocery, Vegetables",
      "Olive and tomato on warm paper, humanist type and rounded buttons: a banner, categories, how it "
      "works, the farmers and the FAQ. Suited for organic farms, markets and grocers.",
      [P('#6a994e', '#d1495b', '#f4f1e8', '#fffdf8', '#283618'), P('#606c38', '#dda15e', '#fefae0', '#ffffff', '#283618'),
       P('#3a7d44', '#f4a259', '#eef4e8', '#ffffff', '#1f2a1d')],
      'Humanist', 'Geometric Humanist', 'search', 'links',
      ['s_banner', 's_features', 's_process_steps', 's_image_text', 's_company_team', 's_faq_collapse', 's_cta_box'],
      shape='round', padding='normal'),
    T('lienzo', "Lienzo", 'Theme/Personal', "Photography, Film, Video, Portfolio, Wedding",
      "Dark canvas that lets pictures speak: a big carousel, an image wall, a short story and the services. "
      "Suited for photographers, filmmakers and video studios.",
      [P('#e9c46a', '#bdbdbd', '#1c1c1c', '#101010', '#eeeeee', dark=True, menu=4, footer=4),
       P('#ffffff', '#9e9e9e', '#1a1a1a', '#0b0b0b', '#f5f5f5', dark=True, menu=4, footer=4),
       P('#222222', '#9e9e9e', '#f2f2f2', '#ffffff', '#111111')],
      'Geometric Humanist', 'Geometric Humanist', 'hamburger', 'minimalist',
      ['s_carousel', 's_images_wall', 's_text_block', 's_three_columns', 's_cta_centered'],
      shape='square', padding='large'),
    T('marea', "Marea", 'Theme/Travel', "Hotel, Beach, Surf, Resort, Holiday rental",
      "Ocean blue and sand, geometric type and rounded corners: a cover, rooms as cards, key images, "
      "reviews and booking. Suited for hotels, surf schools and holiday rentals.",
      [P('#0077b6', '#f4a261', '#eaf6fb', '#ffffff', '#023047'), P('#118ab2', '#ffd166', '#effaff', '#ffffff', '#073b4c'),
       P('#2a9d8f', '#e9c46a', '#eefaf8', '#ffffff', '#1d3557')],
      'Geometric Humanist', 'Geometric Humanist', 'default', 'centered',
      ['s_cover', 's_cards_soft', 's_key_images', 's_text_image', 's_reviews_wall', 's_cta_box'],
      shape='round', padding='normal'),
    T('nodo', "Nodo", 'Theme/Technology', "Startup, Software, App, SaaS, Technology",
      "Electric indigo on clean white with monospace details: a split intro, a bento grid of features, "
      "numbers, pricing comparison and the FAQ. Suited for startups, apps and software companies.",
      [P('#4f46e5', '#06b6d4', '#f4f5ff', '#ffffff', '#0f172a'), P('#0ea5e9', '#22c55e', '#f0f9ff', '#ffffff', '#0b1220'),
       P('#818cf8', '#22d3ee', '#111827', '#0b0f19', '#e5e7eb', dark=True, menu=4, footer=4)],
      'Neo-Grotesque', 'Neo-Grotesque', 'sales_one', 'mega_links',
      ['s_split_intro', 's_bento_grid', 's_numbers', 's_comparisons', 's_references_lite', 's_faq_collapse', 's_cta_centered'],
      shape='round', padding='normal', buttons='Monospace Code'),
    T('pulso', "Pulso", 'Theme/Health and Fitness', "Gym, Fitness, CrossFit, Sports club, Coach",
      "Black and acid lime, condensed industrial headings and hard edges: a cover, the classes, numbers, "
      "pricing and the coaches. Suited for gyms, sport clubs and personal trainers.",
      [P('#c6ff00', '#ff3d00', '#1a1a1a', '#0d0d0d', '#f5f5f5', dark=True, menu=4, footer=4),
       P('#ff3d00', '#111111', '#f2f2f2', '#ffffff', '#111111'),
       P('#00e5ff', '#c6ff00', '#141414', '#0a0a0a', '#f5f5f5', dark=True, menu=4, footer=4)],
      'Neo-Grotesque', 'Industrial', 'stretch', 'call_to_action',
      ['s_cover', 's_features_wall', 's_numbers_showcase', 's_comparisons', 's_company_team', 's_cta_box'],
      shape='square', padding='large', header_size='1.05rem'),
    T('raiz', "Raíz", 'Theme/Community', "Nonprofit, Foundation, Community, Charity, NGO",
      "Warm green and sun yellow, friendly humanist type: a banner, the mission, numbers of impact, the "
      "team, stories and a donate call to action. Suited for foundations, NGOs and community groups.",
      [P('#2a9d8f', '#e9c46a', '#f1f7f2', '#ffffff', '#264653'), P('#40916c', '#ffb703', '#f3f8f1', '#ffffff', '#1b4332'),
       P('#e76f51', '#2a9d8f', '#fdf3ee', '#ffffff', '#3d2b24')],
      'Humanist', 'Humanist', 'default', 'descriptive',
      ['s_banner', 's_text_image', 's_numbers_showcase', 's_company_team', 's_quotes_carousel', 's_call_to_action'],
      shape='round', padding='large'),
    T('semilla', "Semilla", 'Theme/Education', "School, Kindergarten, Kids, Classes, Daycare",
      "Bright primaries, rounded type and buttons, playful shapes: a banner, features, the timetable, the "
      "teachers and the FAQ. Suited for schools, kindergartens and kids' activities.",
      [P('#ff6b6b', '#4ecdc4', '#fff8e7', '#ffffff', '#2d3047'), P('#5f8fff', '#ffc145', '#f3f6ff', '#ffffff', '#262b40'),
       P('#06d6a0', '#ef476f', '#f0fff9', '#ffffff', '#1f2d3d')],
      'Rounded Sans', 'Rounded Sans', 'default', 'centered',
      ['s_banner', 's_features', 's_image_text', 's_company_team', 's_faq_collapse', 's_cta_box'],
      shape='pill', padding='large'),
    T('sendero', "Sendero", 'Theme/Blog', "Travel blog, Magazine, Writer, Journal, Stories",
      "Sand and ink with an old-style serif for reading: an image title, featured stories, a long text "
      "block, quotes and the newsletter. Suited for travel blogs, writers and small magazines.",
      [P('#a0522d', '#5f7470', '#f5efe6', '#fffdf9', '#2b2622'), P('#8c5e58', '#6b9080', '#f6f1ea', '#ffffff', '#2a2522'),
       P('#d4a373', '#a3b18a', '#22201d', '#161513', '#f2ece3', dark=True, menu=4, footer=4)],
      'Old Style', 'Old Style', 'vertical', 'headline',
      ['s_image_title', 's_key_images', 's_text_block', 's_quotes_carousel', 's_cta_centered'],
      shape='soft', padding='normal', underline='always', base_size='1.0625rem'),
    T('taller', "Taller", 'Theme/Services', "Crafts, Workshop, Carpentry, Repair, Handmade",
      "Rust, wood and paper with slab headings: a cover, the craft in steps, a picture wall, products and "
      "reviews. Suited for workshops, carpenters, craftsmen and repair shops.",
      [P('#9c4a1a', '#56776c', '#f3ede4', '#fffcf7', '#2c241d'), P('#7f5539', '#b08968', '#ede0d4', '#ffffff', '#2c1f16'),
       P('#bb3e03', '#94d2bd', '#f8efe2', '#ffffff', '#1d2b2a')],
      'Humanist', 'Slab Serif', 'boxed', 'links',
      ['s_cover', 's_process_steps', 's_images_wall', 's_text_image', 's_reviews_wall', 's_cta_box'],
      shape='soft', padding='normal'),
    T('vitral', "Vitral", 'Theme/Community', "Museum, Culture, Theater, Church, Heritage",
      "Deep crimson and gold with classical humanist type: a parallax, the program, key images, a "
      "timeline of history and opening hours. Suited for museums, theaters, churches and cultural centers.",
      [P('#8d0801', '#bf9b30', '#f6efe6', '#ffffff', '#241010'), P('#5a189a', '#e0aaff', '#f5f0fa', '#ffffff', '#1d0e2c'),
       P('#bf9b30', '#e5d3b3', '#1f1414', '#140d0d', '#f6efe6', dark=True, menu=4, footer=4)],
      'Classical Humanist', 'Classical Humanist', 'boxed', 'descriptive',
      ['s_parallax', 's_text_block', 's_key_images', 's_timeline', 's_opening_hours_alt', 's_cta_centered'],
      shape='square', padding='large'),
    T('codigo', "Código", 'Theme/Personal', "Developer, Portfolio, Open source, Documentation, Freelance",
      "Terminal dark with a green accent and monospace headings: a split intro, projects grid, skills in "
      "numbers, a timeline and contact. Suited for developers, freelancers and open-source projects.",
      [P('#22c55e', '#38bdf8', '#111827', '#0b0f14', '#e5e7eb', dark=True, menu=4, footer=4),
       P('#16a34a', '#0ea5e9', '#f4f6f8', '#ffffff', '#0f172a'),
       P('#f59e0b', '#22c55e', '#161616', '#0d0d0d', '#e7e5e4', dark=True, menu=4, footer=4)],
      'System UI', 'Monospace Code', 'hamburger', 'minimalist',
      ['s_split_intro', 's_projects_grid_minimal', 's_numbers_list', 's_timeline', 's_cta_centered'],
      shape='soft', padding='compact', buttons='Monospace Code', navbar='Monospace Code'),
    T('clinica', "Clínica", 'Theme/Health and Fitness', "Clinic, Doctor, Dentist, Health, Veterinary",
      "Calm blue and mint, clean neo-grotesque type: a banner with booking, services, the doctors, "
      "numbers of trust, the FAQ and opening hours. Suited for clinics, dentists and vets.",
      [P('#0a84ff', '#30c39e', '#f0f6ff', '#ffffff', '#102a43'), P('#2b7a78', '#3aafa9', '#eef7f6', '#ffffff', '#17252a'),
       P('#3d5a80', '#98c1d9', '#f1f6fa', '#ffffff', '#293241')],
      'Neo-Grotesque', 'Neo-Grotesque', 'sales_two', 'contact',
      ['s_banner', 's_three_columns', 's_company_team', 's_numbers', 's_faq_collapse', 's_opening_hours_alt'],
      shape='round', padding='normal'),
    T('balance', "Balance", 'Theme/Corporate', "Finance, Insurance, Accounting, Bank, Investment",
      "Bottle green and gold, transitional serif headings and precise layouts: a banner, numbers, "
      "services, a comparison of plans, references and the FAQ. Suited for finance and insurance firms.",
      [P('#1b4332', '#c9a227', '#f1f5f2', '#ffffff', '#132a20'), P('#003049', '#f77f00', '#eef4f7', '#ffffff', '#0b1f2a'),
       P('#2d3142', '#bfc0c0', '#f3f4f6', '#ffffff', '#1c1e26')],
      'Neo-Grotesque', 'Transitional', 'sales_three', 'mega',
      ['s_banner', 's_numbers_showcase', 's_three_columns', 's_comparisons', 's_references', 's_faq_collapse'],
      shape='square', padding='normal'),
    T('estudio', "Estudio", 'Theme/Services', "Agency, Marketing, Branding, Digital, Creative studio",
      "Black, white and a loud yellow; heavy geometric headings and big type: a kickoff intro, services, "
      "work, clients and a bold call to action. Suited for agencies and creative studios.",
      [P('#ffd60a', '#111111', '#f4f4f4', '#ffffff', '#111111'), P('#ff006e', '#111111', '#f4f4f4', '#ffffff', '#111111'),
       P('#ffd60a', '#ffffff', '#181818', '#0b0b0b', '#f4f4f4', dark=True, menu=4, footer=4)],
      'Geometric Humanist', 'Geometric Humanist', 'stretch', 'headline',
      ['s_kickoff', 's_features_wall', 's_images_wall', 's_references_lite', 's_cta_box'],
      shape='pill', padding='large', underline='always'),
    T('cafe', "Café", 'Theme/Food', "Coffee shop, Tea room, Brunch, Roastery, Bar",
      "Roasted browns and cream with an antique serif: a cover, the menu, the origin story, a picture wall "
      "and opening hours. Suited for coffee shops, roasteries and brunch places.",
      [P('#6f4e37', '#c08552', '#f5ede3', '#fffbf5', '#2a1d14'), P('#3c2a21', '#d5a021', '#efe6da', '#ffffff', '#1a120d'),
       P('#c08552', '#e6ccb2', '#241a14', '#16100c', '#f5ede3', dark=True, menu=4, footer=4)],
      'Humanist', 'Antique', 'default', 'centered',
      ['s_cover', 's_product_list', 's_text_image', 's_images_wall', 's_opening_hours_alt', 's_cta_centered'],
      shape='soft', padding='normal'),
    T('alianza', "Alianza", 'Theme/Events', "Wedding, Events, Planner, Party, Celebration",
      "Blush, sage and champagne with Didone headings: an image title, the story, the program as a "
      "timeline, a gallery and the RSVP. Suited for weddings, event planners and venues.",
      [P('#b56576', '#a3b18a', '#faf3f0', '#ffffff', '#3a2e2f'), P('#9a8c98', '#c9ada7', '#f6f1f1', '#ffffff', '#22223b'),
       P('#bc8a5f', '#6b705c', '#f8f4ec', '#ffffff', '#2f2a24')],
      'Classical Humanist', 'Didone', 'vertical', 'centered',
      ['s_image_title', 's_text_image', 's_timeline', 's_images_wall', 's_cta_centered'],
      shape='pill', padding='large'),
    # Estilos de constructores de código abierto, recreados solo con las
    # opciones del constructor (nada de su código).
    T('ensayo', "Ensayo", 'Theme/Blog', "Editorial, Blog, Essay, Publishing, Author",
      "Quiet editorial style of the open-source block themes: beige paper, a large serif, narrow reading "
      "column, a title, text, quotes and a newsletter. Suited for authors, blogs and publishers.",
      [P('#1a1a1a', '#686868', '#f1ece2', '#f9f9f9', '#111111'), P('#383b3a', '#a2a68e', '#ecebe2', '#f8f8f6', '#1b1c1b'),
       P('#f9f9f9', '#d8613c', '#1c1c1c', '#111111', '#f9f9f9', dark=True, menu=4, footer=4)],
      'Neo-Grotesque', 'Transitional', 'default', 'minimalist',
      ['s_title', 's_text_block', 's_image_text', 's_quotes_carousel', 's_text_block_split', 's_cta_centered'],
      shape='square', padding='normal', underline='always', base_size='1.0625rem'),
    T('quieto', "Quieto", 'Theme/Personal', "Minimal, Personal, Resume, One page, Simple",
      "Minimal single-color style of the open-source site builders: one accent, lots of white, system "
      "fonts, a title, a text block, three columns and contact. Suited for personal sites and one-pagers.",
      [P('#2563eb', '#64748b', '#f8fafc', '#ffffff', '#0f172a'), P('#0f766e', '#64748b', '#f8fafc', '#ffffff', '#0f172a'),
       P('#e11d48', '#71717a', '#fafafa', '#ffffff', '#18181b')],
      'System UI', 'System UI', 'default', 'minimalist',
      ['s_title', 's_text_block', 's_three_columns', 's_hr', 's_cta_centered'],
      shape='soft', padding='compact'),
    T('bloques', "Bloques", 'Theme/Personal', "Landing page, Product, Launch, Waitlist, Simple",
      "Landing-page style of the open-source page builders: big hero, feature grid, a picture, numbers, "
      "testimonials and a sign-up block, in flat color blocks. Suited for product launches and campaigns.",
      [P('#7c3aed', '#f59e0b', '#f5f3ff', '#ffffff', '#1e1b4b'), P('#059669', '#f97316', '#ecfdf5', '#ffffff', '#064e3b'),
       P('#dc2626', '#0ea5e9', '#fef2f2', '#ffffff', '#450a0a')],
      'Neo-Grotesque', 'Geometric Humanist', 'sales_four', 'call_to_action',
      ['s_cover', 's_features', 's_image_text', 's_numbers', 's_quotes_carousel', 's_cta_box'],
      shape='round', padding='large'),
]

# Identity of each theme: its own hero block, block order, color bands, joining
# shapes, motif for its pictures (tools/webdoo/theme_art.py) and a few website
# values. Every hero is different, and none of them is the hero of an Odoo theme.
N = 'next'
DESIGNS = {
    'atelier': ('arches', {'btn-primary-outline': 'true'}, [
        S('s_image_punchy', cc=1, pt=96, pb=96, title="The Autumn Edit"),
        S('s_duo_images', cc=1, pt=0, pb=64),
        S('s_text_block_split', cc=2, pt=96, pb=96),
        S('s_images_mosaic', cc=5, pt=96, pb=96),
        S('s_awards_list', cc=1),
        S('s_quotes_carousel_minimal', cc=2),
        S('s_cta_card', cc=1)]),
    'brisa': ('pebbles', {}, [
        S('s_banner_connected', cc=5, title="Breathe. Restore. Glow.", shape=('Connections/13', {'c5': N})),
        S('s_key_benefits', cc=1, shape=None),
        S('s_image_text_box', cc=2, shape=('Wavy/01', {'c4': N})),
        S('s_hours_and_place', cc=1),
        S('s_quotes_carousel_minimal', cc=3),
        S('s_cta_box', cc=2, pt=120, pb=120, shape=('Blobs/05', {'c1': 1}))]),
    'cantera': ('blueprint', {}, [
        S('s_striped_top', cc=5, pt=96, pb=128, title="We build what lasts", shape=('Connections/20', {'c5': N})),
        S('s_numbers_framed', cc=1, shape=None),
        S('s_process_steps', cc=2),
        S('s_projects_grid', cc=1),
        S('s_timeline_images', cc=5, pt=96, pb=96),
        S('s_references_tiles', cc=2),
        S('s_call_to_action', cc=4, pt=96, pb=96, shape=('Zigs/06', {'c4': 1, 'c5': 5}))]),
    'cumbre': ('mountains', {}, [
        S('s_adventure', cc=1, height='full', shape=('Angular/05', {'c5': N})),
        S('s_key_images', cc=1),
        S('s_wavy_grid', cc=2, shape=None),
        S('s_timeline', cc=1, pt=96, pb=96),
        S('s_reviews_wall', cc=5, shape=('Nature/06', {'c1': 4, 'c3': 3, 'c5': 1})),
        S('s_cta_centered', cc=4, pt=128, pb=128, shape=('Angular/04', {'c5': 5}))]),
    'dulce': ('sweets', {}, [
        S('s_bento_banner', cc=2, pt=48, pb=48, title="Freshly baked, every morning"),
        S('s_product_list', cc=1, pt=96, pb=96),
        S('s_shape_image', cc=3, pt=96, pb=96, shape=('Wavy/14', {'c1': 4, 'c3': 4})),
        S('s_images_wall', cc=1),
        S('s_hours_and_place', cc=2, shape=('Blobs/02', {'c1': 1, 'c2': 2})),
        S('s_cta_box', cc=4, shape=('Floats/13', {'c1': 4, 'c2': 3, 'c5': 2}))]),
    'faro': ('beams', {}, [
        S('s_about_bold', cc=1, pt=128, pb=112, title="Counsel you can rely on, for decades to come."),
        S('s_three_columns', cc=2, pt=80, pb=80),
        S('s_big_number', cc=5, shape=None),
        S('s_achievements_list', cc=1),
        S('s_company_team', cc=2, pt=80, pb=80),
        S('s_faq_horizontal', cc=1),
        S('s_call_to_action', cc=5, shape=('Origins/13', {'c3': 1, 'c5': 5}))]),
    'fogon': ('embers', {}, [
        S('s_text_cover', cc=5, title="Fire, smoke and good company"),
        S('s_product_list', cc=1, pt=96, pb=96),
        S('s_image_frame', cc=2, shape=('Rainy/04', {'c1': 1, 'c5': 5})),
        S('s_masonry_block', cc=1),
        S('s_reviews_wall', cc=5),
        S('s_cta_centered', cc=4, pt=112, pb=112, shape=('Zigs/06', {'c4': 4, 'c5': 5}))]),
    'galeria': ('cutouts', {'btn-primary-outline': 'true', 'btn-primary-outline-border-width': '2px'}, [
        S('s_images_constellation', cc=5, pt=96, pb=96, title="Shapes, colors and stories"),
        S('s_image_frame', cc=4, pt=96, pb=96),
        S('s_masonry_block', cc=1),
        S('s_title_split', cc=1, pt=96, pb=96),
        S('s_quotes_carousel_minimal', cc=2),
        S('s_cta_centered', cc=5, pt=128, pb=128)]),
    'huerta': ('harvest', {}, [
        S('s_wavy_grid', cc=2, title="Grown slowly, picked today", shape=('Nature/02', {'c1': 1})),
        S('s_cards_soft', cc=1, pt=80, pb=80),
        S('s_showcase_square', cc=1),
        S('s_company_team_shapes', cc=2, shape=('Nature/01', {'c1': 1})),
        S('s_faq_collapse', cc=1, pt=80, pb=80),
        S('s_cta_box', cc=4, pt=112, pb=112, shape=('Nature/03', {'c1': 3}))]),
    'lienzo': ('aperture', {}, [
        S('s_quadrant', cc=1, height='full'),
        S('s_images_wall', cc=1),
        S('s_tabs_images', cc=2, pt=96, pb=96),
        S('s_text_block', cc=1, pt=96, pb=48),
        S('s_cta_centered', cc=5, pt=128, pb=128, shape=('Grids/06', {'c5': 1}))]),
    'marea': ('sea', {}, [
        S('s_cover', cc=5, height='full', title="Wake up to the sound of the sea", shape=('Wavy/31', {'c1': 1, 'c3': 3, 'c5': 4})),
        S('s_sidegrid', cc=1),
        S('s_features_wave', cc=3, shape=('Wavy/11_001', {'c5': N})),
        S('s_quotes_carousel', cc=1),
        S('s_cta_box', cc=4, pt=128, pb=128, shape=('Wavy/09', {'c1': 3, 'c5': 5}))]),
    'nodo': ('interface', {}, [
        S('s_closer_look', cc=1, pt=128, title="Ship faster, with less", shape=('Grids/05', {'c5': 3})),
        S('s_numbers', cc=2, pt=64, pb=64),
        S('s_comparisons', cc=1, pt=96, pb=96),
        S('s_references_tiles', cc=2),
        S('s_faq_collapse', cc=1, pt=80, pb=80),
        S('s_cta_mockups', cc=5, shape=('Floats/12', {'c1': 1, 'c2': 2, 'c3': 3, 'c5': 4}))]),
    'pulso': ('speed', {'btn-ripple': 'true'}, [
        S('s_striped_center_top', cc=5, pt=96, title="No excuses. Just results.", shape=('Bold/21', {'c5': 1})),
        S('s_numbers_showcase', cc=4, pt=96, pb=96),
        S('s_services_grid', cc=1),
        S('s_company_team', cc=2, pt=80, pb=80),
        S('s_comparisons', cc=1),
        S('s_cta_box', cc=4, shape=('Rainy/06', {'c1': 5, 'c2': 2, 'c3': 3}))]),
    'raiz': ('roots', {}, [
        S('s_empowerment', cc=1, pt=96, pb=96, title="Together, we grow deeper roots"),
        S('s_big_number', cc=4, shape=('Connections/07', {'c5': N})),
        S('s_image_text', cc=1, pt=96, pb=96),
        S('s_timeline', cc=2, pt=80, pb=80),
        S('s_quotes_carousel', cc=1),
        S('s_call_to_action', cc=3, pt=112, pb=112, shape=('Blobs/13', {'c1': 1, 'c5': 4}))]),
    'semilla': ('toys', {}, [
        S('s_image_hexagonal', cc=2, pt=96, pb=96, title="Where curious kids grow", shape=('Floats/14', {'c1': 1, 'c2': 2, 'c3': 3, 'c5': 5})),
        S('s_features', cc=1, pt=80, pb=80),
        S('s_cards_soft', cc=3, shape=('Wavy/14', {'c1': 4, 'c3': 4})),
        S('s_company_team_shapes', cc=1),
        S('s_faq_collapse', cc=2, pt=80, pb=80),
        S('s_cta_box', cc=4, shape=('Geometric/03', {'c1': 2, 'c2': 3, 'c3': 4}))]),
    'sendero': ('contour', {}, [
        S('s_image_title', cc=5, pt=192, pb=96, title="Notes from the road"),
        S('s_media_list', cc=1, pt=80, pb=80),
        S('s_text_block', cc=1),
        S('s_picture', cc=2, shape=('Travel/08', {'c1': 2})),
        S('s_quotes_carousel_minimal', cc=1),
        S('s_cta_centered', cc=2, pt=112, pb=112, shape=('Travel/03', {'c1': 1, 'c3': 3, 'c5': 5}))]),
    'taller': ('grain', {}, [
        S('s_image_text_overlap', cc=2, pt=96, pb=96, title="Made by hand, built to last"),
        S('s_process_steps', cc=1),
        S('s_images_wall', cc=5),
        S('s_product_list', cc=2, pt=80, pb=80),
        S('s_reviews_wall', cc=1),
        S('s_cta_box', cc=4, shape=('Patterns/02', {'c5': 2}))]),
    'vitral': ('glass', {}, [
        S('s_motto', cc=5, title="Art is the memory of a people", shape=('Geometric/02', {'c1': 1, 'c2': 2, 'c3': 4})),
        S('s_key_images', cc=1, pt=96, pb=96),
        S('s_timeline_images', cc=2),
        S('s_hours_and_place', cc=1),
        S('s_cta_centered', cc=5, pt=128, pb=128, shape=('Patterns/05', {'c5': 2}))]),
    'codigo': ('terminal', {}, [
        S('s_title_split', cc=1, pt=160, pb=96, title="I write software that ships."),
        S('s_mockup_image', cc=2, shape=None),
        S('s_projects_grid_minimal', cc=1),
        S('s_numbers_list', cc=2),
        S('s_timeline', cc=1, pt=80, pb=80),
        S('s_cta_centered', cc=4, pt=96, pb=96, shape=('Grids/01', {'c5': 5}))]),
    'clinica': ('care', {}, [
        S('s_image_text_box', cc=2, pt=96, pb=128, title="Care you can trust", shape=('Connections/08', {'c5': N})),
        S('s_three_columns', cc=1, pt=64, pb=64),
        S('s_numbers_framed', cc=1, shape=('Blobs/05_001', {'c1': 3})),
        S('s_company_team', cc=2, pt=80, pb=80),
        S('s_faq_collapse', cc=1, pt=80, pb=80),
        S('s_hours_and_place', cc=3, shape=('Wavy/02', {'c4': 4}))]),
    'balance': ('charts', {}, [
        S('s_card_offset', cc=5, pt=96, pb=96, title="Grow your wealth with clarity"),
        S('s_numbers_showcase', cc=1),
        S('s_comparisons', cc=2, pt=80, pb=80),
        S('s_references_tiles', cc=1),
        S('s_faq_horizontal', cc=2),
        S('s_call_to_action', cc=5, shape=('Airy/16', {'c5': 2}))]),
    'estudio': ('bauhaus', {'btn-primary-flat': 'true'}, [
        S('s_features_wall', cc=4, title="We make brands impossible to ignore", shape=None),
        S('s_services_grid', cc=1, pt=96, pb=96),
        S('s_big_number', cc=5, shape=('Bold/14', {'c1': 1, 'c5': 4})),
        S('s_images_mosaic', cc=1),
        S('s_references_tiles', cc=2),
        S('s_cta_box', cc=4, pt=128, pb=128, shape=('Geometric/02', {'c1': 5, 'c2': 2, 'c3': 4}))]),
    'cafe': ('brew', {}, [
        S('s_bento_block', cc=2, pt=48, pb=48, title="Slow coffee, warm mornings"),
        S('s_pricelist_cafe', cc=1),
        S('s_text_image', cc=2, pt=96, pb=96, shape=('Lines/03', {'c1': 1})),
        S('s_images_wall', cc=1),
        S('s_hours_and_place', cc=5, shape=('Miscellaneous/05', {'c3': 2, 'c4': 1})),
        S('s_cta_centered', cc=1, pt=96, pb=96)]),
    'alianza': ('petals', {}, [
        S('s_carousel_intro', cc=2),
        S('s_text_block_split', cc=1, pt=96, pb=96),
        S('s_timeline', cc=2, pt=80, pb=80, shape=('Lines/05', {'c1': 1})),
        S('s_duo_images', cc=1),
        S('s_quotes_carousel_minimal', cc=3),
        S('s_cta_centered', cc=1, pt=128, pb=128, shape=('Airy/06', {'c2': 1}))]),
    'ensayo': ('ink', {'btn-primary-outline': 'true'}, [
        S('s_title', cc=1, pt=160, pb=48, title="Essays on slow living"),
        S('s_text_block_split', cc=1, pt=48, pb=96),
        S('s_picture', cc=2),
        S('s_manifesto', cc=1, pt=96, pb=96),
        S('s_text_block', cc=1, pt=96, pb=96),
        S('s_cta_centered', cc=2, pt=96, pb=96)]),
    'quieto': ('minimal', {'btn-primary-outline': 'true'}, [
        S('s_unveil', cc=1, pt=128, pb=96, title="Hello. I make simple things."),
        S('s_text_block', cc=1, pt=48, pb=48),
        S('s_three_columns', cc=1, pt=48, pb=48),
        S('s_hr', cc=1),
        S('s_cta_centered', cc=1, pt=96, pb=128)]),
    'bloques': ('mesh', {}, [
        S('s_bento_grid', cc=1, pt=96, pb=96, shape=('Blurry/08', {'c1': 1, 'c2': 2})),
        S('s_features', cc=2, pt=80, pb=80),
        S('s_cta_mockups', cc=1, shape=('Blurry/06', {'c1': 2, 'c4': 4})),
        S('s_numbers', cc=4, pt=64, pb=64),
        S('s_quotes_carousel', cc=1),
        S('s_cta_box', cc=3, pt=112, pb=112, shape=('Blurry/02', {'c1': 1}))]),
}
for _spec in SPECS:
    _spec['art'], _spec['values'], _home = DESIGNS[_spec['slug']]
    _spec['blocks'] = _home
    _spec['homepage'] = [b['name'] for b in _home]


HEADERS = {'default', 'hamburger', 'boxed', 'stretch', 'vertical', 'search', 'sales_one', 'sales_two',
           'sales_three', 'sales_four', 'sidebar'}
FOOTERS = {'default', 'descriptive', 'centered', 'links', 'minimalist', 'contact', 'call_to_action',
           'headline', 'mega', 'mega_links', 'mega_columns', 'mega_cards'}
HEADER_VIEWS = {'default': 'website.template_header_default'}
FOOTER_VIEWS = {'default': 'website.footer_custom'}
LINK_STYLES = {'default', 'fill', 'outline', 'pills', 'block', 'border-bottom', 'underline', 'bold'}


_SNIPPETS = None


def snippet_exists(name):
    """A ``website.<name>`` template exists (snippets only, no theme-made ones)."""
    global _SNIPPETS
    if _SNIPPETS is None:
        import re
        _SNIPPETS = set()
        for f in (WEBSITE / 'views' / 'snippets').glob('*.xml'):
            _SNIPPETS.update(re.findall(r'<template[^>]*\bid="(s_[a-z0-9_]+)"', f.read_text(encoding='utf-8')))
    return name in _SNIPPETS


def check(spec):
    errors = []
    for name in spec['homepage']:
        if not snippet_exists(name):
            errors.append(f"unknown snippet {name}")
    if spec['header'] not in HEADERS:
        errors.append(f"unknown header {spec['header']}")
    if spec['footer'] not in FOOTERS:
        errors.append(f"unknown footer {spec['footer']}")
    if spec['links'] not in LINK_STYLES:
        errors.append(f"unknown link style {spec['links']}")
    for block in spec['blocks']:
        if not snippet_exists(block['name']):
            errors.append(f"unknown snippet {block['name']}")
        elif block['shape'] and block['shape'][0] not in shape_colors():
            errors.append(f"unknown shape {block['shape'][0]}")
    if spec['art']:
        import theme_art
        if spec['art'] not in theme_art.MOTIFS:
            errors.append(f"unknown art motif {spec['art']}")
    for font in {spec['font'], spec['headings'], spec['navbar'], spec['buttons']}:
        if font not in FONTS:
            errors.append(f"unknown font {font}")
    return errors


# --------------------------------------------------------------------------
# Homepage blocks: styling (configurator templates) and pictures
# --------------------------------------------------------------------------

CC_BG = {1: 4, 2: 3, 3: 2, 4: 1, 5: 5}  # o_ccN background = o-color-CC_BG[N]
# Pictures kept from the website library: people, logos and menus.
KEEP_IMAGES = ('set_avatars_', 's_team_member', 's_company_team_image', 's_reference', 's_quotes_carousel_demo_image_',
               's_mega_menu', 'set_doers_')
MAX_SIDE = 1400
_TEMPLATES = _SHAPES = _LIBRARY = None


def _snippet_templates():
    global _TEMPLATES
    if _TEMPLATES is None:
        from lxml import etree
        _TEMPLATES = {}
        for f in (WEBSITE / 'views' / 'snippets').glob('*.xml'):
            for t in etree.parse(str(f)).getroot().iter('template'):
                if t.get('id', '').startswith('s_') and not t.get('inherit_id'):
                    _TEMPLATES[t.get('id')] = t
    return _TEMPLATES


def snippet_root(name):
    """Root element of a website snippet (the block itself)."""
    tmpl = _snippet_templates()[name]
    return next(el for el in tmpl if isinstance(el.tag, str) and el.tag != 't')


def snippet_images(name, seen=None):
    """Picture keys used by a snippet and the snippets it calls."""
    import re
    from lxml import etree
    seen = seen if seen is not None else set()
    if name in seen or name not in _snippet_templates():
        return []
    seen.add(name)
    xml = etree.tostring(_snippet_templates()[name]).decode()
    keys = re.findall(r"/(?:web/image|html_editor/image_shape)/website\.([a-z0-9_]+)", xml)
    for called in re.findall(r't-call="website\.(s_[a-z0-9_]+)"', xml):
        keys += snippet_images(called, seen)
    return list(dict.fromkeys(keys))


def shape_colors():
    """Background shapes of the builder and the palette colors each one uses."""
    global _SHAPES
    if _SHAPES is None:
        import re
        src = (ROOT / 'addons' / 'html_builder' / 'static' / 'src' / 'scss' / 'builder.variables.scss').read_text()
        _SHAPES = {m[0]: [int(c) for c in re.findall(r'\d', m[1])]
                   for m in re.findall(r"'([A-Za-z]+/\d+(?:_\d+)?)': \(.*?'colors': \(([\d, ]*)\)", src)}
    return _SHAPES


def image_library():
    """Website picture keys -> (static path, width, height)."""
    global _LIBRARY
    if _LIBRARY is None:
        from lxml import etree
        from PIL import Image
        urls = {}
        for rec in etree.parse(str(WEBSITE / 'data' / 'image_library.xml')).getroot().iter('record'):
            url = rec.find("field[@name='url']")
            if url is not None:
                urls[rec.get('id').split('.', 1)[-1]] = url.text
        _LIBRARY = {}
        for key, url in urls.items():
            while url.startswith('/web/image/website.'):
                url = urls.get(url.rsplit('.', 1)[-1], '')
            path = ROOT / 'addons' / url.lstrip('/')
            if url and path.is_file() and path.suffix in ('.jpg', '.jpeg', '.webp', '.png'):
                with Image.open(path) as im:
                    _LIBRARY[key] = (url, *im.size)
    return _LIBRARY


def theme_images(spec):
    """Picture keys of the theme's homepage that get the theme's own artwork, with their size."""
    lib = image_library()
    out = {}
    for block in spec['blocks']:
        for key in snippet_images(block['name']):
            if key in lib and not key.startswith(KEEP_IMAGES):
                _url, w, h = lib[key]
                scale = min(1, MAX_SIDE / max(w, h))
                out[key] = (round(w * scale), round(h * scale))
    return out


def _bg_index(block):
    if block.get('cc'):
        return CC_BG[block['cc']]
    classes = (snippet_root(block['name']).get('class') or '').split()
    for n in range(1, 6):
        if f'o_cc{n}' in classes:
            return CC_BG[n]
    return CC_BG[1]


def customizations_xml(spec):
    """Configurator templates restyling the homepage blocks of the theme."""
    import html
    import json
    blocks = spec['blocks']
    out = ['<?xml version="1.0" encoding="utf-8"?>',
           '<!-- Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details. -->',
           '<!-- Generated by tools/webdoo/themes.py: edit the spec there, not this file. -->', '<odoo>']
    for i, block in enumerate(blocks):
        name = block['name']
        root = snippet_root(name)
        classes = (root.get('class') or '').split()
        sel = f"//{root.tag}[hasclass('{classes[0]}')]"
        add, remove, inner, attrs = [], [], [], []
        if block['cc']:
            remove += [c for c in classes if c.startswith('o_cc') and c != 'o_cc']
            add += ['o_cc', f"o_cc{block['cc']}", 'o_colored_level']
        for side in ('pt', 'pb'):
            if block[side] is not None:
                remove += [c for c in classes if c.startswith(side) and c[2:].isdigit()]
                add.append(f'{side}{block[side]}')
        if block['height']:
            add.append(f"o_{block['height']}_screen_height")
        add = [c for c in dict.fromkeys(add) if c not in classes or c in remove]
        if add or remove:
            attrs.append(f'<attribute name="class" add="{" ".join(add)}" remove="{" ".join(remove)}" separator=" "/>')
        had_shape = any('o_we_shape' in (d.get('class') or '').split() for d in root.findall('div'))
        if block['shape'] is not False:
            if had_shape:
                inner.append(f"    <xpath expr=\"{sel}/div[hasclass('o_we_shape')]\" position=\"replace\"/>")
            if block['shape'] is None:
                attrs.append('<attribute name="data-oe-shape-data"></attribute>')
            else:
                shape, wanted = block['shape']
                colors = {}
                for n in shape_colors()[shape]:
                    v = wanted.get(f'c{n}', n)
                    if v == 'next':
                        v = _bg_index(blocks[i + 1]) if i + 1 < len(blocks) else 5
                    elif v == 'prev':
                        v = _bg_index(blocks[i - 1]) if i else 4
                    colors[f'c{n}'] = f'o-color-{v}'
                data = {'shape': f'html_builder/{shape}', 'colors': colors, 'flip': [],
                        'showOnMobile': False, 'shapeAnimationSpeed': '0'}
                attrs.append('<attribute name="data-oe-shape-data">%s</attribute>'
                             % html.escape(json.dumps(data, separators=(',', ':')), quote=False))
                query = '&amp;'.join(f'{k}={v}' for k, v in colors.items())
                css = shape.replace('/', '_')
                inner.append(f'    <xpath expr="{sel}/*[1]" position="before">\n'
                             f'        <div class="o_we_shape o_html_builder_{css}" style="background-image: '
                             f"url('/html_editor/shape/html_builder/{shape}.svg?{query}');\"/>\n"
                             f'    </xpath>')
        if block['title']:
            heading = next((el.tag for el in root.iter() if el.tag in ('h1', 'h2')), None)
            if heading:
                inner.append(f'    <xpath expr="(//{heading})[1]" position="replace" mode="inner">'
                             f'{html.escape(block["title"], quote=False)}</xpath>')
        if not attrs and not inner:
            continue
        out.append(f'\n<template id="configurator_{name}" inherit_id="website.configurator_{name}">')
        if attrs:
            out.append(f'    <xpath expr="{sel}" position="attributes">')
            out += [f'        {a}' for a in attrs]
            out.append('    </xpath>')
        out += inner
        out.append('</template>')
    out.append('</odoo>\n')
    return '\n'.join(out)


def images_xml(spec, images):
    out = ['<?xml version="1.0" encoding="utf-8"?>',
           '<!-- Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details. -->',
           "<!-- The theme's own pictures (tools/webdoo/theme_art.py) for the website picture keys. -->", '<odoo>']
    for key in images:
        out += [f'<record id="image_{key}" model="theme.ir.attachment">',
                f'    <field name="key">website.{key}</field>',
                f'    <field name="name">website.{key}</field>',
                f"    <field name=\"url\">/theme_{spec['slug']}/static/src/img/{key}.webp</field>",
                '</record>']
    out.append('</odoo>\n')
    return '\n'.join(out)


def art_jobs(spec, images):
    import theme_art
    colors = spec['palettes'][0]['colors']
    base = THEMES / f"theme_{spec['slug']}" / 'static' / 'src' / 'img'
    return [(theme_art.draw(spec['art'], colors, w, h, f"{spec['slug']}:{key}"), str(base / f'{key}.webp'), w, h)
            for key, (w, h) in images.items()]


HEADER = "// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.\n"
PY_HEADER = "# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.\n"


def scss(spec):
    slug = spec['slug']
    lines = [HEADER, "// Generated by tools/webdoo/themes.py: edit the spec there, not this file.\n",
             "//------------------------------------------------------------------------------",
             "// Colors", "//------------------------------------------------------------------------------\n",
             "$o-color-palettes: map-merge($o-color-palettes, ("]
    names = []
    for i, pal in enumerate(spec['palettes'], 1):
        name = f'{slug}-{i}'
        names.append((name, pal))
        c = pal['colors']
        extra = f"\n        'menu': {pal['menu']},\n        'footer': {pal['footer']},"
        if pal['copyright']:
            extra += f"\n        'copyright': {pal['copyright']},"
        lines.append(f"    '{name}': (\n" + ''.join(
            f"        'o-color-{k}': {v},\n" for k, v in enumerate(c, 1)) + extra.lstrip('\n') + "\n    ),")
    lines.append("));\n")
    for name, pal in names:
        lines.append(f"$o-selected-color-palettes-names: append($o-selected-color-palettes-names, '{name}');")
        if pal['dark']:
            lines.append(f"$o-dark-color-palette-names: append($o-dark-color-palette-names, '{name}');")
    lines += ["", "//------------------------------------------------------------------------------",
              "// Fonts: system font stacks, nothing is downloaded",
              "//------------------------------------------------------------------------------\n",
              "$o-theme-font-configs: ("]
    used = [spec['font'], spec['headings'], spec['navbar'], spec['buttons']]
    order = list(dict.fromkeys(used + list(FONTS)))
    for font in order:
        lines.append(f"    '{font}': (\n        'family': {FONTS[font]},\n    ),")
    lines.append(");\n")
    values = {
        'color-palettes-name': f"'{slug}-1'",
        'font': f"'{spec['font']}'",
        'headings-font': f"'{spec['headings']}'",
        'navbar-font': f"'{spec['navbar']}'",
        'buttons-font': f"'{spec['buttons']}'",
        'header-template': f"'{spec['header']}'",
        'footer-template': f"'{spec['footer']}'",
        'header-links-style': f"'{spec['links']}'",
        'link-underline': f"'{spec['underline']}'",
        'layout': f"'{spec['layout']}'",
    }
    if spec['header_size']:
        values['header-font-size'] = spec['header_size']
    if spec['base_size']:
        values['font-size-base'] = spec['base_size']
    values.update(SHAPES[spec['shape']])
    values.update(spec['values'])
    values.update(PADDING[spec['padding']])
    lines += ["//------------------------------------------------------------------------------",
              "// Website customizations",
              "//------------------------------------------------------------------------------\n",
              "$o-website-values-palettes: (", "    ("]
    lines += [f"        '{k}': {v}," for k, v in values.items()]
    lines += ["    ),", ");", ""]
    return '\n'.join(lines)


def manifest(spec):
    slug = spec['slug']
    return f'''{PY_HEADER}{{
    'name': {spec['name'] + ' Theme'!r},
    'description': {spec['description']!r},
    'category': {spec['category']!r},
    'summary': {spec['summary']!r},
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
        'static/description/{slug}_description.webp',
        'static/description/{slug}_screenshot.webp',
    ],
    'configurator_snippets': {{
        'homepage': {spec['homepage']!r},
    }},
    'author': 'Issen Software Group',
    'website': 'https://github.com/AA-EION/Webdoo',
    'license': 'LGPL-3',
}}
'''


def theme_utils(spec):
    slug = spec['slug']
    header = HEADER_VIEWS.get(spec['header'], f"website.template_header_{spec['header']}")
    footer = FOOTER_VIEWS.get(spec['footer'], f"website.template_footer_{spec['footer']}")
    return f'''{PY_HEADER}from odoo import models


class ThemeUtils(models.AbstractModel):
    _inherit = 'theme.utils'

    def _theme_{slug}_post_copy(self, mod):
        self.enable_view({header!r})
        self.enable_view({footer!r})
'''


def asset_xml(spec):
    slug = spec['slug']
    return f'''<?xml version="1.0" encoding="utf-8"?>
<!-- Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details. -->
<odoo>
    <asset id="theme_{slug}.primary_variables_scss" name="Primary variables SCSS">
        <field name="key">theme_{slug}.primary_variables_scss</field>
        <bundle>web._assets_primary_variables</bundle>
        <path>theme_{slug}/static/src/scss/primary_variables.scss</path>
    </asset>
</odoo>
'''


def primary_xml(spec):
    return f'''<?xml version="1.0" encoding="utf-8"?>
<!-- Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details. -->
<odoo>
    <!-- Configurator templates of the homepage snippets (standard website snippets) -->
    <function model="ir.module.module" name="_generate_primary_snippet_templates">
        <value eval="[ref('base.module_theme_{spec['slug']}')]"/>
    </function>
</odoo>
'''


def write(spec):
    slug = spec['slug']
    base = THEMES / f'theme_{slug}'
    files = {
        '__init__.py': f"{PY_HEADER}from . import models\n",
        '__manifest__.py': manifest(spec),
        'models/__init__.py': f"{PY_HEADER}from . import theme_{slug}\n",
        f'models/theme_{slug}.py': theme_utils(spec),
        'data/ir_asset.xml': asset_xml(spec),
        'data/generate_primary_template.xml': primary_xml(spec),
        'static/src/scss/primary_variables.scss': scss(spec),
        'views/homepage_customizations.xml': customizations_xml(spec),
        'views/images_library.xml': images_xml(spec, theme_images(spec)),
    }
    for rel, content in files.items():
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
    (base / 'static' / 'description').mkdir(parents=True, exist_ok=True)
    return base


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--art', action='store_true', help="also (re)draw the pictures of the themes (Playwright)")
    parser.add_argument('only', nargs='*', help="slugs to write (default: all)")
    args = parser.parse_args()
    slugs = [s['slug'] for s in SPECS]
    assert len(slugs) == len(set(slugs)), "duplicate slug"
    failed = False
    jobs = []
    for spec in SPECS:
        if args.only and spec['slug'] not in args.only:
            continue
        errors = check(spec)
        if errors:
            failed = True
            print(f"theme_{spec['slug']}: " + '; '.join(errors), file=sys.stderr)
            continue
        if not args.check:
            write(spec)
            if args.art:
                jobs += art_jobs(spec, theme_images(spec))
    if jobs:
        import theme_art
        wanted = {j[1] for j in jobs}
        for spec in SPECS:  # drop pictures of keys no longer used
            img = THEMES / f"theme_{spec['slug']}" / 'static' / 'src' / 'img'
            if img.is_dir() and (not args.only or spec['slug'] in args.only):
                for old in img.glob('*.webp'):
                    if str(old) not in wanted:
                        old.unlink()
        theme_art.render(jobs)
        print(f"{len(jobs)} pictures drawn")
    print(f"{len(SPECS)} theme specs{' checked' if args.check else ' written'}")
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
