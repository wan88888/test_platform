"""Build safe diagnostic copies. Never use these values to send a request."""
import json
import re
from urllib.parse import unquote_plus

MASK = '******'
SECRET_KEYS = {'authorization', 'proxyauthorization', 'cookie', 'setcookie', 'auth',
               'password', 'passwd', 'pwd', 'secret', 'apikey', 'token', 'credential', 'access', 'refresh', 'jwt', 'xamzsignature',
               'webhook', 'webhookurl', 'sessionid', 'csrftoken', 'xsrftoken', 'privatekey', 'accesskey',
               'accesskeyid', 'signature', 'bearer', 'basic'}
QUERY_PAIR = re.compile(r'(^|[?&#;\s])([^?&#;=\s]+)=([^&#;\s]*)')
URL_USERINFO = re.compile(r'(https?://)[^/@\s?#]+@', re.I)
AUTH_VALUE = re.compile(r'\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]+', re.I)


def sensitive(key):
    name = re.sub(r'[^a-z0-9]', '', str(key).lower())
    return name in SECRET_KEYS or name.endswith(('token', 'apikey', 'secret', 'password', 'privatekey', 'accesskey', 'authorization', 'cookie'))


def redact(value):
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, dict):
        # Editors support both {Authorization: value} and [{key: Authorization, value: ...}].
        named_secret = sensitive(value.get('key', value.get('name', '')))
        result = {}
        for key, item in value.items():
            if sensitive(key) or (named_secret and key in ('value', 'currentValue', 'initialValue')):
                result[key] = MASK
            else:
                result[key] = redact(item)
        # Older assertion results did not retain the header name or JSON selector.
        if value.get('type') in ('header', 'json_path') and 'passed' in value:
            selector = value.get('header_name') or value.get('json_path')
            if not isinstance(selector, str) or not selector or any(sensitive(part) for part in re.findall(r'[\w-]+', selector)):
                for field in ('actual', 'expected', 'expected_value'):
                    if field in result:
                        result[field] = MASK
        return result
    if not isinstance(value, str):
        return value
    if value.lstrip().startswith(('{', '[')):
        try:
            parsed = json.loads(value)
        except (ValueError, RecursionError):
            pass
        else:
            safe = redact(parsed)
            if safe != parsed:
                return json.dumps(safe, ensure_ascii=False)
    value = URL_USERINFO.sub(r'\1******@', value)
    value = AUTH_VALUE.sub(r'\1 ******', value)
    return QUERY_PAIR.sub(lambda m: m[1] + m[2] + '=' + MASK
                          if sensitive(unquote_plus(m[2])) else m[0], value)


def restore_masked(value, stored):
    """Only restore placeholders which match the same saved field or named row."""
    if isinstance(value, dict) and isinstance(stored, dict):
        return {key: restore_masked(item, stored.get(key)) for key, item in value.items()}
    if isinstance(value, list) and isinstance(stored, list):
        def identity(item):
            if isinstance(item, dict):
                return item.get('key') or item.get('name')
            return None
        named = {identity(item): item for item in stored if identity(item)}
        return [restore_masked(item, named.get(identity(item)) if identity(item)
                               else stored[i] if i < len(stored) else None)
                for i, item in enumerate(value)]
    if stored is not None and (value == MASK or value == redact(stored)):
        return stored
    return value
