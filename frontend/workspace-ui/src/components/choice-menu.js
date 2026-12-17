let dismiss=null
export function closeChoice(){dismiss?.();dismiss=null}
export function openChoice(close){closeChoice();dismiss=close}
export function releaseChoice(close){if(dismiss===close)dismiss=null}
