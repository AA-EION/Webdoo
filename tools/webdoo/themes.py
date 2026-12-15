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


def S(name, cc=None, pt=None, pb=None, shape=False, title=None, height=None, scene=None, drop=(), classes=None,
      veil=None, motion=None, motion_side=None, anim=None):
    """A homepage block and how the theme styles it, with the builder's own options only.

    cc: color combination 1-5 (o_cc1..o_cc5); pt/pb: padding (multiple of 8);
    shape: background shape ``('Wavy/01', {'c5': 'next'})`` (a color is an
    ``o-color-N`` index or 'next'/'prev' for the background of the next or
    previous block, to join them), or ``None`` to remove the block's shape;
    title: text of the block's main heading; height: 'full' or 'half' screen;
    scene: 3D background of webdoo_3d ('glass', 'silk', ...): the block drops its
    background picture and only gets ``data-webdoo3d``, which does nothing
    without that module (the block keeps its color), so the theme stays
    portable; drop: XPaths (relative to the block) of elements to remove;
    classes: ``{xpath: (add, remove)}`` class changes inside the block;
    veil: color filter laid over the background picture so the text on it stays
    readable (the builder's own filter, e.g. 'bg-black-50'), replacing the one of
    the block if it has one;
    motion: animated background of webdoo_motion ('code', 'rose', ...), applied
    like ``scene`` (only a ``data-webdoo-motion`` attribute, nothing without the
    module); motion_side: 'full' to draw over the whole block;
    anim: effect of the Animation option on the block's main heading ('decode',
    'typewriter', 'blur', 'wipe' or any of the website's own, e.g. 'fade'); the
    effects of webdoo_motion fall back to a plain fade without the module.
    """
    return dict(name=name, cc=cc, pt=pt, pb=pb, shape=shape, title=title, height=height,
                scene=scene, drop=tuple(drop), classes=classes or {}, veil=veil, motion=motion,
                motion_side=motion_side, anim=anim)


# webdoo_motion: background generators and the classes of the heading effects.
MOTION_SCENES = {'code', 'rose', 'tribal', 'flow', 'truchet', 'circuit'}
ANIM_CLASSES = {'decode': 'o_anim_decode', 'typewriter': 'o_anim_typewriter', 'blur': 'o_anim_blur_in',
                'wipe': 'o_anim_wipe_in o_anim_from_left', 'fade': 'o_anim_fade_in'}


# Background picture of a block, removed when it gets a 3D background.
BG_CLASSES = {'oe_img_bg', 'o_bg_img_center', 'o_bg_img_origin_border_box', 'parallax', 's_parallax_is_fixed'}
BG_ATTRS = ('data-scroll-background-ratio', 'data-parallax-type')


def P(c1, c2, c3, c4, c5, dark=False, menu=1, footer=5, copyright=None):
    """A palette: c1 accent, c2 second accent, c3 light/alt background, c4 background, c5 text."""
    return dict(colors=(c1, c2, c3, c4, c5), dark=dark, menu=menu, footer=footer, copyright=copyright)


