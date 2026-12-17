import {reactive} from 'vue'

// Each backup type owns its request id, retry state and destination picker.
export function useBackup(kind,context){
  const light=kind==='light',label=light?'轻量':'完整'
  const state=reactive({busy:false,canRetry:false,supported:false,message:''})
  let busy=false,job=null,requestId='',jobToken=''
  const supported=()=>window.isSecureContext&&typeof window.showDirectoryPicker==='function'
  const message=text=>state.message=text
  const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms))
  function checkSession(token){
    if(!token||context.token()!==token)throw Error('登录状态已改变，请重新登录管理员账号后备份')
  }
  function buttons(){
    state.busy=busy
    state.canRetry=!!requestId&&job?.state!=='failed'&&jobToken===context.token()
    state.supported=supported()
  }
  async function unused(directory, name) {
    try { await directory.getFileHandle(name); }
    catch (error) { if (error.name === 'NotFoundError') return; throw error; }
    throw Error('此位置已有同名备份，请选择其他文件夹，已有文件未被覆盖');
  }
  async function empty(directory) {
    for await (const entry of directory.values()) return false;
    return true;
  }
  async function backupFolder(directory) {
    if (directory.name === job.folderName) {
      if (await empty(directory)) return directory;
      throw Error('所选文件夹已存有备份，请选择上一级保存位置，系统会新建文件夹');
    }
    for (let index = 1; index <= 1000; index++) {
      const name = job.folderName + (index === 1 ? '' : '（' + index + '）');
      let folder;
      try { folder = await directory.getDirectoryHandle(name, {create:true}); }
      catch (error) { if (error.name === 'TypeMismatchError') continue; throw error; }
      if (await empty(folder)) return folder;
    }
    throw Error('同名备份文件夹过多，请选择其他保存位置');
  }
  async function save(directory, token) {
    const folder = await backupFolder(directory);
    const checksumName = job.filename.replace(/\.tar\.gz$/, '.sha256');
    await unused(folder, job.filename);
    await unused(folder, checksumName);
    checkSession(token);
    const controller = new AbortController();
    let timer, reader, output, checksumOutput, archiveCreated = false, checksumCreated = false;
    const deadline = () => { clearTimeout(timer); timer = setTimeout(() => controller.abort(), 120000); };
    try {
      deadline();
      const response = await fetch('/api/admin/backups/' + job.id + '/download', {
        headers:{Authorization:'Bearer ' + token}, signal:controller.signal, cache:'no-store'
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw Error(data.error || data.message || '备份下载失败，请重试');
      }
      if (!response.body) throw Error('浏览器不支持文件流式保存，请使用最新版Chrome');
      const file = await folder.getFileHandle(job.filename, {create:true});
      archiveCreated = true;
      output = await file.createWritable();
      reader = response.body.getReader();
      let received = 0;
      while (true) {
        checkSession(token);
        const chunk = await reader.read();
        if (chunk.done) break;
        deadline();
        await output.write(chunk.value);
        received += chunk.value.byteLength;
        message('正在保存'+label+'备份… ' + Math.min(100, Math.floor(received / job.size * 100)) + '%');
      }
      if (received !== job.size) throw Error('下载不完整，请重新保存');
      await output.close(); output = null;
      checkSession(token);
      const checksumFile = await folder.getFileHandle(checksumName, {create:true});
      checksumCreated = true;
      checksumOutput = await checksumFile.createWritable();
      await checksumOutput.write(job.checksum);
      await checksumOutput.close(); checksumOutput = null;
      message('备份已保存到：' + folder.name + '（'+label+'压缩包及校验文件）');
      PlatformUI.success(label+'备份已保存');
      job = null; requestId = ''; jobToken = '';
    } catch (error) {
      await output?.abort().catch(() => {});
      await checksumOutput?.abort().catch(() => {});
      if (archiveCreated) await folder.removeEntry(job.filename).catch(() => {});
      if (checksumCreated) await folder.removeEntry(checksumName).catch(() => {});
      throw error;
    } finally {
      clearTimeout(timer);
      controller.abort();
      await reader?.cancel().catch(() => {});
    }
  }
  async function download(reuse) {
    if (busy || !supported()) return;
    const token = context.token();
    if (!token) return;
    busy = true; buttons();
    let selected = false;
    try {
      const directory = await window.showDirectoryPicker({id:'after-sales-backups',mode:'readwrite'});
      selected = true;
      checkSession(token);
      if (!reuse || jobToken !== token) {
        job = null;
        requestId = crypto.randomUUID().replaceAll('-', '');
        jobToken = token;
      }
      message('正在生成'+label+'备份…');
      // Retry a timed-out create with the same key; the server never duplicates it.
      if (!job) job = await context.request('/api/admin/backups', {method:'POST',body:JSON.stringify({requestId,kind})});
      while (job.state === 'working') {
        message(job.message);
        await pause(1000);
        checkSession(token);
        job = await context.request('/api/admin/backups/' + job.id);
      }
      if (job.state !== 'ready') throw Error(job.message || '备份生成失败');
      checkSession(token);
      await save(directory, token);
    } catch (error) {
      if (!selected && error.name === 'AbortError') message('已取消选择保存位置');
      else {
        const text = error.name === 'AbortError' ? '下载超时，请重新保存备份' : error.name === 'NotAllowedError' ? '未取得文件夹写入权限，请重新选择位置并允许保存' : error.message || '备份失败，请重试';
        message(text); PlatformUI.error(text);
      }
    } finally { busy = false; buttons(); }
  }
  function refresh(){
    if(!busy&&jobToken&&jobToken!==context.token()){job=null;jobToken='';requestId='';message('')}
    buttons()
    if(!supported())message('保存文件夹请使用Chrome，通过HTTPS或本机127.0.0.1地址打开管理端。')
  }
  refresh()
  return {kind,label,state,download,refresh}
}
