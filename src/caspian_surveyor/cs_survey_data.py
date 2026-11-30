from datetime import datetime
import logging
import caspian_surveyor.cs_journal_toolbox as Journal
from caspian_surveyor.cs_data_structures import (
    BodyMaterialInfo,
    BodyParentInfo,
    BarycentreInfo,
    BodySignalInfo,
    BodyGenusInfo,
    ExoBioScanInfo,
    CelestialBody,
    FullStarSystemPayload,
    SystemInfo,
    SystemSummaryInfo,
    BodyAtmosphereComposition,
    StellarBodyInfo
)
from caspian_surveyor.runtime.cs_runtime import system_record_encoder
from typing import Any

logger = logging.getLogger(__name__)


class SurveyDataAggregator:
    """
    Central location for maintaining the current system survey state.

    Contains methods that initialize a new system survey and apply supported
    Elite Dangerous journal events to the current survey state, including
    discovery scans, body scans, body signals, DSS scans, and FSS completion.

    Journal events are routed through process_journal_event() and applied to
    the appropriate survey-state method.
    """
    def __init__(self):
        self.current_system = None

    def _get_current_system(self, event):
        """
        It's in the name, my dude.

        Returns the current system survey state when the supplied Elite Dangerous
        journal event belongs to the active system. Uses "SystemAddress" to prevent
        events from another system from modifying the current survey state.

        If the event does not contain "SystemAddress", the current system is
        returned without address validation.

        Args:
            event: Parsed Elite Dangerous journal event.

        Returns:
            The current system survey-state dictionary if the event belongs to the
            active system; otherwise None.
        """
        current_system = self.current_system
        if current_system is None:
            return None

        event_address = event.get("SystemAddress")
        if event_address is None:
            return current_system

        if event_address != current_system["system_address"]:
            return None
        return current_system

    def restore_archived_system(self, archived_payload: FullStarSystemPayload) -> None:
        encoded_payload = system_record_encoder(archived_payload)
        self.current_system = {
            **encoded_payload["system"],
            "fss_complete": encoded_payload["summary"]["system_fss_complete"],
            "bodies": {
                int(body_id): body
                for body_id, body in encoded_payload["bodies"].items()
            },
            "barycentres": {
                int(body_id): barycentre
                for body_id, barycentre in encoded_payload["barycentres"].items()
            },
        }

    def begin_system(self, event) -> None:
        """
        Initializes a new system survey from an Elite Dangerous journal event.

        Creates the initial system-state dictionary and assigns it to
        self.current_system.

        Args:
            event: Parsed Elite Dangerous journal event containing the initial
                system data.

        Returns:
            None.
        """
        self.current_system = {
            "system_name": event.get("StarSystem"),
            "system_address": event.get("SystemAddress"),
            "system_position": event.get("StarPos"),
            "system_body_count": None,
            "system_nsp": None,
            "fss_complete": False,
            "bodies": {},
            "barycentres": {},
        }
        logger.info("Survey state initialized for system: %s", self.current_system["system_name"])

    def record_discovery_scan(self, event) -> bool:
        """
        Records FSS discovery scan data for the current system ("honk"),
        including body count and discovery progress.

        Processes the Elite Dangerous "FSSDiscoveryScan" journal event.

        Args:
            event: Parsed Elite Dangerous journal event containing FSS
                discovery scan data.

        Returns:
            True if the current survey state was updated; otherwise False.
        """
        current_system = self._get_current_system(event)
        if current_system is None:
            return False

        current_system["system_body_count"] = event.get("BodyCount")
        return True

    def record_body_signals(self, event) -> bool:
        current_system = self._get_current_system(event)
        if current_system is None:
            return False

        body_id = event.get("BodyID")
        if body_id is None:
            logger.warning("FSSBodySignals event received without BodyID.")
            return False

        body = current_system["bodies"].setdefault(body_id, {})
        body["body_id"] = body_id
        body["body_name"] = event.get("BodyName")

        if "body_scan_timestamp" not in body:
            iso_timestamp = event.get("timestamp")
            if iso_timestamp:
                body["body_scan_timestamp"] = self.translate_scan_timestamp(
                    iso_timestamp
                )

        body["body_signals"] = [
            self.translate_body_signal_fields(signal)
            for signal in event.get("Signals", [])
        ]
        return True

    def translate_body_signal_fields(self, signal: dict[str, Any]) -> dict[str, Any]:
        return {
            "body_signal_type": signal.get("Type", "--"),
            "body_signal_type_localised": signal.get("Type_Localised", "--"),
            "body_signal_count": signal.get("Count", 0),
        }

    def normalize_planet_classification(
            self,
            planet_class: str | None
    ) -> str | None:

        if planet_class is None:
            return None

        planet_class_map: dict[str, str] = {
            "Metal rich body": "Metal-Rich",
            "High metal content body": "High-Metal-Content",
            "Rocky body": "Rocky",
            "Icy body": "Icy",
            "Rocky ice body": "Rocky-Ice",
            "Earthlike body": "Earth-Like",
            "Water world": "Water World",
            "Ammonia world": "Ammonia World",
            "Water giant": "Water Giant",
            "Water giant with life": "Water Giant with Life",
            "Gas giant with water based life": "Gas Giant - Water-Based Life",
            "Gas giant with ammonia based life": "Gas Giant - Ammonia-Based Life",
            "Sudarsky class I gas giant": "Gas Giant - Class I",
            "Sudarsky class II gas giant": "Gas Giant - Class II",
            "Sudarsky class III gas giant": "Gas Giant - Class III",
            "Sudarsky class IV gas giant": "Gas Giant - Class IV",
            "Sudarsky class V gas giant": "Gas Giant - Class V",
            "Helium rich gas giant": "Gas Giant - Helium-Rich",
            "Helium gas giant": "Gas Giant - Helium",
        }

        normalized = planet_class_map.get(planet_class)

        if normalized is None:
            logger.warning("Unable to normalize '%s'", planet_class)
            return planet_class

        return normalized


    def record_body_scan(self, event) -> bool:
        """
        Records body data from an FSS body scan in the current system.

        Creates or updates the body entry in the current system's body dictionary
        using the event's BodyID.

        Args:
            event: Parsed Elite Dangerous journal event containing FSS body scan data.

        Returns:
            True if the body scan was applied to the current survey state;
            otherwise False.
        """
        current_system = self._get_current_system(event)
        if current_system is None:
            return False

        body_id = event.get("BodyID")
        if body_id is None:
            logger.warning("Scan event received without BodyID.")
            return False

        body = current_system["bodies"].setdefault(body_id, {})
        scan_type = event.get("ScanType")
        scan_types = body.setdefault("_scan_types", [])

        if scan_type and scan_type not in scan_types:
            scan_types.append(scan_type)

        body.update(self.translate_body_scalar_fields(event))

        if "PlanetClass" in event:
            body["body_planet_class"] = self.normalize_planet_classification(
                event["PlanetClass"]
            )

        if "Parents" in event:
            body["body_parents"] = [
                self.translate_body_parent_fields(parent)
                for parent in event["Parents"]
            ]

        if "Materials" in event:
            raw_body_materials = event.get("Materials")
            body["body_materials"] = (
                [
                    self.translate_body_material_fields(material)
                    for material in raw_body_materials
                ]
                if isinstance(raw_body_materials, list)
                else None
            )

        if "AtmosphereComposition" in event:
            atmosphere_comp = event.get("AtmosphereComposition")
            body["body_atmosphere_composition"] = (
                [
                    self.translate_body_atmosphere_composition_fields(constituent)
                    for constituent in atmosphere_comp
                ]
                if isinstance(atmosphere_comp, list)
                else None
            )

        body_comp = event.get("Composition")

        if isinstance(body_comp, dict):
            body["body_composition"] = (
                self.translate_body_composition_fields(body_comp)
            )

        body_scan_iso_timestamp = event.get("timestamp")
        body_scan_timestamp = self.translate_scan_timestamp(body_scan_iso_timestamp)
        body["body_scan_timestamp"] = body_scan_timestamp

        return True

    def record_stellar_body(self, event: dict[str, Any]) -> bool:
        if not self.record_body_scan(event):
            return False

        current_system = self._get_current_system(event)
        if current_system is None:
            return False

        body_id = event["BodyID"]
        body: dict = current_system["bodies"][body_id]

        stellar_fields = self.translate_stellar_body_fields(event)

        body.setdefault("body_stellar", {}).update(stellar_fields)

        return True

    def translate_stellar_body_fields(self, event: dict[str, Any]) -> dict[str, Any]:
        field_mapping = {
            "Subclass": "stellar_body_subclass",
            "AbsoluteMagnitude": "stellar_body_absolute_magnitude",
            "Age_MY": "stellar_body_age_my",
            "Luminosity": "stellar_body_luminosity_class"
        }

        missing_fields = [
            source
            for source in field_mapping
            if event.get(source) is None
        ]

        if missing_fields:
            logger.warning(
                "Stellar scan for %s missing expected fields: %s",
                event.get("BodyName"),
                ", ".join(missing_fields)
            )

        return {
            target: event[source]
            for source, target in field_mapping.items()
            if event.get(source) is not None
        }

    def record_barycentre_scan(self, event) -> bool:
        current_system = self._get_current_system(event)
        if current_system is None:
            return False

        body_id = event.get("BodyID")
        if body_id is None:
            logger.warning("ScanBaryCentre event received without BodyID.")
            return False

        barycentre = current_system["barycentres"].setdefault(body_id, {})

        timestamp = event.get("timestamp")
        scan_timestamp = self.translate_scan_timestamp(timestamp)

        barycentre["system_address"] = event.get("SystemAddress")
        barycentre["body_id"] = body_id
        barycentre["scan_timestamp"] = scan_timestamp
        barycentre["semi_major_axis"] = event.get("SemiMajorAxis")
        barycentre["eccentricity"] = event.get("Eccentricity")
        barycentre["orbital_inclination"] = event.get("OrbitalInclination")
        barycentre["periapsis"] = event.get("Periapsis")
        barycentre["orbital_period"] = event.get("OrbitalPeriod")
        barycentre["ascending_node"] = event.get("AscendingNode")
        barycentre["mean_anomaly"] = event.get("MeanAnomaly")

        return True


    def translate_body_parent_fields(self, parent: dict[str, Any]) -> dict[str, Any]:
        parent_type, parent_body_id = next(iter(parent.items()))

        return {
            "parent_type": parent_type,
            "parent_body_id": parent_body_id,
        }

    def translate_body_material_fields(self, material: dict[str, Any]) -> dict[str, Any]:
        return {
            "material_name": material.get("Name", "--"),
            "material_percent": material.get("Percent", 0.0)
        }

    def translate_body_atmosphere_composition_fields(self, atmosphere: dict[str, Any]) -> dict[str, Any]:
        return {
            "constituent_name": atmosphere.get("Name"),
            "constituent_percent": atmosphere.get("Percent")
        }

    def translate_body_composition_fields(self, body_comp: dict[str, Any]) -> dict[str, Any]:
        return {
            "percentage_ice": body_comp["Ice"] * 100,
            "percentage_rock": body_comp["Rock"] * 100,
            "percentage_metal": body_comp["Metal"] * 100
        }

    def mark_all_bodies_found(self, event) -> bool:
        current_system = self._get_current_system(event)
        if current_system is None:
            return False

        already_complete = current_system["fss_complete"]

        current_system["fss_complete"] = True
        if current_system["system_body_count"] is None:
            current_system["system_body_count"] = event.get("Count")
        return not already_complete

    def record_dss_complete(self, event) -> bool:
        """
        It's in the name, my dude.

        Processes an "SAAScanComplete" journal event for the specified body
        within the current system.

        Args:
            event: Parsed Elite Dangerous journal event containing DSS
                completion data.

        Returns:
            True if the DSS scan was applied to the current survey state;
            otherwise False.
        """
        current_system = self._get_current_system(event)
        if current_system is None:
            return False

        body_id = event.get("BodyID")
        if body_id is None:
            return False

        body = current_system["bodies"].setdefault(body_id, {})
        body["body_id"] = body_id
        if "BodyName" in event:
            body["body_name"] = event.get("BodyName")

        body["body_dss_scan_complete"] = True
        return True

    def translate_body_genus_fields(self, genus: dict[str, Any]) -> dict[str, Any]:
        return {
            "body_genus": genus.get("Genus", "--"),
            "body_genus_localised": genus.get("Genus_Localised", "--"),
        }

    def record_saa_signals(self, event) -> bool:
        """
        Processes an "SAASignalsFound" journal event for the specified body
        within the current system.

        Args:
            event: Parsed Elite Dangerous journal event containing exobio
                data.

        Returns:
            True if the SAASignalsFound was applied to the current survey state;
            otherwise False.
        """
        current_system = self._get_current_system(event)
        if current_system is None:
            return False

        body_id = event.get("BodyID")
        if body_id is None:
            logger.warning("SAASignalsFound event received without BodyID.")
            return False

        body = current_system["bodies"].setdefault(body_id, {})
        body["body_id"] = body_id
        body["body_name"] = event.get("BodyName")

        body["body_signals"] = [
            self.translate_body_signal_fields(signal)
            for signal in event.get("Signals", [])
        ]

        body["body_genuses"] = [
            self.translate_body_genus_fields(genus)
            for genus in event.get("Genuses", [])
        ]
        return True

    def translate_scan_timestamp(self, timestamp) -> int:
        epoch_format = int(datetime.timestamp(datetime.fromisoformat(timestamp)))
        return epoch_format

    def record_organic_scans(self, event) -> bool:
        current_system = self._get_current_system(event)
        if current_system is None:
            return False

        body_id = event.get("Body")
        if body_id is None:
            logger.warning("ScanOrganic event received without Body.")
            return False

        exo_scan_iso_timestamp = event.get("timestamp")
        if not exo_scan_iso_timestamp:
            logger.warning(
                "ScanOrganic event received without a timestamp. "
                "BodyID: %s. Event ignored.",
                body_id
            )
            return False

        exo_scan_timestamp = self.translate_scan_timestamp(exo_scan_iso_timestamp)

        body = current_system["bodies"].setdefault(body_id, {})
        body["body_id"] = body_id

        exobio_scans = body.get("exobio_scans")

        if exobio_scans is None:
            exobio_scans = []
            body["exobio_scans"] = exobio_scans

        scan_record = {
            "exo_scan_timestamp": exo_scan_timestamp,
            "exo_scan_type": event.get("ScanType", "--"),
            "exo_genus": event.get("Genus", "--"),
            "exo_genus_localised": event.get("Genus_Localised", "--"),
            "exo_species": event.get("Species", "--"),
            "exo_species_localised": event.get("Species_Localised", "--"),
            "exo_variant": event.get("Variant", "--"),
            "exo_variant_localised": event.get("Variant_Localised", "--"),
            "exo_was_logged": event.get("WasLogged", False),
        }

        if scan_record in exobio_scans:
            return False

        exobio_scans.append(scan_record)

        return True

    def record_nsp_discovered(self, event) -> bool:
        current_system = self._get_current_system(event)
        if current_system is None:
            return False

        system_address = event.get("SystemAddress")
        if system_address is None:
            logger.error(
                "SystemAddress not in event."
            )
            return False

        iso_timestamp = event.get("timestamp")
        if iso_timestamp is None:
            logger.error(
                "timestamp not in event."
            )
            return False
        epoch_timestamp = self.translate_scan_timestamp(iso_timestamp)

        system_nsp_scans = current_system.get("system_nsp")

        if system_nsp_scans is None:
            system_nsp_scans = []
            current_system["system_nsp"] = system_nsp_scans

        nsp_record = {
            "system_nsp_timestamp": epoch_timestamp,
            "system_nsp_address": system_address,
            "system_nsp_signal_name": event.get("SignalName"),
            "system_nsp_signal_name_localised": event.get("SignalName_Localised")
        }

        print(nsp_record)

        system_nsp_scans.append(nsp_record)

        return True

    def process_journal_event(self, event) -> bool:
        """
        One journal processor to rule them all.

        Processes supported Elite Dangerous journal events and applies
        their data to the current survey state. FSDJump is currently
        handled separately.

        Args:
            event (dict[str, Any]): Parsed Elite Dangerous journal event.

        Returns:
            bool: True if the event updated survey state; otherwise False.
        """
        event_type = event.get("event")
        if event_type == "FSSDiscoveryScan":
            return self.record_discovery_scan(event)

        elif event_type == "Scan":
            if event.get("Subclass") is not None:
                return self.record_stellar_body(event)

            return self.record_body_scan(event)

        elif event_type == "ScanBaryCentre":
            return self.record_barycentre_scan(event)

        elif event_type == "FSSBodySignals":
            return self.record_body_signals(event)

        elif event_type == "SAAScanComplete":
            return self.record_dss_complete(event)

        elif event_type == "SAASignalsFound":
            return self.record_saa_signals(event)

        elif event_type == "ScanOrganic":
            return self.record_organic_scans(event)

        elif event_type == "FSSAllBodiesFound":
            return self.mark_all_bodies_found(event)

        elif event_type == "FSSSignalDiscovered":
            signal_name = event.get("SignalName")
            if signal_name in ("$Fixed_Event_Life_Cloud;", "$Fixed_Event_Life_Ring;"):
                return self.record_nsp_discovered(event)

        return False

    def translate_body_scalar_fields(self, event: dict[str, Any]) -> dict[str, Any]:
        field_map = {
            "BodyID": "body_id",
            "BodyName": "body_name",
            "MassEM": "body_mass",
            "StellarMass": "body_mass",
            "StarType": "body_star_type",
            "TerraformState": "body_terraform_state",
            "Periapsis": "body_periapsis",
            "SurfaceTemperature": "body_surface_temperature",
            "WasDiscovered": "body_was_discovered",
            "WasMapped": "body_was_mapped",
            "WasFootfalled": "body_was_footfalled",
            "TidalLock": "body_tidal_lock",
            "Atmosphere": "body_atmosphere",
            "AtmosphereType": "body_atmosphere_type",
            "Volcanism": "body_volcanism",
            "Radius": "body_radius",
            "SurfaceGravity": "body_surface_gravity",
            "SurfacePressure": "body_surface_pressure",
            "SemiMajorAxis": "body_semi_major_axis",
            "Eccentricity": "body_eccentricity",
            "OrbitalInclination": "body_orbital_inclination",
            "OrbitalPeriod": "body_orbital_period",
            "AscendingNode": "body_ascending_node",
            "MeanAnomaly": "body_mean_anomaly",
            "RotationPeriod": "body_rotational_period",
            "AxialTilt": "body_axial_tilt",
            "DistanceFromArrivalLS": "body_distance_from_arrival",
            "Landable": "body_landable",
        }

        return {
            translated_key: event[journal_key]
            for journal_key, translated_key in field_map.items()
            if journal_key in event
        }


