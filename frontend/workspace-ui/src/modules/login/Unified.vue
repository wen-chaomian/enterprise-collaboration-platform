<script setup>
import {ref} from 'vue'
import {loginAction,enter,tabAccountKey} from '../../core/login-entry.js'
const key='platform.remembered.v1'
function read(){
 try {
  const entries=JSON.parse(localStorage.getItem(key)||'[]')
  const clean=entries.filter(item=>item?.account && item.credential).map(({account,name,credential})=>({account,name,credential}))
  if(JSON.stringify(entries)!==JSON.stringify(clean))localStorage.setItem(key,JSON.stringify(clean))
  return clean
 } catch {return []}
}
if(typeof indexedDB!=='undefined')indexedDB.deleteDatabase('platform-local-login')
const accounts=ref(read())
const previousAccount=sessionStorage.getItem(tabAccountKey)
const selected=ref(previousAccount ? accounts.value.find(item=>item.account===previousAccount) || null : accounts.value[0] || null)
const account=ref(previousAccount || selected.value?.account || '')
const password=ref(''),remember=ref(false),open=ref(false),busy=ref(false),message=ref('')
function choose(item){
 selected.value=item
 account.value=item?.account||''
 password.value=''
 remember.value=false
 open.value=false
 message.value=''
}
function update(account,item){const list=read().filter(x=>x.account!==account);if(item)list.unshift(item);localStorage.setItem(key,JSON.stringify(list));accounts.value=list}
async function forget(item){busy.value=true;try{await loginAction({action:'forget',credential:item.credential});update(item.account);if(sessionStorage.getItem(tabAccountKey)===item.account)sessionStorage.removeItem(tabAccountKey);if(selected.value?.account===item.account)choose(null)}catch(e){message.value=e.message}finally{busy.value=false}}
async function submit(){
 if(busy.value)return
 busy.value=true;open.value=false;message.value=''
 try{
  const item=selected.value
  const user=await loginAction(item?{action:'remembered',account:item.account,credential:item.credential}:{account:account.value.trim(),password:password.value,remember:remember.value})
  const {credential,...session}=user
  if(credential)update(user.account,{account:user.account,name:user.name,credential})
  password.value=''
  enter(session)
 }catch(e){if(e.code==='REMEMBERED_EXPIRED'){const previous=account.value;update(previous);choose(null);account.value=previous}message.value=e.message}
 finally{busy.value=false}
}
function track(e){const el=e.currentTarget,r=el.getBoundingClientRect();el.style.setProperty('--mx',((e.clientX-r.left)/r.width-.5).toFixed(3));el.style.setProperty('--my',((e.clientY-r.top)/r.height-.5).toFixed(3))}
</script>
<template><main class="unified-page" @mousemove="track" @click="open=false" @keydown.esc="open=false"><div class="bg-orbs" aria-hidden="true"><span></span><span></span></div><section class="unified-shell"><aside class="unified-brand"><strong><b>协</b> 企业协同平台</strong><div class="unified-title"><h1>工作台登录</h1><p>使用企业账号进入你的工作台</p></div><div class="scene" aria-hidden="true"><div class="dots"></div><div class="ring r1"></div><div class="ring r2"></div><div class="win"><div class="wbar"><i></i><i></i><i></i></div><div class="wbody"><div class="wside"><i class="on"></i><i></i><i></i><i></i><i></i></div><div class="wmain"><div class="wstats"><div><u></u><em></em></div><div><u></u><em></em></div><div><u></u><em></em></div></div><div class="wcharts"><div class="bars"><s style="--h:46%"></s><s style="--h:72%"></s><s style="--h:58%"></s><s style="--h:88%"></s><s style="--h:64%"></s><s style="--h:96%"></s><s style="--h:70%"></s></div><svg class="line" viewBox="0 0 200 90" preserveAspectRatio="none"><path class="area" d="M0 70 C25 60 40 30 70 42 S120 74 150 40 S185 18 200 12 L200 90 L0 90Z"/><path class="stroke" d="M0 70 C25 60 40 30 70 42 S120 74 150 40 S185 18 200 12"/></svg></div><div class="wrows"><p></p><p></p><p></p></div></div></div></div><div class="fc f1"><span class="ring-s"></span><div><i></i><i class="s"></i></div></div><div class="fc f2"><span class="tick">✓</span><div><i></i><i class="s"></i></div></div><div class="fc f3"><span class="av a1"></span><span class="av a2"></span><span class="av a3"></span><span class="av a4"></span></div><div class="fc f4"></div><div class="fc f5"><svg viewBox="0 0 42 42" width="46" height="46"><circle cx="21" cy="21" r="15" fill="none" stroke="#e4eefb" stroke-width="7"/><circle cx="21" cy="21" r="15" fill="none" stroke="#2f6fcf" stroke-width="7" stroke-dasharray="62 94" transform="rotate(-90 21 21)" stroke-linecap="round"/><circle cx="21" cy="21" r="15" fill="none" stroke="#ffc989" stroke-width="7" stroke-dasharray="20 94" stroke-dashoffset="-66" transform="rotate(-90 21 21)" stroke-linecap="round"/></svg><div><i></i><i class="s"></i></div></div><div class="fc f6"><div class="cal"><s></s><s></s><s class="on"></s><s></s><s></s><s></s><s class="on"></s><s></s><s></s><s class="on"></s><s></s><s></s></div></div></div></aside><form class="unified-form" autocomplete="off" @submit.prevent="submit"><h2>欢迎回来</h2><label for="unified-account">账号</label><div class="unified-pick" @click.stop><div class="unified-field"><input id="unified-account" v-model="account" name="account" autocomplete="username" required :readonly="!!selected" @click="selected&&(open=!open)" placeholder="请输入账号"><button v-if="accounts.length" type="button" aria-label="选择本机账号" :aria-expanded="open" :disabled="busy" @click="open=!open"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3.5 6l4.5 4.5L12.5 6"/></svg></button></div><div v-if="open" class="unified-menu"><div class="unified-list"><div v-for="item in accounts" :key="item.account"><button type="button" @click="choose(item)">{{item.name}} · {{item.account}}</button><button type="button" :disabled="busy" @click="forget(item)">移除</button></div></div><button type="button" class="unified-other" @click="choose(null)">使用其他账号</button></div></div><template v-if="!selected"><label for="unified-password">密码</label><div class="unified-field"><input id="unified-password" name="password" v-model="password" type="password" autocomplete="off" required placeholder="请输入密码"></div><label v-if="!selected" class="unified-check"><input type="checkbox" v-model="remember"> 在本机记住此账号</label></template><p v-else class="saved-note">已记住此账号，点击登录即可进入工作台。</p><button class="unified-submit" :disabled="busy">{{busy?'处理中…':'登录'}}</button><small role="status">{{message}}</small></form></section></main></template>
<style scoped>
.unified-page{--pri:#2f6fcf;--pri-hover:#2559ae;--pri-soft:#e4eefb;--line:#e0e8f2;--line-strong:#c8d6e6;--text:#172233;--text2:#46566c;--mute:#76869c;--acc:#ffc989;--bg:#f2f6fb;--mute-bg:#e8eef6;--surface-2:#f8fafd;--shadow:0 2px 10px rgba(30,70,140,.08);--shadow-lg:0 20px 50px rgba(30,70,140,.2);
 position:relative;overflow:hidden;min-height:100vh;min-height:100dvh;color:var(--text);font:15px/1.55 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;-webkit-font-smoothing:antialiased;
 background:radial-gradient(900px 500px at 10% 0,#ffe6cc 0,transparent 55%),radial-gradient(900px 600px at 100% 100%,#d3e3f7 0,transparent 60%),var(--bg)}
.bg-orbs span{position:absolute;border-radius:50%;filter:blur(60px);opacity:.5;pointer-events:none}
.bg-orbs span:first-child{width:420px;height:420px;left:-80px;top:-60px;background:var(--pri-soft)}.bg-orbs span:last-child{width:360px;height:360px;right:-60px;bottom:-40px;background:#cfe0f7}
.unified-shell{position:relative;z-index:1;display:grid;grid-template-columns:minmax(0,1.15fr) minmax(340px,500px);gap:5vw;align-items:center;min-height:100vh;min-height:100dvh;box-sizing:border-box;padding:72px 7vw 40px}
.unified-brand{display:flex;flex-direction:column;justify-content:center;align-items:flex-start;min-width:0}
.unified-brand strong{position:absolute;left:7vw;top:28px;display:flex;align-items:center;gap:12px;font-size:17px;animation:rise .4s both}
.unified-brand b{display:grid;place-items:center;width:38px;height:38px;color:#fff;font-size:16px;background:var(--pri);border-radius:12px}
.unified-title{animation:rise .4s .06s both}
.unified-brand h1{margin:0 0 10px;font-size:clamp(34px,3.4vw,48px);line-height:1.25;letter-spacing:.01em;color:var(--text)}
.unified-brand p{margin:0 0 24px;font-size:16px;color:var(--text2)}
/* 工作台示意图（纯装饰） */
.scene{--s:min(440px,46vh);position:relative;width:100%;max-width:820px;height:var(--s)}
.scene .win,.scene .fc{transform:translate(calc(var(--mx,0)*var(--d,14px)),calc(var(--my,0)*var(--d,14px)));transition:transform .4s cubic-bezier(.2,.7,.2,1),box-shadow .35s;z-index:1;opacity:.78}
.dots{position:absolute;inset:-40px -30px -30px -40px;background-image:radial-gradient(var(--line-strong) 1.4px,transparent 1.6px);background-size:22px 22px;-webkit-mask-image:radial-gradient(ellipse at 45% 50%,#000 25%,transparent 72%);mask-image:radial-gradient(ellipse at 45% 50%,#000 25%,transparent 72%);opacity:.55;pointer-events:none}
.ring{position:absolute;border-radius:50%;border:2px solid var(--pri-soft);pointer-events:none}.ring.r1{width:360px;height:360px;right:-60px;top:-70px;border-width:36px;opacity:.7}.ring.r2{width:150px;height:150px;left:40%;bottom:-50px;border-color:var(--acc);opacity:.5}
.win{--d:-14px;position:absolute;left:0;top:24px;width:70%;background:rgba(255,255,255,.9);backdrop-filter:blur(10px);border:1px solid var(--line);border-radius:22px;box-shadow:var(--shadow-lg);overflow:hidden}
.win:hover{box-shadow:0 34px 80px rgba(30,70,140,.3)}
.wbar{display:flex;gap:7px;padding:12px 16px;background:var(--surface-2);border-bottom:1px solid var(--line)}.wbar i{width:10px;height:10px;border-radius:50%;background:#ff8a7a}.wbar i:nth-child(2){background:#ffcf6b}.wbar i:nth-child(3){background:#6fd09a}
.wbody{display:grid;grid-template-columns:62px 1fr;height:calc(var(--s) - 90px)}
.wside{display:flex;flex-direction:column;gap:12px;padding:16px 14px;border-right:1px solid var(--line);background:var(--surface-2)}.wside i{display:block;height:10px;border-radius:5px;background:var(--mute-bg)}.wside i.on{background:var(--pri)}
.wmain{padding:16px;display:flex;flex-direction:column;gap:14px;min-width:0;overflow:hidden}
.wstats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.wstats>div{padding:10px 12px;border-radius:14px;background:var(--surface-2);border:1px solid var(--line);animation:pop .6s both;transition:transform .25s,border-color .25s}
.wstats>div:nth-child(2){animation-delay:.12s}.wstats>div:nth-child(3){animation-delay:.24s}.wstats>div:hover{transform:translateY(-4px);border-color:var(--pri)}
.wstats u{display:block;width:44%;height:18px;border-radius:6px;background:var(--text);opacity:.82;margin-bottom:8px}.wstats>div:first-child u{background:var(--pri)}.wstats em{display:block;width:70%;height:8px;border-radius:4px;background:var(--mute-bg)}
.wcharts{display:grid;grid-template-columns:1fr 1.2fr;gap:12px;height:clamp(80px,13vh,112px)}
.bars{display:flex;align-items:flex-end;gap:8px;padding:10px 12px;border-radius:14px;background:var(--surface-2);border:1px solid var(--line)}
.bars s{flex:1;height:var(--h);border-radius:5px 5px 2px 2px;background:var(--pri-soft);transform-origin:bottom;animation:grow 1s cubic-bezier(.2,.7,.2,1) both}.bars s:nth-child(2n){animation-delay:.1s}.bars s:nth-child(3n){animation-delay:.2s}.bars s:nth-child(6){background:var(--pri)}.bars s:hover{background:var(--pri)}
.line{width:100%;height:100%;border-radius:14px;background:var(--surface-2);border:1px solid var(--line);padding:6px;box-sizing:border-box}.line .area{fill:var(--pri-soft);opacity:.8}.line .stroke{fill:none;stroke:var(--pri);stroke-width:3;stroke-linecap:round;stroke-dasharray:420;stroke-dashoffset:420;animation:draw 1.6s .2s ease forwards}
.wrows{display:flex;flex-direction:column;gap:9px}.wrows p{margin:0;height:12px;border-radius:6px;background:var(--mute-bg)}.wrows p:nth-child(2){width:84%}.wrows p:nth-child(3){width:62%}
.fc{position:absolute;display:flex;align-items:center;gap:12px;padding:14px 16px;background:rgba(255,255,255,.92);backdrop-filter:blur(8px);border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow-lg)}
.fc:hover{box-shadow:0 26px 60px rgba(30,70,140,.3);transform:translate(calc(var(--mx,0)*var(--d,14px)),calc(var(--my,0)*var(--d,14px) - 8px)) scale(1.06)}
.fc i{display:block;height:9px;width:90px;border-radius:5px;background:var(--mute-bg);margin:3px 0}.fc i.s{width:56px;background:var(--pri-soft)}
.fc.f1{left:58%;top:2px;--d:38px}.ring-s{width:34px;height:34px;border-radius:50%;border:6px solid var(--pri-soft);border-top-color:var(--pri)}
.fc.f2{left:48%;top:55%;--d:-34px}.tick{width:34px;height:34px;border-radius:50%;display:grid;place-items:center;background:#e0f3ea;color:#14805c;font-weight:700}
.fc.f3{left:4%;bottom:-6px;--d:28px;padding:10px 14px}.av{width:32px;height:32px;border-radius:50%;border:3px solid #fff;margin-left:-12px;background:var(--pri)}.av:first-child{margin-left:0}.av.a2{background:var(--acc)}.av.a3{background:#6fd09a}.av.a4{background:#ff9a86}
.fc.f4{left:46%;top:-10px;--d:46px;width:46px;height:46px;padding:0;border-radius:50%;background:var(--acc);border:0}
.fc.f5{right:3%;top:35%;--d:-30px}.fc.f6{right:12%;bottom:-6px;--d:24px;padding:12px}
.cal{display:grid;grid-template-columns:repeat(4,16px);gap:6px}.cal s{height:16px;border-radius:5px;background:var(--mute-bg)}.cal s.on{background:var(--pri)}.cal s:nth-child(5){background:var(--acc)}
/* 登录卡（视觉焦点） */
.unified-form{position:relative;box-sizing:border-box;width:100%;justify-self:center;margin:0;padding:44px 44px 40px;background:#fff;border:1px solid var(--line);border-radius:28px;
 box-shadow:0 0 0 8px rgba(255,255,255,.55),0 30px 80px rgba(47,111,207,.28),0 8px 24px rgba(30,60,120,.12);animation:rise .4s .12s both}
.unified-form h2{margin:0 0 8px;font-size:26px}.unified-form label{display:block;margin:18px 0 7px;font-size:14px;color:var(--text2)}.unified-form label:focus-within{color:var(--pri)}
.unified-pick{position:relative}
.unified-field{display:flex;position:relative;overflow:hidden;border:1px solid var(--line-strong);border-radius:14px;background:#fff;transition:border-color .2s,box-shadow .25s}
.unified-field:hover{border-color:var(--pri)}.unified-field:focus-within{outline:0;border-color:var(--pri);box-shadow:0 0 0 4px var(--pri-soft)}
.unified-field input{box-sizing:border-box;border:0;background:transparent;outline:none;padding:0 16px;height:50px;flex:1;min-width:0;font:inherit;font-size:16px;color:var(--text)}
.unified-field input:is(:autofill, :-webkit-autofill){
  box-shadow:inset 0 0 0 1000px #fff;
  -webkit-text-fill-color:var(--text);
  caret-color:var(--text);
}
.unified-field input::placeholder{color:#8a97aa}
.unified-form button{font:inherit;cursor:pointer}
.unified-field button{display:flex;align-items:center;justify-content:center;width:44px;margin:0 6px 0 0;border:0;background:none;color:var(--mute);padding:0;border-radius:10px}.unified-field button:hover{color:var(--pri)}
.unified-menu{position:absolute;z-index:5;left:0;right:0;top:calc(100% + 6px);padding:4px 0;background:#fff;border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow-lg)}
.unified-list{max-height:216px;overflow-y:auto;padding:0 4px;scrollbar-width:thin;scrollbar-color:var(--line-strong) transparent}.unified-list::-webkit-scrollbar{width:6px}.unified-list::-webkit-scrollbar-thumb{background:var(--line-strong);border-radius:3px}
.unified-list>div{display:flex;align-items:center;justify-content:space-between;gap:8px}
.unified-list button{border:0;background:none;color:var(--text);padding:10px;border-radius:8px;font-size:14px}.unified-list>div button:first-child{flex:1;text-align:left}.unified-list>div button:first-child:hover{background:var(--pri-soft)}
.unified-list>div button:last-child{color:var(--pri);font-size:13px}
.unified-other{display:block;width:calc(100% - 8px);margin:4px 4px 0;border:0;border-top:1px solid var(--line);background:none;color:var(--pri);text-align:left;padding:10px;border-radius:0 0 10px 10px;font-size:14px}
.saved-note,.unified-check{font-size:14px;color:var(--text2)}.unified-check{display:flex!important;align-items:center;gap:8px}.saved-note{margin:16px 0 0}
.unified-submit{width:100%;min-height:52px;border:0;border-radius:14px;background:linear-gradient(100deg,#2f6fcf,#4a8fe0);color:#fff;margin-top:22px;font-size:17px;letter-spacing:.2em;font-weight:600!important;box-shadow:0 10px 24px rgba(47,111,207,.35);transition:box-shadow .25s}
.unified-submit:hover:not(:disabled){box-shadow:0 6px 16px rgba(47,111,207,.3)}.unified-submit:disabled{opacity:.7;cursor:wait}
.unified-form small{display:block;color:#c8402f;margin-top:10px;min-height:1em}
@keyframes rise{from{opacity:0;transform:translateY(20px)}to{opacity:1;transform:none}}@keyframes pop{from{opacity:0;transform:translateY(12px) scale(.96)}to{opacity:1;transform:none}}
@keyframes grow{from{transform:scaleY(0)}}@keyframes draw{to{stroke-dashoffset:0}}
@media(min-width:1750px){.unified-shell{zoom:1.08}}@media(min-width:2100px){.unified-shell{zoom:1.2}}@media(min-width:2500px){.unified-shell{zoom:1.4}}
@media(max-width:1400px){.fc.f5,.fc.f6,.ring.r2{display:none}.win{width:76%}.fc.f1{left:60%}.fc.f2{left:52%;top:50%}}
@media(max-width:1180px){.scene{max-width:640px}}
@media(max-width:980px){.unified-shell{grid-template-columns:1fr;gap:24px;padding:70px 20px 28px;align-items:start}.scene{display:none}.unified-brand p{margin-bottom:6px}.unified-form{padding:32px 24px;width:min(520px,100%)}}
@media(max-width:620px){.unified-form{padding:28px 20px;border-radius:22px}.unified-brand strong{left:20px}}
@media(prefers-reduced-motion:reduce){.unified-page *{animation:none!important;transition:none!important}.line .stroke{stroke-dashoffset:0}}
</style>
