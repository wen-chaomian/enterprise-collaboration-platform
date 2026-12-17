"""Align generated IDs after explicit-ID imports without rewinding sequences."""
from sqlalchemy import text


def align_sequences(connection):
    quote = connection.dialect.identifier_preparer.quote
    columns = connection.execute(text("""SELECT table_schema,table_name,column_name
        FROM information_schema.columns
        WHERE table_schema='public' AND
        (is_identity='YES' OR column_default LIKE 'nextval(%')
        ORDER BY table_name,column_name""")).all()
    changed = []
    for schema, table, column in columns:
        relation = f'{quote(schema)}.{quote(table)}'
        sequence = connection.execute(text('SELECT pg_get_serial_sequence(:table,:column)'),
                                      {'table': relation, 'column': column}).scalar()
        if not sequence:
            continue
        connection.exec_driver_sql(f'LOCK TABLE {relation} IN SHARE ROW EXCLUSIVE MODE')
        maximum = connection.exec_driver_sql(f'SELECT MAX({quote(column)}) FROM {relation}').scalar()
        sequence_relation = '.'.join(quote(part) for part in sequence.split('.'))
        last, called = connection.exec_driver_sql(f'SELECT last_value,is_called FROM {sequence_relation}').one()
        if maximum is not None and (maximum > last or (maximum == last and not called)):
            connection.execute(text('SELECT setval(CAST(:sequence AS regclass),:value,true)'),
                               {'sequence': sequence, 'value': maximum})
            changed.append(f'{table}.{column}')
    return changed
