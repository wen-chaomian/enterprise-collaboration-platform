const DIG = '零壹贰叁肆伍陆柒捌玖';
const UNIT = ['', '拾', '佰', '仟'];
const SECTION = ['', '万', '亿', '万亿'];
function intToCn(n) {
    const s = String(n);
    let out = '';
    let zero = false;
    let groupHas = false;
    for (let i = 0; i < s.length; i++) {
        const d = +s[i];
        const pos = s.length - 1 - i;
        if (d === 0) {
            if (out)
                zero = true;
        }
        else {
            if (zero)
                out += '零';
            zero = false;
            out += DIG[d] + UNIT[pos % 4];
            groupHas = true;
        }
        if (pos % 4 === 0) {
            if (groupHas)
                out += SECTION[pos / 4];
            groupHas = false;
        }
    }
    return out;
}
/** 金额(分)→ 中文大写。如 269200 → 贰仟陆佰玖拾贰元整 */
export function toChineseUpper(cents) {
    if (!Number.isFinite(cents) || cents < 0)
        throw new Error('金额不正确');
    cents = Math.round(cents);
    if (cents === 0)
        return '零元整';
    const yuan = Math.floor(cents / 100);
    const jf = cents % 100;
    const j = Math.floor(jf / 10);
    const f = jf % 10;
    let s = yuan ? intToCn(yuan) + '元' : '';
    if (!jf)
        return s + '整';
    if (j)
        s += DIG[j] + '角';
    else if (yuan && f)
        s += '零';
    if (f)
        s += DIG[f] + '分';
    return s;
}
const CN_DIGIT = { 零: 0, 〇: 0, 壹: 1, 贰: 2, 叁: 3, 肆: 4, 伍: 5, 陆: 6, 柒: 7, 捌: 8, 玖: 9 };
const CN_UNIT = { 拾: 10, 佰: 100, 仟: 1000 };
function cnInt(s) {
    let total = 0, section = 0, num = 0;
    for (const ch of s) {
        if (ch in CN_DIGIT)
            num = CN_DIGIT[ch];
        else if (ch in CN_UNIT) {
            section += (num || 1) * CN_UNIT[ch];
            num = 0;
        }
        else if (ch === '万' || ch === '亿') {
            section += num;
            num = 0;
            total += section * (ch === '万' ? 1e4 : 1e8);
            section = 0;
        }
    }
    return total + section + num;
}
/** 中文大写 → 金额(分)。无法解析返回 null。 */
export function fromChineseUpper(s) {
    const t = s.replace(/[\s人民币]/g, '');
    if (!/^[零〇壹贰叁肆伍陆柒捌玖拾佰仟万亿元圆角分整正]+$/.test(t) || !/[元圆角分]/.test(t))
        return null;
    const hasYuan = /[元圆]/.test(t);
    const [yuanPart, rest = ''] = hasYuan ? t.split(/[元圆]/) : ['', t];
    let cents = cnInt(yuanPart) * 100;
    const j = /([零〇壹贰叁肆伍陆柒捌玖])角/.exec(rest);
    const f = /([零〇壹贰叁肆伍陆柒捌玖])分/.exec(rest);
    if (j)
        cents += CN_DIGIT[j[1]] * 10;
    if (f)
        cents += CN_DIGIT[f[1]];
    return cents;
}
