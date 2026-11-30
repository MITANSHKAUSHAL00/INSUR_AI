"""
Canonical Insurance Taxonomy shared across ML models, policies, agents, API, and frontend.
"""

INSURANCE_TYPES = ['Health', 'Motor', 'Travel', 'Property']

CANONICAL_CATEGORIES = {
    'Health': [
        'Hospitalization',
        'Surgery',
        'Outpatient',
        'Dental',
        'Vision',
        'Prescription',
    ],
    'Motor': [
        'Accident',
        'Theft',
        'Windscreen Damage',
        'Natural Disaster',
        'Third-party Liability',
    ],
    'Travel': [
        'Trip Cancellation',
        'Baggage Loss',
        'Medical Emergency',
        'Flight Delay',
        'Passport Loss',
    ],
    'Property': [
        'Fire Damage',
        'Flood Damage',
        'Theft',
        'Structural Damage',
        'Natural Disaster',
    ],
}

# Maps legacy or alternate category names to canonical taxonomy categories
CATEGORY_ALIASES = {
    'Health': {
        'inpatient care': 'Hospitalization',
        'inpatient': 'Hospitalization',
        'hospital stay': 'Hospitalization',
        'icu': 'Hospitalization',
        'diagnostic tests': 'Outpatient',
        'diagnostics': 'Outpatient',
        'opd': 'Outpatient',
        'consultation': 'Outpatient',
        'pharmacy': 'Prescription',
        'medicines': 'Prescription',
        'surgical': 'Surgery',
    },
    'Motor': {
        'collision': 'Accident',
        'accidental damage': 'Accident',
        'vehicle damage': 'Accident',
        'frontal impact': 'Accident',
        'bumper damage': 'Accident',
        'windscreen': 'Windscreen Damage',
        'windshield': 'Windscreen Damage',
        'glass damage': 'Windscreen Damage',
        'third party liability': 'Third-party Liability',
        'third-party': 'Third-party Liability',
    },
    'Travel': {
        'flight cancellation': 'Trip Cancellation',
        'trip interruption': 'Trip Cancellation',
        'flight delay / cancellation': 'Trip Cancellation',
        'airline operational failure': 'Trip Cancellation',
        'luggage loss': 'Baggage Loss',
        'loss of passport': 'Passport Loss',
    },
    'Property': {
        'water leakage': 'Flood Damage',
        'water damage': 'Flood Damage',
        'gas leak explosion': 'Fire Damage',
        'electrical fire': 'Fire Damage',
        'kitchen fire': 'Fire Damage',
        'burglary': 'Theft',
    },
}

