"""Repair editing rules; preserve current transactions and permissions."""
class EditingOperations:
    def validate_tracking_change(self, conn, oid, value, status):
        if status == 4:
            raise PermissionError('已完结订单不能修改快递单号')
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 100:
            raise ValueError('请填写1至100字的快递单号')
        value = value.strip()
        if value.startswith('_draft:'):
            raise ValueError('请填写实际快递单号')
        if conn.execute('SELECT 1 FROM orders WHERE TRACKING_KEY(tracking_no)=TRACKING_KEY(?) AND id!=?', (value, oid)).fetchone():
            raise ValueError('该快递单号已存在，不能覆盖其他订单')
        old = conn.execute('SELECT tracking_no FROM orders WHERE id=?', (oid,)).fetchone()
        if old and old['tracking_no'] != value:
            conn.execute('UPDATE refunds SET tracking_no=? WHERE tracking_no=?', (value, old['tracking_no']))
        return value

    def prepare_order_update(self, conn, oid, data, user):
        fields = {}
        existing = conn.execute('SELECT tracking_no,status,supplier_id,repair_mode,repair_unit_kind,supplier_result,service_messages,customer_channel,customer_charge_amount,supplier_payment_amount,damage_fee,charged_at FROM orders WHERE id=?', (oid,)).fetchone()
        if not existing:
            raise ValueError('售后单不存在')
        if existing['status'] == 4 and (not (user['role'] == 'service' and (set(data.keys()) <= {'servicePrivateNote', 'servicePrivateNoteEdit', 'logText'} or (data.get('invoiceStatus') == 'issued' and set(data) <= {'invoiceStatus', 'logText'})))):
            raise PermissionError('该售后单已完结，除内部备注外不允许编辑')
        if 'servicePrivateNoteEdit' in data:
            if user['role'] != 'service':
                raise PermissionError('仅客服可以修改自己发布的内部备注')
            if set(data) - {'servicePrivateNoteEdit', 'logText'}:
                raise ValueError('请单独保存内部备注修改')
        if user['role'] in ('repair', 'supplier'):
            if any((k in data for k in ('humanDamage', 'damageFee', 'diagnosis', 'images', 'warrantyStatus', 'chargeRequired', 'paymentConfirmed', 'repairUnitId', 'repairUnitName'))):
                raise ValueError('请通过检测/更正入口提交维修判断')
            if 'status' in data and (existing['status'], data['status']) not in ((0, 1), (2, 3)):
                raise ValueError('当前维修状态不允许此操作')
            if existing['supplier_id'] != user['supplier_id']:
                raise PermissionError('无权操作其他维修单位订单')
        if any((key in data for key in ('faultDetail', 'faultImages', 'faultVideos'))):
            if user['role'] != 'service':
                raise PermissionError('故障详情由客服维护')
            if 'faultVideos' in data:
                fields['fault_videos'] = self.services.order_videos.attach_fault(conn, oid, data['faultVideos'], user)
            if 'faultDetail' in data:
                detail = data['faultDetail']
                if not isinstance(detail, str) or len(detail) > 5000:
                    raise ValueError('故障描述最多5000字')
                fields['fault_detail'] = detail.strip()
            if 'faultImages' in data:
                images = data['faultImages']
                if not isinstance(images, list) or len(images) > 50:
                    raise ValueError('故障图片最多50张')
                cleaned = []
                for image in images:
                    if not isinstance(image, dict) or not self.services.media_attachments.valid(image.get('data')):
                        raise ValueError('故障图片格式不正确/过大')
                    if not isinstance(image.get('name', ''), str) or len(image.get('name', '')) > 255:
                        raise ValueError('故障图片名称过长')
                    cleaned.append({'name': image.get('name', ''), 'data': image['data']})
                fields['fault_images'] = self.services.json.dumps(cleaned, ensure_ascii=False)
        if 'codAmount' in data:
            if user['role'] not in ('service', 'repair', 'supplier', 'admin'):
                raise PermissionError('无权修改到付运费')
            fields['cod_amount'] = self.services.validate_optional_amount(data['codAmount'])
        if 'trackingNo' in data and existing['status'] == -1:
            raise ValueError('请使用补填单号入口')
        if 'trackingNo' in data:
            fields['tracking_no'] = self.validate_tracking_change(conn, oid, data['trackingNo'], existing['status'])
        keys = {'supplierModel': 'supplier_model', 'customer': 'customer', 'phone': 'phone', 'recipientInfo': 'address', 'product': 'product', 'reason': 'reason', 'note': 'note', 'repairUnitId': 'supplier_id', 'repairUnitName': 'supplier_name', 'status': 'status', 'humanDamage': 'human_damage', 'damageFee': 'damage_fee', 'damageNote': 'damage_note', 'diagnosis': 'diagnosis', 'result': 'result', 'paymentConfirmed': 'payment_confirmed'}
        for key, col in [('customerChargeAmount', 'customer_charge_amount'), ('supplierPaymentAmount', 'supplier_payment_amount')]:
            if key in data:
                if user['role'] not in ('service', 'admin'):
                    raise PermissionError('订单金额由客服/管理员维护')
                fields[col] = self.services.validate_optional_amount(data[key], previous=existing[col])
                if key == 'customerChargeAmount':
                    fields['charged_at'] = (self.services.now() if fields[col] != existing[col] or not existing['charged_at'] else existing['charged_at']) if fields[col] != '' else ''
        if 'receivedDate' in data:
            if user['role'] not in ('service', 'admin'):
                raise PermissionError('签收日期由客服/管理员维护')
            fields['received_date'] = self.services.validate_received_date(data['receivedDate'])
        if 'purchaseDate' in data:
            if user['role'] not in ('service', 'admin'):
                raise PermissionError('购买日期由客服/管理员维护')
            fields['purchase_date'] = self.services.validate_purchase_date(data['purchaseDate'])
        if user['role'] == 'admin' and 'ownerServiceAccount' in data:
            requested = str(data['ownerServiceAccount']).strip()
            if requested:
                selected = conn.execute("SELECT id,name,account FROM users WHERE role='service' AND approved=1 AND enabled=1 AND account=?", (requested,)).fetchone()
                if not selected:
                    raise ValueError('归属客服账号不存在/已停用')
                fields['owner_service'], fields['owner_service_account'], fields['owner_service_user_id'] = (selected['name'], selected['account'], selected['id'])
            else:
                fields['owner_service'], fields['owner_service_account'], fields['owner_service_user_id'] = ('', '', None)
        if user['role'] == 'service':
            keys.update({'customerChannel': 'customer_channel', 'customerId': 'customer_id', 'invoiceStatus': 'invoice_status', 'invoiceDetails': 'invoice_details', 'invoiceEntity': 'invoice_entity', 'chargeInvoiceRequired': 'charge_invoice_required', 'customerInvoiceCompany': 'customer_invoice_company'})
            if 'servicePrivateNote' in data:
                note_owner = conn.execute('SELECT owner_service_account,service_private_notes FROM orders WHERE id=?', (oid,)).fetchone()
                if not note_owner:
                    raise ValueError('售后单不存在')
                note = str(data.get('servicePrivateNote', '')).strip()
                if not note:
                    raise ValueError('请输入内部备注内容')
                notes = self.services.json_load(note_owner['service_private_notes'], [])
                notes.append({'text': note, 'time': self.services.now(), 'operator': user['account'], 'authorId': user['id']})
                fields['service_private_note'] = note
                fields['service_private_notes'] = self.services.json.dumps(notes, ensure_ascii=False)
        if 'servicePrivateNoteEdit' in data:
            edit = data['servicePrivateNoteEdit']
            if not isinstance(edit, dict) or type(edit.get('index')) is not int:
                raise ValueError('请选择要修改的内部备注')
            note = edit.get('text')
            if not isinstance(note, str) or not note.strip() or len(note) > 5000:
                raise ValueError('内部备注请填写1至5000字')
            notes = self.services.json_load(conn.execute('SELECT service_private_notes FROM orders WHERE id=?', (oid,)).fetchone()['service_private_notes'], [])
            index = edit['index']
            if index < 0 or index >= len(notes):
                raise ValueError('内部备注不存在，请重新读取')
            original = notes[index]
            own = str(original['authorId']) == str(user['id']) if original.get('authorId') is not None else original.get('operator') == user['account']
            if not own:
                raise PermissionError('只能修改自己发布的内部备注')
            if original.get('text') != note.strip():
                revisions = list(original.get('edits', []))
                revisions.append({'text': original.get('text', ''), 'time': self.services.now(), 'operator': user['account']})
                notes[index] = {**original, 'text': note.strip(), 'editedAt': self.services.now(), 'edits': revisions}
            fields['service_private_notes'] = self.services.json.dumps(notes, ensure_ascii=False)
            fields['service_private_note'] = notes[-1].get('text', '')
        for key, col in keys.items():
            if key in data:
                fields[col] = self.services.validate_optional_amount(data[key], previous=existing[col]) if col == 'damage_fee' else data[key]
        if existing['status'] == 0 and fields.get('status') == 1:
            fields['supplier_received_at'] = self.services.now()
        if 'invoice_status' in fields:
            fields['invoice_status'] = self.services.invoice_state(fields['invoice_status'])
            fields['charge_invoice_required'] = int(fields['invoice_status'] != 'none')
            record = self.services.json_load(conn.execute('SELECT billing_record FROM orders WHERE id=?', (oid,)).fetchone()['billing_record'], {})
            if record:
                record['invoiceStatus'] = fields['invoice_status']
                fields['billing_record'] = self.services.json.dumps(record, ensure_ascii=False)
        if user['role'] == 'service' and 'repairUnitId' in data:
            unit_id = str(data.get('repairUnitId', '')).strip()
            if unit_id not in self.services.master.units():
                raise ValueError('请选择正确的维修单位')
            fields['supplier_id'] = unit_id
            fields['supplier_name'] = self.services.master.units()[unit_id]
            fields['repair_mode'] = 'internal' if self.services.master.unit_kind(unit_id, conn) == 'internal' else 'external'
        if 'serviceMessage' in data:
            message = str(data.get('serviceMessage', '')).strip()
            if not message:
                raise ValueError('请输入与客服沟通的内容')
            messages = self.services.json_load(existing['service_messages'], [])
            messages.append({'operatorId': user['id'], 'text': message, 'time': self.services.now(), 'operator': user['name'], 'account': user['account'], 'role': user['role']})
            fields['service_messages'] = self.services.json.dumps(messages, ensure_ascii=False)
        if user['role'] == 'service' and (self.services.order_kind(existing) if data.get('repairUnitId', existing['supplier_id']) == existing['supplier_id'] else self.services.master.unit_kind(data['repairUnitId'], conn)) != 'other' and (existing['status'] == 9) and str(existing['supplier_result'] or '').strip() and str(data.get('recipientInfo', '')).strip():
            fields['status'] = 10
            data['logText'] = '客服已补录客户地址，供应商可以填写寄回单号'
        if user['role'] == 'repair' and 'images' in data:
            images = data['images']
            if not isinstance(images, list) or len(images) > 50:
                raise ValueError('损坏图片最多上传50张')
            cleaned = []
            for image in images:
                if not isinstance(image, dict) or not self.services.media_attachments.valid(image.get('data')):
                    raise ValueError('损坏图片格式不正确/单张图片过大')
                cleaned.append({'name': str(image.get('name', '损坏图片'))[:100], 'data': image['data']})
            fields['images'] = self.services.json.dumps(cleaned, ensure_ascii=False)
        if user['role'] == 'repair' and data.get('humanDamage') is True:
            if not str(data.get('diagnosis', '')).strip() or str(data.get('damageFee', '')).strip() == '' or (not data.get('images')):
                raise ValueError('人为损坏必须填写检查结果、上传图片并输入建议收费')
        if user['role'] == 'repair' and data.get('humanDamage') is False:
            fields.update({'diagnosis': '', 'damage_fee': '', 'damage_note': '', 'images': '[]'})
        if user['role'] == 'service':
            allowed_units = self.services.json_load(user['allowed_units'], [])
            allowed_channels = self.services.master.user_public(user)['customerChannels']
            if allowed_units and 'supplier_id' in fields and (fields['supplier_id'] != existing['supplier_id']) and (fields['supplier_id'] not in allowed_units):
                raise PermissionError('该客服账号无权选择此维修单位')
            if allowed_channels and 'customer_channel' in fields and (fields['customer_channel'] != existing['customer_channel']) and (fields['customer_channel'] not in allowed_channels):
                raise PermissionError('该客服账号无权选择此客户渠道')
        text = str(data.get('logText') or '资料已更新')
        if 'tracking_no' in fields and fields['tracking_no'] != existing['tracking_no']:
            text += '；快递单号由' + existing['tracking_no'] + '修改为' + fields['tracking_no']
        if any((key in fields for key in ('fault_images', 'fault_detail', 'fault_videos'))):
            text += '；客服更新故障详情' + ('（图片' + str(len(self.services.json.loads(fields['fault_images']))) + '张）' if 'fault_images' in fields else '')
        if 'fault_videos' in fields:
            text += '（视频' + str(len(self.services.json.loads(fields['fault_videos']))) + '个）'
        silent_update = set(data.keys()) <= {'servicePrivateNote', 'servicePrivateNoteEdit', 'serviceMessage', 'logText'} and any((key in data for key in ('servicePrivateNote', 'servicePrivateNoteEdit', 'serviceMessage')))
        return (fields, text, not silent_update)
