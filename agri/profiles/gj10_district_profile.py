"""GJ10: DES 'Districtwise Profile of Gujarat State, 2019' - tables 6-10 (configs/table_specs.yaml)."""
from . import district_tables

NAME = "gj10_district_tables"
SOURCE_ID = "GJ10"
AGENT = "document_agent"
MEDIA_TYPES = {"pdf"}


def matches(document: dict) -> bool:
    return district_tables.matches(document, SOURCE_ID)


def extract(document: dict):
    return district_tables.extract(document, SOURCE_ID, NAME)