class SurveyDataBuilder:
    """
    Builds consumable survey-data records from the current SurveyDataAggregator.

    Reads the current system survey state and constructs the structured
    system record used by Caspian Surveyor, including system-level data,
    derived summary statistics, and nested body records.

    SurveyDataBuilder does not process Elite Dangerous journal events
    directly. Journal events are first applied to SurveyDataAggregator, which this
    class then uses as the source for building output records.
    """
    def __init__(self, survey_data_aggregator):
        self.survey_data_aggregator = survey_data_aggregator

    def build_system_record(self) -> FullStarSystemPayload | None:
        """
        Builds the output record for the current system survey state.

        Constructs the system-level record, generates the system summary with
        build_system_summary(), and converts each stored body into an output
        record using build_body_record().

        Returns:
            The completed current-system record, or None if no current system
            survey state exists.

        """
        current_system = self.survey_data_aggregator.current_system
        if current_system is None:
            return None

        system_info = self.build_system_info(current_system)
        system_summary = self.build_system_summary(current_system)

        bodies = {}
        for body_id, body in current_system["bodies"].items():
            bodies[body_id] = self.build_body_record(body)

        barycentres = {}

        current_system_barycentres = current_system.get("barycentres")

        if current_system_barycentres is not None:
            for body_id, barycentre in current_system_barycentres.items():
                barycentres[body_id] = self.build_barycentre_record(barycentre)

        return FullStarSystemPayload(
            schema_version=1,
            system=system_info,
            summary=system_summary,
            bodies=bodies,
            barycentres=barycentres
        )

    def build_system_info(self, current_system: dict[str, Any]) -> SystemInfo:
        return SystemInfo(
            system_name=current_system["system_name"],
            system_address=current_system["system_address"],
            system_position=current_system["system_position"],
            system_body_count=current_system["system_body_count"],
            system_nsp=current_system["system_nsp"]
        )

    def build_system_summary(self, current_system: dict[str, Any]) -> SystemSummaryInfo:
        """
        Builds derived summary statistics for the current system survey state.

        Examines the bodies stored in the current SurveyDataAggregator and calculates
        counts used by build_system_record(), such as planet classifications,
        terraformable bodies, and landable bodies.

        Returns:
            The completed SystemSummaryInfo containing derived survey
            statistics and FSS completion status.
        """
        system_fss_complete = current_system["fss_complete"]
        bodies = current_system["bodies"]
        system_summary = SystemSummaryInfo(
            system_scan_record_count=len(bodies),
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
            system_fss_complete=system_fss_complete
        )

        for body in bodies.values():
            if body.get("body_star_type"):
                system_summary.system_star_count += 1
                continue

            planet_class = body.get("body_planet_class")
            if planet_class is None:
                body_name = body.get("body_name", "")
                if "Belt Cluster" in body_name:
                    system_summary.system_belt_cluster_count += 1
                else:
                    system_summary.system_unknown_scan_object_count += 1
                    print("UNCLASSIFIED SCAN:", body.get("body_id"), body.get("body_name"))
                continue

            system_summary.system_planet_count += 1
            if body.get("body_landable"):
                system_summary.system_landable_body_count += 1

            terraformable = (body.get("body_terraform_state") == "Terraformable")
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

    def build_body_record(self, body: dict[str, Any]) -> CelestialBody:
        """
        Builds an output record for a single body in the current survey state.

        Transforms body data stored by SurveyDataAggregator into the body-record structure
        used by build_system_record().

        Args:
            body: Survey-state dictionary containing data for a single body.

        Returns:
            The completed body-record dictionary.
        """
        if "body_scan_timestamp" not in body:
            logger.error(
                "Missing body_scan_timestamp: "
                "BodyID=%s, BodyName=%s, AvailableKeys=%s",
                body.get("body_id"),
                body.get("body_name"),
                sorted(body.keys()),
            )
        body_materials = body.get("body_materials")
        body_atmosphere_comp = body.get("body_atmosphere_composition")
        body_signals = body.get("body_signals")
        body_genuses = body.get("body_genuses")
        exobio_scans = body.get("exobio_scans")

        return CelestialBody(
            body_id=body["body_id"],
            body_name=body["body_name"],
            body_scan_timestamp=body.get("body_scan_timestamp", 0),
            body_mass=body.get("body_mass"),
            body_star_type=body.get("body_star_type"),
            body_parents=[BodyParentInfo(**parent) for parent in body.get("body_parents", [])],
            body_stellar=body.get("body_stellar"),
            body_planet_class=body.get("body_planet_class"),
            body_terraform_state=body.get("body_terraform_state"),
            body_materials=([BodyMaterialInfo(**material)
                            for material in body_materials]
                            if isinstance(body_materials, list)
                            else None
                        ),
            body_periapsis=body.get("body_periapsis"),
            body_surface_temperature=body.get("body_surface_temperature"),
            body_was_discovered=body.get("body_was_discovered", False),
            body_was_mapped=body.get("body_was_mapped", False),
            body_was_footfalled=body.get("body_was_footfalled", False),
            body_tidal_lock=body.get("body_tidal_lock", False),
            body_composition=body.get("body_composition"),
            body_atmosphere=body.get("body_atmosphere"),
            body_atmosphere_type=body.get("body_atmosphere_type"),
            body_atmosphere_composition=([BodyAtmosphereComposition(**constituent)
                                          for constituent in body_atmosphere_comp]
                                          if isinstance(body_atmosphere_comp, list)
                                          else None
                                          ),
            body_volcanism=body.get("body_volcanism"),
            body_radius=body.get("body_radius"),
            body_surface_gravity=body.get("body_surface_gravity"),
            body_surface_pressure=body.get("body_surface_pressure"),
            body_semi_major_axis=body.get("body_semi_major_axis"),
            body_eccentricity=body.get("body_eccentricity"),
            body_orbital_inclination=body.get("body_orbital_inclination"),
            body_orbital_period=body.get("body_orbital_period"),
            body_ascending_node=body.get("body_ascending_node"),
            body_mean_anomaly=body.get("body_mean_anomaly"),
            body_rotational_period=body.get("body_rotational_period"),
            body_axial_tilt=body.get("body_axial_tilt"),
            body_distance_from_arrival=body.get("body_distance_from_arrival"),
            body_signals=([BodySignalInfo(**signal)
                            for signal in body_signals]
                            if isinstance(body_signals, list)
                            else None
                        ),
            body_dss_scan_complete=body.get("body_dss_scan_complete", False),
            body_landable=body.get("body_landable", False),
            body_genuses=([BodyGenusInfo(**genus)
                            for genus in body_genuses]
                            if isinstance(body_genuses, list)
                            else None
                        ),
            exobio_scans=([ExoBioScanInfo(**exoscan)
                            for exoscan in exobio_scans]
                            if isinstance(exobio_scans, list)
                            else None
                        )
        )

    def build_barycentre_record(self, barycentre: dict[str, Any]) -> BarycentreInfo:
        return BarycentreInfo(
            system_address=barycentre["system_address"],
            body_id=barycentre["body_id"],
            scan_timestamp=barycentre["scan_timestamp"],
            semi_major_axis=barycentre["semi_major_axis"],
            eccentricity=barycentre["eccentricity"],
            orbital_inclination=barycentre["orbital_inclination"],
            periapsis=barycentre["periapsis"],
            orbital_period=barycentre["orbital_period"],
            ascending_node=barycentre["ascending_node"],
            mean_anomaly=barycentre["mean_anomaly"]
        )


