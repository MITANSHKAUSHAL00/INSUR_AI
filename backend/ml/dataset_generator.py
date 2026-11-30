"""
Synthetic Demonstration Dataset Generator for InsurAI Claim Classification.

Generates a diverse, clearly labelled synthetic demonstration dataset (`dataset.csv`)
covering all 4 canonical insurance types (Health, Motor, Travel, Property) and
all 21 canonical claim categories, with explicit `group_id` tracking for leak-free
grouped train/validation/test splitting.

DISCLAIMER: This is a synthetic university demonstration dataset constructed for
supervised machine learning training and evaluation. It is NOT real insurance
company policyholder data.
"""

import os
import csv
import random
from pathlib import Path

ML_DIR = Path(__file__).resolve().parent
DATASET_PATH = ML_DIR / 'dataset.csv'
DOC_PATH = ML_DIR / 'dataset_documentation.md'

SEED = 42

# Each category has 10 distinct scenario families (group_id).
# Each family produces varied natural phrasing styles (formal, first-person, terse, detailed, ambiguous/overlapping).
SCENARIO_FAMILIES = {
    'Health': {
        'Hospitalization': [
            ("h_hosp_append", [
                "Patient admitted through emergency casualty with acute lower abdominal pain diagnosed as appendicitis requiring inpatient ward stay of {days} days.",
                "Emergency hospitalization at {hospital} for acute appendicitis and post-operative inpatient monitoring for {days} days.",
                "Admitted to general surgical ward overnight following sudden abdominal cramps; stayed {days} days with IV antibiotics.",
                "Inpatient bed occupancy and nursing care at {hospital} after severe stomach pain and emergency admission.",
                "Short note: {days}-day hospital admission for acute appendicitis, room charges and nursing care billed.",
            ]),
            ("h_hosp_pneumonia", [
                "Admitted to {hospital} intensive care unit with severe bacterial pneumonia and low oxygen saturation requiring {days} days inpatient care.",
                "My father was hospitalized for {days} days due to high fever, chest congestion, and pneumonia needing oxygen support.",
                "Inpatient medical ward admission for acute respiratory infection and intravenous antimicrobial therapy.",
                "Hospitalization claim for {days} nights stay in ICU and step-down ward for severe lung infection.",
                "Pneumonia inpatient admission at {hospital}, bed charges and oxygen therapy included.",
            ]),
            ("h_hosp_dengue", [
                "Hospitalized for {days} days at {hospital} after dengue fever caused dangerously low platelet count requiring transfusion.",
                "Sudden high fever and platelet drop led to urgent inpatient admission for {days} days under physician observation.",
                "Admitted to medical ward with dengue hemorrhagic symptoms, IV fluids, and continuous vital monitoring.",
                "Inpatient hospital stay for severe viral vector illness with daily hematology monitoring.",
                "Dengue admission {days} days ward stay and platelet support at {hospital}.",
            ]),
            ("h_hosp_cardiac", [
                "Rushed to cardiac care unit following acute chest pain and unstable angina; hospitalized for {days} days for stabilization.",
                "Emergency ICU admission at {hospital} after hypertensive crisis and abnormal ECG readings.",
                "Patient remained in intensive coronary care unit for {days} days under continuous telemetry monitoring.",
                "Chest tightness and shortness of breath required {days}-day inpatient cardiac observation.",
                "CCU inpatient hospitalization for acute arrhythmia monitoring and stabilization.",
            ]),
            ("h_hosp_fracture", [
                "Slipped on wet staircase at home and sustained hip fracture requiring {days}-day inpatient hospitalization and traction.",
                "Admitted to orthopedic ward after severe fall resulting in pelvic injury and {days} days bed rest.",
                "Emergency room admission converted to {days}-day inpatient stay for spinal trauma observation.",
                "Inpatient hospitalization for accidental fall injury, nursing care, and pain management.",
                "Orthopedic ward stay for {days} days after home fall injury.",
            ]),
            ("h_hosp_stroke", [
                "Admitted to neurology ICU after sudden slurred speech and transient ischemic attack for {days} days monitoring.",
                "Emergency hospitalization for acute neurological deficit requiring MRI and {days} days stroke unit stay.",
                "Patient kept under inpatient neurological observation following severe vertigo and weakness.",
                "Neuro ICU admission at {hospital} for {days} days with thrombolytic therapy.",
                "Stroke unit admission and {days} days inpatient rehabilitation support.",
            ]),
            ("h_hosp_pediatric", [
                "Child admitted to pediatric ward at {hospital} for {days} days with severe dehydration and acute gastroenteritis.",
                "My daughter needed {days} days inpatient hospitalization for febrile seizures and IV fluid resuscitation.",
                "Pediatric ICU admission for acute bronchiolitis and respiratory distress lasting {days} days.",
                "Overnight pediatric ward stay due to persistent vomiting and electrolyte imbalance.",
                "Pediatric inpatient admission {days} days for acute dehydration.",
            ]),
            ("h_hosp_renal", [
                "Hospitalized for {days} days with acute kidney injury and severe flank pain needing IV hydration.",
                "Admitted to nephrology ward at {hospital} for acute urinary sepsis and {days}-day inpatient antibiotic course.",
                "Inpatient care for {days} days following acute renal colic and obstructive uropathy.",
                "Emergency hospital admission due to acute pyelonephritis and high fever.",
                "Nephrology inpatient stay for {days} days at {hospital}.",
            ]),
            ("h_hosp_accident_overlap", [
                "Sustained head concussion and rib bruises in a roadside bicycle tumble; admitted to local hospital ward for {days} days observation.",
                "Pedestrian fall on uneven pavement caused shoulder dislocation and {days}-day hospital admission.",
                "Injured during domestic ladder collapse; hospitalized for {days} days for internal trauma monitoring.",
                "Emergency ward admission after sports field collision causing mild concussion.",
                "Hospital stay of {days} days after accidental fall at residence.",
            ]),
            ("h_hosp_typhoid", [
                "Admitted for {days} days at {hospital} for enteric typhoid fever unresponsive to oral therapy.",
                "Persistent high-grade fever led to inpatient admission and intravenous ceftriaxone for {days} days.",
                "Inpatient hospitalization for severe gastrointestinal infection and high fever.",
                "Ward admission for {days} days due to complicated typhoid and dehydration.",
                "Typhoid inpatient ward stay {days} days at {hospital}.",
            ]),
        ],
        'Surgery': [
            ("h_surg_ortho", [
                "Underwent arthroscopic ACL ligament reconstruction surgery of right knee under spinal anesthesia at {hospital}.",
                "Total knee replacement surgical procedure performed for severe osteoarthritis including prosthesis and OT charges.",
                "Orthopedic surgeon performed open reduction and internal fixation with titanium plate for fractured radius.",
                "My brother had emergency shoulder tendon repair surgery and theater consumables billed.",
                "Knee arthroscopy and meniscus repair operation at {hospital}.",
            ]),
            ("h_surg_cardiac", [
                "Completed coronary artery bypass grafting surgery (CABG) with heart-lung machine and surgeon team fees.",
                "Emergency angioplasty and drug-eluting stent surgical procedure for blocked coronary artery.",
                "Heart valve replacement operation performed in cardiothoracic operating theater at {hospital}.",
                "Surgical pacemaker implantation procedure for complete heart block.",
                "Coronary stenting surgical intervention and OT charges.",
            ]),
            ("h_surg_gallbladder", [
                "Laparoscopic cholecystectomy surgery performed to remove symptomatic gallstones under general anesthesia.",
                "Keyhole gallbladder removal operation at {hospital} including anesthetist and OT charges.",
                "Scheduled laparoscopic surgical excision of gallbladder after recurrent biliary colic.",
                "Minimally invasive cholecystectomy procedure in surgical theater.",
                "Laparoscopic gallbladder surgery and surgeon fee.",
            ]),
            ("h_surg_hernia", [
                "Surgical inguinal hernia repair with polypropylene mesh placement at {hospital}.",
                "Completed laparoscopic umbilical hernia operation under general anesthesia.",
                "Hernioplasty surgical procedure performed by general surgeon with theater charges.",
                "Emergency operation for strangulated abdominal hernia.",
                "Mesh hernia repair surgery at {hospital}.",
            ]),
            ("h_surg_neuro", [
                "Microdiscectomy spine surgery performed for lumbar disc prolapse causing nerve compression.",
                "Neurosurgical craniotomy operation to evacuate subdural hematoma at {hospital}.",
                "Spinal decompression surgical procedure with neurosurgeon and neuromonitoring charges.",
                "Cervical spine fusion surgery after severe disc herniation.",
                "Lumbar disc surgery in neuro OT.",
            ]),
            ("h_surg_ent", [
                "Functional endoscopic sinus surgery (FESS) performed to clear chronic nasal polyps.",
                "Tonsillectomy and septoplasty surgical procedure under general anesthesia at {hospital}.",
                "Tympanoplasty ear drum repair surgery in ENT operating room.",
                "Microsurgical thyroidectomy operation for benign thyroid nodule.",
                "ENT sinus operation and anesthesia charges.",
            ]),
            ("h_surg_oncology", [
                "Surgical tumor excision and sentinel lymph node biopsy performed at {hospital} oncology OT.",
                "Wide local surgical resection of benign soft tissue mass under anesthesia.",
                "Laparoscopic colectomy surgery performed by surgical oncology team.",
                "Excision biopsy and reconstructive surgical closure in theater.",
                "Oncology tumor resection surgery billed.",
            ]),
            ("h_surg_gyne", [
                "Laparoscopic myomectomy surgery to remove uterine fibroids at {hospital}.",
                "Surgical ovarian cystectomy operation performed under general anesthesia.",
                "Minimally invasive hysterectomy surgical procedure with OT and surgeon fees.",
                "Emergency surgical intervention for ectopic pregnancy.",
                "Laparoscopic gynecological surgery at {hospital}.",
            ]),
            ("h_surg_uro", [
                "Ureteroscopic laser lithotripsy surgery to fragment impacted kidney stone.",
                "TURP urological surgical procedure performed under spinal anesthesia at {hospital}.",
                "Percutaneous nephrolithotomy operation for large renal calculus.",
                "Endoscopic bladder stone removal surgery in urology theater.",
                "Laser kidney stone surgical removal.",
            ]),
            ("h_surg_cleft_trauma", [
                "Reconstructive tendon and nerve repair surgery on crushed fingers after machinery mishap.",
                "Maxillofacial surgical plating of fractured jawbone at {hospital}.",
                "Emergency surgical debridement and skin grafting following severe burn injury.",
                "Vascular surgical repair of lacerated brachial artery.",
                "Emergency trauma reconstructive operation.",
            ]),
        ],
        'Outpatient': [
            ("h_opd_consult", [
                "Routine outpatient physician consultation for persistent cough and seasonal allergies at {clinic}.",
                "Visited specialist cardiologist OPD clinic for hypertension follow-up and blood pressure check.",
                "Outpatient orthopedic consultation for mild lower back strain without hospital stay.",
                "Walk-in clinic doctor visit for earache and throat examination.",
                "OPD doctor consultation fee at {clinic}.",
            ]),
            ("h_opd_labs", [
                "Outpatient blood tests including CBC, lipid profile, HbA1c, and thyroid panel at diagnostic center.",
                "Routine pathology lab workup and urine culture ordered during annual outpatient checkup.",
                "Liver function and kidney function blood diagnostics performed as daycare outpatient.",
                "Diagnostic blood sample collection and laboratory test charges.",
                "Blood test and pathology lab bill.",
            ]),
            ("h_opd_imaging", [
                "Outpatient MRI scan of lumbar spine and digital X-ray at diagnostic imaging center.",
                "High-resolution CT chest scan and ultrasound abdomen done on outpatient basis.",
                "Echo-cardiogram and treadmill stress test conducted at outpatient diagnostics.",
                "Digital X-ray of wrist and ultrasound scan without admission.",
                "Outpatient CT and MRI diagnostic scan charges.",
            ]),
            ("h_opd_physio", [
                "Ten sessions of outpatient physiotherapy and ultrasonic heat therapy for frozen shoulder.",
                "Post-injury outpatient physical rehabilitation visits at {clinic}.",
                "Daycare physiotherapy sessions for cervical spondylosis pain management.",
                "Outpatient occupational therapy and electrotherapy sessions.",
                "Physiotherapy clinic visits for back pain.",
            ]),
            ("h_opd_derma", [
                "Outpatient dermatologist clinic visit for acute eczema flare-up and patch allergy testing.",
                "OPD skin specialist consultation and cryotherapy removal of plantar wart.",
                "Visited dermatology outpatient department for urticaria rash.",
                "Outpatient biopsy of suspicious mole at {clinic}.",
                "Dermatology OPD consultation and allergy test.",
            ]),
            ("h_opd_vaccine", [
                "Outpatient tetanus toxoid injection and wound dressing at neighborhood clinic.",
                "Routine outpatient immunization booster and physician examination.",
                "Minor daycare dressing change and suture removal at outpatient clinic.",
                "OPD vaccination and nurse dressing charges.",
                "Outpatient wound dressing visit.",
            ]),
            ("h_opd_neuro_consult", [
                "Outpatient neurologist consultation and EEG test for recurring migraines.",
                "Nerve conduction velocity test performed as outpatient at {clinic}.",
                "OPD follow-up with endocrinologist for diabetes management.",
                "Pulmonology outpatient spirometry lung function test.",
                "Specialist OPD consultation and EEG.",
            ]),
            ("h_opd_minor_er", [
                "Walk-in emergency clinic visit for minor ankle sprain; X-ray normal, discharged same hour with crepe bandage.",
                "Outpatient casualty visit for minor finger cut needing three stitches and tetanus shot.",
                "Same-day outpatient evaluation for mild food poisoning with oral rehydration.",
                "Brief OPD emergency room visit with no overnight bed charge.",
                "Walk-in clinic visit for minor sprain and X-ray.",
            ]),
            ("h_opd_ent_visit", [
                "Outpatient ENT clinic visit for ear wax removal and audiometry hearing test.",
                "Nasopharyngoscopy performed during outpatient ENT evaluation at {clinic}.",
                "OPD consultation for sinusitis with nasal swab test.",
                "Hearing test and ENT doctor consultation.",
                "Audiometry and ENT OPD visit.",
            ]),
            ("h_opd_wellness", [
                "Preventive outpatient master health checkup including ECG, blood sugar, and physician review.",
                "Annual outpatient diagnostic screening package at {clinic}.",
                "Comprehensive blood profile and chest X-ray during routine checkup.",
                "Regular checkup and diagnostic blood tests at clinic.",
                "Preventive OPD health checkup.",
            ]),
        ],
        'Dental': [
            ("h_dent_rct", [
                "Root canal treatment (RCT) on lower molar followed by ceramic crown fitting at dental clinic.",
                "Endodontic root canal therapy and dental X-ray for severe toothache and abscess.",
                "Underwent two-sitting root canal procedure and porcelain cap placement.",
                "Severe molar decay required root canal filling and crown.",
                "Dental root canal and crown charges.",
            ]),
            ("h_dent_extract", [
                "Surgical extraction of impacted lower wisdom tooth under local anesthesia at dental clinic.",
                "Removed fractured premolar tooth and sutured gum tissue at dentist office.",
                "Emergency tooth extraction for broken molar causing facial swelling.",
                "Impacted wisdom tooth removal and dental antibiotics.",
                "Wisdom tooth surgical extraction.",
            ]),
            ("h_dent_filling", [
                "Composite resin tooth fillings for three dental cavities and ultrasonic scaling.",
                "Dentist performed cavity restoration and periodontal deep gum cleaning.",
                "Tooth-colored dental filling for chipped front incisor.",
                "Gum flap cleaning and cavity fillings at dental care center.",
                "Dental cavity fillings and gum treatment.",
            ]),
            ("h_dent_trauma", [
                "Accidental fall chipped two upper front teeth requiring dental bonding and splinting.",
                "Emergency dental clinic repair of avulsed tooth and gum laceration after sports hit.",
                "Restorative dental bridge following accidental tooth loss.",
                "Fractured jaw tooth stabilization at emergency dentist.",
                "Accidental tooth fracture dental repair.",
            ]),
            ("h_dent_perio", [
                "Periodontal laser gum surgery for bleeding gums and receding gumline.",
                "Treatment of acute gingivitis and periodontal pocket curettage by dentist.",
                "Deep root planing and dental abscess drainage.",
                "Gum infection treatment and dental X-ray.",
                "Periodontal gum care at dental clinic.",
            ]),
            ("h_dent_pediatric", [
                "Pediatric dentist performed pulpotomy on decayed primary molar tooth.",
                "Child dental clinic visit for tooth extraction and space maintainer.",
                "Dental sealant and cavity filling for pediatric patient.",
                "Child toothache treatment at dental center.",
                "Pediatric dental filling and checkup.",
            ]),
            ("h_dent_prostho", [
                "Replacement of damaged dental crown and fixed bridgework on upper jaw.",
                "Dentist fitted temporary and permanent zirconia tooth crown after fracture.",
                "Broken partial denture repair and occlusal adjustment.",
                "Dental crown re-cementation and bite correction.",
                "Dental bridge and crown fitting.",
            ]),
            ("h_dent_xray", [
                "Full mouth OPG dental panoramic X-ray and orthodontic pain evaluation.",
                "CBCT 3D dental scan for buried canine tooth diagnosis.",
                "Periapical dental radiographs and dentist consultation.",
                "Dental diagnostic X-ray and tooth sensitivity treatment.",
                "Dental OPG scan and consultation.",
            ]),
            ("h_dent_abscess", [
                "Incision and drainage of painful periapical dental abscess with tooth root therapy.",
                "Severe gum swelling around wisdom tooth treated at emergency dental clinic.",
                "Oral surgeon drained infected tooth pocket and prescribed rinses.",
                "Acute dental infection drainage and medication.",
                "Dental abscess treatment.",
            ]),
            ("h_dent_tmj", [
                "Custom dental night-guard splint fabricated for severe bruxism and jaw joint pain.",
                "Dentist treated cracked tooth syndrome with onlay restoration.",
                "TMJ occlusal splint therapy at dental specialty clinic.",
                "Cracked molar tooth restoration at dentist.",
                "Dental splint and tooth restoration.",
            ]),
        ],
        'Vision': [
            ("h_vis_cataract", [
                "Phacoemulsification cataract surgery with foldable intraocular lens implant in left eye.",
                "Outpatient eye operation to remove cloudy cataract lens at ophthalmology center.",
                "Right eye cataract extraction and monofocal IOL implantation.",
                "Scheduled eye cataract surgery and post-op eye drops.",
                "Cataract eye surgery and IOL lens.",
            ]),
            ("h_vis_specs", [
                "Eye refraction test at optometrist and prescription eyeglasses with anti-glare lenses.",
                "Optometry checkup for blurred distance vision; purchased progressive spectacles.",
                "Ophthalmologist prescribed bifocal glasses after vision acuity screening.",
                "New prescription spectacles and contact lens fitting.",
                "Optometry eye exam and eyeglasses.",
            ]),
            ("h_vis_retina", [
                "Laser photocoagulation treatment for diabetic retinopathy and retinal tear.",
                "Intravitreal eye injection for macular edema at retina specialty clinic.",
                "Vitrectomy eye procedure for sudden retinal detachment and floaters.",
                "Ophthalmology OCT scan and laser retina repair.",
                "Retinal laser eye treatment.",
            ]),
            ("h_vis_glaucoma", [
                "Visual field perimetry test, intraocular pressure check, and glaucoma laser trabeculoplasty.",
                "Ophthalmologist evaluation for elevated eye pressure and optic nerve OCT.",
                "Glaucoma eye clinic visit and pressure-lowering eye therapy.",
                "Intraocular pressure monitoring and visual field test.",
                "Glaucoma eye exam and laser therapy.",
            ]),
            ("h_vis_infection", [
                "Ophthalmologist consultation for painful corneal abrasion and acute conjunctivitis.",
                "Slit-lamp eye examination to remove embedded metallic foreign speck from cornea.",
                "Emergency eye clinic visit for chemical splash irrigation and corneal healing.",
                "Uveitis eye inflammation checkup and slit-lamp exam.",
                "Corneal injury eye doctor visit.",
            ]),
            ("h_vis_lasik", [
                "Therapeutic corneal cross-linking (CXL) procedure for progressive keratoconus.",
                "Medical laser eye procedure to correct severe anisometropia prescribed by eye surgeon.",
                "Corneal topography mapping and therapeutic laser vision surgery.",
                "Keratoconus eye stabilization procedure.",
                "Therapeutic eye laser procedure.",
            ]),
            ("h_vis_pediatric", [
                "Pediatric ophthalmology checkup for child squint and amblyopia patching therapy.",
                "School vision screening showed myopia; optometrist fitted prescription glasses.",
                "Orthoptic eye muscle assessment and prescription lenses.",
                "Child eye exam and spectacles.",
                "Pediatric vision test and glasses.",
            ]),
            ("h_vis_pterygium", [
                "Surgical excision of ocular pterygium growth with conjunctival autograft.",
                "Daycare eye surgery to remove painful chalazion cyst on upper eyelid.",
                "Blocked tear duct probing procedure at eye hospital.",
                "Eyelid cyst removal at ophthalmology clinic.",
                "Daycare eyelid and pterygium eye procedure.",
            ]),
            ("h_vis_oct", [
                "Fundus fluorescein angiography and optical coherence tomography eye scan.",
                "Comprehensive dilated eye exam for sudden flashes and blurred vision.",
                "Ophthalmologist diagnostic retina imaging.",
                "Dilated eye fundus exam and OCT.",
                "Eye retina OCT scan.",
            ]),
            ("h_vis_dryeye", [
                "Specialized meibomian gland dysfunction evaluation and punctal plug insertion for severe dry eye.",
                "Ophthalmology clinic tear film osmolarity testing and prescription eye drops.",
                "Chronic blepharitis and dry eye treatment at vision center.",
                "Punctal plug dry eye procedure.",
                "Dry eye specialist consultation.",
            ]),
        ],
        'Prescription': [
            ("h_rx_chronic", [
                "Monthly pharmacy refill of prescribed insulin pens, metformin, and blood glucose test strips.",
                "Chemist invoice for 90-day supply of doctor-prescribed antihypertensive and statin tablets.",
                "Prescription medication refill for asthma inhalers and nebulizer capsules.",
                "Retail pharmacy bill for thyroid hormone and cholesterol medicines.",
                "Monthly chronic prescription medicines.",
            ]),
            ("h_rx_acute", [
                "Pharmacy bill for prescribed broad-spectrum antibiotics, antipyretics, and cough syrup after clinic visit.",
                "Purchased doctor-ordered antiviral tablets and oral rehydration sachets from chemist.",
                "Prescription drugs dispensed following dental infection treatment.",
                "Chemist invoice for post-op painkillers and antibiotic course.",
                "Prescribed antibiotics and pain medication bill.",
            ]),
            ("h_rx_biologic", [
                "Specialty pharmacy bill for prescribed biologic injection vials for rheumatoid arthritis.",
                "Doctor-prescribed immunosuppressive capsules and monthly drug monitoring refill.",
                "Chemotherapy oral prescription tablets dispensed by hospital pharmacy.",
                "Specialty prescription injection medication invoice.",
                "Biologic prescription medication refill.",
            ]),
            ("h_rx_epipen", [
                "Purchased prescribed epinephrine auto-injector and antihistamine tablets for severe peanut allergy.",
                "Pharmacy receipt for emergency steroid inhaler and allergy prescription.",
                "Chemist bill for prescribed anti-allergy nasal spray and tablets.",
                "Allergy prescription medications from pharmacy.",
                "Epinephrine auto-injector pharmacy receipt.",
            ]),
            ("h_rx_anticoag", [
                "Pharmacy invoice for prescribed blood thinner tablets and gastric PPI capsules.",
                "Post-cardiac prescription refill including antiplatelet and beta-blocker medication.",
                "Chemist bill for prescribed clot-prevention tablets.",
                "Cardiac prescription drug refill.",
                "Blood thinner pharmacy bill.",
            ]),
            ("h_rx_neuro", [
                "Monthly chemist receipt for prescribed anti-epileptic tablets and migraine triptans.",
                "Pharmacy bill for doctor-prescribed neuropathic pain medication.",
                "Prescription refill for parkinsonism tablets at local chemist.",
                "Neurology prescription medicine invoice.",
                "Anti-epileptic pharmacy refill.",
            ]),
            ("h_rx_derma_rx", [
                "Pharmacy bill for prescribed topical corticosteroid ointment and oral antifungal capsules.",
                "Chemist receipt for doctor-prescribed medicated dermatological creams.",
                "Prescription acne and eczema medication from pharmacy.",
                "Topical prescription ointment invoice.",
                "Prescribed skin medication bill.",
            ]),
            ("h_rx_eye_rx", [
                "Pharmacy invoice for prescribed prostaglandin glaucoma eye drops and antibiotic drops.",
                "Post-cataract prescription eye drop kit purchased from hospital pharmacy.",
                "Chemist bill for doctor-prescribed ophthalmic drops.",
                "Prescription eye drops pharmacy receipt.",
                "Glaucoma eye drop refill.",
            ]),
            ("h_rx_ortho_rx", [
                "Pharmacy receipt for prescribed calcium, vitamin D3, and anti-inflammatory gel after sprain.",
                "Chemist bill for doctor-ordered muscle relaxant tablets and analgesic patches.",
                "Post-fracture prescription supplements and analgesics.",
                "Orthopedic prescription medicines bill.",
                "Pain relief prescription pharmacy receipt.",
            ]),
            ("h_rx_pediatric_rx", [
                "Chemist bill for child's prescribed antibiotic suspension, fever syrup, and probiotic sachets.",
                "Pediatrician prescription medications purchased from pharmacy.",
                "Pharmacy invoice for pediatric nebulization respules and syrup.",
                "Child medicine prescription receipt.",
                "Pediatric pharmacy bill.",
            ]),
        ],
    },
    'Motor': {
        'Accident': [
            ("m_acc_rear", [
                "Rear-end vehicle collision at traffic signal causing crumpled trunk lid, rear bumper, and tail-lamp assembly.",
                "Another car rammed into the back of my sedan on {road}; boot door and exhaust damaged.",
                "Highway rear collision bent rear axle and shattered bumper sensors.",
                "Rear bumper and tailgate collision impact requiring workshop denting and painting.",
                "Rear-end car crash damaged bumper and boot.",
            ]),
            ("m_acc_front", [
                "Head-on low-speed collision at intersection damaged front grille, radiator, hood, and headlights.",
                "Car hit divider on {road}, crushing front bumper, AC condenser, and bonnet.",
                "Frontal impact collision deployed driver airbag and bent front chassis crossmember.",
                "Authorized garage estimate for front bumper, fender, and radiator replacement.",
                "Front-end car collision damaged hood and radiator.",
            ]),
            ("m_acc_side", [
                "Side-swipe impact while changing lanes dented both right-side doors and broke side mirror.",
                "Motorcycle skidded and hit passenger door panel of my SUV during lane merge.",
                "T-bone collision at crossroad crushed left B-pillar and front passenger door.",
                "Side door panel denting, repainting, and mirror assembly replacement.",
                "Side collision damaged car doors and wing mirror.",
            ]),
            ("m_acc_rollover", [
                "Vehicle skidded on wet asphalt near {road} and overturned into roadside ditch causing total structural damage.",
                "SUV rolled over after tire blowout on expressway; roof crushed and vehicle towed to workshop.",
                "High-speed highway skid led to vehicle rollover and severe suspension collapse.",
                "Vehicle overturned off highway embankment; awaiting total loss survey.",
                "Car rollover crash towed to service center.",
            ]),
            ("m_acc_twowheeler", [
                "Scooter slipped on gravel near {road} damaging front fork, handlebar, and mudguard.",
                "Motorcycle collision with parked van bent front rim, forks, and fuel tank.",
                "Two-wheeler accident at roundabout cracked fairing and headlight unit.",
                "Bike crashed on wet turn; front suspension and brake lever broken.",
                "Motorcycle accident damaged front fork and tank.",
            ]),
            ("m_acc_parking", [
                "Reversed into concrete pillar in basement parking lot crushing rear quarter panel and taillight.",
                "Delivery truck scraped my parked car while backing up, denting fender and alloy wheel.",
                "Garage pillar impact scraped left fender and broke headlamp housing.",
                "Parking lot collision damaged rear fender and sensor.",
                "Basement parking car scrape and dent.",
            ]),
            ("m_acc_animal", [
                "Stray bull suddenly crossed {road} at night; car struck animal damaging bumper, bonnet, and windshield.",
                "Swerved to avoid stray dog on state highway and hit roadside milestone.",
                "Night highway collision with stray cattle caused heavy front-end damage.",
                "Animal collision on highway damaged car front.",
                "Hit stray animal on {road}; bumper and grille broken.",
            ]),
            ("m_acc_pothole", [
                "Hit deep water-filled pothole on {road} damaging oil sump, lower control arm, and front alloy rim.",
                "Undercarriage struck raised manhole cover causing transmission housing crack and oil leak.",
                "Suspension strut and steering rack damaged after hitting unmarked road crater.",
                "Underbody engine oil sump and suspension damage from deep pothole.",
                "Pothole impact broke car alloy and oil sump.",
            ]),
            ("m_acc_fire_overlap", [
                "Short circuit in engine bay wiring harness caused localized fire under car hood while driving on {road}.",
                "Vehicle engine compartment caught fire after fuel line leak during highway commute.",
                "Electrical fire in car dashboard melted wiring loom and steering column.",
                "Car engine bay fire damaged bonnet and wiring.",
                "Vehicle wiring fire while driving.",
            ]),
            ("m_acc_pileup", [
                "Multi-car highway pileup in dense morning fog damaged both front hood and rear bumper of vehicle.",
                "Chain-reaction braking crash on expressway crushed front fender and rear trunk.",
                "Foggy morning pileup left car immobile and towed by crane.",
                "Multi-vehicle expressway collision damage.",
                "Highway fog pileup damaged car front and rear.",
            ]),
        ],
        'Theft': [
            ("m_thf_home", [
                "Locked hatchback stolen overnight from outside residential apartment gate; police FIR registered.",
                "My car was stolen from society open parking between midnight and 6 AM; keys still in my possession.",
                "Vehicle missing from driveway in the morning; CCTV shows unknown suspects breaking lock.",
                "Overnight theft of insured sedan from residential street.",
                "Car stolen from home parking; FIR filed.",
            ]),
            ("m_thf_bike", [
                "Motorcycle stolen from outside metro station parking stand despite steering lock; FIR lodged.",
                "Scooter went missing from market parking lot during evening shopping.",
                "Two-wheeler stolen outside office building; untraced report pending from police.",
                "Stolen motorbike from commercial parking.",
                "Bike stolen near railway station; FIR attached.",
            ]),
            ("m_thf_mall", [
                "SUV stolen from shopping mall surface parking area while family was inside.",
                "Car taken from restaurant valet lot by impersonator; police complaint filed.",
                "Four-wheeler stolen from hospital visitor parking zone.",
                "Vehicle theft from public market parking.",
                "SUV stolen from mall parking lot.",
            ]),
            ("m_thf_parts", [
                "Thieves stole catalytic converter, ECM module, and all four alloy wheels from parked car overnight.",
                "Car stereo navigation unit and battery stolen after breaking passenger lock.",
                "Side mirrors and spare tire stolen from vehicle parked in colony lane.",
                "Theft of vehicle ECM unit and wheels.",
                "Car battery and alloys stolen overnight.",
            ]),
            ("m_thf_snatch", [
                "Carjacking incident on {road} where armed assailants forced driver out and drove away with sedan.",
                "Driver robbed of vehicle keys at traffic halt and car taken away; police FIR filed.",
                "Highway vehicle snatching reported immediately to police helpline.",
                "Forcible motor vehicle theft on highway.",
                "Car snatched on {road}; FIR registered.",
            ]),
            ("m_thf_commercial", [
                "Parked pickup van stolen from warehouse loading yard overnight; GPS tracker disconnected.",
                "Insured delivery vehicle went missing from industrial estate parking.",
                "Theft of light commercial vehicle from depot.",
                "Van stolen from depot overnight.",
                "Commercial vehicle theft with FIR.",
            ]),
            ("m_thf_keyless", [
                "Relay attack keyless theft of SUV captured on street camera; vehicle untraceable.",
                "Thieves cloned smart key fob signal and drove off with parked car.",
                "Keyless entry vehicle stolen from curb overnight.",
                "Smart-key relay car theft.",
                "SUV stolen via keyless relay attack.",
            ]),
            ("m_thf_garage", [
                "Break-in at private car porch; lock cut and motorcycle stolen.",
                "Thieves broke residential gate padlock and stole parked sedan.",
                "Vehicle taken from unlocked home carport.",
                "Car stolen after residential gate break-in.",
                "Bike stolen from house porch.",
            ]),
            ("m_thf_hotel", [
                "Car stolen overnight from highway motel parking lot during outstation trip.",
                "SUV missing from hotel parking area in morning; local police FIR lodged.",
                "Outstation vehicle theft from lodge parking.",
                "Car stolen at hotel during road trip.",
                "Vehicle missing from motel parking.",
            ]),
            ("m_thf_recover_dmg", [
                "Stolen car recovered by police two weeks later with stripped interior, broken ignition, and missing tires.",
                "Recovered stolen motorcycle found abandoned with damaged engine and missing battery.",
                "Vehicle recovered after theft in stripped condition.",
                "Recovered stolen car with missing parts.",
                "Post-theft recovery damage to vehicle.",
            ]),
        ],
        'Windscreen Damage': [
            ("m_win_stone", [
                "Flying gravel kicked up by ahead truck on {road} cracked car front windshield glass.",
                "Pebble hit from passing tipper caused star-shaped crack spreading across front windscreen.",
                "Highway stone chip shattered laminated front windscreen of sedan.",
                "Front windshield cracked by stone on expressway.",
                "Windscreen glass cracked by flying gravel.",
            ]),
            ("m_win_rear", [
                "Rear defogger windshield glass shattered suddenly while driving over speed bump.",
                "Tempered rear windscreen broke completely into tiny glass pieces in parking.",
                "Back glass window of hatchback smashed by falling coconut.",
                "Rear windshield glass replacement needed.",
                "Back windscreen shattered in parking.",
            ]),
            ("m_win_side_glass", [
                "Front passenger side door window glass smashed by unknown vandals; nothing stolen from cabin.",
                "Quarter glass and driver window shattered during hail impact.",
                "Broken left side window glass requiring OEM glass and rubber beading.",
                "Car side window glass replacement.",
                "Door window glass shattered.",
            ]),
            ("m_win_sunroof", [
                "Panoramic sunroof glass panel cracked after heavy object fell from overhead bridge.",
                "Moonroof tempered glass shattered on highway.",
                "Car sunroof glass damaged and leaking.",
                "Cracked panoramic sunroof glass.",
                "Sunroof glass replacement claim.",
            ]),
            ("m_win_wiper", [
                "Faulty wiper arm snapped during heavy rain and scored deep arc crack on front windshield.",
                "Windshield glass chipped along lower edge leading to full vertical split.",
                "Wiper blade failure scratched and cracked front windscreen.",
                "Windshield vertical crack replacement.",
                "Front windscreen glass split.",
            ]),
            ("m_win_branch_small", [
                "Small falling tree twig struck car front windshield leaving spiderweb crack without body dent.",
                "Falling roof tile chipped only the car front windscreen glass.",
                "Windshield glass cracked by falling debris.",
                "Front glass spiderweb crack.",
                "Windscreen cracked by falling twig.",
            ]),
            ("m_win_seal", [
                "Stress crack developed across front windshield from corner pillar; full glass replacement quoted.",
                "Thermal stress cracked laminated windshield glass on parked SUV.",
                "Windscreen glass corner stress crack.",
                "Laminated windshield replacement.",
                "Front glass stress crack.",
            ]),
            ("m_win_cab", [
                "Highway debris struck front windscreen causing driver-side blind spot crack.",
                "Glass specialist quoted OEM acoustic windshield replacement.",
                "Driver-side windscreen crack obstructing view.",
                "OEM front windshield replacement.",
                "Cracked acoustic windscreen.",
            ]),
            ("m_win_cricket", [
                "Cricket ball hit parked sedan front windshield leaving large circular shatter mark.",
                "Stray baseball smashed rear windshield glass near playground.",
                "Ball impact cracked parked car windshield.",
                "Windscreen shattered by ball impact.",
                "Car front glass broken by cricket ball.",
            ]),
            ("m_win_sensor", [
                "Front windshield with rain-sensor mount cracked; requires glass replacement and ADAS calibration.",
                "ADAS camera windshield glass damaged by highway stone chip.",
                "Sensor-equipped windscreen replacement.",
                "Windshield glass and sensor recalibration.",
                "Cracked ADAS front windscreen.",
            ]),
        ],
        'Natural Disaster': [
            ("m_nat_flood", [
                "Heavy monsoon flash flooding submerged parked sedan up to dashboard level causing hydrostatic engine lock.",
                "Basement parking inundated during cloudburst; car ECU, carpets, and starter motor water-damaged.",
                "Vehicle stalled in waist-deep floodwater; water entered engine cylinders.",
                "Floodwater submerged parked car in society basement.",
                "Car hydrostatic lock from monsoon flood.",
            ]),
            ("m_nat_cyclone", [
                "Severe cyclone winds uprooted avenue tree onto parked SUV crushing roof, pillars, and hood.",
                "Cyclonic storm blew metal hoarding onto car causing severe roof and bonnet damage.",
                "Tree fell on insured car during coastal cyclone.",
                "Cyclone tree fall crushed vehicle roof.",
                "Storm tree damage to parked car.",
            ]),
            ("m_nat_hail", [
                "Severe hailstorm dented entire car roof, bonnet, and trunk lid with golf-ball sized hailstones.",
                "Unseasonal hailstorm left dozens of body dents across vehicle panels and shattered tail lamps.",
                "Hailstorm denting across car hood and roof.",
                "Vehicle body damaged by hailstorm.",
                "Hail dents on car panels.",
            ]),
            ("m_nat_landslide", [
                "Hillside landslide boulders struck car parked along mountain road crushing side panels and suspension.",
                "Mudslide debris buried lower half of SUV during monsoon travel.",
                "Falling rocks in landslide damaged vehicle body and windshield.",
                "Landslide boulder damage to car.",
                "Mudslide buried vehicle wheels and doors.",
            ]),
            ("m_nat_lightning", [
                "Nearby lightning strike during thunderstorm fried car electronic control unit and alternator.",
                "Thunderstorm surge damaged EV charging port and battery management electronics.",
                "Lightning surge damaged car electricals.",
                "Thunderstorm electrical damage to parked vehicle.",
                "Lightning strike fried vehicle ECU.",
            ]),
            ("m_nat_earthquake", [
                "Tremors during earthquake caused masonry parapet to collapse onto parked car.",
                "Earthquake wall collapse crushed vehicle hood and front axle.",
                "Seismic debris damaged parked sedan.",
                "Earthquake falling bricks crushed car.",
                "Building debris fell on car in earthquake.",
            ]),
            ("m_nat_river", [
                "Overflowing river bank swept parked jeep against embankment during flash flood.",
                "Sudden river surge inundated garage and submerged two-wheeler in silt.",
                "River floodwater swept and damaged vehicle.",
                "Flash flood silt damage to motorcycle.",
                "Flooded bike from river overflow.",
            ]),
            ("m_nat_wind_sand", [
                "Fierce dust storm hurled corrugated tin sheets against parked car slicing door and fender.",
                "Gale-force storm winds pushed parked car into concrete wall.",
                "Storm debris scratched and dented vehicle body.",
                "Gale wind debris hit parked car.",
                "Dust storm sheet metal damage to car.",
            ]),
            ("m_nat_wildfire", [
                "Forest wildfire embers ignited dry grass beside highway scorching parked vehicle tires and paint.",
                "Heat from nearby bushfire melted car tail lamps and bumper.",
                "Wildfire radiant heat damaged vehicle exterior.",
                "Bushfire scorched parked car body.",
                "Wildfire heat damage to vehicle.",
            ]),
            ("m_nat_sinkhole", [
                "Road collapsed into monsoon sinkhole dropping car front wheels and damaging chassis frame.",
                "Flash flood washed out culvert causing vehicle to drop and bend axle.",
                "Monsoon road cave-in damaged car underbody.",
                "Sinkhole collapse damaged vehicle chassis.",
                "Road washout damaged car suspension.",
            ]),
        ],
        'Third-party Liability': [
            ("m_tpl_pedestrian", [
                "Insured car accidentally struck a pedestrian at crosswalk causing leg fracture; third-party medical and legal claim filed.",
                "Pedestrian injured during low-speed turn; MACT third-party injury notice received.",
                "Third-party bodily injury claim after motorcycle brushed cyclist.",
                "Pedestrian hospital expense claim against vehicle policy.",
                "Third-party pedestrian injury liability claim.",
            ]),
            ("m_tpl_vehicle", [
                "My vehicle rear-ended a stationary taxi at signal; third-party owner claiming bumper and loss-of-earnings.",
                "Side collision damaged third-party delivery van; opposite party submitted workshop bill.",
                "Accident involved damage to another driver's SUV door and fender; third-party property damage claim.",
                "Third-party car repair liability after collision.",
                "Hit another car; third-party damage claim.",
            ]),
            ("m_tpl_property", [
                "Car skidded and crashed into shopfront shutter and glass display; shopkeeper claims structural repair.",
                "Lost control on turn and knocked down neighbor's brick boundary wall and electric meter box.",
                "Vehicle hit municipal streetlight pole and compound gate; third-party property claim raised.",
                "Damaged private shop shutter in car skid.",
                "Third-party wall damage liability claim.",
            ]),
            ("m_tpl_cyclist", [
                "Opened car door into path of oncoming cyclist causing fall, broken collarbone, and damaged bicycle.",
                "Collision with scooter rider at junction; third-party rider hospital bill submitted.",
                "Third-party two-wheeler rider injury and bike repair liability.",
                "Cyclist injured by car door opening.",
                "Third-party cyclist injury claim.",
            ]),
            ("m_tpl_mact", [
                "Received Motor Accident Claims Tribunal (MACT) summons for third-party passenger injury from highway crash.",
                "Legal notice from third-party claimant seeking compensation for disability after collision.",
                "Court notice for third-party bodily injury compensation.",
                "MACT third-party tribunal claim notice.",
                "Third-party legal liability compensation claim.",
            ]),
            ("m_tpl_commercial", [
                "Insured truck grazed roadside tea stall and parked auto-rickshaw causing third-party property damage.",
                "Auto-rickshaw damaged when insured SUV backed out; owner claiming repair charges.",
                "Third-party auto-rickshaw repair liability.",
                "Damaged roadside kiosk; third-party claim.",
                "Third-party commercial vehicle impact claim.",
            ]),
            ("m_tpl_animal_owner", [
                "Vehicle struck farmer's livestock cart on rural road; third-party cart and injury claim.",
                "Collision damaged third-party tractor trailer; owner filed police report and claim.",
                "Third-party cart damage claim on rural highway.",
                "Tractor trailer third-party collision liability.",
                "Rural road third-party property claim.",
            ]),
            ("m_tpl_gate", [
                "Truck backed into residential complex boom barrier and security cabin; RWA claims replacement cost.",
                "Damaged apartment society electronic gate during delivery entry.",
                "Third-party society gate damage liability.",
                "Crashed into toll plaza barrier arm.",
                "Third-party barrier repair claim.",
            ]),
            ("m_tpl_passenger", [
                "Pillion rider on third-party bike sustained wrist fracture in intersection crash.",
                "Third-party occupant in opposite car filed injury reimbursement claim.",
                "Opposite vehicle passenger injury liability.",
                "Third-party occupant medical claim.",
                "Intersection crash third-party injury.",
            ]),
            ("m_tpl_utility", [
                "Vehicle slid into telecom junction box and transformer fencing; utility company billed restoration.",
                "Knocked over fiber-optic street cabinet during skid; third-party utility claim.",
                "Third-party utility pole damage claim.",
                "Damaged street transformer fence.",
                "Utility property third-party liability.",
            ]),
        ],
    },
    'Travel': {
        'Trip Cancellation': [
            ("t_can_airline", [
                "International flight cancelled by airline due to crew strike and operational issues; non-refundable hotel forfeited.",
                "Carrier abruptly cancelled return leg from {city}; prepaid tour and hotel bookings lost.",
                "Airline grounded aircraft and cancelled itinerary; claiming non-refundable flight and hotel fees.",
                "Flight cancelled due to airline operational failure.",
                "Trip cancelled by carrier; hotel forfeited.",
            ]),
            ("t_can_medical_pre", [
                "Had to cancel upcoming Europe vacation two days before departure due to sudden acute appendicitis hospitalization.",
                "Family trip cancelled before travel date because traveler was hospitalized with severe pneumonia.",
                "Doctor advised against flying due to unexpected cardiac event; non-refundable airfare forfeited.",
                "Pre-trip medical emergency forced trip cancellation.",
                "Trip cancelled due to sudden illness before departure.",
            ]),
            ("t_can_bereavement", [
                "Cancelled international itinerary prior to boarding due to sudden death of immediate family member.",
                "Trip aborted mid-itinerary requiring emergency cancellation of onward hotel and cruise bookings.",
                "Bereavement forced cancellation of non-refundable holiday package.",
                "Family bereavement trip cancellation.",
                "Cancelled trip due to immediate family death.",
            ]),
            ("t_can_weather", [
                "Airport closed for 48 hours due to blizzard forcing total cancellation of winter trip and ski pass.",
                "Typhoon warning cancelled all ferries and domestic flights to destination island.",
                "Severe snowstorm cancelled connecting trip; prepaid resort non-refundable.",
                "Weather airport closure forced trip cancellation.",
                "Blizzard cancelled holiday itinerary.",
            ]),
            ("t_can_visa_curtail", [
                "Trip curtailed early after home residence suffered major pipe burst; unused hotel nights forfeited.",
                "Returned home mid-trip due to family emergency; claiming forfeited hotel and train tickets.",
                "Trip interruption and unused tour cancellation.",
                "Early return trip curtailment expenses.",
                "Holiday cut short; forfeited bookings.",
            ]),
            ("t_can_strike", [
                "Rail and airport ground staff strike cancelled entire planned rail-air itinerary across {city}.",
                "Public transport strike prevented reaching cruise port in time; cruise fare forfeited.",
                "Industrial strike forced cancellation of prepaid trip.",
                "Carrier strike cancelled tour bookings.",
                "Strike forced trip cancellation.",
            ]),
            ("t_can_quarantine", [
                "Mandatory pre-travel contagious illness isolation prevented boarding scheduled flight; airline penalty charged.",
                "Tested positive before international departure; non-refundable resort and flight forfeited.",
                "Illness isolation cancelled international flight.",
                "Pre-departure medical isolation trip cancellation.",
                "Trip cancelled due to pre-flight illness.",
            ]),
            ("t_can_summons", [
                "Mandatory court subpoena issued after booking forced cancellation of planned overseas trip.",
                "Employer emergency disaster recall cancelled prepaid vacation; non-refundable fees claimed.",
                "Official court appearance forced trip cancellation.",
                "Mandatory legal summons cancelled trip.",
                "Trip cancelled due to court summons.",
            ]),
            ("t_can_partial_refund", [
                "Flight booking cancelled; airline refunded partial tax component while base fare and hotel deposit remain forfeited.",
                "Carrier issued partial credit voucher and cancelled trip; claiming remaining unreimbursed booking loss.",
                "Trip cancelled with partial airline refund.",
                "Forfeited hotel deposit after flight cancellation.",
                "Non-refundable booking balance after partial refund.",
            ]),
            ("t_can_home_damage", [
                "Cancelled scheduled vacation on departure morning because kitchen fire rendered home uninhabitable.",
                "Pre-departure burglary at residence forced cancellation of overseas flight and hotel stay.",
                "Home emergency prevented departing on booked trip.",
                "Trip cancelled due to home fire before travel.",
                "Cancelled flight after home burglary.",
            ]),
        ],
        'Baggage Loss': [
            ("t_bag_checked", [
                "Checked-in hardshell suitcase never arrived at {city} airport carousel; airline issued PIR and declared lost after 21 days.",
                "Lost checked luggage containing clothing, winter coat, and toiletries on connecting international flight.",
                "Airline misplaced two checked bags during transit; baggage irregularity report attached.",
                "Checked suitcase permanently lost by airline.",
                "Lost luggage at {city} airport; PIR filed.",
            ]),
            ("t_bag_delay_essentials", [
                "Checked baggage delayed over 36 hours on arrival in {city}; purchased emergency clothing and toiletries.",
                "Luggage misrouted to another hub; bought essential winter apparel and hygiene items while waiting.",
                "Delayed suitcase required emergency clothing purchase.",
                "Baggage delay essentials receipts submitted.",
                "Purchased clothes due to delayed airline bag.",
            ]),
            ("t_bag_damaged", [
                "Airline baggage handlers crushed suitcase frame and broke wheels beyond repair during unloading.",
                "Torn duffel bag arrived with zipper ripped open and personal belongings missing.",
                "Checked baggage severely damaged in airport transit.",
                "Broken suitcase on arrival at {city}.",
                "Airline damaged checked luggage.",
            ]),
            ("t_bag_train", [
                "Locked suitcase stolen from overhead luggage rack during overnight intercity train journey abroad.",
                "Checked coach baggage went missing during international bus transfer between airports.",
                "Luggage stolen during overseas train transit.",
                "Missing bag from international coach transfer.",
                "Suitcase stolen on trip train.",
            ]),
            ("t_bag_hotel_theft", [
                "Backpack containing camera accessories and travel gear stolen from locked hotel room during excursion.",
                "Luggage stolen from hotel bell-desk storage prior to evening flight.",
                "Personal baggage stolen from hotel storage.",
                "Theft of travel bag at overseas hotel.",
                "Stolen luggage from hotel lobby.",
            ]),
            ("t_bag_laptop", [
                "Checked baggage pilfered in transit; personal electronics and formal shoes missing upon opening.",
                "Valuable items stolen from checked travel trunk despite TSA lock.",
                "Items pilfered from checked suitcase.",
                "Missing contents from airline baggage.",
                "Checked bag contents stolen.",
            ]),
            ("t_bag_ski", [
                "Specialized sports gear bag lost in transit by carrier during winter holiday trip.",
                "Golf/ski luggage failed to arrive at destination; rental gear and loss claimed.",
                "Lost sports luggage on international flight.",
                "Airline lost equipment suitcase.",
                "Missing sports baggage on trip.",
            ]),
            ("t_bag_cruise", [
                "Checked cabin trunk fell overboard or went missing during cruise port embarkation.",
                "Cruise terminal porters lost family suitcase; missing baggage claim filed.",
                "Lost luggage at cruise port check-in.",
                "Missing cabin suitcase on cruise trip.",
                "Cruise embarkation baggage loss.",
            ]),
            ("t_bag_stroller", [
                "Gate-checked baby stroller and diaper bag lost by airline at transit gate in {city}.",
                "Foldable wheelchair/stroller damaged and lost after aircraft gate check.",
                "Lost gate-checked stroller during flight.",
                "Airline misplaced infant baggage.",
                "Gate-checked travel item lost.",
            ]),
            ("t_bag_customs", [
                "Mislabelled baggage sent to wrong country; permanently untraceable per airline baggage desk.",
                "Bag tag detached in transit causing permanent loss of checked suitcase.",
                "Misrouted airline suitcase declared lost.",
                "Untraceable checked bag after flight.",
                "Airline lost luggage with detached tag.",
            ]),
        ],
        'Medical Emergency': [
            ("t_med_append", [
                "Sudden acute appendicitis while vacationing in {city}; rushed to local foreign hospital for emergency surgery.",
                "Traveler hospitalized overseas in {city} after severe food poisoning and dehydration during trip.",
                "Emergency inpatient admission abroad during international tour.",
                "Hospitalized in {city} with acute illness while traveling.",
                "Overseas medical emergency hospitalization.",
            ]),
            ("t_med_fall", [
                "Slipped on icy sidewalk in {city} during holiday, fracturing wrist and needing emergency ER cast.",
                "Fell down hotel stairs abroad injuring ankle; emergency clinic X-ray and splint applied.",
                "Accidental injury while sightseeing abroad requiring ER treatment.",
                "Broken wrist treated at overseas hospital.",
                "Travel accident emergency clinic visit.",
            ]),
            ("t_med_cardiac", [
                "Experienced acute chest pain during business trip in {city}; admitted to ICU abroad for stabilization.",
                "Sudden hypertensive crisis on international trip requiring emergency ambulance and hospital care.",
                "Cardiac emergency during overseas travel.",
                "Ambulance and ICU care abroad.",
                "Travel heart emergency in {city}.",
            ]),
            ("t_med_dental_em", [
                "Severe sudden tooth abscess and facial swelling during overseas trip requiring emergency dentist relief.",
                "Acute dental pain while traveling abroad treated at emergency dental clinic in {city}.",
                "Emergency dental pain relief during foreign travel.",
                "Travel emergency tooth extraction abroad.",
                "Overseas emergency dental care.",
            ]),
            ("t_med_evac", [
                "Emergency medical evacuation by air ambulance after mountain trekking altitude sickness abroad.",
                "Acute pulmonary edema during trip required emergency helicopter evacuation to city hospital.",
                "Medical repatriation and evacuation during trip.",
                "Emergency evacuation for illness abroad.",
                "Travel medical evacuation expense.",
            ]),
            ("t_med_allergy", [
                "Severe anaphylactic allergic reaction at restaurant in {city} requiring emergency ER epinephrine and observation.",
                "Sudden acute asthma attack during overseas flight layover treated at airport medical center.",
                "Emergency allergic reaction hospital visit abroad.",
                "Airport ER treatment during trip.",
                "Acute medical reaction while traveling.",
            ]),
            ("t_med_infection", [
                "High fever and severe ear infection mid-trip in {city}; visited travel clinic for IV medication.",
                "Contracted acute pneumonia during overseas conference requiring 3-day hospital admission.",
                "Inpatient infection treatment during foreign trip.",
                "Overseas hospital bill for sudden fever.",
                "Travel medical clinic admission.",
            ]),
            ("t_med_ski_injury", [
                "Tore knee ligament during leisure trip abroad; emergency orthopedic hospital consultation and brace.",
                "Dislocated shoulder while hiking on overseas vacation; reduced at local emergency room.",
                "Overseas orthopedic ER care during holiday.",
                "Shoulder dislocation treated abroad.",
                "Travel injury emergency care.",
            ]),
            ("t_med_burn", [
                "Scalding hot water burn at overseas apartment hotel treated at emergency burn clinic.",
                "Accidental laceration on glass door abroad needing emergency sutures and tetanus shot.",
                "Emergency wound care at clinic in {city}.",
                "Burn treatment while traveling abroad.",
                "Overseas emergency room stitches.",
            ]),
            ("t_med_repat", [
                "Doctor declared traveler unfit to fly regular economy after leg fracture abroad; medical escort arrangement billed.",
                "Extended hotel recovery stay abroad mandated by treating overseas physician after emergency surgery.",
                "Post-emergency travel medical recovery stay.",
                "Unfit-to-fly medical extension abroad.",
                "Overseas post-ER travel medical claim.",
            ]),
        ],
        'Flight Delay': [
            ("t_del_weather", [
                "Outbound flight delayed by 11 hours at {city} due to dense fog; incurred meal and airport lounge bills.",
                "Heavy thunderstorm halted takeoffs for 9 hours causing overnight hotel layover expense.",
                "Flight delayed 14 hours because of severe snowstorm.",
                "Weather flight delay hotel and meal receipts.",
                "10-hour airport flight delay.",
            ]),
            ("t_del_tech", [
                "Aircraft technical snag forced 12-hour departure delay; airline provided delay certificate, paid for hotel.",
                "Engine maintenance issue delayed flight by 8 hours requiring extra meal and cab costs.",
                "Technical fault delayed international flight 10 hours.",
                "Mechanical flight delay overnight stay.",
                "Aircraft snag 9-hour delay.",
            ]),
            ("t_del_missed_conn", [
                "First flight delayed by 6 hours causing missed international connection; overnight hotel and rebooking meals billed.",
                "Late incoming aircraft caused missed onward flight and 15-hour airport stranding.",
                "Missed connecting flight due to carrier delay.",
                "Stranded overnight after flight delay.",
                "Missed connection hotel expense.",
            ]),
            ("t_del_atc", [
                "Air traffic control congestion delayed departure by 7 hours; claiming meals and refreshments.",
                "Airspace restriction caused 9-hour tarmac and terminal delay.",
                "ATC delay exceeding 6 hours at {city}.",
                "Terminal delay meals during 8-hour wait.",
                "Flight late by 7 hours due to ATC.",
            ]),
            ("t_del_crew", [
                "Flight delayed 10 hours due to flight crew duty-time expiration; paid for transit hotel.",
                "Pilot unavailability delayed evening flight until next morning.",
                "Crew rest rules caused 12-hour flight delay.",
                "Overnight delay from crew shortage.",
                "10-hour delay awaiting replacement crew.",
            ]),
            ("t_del_divert", [
                "Flight diverted to alternate airport due to crosswinds and held for 8 hours before resuming.",
                "Emergency diversion caused 9-hour delay and unexpected transit expenses.",
                "Flight diversion 8-hour delay expenses.",
                "Diverted flight overnight stay.",
                "Crosswind diversion caused 9h delay.",
            ]),
            ("t_del_runway", [
                "Runway closure at {city} airport delayed flight departure by 7.5 hours.",
                "Airport power outage delayed all departures for 8 hours.",
                "Runway maintenance delay 7 hours.",
                "Airport outage stranded passengers 8 hours.",
                "7-hour terminal departure delay.",
            ]),
            ("t_del_return", [
                "Return flight from {city} delayed 13 hours forcing extra hotel night and airport transfers.",
                "Delayed return departure caused extra day car parking and meal costs.",
                "13-hour return flight delay expenses.",
                "Extra hotel night from return flight delay.",
                "Return flight late 12 hours.",
            ]),
            ("t_del_fixed", [
                "Scheduled flight delayed for 7 hours past original departure time; claiming fixed flight delay benefit.",
                "Carrier confirmed 9-hour departure delay in writing; claiming delay allowance.",
                "Confirmed 8-hour flight delay benefit claim.",
                "Flight delayed over 6 hours.",
                "Airline delay certificate for 9 hours.",
            ]),
            ("t_del_deice", [
                "Winter de-icing backlog delayed departure by 6.5 hours; purchased hot meals at gate.",
                "Freezing rain delayed boarding 8 hours at {city} hub.",
                "De-icing delay of 7 hours.",
                "Winter flight delay meal receipts.",
                "6.5-hour departure delay.",
            ]),
        ],
        'Passport Loss': [
            ("t_pas_pickpocket", [
                "Passport and travel pouch pickpocketed on crowded subway in {city}; police report and embassy emergency passport fees billed.",
                "Lost passport in market pickpocket incident abroad; incurred emergency travel document fees.",
                "Stolen passport in {city}; police FIR and consulate fee.",
                "Passport pickpocketed during trip.",
                "Emergency passport replacement after theft.",
            ]),
            ("t_pas_taxi", [
                "Left passport wallet in airport taxi upon arrival in {city}; filed lost property police report and applied at embassy.",
                "Misplaced passport inside ride-share vehicle abroad; had to extend hotel stay for temporary passport.",
                "Lost passport in cab abroad; embassy fees.",
                "Taxi lost passport emergency certificate.",
                "Passport left in cab; consulate visit.",
            ]),
            ("t_pas_hotel_safe", [
                "Passport went missing from hotel room during international tour; paid consulate fee and extra hotel nights.",
                "Misplaced passport while checking out of lodge in {city}; required urgent embassy travel document.",
                "Lost passport at overseas hotel.",
                "Embassy emergency passport issuance costs.",
                "Missing passport during trip checkout.",
            ]),
            ("t_pas_bag_stolen", [
                "Crossbody bag containing passport, visa pages, and boarding pass snatched near train station in {city}.",
                "Backpack with passport stolen at tourist square; local police report and consulate charges submitted.",
                "Bag containing passport stolen abroad.",
                "Passport and visa stolen in {city}.",
                "Stolen travel documents and passport.",
            ]),
            ("t_pas_damaged", [
                "Passport accidentally soaked and torn rendering biometric chip unreadable before return flight; embassy issued replacement.",
                "Water-damaged passport rejected at immigration desk requiring emergency consulate replacement.",
                "Damaged passport replaced at embassy.",
                "Unreadable passport emergency replacement.",
                "Passport ruined abroad; consulate fee.",
            ]),
            ("t_pas_airport", [
                "Dropped passport between security screening and duty-free gate at {city} airport; airport police report filed.",
                "Lost passport at transit terminal lounge; missed flight and paid consulate processing.",
                "Passport lost inside foreign airport.",
                "Airport lost passport replacement.",
                "Misplaced passport at transit terminal.",
            ]),
            ("t_pas_visa", [
                "Lost passport with active multi-entry visa; claiming duplicate visa stamping and consulate charges.",
                "Re-issuance of lost travel passport and emergency exit visa fee.",
                "Lost passport and visa replacement cost.",
                "Emergency visa and passport re-issue.",
                "Consulate fee for lost passport and visa.",
            ]),
            ("t_pas_group", [
                "Two family passports lost in stolen daypack during excursion; embassy emergency certificates obtained.",
                "Child's passport misplaced abroad requiring urgent consulate travel permit.",
                "Family member passport lost on vacation.",
                "Child passport emergency replacement.",
                "Lost passports during tour.",
            ]),
            ("t_pas_train", [
                "Passport slipped out of jacket pocket on overnight train to {city}; railway police report attached.",
                "Lost travel passport on ferry crossing; embassy travel document fee claimed.",
                "Passport lost on overseas ferry.",
                "Train lost passport police report.",
                "Misplaced passport on rail journey.",
            ]),
            ("t_pas_cafe", [
                "Passport folder stolen from chair back at outdoor cafe in {city}; obtained emergency travel certificate.",
                "Handbag with passport taken at museum cafeteria; embassy fees and local travel claimed.",
                "Passport stolen at cafe abroad.",
                "Emergency travel document after cafe theft.",
                "Passport folder stolen in {city}.",
            ]),
        ],
    },
    'Property': {
        'Fire Damage': [
            ("p_fir_kitchen", [
                "Gas cylinder leak sparked kitchen fire destroying cabinets, chimney, tiles, and adjacent dining room ceiling.",
                "Cooking oil flare-up spread to kitchen woodwork and burned electrical wiring throughout ground floor.",
                "Kitchen fire from LPG leak caused extensive smoke and flame damage.",
                "House kitchen fire damaged appliances and walls.",
                "Kitchen gas fire restoration claim.",
            ]),
            ("p_fir_electrical", [
                "Electrical short circuit in main distribution board ignited wall paneling and living room furniture.",
                "Overheated air conditioner compressor caught fire damaging bedroom curtains, mattress, and plaster.",
                "Wiring short circuit fire burned home interior.",
                "Electrical fire damaged residential rooms.",
                "Short circuit house fire.",
            ]),
            ("p_fir_warehouse", [
                "Accidental fire in insured storage room burned wooden shelving, cartons, and lighting fixtures.",
                "Fire brigade extinguished blaze in commercial shop backroom; smoke and soot damaged walls.",
                "Shop storeroom fire damaged stock and fixtures.",
                "Fire brigade report for office fire.",
                "Commercial property fire damage.",
            ]),
            ("p_fir_lightning", [
                "Lightning strike hit rooftop solar inverter causing fire across attic timber and roof insulation.",
                "Storm lightning sparked electrical fire in upper-floor study room.",
                "Roof fire after lightning strike.",
                "Lightning ignited house attic fire.",
                "Rooftop inverter fire damage.",
            ]),
            ("p_fir_neighbor", [
                "Fire from adjacent building spread across shared boundary wall scorching exterior paint, windows, and balcony.",
                "Sparks from neighboring firecracker display ignited terrace awning and patio furniture.",
                "Adjacent fire scorched house exterior.",
                "Balcony fire from external sparks.",
                "Fire spread to property facade.",
            ]),
            ("p_fir_heater", [
                "Room heater malfunction ignited living room rug and sofa causing heavy smoke damage across flat.",
                "Faulty geyser wiring started bathroom ceiling fire and melted PVC plumbing.",
                "Geyser electrical fire in home bathroom.",
                "Heater spark caused living room fire.",
                "Apartment smoke and fire damage.",
            ]),
            ("p_fir_basement", [
                "Battery backup UPS unit overheated in basement utility room causing fire and soot damage.",
                "Inverter explosion sparked fire in home garage scorching walls and stored tools.",
                "Inverter fire in house utility room.",
                "Basement UPS fire damaged walls.",
                "Home garage fire from battery.",
            ]),
            ("p_fir_kitchen_smoke", [
                "Heavy soot and smoke damage across apartment walls and false ceiling after chimney fire.",
                "Smoke and heat from kitchen blaze ruined modular cabinets and granite counter.",
                "Smoke and flame damage in flat.",
                "Apartment fire soot remediation.",
                "Modular kitchen fire damage.",
            ]),
            ("p_fir_office", [
                "Server rack electrical fire in office unit damaged ceiling tiles, glass partition, and cabling.",
                "Office pantry microwave blaze triggered sprinklers and burned counter.",
                "Office unit electrical fire damage.",
                "Commercial office fire repair.",
                "Server room fire damage.",
            ]),
            ("p_fir_pooja", [
                "Open oil lamp tipped onto drapes starting localized fire that damaged window frame and flooring.",
                "Candle spark burned wooden wardrobe and bedroom wall paint.",
                "Drapery fire damaged bedroom wall.",
                "Household lamp fire damaged furniture.",
                "Bedroom fire restoration.",
            ]),
        ],
        'Flood Damage': [
            ("p_fld_pipe", [
                "Main overhead water pipe burst overnight flooding bedrooms and ruining laminated wooden flooring and skirting.",
                "Concealed bathroom supply pipe rupture caused severe water seepage across living room walls and ceiling.",
                "Burst water pipe flooded apartment floor.",
                "Plumbing leak damaged wooden flooring.",
                "House water pipe burst flood damage.",
            ]),
            ("p_fld_monsoon", [
                "Continuous monsoon downpour caused street drainage backflow flooding ground-floor rooms with 2 feet of water.",
                "Torrential rain flooded residential basement ruining electrical panels, doors, and stored furniture.",
                "Monsoon waterlogging flooded house ground floor.",
                "Heavy rain flood damaged basement.",
                "Floodwater entered house rooms.",
            ]),
            ("p_fld_river", [
                "Swollen local river breached embankment flooding ground-floor warehouse and soaking machinery and drywall.",
                "Flash flood inundated riverside home leaving mud, damp plaster, and warped doors.",
                "River overflow flooded property.",
                "Flash flood mud and water damage.",
                "Riverside property flood restoration.",
            ]),
            ("p_fld_tank", [
                "Rooftop concrete water tank overflowed for hours seeping down stairwell and damaging false ceilings.",
                "Cracked terrace water tank caused waterlogging on top-floor ceiling and peeling plaster.",
                "Overhead tank leak flooded ceiling.",
                "False ceiling collapsed from water seepage.",
                "Terrace tank overflow water damage.",
            ]),
            ("p_fld_sewage", [
                "Municipal storm drain backup pushed dirty floodwater into ground-floor flat damaging kitchen base units.",
                "Blocked courtyard drain during cloudburst flooded living area and ruined rugs.",
                "Drain backflow flooded apartment.",
                "Cloudburst courtyard water inundation.",
                "Ground floor storm drain flood.",
            ]),
            ("p_fld_ac_chiller", [
                "Commercial HVAC chilled-water line burst above office floor soaking workstations and drywall.",
                "Upstairs sprinkler pipe rupture flooded entire showroom floor.",
                "Sprinkler pipe flood in shop.",
                "Office ceiling pipe burst water damage.",
                "Commercial floor water inundation.",
            ]),
            ("p_fld_basement_pump", [
                "Sump pump failure during heavy rain allowed groundwater to flood home cellar and boiler.",
                "Subsoil water ingress flooded lower-level studio.",
                "Basement water damage after pump failure.",
                "Cellar flooded during rainstorm.",
                "Groundwater seepage flooded basement.",
            ]),
            ("p_fld_roof_leak", [
                "Monsoon rain penetrated damaged terrace waterproofing flooding master bedroom closets.",
                "Heavy rainstorm water seeped around skylight soaking drywall and wooden flooring.",
                "Stormwater roof leak flooded bedroom.",
                "Water-logged bedroom walls and flooring.",
                "Rainwater inundation inside house.",
            ]),
            ("p_fld_shop", [
                "Waist-deep urban floodwater entered ground-level retail store destroying flooring, counters, and electrical wiring.",
                "Shop inundated by monsoon flood; dewatering and wall drying needed.",
                "Retail shop flooded by street water.",
                "Floodwater damaged shop interior.",
                "Ground floor store flood damage.",
            ]),
            ("p_fld_slab", [
                "Persistent plumbing slab leak saturated ground floor foundation tiles and kitchen cabinetry.",
                "Hot water geyser tank ruptured flooding utility balcony and adjoining hall.",
                "Geyser tank burst flooded flat.",
                "Kitchen flooded by ruptured pipe.",
                "House water damage from tank burst.",
            ]),
        ],
        'Theft': [
            ("p_thf_home", [
                "Burglars broke main door grill while family was away and stole jewelry, cash, and electronics from house.",
                "Forced entry into residence through ground-floor window; laptop, watch, and safe contents stolen.",
                "Home burglary with broken lock; police FIR lodged.",
                "House break-in and theft of valuables.",
                "Residential burglary claim.",
            ]),
            ("p_thf_shop", [
                "Shutter locks cut overnight at electronics retail shop; display phones and cash drawer stolen.",
                "Burglary at commercial store after disabling CCTV DVR; inventory missing.",
                "Shop break-in overnight; stock stolen.",
                "Shutter forced open; store theft.",
                "Commercial shop burglary FIR.",
            ]),
            ("p_thf_office", [
                "Break-in at second-floor office suite over weekend; five desktop monitors and server equipment stolen.",
                "Thieves pried open office fire-exit door and stole laptops and projector.",
                "Office burglary over weekend.",
                "Stolen laptops from office break-in.",
                "Office equipment theft claim.",
            ]),
            ("p_thf_warehouse", [
                "Boundary fence cut at warehouse yard; copper cables and power tools stolen overnight.",
                "Godown padlock broken and boxed appliances loaded onto truck by thieves.",
                "Warehouse burglary and stolen tools.",
                "Godown theft after breaking padlock.",
                "Industrial property burglary.",
            ]),
            ("p_thf_balcony", [
                "Thief climbed first-floor balcony sliding door and stole handbag, camera, and tablet from bedroom.",
                "Balcony grille pried open in apartment theft; police panchnama completed.",
                "Apartment balcony break-in theft.",
                "Stolen camera and laptop from flat.",
                "Flat burglary via balcony door.",
            ]),
            ("p_thf_safe", [
                "Home wall safe pried out during daytime housebreaking while occupants were at work.",
                "Daytime burglary at bungalow; safe broken and heirlooms stolen.",
                "Housebreaking and safe theft.",
                "Daytime residential burglary.",
                "Wall safe stolen in home break-in.",
            ]),
            ("p_thf_ac_copper", [
                "Thieves broke rooftop terrace lock and stole outdoor AC copper piping and compressor units.",
                "Building solar panels and copper earthing strips stolen from terrace.",
                "Terrace AC units stolen from building.",
                "Theft of rooftop property fixtures.",
                "Stolen building equipment from roof.",
            ]),
            ("p_thf_clinic", [
                "Medical clinic broken into at night; ultrasound probe and computer workstation stolen.",
                "Dental office burglary with forced glass door and stolen instruments.",
                "Clinic break-in and equipment theft.",
                "Stolen diagnostic equipment from clinic.",
                "Night burglary at medical office.",
            ]),
            ("p_thf_renovation", [
                "Locked vacant flat broken into; newly installed bathroom faucets and electrical fittings stolen.",
                "Burglary at under-finishing residence; copper wiring and tiles stolen.",
                "Theft of home fittings after break-in.",
                "Flat lock broken; fixtures stolen.",
                "Property fittings theft.",
            ]),
            ("p_thf_vandal_theft", [
                "Burglars smashed storefront glass door, ransacked cabinets, and stole television and POS terminal.",
                "Forced entry into bakery shop; mixer, tablet, and register stolen.",
                "Storefront glass smashed in burglary.",
                "Shop theft with broken glass door.",
                "Burglary and stolen POS hardware.",
            ]),
        ],
        'Structural Damage': [
            ("p_str_foundation", [
                "Uneven soil settlement caused deep diagonal structural cracks across load-bearing walls and floor slab.",
                "Differential foundation sinking cracked house beam and twisted main door frames.",
                "Load-bearing wall structural cracks.",
                "Foundation settlement damaged house beams.",
                "Structural cracks in building columns.",
            ]),
            ("p_str_roof_collapse", [
                "Partial collapse of concrete ceiling slab and corroded rebar in living room requiring structural shoring.",
                "Heavy timber roof truss sagged and cracked dining room plaster ceiling.",
                "Ceiling slab concrete collapse.",
                "Roof truss structural failure.",
                "Partial ceiling collapse in house.",
            ]),
            ("p_str_wall", [
                "Retaining boundary wall buckled and collapsed due to adjacent excavation pressure.",
                "External masonry compound wall collapsed across backyard.",
                "Retaining wall collapse on property.",
                "Compound brick wall structural collapse.",
                "Boundary wall buckled and fell.",
            ]),
            ("p_str_excavation", [
                "Deep piling work at neighboring construction site cracked our bungalow columns and staircase.",
                "Vibration from adjacent subway tunneling caused structural fractures in basement wall.",
                "Neighbor construction cracked building walls.",
                "Tunneling vibration structural wall cracks.",
                "Column cracks from nearby excavation.",
            ]),
            ("p_str_balcony", [
                "Cantilever balcony parapet beam cracked and separated from main floor slab.",
                "External concrete staircase landing fractured requiring steel beam reinforcement.",
                "Balcony slab structural fracture.",
                "Staircase beam crack repair.",
                "Concrete parapet structural failure.",
            ]),
            ("p_str_pillar", [
                "Spalling concrete and exposed rusted reinforcement in ground-floor RCC parking pillar.",
                "Structural engineer flagged cracked load-bearing column needing jacketing.",
                "RCC pillar structural jacketing repair.",
                "Cracked parking column reinforcement.",
                "Building column structural damage.",
            ]),
            ("p_str_chimney", [
                "Brick masonry chimney stack fractured and tilted away from gable wall.",
                "Roof gable masonry wall cracked after beam shift.",
                "Masonry gable wall structural crack.",
                "Tilted brick stack structural repair.",
                "Roof masonry beam separation.",
            ]),
            ("p_str_warehouse_truss", [
                "Steel portal frame roof beam buckled in warehouse requiring crane alignment and welding.",
                "Mezzanine floor concrete deck cracked under racking load.",
                "Warehouse steel roof truss buckled.",
                "Mezzanine deck structural crack.",
                "Industrial roof beam failure.",
            ]),
            ("p_str_basement_wall", [
                "Hydrostatic soil pressure bowed basement retaining wall inward leaving horizontal cracks.",
                "Basement concrete floor heaved and cracked.",
                "Bowed basement wall structural crack.",
                "Foundation floor slab heave.",
                "Cellar structural wall fracture.",
            ]),
            ("p_str_porch", [
                "Front entrance portico canopy column settled and cracked arch beam.",
                "Carport roof beam snapped at wall anchor joint.",
                "Portico canopy structural crack.",
                "Snapped carport beam repair.",
                "Entrance porch structural failure.",
            ]),
        ],
        'Natural Disaster': [
            ("p_nat_cyclone", [
                "Severe cyclonic storm ripped corrugated roof sheets off residence and uprooted compound tree onto garage.",
                "Cyclone gale-force winds shattered house windows and blew down garden boundary wall.",
                "Cyclone wind tore off house roof.",
                "Storm uprooted tree onto home garage.",
                "Cyclone damage to residential property.",
            ]),
            ("p_nat_earthquake", [
                "Magnitude 5.8 earthquake caused plaster collapse, cracked masonry walls, and shattered glass partitions.",
                "Seismic tremors damaged house staircase, water tank stand, and boundary wall.",
                "Earthquake damaged residential walls.",
                "Tremors cracked house masonry.",
                "Earthquake property damage claim.",
            ]),
            ("p_nat_landslide", [
                "Monsoon hillside landslide pushed mud and rocks against rear house wall crushing kitchen extension.",
                "Slope failure damaged hill cottage deck and retaining wall.",
                "Landslide mud crushed house rear wall.",
                "Hillside landslide property damage.",
                "Mudslide damaged cottage structure.",
            ]),
            ("p_nat_hail", [
                "Violent hailstorm punctured polycarbonate patio roof, dented solar panels, and broke skylight glass.",
                "Golf-ball hail shattered house greenhouse and exterior window panes.",
                "Hailstorm broke house skylight and solar panels.",
                "Severe hail damaged home roof.",
                "Hailstorm property window breakage.",
            ]),
            ("p_nat_lightning", [
                "Direct lightning strike shattered rooftop chimney bricks and surged house wiring and appliances.",
                "Thunderstorm lightning hit building antenna damaging roof parapet and electricals.",
                "Lightning strike damaged building roof.",
                "Lightning surge damaged house wiring.",
                "Thunderstorm lightning home damage.",
            ]),
            ("p_nat_tornado", [
                "Freak windstorm tore away balcony pergola, AC outdoor cages, and terrace railing.",
                "Microburst storm winds lifted roof tiles across house.",
                "Windstorm lifted house roof tiles.",
                "Severe storm damaged terrace structure.",
                "Gale storm property damage.",
            ]),
            ("p_nat_tsunami_surge", [
                "Coastal storm surge pushed seawater into beachfront villa damaging doors, plaster, and flooring.",
                "High tidal storm surge eroded garden seawall and flooded ground floor.",
                "Coastal storm surge damaged villa.",
                "Seawall washed out by storm surge.",
                "Tidal surge property damage.",
            ]),
            ("p_nat_wildfire", [
                "Approaching forest wildfire scorched wooden cottage deck, fence, and exterior siding.",
                "Brushfire embers melted PVC gutters and cracked exterior window glass.",
                "Wildfire scorched home fence and siding.",
                "Brushfire exterior property damage.",
                "Forest fire heat damaged cottage.",
            ]),
            ("p_nat_snow", [
                "Heavy unseasonal snow accumulation collapsed sloping porch roof and snapped gutters.",
                "Ice storm weight tore down exterior power mast and eaves.",
                "Heavy snow collapsed house porch roof.",
                "Ice storm damaged home eaves.",
                "Snow load roof damage.",
            ]),
            ("p_nat_sinkhole_prop", [
                "Natural limestone sinkhole opened beneath courtyard collapsing patio pavers and garden wall.",
                "Earth subsidence during storm fractured driveway and gate pillar.",
                "Courtyard sinkhole collapsed patio.",
                "Natural ground subsidence property damage.",
                "Storm sinkhole damaged yard wall.",
            ]),
        ],
    },
}

