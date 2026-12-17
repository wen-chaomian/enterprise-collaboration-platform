<script setup>
defineProps({rows:{type:Array,default:()=>[]},columns:Array,small:Boolean});defineEmits(['row'])
</script>
<template><div class="original-table-scroll"><table class="original-table" :class="{small}"><thead><tr><th v-for="c in columns" :key="c.key" :style="{width:c.width,textAlign:c.align}">{{c.label}}</th></tr></thead><tbody><tr v-for="r in rows" :key="r.id" @click="$emit('row',r)"><td v-for="c in columns" :key="c.key" :style="{textAlign:c.align}"><slot :name="c.key" :row="r">{{r[c.key]}}</slot></td></tr><tr v-if="!rows.length"><td :colspan="columns.length" class="original-empty">暂无数据</td></tr></tbody></table></div></template>