# Category-specific and insurance-type document checklists
# Each item has: doc_type_id, name, core (bool), keywords (content/type indicators), categories (optional list)
DOCUMENT_CHECKLISTS = {
    'Health': [
        {
            'doc_type': 'discharge_summary',
            'name': 'Hospital admission and discharge summary',
            'core': True,
            'categories': ['Hospitalization', 'Surgery'],
            'keywords': ['discharge', 'admission', 'admitted', 'clinical summary', 'diagnosis', 'ward', 'inpatient'],
        },
        {
            'doc_type': 'hospital_bill',
            'name': 'Itemized hospital or clinic bill and payment receipt',
            'core': True,
            'categories': ['Hospitalization', 'Surgery', 'Outpatient', 'Dental', 'Vision'],
            'keywords': ['invoice', 'bill', 'receipt', 'charges', 'total', 'hospital', 'clinic', 'amount', 'paid'],
        },
        {
            'doc_type': 'prescription',
            'name': "Doctor's prescription and treatment notes",
            'core': True,
            'categories': ['Hospitalization', 'Surgery', 'Outpatient', 'Dental', 'Vision', 'Prescription'],
            'keywords': ['prescription', 'rx', 'doctor', 'physician', 'treatment', 'tablet', 'medication', 'dosage'],
        },
        {
            'doc_type': 'diagnostic_report',
            'name': 'Diagnostic and laboratory test reports',
            'core': False,
            'categories': ['Hospitalization', 'Surgery', 'Outpatient'],
            'keywords': ['diagnostic', 'laboratory', 'lab report', 'blood', 'pathology', 'scan', 'x-ray', 'xray', 'mri', 'ct'],
        },
        {
            'doc_type': 'pharmacy_bill',
            'name': 'Pharmacy bills and medicine invoices',
            'core': True,
            'categories': ['Prescription'],
            'keywords': ['pharmacy', 'chemist', 'medicine', 'drug', 'medication', 'bill', 'invoice'],
        },
        {
            'doc_type': 'claim_form',
            'name': 'Signed health insurance claim form',
            'core': False,
            'categories': ['Hospitalization', 'Surgery', 'Outpatient', 'Dental', 'Vision', 'Prescription'],
            'keywords': ['claim form', 'policyholder', 'signature', 'declaration'],
        },
    ],
    'Motor': [
        {
            'doc_type': 'rc_document',
            'name': 'Vehicle registration certificate (RC)',
            'core': True,
            'categories': ['Accident', 'Theft', 'Windscreen Damage', 'Natural Disaster', 'Third-party Liability'],
            'keywords': ['registration', 'rc book', 'chassis', 'engine number', 'vehicle', 'reg no'],
        },
        {
            'doc_type': 'driving_licence',
            'name': 'Valid driving licence of driver',
            'core': True,
            'categories': ['Accident', 'Third-party Liability'],
            'keywords': ['driving licence', 'driving license', 'dl no', 'driver', 'licence'],
        },
        {
            'doc_type': 'damage_photos',
            'name': 'Photographs of vehicle damage',
            'core': True,
            'categories': ['Accident', 'Windscreen Damage', 'Natural Disaster'],
            'keywords': ['photo', 'photograph', 'damage', 'image', 'picture', 'bumper', 'windscreen', 'dent'],
        },
        {
            'doc_type': 'repair_estimate',
            'name': 'Authorized workshop repair estimate or itemized invoice',
            'core': True,
            'categories': ['Accident', 'Windscreen Damage', 'Natural Disaster'],
            'keywords': ['repair', 'estimate', 'quotation', 'workshop', 'garage', 'parts', 'labour', 'labor', 'invoice'],
        },
        {
            'doc_type': 'police_fir',
            'name': 'Police FIR / incident report',
            'core': True,
            'categories': ['Theft', 'Third-party Liability'],
            'keywords': ['police', 'fir', 'first information report', 'station', 'complaint', 'panchnama'],
        },
    ],
    'Travel': [
        {
            'doc_type': 'booking_confirmation',
            'name': 'Flight / travel booking confirmation and itinerary',
            'core': True,
            'categories': ['Trip Cancellation', 'Baggage Loss', 'Medical Emergency', 'Flight Delay', 'Passport Loss'],
            'keywords': ['booking', 'itinerary', 'pnr', 'flight', 'ticket', 'reservation', 'passenger'],
        },
        {
            'doc_type': 'carrier_notice',
            'name': 'Carrier cancellation / delay / irregularity report',
            'core': True,
            'categories': ['Trip Cancellation', 'Baggage Loss', 'Flight Delay'],
            'keywords': ['cancellation', 'delay', 'pir', 'property irregularity', 'airline', 'carrier', 'notice'],
        },
        {
            'doc_type': 'refund_statement',
            'name': 'Cancellation invoice and carrier refund statement',
            'core': True,
            'categories': ['Trip Cancellation'],
            'keywords': ['refund', 'forfeited', 'cancellation charge', 'credit', 'settlement', 'statement'],
        },
        {
            'doc_type': 'expense_receipts',
            'name': 'Itemized receipts for claimed expenses',
            'core': True,
            'categories': ['Trip Cancellation', 'Baggage Loss', 'Medical Emergency', 'Flight Delay', 'Passport Loss'],
            'keywords': ['receipt', 'invoice', 'bill', 'hotel', 'hospital', 'medical', 'baggage', 'embassy'],
        },
        {
            'doc_type': 'passport_police_report',
            'name': 'Police report and embassy emergency certificate',
            'core': True,
            'categories': ['Passport Loss'],
            'keywords': ['passport', 'police', 'embassy', 'consulate', 'lost', 'report'],
        },
    ],
    'Property': [
        {
            'doc_type': 'property_ownership',
            'name': 'Property ownership / lease and policy schedule',
            'core': True,
            'categories': ['Fire Damage', 'Flood Damage', 'Theft', 'Structural Damage', 'Natural Disaster'],
            'keywords': ['ownership', 'deed', 'lease', 'property', 'title', 'tax', 'address', 'valuation'],
        },
        {
            'doc_type': 'damage_photos',
            'name': 'Photographs or video evidence of property damage',
            'core': True,
            'categories': ['Fire Damage', 'Flood Damage', 'Structural Damage', 'Natural Disaster'],
            'keywords': ['photo', 'photograph', 'damage', 'fire', 'flood', 'wall', 'roof', 'image'],
        },
        {
            'doc_type': 'contractor_estimate',
            'name': 'Contractor repair estimate or itemized invoice',
            'core': True,
            'categories': ['Fire Damage', 'Flood Damage', 'Structural Damage', 'Natural Disaster'],
            'keywords': ['contractor', 'repair', 'estimate', 'quote', 'quotation', 'invoice', 'bill', 'restoration'],
        },
        {
            'doc_type': 'incident_report',
            'name': 'Fire brigade / police / municipal incident report',
            'core': True,
            'categories': ['Fire Damage', 'Theft'],
            'keywords': ['fire brigade', 'police', 'fir', 'incident', 'report', 'burglary', 'noc'],
        },
        {
            'doc_type': 'inventory_proof',
            'name': 'Purchase receipts or stolen/damaged contents inventory',
            'core': False,
            'categories': ['Fire Damage', 'Flood Damage', 'Theft', 'Natural Disaster'],
            'keywords': ['inventory', 'purchase', 'receipt', 'proof', 'valuation', 'contents'],
        },
    ],
}


