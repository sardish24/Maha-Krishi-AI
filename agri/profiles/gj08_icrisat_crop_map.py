"""GJ08: ICRISAT 'Crop type mapping ... Gujarat State', Rabi 2019-20 - district tables 3 and 4.

Areas come from Sentinel-2 satellite classification (overall accuracy about 74 %, kappa 0.64, as the
report states), so every observation is labelled with that origin. Specs: configs/table_specs.yaml.
"""
from . import district_tables

NAME = "gj08_icrisat_district_tables"
SOURCE_ID = "GJ08"
AGENT = "document_agent"
MEDIA_TYPES = {"pdf"}


def matches(document: dict) -> bool:
    return district_tables.matches(document, SOURCE_ID)


def extract(document: dict):
    units, observations, rejected = district_tables.extract(document, SOURCE_ID, NAME)
    for obs in observations:
        obs.qualifiers["data_origin"] = "Sentinel-2 satellite classification (report: ~74 % overall accuracy)"
    return units, observations, rejected
