import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
export default defineConfig({plugins:[vue()],define:{'process.env.NODE_ENV':JSON.stringify('production')},build:{outDir:'dist',emptyOutDir:true,minify:true,target:'es2022',lib:{entry:'src/main.js',formats:['es'],fileName:()=> 'workspace-vue.js',cssFileName:'workspace-vue'},rollupOptions:{output:{inlineDynamicImports:true}}}})
