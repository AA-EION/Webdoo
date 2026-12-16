# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Webdoo AI',
    'version': '1.0.0',
    # Webdoo releases of the series this module supports (see module-guidelines.md).
    'webdoo': {'versions': '>=20.0.1'},
    'category': 'Website/Website',
    'summary': 'AI engine of the website: your own agent (MCP), an AI account (OAuth) or an API key',
    'description': """
The AI engine writes, translates and optimizes the content of the website,
without depending on any outside service:

* **My AI agent (MCP)**: no key. Webdoo leaves the AI work as tasks and the
  agent connected to the Webdoo MCP server (Claude, ChatGPT, Cursor...) does it.
* **Sign in with an AI account**: ChatGPT (Plus or Pro plan), OpenRouter,
  Hugging Face.
* **API key**: OpenAI, Anthropic, Google Gemini, Mistral, DeepSeek, xAI, Groq,
  OpenRouter, Hugging Face, Ollama or any OpenAI-compatible API. The models are
  listed from the provider.

It also replaces the remote services of the website configurator (industries,
texts) and of the editor (AI text, translation). The Pexels key set here gives
photos to the image dialog of webdoo_media (free photos without a key
otherwise).
""",
    'author': 'Issen Software Group',
    'website': 'https://issensoftware.com',
    'depends': ['website', 'html_editor', 'webdoo_mcp'],
    'data': [
        'security/ir.access.csv',
        'views/webdoo_ai_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'webdoo_ai/static/src/configurator/**/*',
        ],
        'website.website_builder_assets': [
            'webdoo_ai/static/src/editor/**/*',
        ],
    },
    'auto_install': ['website'],
    'license': 'LGPL-3',
}
