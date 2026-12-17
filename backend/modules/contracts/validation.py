"""Original input constraints expressed through Pydantic."""
from typing import Literal, Annotated
from datetime import date
from pydantic import BaseModel, ConfigDict, Field, field_validator
from decimal import Decimal
Text=Annotated[str,Field(max_length=500)]
class Input(BaseModel):
    model_config=ConfigDict(str_strip_whitespace=True,extra='ignore')
class Item(Input):
    brand:Text|None=None
    productName:Annotated[str,Field(max_length=200)]=''
    model:Text|None=None
    spec:Text|None=None
    unit:Annotated[str,Field(max_length=10)]|None=None
    unitPrice:float=Field(default=0,ge=0,allow_inf_nan=False)
    quantity:float=Field(default=1,ge=0,allow_inf_nan=False)
    lineTotal:float|None=Field(default=None,ge=0,allow_inf_nan=False)
    @field_validator('unitPrice','lineTotal')
    @classmethod
    def decimals(cls,v):
        if v is not None and abs(v*100-round(v*100))>=1e-6:raise ValueError('金额最多两位小数')
        return v
    @field_validator('quantity')
    @classmethod
    def integral(cls,v):
        if v!=int(v):raise ValueError('数量须为整数')
        return v
class ContractInput(Input):
    source:Literal['ours','customer']|None=None
    title:Text|None=None
    partyAName:Text|None=None
    partyACreditCode:Text|None=None
    partyAAddress:Text|None=None
    partyAContact:Text|None=None
    partyAPhone:Text|None=None
    partyAEmail:Text|None=None
    partyABank:Text|None=None
    partyAAccount:Text|None=None
    customerId:int|None=None
    ourCompanyId:int|None=None
    sealId:int|None=None
    invoiceType:Text|None=None
    payMethod:Text|None=None
    signDate:date|None=None
    startDate:date|None=None
    endDate:date|None=None
    contractNo:Annotated[str,Field(max_length=40)]|None=None
    productRemark:Annotated[str,Field(max_length=1000)]|None=None
    deliveryTime:Annotated[str,Field(max_length=200)]|None=None
    deliveryAddress:Annotated[str,Field(max_length=300)]|None=None
    disputeParty:Literal['supplier','buyer']|None=None
    priceMode:Literal['incl','excl']|None=None
    items:list[Item]|None=Field(default=None,max_length=200)
    @field_validator('contractNo',mode='before')
    @classmethod
    def blank_number(cls,v):return None if isinstance(v,str) and not v.strip() else v
class CompanyInput(Input):
    name:str=Field(min_length=1,max_length=200)
    creditCode:Annotated[str,Field(max_length=200)]|None=None
    legalPerson:Annotated[str,Field(max_length=200)]|None=None
    contact:Annotated[str,Field(max_length=200)]|None=None
    phone:Annotated[str,Field(max_length=200)]|None=None
    email:Annotated[str,Field(max_length=200)]|None=None
    bankName:Annotated[str,Field(max_length=200)]|None=None
    bankAccount:Annotated[str,Field(max_length=200)]|None=None
    address:Annotated[str,Field(max_length=200)]|None=None
    isDefault:bool=False
    enabled:bool=True
class RuleInput(Input):
    name:str=Field(min_length=1,max_length=100)
    description:str=Field(min_length=1,max_length=1000)
    level:Literal['high','mid','low']
    scope:Literal['all','ours','customer']='all'
