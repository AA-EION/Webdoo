# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Herramientas de los módulos opcionales del sitio: blog, tienda, pagos y eventos.

Cada herramienta declara el módulo que la necesita (``module=``), así que solo
aparece cuando ese módulo está instalado; no hacen falta módulos puente.
"""
import base64
import binascii

from odoo.tools.binary import BinaryBytes

from . import mcp_tool

POST_FIELDS = ['name', 'subtitle', 'blog_id', 'author_name', 'tag_ids', 'is_published', 'published_date',
               'website_url', 'teaser_manual', 'website_meta_title', 'website_meta_description']
PRODUCT_FIELDS = ['name', 'list_price', 'type', 'default_code', 'is_published', 'public_categ_ids',
                  'website_url', 'description_ecommerce', 'website_sequence', 'currency_id', 'sale_ok']
EVENT_FIELDS = ['name', 'date_begin', 'date_end', 'date_tz', 'address_id', 'seats_max', 'seats_taken',
                'is_published', 'website_url', 'tag_ids']
PROVIDER_FIELDS = ['name', 'code', 'active', 'is_live', 'is_published', 'payment_method_ids', 'company_id']


def _image(data_base64):
    try:
        return BinaryBytes(base64.b64decode(data_base64, validate=True))
    except binascii.Error as e:
        raise ValueError("image_base64 is not valid base64") from e


def _get(env, model, record_id):
    record = env[model].browse(record_id).exists()
    if not record:
        raise ValueError(f"{model} {record_id} not found")
    return record


# -- Blog -----------------------------------------------------------------------------

@mcp_tool('blog_list_posts', module='website_blog', readonly=True, title="Blog posts",
          description="Blogs and their posts, newest first.",
          schema={'type': 'object', 'properties': {
              'blog_id': {'type': 'integer'}, 'search': {'type': 'string'},
              'published': {'type': 'boolean'}, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}}})
def blog_list_posts(env, blog_id=None, search=None, published=None, limit=50):
    domain = []
    if blog_id:
        domain.append(('blog_id', '=', blog_id))
    if search:
        domain.append(('name', 'ilike', search))
    if published is not None:
        domain.append(('is_published', '=', published))
    return {'blogs': env['blog.blog'].search_read([], ['name', 'subtitle', 'website_id']),
            'posts': env['blog.post'].search_read(domain, POST_FIELDS, limit=limit, order='published_date desc, id desc')}


@mcp_tool('blog_save_post', module='website_blog', title="Write a blog post",
          description="Create (no post_id) or change a blog post: title, subtitle, teaser, tags, date, "
                      "publication and SEO. A new post needs blog_id (blog_list_posts) or blog_name to create the "
                      "blog. The body is edited with the block tools (model blog.post, record_id, field content), "
                      "as in the editor.",
          schema={'type': 'object', 'properties': {
              'post_id': {'type': 'integer'}, 'blog_id': {'type': 'integer'}, 'blog_name': {'type': 'string'},
              'name': {'type': 'string'}, 'subtitle': {'type': 'string'},
              'teaser': {'type': 'string'}, 'tags': {'type': 'array', 'items': {'type': 'string'}},
              'is_published': {'type': 'boolean'},
              'published_date': {'type': 'string', 'description': 'UTC, YYYY-MM-DD HH:MM:SS'},
              'website_meta_title': {'type': 'string'}, 'website_meta_description': {'type': 'string'}}})
def blog_save_post(env, post_id=None, blog_id=None, blog_name=None, tags=None, teaser=None, **values):
    values = {k: v for k, v in values.items() if v is not None}
    if blog_name and not blog_id:
        blog = env['blog.blog'].search([('name', '=', blog_name)], limit=1) or env['blog.blog'].create({'name': blog_name})
        blog_id = blog.id
    if blog_id:
        values['blog_id'] = blog_id
    if teaser is not None:
        values['teaser_manual'] = teaser
    if tags is not None:
        Tag = env['blog.tag']
        values['tag_ids'] = [(6, 0, [(Tag.search([('name', '=', t)], limit=1) or Tag.create({'name': t})).id
                                     for t in tags])]
    if post_id:
        post = _get(env, 'blog.post', post_id)
        post.write(values)
    else:
        if not values.get('blog_id') or not values.get('name'):
            raise ValueError("a new post needs name and blog_id or blog_name")
        post = env['blog.post'].create(values)
    return post.read(POST_FIELDS)[0]


# -- Tienda -----------------------------------------------------------------------------

@mcp_tool('shop_list_products', module='website_sale', readonly=True, title="Shop products",
          description="Products of the online shop with price, publication and categories.",
          schema={'type': 'object', 'properties': {
              'search': {'type': 'string'}, 'published': {'type': 'boolean'}, 'category_id': {'type': 'integer'},
              'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}, 'offset': {'type': 'integer', 'minimum': 0}}})
def shop_list_products(env, search=None, published=None, category_id=None, limit=50, offset=0):
    domain = [('sale_ok', '=', True)]
    if search:
        domain += ['|', ('name', 'ilike', search), ('default_code', 'ilike', search)]
    if published is not None:
        domain.append(('is_published', '=', published))
    if category_id:
        domain.append(('public_categ_ids', 'child_of', category_id))
    Product = env['product.template']
    return {'total': Product.search_count(domain),
            'products': Product.search_read(domain, PRODUCT_FIELDS, limit=limit, offset=offset, order='website_sequence, name'),
            'categories': env['product.public.category'].search_read([], ['name', 'parent_id', 'sequence'])}


@mcp_tool('shop_save_product', module='website_sale', title="Create or change a product",
          description="Create (no product_id) or change a shop product: name, price, kind (goods or service), "
                      "categories (by name, created if missing), main image, publication. The description of the "
                      "product page is edited with the block tools (model product.template, field "
                      "description_ecommerce), as in the editor.",
          dynamic_gates=lambda env, args: {'files'} if args.get('image_base64') else set(),
          schema={'type': 'object', 'properties': {
              'product_id': {'type': 'integer'}, 'name': {'type': 'string'}, 'list_price': {'type': 'number'},
              'type': {'type': 'string', 'enum': ['consu', 'service', 'combo']},
              'default_code': {'type': 'string', 'description': 'Internal reference / SKU'},
              'categories': {'type': 'array', 'items': {'type': 'string'}},
              'image_base64': {'type': 'string'}, 'is_published': {'type': 'boolean'},
              'website_sequence': {'type': 'integer'}}})
def shop_save_product(env, product_id=None, categories=None, image_base64=None, **values):
    values = {k: v for k, v in values.items() if v is not None}
    if categories is not None:
        Category = env['product.public.category']
        values['public_categ_ids'] = [(6, 0, [(Category.search([('name', '=', c)], limit=1)
                                               or Category.create({'name': c})).id for c in categories])]
    if image_base64:
        values['image_1920'] = _image(image_base64)
    if product_id:
        product = _get(env, 'product.template', product_id)
        product.write(values)
    else:
        if not values.get('name'):
            raise ValueError("a new product needs a name")
        values.setdefault('sale_ok', True)
        product = env['product.template'].create(values)
    return product.read(PRODUCT_FIELDS)[0]


@mcp_tool('shop_list_orders', module='website_sale', readonly=True, title="Shop orders",
          description="Orders and abandoned carts of the online shop, newest first.",
          schema={'type': 'object', 'properties': {
              'state': {'type': 'string', 'enum': ['draft', 'sent', 'sale', 'cancel']},
              'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}}})
def shop_list_orders(env, state=None, limit=50):
    domain = [('website_id', '!=', False)]
    if state:
        domain.append(('state', '=', state))
    orders = env['sale.order'].search(domain, limit=limit, order='date_order desc')
    return {'orders': [{
        'id': o.id, 'name': o.name, 'date': o.date_order, 'customer': o.partner_id.display_name,
        'email': o.partner_id.email, 'state': o.state, 'total': o.amount_total, 'currency': o.currency_id.name,
        'lines': [{'product': l.product_id.display_name, 'quantity': l.product_uom_qty, 'subtotal': l.price_subtotal}
                  for l in o.order_line]} for o in orders]}


# -- Pagos ------------------------------------------------------------------------------

def _provider_credentials(provider):
    prefix = provider.code + '_'
    return [n for n, f in provider._fields.items() if n.startswith(prefix) and f.type in ('char', 'selection', 'boolean')]


@mcp_tool('payments_list_providers', module='payment', readonly=True, title="Payment providers",
          description="Payment providers (Wompi, Stripe, PayPal, Mercado Pago...), their state (disabled, test, "
                      "enabled) and which of their credentials are set.")
def payments_list_providers(env):
    providers = env['payment.provider'].with_context(active_test=False).search([])
    result = []
    for provider in providers:
        data = provider.read(PROVIDER_FIELDS)[0]
        data['state'] = 'disabled' if not provider.active else ('enabled' if provider.is_live else 'test')
        data['credentials'] = {n: bool(provider.sudo()[n]) for n in _provider_credentials(provider)}
        result.append(data)
    return {'providers': result}


@mcp_tool('payments_set_provider', module='payment', gates=('secrets',), title="Set up a payment provider",
          description="Turn a payment provider on (state 'enabled' or 'test') or off, publish it on the website "
                      "and set its credentials (field names from payments_list_providers, e.g. "
                      "wompi_public_key).",
          schema={'type': 'object', 'required': ['provider_id'], 'properties': {
              'provider_id': {'type': 'integer'},
              'state': {'type': 'string', 'enum': ['disabled', 'test', 'enabled']},
              'is_published': {'type': 'boolean'}, 'credentials': {'type': 'object'}}})
def payments_set_provider(env, provider_id, state=None, is_published=None, credentials=None):
    provider = _get(env.with_context(active_test=False), 'payment.provider', provider_id)
    values = dict(credentials or {})
    unknown = set(values) - set(_provider_credentials(provider))
    if unknown:
        raise ValueError(f"not credentials of {provider.code}: {sorted(unknown)}")
    if state:
        values.update(active=state != 'disabled', is_live=state == 'enabled')
    if is_published is not None:
        values['is_published'] = is_published
    provider.write(values)
    return payments_list_providers(env)


# -- Eventos ----------------------------------------------------------------------------

@mcp_tool('events_list', module='website_event', readonly=True, title="Events",
          description="Events with dates, place, seats and publication.",
          schema={'type': 'object', 'properties': {
              'upcoming': {'type': 'boolean', 'default': True}, 'search': {'type': 'string'}}})
def events_list(env, upcoming=True, search=None):
    domain = []
    if upcoming:
        domain.append(('date_end', '>=', env.cr.now()))
    if search:
        domain.append(('name', 'ilike', search))
    return {'events': env['event.event'].search_read(domain, EVENT_FIELDS, order='date_begin', limit=200)}


@mcp_tool('events_save', module='website_event', title="Create or change an event",
          description="Create (no event_id) or change an event: name, start and end (UTC, YYYY-MM-DD HH:MM:SS), "
                      "time zone, seats limit (0 = unlimited) and publication. The event page is edited with the "
                      "block tools (model event.event, field description), as in the editor.",
          schema={'type': 'object', 'properties': {
              'event_id': {'type': 'integer'}, 'name': {'type': 'string'}, 'date_begin': {'type': 'string'},
              'date_end': {'type': 'string'}, 'date_tz': {'type': 'string'}, 'seats_max': {'type': 'integer'},
              'is_published': {'type': 'boolean'},
              'address_id': {'type': 'integer', 'description': 'Contact (res.partner) of the venue'}}})
def events_save(env, event_id=None, seats_max=None, **values):
    values = {k: v for k, v in values.items() if v is not None}
    if seats_max is not None:
        values.update(seats_max=seats_max, seats_limited=bool(seats_max))
    if event_id:
        event = _get(env, 'event.event', event_id)
        event.write(values)
    else:
        if not (values.get('name') and values.get('date_begin') and values.get('date_end')):
            raise ValueError("a new event needs name, date_begin and date_end")
        event = env['event.event'].create(values)
    return event.read(EVENT_FIELDS)[0]


@mcp_tool('events_list_registrations', module='website_event', readonly=True, title="Event registrations",
          description="People registered to an event.",
          schema={'type': 'object', 'required': ['event_id'], 'properties': {'event_id': {'type': 'integer'}}})
def events_list_registrations(env, event_id):
    registrations = env['event.registration'].search([('event_id', '=', event_id)])
    return {'registrations': registrations.read(['name', 'email', 'phone', 'state', 'create_date'])}
