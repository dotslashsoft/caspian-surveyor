import sqlite3
import logging
from dataclasses import asdict
import json
from caspian_surveyor.db.connection_manager import ConnectionManager
from caspian_surveyor.cs_data_structures import (
    FullStarSystemPayload, CelestialBody, SystemInfo, BodyParentInfo, BodyMaterialInfo,
    BodySignalInfo, BodyGenusInfo, ExoBioScanInfo, SystemSummaryInfo, BarycentreInfo,
    NotableStellarPhenomena, BodyAtmosphereComposition, BodyComposition, StellarBodyInfo
)
from caspian_surveyor.db.sql_statements import (
    GET_SYSTEM_INFO, GET_SYSTEM_BODIES, GET_SYSTEM_PARENTS,
    GET_SYSTEM_MATERIALS, GET_SYSTEM_PHYSORB, GET_SYSTEM_SIGNALS,
    GET_SYSTEM_GENUSES, GET_SYSTEM_EXOBIO, GET_SYSTEM_BARYCENTRES,
    GET_NSP_INFO, GET_SYSTEM_ATMOSPHERE_COMP, GET_SYSTEM_BODY_COMPOSITION,
    GET_SYSTEM_STELLAR_BODIES
)

logger = logging.getLogger(__name__)


class Connection:
    def __init__(self) -> None:
        self.manager = ConnectionManager()
        self.database_schema = self.manager.database_schema
        self.database_file = self.manager.database_file


