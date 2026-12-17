"""Repair billing rules; preserve current transactions and permissions."""
from modules.repair import ownership


class BillingOperations:
    def save_billing(self, oid, data, user):
        if user['role'] != 'service':
            raise PermissionError('仅客服可补录费用与发票')
        invoice_images = None
        if 'invoiceImages' in data:
            invoice_images = self.services.media_attachments.clean(data['invoiceImages'], '发票凭证')
        if 'invoiceType' in data and data['invoiceType'] not in ('', '普票', '专票'):
            raise ValueError('请选择普票/专票')
        images = data.get('proofs', [])
        if not isinstance(images, list) or len(images) > 50:
            raise ValueError('最多上传50张凭证')
        cleaned = []
        for img in images:
            if not isinstance(img, dict) or not self.services.media_attachments.valid(img.get('data')):
                raise ValueError('凭证格式不正确/过大')
            cleaned.append({'name': str(img.get('name', '收款凭证'))[:100], 'data': img['data']})
        with self.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            self.services.concurrency.actor(conn, user)
            row = conn.execute('SELECT * FROM orders WHERE id=?', (oid,)).fetchone()
            if not row:
                raise ValueError('订单不存在')
            self.check_order_version(row)
            self.services.repair_drafts.authorize(row, user, write=True)
            if data.get('authorize') is True:
                self.services.service_modules.require(user, ('repair',))
            if data.get('authorize') is True and data.get('revision') != row['repair_revision']:
                raise ValueError('维修报价已更新，请重新打开确认')
            amount = self.services.validate_optional_amount(data.get('customerAmount', ''), previous=row['customer_charge_amount'])
            supplier = self.services.validate_optional_amount(data['supplierAmount'], previous=self.services.repair_cost(row)) if 'supplierAmount' in data else self.services.repair_cost(row)
            method = data.get('method', '')
            number = str(data.get('reference', '')).strip()
            method = {'微信支付': '微信／支付宝支付', '支付宝支付': '微信／支付宝支付', '支付宝': '微信／支付宝支付', '对公收款': '对公支付'}.get(method, method)
            if method not in ('', '线上支付', '微信／支付宝支付', '对公支付'):
                raise ValueError('请选择有效收款方式')
            company = str(data.get('company', '')).strip()
            payer = ''
            old_record = self.services.json_load(row['billing_record'], {})
            previous_company = old_record.get('company') or row['collection_entity']
            if method in ('', '线上支付', '微信／支付宝支付'):
                company = ''
            else:
                if not company:
                    raise ValueError('请选择我司收款主体')
                self.services.master.billing_entity(conn, company, previous_company, user)
            if method in ('对公支付', '微信／支付宝支付'):
                number = ''
                if method == '微信／支付宝支付' and (not cleaned):
                    raise ValueError('请上传收款凭证')
            else:
                payer = ''
                if method and (not number) and (not cleaned):
                    raise ValueError('单号和凭证至少提供一项')
            scan_payment = data.get('scanPayment', old_record.get('scanPayment') or '否') if method == '对公支付' else ''
            if method == '对公支付' and scan_payment not in ('是', '否'):
                raise ValueError('请选择是否扫码支付')
            invoice = self.services.invoice_state(data.get('invoiceStatus', 'pending'))
            invoice_entity = str(data.get('invoiceEntity', '')).strip()
            previous_invoice = self.services.json_load(row['billing_record'], {}).get('invoiceEntity') or row['invoice_entity']
            if invoice_entity:
                self.services.master.billing_entity(conn, invoice_entity, previous_invoice, user)
            record = {'customerAmount': amount, 'supplierAmount': supplier, 'method': method, 'reference': number, 'company': company, 'scanPayment': scan_payment, 'payer': payer, 'proofs': cleaned, 'invoiceStatus': invoice, 'invoiceEntity': str(data.get('invoiceEntity', '')).strip(), 'invoiceDetails': str(data.get('invoiceDetails', '')).strip()}
            old_record = self.services.json_load(row['billing_record'], {})
            plan = data.get('repairPlan', old_record.get('repairPlanDraft', row['repair_plan'] or ''))
            if not isinstance(plan, str) or len(plan) > 5000:
                raise ValueError('维修方案最多5000字')
            if data.get('authorize') is not True:
                if 'repairPlan' in data:
                    record['repairPlanDraft'] = plan.strip()
                elif 'repairPlanDraft' in old_record:
                    record['repairPlanDraft'] = old_record['repairPlanDraft']
            if self.services.order_kind(row) != 'other':
                record['supplierAmountManual'] = supplier != self.services.repair_quote(row) or (old_record.get('supplierAmountManual') is True and supplier == old_record.get('supplierAmount'))
            record['invoiceType'] = data.get('invoiceType', old_record.get('invoiceType', ''))
            record['invoiceImages'] = invoice_images if invoice_images is not None else old_record.get('invoiceImages', [])
            if method == '线上支付':
                record['shopName'] = str(data['shopName']).strip()[:200] if 'shopName' in data else old_record.get('shopName', row['customer_channel'])
            if company:
                record['companyId'] = self.services.master.billing_entity(conn, company, previous_company, user) or old_record.get('companyId', '')
            if invoice_entity:
                record['invoiceEntityId'] = self.services.master.billing_entity(conn, invoice_entity, previous_invoice, user) or old_record.get('invoiceEntityId', '')
            before = self.services.json_load(row['billing_record'], {})
            if not before:
                before = {'customerAmount': row['customer_final_fee'] or row['customer_charge_amount'], 'supplierAmount': row['supplier_payment_amount'], 'method': row['payment_method'], 'proofs': self.services.json_load(row['charge_proof_images'], []), 'invoiceStatus': row['invoice_status'], 'invoiceEntity': row['invoice_entity'], 'invoiceDetails': row['invoice_details']}
            if 'repairQuote' in before:
                record['repairQuote'] = before['repairQuote']
            audit = self.services.json_load(row['billing_audit'], [])
            tm = self.services.now()
            audit.append({'time': tm, 'operator': user['name'], 'account': user['account'], 'before': before, 'after': record})
            status = row['status']
            if data.get('authorize') is True:
                if status not in (6, 9) or (status == 9 and row['supplier_result'] and (not row['fee_reconfirm'])):
                    raise ValueError('当前订单不是待收费确认状态')
                status = row['fee_resume_status'] if row['fee_resume_status'] >= 0 else 2 if status == 6 else 10
            billing_fields = {
                'status': status, 'payment_confirmed': 1, 'customer_charge_amount': amount,
                'supplier_payment_amount': supplier, 'customer_final_fee': amount,
                'payment_method': method, 'collection_entity': company, 'charge_company': company,
                'invoice_status': invoice, 'invoice_entity': record['invoiceEntity'],
                'invoice_details': record['invoiceDetails'], 'charge_invoice_required': int(invoice != 'none'),
            }
            handled = record != old_record or ownership.changed(row, billing_fields) or cleaned != self.services.json_load(row['charge_proof_images'], [])
            owner = ownership.owner_fields(user) if handled else {key: row[key] for key in ownership.OWNER_KEYS}
            logs = self.services.json_load(row['logs'], [])
            logs.append({'status': status, 'time': tm, 'operator': user['name'], **ownership.audit(user, 'handled' if handled else 'unchanged'), 'text': '客服完善费用与发票' + ('并确认继续维修' if data.get('authorize') is True else '')})
            conn.execute('UPDATE orders SET owner_service=?,owner_service_account=?,owner_service_user_id=?,billing_record=?,billing_audit=?,customer_charge_amount=?,supplier_payment_amount=?,customer_final_fee=?,payment_method=?,collection_entity=?,charge_company=?,charge_proof_images=?,invoice_status=?,invoice_entity=?,invoice_details=?,charge_invoice_required=?,charged_at=?,payment_confirmed=1,status=?,logs=?,updated_at=? WHERE id=?', (*owner.values(), self.services.json.dumps(record, ensure_ascii=False), self.services.json.dumps(audit, ensure_ascii=False), amount, supplier, amount, method, company, company, self.services.json.dumps(cleaned, ensure_ascii=False), invoice, record['invoiceEntity'], record['invoiceDetails'], int(invoice != 'none'), (tm if amount != row['customer_charge_amount'] or not row['charged_at'] else row['charged_at']) if amount != '' else '', status, self.services.json.dumps(logs, ensure_ascii=False), tm, oid))
            if data.get('authorize') is True:
                conn.execute('UPDATE orders SET fee_reconfirm=0,fee_resume_status=-1,repair_plan=?,repair_plan_at=?,repair_plan_revision=repair_plan_revision+1 WHERE id=?', (plan.strip(), tm, oid))
            result = conn.execute('SELECT * FROM orders WHERE id=?', (oid,)).fetchone()
            self.services.order_messages.record_update(conn, row, result, user)
        return self.send_json({'ok': True, 'data': self.services.order_public(result, user['role'], user['account'])})

    def validate_charge(self, data):
        amount = str(data.get('actualCharge', '')).strip()
        company = str(data.get('collectionEntity', data.get('chargeCompany', ''))).strip()
        method = str(data.get('paymentMethod', '')).strip()
        invoice = data.get('invoiceRequired')
        try:
            amount = self.services.numeric_values.amount(amount)
            if amount == '':
                raise ValueError()
        except Exception:
            raise ValueError('实际收费金额须为非负整数')
        with self.services.db() as conn:
            configured = self.services.json_load((conn.execute("SELECT value FROM system_settings WHERE key='payment_methods'").fetchone() or {'value': '[]'})['value'], [])
        if method and method not in configured:
            raise ValueError('请选择管理员配置的收款方式')
        if invoice not in (True, False):
            invoice = False
        customer_invoice_company = str(data.get('customerInvoiceCompany', '')).strip()
        invoice_entity = str(data.get('invoiceEntity', '')).strip()
        images = data.get('chargeProofImages') or []
        if not isinstance(images, list) or len(images) > 50:
            raise ValueError('收费凭证最多上传50张')
        cleaned = []
        for image in images:
            image_data = str(image.get('data', '')) if isinstance(image, dict) else ''
            if not self.services.media_attachments.valid(image_data):
                raise ValueError('收费凭证图片格式不正确/单张图片过大')
            cleaned.append({'name': str(image.get('name', '收费凭证'))[:100], 'data': image_data})
        result = {'customer_final_fee': amount, 'customer_charge_amount': amount, 'charge_company': company, 'collection_entity': company, 'payment_method': method, 'charged_at': self.services.now(), 'charge_invoice_required': 1 if invoice else 0, 'charge_proof_images': self.services.json.dumps(cleaned, ensure_ascii=False), 'customer_invoice_company': customer_invoice_company, 'invoice_entity': invoice_entity, 'invoice_status': 'pending' if invoice else 'none'}
        recipient = str(data.get('recipientInfo', '')).strip()
        if recipient:
            result['address'] = recipient
        return result
