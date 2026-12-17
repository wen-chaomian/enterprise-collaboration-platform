/* Shared service/supplier return workspace with compact intake and fee negotiation. */
window.ReturnOrdersUI = (() => {
  const names = {waiting:'待供应商收货',negotiating:'协商沟通',completed:'已完结'};
  const statNames = {waiting:'待收件',negotiating:'协商中',completed:'已完结'};
  const esc = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const money = v => v == null ? '待确认' : '¥'+v;
  const date = v => String(v || '').slice(0,16);
  const uid = () => [...crypto.getRandomValues(new Uint8Array(16))].map(v=>v.toString(16).padStart(2,'0')).join('');
  function openArchive(item){
    const dialog=document.createElement('dialog');
    dialog.className='return-dialog';
    dialog.setAttribute('aria-label','退货订单完整档案');
    dialog.innerHTML='<div class="return-dialog-heading"><h2>退货订单完整档案</h2><button type="button" data-close aria-label="关闭退货订单">×</button></div><div class="return-dialog-body"></div>';
    let dispose;
    const close=()=>{OrderVideos.release(dialog);dispose?.();dispose=null;dialog.close();dialog.remove()};
    dialog.querySelector('[data-close]').onclick=close;
    dialog.addEventListener('cancel',e=>{e.preventDefault();close()});
    document.body.append(dialog);dialog.showModal();
    const body=dialog.querySelector('.return-dialog-body');
    import('/workspace-vue.js').then(({mountReturnArchive})=>{
      if(dialog.open)dispose=mountReturnArchive(body,{item,service:true,videoKind:'finance-returns'});
    }).catch(error=>{if(dialog.open)body.textContent=error.message});
    return close;
  }
  function mount({host,service,base='',user,readOnly=()=>false}) {
    let columns={originalOrderInfo:false,reason:false},columnsToken='',columnsSequence=0;
    const showColumn=key=>service||columns[key];
    const columnCount=()=>service?9:6+Number(columns.originalOrderInfo)+Number(columns.reason);
    let dateDirection='',sortSince='',snapshot='',historyView=false;
    let visible=false,page=1,rows=[],total=0,activeTotal=0,statusFilter='',counts=null,loading=0,detailSequence=0,busy=false,timer=null,searchTimer=null,selected=null,draftKey=uid(),saveFingerprint='',config={units:[]},draft=null;
    const request=(path,options={})=>PlatformUI.request(base+path,{...options,headers:{'Content-Type':'application/json',Authorization:'Bearer '+(user()?.token||''),...(options.headers||{})}});
    host.classList.add('return-workspace');if(!service)host.classList.add('return-supplier');
    host.innerHTML=`<div class="return-heading"><h2>退货订单管理</h2>${service?'<button type="button" class="primary" data-new>＋ 新建订单</button>':'<button type="button" data-export-returns title="导出当前筛选的全部退货订单，不限当前页，不含图片视频">导出退货单</button>'}</div>
      <div class="return-stats" role="group" aria-label="退货订单统计">${Object.entries(statNames).map(([key,label])=>`<button type="button" class="return-stat" data-stat="${key}" aria-pressed="false"><span>${label}</span><b data-stat-count="${key}">—</b></button>`).join('')}</div>
      <div class="return-panel"><div class="return-tools"><input data-search aria-label="搜索退货订单" placeholder="${service?'搜索退货单号、产品、供应商':'搜索退货单号、产品、申请人'}"><span data-count role="status"></span></div>
      <div class="return-table" data-return-table></div></div>`;
    const $=selector=>host.querySelector(selector);
    const returnSort=ListSort.create({created_at:{label:'日期',column:'日期 ↑↓',time:true},tracking_no:{label:'退货单号'},original_order_info:{label:'原订单信息'},supplier_name:{label:'供应商'},products:{label:'型号规格 / 数量'},creator_name:{label:'退货申请人'},reason:{label:service?'退货原因 / 内部备注':'退货原因'},status:{label:'订单状态'}},()=>{page=1;load()});
    let listView,listTicket=0;
    let columnChoices=null;
    function applyColumns(){
      if(service)return;
      columnChoices.querySelectorAll('input').forEach(input=>input.checked=columns[input.dataset.returnColumn]);
      for(const [field,key] of [['originalOrderInfo','original_order_info'],['reason','reason']])if(!columns[field])returnSort.remove(key);
      render();
    }
    async function loadColumns(){
      if(service||!user()?.token||columnsToken===user().token)return;
      const token=user().token,sequence=++columnsSequence;
      columns={originalOrderInfo:false,reason:false};applyColumns();
      columnChoices.querySelectorAll('input').forEach(input=>input.disabled=true);
      try{const result=await request('/api/me/return-columns');if(sequence!==columnsSequence||user()?.token!==token)return;columns=result;columnsToken=token;applyColumns()}
      catch(e){if(sequence===columnsSequence&&user()?.token===token)error(e)}
      finally{if(sequence===columnsSequence)columnChoices.querySelectorAll('input').forEach(input=>input.disabled=false)}
    }
    if(!service){
      columnChoices=document.createElement('details');columnChoices.className='return-column-choices';
      columnChoices.innerHTML='<summary>显示字段</summary><div><label><input type="checkbox" data-return-column="originalOrderInfo">原订单信息</label><label><input type="checkbox" data-return-column="reason">退货原因</label></div>';
      $('.return-tools').append(columnChoices);
      columnChoices.addEventListener('change',async event=>{
        const key=event.target.dataset.returnColumn;if(!key)return;
        const token=user()?.token,sequence=++columnsSequence,previous={...columns};
        columns={...columns,[key]:event.target.checked};const oldSort=returnSort.json();applyColumns();if(oldSort!==returnSort.json()){page=1;load()}
        columnChoices.querySelectorAll('input').forEach(input=>input.disabled=true);
        try{await request('/api/me/return-columns',{method:'POST',body:JSON.stringify(columns)})}
        catch(e){if(sequence===columnsSequence&&user()?.token===token){columns=previous;applyColumns();error(e)}}
        finally{if(sequence===columnsSequence)columnChoices.querySelectorAll('input').forEach(input=>input.disabled=false)}
      });
    }
    let returnDates=null,supplierFilter=null,returnPresets=null;
    function lowerFiltersChanged(){page=1;returnPresets?.paint();load()}
    function resetReturnFilters(){if(!service){returnDates?.set();return;}$('[data-search]').value='';supplierFilter.value='';returnDates.set({mode:'all'})}
    if(service){
      const tools=$('.return-tools');supplierFilter=document.createElement('select');supplierFilter.setAttribute('aria-label','退货供应商筛选');supplierFilter.innerHTML='<option value="">全部供应商</option>';tools.insertBefore(supplierFilter,$('[data-count]'));supplierFilter.onchange=lowerFiltersChanged;
      returnDates=ServiceDateFilter.dates(tools,lowerFiltersChanged);
      returnPresets=ServiceSavedFilters.mount({host:tools,module:'returns',account:()=>user()?.account||'',get:()=>({q:$('[data-search]').value,supplier:supplierFilter.value,date:returnDates.get()}),apply:value=>{clearTimeout(searchTimer);$('[data-search]').value=value.q||'';supplierFilter.value=value.supplier||'';returnDates.set(value.date);statusFilter='';page=1;renderStats();load()},clear:()=>{clearTimeout(searchTimer);resetReturnFilters();statusFilter='';page=1;renderStats();load()}});
    }
    if(!service){
      const box=document.createElement('div');box.className='return-date-filter';box.innerHTML='<span>建单时间</span>';
      box.innerHTML+='<select aria-label="退货建单时间"><option value="all" selected>全部时间</option><option value="7">最近7天</option><option value="30">最近一个月</option><option value="90">最近3个月</option><option value="month">指定月份</option></select><input type="month" aria-label="退货建单月份" hidden>';
      $('.return-tools').insertBefore(box,$('[data-count]'));
      const select=box.querySelector('select'),month=box.querySelector('input');month.value=BeijingTime.date().slice(0,7);
      returnDates={set(){select.value='all';month.value=BeijingTime.date().slice(0,7);month.hidden=true},range(){
        if(select.value==='all')return {start:'',end:''};
        if(select.value==='month'){const [year,m]=month.value.split('-').map(Number);if(!year||!m)return {start:'9999-01-01',end:'9999-01-01'};return {start:month.value+'-01',end:month.value+'-'+new Date(Date.UTC(year,m,0)).getUTCDate()}}
        const today=BeijingTime.parse(BeijingTime.date());return {start:BeijingTime.date(today-(Number(select.value)-1)*86400000),end:BeijingTime.date(today)};
      }};
      select.onchange=()=>{month.hidden=select.value!=='month';lowerFiltersChanged()};month.onchange=lowerFiltersChanged;
    }
    async function loadFilterUnits(){if(!service)return;try{const value=supplierFilter.value,result=await request('/api/return-config');supplierFilter.innerHTML='<option value="">全部供应商</option>'+result.units.map(x=>`<option value="${esc(x.id)}">${esc(x.name)}</option>`).join('');supplierFilter.value=value}catch(e){error(e)}}
    if(!service)$('[data-export-returns]').onclick=()=>RepairWorkspaceExport($('[data-export-returns]'),request,'returns',{filters:{q:$('[data-search]').value.trim(),status:statusFilter,sortRules:returnSort.json(),dateDirection,sortSince,...returnDates.range()}});
    const dialog=document.createElement('dialog');dialog.className='return-dialog';dialog.setAttribute('aria-label','退货订单');dialog.addEventListener('cancel',e=>e.preventDefault());document.body.append(dialog);
    const d=selector=>dialog.querySelector(selector);
    let feedbackTimer,feedbackVersion=0;
    function feedback(message,tone='success'){
      const version=++feedbackVersion;clearTimeout(feedbackTimer);
      const target=d('[data-feedback]');
      if(target&&dialog.open){target.textContent=message;target.dataset.tone=tone;target.setAttribute('role',tone==='error'?'alert':'status');target.hidden=!message;
        if(message&&tone!=='info')feedbackTimer=setTimeout(()=>{if(version===feedbackVersion)target.hidden=true;},tone==='error'?6000:3000);
      }
      else if(message){if(tone==='error')PlatformUI.error(message);else if(tone==='success')PlatformUI.success(message);else PlatformUI.message(message);}
    }
    function error(e){feedback(e.message||String(e),'error');}
    dialog.addEventListener('invalid',()=>feedback('请检查带星号的必填项，并按提示填写。','error'),true);
    let dismissCompletion=null, disposeDialogView=null;
    function releaseDialog(){window.OrderVideos?.release(dialog);disposeDialogView?.();disposeDialogView=null}
    function close(){if(busy)return;dismissCompletion?.(false);detailSequence++;releaseDialog();dialog.close();dialog.replaceChildren();selected=null;draft=null;}
    function shell(title,body){releaseDialog();dialog.innerHTML=`<div class="return-dialog-heading"><h2>${title}</h2><button type="button" data-close aria-label="关闭退货订单">×</button><p class="return-dialog-feedback" data-feedback role="status" aria-live="polite" aria-atomic="true" hidden></p></div><div class="return-dialog-body">${body}</div>`;d('[data-close]').onclick=close;if(!dialog.open)dialog.showModal();}
    async function lock(task,message='正在处理，请稍候…'){
      if(busy)return;busy=true;dialog.setAttribute('aria-busy','true');feedback(message,'info');
      dialog.querySelectorAll('button,fieldset').forEach(x=>x.disabled=true);
      try{await task();}catch(e){error(e);}finally{
        busy=false;dialog.removeAttribute('aria-busy');dialog.querySelectorAll('button,fieldset').forEach(x=>x.disabled=false);
        if(d('[data-deduction-fields]'))updateDeductionChoice();
        const notice=d('[data-feedback]');if(notice?.dataset.tone==='info')notice.hidden=true;
      }
    }
    async function load(quiet=false){
      if(!visible||!user()?.token)return;const sequence=++loading;
      if(!quiet)$('[data-count]').textContent='正在读取…';
      try{const result=await request('/api/return-orders?'+new URLSearchParams({page,pageSize:100,q:$('[data-search]').value.trim(),status:statusFilter,sortRules:returnSort.json(),dateDirection,sortSince,...returnDates.range(),...(service?{supplier:supplierFilter.value}:{})}));if(sequence!==loading||!visible)return;snapshot=result.sortSnapshot||'';
        rows=result.items;total=result.total;activeTotal=result.activeTotal??total;counts=result.counts||null;renderStats();if(page>1&&!rows.length){page=Math.max(1,Math.ceil(total/100));return load();}render();
        if(selected&&dialog.open){const item=rows.find(x=>x.id===selected.id);if(item&&item.version!==selected.version){const target=d('[data-update]');if(target)target.hidden=false;}}
      }catch(e){if(sequence!==loading)return;$('[data-count]').textContent=e.message||'读取失败';if(!quiet)paintList('读取失败，请重新进入此栏目重试');}
    }
    async function paintList(failure=''){
      const ticket=++listTicket;
      const state={service,rows:failure?[]:rows,page,total,names,date,money,original:showColumn('originalOrderInfo'),
        reason:showColumn('reason'),readOnly:readOnly(),error:failure,rule:returnSort.rules[0]?{...returnSort.rules[0]}:null,
        sort:key=>returnSort.toggle(key),turn:delta=>{page+=delta;load()}};
      if(listView){listView.update(state);return}
      try{
        const {mountReturnList}=await import('/workspace-vue.js');
        if(ticket===listTicket)listView=mountReturnList($('[data-return-table]'),state);
      }catch(e){if(ticket===listTicket)$('[data-count]').textContent=e.message}
    }
    function render(){
      renderStats();$('[data-count]').textContent=`共 ${activeTotal} 个订单`;paintList();
    }
    function renderStats(){
      for(const key of Object.keys(statNames)){
        $('[data-stat="'+key+'"]').setAttribute('aria-pressed',String(statusFilter===key));
        $('[data-stat-count="'+key+'"]').textContent=counts?(counts[key]??0):'—';
      }
    }
    function selectStatus(key){statusFilter=statusFilter===key?'':key;page=1;renderStats();return load();}
    async function edit(order=null,sequence=++detailSequence){
      if(sequence!==detailSequence||!visible)return;
      try{const result=await request('/api/return-config');if(sequence!==detailSequence||!visible)return;config=result;}catch(e){if(sequence===detailSequence&&visible)error(e);return;}
      selected=order;draft=null;draftKey=uid();
      const units=[...config.units];
      if(order&&!units.some(x=>x.id===order.supplier_id))units.push({id:order.supplier_id,name:order.supplier_name});
      try {
        const {mountReturnEditor}=await import('/workspace-vue.js');
        if(sequence!==detailSequence||!visible)return;
        shell(order?'编辑退货订单':'新建退货订单','');
        disposeDialogView=mountReturnEditor(d('.return-dialog-body'),{order,units,error,busy:()=>busy,
          check:value=>request('/api/return-tracking-check?'+new URLSearchParams({tracking_no:value,exclude_id:order?.id||''}),{feedback:false}),
          save:values=>lock(async()=>{
            const body=JSON.stringify(values);
            if(body!==saveFingerprint){saveFingerprint=body;draftKey=uid();}
            const saved=await request('/api/return-orders'+(order?'/'+encodeURIComponent(order.id):''),{method:order?'PUT':'POST',headers:order?{'If-Match':order.version}:{'Idempotency-Key':draftKey},body});
            if(sequence!==detailSequence||!visible)return;
            await showDetail(saved.id,'archive',saved);feedback('退货订单已保存');await load(true);
          })
        });
      }catch(e){if(sequence===detailSequence&&visible)error(e)}
    }
    async function showDetail(id,mode='archive',saved=null){
      const sequence=++detailSequence;
      try{const item=saved||await request('/api/return-orders/'+encodeURIComponent(id));if(sequence!==detailSequence||!visible)return;selected=item;draft=null;
        const processing=!readOnly()&&!item.deleted_at&&mode!=='archive'&&item.status!=='completed';
        const {mountReturnArchive}=await import('/workspace-vue.js');
        if(sequence!==detailSequence||!visible)return;
        shell(processing?(service?'确认扣费方案':'退货处理'):'退货订单档案','');
        disposeDialogView=mountReturnArchive(d('.return-dialog-body'),{item,service,processing});
        if(processing&&!service){
          deductionPhotos=[...(item.deduction_images||[])];drawDeductionPhotos();OrderVideos.mount(dialog);
          d('[data-deduction-input]').onchange=async event=>{const files=[...event.target.files];event.target.value='';if(deductionPhotos.length+files.length>50)return error(Error('图片最多50张'));await lock(async()=>{deductionPhotos.push(...await Promise.all(files.map(file=>AttachmentFiles.prepare(file))));drawDeductionPhotos();feedback('图片已添加');});};
          updateDeductionChoice();
          d('[data-proposal]').addEventListener('submit',e=>{
            e.preventDefault();if(!e.target.reportValidity())return;
            const data=Object.fromEntries(new FormData(e.target));
            perform({action:'propose',deduction_amount:data.deduction_amount,deduction_reason:data.deduction_reason,deduction_images:[...deductionPhotos]},OrderVideos.capture(dialog));
          });
        }
        d('[data-complete]')?.addEventListener('click',()=>confirmCompletion('complete'));
        d('[data-show-reject]')?.addEventListener('click',()=>{d('[data-reject]').hidden=false;d('[name="rejection_reason"]').focus();});
        d('[data-reject]')?.addEventListener('submit',e=>{e.preventDefault();if(e.target.reportValidity())perform({action:'reject',rejection_reason:d('[name="rejection_reason"]').value});});
        if(processing)d('[data-actions]').focus();
      }catch(e){if(sequence===detailSequence&&visible)error(e);}
    }
    function updateDeductionChoice(){
      const form=d('[data-proposal]'),fields=d('[data-deduction-fields]');
      fields.disabled=form.hidden;
    }
    let deductionPhotos=[];
    function drawDeductionPhotos(){
      const host=d('[data-deduction-photos]');host.replaceChildren();
      deductionPhotos.forEach((photo,index)=>{const box=document.createElement('div');box.className='return-photo';box.style.display='inline-block';box.append(AttachmentFiles.thumbnail(photo,undefined,deductionPhotos));const remove=document.createElement('button');remove.type='button';remove.textContent='移除';remove.onclick=()=>{deductionPhotos.splice(index,1);drawDeductionPhotos()};box.append(remove);host.append(box)});
    }
    async function editTracking(id){
      const sequence=++detailSequence;
      try{const item=await request('/api/return-orders/'+encodeURIComponent(id));if(sequence!==detailSequence||!visible)return;selected=item;if(selected.status==='completed')throw Error('已完结订单不能修改单号');
        shell('修改退货快递单号',`<form data-tracking-form><label>退货快递单号 *<input name="tracking_no" maxlength="100" required value="${esc(selected.tracking_no)}"></label><button type="submit" class="primary">保存单号</button></form>`);
        d('[data-tracking-form]').onsubmit=event=>{event.preventDefault();if(event.target.reportValidity())perform({action:'tracking',tracking_no:d('[name="tracking_no"]').value.trim()})};
      }catch(e){if(sequence===detailSequence&&visible)error(e)}
    }
    let actionKey='',actionFingerprint='';
    async function confirmCompletion(action,returnToList=false){
      if(busy||dismissCompletion||!selected)return;
      const item=selected,sequence=detailSequence;
      const charge=service&&action==='complete'?d('[data-customer-charge]'):null;
      if(charge&&!charge.reportValidity())return;
      const amount=charge?charge.value.trim():'';
      const confirmed=await new Promise(resolve=>{
        const prompt=document.createElement('dialog');prompt.className='return-dialog';prompt.setAttribute('aria-label','确认完结退货订单');
        const label=action==='refund'?'确认收货并退款':'确认完结';
        prompt.innerHTML=`<div class="return-dialog-heading"><h2>${label}</h2><button type="button" data-dismiss-completion aria-label="关闭完结确认">×</button></div><div class="return-dialog-body"><p>退货单号：<b>${esc(item.tracking_no)}</b></p><p>${action==='refund'?'确认已收货并退款？确认后订单将直接完结。':`确认接受扣费方案并完结订单？扣费金额：${money(item.deduction_amount)}。`}</p><div class="return-footer"><button type="button" class="primary" data-confirm-completion>${label}</button></div></div>`;
        const finish=value=>{prompt.close();prompt.remove();dismissCompletion=null;resolve(value);};
        dismissCompletion=finish;prompt.addEventListener('cancel',event=>event.preventDefault());
        prompt.querySelector('[data-dismiss-completion]').onclick=()=>finish(false);
        prompt.querySelector('[data-confirm-completion]').onclick=()=>finish(true);
        document.body.append(prompt);prompt.showModal();
      });
      if(confirmed&&visible&&sequence===detailSequence&&selected===item)await perform({action,confirm:true,...(charge?{customer_charge_amount:amount}:{})},null,returnToList);
    }
    async function refundFromList(id){
      if(busy||dismissCompletion)return;
      const sequence=++detailSequence;
      try{const item=await request('/api/return-orders/'+encodeURIComponent(id));if(sequence!==detailSequence||!visible)return;
        if(item.status==='completed')throw Error('订单已完结，请刷新列表');
        selected=item;draft=null;await confirmCompletion('refund',true);
      }catch(e){if(sequence===detailSequence&&visible)error(e);}
    }
    function perform(payload,videoDraft=null,returnToList=false){return lock(async()=>{
      if(videoDraft)payload.deduction_videos=await OrderVideos.prepare(videoDraft,selected.id,'return-deduction');
      const fingerprint=JSON.stringify([selected.id,selected.version,payload]);if(fingerprint!==actionFingerprint){actionFingerprint=fingerprint;actionKey=uid();}
      const saved=await request('/api/return-orders/'+encodeURIComponent(selected.id)+'/actions',{method:'POST',headers:{'If-Match':selected.version,'Idempotency-Key':actionKey},body:JSON.stringify(payload)});
      if(returnToList){window.OrderVideos?.release(dialog);dialog.close();dialog.replaceChildren();selected=null;draft=null;detailSequence++;}
      else await showDetail(saved.id,'process',saved);
      const messages={tracking:'快递单号已更新。',propose:'已提交扣费方案，等待客服确认。',refund:'已确认收货并退款，订单已完结。',complete:'已确认扣费方案，订单已完结。',reject:'已拒绝扣费方案，退回供应商继续协商。'};
      feedback(messages[payload.action]||'已保存');await load(true);
    },payload.action==='propose'?'正在提交客服确认，请稍候…':'正在提交，请稍候…');}
    $('[data-new]')?.addEventListener('click',()=>edit());
    $('[data-search]').addEventListener('input',()=>{loading++;clearTimeout(searchTimer);searchTimer=setTimeout(()=>{page=1;load();},250);});
    for(const key of Object.keys(statNames))$('[data-stat="'+key+'"]').onclick=()=>selectStatus(key);

    const urgentPending=new Set();
    async function toggleUrgent(button){
      const item=rows.find(x=>x.id===button.dataset.urgent);if(!item||urgentPending.has(item.id))return;
      urgentPending.add(item.id);button.disabled=true;
      try{
        await request('/api/return-orders/'+encodeURIComponent(item.id)+'/actions',{method:'POST',headers:{'If-Match':item.version,'Idempotency-Key':uid()},body:JSON.stringify({action:'urgent',urgent:!item.urgent})});
        page=1;await load(true);PlatformUI.success(item.urgent?'已取消加急':'已加急置顶');
      }catch(e){error(e);await load(true);}finally{urgentPending.delete(item.id);button.disabled=false;}
    }
    async function deleteReturn(id){
      const sequence=++detailSequence;
      try{
        const item=await request('/api/return-orders/'+encodeURIComponent(id));
        if(sequence!==detailSequence||!visible)return;
        if(item.status==='completed')throw Error('已完结订单仅管理员可以删除');
        selected=item;
        shell('删除退货订单',`<p>退货快递单号：<b>${esc(item.tracking_no)}</b></p><p>确认删除此退货订单？删除后订单将不再显示，也不再计入统计。</p><div class="return-footer"><button type="button" class="return-delete" data-confirm-delete>确认删除</button></div>`);
        d('[data-confirm-delete]').onclick=()=>lock(async()=>{
          await request('/api/return-orders/'+encodeURIComponent(item.id)+'/delete',{method:'POST',headers:{'If-Match':item.version},body:JSON.stringify({confirm:true})});
          window.OrderVideos?.release(dialog);dialog.close();dialog.replaceChildren();selected=null;draft=null;detailSequence++;
          PlatformUI.success('退货订单已删除');await load(true);
        },'正在删除，请稍候…');
      }catch(e){if(sequence===detailSequence&&visible)error(e);}
    }
    host.addEventListener('click',async e=>{
      if(busy||dismissCompletion)return;
      const timeSort=e.target.closest('[data-return-time-sort]');if(timeSort){dateDirection=dateDirection===''?'desc':dateDirection==='desc'?'asc':'';sortSince=snapshot;page=1;timeSort.closest('th').setAttribute('aria-sort',dateDirection==='asc'?'ascending':'descending');await load();return;}
      const refund=e.target.closest('[data-refund-order]');if(refund&&!service){if(!refund.disabled)await refundFromList(refund.dataset.refundOrder);return;}
      const negotiate=e.target.closest('[data-negotiate-order]');if(negotiate&&!service){if(!negotiate.disabled)await showDetail(negotiate.dataset.negotiateOrder,'process');return;}
      const remove=e.target.closest('[data-delete-return]');if(remove&&service){if(!remove.disabled)await deleteReturn(remove.dataset.deleteReturn);return;}
      const tracking=e.target.closest('[data-tracking]');if(tracking){await editTracking(tracking.dataset.tracking);return;}
      const urgent=e.target.closest('[data-urgent]');if(urgent){if(!urgent.disabled)await toggleUrgent(urgent);return;}
      const b=e.target.closest('[data-archive],[data-edit-order],[data-process]');if(!b||b.disabled)return;
      if(b.dataset.editOrder&&service){const sequence=++detailSequence;try{const item=await request('/api/return-orders/'+encodeURIComponent(b.dataset.editOrder));await edit(item,sequence);}catch(e){if(sequence===detailSequence&&visible)error(e);}return;}
      showDetail(b.dataset.archive||b.dataset.editOrder||b.dataset.process,b.dataset.archive?'archive':b.dataset.editOrder?'edit':'process');
    });
    document.addEventListener('visibilitychange',()=>{if(!document.hidden&&visible)load(true);});
    window.addEventListener('focus',()=>{if(visible)load(true);});
    return {show({history=false}={}){if(historyView!==history){historyView=history;statusFilter=history?'completed':'';page=1;$('[data-search]').value=''}visible=true;host.hidden=false;loadColumns();loadFilterUnits();load();clearInterval(timer);timer=setInterval(()=>{if(!document.hidden&&!busy)load(true);},15000);},hide(){visible=false;loading++;detailSequence++;host.hidden=true;clearInterval(timer);clearTimeout(searchTimer);close();},reset(){this.hide();returnSort.reset();columnsSequence++;columnsToken='';columns={originalOrderInfo:false,reason:false};if(columnChoices){columnChoices.open=false;columnChoices.querySelectorAll('input').forEach(input=>input.disabled=false);applyColumns()}resetReturnFilters();dateDirection='';sortSince='';snapshot='';page=1;rows=[];total=0;activeTotal=0;statusFilter='';counts=null;$('[data-search]').value='';render();}};
  }
  return {mount,openArchive};
})();
