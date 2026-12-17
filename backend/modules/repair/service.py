"""Repair workflow orchestration and shared transaction operations."""
from modules.repair import ownership
from modules.repair.intake import IntakeOperations
from modules.repair.billing import BillingOperations
from modules.repair.editing import EditingOperations

class OrderServiceMixin(IntakeOperations, BillingOperations, EditingOperations):
    def order_change(self, conn, row, user, fields, text, repair=False):
        if fields.get('status', row['status']) == 4:
            fields = {**fields, 'service_flag': '', 'urgent': 0, 'urgent_at': '', 'urgent_by': ''}
        if 'cod_amount' in fields and fields['cod_amount'] != row['cod_amount']:
            text += '；到付运费由' + ('¥' + row['cod_amount'] if row['cod_amount'] != '' else '未填写') + '改为' + ('¥' + fields['cod_amount'] if fields['cod_amount'] != '' else '未填写')
        tm = self.services.now()
        logs = self.services.json_load(row['logs'], [])
        if row['status'] in (0, 7) and fields.get('status') in (1, 2, 8) and (not row['supplier_received_at']):
            fields = {**fields, 'supplier_received_at': tm}
        decision = ownership.handle(row, fields, user)
        logs.append({'status': fields.get('status', row['status']), 'time': tm, 'operator': user['name'], **ownership.audit(user, decision), 'text': text})
        if repair:
            audit = self.services.json_load(row['repair_audit'], [])
            audit.append({'revision': row['repair_revision'] + 1, 'time': tm, 'operator': user['name'], 'account': user['account'], 'before': {key: row[key] for key in fields}, 'after': dict(fields)})
            fields = {**fields, 'repair_revision': row['repair_revision'] + 1, 'repair_audit': self.services.json.dumps(audit, ensure_ascii=False)}
        fields = {**fields, 'logs': self.services.json.dumps(logs, ensure_ascii=False), 'updated_at': tm}
        conn.execute('UPDATE orders SET ' + ','.join((key + '=?' for key in fields)) + ' WHERE id=?', (*fields.values(), row['id']))
        result = conn.execute('SELECT * FROM orders WHERE id=?', (row['id'],)).fetchone()
        self.services.order_messages.record_update(conn, row, result, user)
        return result

    def order_operation(self, oid, data, user, operation):
        if user['role'] != 'service':
            raise PermissionError('仅客服可以操作')
        ack_only = operation == 'repair-seen' and data.get('ackOnly') is True
        columns = 'id,row_revision,repair_revision,repair_seen_revision' if ack_only else '*'
        with self.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            self.services.concurrency.actor(conn, user)
            row = conn.execute(f'SELECT {columns} FROM orders WHERE id=?', (oid,)).fetchone()
            if not row:
                raise ValueError('订单不存在')
            if operation != 'repair-seen':
                self.check_order_version(row)
            if operation == 'flag':
                flag = data.get('flag')
                if flag not in ('', 'red', 'yellow', 'green', 'purple'):
                    raise ValueError('标记颜色不正确')
                if row['deleted_at'] or row['merged_into'] or row['status'] == 4:
                    raise ValueError('该订单只读，不能修改标记')
                labels = {'red': '红旗', 'yellow': '黄旗', 'green': '绿旗', 'purple': '紫旗', '': '取消标记'}
                row = self.order_change(conn, row, user, {'service_flag': flag}, '客服标记：' + labels[flag])
            elif operation == 'urgent':
                if type(data.get('urgent')) is not bool:
                    raise ValueError('加急状态不正确')
                if data['urgent'] and row['status'] == 4:
                    raise ValueError('已完结订单不能加急置顶')
                fields = {'urgent': int(data['urgent']), 'urgent_at': self.services.now() if data['urgent'] else '', 'urgent_by': user['name']}
                row = self.order_change(conn, row, user, fields, '客服加急置顶' if data['urgent'] else '客服取消加急')
            elif operation == 'repair-seen':
                revision = data.get('revision')
                if type(revision) is not int or not 0 <= revision <= row['repair_revision']:
                    raise ValueError('更新版本不正确，请刷新')
                conn.execute('UPDATE orders SET repair_seen_revision=CASE WHEN repair_seen_revision>? THEN repair_seen_revision ELSE ? END WHERE id=?', (revision, revision, oid))
                row = conn.execute(f'SELECT {columns} FROM orders WHERE id=?', (oid,)).fetchone()
            elif operation == 'confirm-repair-change':
                if not row['fee_reconfirm']:
                    raise ValueError('当前没有待确认的报价更改')
                if data.get('revision') != row['repair_revision']:
                    raise ValueError('维修信息已再次更新，请重新查看并确认')
                status = row['status']
                if status not in (4, 11):
                    status = row['fee_resume_status'] if row['fee_resume_status'] >= 0 else 10 if row['repair_mode'] == 'external' else 2
                plan = data.get('repairPlan', '')
                if not isinstance(plan, str) or len(plan) > 5000:
                    raise ValueError('维修方案最多5000字')
                record = self.services.json_load(row['billing_record'], {})
                record.pop('repairPlanDraft', None)
                row = self.order_change(conn, row, user, {'status': status, 'fee_reconfirm': 0, 'fee_resume_status': -1, 'repair_plan': plan.strip(), 'repair_plan_at': self.services.now(), 'repair_plan_revision': row['repair_plan_revision'] + 1, 'billing_record': self.services.json.dumps(record, ensure_ascii=False)}, '客服已确认最新收费判断及报价，原实际收款记录保留')
            elif operation == 'other-progress':
                if self.services.order_kind(row) != 'other':
                    raise ValueError('仅其他供应商订单由客服独立推进')
                for key in ('customer_charge_amount', 'supplier_payment_amount'):
                    self.services.validate_optional_amount(row[key], legacy=True)
                transitions = {'receive': (0, 2, '客服确认其他供应商订单收件，开始处理'), 'ready': (2, 3, '客服确认其他供应商订单处理完成，等待发货')}
                transition = transitions.get(data.get('action'))
                if not transition or row['status'] != transition[0]:
                    raise ValueError('订单进度已变化，请按当前阶段操作')
                row = self.order_change(conn, row, user, {'status': transition[1]}, transition[2])
            elif operation == 'dispatch':
                if row['status'] not in (3, 11):
                    raise ValueError('当前订单不在待发货／待完结阶段')
                if row['fee_reconfirm']:
                    raise ValueError('请先确认维修方的费用更改')
                if not str(row['address'] or '').strip():
                    raise ValueError('请先补录客户寄回地址')
                fields = {'status': 4}
                if 'trackingNo' in data:
                    tracking = str(data['trackingNo']).strip()
                    if not tracking or len(tracking) > 100:
                        raise ValueError('请输入有效发货单号')
                    fields['return_tracking_no'] = tracking
                row = self.order_change(conn, row, user, fields, '客服确认发货并完结' + ('，已记录发货单号' if 'trackingNo' in data else '，跳过填写单号'))
            else:
                raise ValueError('操作不存在')
        if ack_only:
            return self.send_json({'ok': True, 'data': {'id': row['id'], 'version': self.services.concurrency.version(row), 'repairRevision': row['repair_revision'], 'repairSeenRevision': row['repair_seen_revision']}})
        return self.send_json({'ok': True, 'data': self.services.order_public(row, user['role'], user['account'])})

    def submit_inspection(self, oid, data, user, correction=False):
        if user['role'] not in ('repair', 'supplier'):
            raise PermissionError('仅维修单位可提交')
        with self.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            self.services.concurrency.actor(conn, user)
            row = conn.execute('SELECT * FROM orders WHERE id=?', (oid,)).fetchone()
            if not row or row['supplier_id'] != user['supplier_id'] or self.services.order_kind(row) == 'other':
                raise PermissionError('无权处理此工单')
            self.check_order_version(row)
            if correction and data.get('revision') != row['repair_revision']:
                raise ValueError('订单已被其他人更新，请重新打开后修改')
            if not correction and row['status'] not in (1, 8):
                raise ValueError('当前订单不在检测阶段')
            fields = {}
            text = '维修人员更正资料' if correction else '维修人员提交检测'
            if 'videos' in data:
                fields['videos'] = self.services.order_videos.attach(conn, oid, data['videos'], user)
            inspection = not correction or any((k in data for k in ('chargeRequired', 'quote', 'diagnosis', 'inspectionItems', 'images')))
            if inspection:
                charge = data.get('chargeRequired')
                if type(charge) is not bool:
                    raise ValueError('请选择收费/不收费')
                items = data.get('inspectionItems')
                if items is not None:
                    if not isinstance(items, list) or not 1 <= len(items) <= 50 or any((not isinstance(x, str) or not x.strip() or len(x) > 5000 for x in items)):
                        raise ValueError('请填写每项检测说明，最多50项，每项最多5000字')
                    items = [x.strip() for x in items]
                    diagnosis = '\n\n'.join((f'{i + 1}. {text}' for i, text in enumerate(items))) if len(items) > 1 else items[0]
                else:
                    diagnosis = str(data.get('diagnosis', '')).strip()
                    items = [diagnosis] if diagnosis else []
                fields['inspection_items'] = self.services.json.dumps(items, ensure_ascii=False)
                if not diagnosis:
                    raise ValueError('请填写检测说明')
                quote = self.services.validate_optional_amount(data.get('quote', ''), previous=self.services.repair_quote(row) if correction else None) if charge else ''
                if charge and quote == '':
                    raise ValueError('请填写维修报价，允许填0')
                images = data.get('images', [])
                if not isinstance(images, list) or len(images) > 50:
                    raise ValueError('照片最多50张')
                cleaned = []
                for img in images:
                    if not isinstance(img, dict) or not self.services.media_attachments.valid(img.get('data')):
                        raise ValueError('照片格式不正确/过大')
                    cleaned.append({'name': str(img.get('name', '检测照片'))[:100], 'data': img['data']})
                external = row['repair_mode'] == 'external'
                normal = 10 if external else 2
                pending = 9 if external else 6
                old_charge = bool(row['charge_required']) if row['charge_required'] is not None else row['status'] in (6, 9) and (not row['supplier_result']) or bool(row['human_damage']) or row['warranty_status'] == 'out'
                old_quote = self.services.validate_optional_amount(row['supplier_quote'] if external else row['damage_fee'], legacy=True)
                changed = old_charge != charge or (charge and old_quote != quote)
                fields.update(charge_required=int(charge), diagnosis=diagnosis, damage_note=diagnosis, damage_fee=quote, images=self.services.json.dumps(cleaned, ensure_ascii=False))
                if external:
                    fields.update(supplier_diagnosis=diagnosis, supplier_quote=quote)
                text += '；收费，维修报价 ¥' + quote if charge else '；不收费'
                if not correction:
                    fields['status'] = pending if charge else normal
                elif changed and old_charge and (not charge):
                    fields.update(charge_cancelled=1, fee_reconfirm=0, fee_resume_status=-1)
                    if row['status'] not in (4, 11):
                        fields['status'] = normal
                    text += '；取消收费，无需客服确认报价'
                elif changed:
                    if charge:
                        fields.update(charge_cancelled=0, supplier_resolution='')
                    shipped = row['status'] in (4, 11)
                    confirmed = bool(row['payment_confirmed']) or bool(row['fee_reconfirm'])
                    if shipped or confirmed:
                        fields['fee_reconfirm'] = 1
                        if not shipped:
                            fields['fee_resume_status'] = row['fee_resume_status'] if row['fee_resume_status'] >= 0 else row['status'] if row['status'] not in (6, 9) or row['supplier_result'] else normal
                            fields['status'] = pending
                        text += '；请客服重新确认，实际收款记录不变'
                    else:
                        if charge and row['status'] not in (1, 8, 6, 9):
                            fields['fee_resume_status'] = row['status']
                        if not charge and row['fee_resume_status'] >= 0:
                            fields['fee_resume_status'] = -1
                        fields['status'] = pending if charge else (row['fee_resume_status'] if row['fee_resume_status'] >= 0 else normal) if row['status'] in (1, 8, 6, 9) else row['status']
            if 'supplierModel' in data:
                fields['supplier_model'] = str(data['supplierModel'] or '').strip()
            if correction:
                if 'result' in data:
                    fields['supplier_result' if user['role'] == 'supplier' else 'result'] = str(data['result']).strip()
                if 'serviceMessage' in data:
                    message = str(data['serviceMessage']).strip()
                    fields['repair_note'] = message
                    if message and message != str(row['repair_note'] or '').strip():
                        messages = self.services.json_load(row['service_messages'], [])
                        messages.append({'text': message, 'time': self.services.now(), 'operator': user['name'], 'account': user['account'], 'role': user['role'], 'correction': True})
                        fields['service_messages'] = self.services.json.dumps(messages, ensure_ascii=False)
                if 'trackingNo' in data:
                    fields['tracking_no'] = self.validate_tracking_change(conn, oid, data['trackingNo'], row['status'])
                if row['source'] == 'repair':
                    for key, col in [('product', 'product')]:
                        if key in data:
                            value = str(data[key]).strip()
                            if col == 'tracking_no' and (not value):
                                raise ValueError('订单号不能为空')
                            if col == 'tracking_no' and conn.execute('SELECT 1 FROM orders WHERE TRACKING_KEY(tracking_no)=TRACKING_KEY(?) AND id!=?', (value, oid)).fetchone():
                                raise ValueError('该单号已存在，不能覆盖其他订单')
                            fields[col] = value
                if not fields:
                    raise ValueError('没有可更正的内容')
            row = self.order_change(conn, row, user, fields, text, repair=True)
        return self.send_json({'ok': True, 'data': self.services.order_public(row, user['role'], user['account'])})

    def action_update(self, oid, user, fields, text, roles=None, record_log=True, prepare=None):
        if roles and user['role'] not in roles:
            raise PermissionError('当前账号无权执行该操作')
        with self.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            self.services.concurrency.actor(conn, user)
            row = conn.execute('SELECT * FROM orders WHERE id=?', (oid,)).fetchone()
            if not row:
                raise ValueError('售后单不存在')
            self.check_order_version(row)
            self.services.repair_drafts.authorize(row, user, True)
            if row['status'] == -1 and (not prepare):
                raise ValueError('请先补填快递单号')
            if prepare:
                fields, text, record_log = prepare(conn)
                if row['status'] == -1 and ('status' in fields or 'tracking_no' in fields):
                    raise ValueError('请使用补填单号入口')
            if user['role'] in ('repair', 'supplier') and row['supplier_id'] != user['supplier_id']:
                raise PermissionError('工单已调整维修单位，请重新读取')
            operation = self.route().rsplit('/', 1)[-1]
            expected_status = {'supplier-receive': 7, 'supplier-complete': 10, 'supplier-ready': 10, 'complete-external': 11}
            if operation in expected_status and row['status'] != expected_status[operation]:
                raise self.services.OrderConflict('工单进度已变化，请重新核对')
            if operation in ('confirm-payment', 'approve-external', 'ship', 'complete-external') and row['fee_reconfirm']:
                raise self.services.OrderConflict('维修报价已变更，请先确认最新信息')
            if operation == 'supplier-complete' and fields.get('supplier_resolution'):
                if not row['charge_cancelled'] or row['charge_required'] != 0 or row['repair_mode'] != 'external':
                    raise ValueError('仅收费改为不收费的外修订单可选择不修处理')
            if operation in ('ship', 'supplier-complete') and fields.get('supplier_resolution') != 'unrepaired_no_return' and (not str(row['address'] or '').strip()):
                raise ValueError('寄出前请先补录客户寄回地址')
            for key in ('collection_entity', 'charge_company', 'invoice_entity'):
                if key in fields:
                    self.services.master.check_company_access(conn, user, str(fields[key]).strip(), row[key])
            if 'supplier_id' in fields:
                if self.services.master.unit_kind(fields['supplier_id'], conn) == 'other' and self.services.order_kind(row) != 'other' and (user['role'] != 'service'):
                    raise ValueError('其他供应商请由客服登记金额并处理')
                fields['supplier_name'] = self.services.master.validate_unit(conn, fields['supplier_id'], row['supplier_id'])
                fields['repair_unit_kind'] = self.services.order_kind(row) if fields['supplier_id'] == row['supplier_id'] else self.services.master.unit_kind(fields['supplier_id'], conn)
                if operation == 'assign-supplier' and fields['repair_unit_kind'] != 'supplier':
                    raise ValueError('请选择外部维修单位')
                fields['repair_mode'] = 'internal' if fields['repair_unit_kind'] == 'internal' else 'external'
            target_unit = fields.get('supplier_id', row['supplier_id'])
            if fields.get('repair_unit_kind', self.services.order_kind(row)) == 'other':
                if 'status' in fields:
                    raise ValueError('请使用客服进度按钮推进，发货时确认是否填写单号')
                for key in ('customer_charge_amount', 'supplier_payment_amount'):
                    self.services.validate_optional_amount(fields.get(key, row[key]), previous=row[key])
                if self.services.order_kind(row) != 'other':
                    fields['status'] = 0 if row['status'] in (0, 7) else 3 if row['status'] in (3, 11) else 2
                    fields['fee_reconfirm'] = 0
                    fields['fee_resume_status'] = -1
                    text = '客服改为其他供应商，由客服独立跟进处理'
            elif self.services.order_kind(row) == 'other' and target_unit != row['supplier_id']:
                if row['status'] == 4:
                    raise ValueError('已完结订单不能重新分配维修单位')
                fields['status'] = 0
                fields['fee_reconfirm'] = 0
                fields['fee_resume_status'] = -1
                text = '客服将其他供应商订单转交指定维修单位，重新等待收件'
            if user['role'] == 'service' and 'customer_channel' in fields:
                fields['customer_source_id'] = self.services.master.validate_source(conn, user, fields['customer_channel'], row)
            if user['role'] == 'service':
                if row['status'] == 4 and (not (set(fields).issubset({'service_private_note', 'service_private_notes'}) or (fields.get('invoice_status') == 'issued' and set(fields) <= {'invoice_status', 'charge_invoice_required', 'billing_record'}))):
                    raise PermissionError('该售后单已完结，除内部备注外不允许编辑')
            if user['role'] in ('repair', 'supplier'):
                if row['fee_reconfirm'] and 'status' in fields:
                    raise ValueError('请等待客服确认最新收费判断')
                if 'service_messages' in fields:
                    latest = self.services.json_load(fields['service_messages'], [])
                    if latest:
                        fields['repair_note'] = latest[-1]['text']
                audit = self.services.json_load(row['repair_audit'], [])
                audit.append({'revision': row['repair_revision'] + 1, 'time': self.services.now(), 'operator': user['name'], 'account': user['account'], 'before': {k: row[k] for k in fields}, 'after': dict(fields)})
                fields = {**fields, 'repair_revision': row['repair_revision'] + 1, 'repair_audit': self.services.json.dumps(audit, ensure_ascii=False)}
            if row['status'] == -1:
                fields['status'] = -1
            if fields.get('status', row['status']) == 4:
                fields = {**fields, 'service_flag': '', 'urgent': 0, 'urgent_at': '', 'urgent_by': ''}
            if 'cod_amount' in fields and fields['cod_amount'] != row['cod_amount']:
                text += '；到付运费由' + ('¥' + row['cod_amount'] if row['cod_amount'] != '' else '未填写') + '改为' + ('¥' + fields['cod_amount'] if fields['cod_amount'] != '' else '未填写')
            logs = self.services.json_load(row['logs'], [])
            tm = self.services.now()
            decision = ownership.handle(row, fields, user)
            if operation == 'record-charge' and decision == 'unchanged' and row['charged_at']:
                fields['charged_at'] = row['charged_at']
            if record_log:
                logs.append({'status': fields.get('status', row['status']), 'text': text, 'time': tm, 'operator': user['name'], **ownership.audit(user, decision)})
            fields = {**fields, 'logs': self.services.json.dumps(logs, ensure_ascii=False), 'updated_at': tm}
            sets = ','.join((f'{k}=?' for k in fields))
            conn.execute(f'UPDATE orders SET {sets} WHERE id=?', (*fields.values(), oid))
            result = conn.execute('SELECT * FROM orders WHERE id=?', (oid,)).fetchone()
            if user['role'] == 'service' and any((row[k] != result[k] for k in self.services.repair_customers.FIELDS)):
                self.services.repair_customers.save(conn, result)
            self.services.order_messages.record_update(conn, row, result, user)
            row = result
        self.send_json({'ok': True, 'data': self.services.order_public(row, user['role'], user['account'])})
