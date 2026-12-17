"""Validation/projection shared by the domain services."""
from shared import attachments as media_attachments


def clean_attachments(items, required=False, label='附件'):
    if not isinstance(items,list) or len(items)>50 or (required and not items):
        raise ValueError(f'{label}请上传1至50个文件' if required else f'{label}最多上传50个文件')
    cleaned=[]
    for item in items:
        if not isinstance(item,dict): raise ValueError(f'{label}格式不正确')
        name=str(item.get('name','附件'))[:160]
        mime=str(item.get('type','application/octet-stream'))[:100]
        content=str(item.get('data',''))
        if not media_attachments.valid(content):
            raise ValueError(f'{label}格式不正确/单个文件过大')
        if not (mime.startswith('image/') or mime=='application/pdf'):
            raise ValueError(f'{label}仅支持图片/PDF')
        cleaned.append({'name':name,'type':mime,'data':content})
    return cleaned
