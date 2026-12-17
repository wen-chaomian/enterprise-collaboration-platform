"""Repair intake rules; preserve current transactions and permissions."""
from modules.repair import ownership


class IntakeOperations:
    def intake_transfer_check(self, row, user):
        if user['role'] != 'supplier':
            raise PermissionError('仅供应商可以确认修改维修单位')
        if not row or row['deleted_at'] or row['merged_into'] or (row['status'] not in (0, 7)):
            raise ValueError('仅待收件且尚未开始维修的订单可以修改维修单位')
        if row['supplier_received_at'] or any((row[k] for k in ('diagnosis', 'supplier_diagnosis', 'repair_plan', 'result', 'supplier_result', 'repair_round'))):
            raise ValueError('该订单已有收件或维修记录，不能通过录单修改维修单位')
        if row['supplier_id'] == user['supplier_id']:
            raise ValueError('维修单位已一致，请重新查询订单')
        with self.services.db() as conn:
            name = self.services.master.validate_unit(conn, user['supplier_id'])
            if self.services.master.unit_kind(user['supplier_id'], conn) != 'supplier':
                raise PermissionError('当前账号未绑定有效供应商维修单位')
        return name

    def intake_transfer(self, data, user):
        if data.get('confirm') is not True:
            raise ValueError('请先确认修改维修单位并收货')
        with self.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            self.services.concurrency.actor(conn, user)
            row = self.services.tracking_numbers.find_order(conn, str(data.get('trackingNo', '')).strip())
            name = self.intake_transfer_check(row, user)
            self.check_order_version(row)
            fields = {'supplier_id': user['supplier_id'], 'supplier_name': name, 'repair_mode': 'external', 'repair_unit_kind': 'supplier', 'status': 8, 'supplier_received_at': self.services.now()}
            if data.get('codAmount') not in ('', None):
                fields['cod_amount'] = self.services.validate_optional_amount(data['codAmount'])
            message = str(data.get('serviceMessage', '')).strip()
            if message:
                messages = self.services.json_load(row['service_messages'], [])
                messages.append({'text': message, 'time': self.services.now(), 'operator': user['name'], 'account': user['account'], 'role': user['role']})
                fields['service_messages'] = self.services.json.dumps(messages, ensure_ascii=False)
            row = self.order_change(conn, row, user, fields, '供应商录单时确认修改维修单位：由「' + row['supplier_name'] + '」改为「' + name + '」，已登记收货，等待检测')
            result = self.services.order_public(row, user['role'], user['account'])
        return self.send_json({'ok': True, 'data': result})

    def create_order(self, data, user):
        tracking = str(data.get('trackingNo', '')).strip()
        product = str(data.get('product') or '').strip()
        draft = data.get('pendingTracking') is True
        if draft and user['role'] != 'service':
            raise PermissionError('仅客服可以无单号预登记')
        if tracking.startswith('_draft:'):
            raise ValueError('请填写实际快递单号')
        if draft:
            if tracking:
                raise ValueError('已填写单号请正常建单')
            tracking = '_draft:' + self.services.secrets.token_hex(16)
        elif not tracking:
            raise ValueError('请填写快递单号')
        with self.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            self.services.concurrency.actor(conn, user)
            request_key = getattr(self, 'headers', {}).get('Idempotency-Key', '')
            replay_id = self.services.concurrency.replay(conn, user, request_key, '/api/orders', data)
            if replay_id:
                raise self.services.concurrency.Replayed(self.services.order_public(self.services.concurrency.replay_row(conn, 'orders', replay_id), user['role'], user['account']))
            existing = self.services.tracking_numbers.find_order(conn, tracking)
            if existing:
                self.services.repair_drafts.authorize(existing, user)
            if existing and user['role'] in ('repair', 'supplier') and (existing['supplier_id'] != user['supplier_id']):
                raise PermissionError('无权查看其他维修单位订单')
            if existing and any((data.get(key) for key in ('faultDetail', 'faultImages', 'faultVideos'))):
                raise ValueError('该快递单号已存在，故障详情尚未保存，请查看原工单')
            if existing:
                raise self.services.concurrency.Replayed(self.services.order_public(existing, user['role'], user['account']), existing=True)
            purchase_date = self.services.validate_purchase_date(data.get('purchaseDate', ''))
            cod_amount = self.services.validate_optional_amount(data.get('codAmount', ''))
            received_date = self.services.validate_received_date(data.get('receivedDate', ''))
            if user['role'] not in ('service', 'admin') and any((k in data for k in ('customerChargeAmount', 'supplierPaymentAmount'))):
                raise PermissionError('订单金额由客服/管理员维护')
            customer_amount = self.services.validate_optional_amount(data.get('customerChargeAmount', ''))
            supplier_amount = self.services.validate_optional_amount(data.get('supplierPaymentAmount', ''))
            oid = self.services.make_id('AS')
            tm = self.services.now()
            status = 0 if user['role'] == 'service' else 1
            if user['role'] == 'service':
                owner, owner_account = (user['name'], user['account'])
            else:
                requested = str(data.get('ownerServiceAccount', data.get('ownerService', ''))).strip()
                if requested:
                    selected = conn.execute("SELECT name,account FROM users WHERE role='service' AND approved=1 AND enabled=1 AND (account=? OR name=?)", (requested, requested)).fetchone()
                    if not selected:
                        raise ValueError('归属客服选择不正确')
                    owner, owner_account = (selected['name'], selected['account'])
                else:
                    owner, owner_account = ('', '')
            unit_id = str(data.get('repairUnitId', '')) if user['role'] == 'service' else user['supplier_id'] or 'INTERNAL'
            if unit_id not in self.services.master.units(conn):
                raise ValueError('请选择维修单位')
            unit_kind = self.services.master.unit_kind(unit_id, conn)
            if user['role'] == 'service':
                allowed_units = self.services.json_load(user['allowed_units'], [])
                allowed_channels = self.services.master.user_public(user)['customerChannels']
                channel = str(data.get('customerChannel', '')).strip()
                if allowed_units and unit_id not in allowed_units:
                    raise PermissionError('该客服账号无权选择此维修单位')
                if allowed_channels and channel and (channel not in allowed_channels):
                    raise PermissionError('该客服账号无权选择此客户渠道')
            if unit_kind == 'other' and user['role'] != 'service':
                raise PermissionError('其他供应商仅由客服登记和处理')
            if unit_kind == 'other':
                status = 0
            if draft:
                status = -1
            unit_name = self.services.master.validate_unit(conn, unit_id)
            source_id = self.services.master.validate_source(conn, user, str(data.get('customerChannel', '')).strip()) if user['role'] == 'service' else ''
            if user['role'] == 'service':
                self.services.master.check_company_access(conn, user, str(data.get('invoiceEntity', '')).strip())
            owner_row = conn.execute('SELECT id FROM users WHERE account=?', (owner_account,)).fetchone()
            owner_id = owner_row['id'] if owner_row else None
            log = {'status': status, 'text': '客服预录，等待收件' if status == 0 else '维修组登记收件，等待检测', 'time': tm, 'operator': user['name']}
            log.update(ownership.audit(user, 'handled' if user['role'] == 'service' else 'unchanged'))
            if unit_kind == 'other':
                log.update(text='客服登记其他供应商订单，等待客服确认收件', operatorAccount=user['account'])
            if draft:
                log['text'] = '客服内部预登记，待补快递单号'
            fault_detail = data.get('faultDetail', '')
            fault_images = data.get('faultImages', [])
            fault_items = data.get('faultVideos', [])
            if user['role'] != 'service' and any((key in data for key in ('faultDetail', 'faultImages', 'faultVideos'))):
                raise PermissionError('故障详情由客服新建工单时填写')
            if not isinstance(fault_detail, str) or len(fault_detail) > 5000:
                raise ValueError('故障描述最多5000字')
            if not isinstance(fault_images, list) or len(fault_images) > 50:
                raise ValueError('故障图片最多50张')
            for image in fault_images:
                if not isinstance(image, dict) or not self.services.media_attachments.valid(image.get('data')):
                    raise ValueError('故障图片格式不正确/过大')
                if not isinstance(image.get('name', ''), str) or len(image.get('name', '')) > 255:
                    raise ValueError('故障图片名称过长')
            fault_videos = self.services.order_videos.attach_fault(conn, oid, fault_items, user)
            create_images = data.get('images', [])
            if not isinstance(create_images, list) or len(create_images) > 50:
                raise ValueError('照片最多50张')
            for image in create_images:
                if not isinstance(image, dict) or not self.services.media_attachments.valid(image.get('data')):
                    raise ValueError('照片格式不正确/过大')
            conn.execute('INSERT INTO orders(id,tracking_no,order_no,customer,phone,address,customer_channel,customer_id,invoice_status,invoice_details,invoice_entity,product,reason,note,owner_service,owner_service_account,source,status,supplier_id,supplier_name,repair_mode,images,logs,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (oid, tracking, '', data.get('customer', ''), data.get('phone', ''), data.get('recipientInfo', ''), data.get('customerChannel', '') if user['role'] == 'service' else '', data.get('customerId', '') if user['role'] == 'service' else '', self.services.invoice_state(data.get('invoiceStatus', 'pending')) if user['role'] == 'service' else 'pending', data.get('invoiceDetails', '') if user['role'] == 'service' else '', data.get('invoiceEntity', '') if user['role'] == 'service' else '', product, data.get('reason', ''), data.get('note', ''), owner, owner_account, 'service' if user['role'] == 'service' else 'repair', status, unit_id, unit_name, 'internal' if self.services.master.unit_kind(unit_id, conn) == 'internal' else 'external', self.services.json.dumps(data.get('images', []), ensure_ascii=False), self.services.json.dumps([log], ensure_ascii=False), tm, tm))
            conn.execute('UPDATE orders SET cod_amount=? WHERE id=?', (cod_amount, oid))
            if cod_amount != '':
                log['text'] += '；到付运费：¥' + cod_amount
                conn.execute('UPDATE orders SET logs=? WHERE id=?', (self.services.json.dumps([log], ensure_ascii=False), oid))
            conn.execute('UPDATE orders SET repair_unit_kind=?,received_date=?,supplier_received_at=? WHERE id=?', (unit_kind, received_date, tm if user['role'] in ('repair', 'supplier') else '', oid))
            conn.execute('UPDATE orders SET purchase_date=?,customer_charge_amount=?,supplier_payment_amount=?,owner_service_user_id=?,customer_source_id=? WHERE id=?', (purchase_date, customer_amount, supplier_amount, owner_id, source_id, oid))
            if customer_amount != '':
                conn.execute('UPDATE orders SET charged_at=? WHERE id=?', (tm, oid))
            conn.execute('UPDATE orders SET fault_detail=?,fault_images=?,fault_videos=? WHERE id=?', (fault_detail.strip(), self.services.json.dumps(fault_images, ensure_ascii=False), fault_videos, oid))
            if user['role'] in ('repair', 'supplier'):
                message = str(data.get('serviceMessage', '')).strip()
                messages = [{'text': message, 'time': tm, 'operator': user['name'], 'account': user['account'], 'role': user['role']}] if message else []
                conn.execute('UPDATE orders SET repair_note=?,service_messages=?,repair_revision=1 WHERE id=?', (message, self.services.json.dumps(messages, ensure_ascii=False), oid))
            conn.execute('UPDATE orders SET supplier_model=? WHERE id=?', (str(data.get('supplierModel') or '').strip(), oid))
            self.services.concurrency.remember(conn, user, request_key, '/api/orders', data, oid)
            row = conn.execute('SELECT * FROM orders WHERE id=?', (oid,)).fetchone()
            if user['role'] == 'service':
                self.services.repair_customers.save(conn, row)
        self.send_json({'ok': True, 'data': self.services.order_public(row, user['role'], user['account'])})

    def correct_supplier_return_tracking(self, oid, data, user):
        if user['role'] != 'supplier':
            raise PermissionError('仅当前供应商可以修改寄回单号')
        tracking = data.get('returnTracking')
        if not isinstance(tracking, str):
            raise ValueError('请填写寄回客户单号')
        tracking = tracking.strip()
        if not tracking or len(tracking) > 100 or any((c.isspace() or ord(c) < 32 for c in tracking)):
            raise ValueError('请填写有效的寄回客户单号（最多100字，不含空格或换行）')
        with self.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            self.services.concurrency.actor(conn, user)
            row = conn.execute('SELECT * FROM orders WHERE id=?', (oid,)).fetchone()
            if not row or row['supplier_id'] != user['supplier_id']:
                raise PermissionError('无权修改该维修订单')
            self.check_order_version(row)
            self.services.repair_drafts.authorize(row, user, True)
            if row['status'] != 11 or row['repair_mode'] != 'external' or self.services.order_kind(row) != 'supplier' or (row['supplier_resolution'] == 'unrepaired_no_return') or (not row['supplier_return_tracking']):
                raise ValueError('仅已寄出且待客服确认完结的订单可以修改寄回单号')
            if tracking != row['supplier_return_tracking']:
                row = self.order_change(conn, row, user, {'supplier_return_tracking': tracking}, '供应商修改寄回客户单号：' + row['supplier_return_tracking'] + ' → ' + tracking, repair=True)
        self.send_json({'ok': True, 'data': self.services.order_public(row, user['role'], user['account'])})

    def ensure_supplier_order(self, oid, user):
        if user['role'] != 'supplier':
            raise PermissionError('仅外部维修单位可以操作')
        with self.services.db() as conn:
            row = conn.execute('SELECT supplier_id,status,supplier_result FROM orders WHERE id=?', (oid,)).fetchone()
        if not row or row['supplier_id'] != user['supplier_id']:
            raise PermissionError('无权操作该供应商订单')
        return row
