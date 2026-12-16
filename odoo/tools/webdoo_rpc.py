# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Cliente JSON-RPC mínimo para servicios externos (IA del editor, configurador).

Reemplaza a ``odoo.addons.iap.tools.iap_tools`` en ``html_editor`` y ``website``
para que Webdoo no dependa del módulo ``iap``. Expone los mismos nombres que
usan esos módulos: ``iap_jsonrpc``, ``InsufficientCreditError`` e
``IAPServerError``. Los extremos se configuran con los parámetros de sistema
que ya leen esos módulos.
"""
import logging
import uuid

import requests

from odoo import modules
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class InsufficientCreditError(Exception):
    pass


class IAPServerError(requests.HTTPError):
    pass


def iap_jsonrpc(url, method='call', params=None, timeout=15, raise_user_error=False):
    if modules.module.current_test:
        if raise_user_error:
            raise UserError("Unavailable during tests.")  # pylint: disable=missing-gettext
        raise IAPServerError("Unavailable during tests.")
    try:
        return _jsonrpc(url, method, params, timeout)
    except InsufficientCreditError:
        raise
    except Exception as e:
        if raise_user_error:
            raise UserError(f"An error occurred while reaching {url}.") from e  # pylint: disable=missing-gettext
        raise


def _jsonrpc(url, method, params, timeout):
    payload = {'jsonrpc': '2.0', 'method': method, 'params': params, 'id': uuid.uuid4().hex}
    _logger.info('jsonrpc %s', url)
    response = requests.post(url, json=payload, timeout=timeout)
    response.raise_for_status()
    data = response.json()
    if 'error' in data:
        name = (data['error'].get('data') or {}).get('name', '').rpartition('.')[-1]
        if name == 'InsufficientCreditError':
            error = InsufficientCreditError(data['error']['data'].get('message'))
            error.data = data['error']['data']
            raise error
        _logger.warning('jsonrpc %s failed on the remote server', url)
        raise IAPServerError('An error occurred on the remote server')
    return data.get('result')