class StateRecovery:
    """
    Reconstructs the current system survey state from Elite Dangerous
    journal history.

    Identifies the oldest relevant journal containing the current system,
    initializes survey state from that journal, and replays supported
    journal events forward chronologically through subsequent matching
    journals.
    """
    def __init__(self):
        self.survey_data_aggregator = SurveyDataAggregator()

    def find_oldest_matching_journal_index(self, latest_journal_events: list[dict]) -> int:
        current_system_address = latest_journal_events[0].get("SystemAddress")
        oldest_matching_index = 0
        journal_index = 1

        while True:
            journal_file = Journal.get_journal_file_by_index(journal_index)
            if journal_file is None:
                break

            journal_events = Journal.get_reconstruction_start_events(journal_file)
            if not journal_events:
                journal_index += 1
                continue

            journal_system_address = journal_events[0].get("SystemAddress")
            if journal_system_address != current_system_address:
                break

            oldest_matching_index = journal_index
            journal_index += 1
        return oldest_matching_index

    def recover_current_system_state(
            self,
            latest_journal_events,
            archived_payload: FullStarSystemPayload | None = None
    ) -> dict[str, Any] | None:
        """
        Loops from the returned value of find_oldest_matching_journal_index(),
        if the value is not None, and reconstructs system data from events within
        journal[index] -> latest journal.

        Args:
            latest_journal_events: Parsed journal events for the current system,
            returned by get_latest_system_events()

        Returns:
            reconstructed current system state as dict
        """
        if not latest_journal_events:
            return None

        oldest_matching_index = self.find_oldest_matching_journal_index(latest_journal_events)
        if oldest_matching_index is None:
            return None

        for journal_index in range(oldest_matching_index, -1, -1):
            journal_file = Journal.get_journal_file_by_index(journal_index)
            if journal_file is None:
                return None

            journal_events = Journal.get_reconstruction_start_events(journal_file)
            if not journal_events:
                continue

            if journal_index == oldest_matching_index:
                self.survey_data_aggregator.begin_system(journal_events[0])

                if archived_payload is not None:
                    self.survey_data_aggregator.restore_archived_system(
                        archived_payload
                    )

            self.replay_system_events(self.survey_data_aggregator, journal_events[1:])

        return self.survey_data_aggregator.current_system

    def replay_system_events(self, survey_data_aggregator, events) -> None:
        """
        Replays Elite Dangerous journal events into the current survey state.

        Called by recover_current_system_state() to process journal events in
        chronological order. Each event is passed to process_journal_event(),
        which applies supported event data to the supplied SurveyDataAggregator instance.

        Args:
            survey_data_aggregator: SurveyDataAggregator instance being reconstructed.
            events: Parsed Elite Dangerous journal events to replay.

        Returns:
            None.
        """
        for event in events:
            survey_data_aggregator.process_journal_event(event)

if __name__ == "__main__":
    from caspian_surveyor.runtime.cs_runtime import load_current_system_record
    from pprint import pprint

    current_system = load_current_system_record()

    pprint(current_system, sort_dicts=False)