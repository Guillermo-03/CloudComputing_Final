def test_pgvector_is_available(db):
    db.run("CREATE EXTENSION IF NOT EXISTS vector")
    rows = db.run("SELECT '[1,2,3]'::vector <-> '[1,2,4]'::vector")
    assert float(rows[0][0]) == 1.0
