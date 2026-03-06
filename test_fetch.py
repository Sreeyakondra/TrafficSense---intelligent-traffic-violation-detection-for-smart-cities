import sqlite3
conn = sqlite3.connect('data/violations.db')
conn.row_factory = sqlite3.Row
cursor = conn.cursor()
cursor.execute('SELECT id as edge_id, * FROM violations ORDER BY id ASC LIMIT 1')
row = cursor.fetchone()
print(dict(row))
