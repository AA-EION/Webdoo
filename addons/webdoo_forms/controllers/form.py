# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
import json
import logging
import threading
import time
from collections import defaultdict, deque

from odoo import modules
from odoo.http import request

from odoo.addons.website.controllers.form import WebsiteForm

_logger = logging.getLogger(__name__)

HONEYPOT = 'webdoo_hp'
STARTED = 'webdoo_ts'
MIN_SECONDS = 2
# Odoo's own browser tours fill and send forms in well under MIN_SECONDS, many
# times from 127.0.0.1: the speed and rate checks are off while Odoo's tests run,
# except in this module's tests, which turn them on.
CHECK_IN_TESTS = False
RATE_WINDOW = 600  # s
RATE_MAX = 10      # envíos por visitante y ventana
# Claves técnicas que no son respuestas del visitante
TECHNICAL = {'csrf_token', 'website_form_signature', 'recaptcha_token_response', 'turnstile_captcha',
             'cf-turnstile-response', 'email_to', HONEYPOT, STARTED}

_hits = defaultdict(deque)
_hits_lock = threading.Lock()


def _rate_limited(key):
    now = time.monotonic()
    with _hits_lock:
        hits = _hits[key]
        while hits and now - hits[0] > RATE_WINDOW:
            hits.popleft()
        if len(hits) >= RATE_MAX:
            return True
        hits.append(now)
        if len(_hits) > 10000:  # do not grow without limit: forget old visitors
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > RATE_WINDOW]:
                del _hits[k]
        return False


class WebdooWebsiteForm(WebsiteForm):

    def _webdoo_is_spam(self, kwargs):
        if kwargs.get(HONEYPOT):
            return 'honeypot'
        if modules.module.current_test and not CHECK_IN_TESTS:
            return False
        started = kwargs.get(STARTED)
        if started:
            try:
                if time.time() - int(started) / 1000 < MIN_SECONDS:
                    return 'too fast'
            except ValueError:
                return 'bad timestamp'
        if _rate_limited(request.httprequest.remote_addr or ''):
            return 'rate'
        return False

    def _handle_website_form(self, model_name, **kwargs):
        spam = self._webdoo_is_spam(kwargs)
        for key in (HONEYPOT, STARTED):
            kwargs.pop(key, None)
            request.params.pop(key, None)
        if spam:
            _logger.info("website form dropped as spam (%s)", spam)
            if spam == 'rate':
                return json.dumps({'error': request.env._("Too many messages sent. Please try again later.")})
            if spam == 'too fast':
                # A person with autofill can be this fast: say so, nothing is lost.
                return json.dumps({'error': request.env._("Please wait a moment and send the form again.")})
            # al bot se le responde como si todo hubiera ido bien
            return json.dumps({'id': 0})
        res = super()._handle_website_form(model_name, **kwargs)
        try:
            result = json.loads(res)
        except (TypeError, ValueError):
            return res
        if isinstance(result, dict) and result.get('id'):
            self._webdoo_register(model_name, result['id'], kwargs)
        return res

    def _webdoo_register(self, model_name, res_id, kwargs):
        model = request.env['ir.model'].sudo()._get(model_name)
        labels = {}
        if model:
            labels = {f.name: f.field_description for f in model.field_id}
        answers = []
        for key, value in kwargs.items():
            if key in TECHNICAL or hasattr(value, 'filename'):
                continue
            answers.append({'name': key, 'label': labels.get(key, key), 'value': str(value)})
        referer = request.httprequest.headers.get('Referer') or ''
        page = referer.split(request.httprequest.host_url.rstrip('/'), 1)[-1] if referer else ''
        try:
            with request.env.cr.savepoint():
                request.env['webdoo.form.submission'].sudo()._record_submission(
                    request.env.website, page[:500], model_name, res_id, answers)
        except Exception:  # el envío del visitante no debe fallar por la bandeja
            _logger.exception("could not store the form submission")
