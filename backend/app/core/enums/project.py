from enum import Enum

class ProjectType(str, Enum):
    OIL_GAS_DRILLING = "oil_gas_drilling"
    OIL_GAS_PIPELINE = "oil_gas_pipeline"
    CIVIL_CONSTRUCTION = "civil_construction"
    CHEMICAL = "chemical"
    FOOD = "food"
    WATER = "water"
    AVIATION = "aviation"
    DEFENCE = "defence"

class CurrencyType(str, Enum):
    NGN = "ngn"
    USD = "usd"
