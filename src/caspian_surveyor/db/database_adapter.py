import sqlite3
import logging
from dataclasses import asdict
from caspian_surveyor.cs_data_structures import FullStarSystemPayload
from caspian_surveyor.bootstrap.cs_baseline_config import (
    DATABASE_SCHEMA,
    DATABASE_FILE
)
from caspian_surveyor.db.sql_statements import *
from caspian_surveyor.db.system_archive_reconstruction import ArchivedSystemQueries

logger = logging.getLogger(__name__)


class SqliteDataAdapter:
    def __init__(self) -> None:
        self.database_schema = DATABASE_SCHEMA
        self.database_file = DATABASE_FILE
        self.archived_system_queries = ArchivedSystemQueries()

    def establish_db_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database_file)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def initialize_schema(self, connection: sqlite3.Connection) -> None:
        with self.database_schema.open("r", encoding="utf-8") as file:
            schema = file.read()
        connection.executescript(schema)

    def close_db_connection(self, connection) -> None:
        connection.close()

    def _persist_body_child_records(self, cursor, records, database_body_id, sql_statement) -> None:
        if records is None:
            return

        for record_obj in records:
            record_dict = asdict(record_obj)
            record_dict["database_body_id"] = database_body_id

            cursor.execute(sql_statement, record_dict)

    def persist_current_system_record(self, connection, full_system_data: FullStarSystemPayload) -> None:
        cursor = connection.cursor()

        try:
            with connection:
                database_system_id = self.archived_system_queries.get_system_id(
                    cursor,
                    full_system_data.system.system_address
                )

                system_dict = asdict(full_system_data.system)
                position = system_dict.pop("system_position")

                system_dict["position_x"] = position[0]
                system_dict["position_y"] = position[1]
                system_dict["position_z"] = position[2]

                system_dict["system_fss_complete"] = int(
                    full_system_data.summary.system_fss_complete
                )

                if database_system_id is None:
                    cursor.execute(SYSTEM_INSERT_SQL, system_dict)
                    database_system_id = cursor.lastrowid

                else:
                    cursor.execute(SYSTEM_UPSERT_SQL, system_dict)

                for nsp in full_system_data.system.system_nsp or []:
                    nsp_dict = asdict(nsp)
                    nsp_dict["database_system_id"] = database_system_id

                    cursor.execute(NSP_INSERT_SQL, nsp_dict)

                for body_obj in full_system_data.bodies.values():
                    body_dict = asdict(body_obj)
                    body_dict["system_id"] = database_system_id

                    cursor.execute(BODY_UPSERT_SQL, body_dict)
                    database_body_id = cursor.fetchone()[0]
                    for parent_order, parent in enumerate(body_obj.body_parents):
                        parent_dict = asdict(parent)
                        parent_dict["database_body_id"] = database_body_id
                        parent_dict["parent_order"] = parent_order

                        cursor.execute(
                            BODY_PARENTS_UPSERT_SQL,
                            parent_dict
                        )

                    body_dict["database_body_id"] = database_body_id
                    cursor.execute(BODY_PHYSORB_UPSERT_SQL, body_dict)

                    self._persist_body_child_records(cursor, body_obj.body_materials, database_body_id, BODY_MATERIALS_UPSERT_SQL)
                    self._persist_body_child_records(cursor, body_obj.body_atmosphere_composition, database_body_id, BODY_ATMOSPHERE_COMPOSITION_UPSERT)
                    self._persist_body_child_records(cursor, body_obj.body_signals, database_body_id, BODY_SIGNALS_UPSERT_SQL)
                    self._persist_body_child_records(cursor, body_obj.body_genuses, database_body_id, BODY_DETECTED_GENUSES_UPSERT_SQL)
                    self._persist_body_child_records(cursor, body_obj.exobio_scans, database_body_id, BODY_EXOBIO_SCANS_UPSERT_SQL)

                    if body_obj.body_composition is not None:
                        composition_dict = asdict(body_obj.body_composition)
                        composition_dict["database_body_id"] = database_body_id

                        cursor.execute(
                            BODY_COMPOSITION_UPSERT,
                            composition_dict
                        )

                    if body_obj.body_stellar is not None:
                        stellar_dict = asdict(body_obj.body_stellar)
                        stellar_dict["database_body_id"] = database_body_id

                        cursor.execute(
                            STELLAR_BODIES_UPSERT,
                            stellar_dict
                        )

                for barycentre_obj in full_system_data.barycentres.values():
                    barycentre_dict = asdict(barycentre_obj)

                    barycentre_dict["database_system_id"] = database_system_id
                    barycentre_dict["elite_body_id"] = barycentre_dict.pop("body_id")
                    barycentre_dict.pop("system_address")

                    cursor.execute(BARYCENTER_UPSERT_SQL, barycentre_dict)

        except sqlite3.Error as e:
            print(f"Transaction failed! Database changes rolled back automatically: {e}")
            raise