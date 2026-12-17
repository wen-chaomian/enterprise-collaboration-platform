let writes = 0;
  function headers(path, options, lookup) {
    const match = path.match(/^\/api\/orders\/([^/]+)(?:\/([^/]+))?$/);
    if (!match || !['POST','PUT'].includes(options.method) || match[2] === 'repair-seen') return {};
    const order = lookup(decodeURIComponent(match[1]));
    return order?.version ? {'If-Match': order.version} : {};
  }
  async function writing(options, task) {
    const write = ['POST','PUT'].includes(options.method)&&options.feedback!==false;
    if (write) writes++;
    try {return await task();} finally {if (write) writes--;}
  }
  function notice(host) {
    if (host.querySelector('.sync-notice')) return;
    const note = document.createElement('p'); note.className = 'sync-notice'; note.setAttribute('role','status');
    note.textContent = '订单有更新，当前输入已保留。请先保留填写内容，重新打开订单核对最新信息后再提交。';
    host.prepend(note);
  }
  function create({base='', token, check, refresh, status,scope='',realtime=true,interval=30000}) {
    let running=false, connected=false, controller=null, retry=null, polling=null, revision=null;
    let queued=null, draining=null, checking=null, generation=0, acknowledgements=0,lastCheck=0,lastApplied=0;
    const label = text => {if (typeof status === "function") status(text); else if (status) status.textContent=text;};
    async function apply(next, force=false) {
      if (!running || (!force && next===revision)) return;
      queued=next;
      const scope=generation;
      if (draining===scope) return;
      draining=scope;
      try {
        while (queued!==null && running && scope===generation) {
          let expected=queued; queued=null;
          if(expected===revision)continue;
          const acknowledged=acknowledgements;
          label('正在同步…');
          const appliedGeneration=generation;
          // Collapse short bursts; changes arriving during the read remain queued.
          await new Promise(resolve=>setTimeout(resolve,120));
          if(!running||appliedGeneration!==generation)break;
          if(queued!==null){expected=queued;queued=null}
          const applied=await refresh(expected);
          if(!running || appliedGeneration!==generation)break;
          if(applied===false){queued=queued??expected;break}
          lastApplied=Date.now();
          if(acknowledged===acknowledgements)revision=expected;
        }
        if(running && scope===generation) label(queued!==null?'有更新 · 保留当前输入':realtime?(connected?'已实时同步':'已同步 · 正在重连'):'已同步');
      } catch (_) {
        if(scope!==generation || !running)return;
        revision=null; connected=false; controller?.abort();
        label('同步暂不可用 · 正在重试');
      } finally {if(draining===scope)draining=null;}
    }
    async function poll() {
      if (!running || checking===generation || document.hidden || !token()) return;
      const scope=generation;checking=scope;lastCheck=Date.now();
      try {const result=await check(); if(scope===generation && running) await apply(result.revision);}
      catch (_) {if(scope===generation && running)label('连接中断 · 正在重试');}
      finally {if(checking===scope)checking=null;}
    }
    async function connect() {
      if (!running || !realtime || document.hidden || !token()) return;
      const ownGeneration=generation;
      const abort=new AbortController(); controller=abort;
      let watchdog;
      const touch=()=>{clearTimeout(watchdog);watchdog=setTimeout(()=>abort.abort(),18000);};
      try {
        touch();
        const response=await fetch(base+'/api/order-events'+(scope?'?scope='+encodeURIComponent(scope):''),{headers:{Authorization:'Bearer '+token(),...(window.platformCacheView?{'X-Platform-View':window.platformCacheView()}:{})},signal:abort.signal,cache:'no-store'});
        if(!response.ok || !response.body?.getReader || !response.headers.get('Content-Type')?.includes('text/event-stream')) throw Error('连接失败');
        const reader=response.body.getReader(),decoder=new TextDecoder(); let buffer='';
        while(running && generation===ownGeneration) {
          const {value,done}=await reader.read(); if(done || !running || generation!==ownGeneration)break;
          connected=true;touch(); buffer+=decoder.decode(value,{stream:true});
          let boundary;
          while((boundary=buffer.indexOf('\n\n'))>=0) {
            const frame=buffer.slice(0,boundary); buffer=buffer.slice(boundary+2);
            for(const line of frame.split('\n')) if(line.startsWith('data:')) {
              const event=JSON.parse(line.slice(5));
              void apply(event.revision);
              if(draining!==generation && revision===event.revision) label('已实时同步');
            }
          }
        }
      } catch (_) { /* Retry and polling also cover proxies that buffer SSE. */ }
      finally {
        clearTimeout(watchdog); abort.abort();
        if(generation!==ownGeneration) return;
        connected=false;
        if(running && !document.hidden){label('连接中 · 自动同步恢复中');retry=setTimeout(connect,5000);}
      }
    }
    function start() {
      if(running || !token()) return;
      running=true; generation++; label('正在连接实时同步…');
      polling=setInterval(()=>{
        if(document.hidden)return;
        if(queued!==null&&draining===null&&Date.now()-lastApplied>=1000)void apply(queued);
        if((!realtime || !connected) && Date.now()-lastCheck>=(realtime?5000:interval))poll();
      },1000);
      if(realtime)connect();else poll();
    }
    function stop() {
      running=false; generation++; connected=false; queued=null; revision=null;
      clearTimeout(retry); clearInterval(polling); controller?.abort();
    }
    const events = new AbortController();
    const listen = (target, name, fn) => target.addEventListener(name, fn, {signal: events.signal});
    listen(document,'visibilitychange',()=>{
      if(!running)return;
      if(document.hidden){generation++;queued=null;connected=false;clearTimeout(retry);controller?.abort();}
      else {poll();if(realtime)connect();}
    });
    listen(window,'platform-data-written',()=>{if(running)poll();});
    listen(window,'focus',()=>{if(running)poll();});
    listen(window,'online',()=>{if(running)poll();});
    listen(window,'pagehide',stop);
    listen(window,'pageshow',event=>{if(event.persisted&&token())start();});
    return {start,stop,poll,dispose(){stop();events.abort();},acknowledge(value){if(!scope){revision=value;acknowledgements++;}}};
  }

function scoped({request,scope,...options}){
 return create({...options,scope,check:()=>request('/api/module-sync?scope='+encodeURIComponent(scope))})
}
export const orderSync = { create,scoped, headers, writing, notice, get busy(){return writes > 0;} };
