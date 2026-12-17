// 计价:金额一律用「分」。纯函数,前后端共用,保证页面显示与服务端落库一致。
export const TAX_PERCENT = 13;
/** 增值税专用发票(13%)才需要区分含税价 / 未税价+税金 */
export const isSpecialInvoice = (invoiceType) => !!invoiceType && invoiceType.includes('专用发票');
export function calcLine(l, mode, special) {
    if (l.fixedTotalCents != null) {
        if (special && mode === 'excl') {
            const taxCents = Math.round((l.fixedTotalCents * TAX_PERCENT) / (100 + TAX_PERCENT));
            return { amountCents: l.fixedTotalCents - taxCents, taxCents, lineTotalCents: l.fixedTotalCents };
        }
        return { amountCents: l.fixedTotalCents, taxCents: 0, lineTotalCents: l.fixedTotalCents };
    }
    const amountCents = Math.round(l.unitPriceCents * l.quantity);
    const taxCents = special && mode === 'excl' ? Math.round((amountCents * TAX_PERCENT) / 100) : 0;
    return { amountCents, taxCents, lineTotalCents: amountCents + taxCents };
}
/**
 * 合计。total 为合同总金额(价税合计)。
 * - 专票 + 未税价:amount 为未税合计,tax 为各行税额之和
 * - 专票 + 含税价:total 即含税合计,net/tax 由含税合计反推
 * - 其他发票:不拆税
 */
export function calcTotals(lines, mode, special) {
    const rows = lines.map((l) => calcLine(l, mode, special));
    const amount = rows.reduce((s, r) => s + r.amountCents, 0);
    const tax = rows.reduce((s, r) => s + r.taxCents, 0);
    const total = amount + tax;
    if (special && mode === 'incl') {
        const net = Math.round((total * 100) / (100 + TAX_PERCENT));
        return { rows, amount: net, tax: total - net, total, split: true };
    }
    return { rows, amount, tax, total, split: special && mode === 'excl' };
}
/** 按金额录入时,由行金额反推单价(分,四舍五入,仅展示用) */
export function unitFromTotal(totalCents, quantity, mode, special) {
    const base = special && mode === 'excl' ? totalCents - Math.round((totalCents * TAX_PERCENT) / (100 + TAX_PERCENT)) : totalCents;
    return quantity > 0 ? Math.round(base / quantity) : 0;
}
