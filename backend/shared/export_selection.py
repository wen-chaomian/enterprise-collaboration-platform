"""Apply an explicit ordered selection only within an authorized export scope."""
def select(records, ids):
    records=list(records)
    if ids is None:return records
    if not isinstance(ids,list) or any(not isinstance(x,str) or not x or len(x)>200 for x in ids):
        raise ValueError('导出订单列表不正确')
    ids=list(dict.fromkeys(ids));found={r['id']:r for r in records}
    if any(x not in found for x in ids):raise ValueError('部分订单已变更或无权导出，请刷新列表后重试')
    return [found[x] for x in ids]
