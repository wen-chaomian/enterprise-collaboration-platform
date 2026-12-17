// Authenticated SSE notifications with a lightweight polling fallback.
window.OrderSync = (() => {
  let writes = 0;
  const style = document.createElement('style');
  style.textContent = '.sync-status{display:block;color:#7b8799;font-size:12px;margin:8px 0}.sync-notice{padding:10px 12px;border:1px solid #f4d49a;border-radius:9px;background:#fff8e9;color:#925a00;font-size:13px;margin:10px 0}';
  document.head.appendChild(style);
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
  function create({base='', token, check, refresh, status}) {
    let running=false, connected=false, controller=null, retry=null, polling=null, revision=null;
    let queued=null, draining=false, checking=false, generation=0, acknowledgements=0;
    const label = text => {if (status) status.textContent=text;};
    async function apply(next, force=false) {
      if (!running || (!force && next===revision)) return;
      queued=next;
      if (draining) return;
      draining=true;
      try {
        while (queued!==null && running) {
          const expected=queued; queued=null;
          if(expected===revision)continue;
          const acknowledged=acknowledgements;
          label('正在同步…');
          const appliedGeneration=generation;
          await refresh(expected);
          if(appliedGeneration!==generation)continue;
          if(acknowledged===acknowledgements)revision=expected;
        }
        if(running) label(connected?'已实时同步':'已同步 · 正在重连');
      } catch (_) {
        revision=null; connected=false; controller?.abort();
        label('同步暂不可用 · 正在重试');
      } finally {draining=false;}
    }
    async function poll(force=false) {
      if (!running || checking || document.hidden || !token()) return;
      checking=true;
      try {const result=await check(); await apply(result.revision);}
      catch (_) {label('连接中断 · 正在重试');}
      finally {checking=false;}
    }
    async function connect() {
      if (!running || document.hidden || !token()) return;
      const ownGeneration=generation;
      const abort=new AbortController(); controller=abort;
      let watchdog;
      const touch=()=>{clearTimeout(watchdog);watchdog=setTimeout(()=>abort.abort(),18000);};
      try {
        touch();
        const response=await fetch(base+'/api/order-events',{headers:{Authorization:'Bearer '+token()},signal:abort.signal,cache:'no-store'});
        if(!response.ok || !response.body?.getReader || !response.headers.get('Content-Type')?.includes('text/event-stream')) throw Error('连接失败');
        const reader=response.body.getReader(),decoder=new TextDecoder(); let buffer='';
        while(running && generation===ownGeneration) {
          const {value,done}=await reader.read(); if(done) break;
          connected=true;touch(); buffer+=decoder.decode(value,{stream:true});
          let boundary;
          while((boundary=buffer.indexOf('\n\n'))>=0) {
            const frame=buffer.slice(0,boundary); buffer=buffer.slice(boundary+2);
            for(const line of frame.split('\n')) if(line.startsWith('data:')) {
              const event=JSON.parse(line.slice(5));
              void apply(event.revision);
              if(!draining && revision===event.revision) label('已实时同步');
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
      polling=setInterval(()=>{if(!connected)poll();},5000);
      connect();
    }
    function stop() {
      running=false; generation++; connected=false; queued=null; revision=null;
      clearTimeout(retry); clearInterval(polling); controller?.abort();
    }
    document.addEventListener('visibilitychange',()=>{
      if(!running)return;
      if(document.hidden){generation++;connected=false;clearTimeout(retry);controller?.abort();}
      else {poll(true);connect();}
    });
    window.addEventListener('focus',()=>{if(running)poll(true);});
    window.addEventListener('online',()=>{if(running)poll(true);});
    window.addEventListener('pagehide',stop);
    window.addEventListener('pageshow',event=>{if(event.persisted&&token())start();});
    return {start,stop,poll,acknowledge(value){revision=value;acknowledgements++;}};
  }
  return {create,headers,writing,notice,get busy(){return writes>0;}};
})();