HOSPITALS = ["CityCare Hospital", "Apollo Specialty Center", "MedPlus Clinic", "St. Jude Medical", "Metro General Hospital"]
CLINICS = ["HealthFirst OPD Clinic", "CareWell Diagnostics", "PrimeCare Polyclinic", "City Diagnostics"]
ROADS = ["NH-48", "Western Express Highway", "MG Road", "Outer Ring Road", "State Highway 12"]
CITIES = ["Singapore", "Frankfurt", "London", "Dubai", "Bangkok", "Zurich", "Tokyo"]

TYPO_MAP = {
    "hospital": "hospitl",
    "accident": "acident",
    "windshield": "windsheild",
    "windscreen": "windscren",
    "baggage": "bagage",
    "luggage": "lugage",
    "cancelled": "canceld",
    "structural": "structral",
    "prescription": "prescrption",
    "medical": "medcal",
    "vehicle": "vehcle",
    "damage": "damge",
    "emergency": "emergncy",
    "surgery": "surgry",
    "passport": "pasport",
    "property": "proprty",
    "fracture": "fractur",
    "insurance": "insurnce",
}


def _inject_typo(text: str, rng: random.Random) -> str:
    words = text.split()
    changed = False
    for idx, w in enumerate(words):
        lw = w.lower().strip(".,;:")
        if lw in TYPO_MAP and rng.random() < 0.55:
            repl = TYPO_MAP[lw]
            if w[0].isupper():
                repl = repl.capitalize()
            suffix = w[len(lw):] if len(w) > len(lw) else ""
            words[idx] = repl + suffix
            changed = True
            break
    if not changed and len(words) > 4:
        i = rng.randrange(len(words))
        w = words[i]
        if len(w) > 5 and w.isalpha():
            pos = rng.randint(1, len(w) - 2)
            words[i] = w[:pos] + w[pos + 1] + w[pos] + w[pos + 2:]
    return " ".join(words)


