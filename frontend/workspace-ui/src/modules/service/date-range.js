export function range(mode,custom={start:'',end:''}){
    if(mode==='custom')return custom;if(mode==='all')return {start:'',end:''};
    const base=new Date(BeijingTime.date()+'T00:00:00Z');let start=new Date(base),end=new Date(base);
    if(mode==='yesterday'){start.setUTCDate(start.getUTCDate()-1);end=new Date(start)}
    if(mode==='week'||mode==='lastWeek'){start.setUTCDate(start.getUTCDate()-(start.getUTCDay()+6)%7-(mode==='lastWeek'?7:0));end=new Date(start);end.setUTCDate(end.getUTCDate()+6)}
    if(mode==='month'||mode==='lastMonth'){start.setUTCDate(1);if(mode==='lastMonth')start.setUTCMonth(start.getUTCMonth()-1);end=new Date(start);end.setUTCMonth(end.getUTCMonth()+1);end.setUTCDate(0)}
    return {start:start.toISOString().slice(0,10),end:end.toISOString().slice(0,10)};
  }
