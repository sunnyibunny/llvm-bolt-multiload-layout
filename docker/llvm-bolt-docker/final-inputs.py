"""Generate independent SQLite databases for the frozen five-profile layout."""
import hashlib, random, sqlite3
from pathlib import Path
root=Path("final-inputs")
root.mkdir()
with (root/"inputs.txt").open("w") as manifest:
    for seed,hot,width,shape in [(915011,45000,260,3),(915012,85000,520,4),(915013,100000,760,5)]:
        db=root/f"{seed}.db"
        rng=random.Random(seed)
        with sqlite3.connect(db) as con:
            con.execute('CREATE TABLE records(id INTEGER PRIMARY KEY, category INTEGER NOT NULL, payload TEXT NOT NULL)')
            con.executemany('INSERT INTO records VALUES(?,?,?)',
                            ((i,rng.randrange(1000),f'record-{i:08d}-{rng.getrandbits(64):016x}') for i in range(1,100001)))
            con.executescript('CREATE INDEX records_category_id ON records(category,id); ANALYZE;')
        con.close()
        print(seed,hot,width,shape,hashlib.sha256(db.read_bytes()).hexdigest(),file=manifest)