SPECS = [
    T('atelier', "Atelier", 'Theme/Fashion', "Fashion, Design, Studio, Boutique, Luxury",
      "Editorial layout with a big cover, a wall of images and a quiet palette of ivory and ink; tall "
      "Didone headings over a clean sans body. Suited for fashion brands, design studios and boutiques.",
      [P('#000000', '#a67c52', '#ece6dc', '#ffffff', '#000000'), P('#5b1a1f', '#c9b79c', '#efe9e1', '#ffffff', '#1e1414'),
       P('#ece6dc', '#a67c52', '#1c1a17', '#000000', '#ece6dc', dark=True, menu=4, footer=4)],
      'Neo-Grotesque', 'Didone', 'boxed', 'minimalist',
      ['s_cover', 's_images_wall', 's_text_image', 's_title', 's_image_text', 's_cta_centered'],
      shape='square', padding='large', links='underline', underline='never'),
    T('brisa', "Brisa", 'Theme/Health and Fitness', "Spa, Wellness, Yoga, Beauty, Massage",
      "Soft sea-glass palette, calm photographs, rounded buttons and airy sections: a banner, features, a timeline of the "
      "visit and the opening hours. Suited for spas, yoga studios and wellness centers.",
      [P('#4f8f86', '#d9a88c', '#eef5f3', '#ffffff', '#2c3e3b'), P('#7b9e89', '#e4b7a0', '#f3f0ea', '#ffffff', '#33403a'),
       P('#6d8fa6', '#e8c6b0', '#eef3f6', '#ffffff', '#2d3a44')],
      'Humanist', 'Rounded Sans', 'default', 'centered',
      ['s_banner', 's_features', 's_text_image', 's_timeline', 's_opening_hours_alt', 's_quotes_carousel', 's_cta_box'],
      shape='pill', padding='normal'),
    T('cantera', "Cantera", 'Theme/Services', "Construction, Architecture, Engineering, Renovation, Real estate",
      "Concrete greys with a safety-orange accent, square buttons and condensed industrial headings; a "
      "project grid, numbers and the process step by step. Suited for builders, architects and engineers.",
      [P('#f44611', '#5c5d5a', '#e9e7e2', '#ffffff', '#1f1f1d'), P('#1f4e79', '#f44611', '#e6e8ea', '#ffffff', '#161a1d'),
       P('#f44611', '#a9a8a3', '#2d2e2b', '#1f1f1d', '#efeeea', dark=True, menu=4, footer=4)],
      'Neo-Grotesque', 'Industrial', 'stretch', 'mega_links',
      ['s_cover', 's_numbers_showcase', 's_process_steps', 's_images_wall', 's_text_image', 's_references', 's_call_to_action'],
      shape='square', padding='large', header_size='1.05rem'),
    T('cumbre', "Cumbre", 'Theme/Travel', "Outdoor, Adventure, Hiking, Tourism, Mountain",
      "Forest green and granite, sturdy slab headings and big photo sections: a parallax, key images, the "
      "itinerary as a timeline and the reviews. Suited for tour operators, guides and outdoor gear shops.",
      [P('#2d6a4f', '#d68c45', '#eef3ee', '#ffffff', '#1b2e25'), P('#3f5e4a', '#c26a2d', '#ebe9e4', '#ffffff', '#22261f'),
       P('#52b788', '#d68c45', '#1e2a24', '#14201a', '#e8f1ec', dark=True, menu=4, footer=4)],
      'Humanist', 'Slab Serif', 'default', 'descriptive',
      ['s_parallax', 's_key_images', 's_text_image', 's_timeline', 's_reviews_wall', 's_cta_centered'],
      shape='soft', padding='large'),
    T('dulce', "Dulce", 'Theme/Food', "Bakery, Pastry, Cakes, Ice cream, Sweets",
      "Strawberry and cream palette, handwritten headings and pill buttons; a cover, the menu as a product "
      "list, a picture wall and opening hours. Suited for bakeries, pastry shops and ice-cream parlors.",
      [P('#d6336c', '#f6c38f', '#fff4f1', '#ffffff', '#4a2c2a'), P('#b5838d', '#ffb4a2', '#fdf1ec', '#ffffff', '#3c2a2d'),
       P('#7f9a3e', '#e8a0b4', '#f7f4ec', '#ffffff', '#3b2f2a')],
      'Rounded Sans', 'Handwritten', 'hamburger', 'centered',
      ['s_cover', 's_product_list', 's_text_image', 's_images_wall', 's_opening_hours_alt', 's_cta_box'],
      shape='pill', padding='normal'),
    T('faro', "Faro", 'Theme/Corporate', "Consulting, Law firm, Accounting, Advisory, Corporate",
      "Deep navy and brass with transitional serif headings: a clear banner, services in three columns, "
      "numbers, the team and the FAQ. Suited for law firms, consultancies and accountants.",
      [P('#1d3557', '#b08d57', '#f1f3f6', '#ffffff', '#1b1f24'), P('#2c2f5b', '#8c6d3f', '#eeeff4', '#ffffff', '#17182b'),
       P('#3d4b3f', '#9a7b4f', '#eef1ee', '#ffffff', '#1b211c')],
      'Neo-Grotesque', 'Transitional', 'default', 'headline',
      ['s_banner', 's_three_columns', 's_numbers', 's_company_team', 's_faq_collapse', 's_call_to_action'],
      shape='square', padding='normal', links='border-bottom'),
    T('fogon', "Fogón", 'Theme/Food', "Restaurant, Grill, Bistro, Tapas, Catering",
      "Tile green, saffron and charcoal with sign-painter slab headings: a full cover, the menu, a picture wall, "
      "reviews and a booking call to action. Suited for restaurants, grills and caterers.",
      [P('#2f5d50', '#d9a441', '#e7e9e4', '#ffffff', '#1d1d1b'), P('#7a1f1f', '#d9a441', '#ece8e3', '#ffffff', '#231a18'),
       P('#d9a441', '#6f9e8f', '#2a2c29', '#1d1d1b', '#efeeea', dark=True, menu=4, footer=4)],
      'Humanist', 'Antique', 'boxed', 'call_to_action',
      ['s_cover', 's_product_list', 's_image_text', 's_images_wall', 's_reviews_wall', 's_cta_centered'],
      shape='soft', padding='large'),
    T('galeria', "Galería", 'Theme/Personal', "Artist, Portfolio, Gallery, Illustration, Creative",
      "Ultramarine on a white cube, neo-grotesque type, square shapes and big images: a split intro, "
      "a masonry of works, a quote and contact. Suited for artists, illustrators and galleries.",
      [P('#2340d8', '#000000', '#efefec', '#ffffff', '#000000'), P('#c8102e', '#000000', '#efefec', '#ffffff', '#000000'),
       P('#ffb547', '#ffffff', '#1c1c1c', '#000000', '#efefec', dark=True, menu=4, footer=4)],
      'Neo-Grotesque', 'Neo-Grotesque', 'hamburger', 'minimalist',
      ['s_split_intro', 's_images_wall', 's_text_block', 's_quotes_carousel', 's_cta_centered'],
      shape='square', padding='normal', underline='always'),
    T('huerta', "Huerta", 'Theme/Retail', "Organic, Farm, Market, Grocery, Vegetables",
      "Leaf green and tomato on kraft, humanist type and rounded buttons: a banner, categories, how it "
      "works, the farmers and the FAQ. Suited for organic farms, markets and grocers.",
      [P('#4d7c2a', '#c8442f', '#efeadf', '#ffffff', '#22301a'), P('#7b2d4f', '#6f8f3a', '#f1ece4', '#ffffff', '#2a1d24'),
       P('#3f6b3a', '#e07b28', '#eef2e6', '#ffffff', '#1f2a1d')],
      'Humanist', 'Geometric Humanist', 'search', 'links',
      ['s_banner', 's_features', 's_process_steps', 's_image_text', 's_company_team', 's_faq_collapse', 's_cta_box'],
      shape='round', padding='normal'),
    T('lienzo', "Lienzo", 'Theme/Personal', "Photography, Film, Video, Portfolio, Wedding",
      "Dark canvas that lets pictures speak: a big carousel, an image wall, a short story and the services. "
      "Suited for photographers, filmmakers and video studios.",
      [P('#d8c8a8', '#a3a3a3', '#1a1a1a', '#000000', '#eeeeee', dark=True, menu=4, footer=4),
       P('#ffffff', '#9e9e9e', '#1a1a1a', '#000000', '#f5f5f5', dark=True, menu=4, footer=4),
       P('#000000', '#8a8a8a', '#f0f0ee', '#ffffff', '#000000')],
      'Geometric Humanist', 'Geometric Humanist', 'hamburger', 'minimalist',
      ['s_carousel', 's_images_wall', 's_text_block', 's_three_columns', 's_cta_centered'],
      shape='square', padding='large'),
    T('marea', "Marea", 'Theme/Travel', "Hotel, Beach, Surf, Resort, Holiday rental",
      "Ocean blue and sand, geometric type and rounded corners: a cover, rooms as cards, key images, "
      "reviews and booking. Suited for hotels, surf schools and holiday rentals.",
      [P('#0b5e7a', '#d9a86c', '#e9f1f2', '#ffffff', '#0c2a36'), P('#2f7f86', '#e9a23b', '#eef5f4', '#ffffff', '#123236'),
       P('#28536b', '#c9b18f', '#eef1ee', '#ffffff', '#14262f')],
      'Geometric Humanist', 'Geometric Humanist', 'default', 'centered',
      ['s_cover', 's_cards_soft', 's_key_images', 's_text_image', 's_reviews_wall', 's_cta_box'],
      shape='round', padding='normal'),
    T('nodo', "Nodo", 'Theme/Technology', "Startup, Software, App, SaaS, Technology",
      "Cobalt and teal on blue ink, with a slow fan of 3D glass panes beside the intro: a split intro, a bento grid of features, "
      "numbers, pricing comparison and the FAQ. Suited for startups, apps and software companies.",
      [P('#2836c8', '#0d8f86', '#f2f3f7', '#ffffff', '#10131c'), P('#0b6e4f', '#2836c8', '#eff4f1', '#ffffff', '#0f1a16'),
       P('#8fd0ff', '#7ee0d2', '#171a22', '#0c0e14', '#e8e9ee', dark=True, menu=4, footer=4)],
      'Neo-Grotesque', 'Neo-Grotesque', 'sales_one', 'mega_links',
      ['s_split_intro', 's_bento_grid', 's_numbers', 's_comparisons', 's_references_lite', 's_faq_collapse', 's_cta_centered'],
      shape='round', padding='normal'),
    T('pulso', "Pulso", 'Theme/Health and Fitness', "Gym, Fitness, CrossFit, Sports club, Coach",
      "Olympic plate red, blue and yellow on chalk white, condensed industrial headings and hard edges: a cover, the classes, numbers, "
      "pricing and the coaches. Suited for gyms, sport clubs and personal trainers.",
      [P('#d7262b', '#1e4fbf', '#ecebe8', '#ffffff', '#000000'), P('#1e4fbf', '#f2c200', '#eceef2', '#ffffff', '#0e1420'),
       P('#f2c200', '#d7262b', '#2a2b2e', '#1a1b1d', '#f4f4f2', dark=True, menu=4, footer=4)],
      'Neo-Grotesque', 'Industrial', 'stretch', 'call_to_action',
      ['s_cover', 's_features_wall', 's_numbers_showcase', 's_comparisons', 's_company_team', 's_cta_box'],
      shape='square', padding='large', header_size='1.05rem'),
    T('raiz', "Raíz", 'Theme/Community', "Nonprofit, Foundation, Community, Charity, NGO",
      "Warm green and sun yellow, friendly humanist type: a banner, the mission, numbers of impact, the "
      "team, stories and a donate call to action. Suited for foundations, NGOs and community groups.",
      [P('#2f6f4e', '#e3a83b', '#eef3ec', '#ffffff', '#1f2d26'), P('#5a7d2a', '#d86f45', '#f2f3ea', '#ffffff', '#24301a'),
       P('#b4462f', '#3c6e71', '#f6efe9', '#ffffff', '#2e221d')],
      'Humanist', 'Humanist', 'default', 'descriptive',
      ['s_banner', 's_text_image', 's_numbers_showcase', 's_company_team', 's_quotes_carousel', 's_call_to_action'],
      shape='round', padding='large'),
    T('semilla', "Semilla", 'Theme/Education', "School, Kindergarten, Kids, Classes, Daycare",
      "Bright primaries, rounded type and buttons, playful shapes: a banner, features, the timetable, the "
      "teachers and the FAQ. Suited for schools, kindergartens and kids' activities.",
      [P('#e63b2e', '#2b6fd6', '#fff4d6', '#ffffff', '#26304a'), P('#2b9348', '#ffb000', '#f1f8e9', '#ffffff', '#1d2b33'),
       P('#1f7a8c', '#ff8a00', '#eef6f7', '#ffffff', '#1d2a33')],
      'Rounded Sans', 'Rounded Sans', 'default', 'centered',
      ['s_banner', 's_features', 's_image_text', 's_company_team', 's_faq_collapse', 's_cta_box'],
      shape='pill', padding='large'),
    T('sendero', "Sendero", 'Theme/Blog', "Travel blog, Magazine, Writer, Journal, Stories",
      "Fountain-pen blue and stamp red with an old-style serif for reading: an image title, featured stories, a long text "
      "block, quotes and the newsletter. Suited for travel blogs, writers and small magazines.",
      [P('#24476b', '#b33a3a', '#e7ecef', '#ffffff', '#1d2733'), P('#3b5d50', '#b33a3a', '#ebefec', '#ffffff', '#1c2622'),
       P('#9fb7d6', '#e08a7a', '#1b222b', '#121820', '#e9edf2', dark=True, menu=4, footer=4)],
      'Old Style', 'Old Style', 'vertical', 'headline',
      ['s_image_title', 's_key_images', 's_text_block', 's_quotes_carousel', 's_cta_centered'],
      shape='soft', padding='normal', underline='always', base_size='1.0625rem'),
    T('taller', "Taller", 'Theme/Services', "Crafts, Workshop, Carpentry, Repair, Handmade",
      "Workwear blue, wood and sawdust grey with slab headings: a cover, the craft in steps, a picture wall, products and "
      "reviews. Suited for workshops, carpenters, craftsmen and repair shops.",
      [P('#2f4f6f', '#c47a2c', '#e9e6e1', '#ffffff', '#22201d'), P('#7f5539', '#3d5a4c', '#ece5dc', '#ffffff', '#2c1f16'),
       P('#9b3d12', '#4f6d7a', '#eceae6', '#ffffff', '#1d2b2a')],
      'Humanist', 'Slab Serif', 'boxed', 'links',
      ['s_cover', 's_process_steps', 's_images_wall', 's_text_image', 's_reviews_wall', 's_cta_box'],
      shape='soft', padding='normal'),
    T('vitral', "Vitral", 'Theme/Community', "Museum, Culture, Theater, Church, Heritage",
      "Deep crimson and gold with classical humanist type: a parallax, the program, key images, a "
      "timeline of history and opening hours. Suited for museums, theaters, churches and cultural centers.",
      [P('#8d0801', '#bf9b30', '#f6efe6', '#ffffff', '#241010'), P('#1f3c88', '#d4a017', '#eef0f6', '#ffffff', '#121a33'),
       P('#bf9b30', '#e5d3b3', '#1f1414', '#140d0d', '#f6efe6', dark=True, menu=4, footer=4)],
      'Classical Humanist', 'Classical Humanist', 'boxed', 'descriptive',
      ['s_parallax', 's_text_block', 's_key_images', 's_timeline', 's_opening_hours_alt', 's_cta_centered'],
      shape='square', padding='large'),
    T('codigo', "Código", 'Theme/Personal', "Developer, Portfolio, Open source, Documentation, Freelance",
      "White paper, link blue and syntax magenta with monospace headings over a 3D wireframe terrain: a split intro, projects grid, skills in "
      "numbers, a timeline and contact. Suited for developers, freelancers and open-source projects.",
      [P('#0050d8', '#b4009e', '#f0f1f3', '#ffffff', '#000000'), P('#0b7a5a', '#0050d8', '#eef3f1', '#ffffff', '#0b1512'),
       P('#7aa2ff', '#e07ad6', '#1b1d23', '#121317', '#e6e6e6', dark=True, menu=4, footer=4)],
      'System UI', 'Monospace Code', 'hamburger', 'minimalist',
      ['s_split_intro', 's_projects_grid_minimal', 's_numbers_list', 's_timeline', 's_cta_centered'],
      shape='soft', padding='compact', buttons='Monospace Code', navbar='Monospace Code'),
    T('clinica', "Clínica", 'Theme/Health and Fitness', "Clinic, Doctor, Dentist, Health, Veterinary",
      "Calm blue and mint, clean neo-grotesque type: a banner with booking, services, the doctors, "
      "numbers of trust, the FAQ and opening hours. Suited for clinics, dentists and vets.",
      [P('#1f6f8b', '#5fa88f', '#eef4f5', '#ffffff', '#14262e'), P('#2b7a78', '#3aafa9', '#eef7f6', '#ffffff', '#17252a'),
       P('#3d5a80', '#98c1d9', '#f1f6fa', '#ffffff', '#293241')],
      'Neo-Grotesque', 'Neo-Grotesque', 'sales_two', 'contact',
      ['s_banner', 's_three_columns', 's_company_team', 's_numbers', 's_faq_collapse', 's_opening_hours_alt'],
      shape='round', padding='normal'),
    T('balance', "Balance", 'Theme/Corporate', "Finance, Insurance, Accounting, Bank, Investment",
      "Bottle green and gold, transitional serif headings and precise layouts: a banner, numbers, "
      "services, a comparison of plans, references and the FAQ. Suited for finance and insurance firms.",
      [P('#1b4332', '#c9a227', '#f1f5f2', '#ffffff', '#132a20'), P('#0d3b66', '#b5832f', '#eef3f7', '#ffffff', '#0b1f2a'),
       P('#2d3142', '#bfc0c0', '#f3f4f6', '#ffffff', '#1c1e26')],
      'Neo-Grotesque', 'Transitional', 'sales_three', 'mega',
      ['s_banner', 's_numbers_showcase', 's_three_columns', 's_comparisons', 's_references', 's_faq_collapse'],
      shape='square', padding='normal'),
    T('estudio', "Estudio", 'Theme/Services', "Agency, Marketing, Branding, Digital, Creative studio",
      "Black, white and a loud yellow; heavy geometric headings and big type: a kickoff intro, services, "
      "work, clients and a bold call to action. Suited for agencies and creative studios.",
      [P('#ffd60a', '#000000', '#f0f0ee', '#ffffff', '#000000'), P('#ff006e', '#000000', '#f0f0ee', '#ffffff', '#000000'),
       P('#ffd60a', '#ffffff', '#1d1d1d', '#000000', '#f0f0ee', dark=True, menu=4, footer=4)],
      'Geometric Humanist', 'Geometric Humanist', 'stretch', 'headline',
      ['s_kickoff', 's_features_wall', 's_images_wall', 's_references_lite', 's_cta_box'],
      shape='pill', padding='large', underline='always'),
    T('cafe', "Café", 'Theme/Food', "Coffee shop, Tea room, Brunch, Roastery, Bar",
      "Green coffee, crema and kraft paper with condensed headings like a coffee sack: a cover, the menu, the origin story, a picture wall "
      "and opening hours. Suited for coffee shops, roasteries and brunch places.",
      [P('#2b4a3b', '#c2843f', '#e6dccb', '#ffffff', '#231f1c'), P('#3c2a21', '#2b4a3b', '#ebe5dc', '#ffffff', '#1a120d'),
       P('#c2843f', '#8fb29e', '#262320', '#1a1816', '#ece6dc', dark=True, menu=4, footer=4)],
      'Humanist', 'Industrial', 'default', 'centered',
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
      [P('#000000', '#686868', '#ecebe6', '#ffffff', '#000000'), P('#383b3a', '#a2a68e', '#ecebe2', '#f8f8f6', '#1b1c1b'),
       P('#f4f4f2', '#9fb7c9', '#1c1c1c', '#000000', '#f4f4f2', dark=True, menu=4, footer=4)],
      'Neo-Grotesque', 'Transitional', 'default', 'minimalist',
      ['s_title', 's_text_block', 's_image_text', 's_quotes_carousel', 's_text_block_split', 's_cta_centered'],
      shape='square', padding='normal', underline='always', base_size='1.0625rem'),
    T('quieto', "Quieto", 'Theme/Personal', "Minimal, Personal, Resume, One page, Simple",
      "Minimal single-color style of the open-source site builders: one accent, lots of white, system "
      "fonts, a title, a text block, three columns and contact. Suited for personal sites and one-pagers.",
      [P('#2b4c7e', '#7d8590', '#f4f5f2', '#ffffff', '#1a1d21'), P('#3f6f5c', '#80868b', '#f2f4f2', '#ffffff', '#1a201d'),
       P('#6b4f3a', '#8a8580', '#f5f3f0', '#ffffff', '#1f1b18')],
      'System UI', 'System UI', 'default', 'minimalist',
      ['s_title', 's_text_block', 's_three_columns', 's_hr', 's_cta_centered'],
      shape='soft', padding='compact'),
    T('bloques', "Bloques", 'Theme/Personal', "Landing page, Product, Launch, Waitlist, Simple",
      "Landing-page style of the open-source page builders: big hero, feature grid, a picture, numbers, "
      "testimonials and a sign-up block, with a soft 3D shape behind the intro. Suited for product launches and campaigns.",
      [P('#ff5a36', '#2b59c3', '#f3f1ee', '#ffffff', '#141b33'), P('#2b59c3', '#ffb000', '#eff2f8', '#ffffff', '#101a33'),
       P('#0f8a5f', '#ff5a36', '#eef5f1', '#ffffff', '#0d241b')],
      'Neo-Grotesque', 'Geometric Humanist', 'sales_four', 'call_to_action',
      ['s_cover', 's_features', 's_image_text', 's_numbers', 's_quotes_carousel', 's_cta_box'],
      shape='round', padding='large'),
    # Temas de webdoo_motion: cada uno nace de un generador animado y de
    # referencias reales de su oficio (ver doc/webdoo/motion.md).
    T('cifra', "Cifra", 'Theme/Technology', "Security, Software, Consulting, Infrastructure, DevOps",
      "Amber-on-black terminal style for security and infrastructure firms: a code-rain intro whose "
      "title decodes on load, monospace headings and server-room photographs.",
      [P('#e8a33d', '#7fa7c9', '#211c16', '#16130f', '#efe6d8', dark=True, menu=4, footer=4),
       P('#a9481c', '#2f5d7c', '#f3efe8', '#ffffff', '#1d1a16'),
       P('#d9d4c7', '#e8a33d', '#23272c', '#181b1f', '#e9e6df', dark=True, menu=4, footer=4)],
      'Neo-Grotesque', 'Monospace Code', 'search', 'minimalist',
      ['s_banner_contained', 's_numbers_grid', 's_features_grid', 's_timeline_list', 's_faq_collapse', 's_cta_card'],
      shape='square', padding='compact', navbar='Monospace Code', buttons='Monospace Code'),
    T('rosal', "Rosal", 'Theme/Florist', "Florist, Roses, Garden, Wedding flowers, Nursery",
      "Florist style with a climbing rose that grows beside the intro each time the page opens, an "
      "old-style serif, garden greens and rose reds, and photographs of the workshop.",
      [P('#b02e55', '#3e6b48', '#eef2ea', '#ffffff', '#1f2a22'),
       P('#9e2a4f', '#6f8f5e', '#f6eef0', '#ffffff', '#2a1f24'),
       P('#e48fa6', '#a7c4a0', '#1f2a22', '#16201a', '#f1efe9', dark=True, menu=4, footer=4)],
      'Humanist', 'Old Style', 'sales_one', 'descriptive',
      ['s_split_intro', 's_showcase', 's_text_image', 's_quotes_carousel_minimal', 's_cta_centered'],
      shape='pill', padding='large'),
    T('tinta', "Tinta", 'Theme/Tattoo', "Tattoo, Studio, Piercing, Illustration, Barber",
      "Blackwork tattoo-studio style: a tribal flourish drawn in on the intro, bone and ink with an "
      "oxblood accent, condensed industrial headings and a mosaic of portraits.",
      [P('#b3261e', '#c9b79c', '#262220', '#1a1716', '#ece6dc', dark=True, menu=4, footer=4),
       P('#a3241b', '#2b2b2b', '#ebe6de', '#f7f4ef', '#1a1716'),
       P('#6f9dbd', '#c2a36b', '#20262b', '#171b1f', '#e8e6e1', dark=True, menu=4, footer=4)],
      'Neo-Grotesque', 'Industrial', 'boxed', 'headline',
      ['s_hero_minimalist', 's_images_mosaic', 's_process_steps', 's_company_team', 's_faq_collapse', 's_cta_box'],
      shape='square', padding='normal'),
    T('viento', "Viento", 'Theme/Energy', "Energy, Wind, Climate, Engineering, Infrastructure",
      "Wind and climate engineering style: a flow field of moving air behind the intro, open sky blues "
      "with a signal orange, geometric headings and engineering photographs.",
      [P('#1d6fb8', '#2f8f80', '#eaf2f8', '#ffffff', '#0f2740'),
       P('#f08a3c', '#6fb0e0', '#13304d', '#0c2238', '#e9f1f7', dark=True, menu=4, footer=4),
       P('#2a7f62', '#2e6fa8', '#eef4f1', '#ffffff', '#12261e')],
      'Geometric Humanist', 'Geometric Humanist', 'stretch', 'links',
      ['s_kickoff', 's_numbers_framed', 's_image_features', 's_projects_grid', 's_tabs_images', 's_cta_centered'],
      shape='round', padding='normal'),
    T('azulejo', "Azulejo", 'Theme/Interior', "Tiles, Ceramics, Interior design, Architecture, Furniture",
      "Ceramic-tile and interior studio style: Truchet tiles turning slowly behind a cover card, "
      "cobalt and white with a glaze yellow, transitional headings and interior photographs.",
      [P('#1f4e9c', '#c98a12', '#eef2f9', '#ffffff', '#14213d'),
       P('#0e6f78', '#c0392b', '#f2f6f6', '#ffffff', '#102a2c'),
       P('#f2c14e', '#8fb0e8', '#13233f', '#0d1930', '#eef2f9', dark=True, menu=4, footer=4)],
      'Humanist', 'Transitional', 'default', 'centered',
      ['s_text_cover', 's_showcase', 's_images_wall', 's_media_list', 's_cta_box'],
      shape='soft', padding='large'),
    T('placa', "Placa", 'Theme/Electronics', "Electronics, Hardware, Repair, IoT, Engineering lab",
      "Hardware and electronics lab style: circuit traces with running pulses beside the intro, "
      "solder-mask green and gold, slab monospace headings and lab photographs.",
      [P('#1e7a46', '#a87a12', '#eef3ef', '#ffffff', '#132219'),
       P('#d4a640', '#5fb383', '#16261d', '#0f1c15', '#eaf0ea', dark=True, menu=4, footer=4),
       P('#2b5fab', '#c4541f', '#eff2f7', '#ffffff', '#141c2b')],
      'System UI', 'Monospace Slab', 'sales_two', 'contact',
      ['s_striped_top', 's_services_pack', 's_process_steps', 's_numbers_inline', 's_faq_collapse', 's_cta_mobile'],
      shape='soft', padding='compact'),
]

