"""The nutrients HumanTwin reads from USDA FoodData Central (FDC), with the FDC nutrient ids that supply each one.

Where FDC has more than one way to report a nutrient, the ids are listed in order of preference; the first one present
for a food is used and its id is stored with the value (traceability). A nutrient that is absent for a food is simply
not stored: it stays unknown, never zero (FR10).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class NutrientDef:
    key: str
    label: str
    unit: str
    fdc_ids: tuple[int, ...]


NUTRIENTS: tuple[NutrientDef, ...] = (
    # Energy: 1008 = "Energy" (SR Legacy); Foundation Foods often report only the Atwater energies:
    # 2048 = "Energy (Atwater Specific Factors)", preferred over 2047 = "Energy (Atwater General Factors)".
    NutrientDef("energy_kcal", "Energy", "kcal", (1008, 2048, 2047)),
    NutrientDef("protein", "Protein", "g", (1003,)),
    NutrientDef("carbohydrate", "Carbohydrate", "g", (1005, 1050)),  # by difference, else by summation
    NutrientDef("fat", "Fat", "g", (1004, 1085)),  # total lipid, else total fat (NLEA)
    NutrientDef("saturated_fat", "Saturated fat", "g", (1258,)),
    NutrientDef("sugars", "Sugars", "g", (2000, 1063)),
    NutrientDef("fibre", "Fibre", "g", (1079, 2033)),
    NutrientDef("sodium", "Sodium", "mg", (1093,)),
    NutrientDef("potassium", "Potassium", "mg", (1092,)),
    NutrientDef("added_sugars", "Added sugars", "g", (1235,)),
    NutrientDef("trans_fat", "Trans fat", "g", (1257,)),
    NutrientDef("monounsaturated_fat", "Monounsaturated fat", "g", (1292,)),
    NutrientDef("polyunsaturated_fat", "Polyunsaturated fat", "g", (1293,)),
    NutrientDef("cholesterol", "Cholesterol", "mg", (1253,)),
    NutrientDef("calcium", "Calcium", "mg", (1087,)),
    NutrientDef("iron", "Iron", "mg", (1089,)),
    NutrientDef("magnesium", "Magnesium", "mg", (1090,)),
    NutrientDef("phosphorus", "Phosphorus", "mg", (1091,)),
    NutrientDef("zinc", "Zinc", "mg", (1095,)),
    NutrientDef("vitamin_a_rae", "Vitamin A (RAE)", "µg", (1106,)),
    NutrientDef("vitamin_c", "Vitamin C", "mg", (1162,)),
    NutrientDef("vitamin_d", "Vitamin D (D2 + D3)", "µg", (1114,)),
    NutrientDef("vitamin_k", "Vitamin K (phylloquinone)", "µg", (1185,)),
    NutrientDef("vitamin_b12", "Vitamin B12", "µg", (1178,)),
    NutrientDef("folate_dfe", "Folate (DFE)", "µg", (1190,)),
    NutrientDef("water", "Water", "g", (1051,)),
    NutrientDef("caffeine", "Caffeine", "mg", (1057,)),
    NutrientDef("alcohol", "Alcohol", "g", (1018,)),
)

BY_KEY = {n.key: n for n in NUTRIENTS}

# The nutrients shown on every meal and day (the rest appear on the detail screens).
CORE = ("energy_kcal", "protein", "carbohydrate", "fat", "saturated_fat", "sugars", "fibre", "sodium", "potassium")

# FDC unit names -> the unit we store. A row whose unit does not match the definition is skipped, not converted.
FDC_UNITS = {"KCAL": "kcal", "G": "g", "MG": "mg", "UG": "µg"}
