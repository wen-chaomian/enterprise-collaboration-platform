function paymentToday(){return new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())}
export function presetRange(mode){
 const base=new Date(paymentToday()+'T00:00:00Z');let start=new Date(base),end=new Date(base);
 if(mode==='yesterday'){start.setUTCDate(start.getUTCDate()-1);end=new Date(start)}
 if(mode==='week'||mode==='lastWeek'){start.setUTCDate(start.getUTCDate()-(start.getUTCDay()+6)%7-(mode==='lastWeek'?7:0));end=new Date(start);end.setUTCDate(end.getUTCDate()+6)}
 if(mode==='month'||mode==='lastMonth'){start.setUTCDate(1);if(mode==='lastMonth')start.setUTCMonth(start.getUTCMonth()-1);end=new Date(start);end.setUTCMonth(end.getUTCMonth()+1);end.setUTCDate(0)}
 return {mode,start:mode==='all'?'':start.toISOString().slice(0,10),end:mode==='all'?'':end.toISOString().slice(0,10)};
}