# Identity of each theme: its own hero block, block order, color bands, joining
# shapes, motif for its pictures (tools/webdoo/theme_art.py) and a few website
# values. Every hero is different, and none of them is the hero of an Odoo theme.
N = 'next'
DESIGNS = {
    'atelier': ('photo:theme_anelusia', {'btn-primary-outline': 'true'}, [
        S('s_framed_intro', cc=1, pt=96, pb=96, title="The Autumn Edit"),
        S('s_duo_images', cc=1, pt=0, pb=64),
        S('s_text_block_split', cc=2, pt=96, pb=96),
        S('s_images_mosaic', cc=5, pt=96, pb=96),
        S('s_awards_list', cc=1),
        S('s_quotes_carousel_minimal', cc=2),
        S('s_cta_card', cc=1, shape=None)]),
    'brisa': ('photo:theme_beauty', {}, [
        S('s_banner_connected', cc=5, title="Slow down. Breathe out.", shape=('Connections/13', {'c5': N}), veil='bg-black-50'),
        S('s_key_benefits', cc=1, shape=None),
        S('s_image_text_box', cc=2, shape=('Wavy/01', {'c4': N})),
        S('s_hours_and_place', cc=1),
        S('s_quotes_carousel_minimal', cc=3),
        S('s_cta_box', cc=2, pt=120, pb=120, shape=('Blobs/05', {'c1': 1}))]),
    'cantera': ('photo:theme_enark', {}, [
        S('s_striped_top', cc=5, pt=96, pb=128, title="We build what lasts", shape=('Connections/20', {'c5': N})),
        S('s_numbers_framed', cc=1, shape=None),
        S('s_process_steps', cc=2),
        S('s_projects_grid', cc=1),
        S('s_timeline_images', cc=5, pt=96, pb=96),
        S('s_references_tiles', cc=2),
        S('s_call_to_action', cc=4, pt=96, pb=96, shape=('Zigs/06', {'c4': 1, 'c5': 5}))]),
    'cumbre': ('photo:theme_treehouse:landscape_xl_1,set_2_square_md_5,ultrawide_lg_3,ultrawide_lg_6,landscape_xl_3,portrait_lg_1,set_catalog_landscape_lg_3,landscape_md_9', {}, [
        S('s_adventure', cc=1, height='full', shape=('Angular/05', {'c5': N})),
        S('s_key_images', cc=1),
        S('s_wavy_grid', cc=2, shape=None),
        S('s_timeline', cc=1, pt=96, pb=96),
        S('s_reviews_wall', cc=5, shape=('Nature/06', {'c1': 4, 'c3': 3, 'c5': 1})),
        S('s_cta_centered', cc=4, pt=128, pb=128, shape=('Angular/04', {'c5': 5}))]),
    'dulce': ('photo:theme_bistro:ultrawide_lg_4,set_catalog_square_md_6,landscape_xl_3,set_2_square_md_5,portrait_lg_2,set_catalog_landscape_lg_3,landscape_xl_2', {}, [
        S('s_bento_banner', cc=2, pt=48, pb=48, title="Freshly baked, every morning"),
        S('s_product_list', cc=1, pt=96, pb=96),
        S('s_shape_image', cc=3, pt=96, pb=96, shape=('Wavy/14', {'c1': 4, 'c3': 4})),
        S('s_images_wall', cc=1),
        S('s_hours_and_place', cc=2, shape=('Blobs/02', {'c1': 1, 'c2': 2})),
        S('s_cta_box', cc=4, shape=('Floats/13', {'c1': 4, 'c2': 3, 'c5': 2}))]),
    'faro': ('photo:theme_clean', {}, [
        S('s_about_bold', cc=1, pt=128, pb=112, title="Counsel you can rely on, for decades to come."),
        S('s_three_columns', cc=2, pt=80, pb=80),
        S('s_big_number', cc=5, shape=None),
        S('s_achievements_list', cc=1),
        S('s_company_team', cc=2, pt=80, pb=80),
        S('s_faq_horizontal', cc=1),
        S('s_call_to_action', cc=5, shape=None)]),
    'fogon': ('photo:theme_bistro:set_catalog_landscape_lg_4,portrait_lg_3,set_catalog_landscape_lg_1,ultrawide_lg_6,set_catalog_landscape_lg_2,ultrawide_lg_3,set_catalog_square_md_4,set_2_square_md_4', {}, [
        S('s_text_cover', cc=5, title="Fire, smoke and good company"),
        S('s_product_list', cc=1, pt=96, pb=96),
        S('s_image_frame', cc=2, shape=('Rainy/04', {'c1': 1, 'c5': 5})),
        S('s_masonry_block', cc=1),
        S('s_reviews_wall', cc=5),
        S('s_cta_centered', cc=4, pt=112, pb=112, shape=('Zigs/06', {'c4': 4, 'c5': 5}))]),
    'galeria': ('photo:theme_avantgarde', {'btn-primary-outline': 'true', 'btn-primary-outline-border-width': '2px'}, [
        S('s_images_constellation', cc=5, pt=96, pb=96, title="Shapes, colors and stories"),
        S('s_image_frame', cc=4, pt=96, pb=96),
        S('s_masonry_block', cc=1),
        S('s_title_split', cc=1, pt=96, pb=96),
        S('s_quotes_carousel_minimal', cc=2),
        S('s_cta_centered', cc=5, pt=128, pb=128)]),
    'huerta': ('photo:theme_orchid', {}, [
        S('s_wavy_grid', cc=2, title="Grown slowly, picked today", shape=None),
        S('s_cards_soft', cc=1, pt=80, pb=80),
        S('s_showcase_square', cc=1),
        S('s_company_team_shapes', cc=2, shape=None),
        S('s_faq_collapse', cc=1, pt=80, pb=80),
        S('s_cta_box', cc=4, pt=112, pb=112, shape=('Nature/03', {'c1': 3}))]),
    'lienzo': ('photo:theme_monglia', {}, [
        S('s_quadrant', cc=1, height='full'),
        S('s_images_wall', cc=1),
        S('s_tabs_images', cc=2, pt=96, pb=96),
        S('s_text_block', cc=1, pt=96, pb=48),
        S('s_cta_centered', cc=5, pt=128, pb=128, shape=('Grids/06', {'c5': 1}))]),
    'marea': ('photo:theme_real_estate', {}, [
        S('s_cover', cc=5, height='full', title="Wake up to the sound of the sea", shape=('Wavy/31', {'c1': 1, 'c3': 3, 'c5': 4}),
          veil='bg-black-75'),
        S('s_sidegrid', cc=1),
        S('s_features_wave', cc=3, shape=None),
        S('s_quotes_carousel', cc=1),
        S('s_cta_box', cc=4, pt=128, pb=128, shape=('Wavy/09', {'c1': 3, 'c5': 5}))]),
    'nodo': ('3d:glass', {}, [
        S('s_banner', cc=5, pt=160, pb=160, height='full', title="Software that stays out of your way", scene='glass',
          shape=None, drop=['/div/div/div[4]', '/div/div/div[3]', '/div/div/div[2]']),
        S('s_numbers', cc=2, pt=64, pb=64),
        S('s_comparisons', cc=1, pt=96, pb=96),
        S('s_references_tiles', cc=2),
        S('s_faq_collapse', cc=1, pt=80, pb=80),
        S('s_cta_mockups', cc=5, shape=('Floats/12', {'c1': 1, 'c2': 2, 'c3': 3, 'c5': 4}))]),
    'pulso': ('photo:theme_zenith:landscape_md_2,landscape_md_6,ultrawide_lg_2,set_2_square_md_2,landscape_md_5,portrait_lg_3,set_catalog_landscape_lg_2,ultrawide_lg_6,set_2_square_md_6', {'btn-ripple': 'true'}, [
        S('s_striped_center_top', cc=5, pt=96, title="No excuses. Just results.", shape=None, drop=['//figcaption']),
        S('s_numbers_showcase', cc=4, pt=96, pb=96),
        S('s_services_grid', cc=1),
        S('s_company_team', cc=2, pt=80, pb=80),
        S('s_comparisons', cc=1),
        S('s_cta_box', cc=4, shape=('Rainy/06', {'c1': 5, 'c2': 2, 'c3': 3}))]),
    'raiz': ('photo:theme_treehouse:set_catalog_landscape_lg_1,landscape_md_5,ultrawide_lg_5,landscape_md_3,portrait_lg_2,set_2_square_md_3,set_catalog_square_md_3', {}, [
        S('s_empowerment', cc=1, pt=96, pb=96, title="Together, we grow deeper roots"),
        S('s_big_number', cc=4, shape=('Connections/07', {'c5': N})),
        S('s_image_text', cc=1, pt=96, pb=96),
        S('s_timeline', cc=2, pt=80, pb=80),
        S('s_quotes_carousel', cc=1),
        S('s_call_to_action', cc=3, pt=112, pb=112, shape=None)]),
    'semilla': ('photo:theme_kiddo:set_1_landscape_md_3,landscape_xl_3,set_2_square_md_2,set_1_landscape_md_1,ultrawide_lg_4,set_catalog_landscape_lg_3,ultrawide_lg_1,set_catalog_landscape_lg_1', {}, [
        S('s_intro_pill', cc=2, pt=96, pb=96, title="Where curious kids grow"),
        S('s_features', cc=1, pt=80, pb=80),
        S('s_cards_soft', cc=3, shape=('Wavy/14', {'c1': 4, 'c3': 4})),
        S('s_company_team_shapes', cc=1),
        S('s_faq_collapse', cc=2, pt=80, pb=80),
        S('s_cta_box', cc=4, shape=('Geometric/03', {'c1': 2, 'c2': 3, 'c3': 4}))]),
    'sendero': ('photo:theme_aviato', {}, [
        S('s_image_title', cc=5, pt=192, pb=96, title="Notes from the road"),
        S('s_media_list', cc=1, pt=80, pb=80),
        S('s_text_block', cc=1),
        S('s_picture', cc=2, shape=None),
        S('s_quotes_carousel_minimal', cc=1),
        S('s_cta_centered', cc=2, pt=112, pb=112, shape=('Travel/03', {'c1': 1, 'c3': 3, 'c5': 5}))]),
    'taller': ('photo:theme_vehicle', {}, [
        S('s_image_text_overlap', cc=2, pt=96, pb=96, title="Made by hand, built to last"),
        S('s_process_steps', cc=1),
        S('s_images_wall', cc=5),
        S('s_product_list', cc=2, pt=80, pb=80),
        S('s_reviews_wall', cc=1),
        S('s_cta_box', cc=4, shape=('Patterns/02', {'c5': 2}))]),
    'vitral': ('photo:theme_notes', {}, [
        S('s_motto', cc=5, title="Art is the memory of a people", shape=('Geometric/02', {'c1': 1, 'c2': 2, 'c3': 4})),
        S('s_key_images', cc=1, pt=96, pb=96),
        S('s_timeline_images', cc=2),
        S('s_hours_and_place', cc=1),
        S('s_cta_centered', cc=5, pt=128, pb=128, shape=('Patterns/05', {'c5': 2}))]),
    'codigo': ('3d:terrain', {}, [
        S('s_title_split', cc=5, pt=192, pb=192, title="I write software that ships.", scene='terrain'),
        S('s_mockup_image', cc=2, shape=None),
        S('s_projects_grid_minimal', cc=1),
        S('s_numbers_list', cc=2),
        S('s_timeline', cc=1, pt=80, pb=80),
        S('s_cta_centered', cc=4, pt=96, pb=96, shape=('Grids/01', {'c5': 5}))]),
    'clinica': ('photo:theme_care', {}, [
        S('s_image_text_box', cc=2, pt=96, pb=128, title="Care you can trust", shape=('Connections/08', {'c5': N})),
        S('s_three_columns', cc=1, pt=64, pb=64),
        S('s_numbers_framed', cc=1, shape=('Blobs/05_001', {'c1': 3})),
        S('s_company_team', cc=2, pt=80, pb=80),
        S('s_faq_collapse', cc=1, pt=80, pb=80),
        S('s_hours_and_place', cc=3, shape=None)]),
    'balance': ('photo:theme_nano', {}, [
        S('s_card_offset', cc=5, pt=96, pb=96, title="Grow your wealth with clarity"),
        S('s_numbers_showcase', cc=1),
        S('s_comparisons', cc=2, pt=80, pb=80),
        S('s_references_tiles', cc=1),
        S('s_faq_horizontal', cc=2),
        S('s_call_to_action', cc=5, shape=('Airy/16', {'c5': 2}))]),
    'estudio': ('photo:theme_artists', {'btn-primary-flat': 'true'}, [
        S('s_features_wall', cc=4, title="We make brands impossible to ignore", shape=None),
        S('s_services_grid', cc=1, pt=96, pb=96),
        S('s_big_number', cc=5, shape=('Bold/14', {'c1': 1, 'c5': 4})),
        S('s_images_mosaic', cc=1),
        S('s_references_tiles', cc=2),
        S('s_cta_box', cc=4, pt=128, pb=128, shape=('Geometric/02', {'c1': 5, 'c2': 2, 'c3': 4}))]),
    'cafe': ('photo:theme_bistro:landscape_md_1,ultrawide_lg_5,portrait_lg_1,set_catalog_landscape_lg_3,set_2_square_md_5,landscape_xl_2', {}, [
        S('s_bento_block', cc=2, pt=48, pb=48, title="Slow coffee, warm mornings"),
        S('s_pricelist_cafe', cc=1),
        S('s_text_image', cc=2, pt=96, pb=96, shape=None),
        S('s_images_wall', cc=1),
        S('s_hours_and_place', cc=5, shape=('Miscellaneous/05', {'c3': 2, 'c4': 1})),
        S('s_cta_centered', cc=1, pt=96, pb=96)]),
    'alianza': ('photo:theme_yes', {}, [
        S('s_carousel_intro', cc=2),
        S('s_text_block_split', cc=1, pt=96, pb=96),
        S('s_timeline', cc=2, pt=80, pb=80, shape=None),
        S('s_duo_images', cc=1),
        S('s_quotes_carousel_minimal', cc=2),
        S('s_cta_centered', cc=1, pt=128, pb=128, shape=('Airy/06', {'c2': 1}))]),
    'ensayo': ('photo:theme_bookstore', {'btn-primary-outline': 'true'}, [
        S('s_title', cc=1, pt=160, pb=48, title="Essays on slow living"),
        S('s_text_block_split', cc=1, pt=48, pb=96),
        S('s_picture', cc=2),
        S('s_manifesto', cc=1, pt=96, pb=96),
        S('s_text_block', cc=1, pt=96, pb=96),
        S('s_cta_centered', cc=2, pt=96, pb=96)]),
    'quieto': ('photo:theme_muse', {'btn-primary-outline': 'true'}, [
        S('s_unveil', cc=1, pt=128, pb=96, title="Hello. I make simple things."),
        S('s_text_block', cc=1, pt=48, pb=48),
        S('s_three_columns', cc=1, pt=48, pb=48),
        S('s_hr', cc=1),
        S('s_cta_centered', cc=1, pt=96, pb=128)]),
    'bloques': ('photo:theme_graphene:set_catalog_square_md_1,set_2_square_md_4,landscape_xl_3,set_2_square_md_6,landscape_md_4,set_2_square_md_3', {}, [
        S('s_hero_about', cc=1, pt=128, pb=128, title="The first version is almost ready. Be there when it ships.",
          scene='blob', shape=None, drop=['/div/div/div[2]'], classes={'/div/div/div[1]': ('col-lg-7', 'col-lg-12')}),
        S('s_bento_grid', cc=2, pt=96, pb=96, shape=None, classes={
            f'/div/div/div[{n}]/div[hasclass(\'o_we_bg_filter\')]': ('bg-black-75', 'bg-black-50') for n in (1, 4, 5)}),
        S('s_cta_mockups', cc=1, shape=None),
        S('s_numbers', cc=4, pt=64, pb=64),
        S('s_quotes_carousel', cc=1),
        S('s_cta_box', cc=5, pt=112, pb=112, shape=None)]),
    'cifra': ('photo:theme_zap', {}, [
        S('s_banner_contained', cc=1, pt=160, pb=160, height='full', title="We find the hole before someone else does.",
          motion='code', anim='decode', shape=None),
        S('s_numbers_grid', cc=2, pt=64, pb=64),
        S('s_features_grid', cc=1, pt=96, pb=96),
        S('s_timeline_list', cc=2, pt=80, pb=80),
        S('s_faq_collapse', cc=1, pt=80, pb=80),
        S('s_cta_card', cc=5, pt=96, pb=96, shape=None)]),
    'rosal': ('photo:theme_orchid', {}, [
        S('s_split_intro', cc=3, title="Roses grown here, cut this morning", motion='rose', anim='blur',
          drop=['/div/div/div[2]'], classes={'/div/div/div[1]': ('col-lg-5', 'col-lg-4')}),
        S('s_showcase', cc=1, pt=96, pb=96),
        S('s_text_image', cc=2, pt=96, pb=96, shape=None),
        S('s_quotes_carousel_minimal', cc=1),
        S('s_cta_centered', cc=3, pt=112, pb=112, motion='rose', shape=None)]),
    'tinta': ('photo:theme_linea', {}, [
        S('s_hero_minimalist', cc=1, pt=160, pb=160, title="Black ink, drawn for one skin only.", motion='tribal', anim='wipe',
          drop=['/div/div/div[3]'], classes={'/div/div/div[2]': ('col-lg-6 pt24', 'col-lg-4 offset-lg-1')}),
        S('s_images_mosaic', cc=2),
        S('s_process_steps', cc=1, pt=96, pb=96),
        S('s_company_team', cc=2, pt=80, pb=80),
        S('s_faq_collapse', cc=1, pt=80, pb=80),
        S('s_cta_box', cc=5, pt=112, pb=112, shape=None)]),
    'viento': ('photo:theme_enark', {}, [
        S('s_kickoff', cc=5, pt=232, pb=120, title="Clean power from moving air", motion='flow', anim='blur', shape=None),
        S('s_numbers_framed', cc=1, pt=96, pb=96),
        S('s_image_features', cc=2, pt=96, pb=96),
        S('s_projects_grid', cc=1),
        S('s_tabs_images', cc=2, pt=80, pb=80),
        S('s_cta_centered', cc=5, pt=128, pb=128, motion='flow', motion_side='full', shape=None)]),
    'azulejo': ('photo:theme_loftspace', {}, [
        S('s_text_cover', cc=5, title="Tiles that turn a floor into a pattern", motion='truchet', motion_side='full',
          anim='wipe', drop=['/div/div/div[2]']),
        S('s_showcase', cc=1, pt=96, pb=96),
        S('s_images_wall', cc=1),
        S('s_media_list', cc=2, pt=80, pb=80),
        S('s_cta_box', cc=4, pt=112, pb=112, shape=None)]),
    'placa': ('photo:theme_eclipse', {}, [
        S('s_striped_top', cc=1, pt=128, pb=128, title="Boards designed, built and repaired here", motion='circuit',
          anim='typewriter', shape=None, drop=['/div/div/div[1]']),
        S('s_services_pack', cc=2, pt=96, pb=96),
        S('s_process_steps', cc=1, pt=96, pb=96),
        S('s_numbers_inline', cc=2, pt=64, pb=64),
        S('s_faq_collapse', cc=1, pt=80, pb=80),
        S('s_cta_mobile', cc=5, pt=96, pb=96, shape=None)]),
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
        elif block['scene'] and block['scene'] not in theme_art_scenes():
            errors.append(f"unknown 3D scene {block['scene']}")
        elif block['motion'] and block['motion'] not in MOTION_SCENES:
            errors.append(f"unknown motion background {block['motion']}")
        elif block['anim'] and block['anim'] not in ANIM_CLASSES:
            errors.append(f"unknown heading animation {block['anim']}")
        elif block['shape'] and block['shape'][0] not in shape_colors():
            errors.append(f"unknown shape {block['shape'][0]}")
        else:
            # an xpath that finds nothing breaks the configurator of the theme
            root = snippet_root(block['name'])
            for rel in [*block['drop'], *block['classes']]:
                if not root.xpath('.' + _xpath_lxml(rel)):
                    errors.append(f"{block['name']}: nothing at {rel}")
    if spec['art']:
        import theme_art
        if spec['art'].startswith('photo:'):
            source, _, prefer = spec['art'][6:].partition(':')
            folder = THEMES / source / 'static/src/img/configurator'
            if not folder.is_dir():
                errors.append(f"no photographs in {source}")
            errors += [f"no photograph {name} in {source}" for name in filter(None, prefer.split(','))
                       if not (folder / f'{name}.webp').exists()]
        elif spec['art'] not in theme_art.MOTIFS and spec['art'][3:] not in theme_art.SCENE_BG:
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


def theme_art_scenes():
    import theme_art
    return theme_art.SCENE_BG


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
            if key in _removed_images(block):
                continue
            if key in lib and not key.startswith(KEEP_IMAGES):
                _url, w, h = lib[key]
                scale = min(1, MAX_SIDE / max(w, h))
                out[key] = (round(w * scale), round(h * scale))
    return out


def _removed_images(block):
    """Picture keys a block no longer shows: dropped elements, background of a 3D block."""
    import re
    from lxml import etree
    if not block['drop'] and not block['scene']:
        return set()
    root = snippet_root(block['name'])
    gone = [el for rel in block['drop'] for el in root.xpath('.' + _xpath_lxml(rel))]
    xml = ''.join(etree.tostring(el).decode() for el in gone)
    if block['scene']:
        xml += (root.get('style') or '') + ''.join(etree.tostring(el).decode() for el in root.xpath(
            "./span[contains(@class, 's_parallax_bg_wrap')]"))
    return set(re.findall(r"/(?:web/image|html_editor/image_shape)/website\.([a-z0-9_]+)", xml))


def _bg_index(block):
    if block.get('cc'):
        return CC_BG[block['cc']]
    classes = (snippet_root(block['name']).get('class') or '').split()
    for n in range(1, 6):
        if f'o_cc{n}' in classes:
            return CC_BG[n]
    return CC_BG[1]


def _xpath_lxml(rel):
    """The view xpath ``hasclass()`` written for plain lxml."""
    import re
    return re.sub(r"hasclass\('([^']+)'\)",
                  lambda m: f"contains(concat(' ', normalize-space(@class), ' '), ' {m.group(1)} ')", rel)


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
        drops = list(block['drop'])
        if block['scene'] or block['motion']:
            remove += [c for c in classes if c in BG_CLASSES]
            if block['scene']:
                attrs.append(f'<attribute name="data-webdoo3d">{block["scene"]}</attribute>')
            else:
                attrs.append(f'<attribute name="data-webdoo-motion">{block["motion"]}</attribute>')
                if block['motion_side']:
                    attrs.append(f'<attribute name="data-webdoo-motion-side">{block["motion_side"]}</attribute>')
            attrs += [f'<attribute name="{a}"></attribute>' for a in BG_ATTRS if root.get(a) is not None]
            if 'background-image' in (root.get('style') or ''):
                attrs.append('<attribute name="style"></attribute>')
            drops += ["/span[hasclass('s_parallax_bg_wrap')]", "/div[hasclass('o_we_bg_filter')]"]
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
        for rel, (cadd, cremove) in block['classes'].items():
            inner.append(f'    <xpath expr="{sel}{rel}" position="attributes">\n'
                         f'        <attribute name="class" add="{cadd}" remove="{cremove}" separator=" "/>\n'
                         f'    </xpath>')
        for rel in drops:
            # an xpath only takes its first match: repeat it for each element
            for _ in range(len(root.xpath('.' + _xpath_lxml(rel)))):
                inner.append(f'    <xpath expr="{sel}{rel}" position="replace"/>')
        if block.get('veil'):
            own = [d for d in root.findall('div') if 'o_we_bg_filter' in (d.get('class') or '').split()]
            if own:  # the block's own filter, where it is (after its parallax picture)
                inner.append(f"    <xpath expr=\"{sel}/div[hasclass('o_we_bg_filter')]\" position=\"attributes\">\n"
                             f'        <attribute name="class">o_we_bg_filter {block["veil"]}</attribute>\n'
                             f'        <attribute name="style"></attribute>\n'
                             f'    </xpath>')
            else:
                parallax = root.find("span[@class='s_parallax_bg_wrap']") is not None
                where = (f"{sel}/span[hasclass('s_parallax_bg_wrap')]\" position=\"after" if parallax
                         else f"{sel}/*[1]\" position=\"before")
                inner.append(f'    <xpath expr="{where}">\n'
                             f'        <div class="o_we_bg_filter {block["veil"]}"/>\n'
                             f'    </xpath>')
        if block['title'] or block['anim']:
            heading = next((el.tag for el in root.iter() if el.tag in ('h1', 'h2')), None)
            if heading and block['title']:
                inner.append(f'    <xpath expr="(//{heading})[1]" position="replace" mode="inner">'
                             f'{html.escape(block["title"], quote=False)}</xpath>')
            if heading and block['anim']:
                inner.append(f'    <xpath expr="(//{heading})[1]" position="attributes">\n'
                             f'        <attribute name="class" add="o_animate {ANIM_CLASSES[block["anim"]]}" separator=" "/>\n'
                             f'    </xpath>')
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
    art = spec['art']
    if art.startswith('photo:'):
        source, _, prefer = art[6:].partition(':')
        if not (THEMES / source / '__manifest__.py').is_file():
            sys.exit(f"{source} is not in themes/: run `python3 odoo/tools/webdoo_themes.py fetch --odoo-themes` first")
        return theme_art.photo_jobs(THEMES / source, images, base, spec['slug'], prefer.split(',') if prefer else ())
    if art.startswith('3d:'):
        draw = lambda w, h, seed: theme_art.scene_job(art[3:], colors, w, h, seed)  # noqa: E731
    else:
        draw = lambda w, h, seed: theme_art.draw(art, colors, w, h, seed)  # noqa: E731
    return [(draw(w, h, f"{spec['slug']}:{key}"), str(base / f'{key}.webp'), w, h)
            for key, (w, h) in images.items()]


HEADER = "// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.\n"
PY_HEADER = "# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.\n"


# Color combinations of the builder: background, then the default link, primary
# and secondary button colors of each (html_editor.variables.scss presets).
CC_DEFAULTS = {1: (4, 1, 1, 2), 2: (3, 1, 1, 2), 3: (2, 1, 1, 3), 4: (1, 5, 5, 3), 5: (5, 1, 1, 3)}


def _luminance(hex_color):
    v = [int(hex_color.lstrip('#')[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    v = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def contrast(a, b):
    la, lb = _luminance(a), _luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _label(color):
    """Contrast of a color with the black or white text the frontend puts on it."""
    return max(contrast(color, '#212529'), contrast(color, '#ffffff'))


def _muted(bg):
    """Contrast of muted text (80% opaque, see mute-color) on ``bg``."""
    text = '#212529' if contrast('#212529', bg) >= 4.5 or contrast('#212529', bg) > contrast('#ffffff', bg) else '#ffffff'
    t = [int(text[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(bg[i:i + 2], 16) for i in (1, 3, 5)]
    mix = '#' + ''.join(f'{round(x * 0.8 + y * 0.2):02x}' for x, y in zip(t, b))
    return contrast(mix, bg)


def copyright_cc(colors, footer):
    """Color combination of the copyright bar: the footer's when its muted text
    reaches 4.5:1, else the first one that does."""
    for cc in (footer, 2, 1, 5, 4, 3):
        if _muted(colors[CC_DEFAULTS[cc][0] - 1]) >= 4.5:
            return cc
    return footer


def contrast_keys(colors, outline=()):
    """Palette keys ('o-cc3-link': 'o-color-5', ...) for the combinations whose
    default link or button color does not reach WCAG AA on their background:
    links need 4.5:1 with the background, a button needs 4.5:1 between its color
    and its own black or white label, and 1.5:1 with the background to be seen;
    an outline button (``outline``: 'btn-primary', 'btn-secondary') is only its
    label, so 4.5:1 with the background."""
    keys = {}
    c = dict(enumerate(colors, 1))
    label = lambda x: max(contrast(c[x], '#000000'), contrast(c[x], '#ffffff'))  # noqa: E731
    for cc, (bg, link, primary, secondary) in CC_DEFAULTS.items():
        order = lambda first: [first] + [k for k in (1, 2, 5, 4, 3) if k not in (first, bg)]  # noqa: E731
        ok = [k for k in order(link) if contrast(c[k], c[bg]) >= 4.5]
        best = ok[0] if ok else max(order(link), key=lambda k: contrast(c[k], c[bg]))
        if best != link:
            keys[f'o-cc{cc}-link'] = f'o-color-{best}'
        for role, default in (('btn-primary', primary), ('btn-secondary', secondary)):
            if role in outline:
                good = lambda k: contrast(c[k], c[bg]) >= 4.5  # noqa: E731
            else:
                good = lambda k: label(k) >= 4.5 and contrast(c[k], c[bg]) >= 1.5  # noqa: E731
            ok = [k for k in order(default) if good(k)]
            best = ok[0] if ok else max(order(default), key=lambda k: min(label(k), contrast(c[k], c[bg]) * 3))
            if best != default:
                keys[f'o-cc{cc}-{role}'] = f'o-color-{best}'
    return keys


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
        copyright = pal['copyright'] or copyright_cc(c, pal['footer'])
        if copyright != pal['footer'] or pal['copyright']:
            extra += f"\n        'copyright': {copyright},"
        outline = [r for r in ('btn-primary', 'btn-secondary') if spec['values'].get(f'{r}-outline') == 'true']
        extra += ''.join(f"\n        '{k}': '{v}'," for k, v in contrast_keys(c, outline).items())
        lines.append(f"    '{name}': (\n" + ''.join(
            f"        'o-color-{k}': {v},\n" for k, v in enumerate(c, 1)) + extra.lstrip('\n') + "\n    ),")
    lines.append("));\n")
    for name, pal in names:
        lines.append(f"$o-selected-color-palettes-names: append($o-selected-color-palettes-names, '{name}');")
        if pal['dark']:
            lines.append(f"$o-dark-color-palette-names: append($o-dark-color-palette-names, '{name}');")
    # text and button labels: black or white, whichever reaches WCAG AA (Odoo: 2.9)
    lines += ["", "$o-frontend-min-contrast-ratio: 4.5;"]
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


def write_odoo_photos(jobs):
    """Keep themes/odoo_photos.json in step with the photographs just cropped: the
    Odoo design themes are not in the repository, so odoo/tools/webdoo_themes.py
    downloads them and redoes these crops (needs them fetched first)."""
    import json
    path = THEMES / 'odoo_photos.json'
    rows = {tuple(r[:1]): r for r in json.loads(path.read_text())} if path.is_file() else {}
    for job, out, w, h in jobs:
        dest = str(Path(out).resolve().relative_to(THEMES.resolve()))
        rows.pop((dest,), None)
        if isinstance(job, dict) and 'photo' in job:
            rows[(dest,)] = [dest, str(Path(job['photo']).resolve().relative_to(THEMES.resolve())), w, h]
    rows = sorted(rows.values())
    path.write_text('[\n' + ',\n'.join(json.dumps(r) for r in rows) + '\n]\n')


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
        write_odoo_photos(jobs)
    print(f"{len(SPECS)} theme specs{' checked' if args.check else ' written'}")
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
