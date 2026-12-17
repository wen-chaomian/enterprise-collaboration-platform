<script setup>
import {reactive} from 'vue'
const props=defineProps(['fields','row','draft','values'])
const values=props.values||reactive(Object.fromEntries(props.fields.map(([key,,column])=>[key,props.row?.[column]||(key==='companyType'?'小规模':'')])))
</script>
<template>
  <label v-for="[key,label,column] in fields" :key="key">{{label}}{{!['bankBranch','companyType'].includes(key)?' *':''}}
    <select v-if="key==='companyType'" v-model="values[key]" :name="draft?undefined:key" :data-field="draft?key:undefined">
      <option v-for="value in ['小规模','一般纳税人']" :key="value">{{value}}</option>
    </select>
    <input v-else :name="draft?undefined:key" :data-field="draft?key:undefined" v-model="values[key]" :required="key!=='bankBranch'">
  </label>
</template>
