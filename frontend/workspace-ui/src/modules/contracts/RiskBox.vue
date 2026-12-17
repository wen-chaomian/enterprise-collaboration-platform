<script setup>defineProps({level:String,title:String})</script>
<template><div class="risk" :class="({high:'h',mid:'m',low:'l',none:'g'})[level]||level"><b>{{title}}</b><div><slot/></div></div></template>
