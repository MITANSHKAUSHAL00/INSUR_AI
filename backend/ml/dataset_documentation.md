# InsurAI Claim Classification Dataset Documentation

## 1. Provenance and Licensing
- **Dataset Type**: Synthetic Educational Demonstration Corpus (`synthetic_demo_v1`)
- **Generator Script**: `backend/ml/dataset_generator.py` (deterministic seed `42`)
- **Why Synthetic Data**: Public insurance repositories (such as Kaggle tabular fraud datasets or HuggingFace legal/PII corpora) do not provide a single legally shareable, multi-line Indian insurance claim text corpus simultaneously covering Health, Motor, Travel, and Property across all 21 canonical InsurAI categories. Real insurer claim notes are restricted under privacy laws (HIPAA/GDPR/DPDP).
- **Important Disclaimer**: This dataset is **synthetic demonstration data** created solely for academic evaluation of supervised NLP classification. It does **not** represent real policyholder records, real insurer claims, or actual claim approval/fraud outcomes.

## 2. Dataset Statistics
- **Total Unique Labelled Examples**: 3021
- **Distinct Scenario Families (`group_id`)**: 210 (used for leak-free grouped splitting)
- **Canonical Insurance Types**: 4 (`Health`, `Motor`, `Travel`, `Property`)
- **Canonical Claim Categories**: 21

### Distribution by Insurance Type
| Insurance Type | Sample Count |
|---|---|
| Health | 864 |
| Motor | 716 |
| Property | 715 |
| Travel | 726 |

### Distribution by Canonical Category
| Insurance Type | Category | Sample Count |
|---|---|---|
| Health | Dental | 143 |
| Health | Hospitalization | 149 |
| Health | Outpatient | 148 |
| Health | Prescription | 143 |
| Health | Surgery | 141 |
| Health | Vision | 140 |
| Motor | Accident | 146 |
| Motor | Natural Disaster | 143 |
| Motor | Theft | 146 |
| Motor | Third-party Liability | 142 |
| Motor | Windscreen Damage | 139 |
| Property | Fire Damage | 144 |
| Property | Flood Damage | 139 |
| Property | Natural Disaster | 146 |
| Property | Structural Damage | 144 |
| Property | Theft | 142 |
| Travel | Baggage Loss | 143 |
| Travel | Flight Delay | 148 |
| Travel | Medical Emergency | 147 |
| Travel | Passport Loss | 144 |
| Travel | Trip Cancellation | 144 |

## 3. Linguistic Diversity & Edge Cases Included
- Varied narrative voices: formal clinical/workshop reports, first-person policyholder narratives, and short 4–8 word terse descriptions.
- Cross-domain overlapping terminology: e.g., overseas hospitalization (`Travel::Medical Emergency`) vs domestic inpatient stay (`Health::Hospitalization`); vehicle theft (`Motor::Theft`) vs home burglary (`Property::Theft`); cyclone/flood vehicle damage (`Motor::Natural Disaster`) vs house storm damage (`Property::Natural Disaster` / `Flood Damage`).
- Natural spelling errors and transpositions injected into a subset of examples (e.g., `hospitl`, `windsheild`, `bagage`, `canceld`, `structral`).

## 4. Known Limitations
- Synthetic phrasing cannot fully capture the long-tail vocabulary, regional languages, and OCR noise of real production insurance claims.
- Category balance is intentionally uniform for demonstration; real-world claim streams are heavily skewed toward routine Outpatient, Minor Accident, and Flight Delay claims.
- Classification model probabilities reflect text similarity to training categories, **not** the probability that a claim is valid or covered.