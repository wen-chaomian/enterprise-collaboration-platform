import {orderSync} from '../../core/order-sync.js'
import {createApp,reactive} from 'vue'
import ReturnDialogBody from './ReturnDialogBody.vue'
import ReturnWorkspace from './ReturnWorkspace.vue'
import ReturnArchive from './ReturnArchive.vue'
import RepairArchive from '../service/RepairArchive.vue'
import ReturnEditor from './ReturnEditor.vue'
function mountView(component,host,props){
  const app=createApp(component,props)
  app.mount(host)
  return ()=>app.unmount()
}

  const names = {waiting:'待供应商收货',negotiating:'协商沟通',completed:'已完结'};
  const statNames = {waiting:'待收件',negotiating:'协商中',completed:'已完结'};
  const esc = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const money = v => v == null ? '待确认' : '¥'+v;
  const date = v => String(v || '').slice(0,16);
  const uid = () => [...crypto.getRandomValues(new Uint8Array(16))].map(v=>v.toString(16).padStart(2,'0')).join('');
  export function openArchive(item){
    const dialog=document.createElement('dialog');
    dialog.className='return-dialog';
    dialog.setAttribute('aria-label','退货订单完整档案');
    let dispose,disposeShell
    const close=()=>{OrderVideos.release(dialog);dispose?.();dispose=null;disposeShell?.();dialog.close();dialog.remove()}
    disposeShell=mountView(ReturnDialogBody,dialog,{title:'退货订单完整档案',cancel:close})
    dialog.addEventListener('cancel',e=>{e.preventDefault();close()});
    document.body.append(dialog);dialog.showModal();
    const body=dialog.querySelector('.return-dialog-body');
    dispose=mountView(ReturnArchive,body,{item,service:true,videoKind:'finance-returns'})
    return close;
  }
  export function openRepairArchive(item){
    const dialog=document.createElement('dialog');
    dialog.className='return-dialog';
    dialog.setAttribute('aria-label','维修订单完整档案');
    let dispose,disposeShell
    const close=()=>{OrderVideos.release(dialog);dispose?.();dispose=null;disposeShell?.();dialog.close();dialog.remove()}
    disposeShell=mountView(ReturnDialogBody,dialog,{title:'维修订单完整档案',cancel:close})
    dialog.addEventListener('cancel',e=>{e.preventDefault();close()});
    document.body.append(dialog);dialog.showModal();
    const body=dialog.querySelector('.return-dialog-body');
    dispose=mountView(RepairArchive,body,{order:item,user:{role:'finance'},readOnly:true,videoKind:'finance-repairs',bridge:{},actions:{manage:()=>false,billingOptions:()=>null,unitKind:()=>item.repairUnitKind}})
    return close;
  }
  export function mount({host,service,base='',user,readOnly=()=>false}) {
    let columns={originalOrderInfo:false,reason:false},columnsToken='',columnsSequence=0;
    const showColumn=key=>service||columns[key];
    const columnCount=()=>service?9:6+Number(columns.originalOrderInfo)+Number(columns.reason);
    let dateDirection='',sortSince='',snapshot='',historyView=false;
    let visible=false,page=1,rows=[],total=0,activeTotal=0,statusFilter='',counts=null,loading=0,detailSequence=0,busy=false,timer=null,searchTimer=null,selected=null,draftKey=uid(),saveFingerprint='',config={units:[]},draft=null;
    const request=(path,options={})=>PlatformUI.request(base+path,{...options,headers:{'Content-Type':'application/json',Authorization:'Bearer '+(user()?.token||''),...(options.headers||{})}});
    host.classList.add('return-workspace');if(!service)host.classList.add('return-supplier');
    const controls=reactive({q:'',supplier:'',units:[],period:'all',month:BeijingTime.date().slice(0,7),columns:{...columns},columnsBusy:false})
    const actions={create:()=>edit(),status:selectStatus,filter:lowerFiltersChanged,column:changeColumn,click:listClick,
      search(){loading++;clearTimeout(searchTimer);searchTimer=setTimeout(()=>{page=1;load()},250)},
      export:button=>RepairWorkspaceExport(button,request,'returns',{filters:{q:controls.q.trim(),supplier:controls.supplier,status:statusFilter,sortRules:returnSort.json(),dateDirection,sortSince,...returnDates.range()}})}
    const app=createApp(ReturnWorkspace,{service,statNames,controls,actions})
    const view=app.mount(host)
    const $=selector=>host.querySelector(selector);
    const returnSort=ListSort.create({created_at:{label:'日期',column:'日期 ↑↓',time:true},tracking_no:{label:'退货单号'},original_order_info:{label:'原订单信息'},supplier_name:{label:'供应商'},products:{label:'型号规格 / 数量'},creator_name:{label:'退货申请人'},reason:{label:service?'退货原因 / 内部备注':'退货原因'},status:{label:'订单状态'}},()=>{page=1;load()});

    let columnChoices=null;
    function applyColumns(){
      if(service)return;
      controls.columns={...columns};
      for(const [field,key] of [['originalOrderInfo','original_order_info'],['reason','reason']])if(!columns[field])returnSort.remove(key);
      render();
    }
    async function loadColumns(){
      if(service||!user()?.token||columnsToken===user().token)return;
      const token=user().token,sequence=++columnsSequence;
      columns={originalOrderInfo:false,reason:false};applyColumns();
      controls.columnsBusy=true;
      try{const result=await request('/api/me/return-columns');if(sequence!==columnsSequence||user()?.token!==token)return;columns=result;columnsToken=token;applyColumns()}
      catch(e){if(sequence===columnsSequence&&user()?.token===token)error(e)}
      finally{if(sequence===columnsSequence)controls.columnsBusy=false}
    }
    if(!service)columnChoices=$('.return-column-choices');
    async function changeColumn(event){
        const key=event.target.dataset.returnColumn;if(!key)return;
        const token=user()?.token,sequence=++columnsSequence,previous={...columns};
        columns={...columns,[key]:event.target.checked};const oldSort=returnSort.json();applyColumns();if(oldSort!==returnSort.json()){page=1;load()}
        controls.columnsBusy=true;
        try{await request('/api/me/return-columns',{method:'POST',body:JSON.stringify(columns)})}
        catch(e){if(sequence===columnsSequence&&user()?.token===token){columns=previous;applyColumns();error(e)}}
        finally{if(sequence===columnsSequence)controls.columnsBusy=false}
    }
    let returnDates=null,supplierFilter=null,returnPresets=null;
    function lowerFiltersChanged(){page=1;returnPresets?.paint();load()}
    function resetReturnFilters(){if(!service){returnDates?.set();return;}controls.q='';controls.supplier='';returnDates.set({mode:'all'})}
    if(service){
      const tools=$('.return-tools');supplierFilter=$('[data-return-supplier]');
      returnDates=ServiceDateFilter.dates(tools,lowerFiltersChanged);
      returnPresets=ServiceSavedFilters.mount({host:tools,module:'returns',account:()=>user()?.account||'',get:()=>({q:controls.q,supplier:controls.supplier,date:returnDates.get()}),apply:value=>{clearTimeout(searchTimer);controls.q=value.q||'';controls.supplier=value.supplier||'';returnDates.set(value.date);statusFilter='';page=1;renderStats();load()},clear:()=>{clearTimeout(searchTimer);resetReturnFilters();statusFilter='';page=1;renderStats();load()}});
    }
    if(!service){
      returnDates={set(){controls.period='all';controls.month=BeijingTime.date().slice(0,7)},range(){
        if(controls.period==='all')return {start:'',end:''};
        if(controls.period==='month'){const [year,m]=controls.month.split('-').map(Number);if(!year||!m)return {start:'9999-01-01',end:'9999-01-01'};return {start:controls.month+'-01',end:controls.month+'-'+new Date(Date.UTC(year,m,0)).getUTCDate()}}
        const today=BeijingTime.parse(BeijingTime.date());return {start:BeijingTime.date(today-(Number(controls.period)-1)*86400000),end:BeijingTime.date(today)};
      }};
    }
    async function loadFilterUnits(){if(!service)return;try{const result=await request('/api/return-config');controls.units=result.units}catch(e){error(e)}}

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
    let dismissCompletion=null, disposeDialogView=null,disposeShell=null;
    function releaseDialog(){window.OrderVideos?.release(dialog);disposeDialogView?.();disposeDialogView=null;disposeShell?.();disposeShell=null}
    function close(){if(busy)return;dismissCompletion?.(false);detailSequence++;releaseDialog();dialog.close();dialog.replaceChildren();selected=null;draft=null;}
    function shell(title,mode='',item=null,confirm=null){
      releaseDialog()
      disposeShell=mountView(ReturnDialogBody,dialog,{title,mode,item,cancel:close,confirm})
      if(!dialog.open)dialog.showModal()
    }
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
      try{const result=await request('/api/return-orders?'+new URLSearchParams({page,pageSize:100,q:controls.q.trim(),status:statusFilter,sortRules:returnSort.json(),dateDirection,sortSince,...returnDates.range(),...(service?{supplier:controls.supplier}:{})}));if(sequence!==loading||!visible)return;snapshot=result.sortSnapshot||'';
        rows=result.items;total=result.total;activeTotal=result.activeTotal??total;counts=result.counts||null;renderStats();if(page>1&&!rows.length){page=Math.max(1,Math.ceil(total/100));return load();}render();
        if(selected&&dialog.open){const item=rows.find(x=>x.id===selected.id);if(item&&item.version!==selected.version){const target=d('[data-update]');if(target)target.hidden=false;}}
      }catch(e){if(sequence!==loading)return;$('[data-count]').textContent=e.message||'读取失败';if(!quiet)paintList('读取失败，请重新进入此栏目重试');if(quiet)throw e;}
    }
    function paintList(failure=''){

      const state={service,rows:failure?[]:rows,page,total,names,date,money,original:showColumn('originalOrderInfo'),
        reason:showColumn('reason'),readOnly:readOnly(),error:failure,rule:returnSort.rules[0]?{...returnSort.rules[0]}:null,
        sort:key=>returnSort.toggle(key),turn:delta=>{page+=delta;load()}};
      view.update(state);
    }
    function render(){
      renderStats();$('[data-count]').textContent=`共 ${activeTotal} 个订单`;paintList();
    }
    function renderStats(){
      view.stats(counts,statusFilter);
    }
    function selectStatus(key){statusFilter=statusFilter===key?'':key;page=1;renderStats();return load();}
    async function edit(order=null,sequence=++detailSequence){
      if(sequence!==detailSequence||!visible)return;
      try{const result=await request('/api/return-config');if(sequence!==detailSequence||!visible)return;config=result;}catch(e){if(sequence===detailSequence&&visible)error(e);return;}
      selected=order;draft=null;draftKey=uid();
      const units=[...config.units];
      if(order&&!units.some(x=>x.id===order.supplier_id))units.push({id:order.supplier_id,name:order.supplier_name});
      try {
        if(sequence!==detailSequence||!visible)return;
        shell(order?'编辑退货订单':'新建退货订单','');
        disposeDialogView=mountView(ReturnEditor,d('.return-dialog-body'),{order,units,error,busy:()=>busy,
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
        if(sequence!==detailSequence||!visible)return;
        shell(processing?(service?'确认扣费方案':'退货处理'):'退货订单档案','');
        const deductionPhotos=reactive([...(item.deduction_images||[])])
        disposeDialogView=mountView(ReturnArchive,d('.return-dialog-body'),{item,service,processing,deductionPhotos,actions:{
          upload:async files=>{if(deductionPhotos.length+files.length>50)return error(Error('图片最多50张'));await lock(async()=>{deductionPhotos.push(...await Promise.all(files.map(file=>AttachmentFiles.prepare(file))));feedback('图片已添加')})},
          propose:values=>perform({action:'propose',deduction_amount:values.deduction_amount,deduction_reason:values.deduction_reason,deduction_images:[...deductionPhotos]},OrderVideos.capture(dialog)),
          complete:amount=>confirmCompletion('complete',false,String(amount??'')),
          reject:reason=>perform({action:'reject',rejection_reason:reason})
        }});
        if(processing)d('[data-actions]').focus();
      }catch(e){if(sequence===detailSequence&&visible)error(e);}
    }
    function updateDeductionChoice(){
      const form=d('[data-proposal]'),fields=d('[data-deduction-fields]');
      fields.disabled=form.hidden;
    }
    async function editTracking(id){
      const sequence=++detailSequence;
      try{const item=await request('/api/return-orders/'+encodeURIComponent(id));if(sequence!==detailSequence||!visible)return;selected=item;if(selected.status==='completed')throw Error('已完结订单不能修改单号');
        shell('修改退货快递单号','tracking',selected,tracking_no=>perform({action:'tracking',tracking_no}));
      }catch(e){if(sequence===detailSequence&&visible)error(e)}
    }
    let actionKey='',actionFingerprint='';
    async function confirmCompletion(action,returnToList=false,amount=''){
      if(busy||dismissCompletion||!selected)return;
      const item=selected,sequence=detailSequence;
      const charge=service&&action==='complete';
      const confirmed=await new Promise(resolve=>{
        const prompt=document.createElement('dialog');prompt.className='return-dialog';prompt.setAttribute('aria-label','确认完结退货订单');
        const label=action==='refund'?'确认收货并退款':'确认完结';
        let disposePrompt
        const finish=value=>{disposePrompt();prompt.close();prompt.remove();dismissCompletion=null;resolve(value)}
        dismissCompletion=finish
        prompt.addEventListener('cancel',event=>event.preventDefault())
        disposePrompt=mountView(ReturnDialogBody,prompt,{title:label,mode:'completion',item,cancel:()=>finish(false),confirm:()=>finish(true),
          message:action==='refund'?'确认已收货并退款？确认后订单将直接完结。':'确认接受扣费方案并完结订单？扣费金额：'+money(item.deduction_amount)+'。'})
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
      if(returnToList){releaseDialog();dialog.close();selected=null;draft=null;detailSequence++;}
      else await showDetail(saved.id,'process',saved);
      const messages={tracking:'快递单号已更新。',propose:'已提交扣费方案，等待客服确认。',refund:'已确认收货并退款，订单已完结。',complete:'已确认扣费方案，订单已完结。',reject:'已拒绝扣费方案，退回供应商继续协商。'};
      feedback(messages[payload.action]||'已保存');await load(true);
    },payload.action==='propose'?'正在提交客服确认，请稍候…':'正在提交，请稍候…');}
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
        shell('删除退货订单','delete',item,()=>lock(async()=>{
          await request('/api/return-orders/'+encodeURIComponent(item.id)+'/delete',{method:'POST',headers:{'If-Match':item.version},body:JSON.stringify({confirm:true})});
          releaseDialog();dialog.close();selected=null;draft=null;detailSequence++;
          PlatformUI.success('退货订单已删除');await load(true);
        },'正在删除，请稍候…'));
      }catch(e){if(sequence===detailSequence&&visible)error(e);}
    }
    async function listClick(e){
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
    }
    const lifetime=new AbortController()
    const refreshSync=orderSync.scoped({base,request,scope:'returns',token:()=>user()?.token,realtime:true,refresh:()=>busy?false:load(true)});
    return {dispose(){lifetime.abort();refreshSync.dispose();this.hide();clearTimeout(feedbackTimer);releaseDialog();dialog.remove();app.unmount()},show({history=false}={}){if(historyView!==history){historyView=history;statusFilter=history?'completed':'';page=1;controls.q=''}visible=true;host.hidden=false;loadColumns();loadFilterUnits();load();refreshSync.start();},hide(){visible=false;loading++;detailSequence++;host.hidden=true;refreshSync.stop();clearTimeout(searchTimer);close();},reset(){this.hide();returnSort.reset();columnsSequence++;columnsToken='';columns={originalOrderInfo:false,reason:false};if(columnChoices){columnChoices.open=false;controls.columnsBusy=false;applyColumns()}resetReturnFilters();dateDirection='';sortSince='';snapshot='';page=1;rows=[];total=0;activeTotal=0;statusFilter='';counts=null;controls.q='';render();}};
  }
