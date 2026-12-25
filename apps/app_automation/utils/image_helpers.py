# -*- coding: utf-8 -*-
"""
图片工具函数（Serializer 使用）
"""


def get_element_image_url(image_path):
    """
    构建元素图片URL（被 Serializer 使用）
    
    参数:
        image_path: 相对路径，如 "common/login.png"（已包含分类）
    
    返回:
        完整URL: "/app-automation-templates/common/login.png"
    """
    if not image_path:
        return None
    return f"/app-automation-templates/{image_path}"


def template_file(path):
    from pathlib import Path
    from django.conf import settings
    from rest_framework.exceptions import ValidationError

    root = (Path(settings.BASE_DIR) / 'apps/app_automation/Template').resolve()
    if (not isinstance(path, str) or '\\' in path or '\x00' in path or
            len(path.split('/')) != 2 or any(part in ('', '.', '..') for part in path.split('/'))):
        raise ValidationError('无效的图片路径')
    target = root / path
    if target.resolve() != target or target.suffix.lower() not in ('.png', '.jpg', '.jpeg'):
        raise ValidationError('无效的图片路径或格式')
    return target


def new_image(request, category, suffix):
    import re
    from uuid import uuid4
    from django.core.signing import TimestampSigner
    from rest_framework.exceptions import ValidationError

    if not isinstance(category, str) or not re.fullmatch(r'[\w-]{1,100}', category):
        raise ValidationError('无效的图片分类')
    salt = f'app-image:{request.user.pk}:{category}:{suffix.lower()}'
    filename = TimestampSigner(salt=salt, sep='.').sign(uuid4().hex)
    return template_file(f'{category}/{filename}{suffix.lower()}')


def pending_upload(request, path):
    from django.core.signing import TimestampSigner, BadSignature
    file = template_file(path)
    salt = f'app-image:{request.user.pk}:{file.parent.name}:{file.suffix}'
    try:
        TimestampSigner(salt=salt, sep='.').unsign(file.stem, max_age=3600)
    except BadSignature:
        return False
    return file.is_file()
