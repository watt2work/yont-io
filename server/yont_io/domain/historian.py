"""How the slim historian tables are written and read (see migrations/domain/0005_slim_historian.sql)."""

WIDE = "site_id,source,epoch,record_id,revision,equipment_id,signal,source_time,value,unit,quality,withdrawn"
SAMPLE = "source_time,value,seq,series_id,name_id,revision,withdrawn,quality"
NAME = "site_id,source,epoch,stem"
SERIES = "site_id,equipment_id,source,signal,epoch,unit"

# For a sample `m`: a later revision of the same record exists, wherever and whenever that one was measured.
# "revision>1" follows from the rest; said aloud it admits the small index of corrected records. OFFSET 0 keeps this
# a probe of that index for each sample read. As a join PostgreSQL expects nearly every sample to be superseded,
# and plans (and compiles) for reading a whole series where the first entry of its index is the answer.
SUPERSEDED = """EXISTS (SELECT 1 FROM historian_ledger n
    WHERE n.name_id=m.name_id AND n.seq=m.seq AND n.revision>m.revision AND n.revision>1 OFFSET 0)"""

EFFECTIVE = f"NOT m.withdrawn AND NOT {SUPERSEDED}"


def _columns(alias, names):
    return ",".join(f"{alias}.{name}" for name in names.split(","))


def _values(names):
    return ",".join(f"%({name})s" for name in names.split(","))


def of_series(where, order, first="1"):
    """The first samples `m` of a series `s` in time order, with every tie at the last instant.

    A signal has one series per epoch and unit. Reading each through its own index and merging the few results
    keeps "the latest values" an index lookup; a plain join would sort the whole history of the signal.
    """
    return f"""(SELECT m.* FROM historian_points m WHERE m.series_id=s.id AND {where}
        ORDER BY m.source_time {order} FETCH FIRST {first} ROWS WITH TIES)"""


def latest(tag, columns, where="true"):
    """The newest effective sample of the explorer tag aliased `tag`."""
    return f"""SELECT {columns} FROM historian_series s
        CROSS JOIN LATERAL {of_series(EFFECTIVE, "DESC")} m
        JOIN historian_names n ON n.id=m.name_id
        WHERE {where} AND (s.site_id,s.equipment_id,s.source,s.signal)=
        ({tag}.site_id,{tag}.equipment_id,{tag}.source,{tag}.name)
        ORDER BY m.source_time DESC,m.revision DESC,s.epoch DESC,historian_record_id(n.stem,m.seq) DESC LIMIT 1"""


def register(db, rows):
    """Number the identifier stems and series that appear for the first time in the relation `rows`.

    Only missing entries are attempted: an insert that ends in a conflict would still use up an identity value.
    The fixed order keeps concurrent first contacts from waiting for each other in a circle.
    """
    for table, columns in (("historian_names", NAME), ("historian_series", SERIES)):
        db.execute(
            f"""INSERT INTO {table}({columns}) SELECT DISTINCT {columns} FROM {rows} r WHERE NOT EXISTS (
                SELECT 1 FROM {table} d WHERE ({_columns("d", columns)})=({_columns("r", columns)}))
                ORDER BY {columns} ON CONFLICT DO NOTHING"""
        )


def numbered(rows):
    """The relation `rows` with its name and series numbers."""
    return f"""SELECT r.*,n.id AS name_id,s.id AS series_id FROM {rows} r
        JOIN historian_names n ON ({_columns("n", NAME)})=({_columns("r", NAME)})
        JOIN historian_series s ON ({_columns("s", SERIES)})=({_columns("r", SERIES)})"""


def number(db, row):
    """The keys of a single record: what `register` and `numbered` do for a batch."""
    find = f"""SELECT v.stem,v.seq,n.id AS name_id,s.id AS series_id
        FROM (SELECT historian_stem(%(record_id)s::text) AS stem,historian_seq(%(record_id)s::text) AS seq) v
        LEFT JOIN historian_names n ON (n.site_id,n.source,n.epoch,n.stem)=(%(site_id)s,%(source)s,%(epoch)s,v.stem)
        LEFT JOIN historian_series s ON ({_columns("s", SERIES)})=({_values(SERIES)})"""
    found = db.execute(find, row).fetchone()
    if None in (found["name_id"], found["series_id"]):
        for table, columns, key in (("historian_names", NAME, "name_id"), ("historian_series", SERIES, "series_id")):
            if found[key] is None:
                db.execute(
                    f"INSERT INTO {table}({columns}) VALUES ({_values(columns)}) ON CONFLICT DO NOTHING",
                    {**row, "stem": found["stem"]},
                )
        found = db.execute(find, row).fetchone()
    return {k: found[k] for k in ("name_id", "seq", "series_id")}
