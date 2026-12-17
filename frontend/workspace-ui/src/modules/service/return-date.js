import {createApp} from 'vue'
import ReturnDate from './ReturnDate.vue'
export function createReturnDates(){
  const apps=[]
  return {
    dates(tools,changed){
      const host=document.createElement('span');tools.append(host)
      const app=createApp(ReturnDate,{changed});apps.push(app)
      return app.mount(host)
    },
    dispose(){for(const app of apps.splice(0))app.unmount()}
  }
}