class ArchivedSystemQueries:
    """
    Class containing methods to retrieve previously archived Caspian system state.
    """
    def get_system_id(self, cursor: sqlite3.Cursor, system_address: int) -> int | None:
        cursor.execute(
            """
            SELECT database_system_id
            FROM systems
            WHERE system_address = ?
            """,
            (system_address,)
        )
        result = cursor.fetchone()

        if result is None:
            return None
        return result[0]

    def _query_system_body_counts(self, connection: sqlite3.Connection, database_system_id: int) -> sqlite3.Row | None:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT COUNT(*) AS total_bodies,
            SUM(
                CASE
                    WHEN star_type IS NOT NULL
                    THEN 1 ELSE 0
                END
            ) AS star_count,

            SUM(
                CASE
                    WHEN planet_class IS NOT NULL
                    THEN 1 ELSE 0
                END
            ) AS planet_count
            FROM bodies
            WHERE database_system_id = ?;
            """,
            (database_system_id,)
        )
        results = cursor.fetchone()

        return results

    def _construct_archived_system(self, system_row: sqlite3.Row, nsp_records) -> SystemInfo:
        return SystemInfo(
            system_name=system_row["system_name"],
            system_address=system_row["system_address"],
            system_position=[
                system_row["position_x"],
                system_row["position_y"],
                system_row["position_z"]
            ],
            system_body_count=system_row["system_body_count"],
            system_nsp=nsp_records
        )

    def _construct_archived_bodies(self, bodies):
        bodies.sort(key=lambda body: body["database_body_id"])
        bodies_by_database_id = {}
        bodies_by_elite_id = {}

        for body_obj in bodies:
            body_obj_dict = {
                "body_id": body_obj["elite_body_id"],
                "body_scan_timestamp": body_obj["scan_timestamp"],
                "body_name": body_obj["body_name"],
                "body_planet_class": body_obj["planet_class"],
                "body_star_type": body_obj["star_type"],
                "body_terraform_state": body_obj["terraform_state"],
                "body_was_discovered": bool(body_obj["was_discovered"]),
                "body_was_mapped": bool(body_obj["was_mapped"]),
                "body_was_footfalled": bool(body_obj["was_footfalled"]),
                "body_landable": bool(body_obj["landable"]),
                "body_dss_scan_complete": bool(body_obj["dss_scan_complete"]),
                "body_tidal_lock": bool(body_obj["tidal_lock"]),
                "body_volcanism": body_obj["volcanism"],
                "body_atmosphere": body_obj["atmosphere"],
                "body_atmosphere_type": body_obj["atmosphere_type"],
                "body_distance_from_arrival": body_obj["distance_from_arrival"],
            }

            celestial_body = CelestialBody(
                **body_obj_dict
            )

            database_body_id = body_obj["database_body_id"]
            body_id = body_obj["elite_body_id"]

            bodies_by_database_id[database_body_id] = celestial_body
            bodies_by_elite_id[body_id] = celestial_body

        return bodies_by_database_id, bodies_by_elite_id

    def _construct_archived_body_parents(self, parents, bodies_by_database_id):
        parents.sort(key=lambda parent: (parent[0], parent[1]))
        for parent in parents:
            database_body_id = parent[0]

            parent_obj = BodyParentInfo(parent_type=parent[3], parent_body_id=parent[2])

            bodies_by_database_id[database_body_id].body_parents.append(parent_obj)

    def _construct_archived_body_materials(self, materials, bodies_by_database_id):
        materials.sort(key=lambda material: material[0])
        for material in materials:
            database_body_id = material[0]

            material_obj = BodyMaterialInfo(material_name=material[1], material_percent=material[2])

            body = bodies_by_database_id[database_body_id]

            if body.body_materials is None:
                body.body_materials = []

            body.body_materials.append(material_obj)

    def _construct_archived_body_atmosphere_composition(self, constituents, bodies_by_database_id):
        constituents.sort(key=lambda constituent: constituent["database_body_id"])

        for constituent in constituents:
            database_body_id = constituent["database_body_id"]

            constituent_obj = BodyAtmosphereComposition(
                constituent_name=constituent["constituent_name"],
                constituent_percent=constituent["constituent_percent"]
            )

            body = bodies_by_database_id[database_body_id]

            if body.body_atmosphere_composition is None:
                body.body_atmosphere_composition = []

            body.body_atmosphere_composition.append(constituent_obj)

    def _construct_archived_body_composition(self, composition, bodies_by_database_id):
        for each_comp in composition:
            database_body_id = each_comp["database_body_id"]
            body = bodies_by_database_id[database_body_id]

            body.body_composition = BodyComposition(
                percentage_ice=each_comp["percentage_ice"],
                percentage_rock=each_comp["percentage_rock"],
                percentage_metal=each_comp["percentage_metal"]
            )

    def _construct_archived_stellar_bodies(self, stellar_bodies, bodies_by_database_id) -> None:
        for each_stellar_body in stellar_bodies:
            database_body_id = each_stellar_body["database_body_id"]
            stellar_body = bodies_by_database_id[database_body_id]

            stellar_body.body_stellar = StellarBodyInfo(
                stellar_body_subclass=each_stellar_body["subclass"],
                stellar_body_absolute_magnitude=each_stellar_body["absolute_magnitude"],
                stellar_body_age_my=each_stellar_body["age_my"],
                stellar_body_luminosity_class=each_stellar_body["luminosity_class"]
            )


    def _construct_archived_body_physorb(self, body_physorb, bodies_by_database_id):

        body_physorb.sort(key=lambda physorb: physorb["database_body_id"])
        for physorb in body_physorb:
            database_body_id = physorb["database_body_id"]
            physorb_obj_dict = {
                "body_radius": physorb["radius"],
                "body_mass": physorb["mass"],
                "body_surface_gravity": physorb["surface_gravity"],
                "body_surface_pressure": physorb["surface_pressure"],
                "body_surface_temperature": physorb["surface_temperature"],
                "body_semi_major_axis": physorb["semi_major_axis"],
                "body_eccentricity": physorb["eccentricity"],
                "body_orbital_inclination": physorb["orbital_inclination"],
                "body_orbital_period": physorb["orbital_period"],
                "body_ascending_node": physorb["ascending_node"],
                "body_mean_anomaly": physorb["mean_anomaly"],
                "body_rotational_period": physorb["rotational_period"],
                "body_axial_tilt": physorb["axial_tilt"],
                "body_periapsis": physorb["periapsis"],
            }

            body = bodies_by_database_id[database_body_id]

            for field_name, value in physorb_obj_dict.items():
                setattr(body, field_name, value)

    def _construct_archived_body_signals(self, signals, bodies_by_database_id):
        signals.sort(key=lambda signal: signal[0])
        for signal in signals:
            database_body_id = signal[0]

            signal_obj = BodySignalInfo(body_signal_type=signal[1], body_signal_type_localised=signal[2], body_signal_count=signal[3])

            body = bodies_by_database_id[database_body_id]

            if body.body_signals is None:
                body.body_signals = []

            body.body_signals.append(signal_obj)

    def _construct_archived_body_genuses(self, genuses, bodies_by_database_id):
        genuses.sort(key=lambda genus: genus[0])
        for genus in genuses:
            database_body_id = genus[0]

            genus_obj = BodyGenusInfo(body_genus=genus[1], body_genus_localised=genus[2])

            body = bodies_by_database_id[database_body_id]

            if body.body_genuses is None:
                body.body_genuses = []

            body.body_genuses.append(genus_obj)

    def _construct_archived_body_exobio(self, exobio_scans, bodies_by_database_id):
        exobio_scans.sort(key=lambda exobio: exobio[1])
        for exobio in exobio_scans:
            database_body_id = exobio[1]

            exobio_obj = ExoBioScanInfo(
                exo_scan_timestamp=exobio[3],
                exo_scan_type=exobio[2],
                exo_genus=exobio[4],
                exo_genus_localised=exobio[5],
                exo_species=exobio[6],
                exo_species_localised=exobio[7],
                exo_variant=exobio[8],
                exo_variant_localised=exobio[9],
                exo_was_logged=exobio[10]
            )

            body = bodies_by_database_id[database_body_id]

            if body.exobio_scans is None:
                body.exobio_scans = []


            body.exobio_scans.append(exobio_obj)

    def _construct_system_summary_info(self, bodies_by_elite_id) -> SystemSummaryInfo:
        system_summary = SystemSummaryInfo(
            system_scan_record_count=len(bodies_by_elite_id),
            system_star_count=0,
            system_planet_count=0,
            system_belt_cluster_count=0,
            system_unknown_scan_object_count=0,
            system_landable_body_count=0,
            system_hmc_count=0,
            system_tf_hmc_count=0,
            system_water_world_count=0,
            system_tf_water_world_count=0,
            system_earthlike_world_count=0,
            system_ammonia_world_count=0,
        )

        for body in bodies_by_elite_id.values():
            if body.body_materials:
                body.body_materials.sort(
                    key=lambda material: material.material_percent,
                    reverse=True
                )

            if body.body_star_type:
                system_summary.system_star_count += 1
                continue

            planet_class = body.body_planet_class
            if planet_class is None:
                body_name = body.body_name
                if "Belt Cluster" in body_name:
                    system_summary.system_belt_cluster_count += 1
                else:
                    system_summary.system_unknown_scan_object_count += 1
                continue

            system_summary.system_planet_count += 1
            if body.body_landable:
                system_summary.system_landable_body_count += 1

            terraformable = (body.body_terraform_state == "Terraformable")
            if planet_class == "High-Metal-Content":
                system_summary.system_hmc_count += 1
                if terraformable:
                    system_summary.system_tf_hmc_count += 1

            elif planet_class == "Water World":
                system_summary.system_water_world_count += 1
                if terraformable:
                    system_summary.system_tf_water_world_count += 1

            elif planet_class == "Earth-Like":
                system_summary.system_earthlike_world_count += 1

            elif planet_class == "Ammonia World":
                system_summary.system_ammonia_world_count += 1

            elif planet_class == "Rocky" and terraformable:
                system_summary.system_tf_rocky_count += 1

            elif planet_class == "Metal-Rich" and terraformable:
                system_summary.system_tf_metal_rich_count += 1

        return system_summary

    def _construct_archived_barycentres(self, barycentres, system_address):
        barycentres_dict = {}

        barycentres.sort(key=lambda barycentre: barycentre[2])

        for barycentre in barycentres:
            elite_body_id = barycentre[2]

            barycentre_obj_dict = {
                "system_address": system_address,
                "body_id": elite_body_id,
                "scan_timestamp": barycentre[3],
                "semi_major_axis": barycentre[4],
                "eccentricity": barycentre[5],
                "orbital_inclination": barycentre[6],
                "periapsis": barycentre[7],
                "orbital_period": barycentre[8],
                "ascending_node": barycentre[9],
                "mean_anomaly": barycentre[10],
            }

            barycentre_info = BarycentreInfo(
                **barycentre_obj_dict
            )

            barycentres_dict[elite_body_id] = barycentre_info

        return barycentres_dict

    def _construct_archived_nsp(self, nsp_rows: list[sqlite3.Row]) -> list[NotableStellarPhenomena]:
        return [
            NotableStellarPhenomena(
                system_nsp_address=row["system_address"],
                system_nsp_timestamp=row["scan_timestamp"],
                system_nsp_signal_name=row["signal_name"],
                system_nsp_signal_name_localised=row["signal_localised"]
            )
            for row in nsp_rows
        ]

    def get_archived_system_info(self, connection: sqlite3.Connection, system_address: int):
        cursor = connection.cursor()

        database_system_id = self.get_system_id(
            cursor,
            system_address
        )
        if database_system_id is None:
            return None

        system = self._query_archive_fetchone(cursor, GET_SYSTEM_INFO, (database_system_id,))
        bodies = self._query_archive_fetchall(cursor, GET_SYSTEM_BODIES, (database_system_id,))
        atmosphere_comp = self._query_archive_fetchall(cursor, GET_SYSTEM_ATMOSPHERE_COMP, (database_system_id,))
        stellar_bodies = self._query_archive_fetchall(cursor, GET_SYSTEM_STELLAR_BODIES, (database_system_id,))
        body_comp = self._query_archive_fetchall(cursor, GET_SYSTEM_BODY_COMPOSITION, (database_system_id,))
        barycentres = self._query_archive_fetchall(cursor, GET_SYSTEM_BARYCENTRES, (database_system_id,))
        parents = self._query_archive_fetchall(cursor, GET_SYSTEM_PARENTS, (database_system_id,))
        materials = self._query_archive_fetchall(cursor, GET_SYSTEM_MATERIALS, (database_system_id,))
        physorb = self._query_archive_fetchall(cursor, GET_SYSTEM_PHYSORB, (database_system_id,))
        signals = self._query_archive_fetchall(cursor, GET_SYSTEM_SIGNALS, (database_system_id,))
        genuses = self._query_archive_fetchall(cursor, GET_SYSTEM_GENUSES, (database_system_id,))
        exobio = self._query_archive_fetchall(cursor, GET_SYSTEM_EXOBIO, (database_system_id,))
        nsp = self._query_archive_fetchall(cursor, GET_NSP_INFO, (database_system_id,))

        nsp_records = self._construct_archived_nsp(nsp)
        system_info = self._construct_archived_system(system, nsp_records)

        bodies_by_database_id, bodies_by_elite_id = (
            self._construct_archived_bodies(bodies)
        )


        self._construct_archived_body_parents(parents, bodies_by_database_id)
        self._construct_archived_stellar_bodies(stellar_bodies, bodies_by_database_id)
        self._construct_archived_body_atmosphere_composition(atmosphere_comp, bodies_by_database_id)
        self._construct_archived_body_composition(body_comp, bodies_by_database_id)
        self._construct_archived_body_materials(materials, bodies_by_database_id)
        self._construct_archived_body_physorb(physorb, bodies_by_database_id)
        self._construct_archived_body_signals(signals, bodies_by_database_id)
        self._construct_archived_body_genuses(genuses, bodies_by_database_id)
        self._construct_archived_body_exobio(exobio, bodies_by_database_id)

        system_summary_info = self._construct_system_summary_info(bodies_by_elite_id)
        system_summary_info.system_fss_complete = bool(system["system_fss_complete"])
        barycentres_info = self._construct_archived_barycentres(barycentres, system_address)

        for body in bodies_by_database_id.values():
            if body.exobio_scans:
                body.exobio_scans.sort(
                    key=lambda scan: scan.exo_scan_timestamp
                )

        return FullStarSystemPayload(
            schema_version=1,
            system=system_info,
            summary=system_summary_info,
            bodies=bodies_by_elite_id,
            barycentres=barycentres_info
        )

    def _compare_fullstarsystem_payloads(self, original: FullStarSystemPayload, reconstructed: FullStarSystemPayload):
        original_normalized = json.loads(json.dumps(asdict(original)))
        reconstructed_normalized = json.loads(json.dumps(asdict(reconstructed)))

        for payload in (original_normalized, reconstructed_normalized):
            for body in payload["bodies"].values():
                for field in ("body_signals", "body_genuses", "body_atmosphere_composition"):
                    if body[field] is not None:
                        body[field].sort(key=lambda record: json.dumps(record, sort_keys=True))

        if original_normalized != reconstructed_normalized:
            raise AssertionError(
                "FullStarSystemPayload round-trip validation failed."
            )

    def _query_archive_fetchone(self, cursor: sqlite3.Cursor, sql_statement: str, parameters: tuple = ()) -> sqlite3.Row:
        cursor.execute(sql_statement, parameters)
        return cursor.fetchone()

    def _query_archive_fetchall(self, cursor: sqlite3.Cursor, sql_statement: str, parameters: tuple = ()) -> list[sqlite3.Row]:
        cursor.execute(sql_statement, parameters)
        return cursor.fetchall()


def execute_query_statement(connection: sqlite3.Connection, query_statement: str) -> list[sqlite3.Row]:
    cursor = connection.cursor()
    try:
        cursor.execute(query_statement)
        return cursor.fetchall()

    except sqlite3.Error as e:
        print(f"Database query failed: {e}")
        raise