def _paraphrase_variant(text: str, rng: random.Random, add_typo: bool) -> str:
    prefixes = [
        "", "", "",
        "Claimant report: ",
        "Incident summary — ",
        "Submitted note: ",
        "Please process claim: ",
        "Urgent filing: ",
    ]
    suffixes = [
        "", "", "",
        " Bills and receipts attached.",
        " Seeking reimbursement under policy.",
        " Supporting documents available.",
        " Please review for settlement.",
    ]
    out = f"{rng.choice(prefixes)}{text}{rng.choice(suffixes)}".strip()
    if add_typo:
        out = _inject_typo(out, rng)
    return out


def generate_dataset() -> tuple[int, dict]:
    rng = random.Random(SEED)
    rows = []
    seen_texts = set()
    idx = 1

    for ins_type, categories in SCENARIO_FAMILIES.items():
        for category, families in categories.items():
            for group_id, templates in families:
                # Generate ~12 diverse variants per scenario family -> ~210 families * 12 = ~2,520 rows
                for tpl in templates:
                    for rep in range(3):
                        filled = tpl.format(
                            days=rng.randint(2, 9),
                            hospital=rng.choice(HOSPITALS),
                            clinic=rng.choice(CLINICS),
                            road=rng.choice(ROADS),
                            city=rng.choice(CITIES),
                        )
                        add_typo = (rep == 2 and rng.random() < 0.55)
                        text = _paraphrase_variant(filled, rng, add_typo=add_typo)
                        norm_key = " ".join(text.lower().split())
                        if norm_key in seen_texts:
                            continue
                        seen_texts.add(norm_key)
                        rows.append({
                            'example_id': f"SYN-{idx:04d}",
                            'text': text,
                            'insurance_type': ins_type,
                            'claim_category': category,
                            'group_id': group_id,
                            'has_typo': int(add_typo),
                            'is_short': int(len(text.split()) <= 9),
                            'source': 'synthetic_demo_v1',
                        })
                        idx += 1

    rng.shuffle(rows)

    with open(DATASET_PATH, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(
            f,
            fieldnames=['example_id', 'text', 'insurance_type', 'claim_category', 'group_id', 'has_typo', 'is_short', 'source'],
        )
        writer.writeheader()
        writer.writerows(rows)

    # Compute summary counts
    by_type = {}
    by_cat = {}
    groups = set()
    for r in rows:
        by_type[r['insurance_type']] = by_type.get(r['insurance_type'], 0) + 1
        key = f"{r['insurance_type']}::{r['claim_category']}"
        by_cat[key] = by_cat.get(key, 0) + 1
        groups.add(r['group_id'])

    _write_documentation(len(rows), len(groups), by_type, by_cat)
    return len(rows), {'by_type': by_type, 'by_category': by_cat, 'unique_groups': len(groups)}


def _write_documentation(total_rows: int, unique_groups: int, by_type: dict, by_cat: dict):
    lines = [
        "# InsurAI Claim Classification Dataset Documentation",
        "",
        "## 1. Provenance and Licensing",
        "- **Dataset Type**: Synthetic Educational Demonstration Corpus (`synthetic_demo_v1`)",
        "- **Generator Script**: `backend/ml/dataset_generator.py` (deterministic seed `42`)",
        "- **Why Synthetic Data**: Public insurance repositories (such as Kaggle tabular fraud datasets or HuggingFace legal/PII corpora) do not provide a single legally shareable, multi-line Indian insurance claim text corpus simultaneously covering Health, Motor, Travel, and Property across all 21 canonical InsurAI categories. Real insurer claim notes are restricted under privacy laws (HIPAA/GDPR/DPDP).",
        "- **Important Disclaimer**: This dataset is **synthetic demonstration data** created solely for academic evaluation of supervised NLP classification. It does **not** represent real policyholder records, real insurer claims, or actual claim approval/fraud outcomes.",
        "",
        "## 2. Dataset Statistics",
        f"- **Total Unique Labelled Examples**: {total_rows}",
        f"- **Distinct Scenario Families (`group_id`)**: {unique_groups} (used for leak-free grouped splitting)",
        "- **Canonical Insurance Types**: 4 (`Health`, `Motor`, `Travel`, `Property`)",
        "- **Canonical Claim Categories**: 21",
        "",
        "### Distribution by Insurance Type",
        "| Insurance Type | Sample Count |",
        "|---|---|",
    ]
    for k, v in sorted(by_type.items()):
        lines.append(f"| {k} | {v} |")

    lines.extend([
        "",
        "### Distribution by Canonical Category",
        "| Insurance Type | Category | Sample Count |",
        "|---|---|---|",
    ])
    for k, v in sorted(by_cat.items()):
        t, c = k.split("::", 1)
        lines.append(f"| {t} | {c} | {v} |")

    lines.extend([
        "",
        "## 3. Linguistic Diversity & Edge Cases Included",
        "- Varied narrative voices: formal clinical/workshop reports, first-person policyholder narratives, and short 4–8 word terse descriptions.",
        "- Cross-domain overlapping terminology: e.g., overseas hospitalization (`Travel::Medical Emergency`) vs domestic inpatient stay (`Health::Hospitalization`); vehicle theft (`Motor::Theft`) vs home burglary (`Property::Theft`); cyclone/flood vehicle damage (`Motor::Natural Disaster`) vs house storm damage (`Property::Natural Disaster` / `Flood Damage`).",
        "- Natural spelling errors and transpositions injected into a subset of examples (e.g., `hospitl`, `windsheild`, `bagage`, `canceld`, `structral`).",
        "",
        "## 4. Known Limitations",
        "- Synthetic phrasing cannot fully capture the long-tail vocabulary, regional languages, and OCR noise of real production insurance claims.",
        "- Category balance is intentionally uniform for demonstration; real-world claim streams are heavily skewed toward routine Outpatient, Minor Accident, and Flight Delay claims.",
        "- Classification model probabilities reflect text similarity to training categories, **not** the probability that a claim is valid or covered.",
    ])

    DOC_PATH.write_text("\n".join(lines), encoding='utf-8')


if __name__ == '__main__':
    total, summary = generate_dataset()
    print(f"Generated {total} unique examples across {summary['unique_groups']} scenario groups.")
    print("By type:", summary['by_type'])
