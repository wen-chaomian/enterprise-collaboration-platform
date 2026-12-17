"""Business API groups. Public URLs stay compatible with existing workspaces."""
from fastapi import APIRouter
from core.schemas import JsonObject, LoginRequest, TrackingCorrection

from core.route_catalog import PREFIXES

GROUPS = PREFIXES

def register_routes(application, dispatch):
    for group, prefixes in GROUPS.items():
        router = APIRouter(prefix='/api', tags=[group])
        for prefix in prefixes:
            for suffix in ('', '/{resource:path}'):
                for method in ('GET','POST','PUT'):
                    if prefix in ('health','order-sync','module-sync','order-events','boss-orders') and method != 'GET': continue
                    extra = {'security':[{'BearerAuth':[]}]}
                    if method in ('POST','PUT'):
                        model = LoginRequest if prefix == 'login' and not suffix else JsonObject
                        extra['requestBody'] = {'content':{'application/json':{'schema':model.model_json_schema()}},'required':False}
                    router.add_api_route('/'+prefix+suffix, dispatch, methods=[method],
                        name=prefix+'_'+method+('_resource' if suffix else ''),
                        summary=group+' · '+prefix+' · '+method, openapi_extra=extra)
        application.include_router(router)
    original = application.openapi
    def schema():
        value = original()
        value.setdefault('components', {}).setdefault('securitySchemes', {})['BearerAuth'] = {'type':'http','scheme':'bearer'}
        value['info']['description'] = ('现有业务接口兼容目录。resource 为原接口子路径；具体操作、权限、金额日期和状态规则仍由业务服务校验。'
            '现阶段不是可直接供 Agent 执行的工具清单，接入时必须逐操作声明参数和写入审批。')
        return value
    application.openapi = schema
