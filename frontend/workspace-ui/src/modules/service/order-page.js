import {repairFilters} from './filter-state.js'
import {draft} from './order-draft.js'
import {archiveDialog} from './archive-dialog.js'
import {chargeProof} from './charge-proof.js'
/* Latest selection wins. Full repair records retain the existing instant detail path. */
import {createApp,reactive} from 'vue'
import Pager from './OrderPager.vue'
export function mountServicePage({orders,api}){
  const el=id=>document.getElementById(id)
  const [rows,billingPage,statisticsPage,ownerFilter,dateFilter,monthFilter,unitFilter,flagFilter,search,overlay,historyOverlay,stats,orderCount]=['rows','billingPage','statisticsPage','ownerFilter','dateFilter','monthFilter','unitFilter','flagFilter','search','overlay','historyOverlay','stats','count'].map(el)
  const ordersPanel=orders.panel,undo=[];let disposed=false

  const table=rows.closest('table');table.dataset.pagination='server';
  let page=1,state=null,stateKey='',sortBase='',flight=null,timer=null,epoch=0,serial=0;
  let overviewReady='',afterSave=false,repaintPending=false,lastCounts={},lastUnreadCounts={},lastTotal=-1,lastPage=0,configFlight=null;
  const nav=document.createElement('nav');nav.className='platform-pagination';nav.setAttribute('aria-label','维修订单分页');
  const pager=reactive({page:1,pages:1,busy:true})
  const app=createApp(Pager,{pager,move(delta){if(!flight&&page+delta>=1&&page+delta<=pager.pages){page+=delta;state=null;load().catch(report)}}})
  app.mount(nav)
  function mode(){return ordersPanel.style.display!=='none'?'repair':billingPage.classList.contains('on')?'billing':statisticsPage.classList.contains('on')?'statistics':'other'}
  function query(){return new URLSearchParams({owner:repairFilters.owner,range:repairFilters.range,month:repairFilters.month,unit:repairFilters.unit,flag:repairFilters.flag,q:repairFilters.q.trim(),group:String(orders.group),sortRules:orders.sort.json(),sortBase}).toString()}
  function key(){return mode()==='repair'?'repair:'+query()+'&page='+page:mode()}
  function openIds(){return [...new Set([draft.visible?orders.editing?.id:null,!!archiveDialog.entry?orders.historySnapshot?.id:null,chargeProof.id].filter(Boolean))]}
  function placeNav(){
    const host=table.closest('.platform-table-shell')?.querySelector('.platform-table-dock')||ordersPanel;if(nav.parentElement!==host)host.append(nav);
    Object.assign(pager,{page,pages:Math.max(1,Math.ceil((state?.total||0)/100)),busy:!!flight||!state});
  }
  function report(error){orderCount.textContent='列表刷新失败：'+error.message;if(mode()==='billing')window.ServiceSummary.billingError(orderCount.textContent,()=>load(true).catch(report));if(mode()!=='repair')PlatformUI.error(orderCount.textContent)}
  const paintBillingLoading=window.renderBilling;
  function showLoading(){
    if(mode()==='repair'){
      const groups=['draft','receive','inspect','service','repair','return','done'];
      [...stats.querySelectorAll('button')].forEach((button,i)=>{button.classList.toggle('active',orders.group===groups[i]);button.setAttribute('aria-pressed',String(orders.group===groups[i]))});
      table.setAttribute('aria-busy','true');rows.style.pointerEvents='none';orderCount.textContent='正在加载订单…';
    }else if(mode()==='billing'&&overviewReady!=='billing'){
      paintBillingLoading(true);
    }
  }
  function schedule(){if(disposed)return;clearTimeout(timer);timer=setTimeout(()=>load().catch(report),0)}
  function resetForFilters(){if(stateKey&&stateKey!==query()){page=1;state=null;stateKey=''}}
  function config(){if(!configFlight)configFlight=Promise.resolve(window.refreshServiceConfig?.()).finally(()=>{configFlight=null});return configFlight}
  async function load(force=false){
    if(disposed)return;clearTimeout(timer);resetForFilters();const requestKey=key();
    if(flight&&!force&&flight.key===requestKey&&flight.epoch===epoch)return flight.promise;
    const ticket=++serial,ownEpoch=epoch,view=mode();showLoading();
    const current=()=>!disposed&&ticket===serial&&ownEpoch===epoch&&requestKey===key();
    const job={key:requestKey,epoch:ownEpoch};flight=job;
    // Paint the selection/loading state before a fast response triggers table layout.
    const feedbackPaint=new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    job.promise=(async()=>{
      if(!window.serviceCatalog)await config();
      if(!current())return;
      if(view==='repair'){
        const result=await api('/api/orders/page?'+query()+'&page='+page+'&watch='+encodeURIComponent(openIds().join(',')));
        await feedbackPaint;
        if(!current())return;
        const pageOrders=[...result.items,...result.watched].map(orders.normalize);
        const changed=repaintPending||JSON.stringify(orders.records)!==JSON.stringify(pageOrders)||JSON.stringify(lastCounts)!==JSON.stringify(result.counts)||JSON.stringify(lastUnreadCounts)!==JSON.stringify(result.unreadCounts)||lastTotal!==result.total||lastPage!==result.page;
        orders.records=pageOrders;state=result;lastCounts=result.counts;lastUnreadCounts=result.unreadCounts||{};lastTotal=result.total;lastPage=result.page;stateKey=query();page=result.page;orders.loaded=true;overviewReady='';
        window.serviceOrderSync?.acknowledge(result.revision);
        table.removeAttribute('aria-busy');rows.style.pointerEvents='';
        if(changed){window.render();repaintPending=false}else orderCount.textContent=`共 ${result.total} 条工单`;
      }else if(view==='billing'||view==='statistics'){
        if(overviewReady!==view){
          const overview=await (view==='billing'?api('/api/orders/billing-list'):orders.listAll());
          if(view==='billing'){
            const details=await Promise.all(openIds().map(id=>api('/api/orders/'+encodeURIComponent(id))));
            for(const detail of details){const at=overview.findIndex(x=>x.id===detail?.id);if(at>=0)overview[at]=detail;}
          }
          if(!current())return;
          await feedbackPaint;if(!current())return;
          // Preserve complete records used by open dialogs when refreshing summaries.
          const opened=new Set(openIds()),old=orders.records;
          orders.records=overview.map(x=>opened.has(x.id)&&old.find(v=>v.id===x.id&&v.version===x.version&&!v.listSummary)||orders.normalize(x));overviewReady=view;
        }
        if(view==='billing')window.renderBilling();else window.renderStatistics();
      }
      if(current()){await window.serviceOrdersSynced?.();await window.RepairCustomers?.refresh();}
    })();
    placeNav();
    try{await job.promise}catch(error){if(current()){table.removeAttribute('aria-busy');rows.style.pointerEvents='';throw error}}finally{if(flight===job){flight=null;placeNav()}}
  }
  window.ServiceOrderPage={
    export(button){return RepairWorkspaceExport(button,api,'repairs',{query:query()})},
    filtersApplied(){page=1;state=null;stateKey="";schedule()},
    ready(){resetForFilters();if(!state||overviewReady){showLoading();schedule();return false}return true},
    items:()=>state?.items.map(x=>orders.records.find(v=>v.id===x.id)).filter(Boolean)||[],count:group=>lastCounts[group]||0,unreadCount:group=>lastUnreadCounts[group]||0,
    get total(){return state?.total||0},sortChanged(){sortBase=state?.snapshot||'';orders.sort.paint(table)},
    saved(path,item){epoch++;afterSave=true;overviewReady='';repaintPending=true;if(item?.id&&item.version){const at=orders.records.findIndex(x=>x.id===item.id);if(at<0)orders.records.push(orders.normalize(item));else orders.records[at]=orders.normalize(item)}if(path.endsWith('/delete')){const id=decodeURIComponent(path.split('/')[3]);orders.records=orders.records.filter(x=>x.id!==id)}schedule()},
    async refresh(silent=false,revision=null){
      if(afterSave&&!silent){afterSave=false;schedule();return}
      if(silent){
        // Coalesce a write response with its push notification, without delaying clicks.
        await new Promise(resolve=>setTimeout(resolve,150));
        const pending=flight;
        if(pending&&pending.key===key()&&pending.epoch===epoch)await pending.promise;
        if(mode()==='repair'&&revision&&state?.moduleRevision===revision)return;
      }
      overviewReady='';config().catch(report);return load(true);
    }
  };
  for(const name of ['renderBilling','renderStatistics']){const original=window[name],view=name==='renderBilling'?'billing':'statistics';undo.push(()=>window[name]=original);window[name]=function(){if(overviewReady===view)return original();showLoading();schedule()}}
  const switchPage=window.switchServicePage;undo.push(()=>window.switchServicePage=switchPage);
  window.switchServicePage=function(index,...args){const before=mode(),result=switchPage(index,...args);if(before!==mode()||!orders.loaded){serial++;overviewReady='';if(mode()==='repair'){state=null;showLoading()}schedule()}return result};
  let detailTicket=0;
  for(const name of ['viewOrderHistory','openChargeForm']){
    const original=window[name];
    undo.push(()=>window[name]=original);window[name]=function(...args){
      const order=typeof args[0]==='object'?args[0]:orders.records.find(x=>x.id===args[0]);
      if(!order?.listSummary)return original.apply(this,args);
      const ticket=++detailTicket,view=mode();
      return api('/api/orders/'+encodeURIComponent(order.id)).then(value=>{
        if(ticket!==detailTicket||mode()!==view)return;
        const full=orders.normalize(value),at=orders.records.findIndex(x=>x.id===full.id);if(at>=0)orders.records[at]=full;
        if(typeof args[0]==='object')args[0]=full;
        return original.apply(this,args);
      }).catch(error=>PlatformUI.error(error.message));
    };
  }
  window.ListPagination?.refresh();placeNav();load().catch(report).finally(()=>{if(!disposed)window.serviceOrderSync.start()});
  return ()=>{disposed=true;serial++;detailTicket++;clearTimeout(timer);flight=null;undo.reverse().forEach(restore=>restore());delete window.ServiceOrderPage;app.unmount();nav.remove()}
}
