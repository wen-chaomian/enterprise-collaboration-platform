import {reactive} from 'vue'
export const repairFilters=reactive({q:'',owner:'mine',range:'30',month:'',unit:'all',flag:'all'})
export const billingFilters=reactive({invoice:'all',payment:'excludeOnline',group:'month',range:'30',company:'all'})
