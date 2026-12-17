"""Compatibility support for existing business services."""
class LegacyLogin:
    def do_POST_login(self, account, password):
        self.path = '/api/login'
        self.rfile = None
        with self.services.db() as conn:
            user = conn.execute('SELECT * FROM users WHERE account=?', (account,)).fetchone()
        token = self.services.secrets.token_urlsafe(32)
        expires = (self.services.datetime.now() + self.services.timedelta(days=7)).isoformat()
        with self.services.db() as conn:
            conn.execute('INSERT INTO sessions(token,user_id,expires_at) VALUES(?,?,?)', (token, user['id'], expires))
        return self.send_json({'ok': True, 'data': {'token': token, **self.services.user_public(user)}})
