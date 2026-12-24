"""Run SQL through psql, for the labs that need a real PostgreSQL server.

Point the usual PG* variables at a database you can throw away:

    docker run -d --name book-pg -e POSTGRES_HOST_AUTH_METHOD=trust \
        -p 127.0.0.1:55499:5432 pgvector/pgvector:pg18
    export PGHOST=127.0.0.1 PGPORT=55499 PGUSER=postgres

Every lab works in a database of its own, named book_<lab>, and drops it at the end. That also
keeps labs from disturbing each other: an open transaction in one would stop VACUUM in another.
"""
import json
import subprocess

SETTINGS = "SET client_min_messages = warning; SET max_parallel_workers_per_gather = 0; SET jit = off;\n"


class SQLError(Exception):
    pass


def psql(sql, database="postgres"):
    """Run a script in one session and return what it printed. Stops at the first error."""
    done = subprocess.run(["psql", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-d", database, "-f", "-"],
                          input=sql, capture_output=True, text=True)
    if done.returncode:
        raise SQLError(done.stderr.strip())
    return done.stdout.strip()


class Scratch:
    """A database for one lab: `with Scratch("demo") as db: db.run("CREATE TABLE ...")`."""

    def __init__(self, name):
        self.name = "book_" + name

    def __enter__(self):
        self.__exit__()
        psql("CREATE DATABASE %s TEMPLATE template0 ENCODING 'UTF8';" % self.name)
        return self

    def __exit__(self, *_):
        psql("SET client_min_messages = warning; DROP DATABASE IF EXISTS %s;" % self.name)

    def run(self, sql):
        return psql(SETTINGS + sql, self.name)

    def rows(self, sql):
        return [line.split("|") for line in self.run(sql).splitlines()]

    def explain(self, query, before=""):
        """Run a query for real and report how it was executed and what it read."""
        out = self.run(before + "\nEXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) " + query)
        top = json.loads(out)[0]["Plan"]
        nodes, todo = [], [top]
        while todo:
            node = todo.pop()
            nodes.append(node)
            todo.extend(node.get("Plans", []))
        return {
            "pages": top["Shared Hit Blocks"] + top["Shared Read Blocks"],
            "rows": top["Actual Rows"] * top["Actual Loops"],
            "nodes": [n["Node Type"] for n in nodes],
            "indexes": sorted({n["Index Name"] for n in nodes if "Index Name" in n}),
            "searches": sum(n.get("Index Searches", 0) for n in nodes),
            "discarded": sum((n.get("Rows Removed by Filter", 0) + n.get("Rows Removed by Index Recheck", 0))
                             * n["Actual Loops"] for n in nodes),
        }


def has_extension(name):
    return psql("SELECT count(*) FROM pg_available_extensions WHERE name = '%s'" % name) == "1"


def version():
    return int(psql("SHOW server_version_num")) // 10000
