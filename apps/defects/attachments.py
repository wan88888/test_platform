import os

from rest_framework import status
from rest_framework.response import Response

ATTACHMENT_MAX_SIZE = 10 * 1024 * 1024
ALLOWED_ATTACHMENT_EXTENSIONS = {
    '.txt',
    '.log',
    '.pdf',
    '.png',
    '.jpg',
    '.jpeg',
    '.gif',
    '.webp',
    '.doc',
    '.docx',
    '.xls',
    '.xlsx',
    '.zip',
}
ALLOWED_ATTACHMENT_CONTENT_TYPES = {
    'text/plain',
    'application/pdf',
    'image/png',
    'image/jpeg',
    'image/gif',
    'image/webp',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/vnd.ms-excel',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'application/zip',
    'application/x-zip-compressed',
}

def validate_attachment(upload_file):
    ext = os.path.splitext(upload_file.name)[1].lower()
    if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
        allowed = '、'.join(sorted(ALLOWED_ATTACHMENT_EXTENSIONS))
        return Response(
            {'file': f'不支持的附件类型，请上传以下格式之一：{allowed}'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if upload_file.size > ATTACHMENT_MAX_SIZE:
        return Response(
            {'file': '附件大小不能超过 10MB'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    content_type = (upload_file.content_type or '').lower()
    if content_type and content_type not in ALLOWED_ATTACHMENT_CONTENT_TYPES:
        return Response(
            {'file': f'不支持的附件内容类型：{content_type}'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return None
