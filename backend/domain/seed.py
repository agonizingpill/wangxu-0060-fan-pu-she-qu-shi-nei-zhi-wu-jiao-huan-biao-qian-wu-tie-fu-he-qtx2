"""Synthetic donor groups and visibly distinct growth-form measurements."""


def seed(conn):
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO exchange_origins VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING",[
            ("ORG-MAPLE","DON-M04","STUB-104","fern"),("ORG-OTHER","DON-X12","STUB-212","succulent"),
        ])
        cursor.executemany("INSERT INTO pots VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING",[
            ("POT-A17","ORG-MAPLE","Rack A, slot 17","TAG42-A"),("POT-A18","ORG-MAPLE","Rack A, slot 18","TAG42-B"),
            ("POT-C07","ORG-OTHER","Rack C, slot 7","TAG27-C"),
        ])
        samples=[]
        for form,center in [("fern",(.75,.19,.72)),("succulent",(.29,.76,.15)),("trailing",(.39,.35,.42))]:
            for i in range(20):
                offset=[(((i*factor) % 17)-8)*.007 for factor in (3,5,7)]
                samples.append((f"{form.upper()}-{i:02}",form,*(x+y for x,y in zip(center,offset,strict=True))))
        cursor.executemany("INSERT INTO reference_shapes VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",samples)