def is_valid_insurance_type(insurance_type: str) -> bool:
    return insurance_type in INSURANCE_TYPES


def normalize_category(insurance_type: str, category: str) -> str:
    """Normalize category name to canonical taxonomy where an alias exists."""
    if not category:
        return ''
    cleaned = category.strip()
    canonical_list = CANONICAL_CATEGORIES.get(insurance_type, [])
    for c in canonical_list:
        if c.lower() == cleaned.lower():
            return c
    aliases = CATEGORY_ALIASES.get(insurance_type, {})
    return aliases.get(cleaned.lower(), cleaned)


def is_valid_category(insurance_type: str, category: str) -> bool:
    norm = normalize_category(insurance_type, category)
    return norm in CANONICAL_CATEGORIES.get(insurance_type, [])


def get_document_checklist(insurance_type: str, claim_category: str = '') -> list[dict]:
    """Return applicable document checklist items for insurance_type and optional category."""
    items = DOCUMENT_CHECKLISTS.get(insurance_type, DOCUMENT_CHECKLISTS['Health'])
    norm_cat = normalize_category(insurance_type, claim_category) if claim_category else ''
    result = []
    for item in items:
        cats = item.get('categories', [])
        applies_to_cat = (not norm_cat) or (not cats) or (norm_cat in cats)
        is_core = item['core'] and applies_to_cat
        if applies_to_cat or not item['core']:
            result.append({
                'doc_type': item['doc_type'],
                'name': item['name'],
                'core': is_core,
                'keywords': item['keywords'],
                'applies_to_category': applies_to_cat,
            })
    return result
