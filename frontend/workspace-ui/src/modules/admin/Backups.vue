<script setup>
import {useBackup} from './useBackup.js'
const props=defineProps(['context','bridge'])
const panels=['full','light'].map(kind=>useBackup(kind,props.context))
props.bridge.refresh=()=>panels.forEach(panel=>panel.refresh())
</script>
<template>
<div v-for="p in panels" :key="p.kind" class="panel" :style="p.kind==='light'?{marginTop:'20px'}:{}">
  <h2>{{p.label}}数据备份</h2>
  <p>{{p.kind==='light'?'包含业务数据，不含图片和视频；保留PDF附件。':'包含全部数据库资料、图片和视频。'}}</p>
  <p>{{p.kind==='light'?'生成独立的轻量压缩包及校验文件，不能用于恢复图片和视频。':'选择保存位置后，自动建立“数据库备份年月日时分”文件夹，每次备份分别保存完整压缩包及校验文件。'}}</p>
  <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap"><button type="button" class="primary" :id="p.kind==='full'?'saveFullBackup':'saveLightBackup'" :disabled="p.state.busy||!p.state.supported" @click="p.download(false)">{{p.state.busy?'正在备份…':'下载'+p.label+'备份'}}</button>
  <button type="button" class="mini" :id="p.kind==='full'?'retryFullBackup':'retryLightBackup'" :hidden="!p.state.canRetry" :disabled="p.state.busy||!p.state.supported" @click="p.download(true)">重新选择位置并保存</button></div>
  <p :id="p.kind==='full'?'backupStatus':'lightBackupStatus'" role="status" aria-live="polite">{{p.state.message}}</p>
</div>
</template>
