"""Business implementation with explicit application dependencies."""

def repair_quote(services, row):
    if services.order_kind(row) == 'other':
        return ''
    if row['charge_required'] == 0:
        return '0'
    value = row['supplier_quote'] if row['repair_mode'] == 'external' else row['damage_fee']
    return services.validate_optional_amount(value, legacy=True)

def repair_cost(services, row):
    if services.order_kind(row) == 'other':
        return services.validate_optional_amount(row['supplier_payment_amount'], legacy=True)
    billing = services.json_load(row['billing_record'], {})
    if billing.get('supplierAmountManual') is True:
        return services.validate_optional_amount(billing.get('supplierAmount', ''), legacy=True)
    return services.repair_quote(row)

def supplier_receipt_time(services, row):
    if row['status'] in (-1, 0, 7):
        return ''
    if row['supplier_received_at']:
        return row['supplier_received_at']
    for event in services.json_load(row['logs'], []):
        if event.get('text') in ('维修组登记收件，等待检测', '维修组扫码收件并核对资料', '供应商已确认收件，开始检测', '客服确认其他供应商订单收件，开始处理'):
            return event.get('time', '')
    return ''

def order_public(services, row, role=None, viewer_account='', message_reads=None):
    services.repair_drafts.authorize(row, {'role': role})
    d = dict(row)
    d['deleted'] = bool(d.get('deleted_at'))
    d['pendingTracking'] = row['status'] == -1
    d['mergedInto'] = d.pop('merged_into', '')
    links = services.json_load(d.pop('linked_drafts', '[]'), [])
    if role in ('service', 'admin'):
        d['linkedDrafts'] = links
    d['version'] = services.order_version(row)
    d['repairUnitKind'] = services.order_kind(row)
    d.pop('repair_unit_kind', None)
    if role in ('service', 'admin'):
        d['repairQuote'] = services.repair_quote(row)
        d['repairCost'] = services.repair_cost(row)
    mapping = {'charge_cancelled': 'chargeCancelled', 'supplier_resolution': 'supplierResolution', 'cod_amount': 'codAmount', 'service_flag': 'serviceFlag', 'supplier_model': 'supplierModel', 'urgent': 'urgent', 'urgent_at': 'urgentAt', 'urgent_by': 'urgentBy', 'charge_required': 'chargeRequired', 'repair_revision': 'repairRevision', 'repair_seen_revision': 'repairSeenRevision', 'repair_audit': 'repairAudit', 'repair_note': 'repairNote', 'fee_reconfirm': 'feeReconfirm', 'fee_resume_status': 'feeResumeStatus', 'warranty_status': 'warrantyStatus', 'billing_record': 'billingRecord', 'billing_audit': 'billingAudit', 'customer_charge_amount': 'customerChargeAmount', 'supplier_payment_amount': 'supplierPaymentAmount', 'received_date': 'receivedDate', 'purchase_date': 'purchaseDate', 'tracking_no': 'trackingNo', 'order_no': 'orderNo', 'customer_channel': 'customerChannel', 'customer_id': 'customerId', 'invoice_status': 'invoiceStatus', 'invoice_details': 'invoiceDetails', 'invoice_entity': 'invoiceEntity', 'customer_invoice_company': 'customerInvoiceCompany', 'owner_service': 'ownerService', 'owner_service_account': 'ownerServiceAccount', 'service_private_note': 'servicePrivateNote', 'service_private_notes': 'servicePrivateNotes', 'service_messages': 'serviceMessages', 'human_damage': 'humanDamage', 'damage_fee': 'damageFee', 'damage_note': 'damageNote', 'payment_confirmed': 'paymentConfirmed', 'erp_order_no': 'erpOrderNo', 'return_tracking_no': 'returnTrackingNo', 'created_at': 'createdAt', 'updated_at': 'updatedAt', 'repair_mode': 'repairMode', 'supplier_id': 'supplierId', 'supplier_name': 'supplierName', 'supplier_out_tracking': 'supplierOutTracking', 'supplier_received_at': 'supplierReceivedAt', 'supplier_diagnosis': 'supplierDiagnosis', 'supplier_quote': 'supplierQuote', 'customer_final_fee': 'customerFinalFee', 'charge_company': 'chargeCompany', 'collection_entity': 'collectionEntity', 'payment_method': 'paymentMethod', 'charged_at': 'chargedAt', 'charge_invoice_required': 'chargeInvoiceRequired', 'charge_proof_images': 'chargeProofImages', 'supplier_result': 'supplierResult', 'supplier_return_tracking': 'supplierReturnTracking', 'repair_round': 'repairRound'}
    for old, new in mapping.items():
        d[new] = d.pop(old)
    d['supplierReceivedAt'] = services.supplier_receipt_time(row)
    if d['pendingTracking']:
        d['trackingNo'] = ''
    d['ownerUserId'] = d.pop('owner_service_user_id', None)
    d['customerSourceId'] = d.pop('customer_source_id', '')
    d['inspectionItems'] = services.json_load(d.pop('inspection_items', '[]'), [])
    d['repairPlan'] = d.pop('repair_plan', '')
    d['repairPlanAt'] = d.pop('repair_plan_at', '')
    d.pop('repair_plan_revision', None)
    d['repairAudit'] = services.json_load(d['repairAudit'], [])
    d['videos'] = services.json_load(d.get('videos'), [])
    d['faultDetail'] = d.pop('fault_detail', '')
    d['faultImages'] = services.json_load(d.pop('fault_images', '[]'), [])
    d['faultVideos'] = services.json_load(d.pop('fault_videos', '[]'), [])
    d['repairOutcome'] = {'unrepaired_returned': '未维修，已退回', 'unrepaired_no_return': '未维修，无需寄回'}.get(d.get('supplierResolution'), '')
    d['statusLabel'] = {'unrepaired_returned': '外修不修已退回', 'unrepaired_no_return': '外修不修无需寄回'}.get(d.get('supplierResolution'), '外修已寄出') if d['status'] == 11 else ''
    d['chargeRequired'] = None if d['chargeRequired'] is None else bool(d['chargeRequired'])
    if role in ('repair', 'supplier') and (not (role == 'repair' and d['repairUnitKind'] == 'internal')):
        for key in ('purchaseDate', 'orderNo', 'erpOrderNo'):
            d.pop(key, None)
        for entry in d['repairAudit']:
            for side in ('before', 'after'):
                if isinstance(entry.get(side), dict):
                    for key in ('order_no', 'erp_order_no', 'purchase_date', 'orderNo', 'erpOrderNo', 'purchaseDate'):
                        entry[side].pop(key, None)
    d['invoiceStatus'] = services.invoice_state(d.get('invoiceStatus') or 'pending')
    d['billingRecord'] = services.json_load(d['billingRecord'], {})
    if d['billingRecord']:
        d['billingRecord']['invoiceStatus'] = services.invoice_state(d['billingRecord'].get('invoiceStatus') or d['invoiceStatus'])
    d['billingAudit'] = services.json_load(d['billingAudit'], [])
    if role not in ('service', 'admin'):
        d.pop('billingRecord', None)
        d.pop('billingAudit', None)
    d['humanDamage'] = None if d['humanDamage'] is None else bool(d['humanDamage'])
    d['paymentConfirmed'] = bool(d['paymentConfirmed'])
    d['images'], d['logs'], d['chargeProofImages'], d['servicePrivateNotes'], d['serviceMessages'] = (services.json_load(d['images'], []), services.json_load(d['logs'], []), services.json_load(d['chargeProofImages'], []), services.json_load(d.get('servicePrivateNotes'), []), services.json_load(d.get('serviceMessages'), []))
    if role in ('repair', 'supplier'):
        for entry in d['logs']:
            if str(entry.get('text', '')).startswith('供应商录单时确认修改维修单位：'):
                entry['text'] = '供应商录单时确认修改为当前维修单位，已登记收货，等待检测'
    if message_reads is None:
        with services.db() as conn:
            message_reads = services.order_messages.reads(conn, viewer_account)
    read_state = message_reads.get(d['id'], {})
    d.update(services.order_messages.summary(d['serviceMessages'], role, read_state.get('messages', 0)))
    d.update(services.order_messages.update_summary(role, read_state))
    d['chargeInvoiceRequired'] = bool(d['chargeInvoiceRequired'])
    if role not in ('service', 'admin'):
        d.pop('customerChargeAmount', None)
        d.pop('supplierPaymentAmount', None)
    if role == 'supplier':
        d.pop('customerFinalFee', None)
        d.pop('damageFee', None)
        d.pop('paymentConfirmed', None)
        for log in d['logs']:
            if '客户' in log.get('text', '') and any((word in log.get('text', '') for word in ('费用', '收费', '收款'))):
                log['text'] = '客服已与客户确认，流程可以继续'
    if role != 'service':
        for field in ('customerChannel', 'customerId', 'invoiceStatus', 'invoiceDetails', 'invoiceEntity', 'customerInvoiceCompany', 'chargeCompany', 'collectionEntity', 'paymentMethod', 'chargedAt', 'chargeInvoiceRequired', 'chargeProofImages', 'servicePrivateNote', 'servicePrivateNotes'):
            d.pop(field, None)
    return d
