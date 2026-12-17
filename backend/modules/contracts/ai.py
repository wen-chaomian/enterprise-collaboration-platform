"""LangChain OpenAI-compatible provider and original offline demonstration mode."""
import json,re,os
from typing import Literal,Generic,TypeVar
import httpx
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from openai import OpenAIError
from langsmith import tracing_context
from pydantic import BaseModel,Field
from . import mock_ai

class AiError(Exception):
 def __init__(self,message='AI 暂时无法识别,可重试,或手动填写'):super().__init__(message)
class Issue(BaseModel):
 rule_id:int|None=None
 paragraph_ids:list[int]=Field(default_factory=list)
 level:Literal['high','mid','low']
 clause_ref:str=''
 original_text:str=''
 problem:str=Field(min_length=1)
 suggestion:str=''
class RuleDecision(BaseModel):
 rule_id:int
 status:Literal['hit','passed','unconfirmed']
 basis:str
 paragraph_ids:list[int]=Field(default_factory=list)
class ReviewOutput(BaseModel):
 decisions:list[RuleDecision]=Field(default_factory=list)
 issues:list[Issue]
 passed:list[str]=Field(default_factory=list)
class Revision(BaseModel):
 clause_ref:str=''
 original_text:str
 revised_text:str=Field(min_length=1)
class ReviseOutput(BaseModel):revisions:list[Revision]
T=TypeVar('T')
class ExtractField(BaseModel,Generic[T]):
 value:T|None
 confidence:float=Field(ge=0,le=1)
 source_text:str=''
class ExtractOutput(BaseModel):
 title:ExtractField[str]
 party_a:ExtractField[str]
 party_b:ExtractField[str]
 amount:ExtractField[float]
 sign_date:ExtractField[str]
 start_date:ExtractField[str]
 end_date:ExtractField[str]
SCHEMAS={'review':ReviewOutput,'auto_revise':ReviseOutput,'extract_info':ExtractOutput}

class Provider:
 def __init__(self,kind='mock',base_url='',key='',model='',transport=None):
  self.kind=kind;self.base_url=base_url;self.key=key;self.model=model;self.transport=transport
 def complete(self,task,system,user,context):
  if self.kind!='openai-compatible':return json.dumps(mock_ai.complete(task,context),ensure_ascii=False)
  if not all((self.base_url,self.key,self.model)):raise AiError('AI 服务未配置完整(接口地址、密钥、模型),请到「AI模型与集成」补全,或切换为 mock')
  with httpx.Client(timeout=90,transport=self.transport) as client:
   model=ChatOpenAI(model=self.model,api_key=self.key,base_url=self.base_url.rstrip('/'),temperature=0,timeout=90,max_retries=0,http_client=client)
   prompt=ChatPromptTemplate.from_messages([('system','{system}'),('human','{user}')])
   with tracing_context(enabled=False):
    result=(prompt|model.bind(response_format={'type':'json_object'})).invoke({'system':system,'user':user})
  if not isinstance(result.content,str) or not result.content:raise AiError('AI 服务返回内容为空')
  return result.content

 def ping(self):
  if self.kind=='mock':return
  self.complete('review','只输出 JSON','返回 {"ok":true}',{})

def parse_json(raw):
 text=re.sub(r'^```(?:json)?\s*','',raw.strip(),flags=re.I);text=re.sub(r'\s*```$','',text)
 try:return json.loads(text)
 except ValueError:
  match=re.search(r'\{[\s\S]*\}',text)
  if not match:raise ValueError('返回内容不是 JSON')
  return json.loads(match[0])

def call_json(provider,task,system,user,context):
 for attempt in range(2):
  try:return PydanticOutputParser(pydantic_object=SCHEMAS[task]).parse(json.dumps(parse_json(provider.complete(task,system,user,context)),ensure_ascii=False)).model_dump()
  except (OpenAIError,httpx.HTTPError,ValueError,KeyError,TypeError,AiError):pass
 raise AiError()
