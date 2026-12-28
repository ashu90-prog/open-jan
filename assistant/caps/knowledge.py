"""Facts worth having offline: school science, history, language and reference.

Each is a small table with one lookup, so the answer is the table's and not a
model's memory. Ask for one row, or leave it empty for the whole list."""
import re

from .core import CAPS, Bad, Cap, cap, group, items, nums

group("facts and reference")


def lookup(name, about, rows, want, ask, heads=None):
    """rows: 'key | value | value'. Finds by key first, then anywhere in the row."""
    data = [[c.strip() for c in r.split("|")] for r in rows.strip().splitlines()]
    heads = heads or []

    def find(what: str = ""):
        w = what.strip().lower()
        if not w:
            return "\n".join(" - ".join(r) for r in data)
        hit = [r for r in data if r[0].lower() == w] or [r for r in data if w in r[0].lower()] or \
              [r for r in data if any(w in c.lower() for c in r)] or \
              [r for r in data if any(len(t) > 2 and re.search(rf"\b{re.escape(t)}", " ".join(r).lower()) for t in w.split())]
        if not hit:
            raise Bad(f"nothing about {what!r}; I know: {', '.join(r[0] for r in data[:40])}")
        if heads:
            return "\n\n".join("\n".join([r[0]] + [f"  {h}: {c}" for h, c in zip(heads, r[1:]) if c]) for r in hit[:8])
        return "\n".join(" - ".join(r) for r in hit[:15])
    find.__name__ = name
    CAPS[name] = Cap(name, about + " Give a word to look up, or nothing for the full list.", find, {"what": ask}, want, "facts and reference")


lookup("flame_colours", "Flame test colours of metal ions.", """
lithium | crimson red
sodium | golden yellow
potassium | lilac (pink through blue glass)
rubidium | red-violet
caesium | blue-violet
calcium | brick red
strontium | crimson
barium | apple green
copper | blue-green
lead | pale blue-white
boron | bright green""", "brick red", "calcium")
lookup("sodium_hydroxide_test", "Which precipitate a metal ion gives with sodium hydroxide, and whether extra dissolves it.", """
calcium Ca2+ | white | does not dissolve
iron(II) Fe2+ | dirty green | does not dissolve
iron(III) Fe3+ | reddish brown | does not dissolve
copper Cu2+ | pale blue | does not dissolve
zinc Zn2+ | gelatinous white | dissolves, colourless solution
lead Pb2+ | chalky white | dissolves, colourless solution
aluminium Al3+ | gelatinous white | dissolves, colourless solution
magnesium Mg2+ | white | does not dissolve
ammonium NH4+ | none | ammonia gas on warming""", "dirty green", "iron(II)", ["precipitate", "with excess"])
lookup("ammonia_solution_test", "Which precipitate a metal ion gives with ammonium hydroxide, and whether extra dissolves it.", """
calcium Ca2+ | no precipitate | none even in excess
iron(II) Fe2+ | dirty green | does not dissolve
iron(III) Fe3+ | reddish brown | does not dissolve
copper Cu2+ | pale blue | dissolves to a deep inky blue solution
zinc Zn2+ | gelatinous white | dissolves, colourless solution
lead Pb2+ | chalky white | does not dissolve
aluminium Al3+ | gelatinous white | does not dissolve""", "inky blue", "copper", ["precipitate", "with excess"])
lookup("gas_tests", "How to test for a gas in the laboratory.", """
hydrogen | burns with a pop when a lighted splint is held to it
oxygen | relights a glowing splint
carbon dioxide | turns lime water milky; clear again with excess
ammonia | turns damp red litmus blue; dense white fumes with hydrogen chloride
hydrogen chloride | dense white fumes with ammonia; white precipitate with silver nitrate
chlorine | bleaches damp litmus; turns starch iodide paper blue-black
sulphur dioxide | turns acidified potassium dichromate from orange to green; decolourises permanganate
hydrogen sulphide | rotten egg smell; turns lead acetate paper silvery black
nitrogen dioxide | brown gas; turns starch iodide paper blue-black
water vapour | turns white anhydrous copper sulphate blue; blue cobalt chloride paper pink""", "milky", "carbon dioxide")
lookup("anion_tests", "How to test for a negative ion in the laboratory.", """
carbonate | dilute acid gives brisk effervescence; the gas turns lime water milky
sulphite | dilute acid gives sulphur dioxide, a choking gas that turns acidified dichromate green
sulphide | dilute acid gives hydrogen sulphide, rotten egg smell, turns lead acetate paper black
chloride | silver nitrate gives a curdy white precipitate, soluble in ammonium hydroxide
bromide | silver nitrate gives a pale yellow precipitate, sparingly soluble in ammonium hydroxide
iodide | silver nitrate gives a yellow precipitate, insoluble in ammonium hydroxide
sulphate | barium chloride gives a white precipitate, insoluble in dilute hydrochloric acid
nitrate | brown ring test: fresh iron(II) sulphate, then concentrated sulphuric acid down the side""", "curdy white", "chloride")
lookup("salt_colours", "Colours of common salts and their solutions.", """
copper(II) sulphate, hydrated | blue
copper(II) sulphate, anhydrous | white
copper(II) carbonate | green
copper(II) oxide | black
iron(II) sulphate | pale green
iron(III) chloride | yellow-brown
nickel salts | green
cobalt(II) chloride, hydrated | pink
cobalt(II) chloride, anhydrous | blue
potassium permanganate | purple
potassium dichromate | orange
potassium chromate | yellow
manganese(II) salts | pale pink
zinc oxide | yellow hot, white cold
lead(II) oxide | yellow
lead iodide | bright yellow
silver chloride | white, darkens in light
sodium, potassium, calcium and zinc salts | white or colourless""", "orange", "dichromate")
lookup("electrolysis_products", "What forms at each electrode in common electrolysis.", """
molten lead bromide | lead (silvery grey) | bromine (reddish brown vapour) | graphite electrodes
acidified water | hydrogen, 2 volumes | oxygen, 1 volume | platinum electrodes
copper sulphate, copper electrodes | copper deposited | anode dissolves | the blue colour stays the same
copper sulphate, platinum or carbon electrodes | copper deposited | oxygen | the blue colour fades
molten sodium chloride | sodium | chlorine | graphite anode, iron cathode
brine (concentrated sodium chloride) | hydrogen | chlorine | leaves sodium hydroxide
molten alumina in cryolite | aluminium | oxygen, which burns the carbon anode | Hall-Heroult process
silver plating | silver on the object | silver anode dissolves | sodium argentocyanide solution
nickel plating | nickel on the object | nickel anode dissolves | nickel sulphate solution""", "bromine", "lead bromide", ["cathode", "anode", "note"])
lookup("reactivity_series", "Metals from most to least reactive, and how each is extracted.", """
1 potassium | reacts violently with cold water | electrolysis of the molten salt
2 sodium | reacts vigorously with cold water | electrolysis of the molten salt
3 calcium | reacts steadily with cold water | electrolysis of the molten salt
4 magnesium | reacts with hot water and steam | electrolysis of the molten salt
5 aluminium | reacts with steam once its oxide is removed | electrolysis of alumina
6 zinc | reacts with steam and dilute acid | reduce the oxide with carbon
7 iron | reacts with steam (reversible) and dilute acid | reduce the oxide with carbon monoxide
8 lead | very slow with dilute acid | reduce the oxide with carbon
9 hydrogen | reference point |
10 copper | none with dilute acid | reduce the oxide, or roast the sulphide
11 mercury | none | heat the oxide
12 silver | none | found free, or displacement
13 gold | none | found free
14 platinum | none | found free""", "alumina", "aluminium", ["behaviour", "extraction"])
lookup("alloys", "What common alloys are made of and used for.", """
brass | copper, zinc | taps, musical instruments, screws
bronze | copper, tin | statues, medals, coins
gunmetal | copper, tin, zinc | gears, bearings
duralumin | aluminium, copper, magnesium, manganese | aircraft bodies
magnalium | aluminium, magnesium | balance beams, light instruments
solder | lead, tin | joining wires
fuse metal | lead, tin | electric fuses
stainless steel | iron, chromium, nickel, carbon | cutlery, utensils
steel | iron, carbon | construction, tools
nichrome | nickel, chromium, iron | heating elements
type metal | lead, tin, antimony | printing type
german silver | copper, zinc, nickel | cutlery, resistance wire
amalgam | mercury with another metal | dental fillings""", "copper, zinc", "brass", ["made of", "used for"])
lookup("industrial_processes", "Industrial chemistry: raw materials, conditions and catalysts.", """
Haber process | ammonia | nitrogen and hydrogen 1:3 | 450-500 C, 200-900 atm | finely divided iron, molybdenum promoter
Ostwald process | nitric acid | ammonia and air 1:10 | 700-800 C | platinum
Contact process | sulphuric acid | sulphur dioxide and oxygen | 450-500 C, 1-2 atm | vanadium pentoxide
Bayer process | pure alumina | bauxite and concentrated sodium hydroxide | 140-150 C, pressure |
Hall-Heroult process | aluminium | alumina, cryolite, fluorspar | 950 C, electrolysis |
Hydrogenation | saturated fats | vegetable oil and hydrogen | about 200 C | nickel
Fermentation | ethanol | glucose solution | 25-35 C, no air | yeast (zymase)""", "vanadium", "contact", ["makes", "from", "conditions", "catalyst"])
lookup("common_chemical_names", "Everyday names of chemicals and their formulas.", """
baking soda | NaHCO3 | sodium hydrogencarbonate
washing soda | Na2CO3.10H2O | hydrated sodium carbonate
caustic soda | NaOH | sodium hydroxide
caustic potash | KOH | potassium hydroxide
quicklime | CaO | calcium oxide
slaked lime | Ca(OH)2 | calcium hydroxide
limestone, chalk, marble | CaCO3 | calcium carbonate
plaster of Paris | CaSO4.1/2H2O | calcium sulphate hemihydrate
gypsum | CaSO4.2H2O | calcium sulphate dihydrate
bleaching powder | CaOCl2 | calcium oxychloride
blue vitriol | CuSO4.5H2O | copper sulphate pentahydrate
green vitriol | FeSO4.7H2O | iron(II) sulphate heptahydrate
oil of vitriol | H2SO4 | sulphuric acid
aqua fortis | HNO3 | nitric acid
muriatic acid | HCl | hydrochloric acid
aqua regia | 3 HCl + 1 HNO3 | dissolves gold
sal ammoniac | NH4Cl | ammonium chloride
nitre, saltpetre | KNO3 | potassium nitrate
Epsom salt | MgSO4.7H2O | magnesium sulphate heptahydrate
milk of magnesia | Mg(OH)2 | magnesium hydroxide
laughing gas | N2O | dinitrogen oxide
marsh gas | CH4 | methane
vinegar | CH3COOH | ethanoic acid, dilute
grain alcohol | C2H5OH | ethanol
dry ice | CO2 | solid carbon dioxide
borax | Na2B4O7.10H2O | sodium tetraborate
hypo | Na2S2O3.5H2O | sodium thiosulphate
rust | Fe2O3.xH2O | hydrated iron(III) oxide""", "NaHCO3", "baking soda")
lookup("ores", "Main ores of metals.", """
aluminium | bauxite Al2O3.2H2O; cryolite Na3AlF6; corundum Al2O3
iron | haematite Fe2O3; magnetite Fe3O4; siderite FeCO3; iron pyrites FeS2
copper | copper pyrites CuFeS2; malachite CuCO3.Cu(OH)2; cuprite Cu2O
zinc | zinc blende ZnS; calamine ZnCO3; zincite ZnO
lead | galena PbS; cerussite PbCO3; anglesite PbSO4
mercury | cinnabar HgS
tin | cassiterite SnO2
manganese | pyrolusite MnO2
magnesium | magnesite MgCO3; dolomite MgCO3.CaCO3
sodium | rock salt NaCl
calcium | limestone CaCO3; gypsum CaSO4.2H2O; fluorspar CaF2
silver | argentite Ag2S
uranium | pitchblende U3O8
titanium | rutile TiO2; ilmenite FeTiO3""", "galena", "lead")
lookup("periodic_trends", "How properties change across a period and down a group.", """
atomic size | decreases across a period | increases down a group | more shells going down; stronger pull going across
ionisation energy | increases across | decreases down | smaller atoms hold electrons tighter
electron affinity | increases across | decreases down | halogens have the most
electronegativity | increases across | decreases down | fluorine is the highest
metallic character | decreases across | increases down | losing electrons gets easier going down
non-metallic character | increases across | decreases down | gaining electrons gets easier going across
oxide nature | basic to acidic across | more basic down | aluminium oxide is amphoteric
valency | 1 to 4 then back to 0 across | same down a group | counted with hydrogen""", "fluorine", "electronegativity", ["across a period", "down a group", "why"])
lookup("vitamins", "Vitamins: sources and what a shortage causes.", """
A (retinol) | carrots, liver, milk, eggs | night blindness, dry eyes
B1 (thiamine) | whole grains, pulses | beriberi
B2 (riboflavin) | milk, eggs, green vegetables | cracked lips, sore tongue
B3 (niacin) | meat, groundnuts | pellagra
B9 (folate) | leafy greens, beans | anaemia; spine defects in babies
B12 (cobalamin) | meat, milk, eggs | pernicious anaemia
C (ascorbic acid) | citrus fruit, amla, guava | scurvy
D (calciferol) | sunlight, fish oil, eggs | rickets, soft bones
E (tocopherol) | nuts, seeds, plant oils | rare; nerve and muscle weakness
K | leafy greens | blood is slow to clot""", "scurvy", "C (ascorbic", ["sources", "shortage"])
lookup("hormones", "Hormones: where they are made, what they do, and what goes wrong.", """
insulin | pancreas, beta cells | lowers blood sugar | too little: diabetes mellitus
glucagon | pancreas, alpha cells | raises blood sugar |
adrenaline | adrenal medulla | prepares for emergency: heart rate, blood sugar up |
cortisol | adrenal cortex | stress, protein and sugar balance | too much: Cushing's; too little: Addison's
aldosterone | adrenal cortex | salt balance in the kidney |
thyroxine | thyroid | sets metabolic rate and growth | too little: cretinism, myxoedema, goitre; too much: exophthalmic goitre
growth hormone | anterior pituitary | body growth | too little: dwarfism; too much: gigantism, acromegaly
TSH | anterior pituitary | tells the thyroid to work |
ADH (vasopressin) | posterior pituitary | saves water in the kidney | too little: diabetes insipidus
oxytocin | posterior pituitary | contracts the womb at birth |
oestrogen | ovary | female features, repairs the womb lining |
progesterone | corpus luteum in the ovary | keeps the womb ready for pregnancy |
testosterone | testis | male features, sperm production |""", "pancreas", "insulin", ["made in", "does", "when wrong"])
lookup("cranial_and_brain_parts", "Parts of the brain and what they do.", """
cerebrum | thinking, memory, will, senses
cerebellum | balance and coordination of movement
medulla oblongata | breathing, heartbeat, swallowing and other automatic actions
hypothalamus | temperature, hunger, thirst; controls the pituitary
thalamus | relays messages from the senses to the cerebrum
pons | passes messages between the cerebellum, medulla and cerebrum
midbrain | reflexes of the eyes and ears
corpus callosum | joins the two halves of the cerebrum
spinal cord | reflexes below the neck; carries messages to and from the brain""", "balance", "cerebellum")
lookup("cell_parts", "Parts of a cell and their jobs.", """
nucleus | controls the cell; holds the chromosomes
mitochondria | release energy by respiration, stored as ATP
ribosomes | make protein
endoplasmic reticulum | transport network; rough makes protein, smooth makes fats
Golgi apparatus | packs and sends out substances
lysosomes | digest waste and worn-out parts
centrosome | starts cell division (animal cells)
cell membrane | lets chosen substances in and out
cell wall | firm cellulose cover (plant cells)
chloroplast | makes food by photosynthesis (plant cells)
vacuole | stores water, food and waste; keeps plant cells firm
cytoplasm | jelly where the cell's reactions happen""", "respiration", "mitochondria")
lookup("eye_defects", "Defects of the eye, their cause and correction.", """
myopia (short sight) | eyeball too long or lens too curved; image in front of the retina | concave (diverging) lens
hypermetropia (long sight) | eyeball too short or lens too flat; image behind the retina | convex (converging) lens
astigmatism | cornea curved unevenly | cylindrical lens
presbyopia | lens stiffens with age | convex lens, or bifocals
cataract | lens turns cloudy | surgery, replacement lens
colour blindness | missing or faulty cones; sex-linked | none
night blindness | lack of vitamin A, so rods work poorly | vitamin A""", "concave", "myopia", ["cause", "correction"])
lookup("digestive_enzymes", "Digestive enzymes: where they act and on what.", """
salivary amylase (ptyalin) | mouth | starch to maltose | slightly alkaline to neutral
pepsin | stomach | proteins to peptones | strongly acidic
rennin | stomach (infants) | curdles milk protein | acidic
trypsin | small intestine, from the pancreas | proteins and peptones to peptides | alkaline
pancreatic amylase | small intestine, from the pancreas | starch to maltose | alkaline
lipase | small intestine, from the pancreas | fats to fatty acids and glycerol | alkaline
maltase | small intestine | maltose to glucose | alkaline
sucrase | small intestine | sucrose to glucose and fructose | alkaline
lactase | small intestine | lactose to glucose and galactose | alkaline
erepsin (peptidases) | small intestine | peptides to amino acids | alkaline""", "stomach", "pepsin", ["acts in", "does", "conditions"])
lookup("blood_parts", "What each part of the blood does.", """
red blood cells | 4.5-5 million per mm3 | carry oxygen with haemoglobin; no nucleus; live about 120 days
white blood cells | 4,000-8,000 per mm3 | fight infection; some eat germs, some make antibodies
platelets | 200,000-400,000 per mm3 | start blood clotting
plasma | about 55% of blood | carries food, wastes, hormones and heat""", "clotting", "platelets")
lookup("human_diseases", "Common infectious diseases: cause, spread and prevention. General knowledge, not medical advice.", """
malaria | Plasmodium (protozoan) | female Anopheles mosquito | nets, no standing water
dengue | virus | Aedes mosquito, bites by day | no standing water
typhoid | Salmonella typhi (bacterium) | food and water | clean water, vaccine
cholera | Vibrio cholerae (bacterium) | food and water | clean water, sanitation
tuberculosis | Mycobacterium tuberculosis (bacterium) | air | BCG vaccine, full treatment
influenza | virus | air, touch | vaccine, hand washing
AIDS | HIV (virus) | blood, sexual contact, mother to child | safe sex, clean needles, tested blood
hepatitis B | virus | blood and body fluids | vaccine
polio | virus | food and water | vaccine
rabies | virus | bite of an infected animal | wash the wound, vaccine at once
tetanus | Clostridium tetani (bacterium) | dirty wounds | vaccine
measles | virus | air | vaccine
ringworm | fungus | touch | clean dry skin""", "Anopheles", "malaria", ["cause", "spreads by", "prevention"])
lookup("indian_soils", "Soils of India: where, features and crops.", """
alluvial | northern plains, river deltas | fertile, rich in potash, poor in nitrogen; khadar new, bhangar old | rice, wheat, sugarcane
black (regur) | Deccan: Maharashtra, Gujarat, MP | from lava, holds water, cracks when dry | cotton
red | Tamil Nadu, Karnataka, Chhota Nagpur | iron oxide gives the colour, porous | millets, groundnut, pulses
laterite | Western Ghats, Assam hills, Odisha | leached by heavy rain, acidic, hardens on drying | tea, coffee, cashew
desert (arid) | Rajasthan | sandy, salty, little humus | millets, barley with irrigation
mountain (forest) | Himalaya | rich in humus, varies with height | tea, spices, fruit""", "cotton", "black", ["found in", "features", "crops"])
lookup("indian_rivers", "Main rivers of India.", """
Ganga | Gangotri Glacier, Uttarakhand | Bay of Bengal | Yamuna, Son, Ghaghara, Gandak, Kosi
Yamuna | Yamunotri Glacier | joins the Ganga at Prayagraj | Chambal, Betwa, Ken
Brahmaputra | near Mansarovar, Tibet | Bay of Bengal | Dibang, Lohit, Subansiri, Teesta
Indus | near Mansarovar, Tibet | Arabian Sea | Jhelum, Chenab, Ravi, Beas, Satluj
Godavari | Trimbakeshwar, Maharashtra | Bay of Bengal | Pranhita, Indravati, Manjira
Krishna | Mahabaleshwar | Bay of Bengal | Tungabhadra, Bhima, Koyna
Kaveri | Talakaveri, Karnataka | Bay of Bengal | Hemavati, Kabini, Bhavani
Mahanadi | Chhattisgarh highlands | Bay of Bengal | Seonath, Hasdeo, Tel
Narmada | Amarkantak | Arabian Sea | Tawa, Hiran
Tapi | Satpura range, Betul | Arabian Sea | Purna, Girna""", "Amarkantak", "Narmada", ["starts", "ends", "tributaries"])
lookup("indian_crops", "Main crops of India and what they need.", """
rice | kharif | 22-32 C | 150-300 cm rain | alluvial, clayey | West Bengal, UP, Punjab
wheat | rabi | 10-15 C sowing, 21-26 C ripening | 50-100 cm rain | loam | UP, Punjab, MP
cotton | kharif | 21-30 C | 50-80 cm rain, 200 frost-free days | black | Gujarat, Maharashtra, Telangana
jute | kharif | 24-35 C | 150-250 cm rain | alluvial | West Bengal, Bihar, Assam
tea | all year | 20-30 C | 150-300 cm rain, slopes | acidic loam rich in humus | Assam, West Bengal, Tamil Nadu
coffee | all year | 15-28 C | 150-250 cm rain, shade | loam rich in humus | Karnataka, Kerala, Tamil Nadu
sugarcane | 10-18 months | 21-27 C | 75-150 cm rain | deep loam | UP, Maharashtra, Karnataka
millets | kharif | 27-32 C | 50-100 cm rain | poor sandy soils do | Rajasthan, Maharashtra, Karnataka
rubber | all year | 25-35 C | over 200 cm rain | well-drained laterite | Kerala, Tripura""", "Karnataka", "coffee", ["season", "temperature", "rain", "soil", "states"])
lookup("indian_history_dates", "Dates in modern Indian history.", """
1757 | Battle of Plassey
1764 | Battle of Buxar
1829 | Sati abolished
1853 | first passenger railway, Bombay to Thane
1857 | First War of Independence
1858 | power passes from the East India Company to the Crown
1885 | Indian National Congress founded
1905 | Partition of Bengal; Swadeshi movement
1906 | Muslim League founded
1907 | Surat Split
1911 | Partition of Bengal annulled
1916 | Lucknow Pact
1919 | Rowlatt Act; Jallianwala Bagh, 13 April; Montagu-Chelmsford reforms
1920 | Non-Cooperation Movement begins
1922 | Chauri Chaura; Non-Cooperation called off
1927 | Simon Commission appointed
1929 | Lahore session: Purna Swaraj
1930 | Dandi March, 12 March to 6 April; Civil Disobedience; first Round Table Conference
1931 | Gandhi-Irwin Pact
1932 | Poona Pact
1935 | Government of India Act
1939 | Forward Bloc founded
1940 | Lahore Resolution
1942 | Cripps Mission; Quit India, 8 August
1943 | Bose takes over the INA
1946 | Cabinet Mission; Direct Action Day, 16 August
1947 | Mountbatten Plan, 3 June; Independence, 15 August
1950 | Constitution in force, 26 January""", "Quit India", "1942")
lookup("world_history_dates", "Dates in modern world history.", """
1789 | French Revolution begins
1914 | Franz Ferdinand killed, 28 June; First World War begins
1917 | Russian Revolution; USA joins the war
1918 | Armistice, 11 November
1919 | Treaty of Versailles, 28 June
1920 | League of Nations begins
1922 | Mussolini takes power
1929 | Wall Street Crash
1933 | Hitler becomes Chancellor
1936 | Rome-Berlin Axis
1938 | Munich Pact
1939 | Germany invades Poland, 1 September; Second World War begins
1941 | Pearl Harbor, 7 December
1944 | D-Day, 6 June
1945 | Hiroshima, 6 August; Nagasaki, 9 August; UN founded, 24 October
1948 | Universal Declaration of Human Rights, 10 December
1949 | NATO founded
1955 | Bandung Conference; Warsaw Pact
1961 | Berlin Wall; first Non-Aligned summit, Belgrade
1989 | Berlin Wall falls
1991 | Soviet Union ends""", "Versailles", "1919")
lookup("un_agencies", "United Nations bodies, where they sit and what they do.", """
General Assembly | New York | all members, one vote each; budget, elections, discussion
Security Council | New York | 15 members, 5 permanent with veto: China, France, Russia, UK, USA; peace and security
International Court of Justice | The Hague | 15 judges, 9-year terms; disputes between states
Secretariat | New York | runs the UN, led by the Secretary-General
UNICEF | New York | children's health, education, protection
WHO | Geneva | health
UNESCO | Paris | education, science, culture, heritage
ILO | Geneva | work and workers
FAO | Rome | food and farming
UNHCR | Geneva | refugees
UNDP | New York | development
UNEP | Nairobi | environment""", "Paris", "UNESCO")
lookup("indian_constitution_articles", "Often-asked articles of the Indian Constitution.", """
14 | equality before law
15 | no discrimination on religion, race, caste, sex or place of birth
16 | equal opportunity in public jobs
17 | untouchability abolished
19 | six freedoms, including speech and movement
20 | protection when accused of an offence
21 | life and personal liberty
21A | free education, age 6 to 14
22 | protection against arrest and detention
23 | no human trafficking or forced labour
24 | no child labour in factories below 14
25 | freedom of religion
29 | protection of minorities' language and culture
32 | right to go to the Supreme Court for fundamental rights
40 | village panchayats
44 | uniform civil code (directive)
51A | fundamental duties
52 | President of India
61 | impeachment of the President
72 | President's power of pardon
74 | Council of Ministers advises the President
110 | money bills
123 | President's ordinances
124 | Supreme Court
226 | High Court writs
280 | Finance Commission
324 | Election Commission
352 | national emergency
356 | President's rule in a state
360 | financial emergency
368 | amending the Constitution""", "life and personal liberty", "21 ")
lookup("parliament_facts", "Facts on the Indian Parliament and offices.", """
Lok Sabha | 543 elected seats, 5-year term, minimum age 25, led by the Speaker
Rajya Sabha | up to 250 (238 elected, 12 nominated), permanent, a third retire every 2 years, minimum age 30, chaired by the Vice-President
President | 5-year term, minimum age 35, chosen by an electoral college
Vice-President | 5-year term, minimum age 35, chosen by both Houses
Prime Minister | leader of the majority in the Lok Sabha, appointed by the President
quorum | one-tenth of the House
sessions | at least two a year, no more than six months apart
money bill | starts only in the Lok Sabha; the Rajya Sabha has 14 days
Supreme Court judge | retires at 65
High Court judge | retires at 62""", "permanent", "Rajya Sabha")
lookup("figures_of_speech", "Figures of speech with an example.", """
simile | compares using like or as | as brave as a lion
metaphor | says one thing is another | the world is a stage
personification | gives human qualities to things | the wind whispered
alliteration | repeats a starting sound | silver snakes slid silently
hyperbole | exaggerates on purpose | I have told you a million times
onomatopoeia | the word sounds like the thing | buzz, hiss, bang
oxymoron | two opposite words together | deafening silence
paradox | seems to contradict itself but holds truth | the child is father of the man
irony | says the opposite of what is meant | what lovely weather, in a storm
apostrophe | speaks to someone absent or a thing | O Death, where is thy sting?
antithesis | balances opposite ideas | to err is human, to forgive divine
metonymy | a linked word stands for the thing | the pen is mightier than the sword
synecdoche | a part stands for the whole | all hands on deck
transferred epithet | an adjective moved to another noun | a sleepless night
climax | ideas rise in importance | I came, I saw, I conquered
pun | a play on two meanings | time flies like an arrow; fruit flies like a banana
euphemism | a softer word for a harsh one | passed away
litotes | understates by denying the opposite | not bad at all
anaphora | repeats the opening words | I have a dream...""", "stage", "metaphor", ["what", "example"])
lookup("idioms", "Common English idioms and what they mean.", """
a blessing in disguise | something good that seemed bad at first
bite the bullet | face something hard bravely
break the ice | make people feel at ease at the start
burn the midnight oil | work late into the night
call it a day | stop working
cost an arm and a leg | be very expensive
cry over spilt milk | complain about what cannot be undone
cut corners | do something badly to save time or money
get cold feet | lose courage at the last moment
hit the nail on the head | say exactly the right thing
in hot water | in trouble
kill two birds with one stone | get two things done at once
let the cat out of the bag | give away a secret
miss the boat | lose a chance
once in a blue moon | very rarely
on the ball | alert and quick
pull someone's leg | tease
sit on the fence | not take a side
spill the beans | give away a secret
the ball is in your court | it is your turn to decide
the last straw | the final problem that makes it unbearable
through thick and thin | in good and bad times
turn a blind eye | pretend not to notice
under the weather | slightly ill
wild goose chase | a pointless search""", "rarely", "blue moon")
lookup("prefixes", "Prefixes and what they mean.", """
anti- | against | antiseptic
auto- | self | autograph
bi- | two | bicycle
circum- | around | circumference
contra- | against | contradict
de- | down, remove | descend
dis- | not, apart | disagree
ex- | out, former | export
extra- | beyond | extraordinary
hyper- | too much | hyperactive
hypo- | under, too little | hypothermia
in-, im-, il-, ir- | not | impossible
inter- | between | international
intra- | within | intravenous
macro- | large | macroscopic
micro- | small | microscope
mis- | wrongly | misjudge
mono- | one | monologue
multi- | many | multicolour
neo- | new | neolithic
omni- | all | omnipresent
over- | too much | overeat
poly- | many | polygon
post- | after | postpone
pre- | before | predict
pro- | for, forward | progress
re- | again | rewrite
semi- | half | semicircle
sub- | under | submarine
super- | above | supernatural
tele- | far | telephone
trans- | across | transport
ultra- | beyond | ultraviolet
un- | not | unhappy""", "half", "semi-")
lookup("confusing_prepositions", "Which preposition goes with a word.", """
accused | of | accused of theft
agree | with a person, to a plan, on a point | I agree with you
angry | with a person, at a thing | angry with me
arrive | at a place, in a city or country | arrive in Delhi
capable | of | capable of winning
comply | with | comply with the rules
congratulate | on | congratulate on the win
consist | of | consists of ten parts
deal | with a problem, in goods | deals in silk
depend | on | depends on you
die | of an illness, from an injury | died of fever
different | from | different from mine
fond | of | fond of music
good | at | good at chess
insist | on | insisted on paying
interested | in | interested in art
jealous | of | jealous of them
look | after (care), for (search), into (examine), up (find) | look after them
married | to | married to a doctor
prefer | to | tea to coffee
prevent | from | prevented from going
proud | of | proud of you
refrain | from | refrain from smoking
superior, inferior, senior, junior, prior | to | senior to me
suffer | from | suffers from asthma
surprised | at, by | surprised at the news
yield | to | yield to pressure""", "to", "prefer")
lookup("collective_nouns", "Collective nouns for groups.", """
ants | an army or colony
bees | a swarm or hive
birds | a flock
cards | a pack or deck
cattle | a herd
crows | a murder
dancers | a troupe
elephants | a herd or parade
experts | a panel
fish | a shoal or school
flowers | a bouquet or bunch
geese | a gaggle; in flight, a skein
grapes | a bunch
judges | a bench
keys | a bunch
lions | a pride
monkeys | a troop
owls | a parliament
players | a team
puppies | a litter
sailors | a crew
sheep | a flock
ships | a fleet
singers | a choir
soldiers | an army or regiment
stars | a galaxy or constellation
thieves | a gang
whales | a pod
wolves | a pack""", "pride", "lions")
lookup("computer_shortcuts", "Keyboard shortcuts in popular apps.", """
VS Code: command palette | Ctrl+Shift+P
VS Code: find a file | Ctrl+P
VS Code: rename a symbol | F2
VS Code: several cursors | Alt+Click, or Ctrl+D for the next match
VS Code: move a line | Alt+Up or Alt+Down
VS Code: comment a line | Ctrl+/
VS Code: terminal | Ctrl+`
VS Code: format the file | Shift+Alt+F
Chrome: reopen a closed tab | Ctrl+Shift+T
Chrome: developer tools | F12
Chrome: private window | Ctrl+Shift+N
Chrome: search tabs | Ctrl+Shift+A
Excel: sum | Alt+=
Excel: today's date | Ctrl+;
Excel: turn filters on | Ctrl+Shift+L
Excel: edit a cell | F2
Excel: lock a reference | F4
Excel: whole column | Ctrl+Space
Word: heading 1 | Ctrl+Alt+1
Word: page break | Ctrl+Enter
PowerPoint: start the show | F5
PowerPoint: duplicate a slide | Ctrl+D
Gmail: write | C
Gmail: archive | E
YouTube: 10 seconds back or on | J or L
YouTube: frame by frame when paused | , or .
Figma: frame | F
Figma: hide the interface | Ctrl+\\""", "Ctrl+Shift+T", "closed tab")
lookup("http_status_meanings", "HTTP status codes, why they happen and what to do.", """
200 | OK
201 | created
204 | worked, nothing to return
301 | moved for good; update the link
302 | moved for now
304 | not changed; use the saved copy
400 | bad request; check the body and parameters
401 | not signed in; check the key or token
403 | signed in but not allowed
404 | nothing there; check the address
405 | wrong method, such as GET where POST is needed
408 | took too long to send
409 | conflicts with what exists
410 | gone for good
413 | upload too large
415 | wrong content type
418 | I'm a teapot, a joke from 1998
422 | understood but not valid; check the fields
429 | too many requests; wait and retry more slowly
500 | the server's own error; look at its log
502 | the server behind this one gave a bad answer or is down
503 | overloaded or in maintenance; try later
504 | the server behind this one took too long""", "slowly", "429")
lookup("git_words", "What a git term means.", """
HEAD | the commit you are on now
index (staging area) | what will go into the next commit
branch | a movable name for a line of commits
remote | a copy of the repository somewhere else
origin | the usual name of the main remote
fetch | download new commits without touching your files
pull | fetch, then merge into your branch
rebase | replay your commits on top of another branch
merge | join two lines of commits
cherry-pick | copy one commit onto this branch
stash | set changes aside for now
reflog | a diary of where HEAD has been; finds lost commits
detached HEAD | you are on a commit, not a branch; make a branch to keep new work
fast-forward | a merge that only moves the branch name on
squash | join several commits into one
tag | a fixed name for one commit, often a version
bisect | halve the history to find the commit that broke it
submodule | another repository inside this one""", "lost commits", "reflog")
lookup("startup_words", "Startup and investment terms in plain words.", """
ARR | yearly value of subscriptions running now
bootstrapping | building with your own money and sales
burn rate | money lost each month
CAC | cost to win one customer
cap table | who owns how much
churn | customers or income lost in a period
cliff | time before any shares are earned, often a year
convertible note | a loan that turns into shares later
dilution | your share shrinking when new shares are made
due diligence | the investor's checks before paying
exit | selling the company or listing it
LTV | what one customer brings over their whole stay
MVP | the smallest version that tests the idea
moat | what stops others copying you
pivot | changing direction but keeping what was learned
post-money | value including the new investment
pre-money | value before the new investment
product-market fit | people want it enough to pull it from you
runway | months until the money ends
SAFE | money now for shares at the next round
seed round | the first real outside money
term sheet | the outline of a deal, mostly not binding
TAM, SAM, SOM | whole market, the part you can serve, the part you can win
traction | proof that people use or pay
vesting | earning shares over time
unit economics | whether one sale makes money""", "months", "runway")
lookup("logical_fallacies", "Faulty arguments, and how to spot them.", """
ad hominem | attacks the person, not the argument
straw man | attacks a twisted version of the argument
false dilemma | pretends there are only two choices
slippery slope | claims one step must lead to disaster
circular reasoning | uses the conclusion as the proof
hasty generalisation | concludes from too few cases
appeal to authority | true because someone important said so
appeal to popularity | true because many believe it
appeal to emotion | swaps feelings for reasons
red herring | changes the subject
false cause | it came first, so it caused it
sunk cost | carry on because so much is already spent
moving the goalposts | changes the standard once it is met
whataboutism | answers a charge with another charge
no true Scotsman | shuts out examples that do not fit
burden of proof | prove me wrong, instead of proving it
survivorship bias | looks only at the winners
cherry picking | shows only the evidence that fits""", "twisted", "straw man")
lookup("mental_models", "Ways of thinking about a problem, and when to use each.", """
first principles | break it into facts you are sure of, then build up | when copying others is not enough
inversion | ask what would make it fail, then avoid that | plans and safety
second-order thinking | ask "and then what?" twice | decisions with side effects
opportunity cost | what you give up by choosing this | choosing between uses of time
80/20 | a few causes give most of the result | deciding what to do first
Occam's razor | try the simplest explanation first | debugging
Hanlon's razor | do not blame malice for what a mistake explains | conflict
circle of competence | know where your knowledge ends | big bets
regret minimisation | which choice will you regret least at 80? | life decisions
reversible or not | decide fast if it can be undone, slowly if not | everyday choices
bottleneck | only fixing the slowest step speeds up the whole | processes
map is not the territory | the plan is not the reality | when the numbers and the world disagree
margin of safety | leave room for being wrong | money and time
Pre-mortem | imagine it failed; write down why | before starting""", "fail", "inversion", ["how", "best for"])
lookup("scientists", "Scientists and what they are known for.", """
Aryabhata | place value, value of pi, Earth's rotation
C V Raman | scattering of light, Raman effect; Nobel Prize 1930
J C Bose | radio waves; plant response
S N Bose | Bose-Einstein statistics
Homi Bhabha | India's nuclear programme
A P J Abdul Kalam | missiles and launch vehicles; President of India
Srinivasa Ramanujan | number theory, infinite series
Galileo | telescope astronomy, laws of falling bodies
Isaac Newton | laws of motion, gravitation, calculus, optics
Michael Faraday | electromagnetic induction, laws of electrolysis
James Clerk Maxwell | electromagnetic theory
Albert Einstein | relativity, photoelectric effect
Marie Curie | radioactivity, polonium and radium
Ernest Rutherford | nucleus of the atom
Niels Bohr | electron shells
Charles Darwin | evolution by natural selection
Gregor Mendel | laws of inheritance
Louis Pasteur | germ theory, pasteurisation, rabies vaccine
Alexander Fleming | penicillin
Watson, Crick, Franklin and Wilkins | structure of DNA
Dmitri Mendeleev | periodic table
Antoine Lavoisier | conservation of mass, role of oxygen
John Dalton | atomic theory""", "inheritance", "Mendel")
lookup("si_prefixes", "SI prefixes and their size.", """
quetta | Q | 10^30
yotta | Y | 10^24
zetta | Z | 10^21
exa | E | 10^18
peta | P | 10^15
tera | T | 10^12
giga | G | 10^9
mega | M | 10^6
kilo | k | 10^3
hecto | h | 10^2
deca | da | 10^1
deci | d | 10^-1
centi | c | 10^-2
milli | m | 10^-3
micro | u | 10^-6
nano | n | 10^-9
pico | p | 10^-12
femto | f | 10^-15
atto | a | 10^-18""", "10^-9", "nano")
lookup("first_aid", "First aid: what to do if someone is burnt, bleeding, choking, bitten, faints or is hurt, while help is on the way. In an emergency in India call 112 first; elsewhere use the local number.", """
heavy bleeding | press hard on the wound with a clean cloth and do not let go; call for help
burn | cool under running water for 20 minutes; no ice, butter or toothpaste; cover loosely
choking adult, cannot cough | 5 firm blows between the shoulder blades, then 5 belly thrusts; repeat; call for help
not breathing | call for help, push hard and fast in the middle of the chest, about 100-120 a minute
nosebleed | sit up, lean forward, pinch the soft part of the nose for 10-15 minutes
fainting | lay them flat, raise the legs, loosen tight clothes; get help if not awake in a minute
electric shock | switch off the power first; do not touch them until it is off; call for help
snake bite | keep still, keep the limb low, go to hospital at once; do not cut or suck
fracture | keep it still and supported; do not straighten it; get help
heat stroke | move to shade, cool with water and fanning, call for help
swallowed poison | call for help; do not make them vomit; keep the container
seizure | clear space, cushion the head, nothing in the mouth, time it; call for help if over 5 minutes""", "20 minutes", "burn")
lookup("emergency_numbers_india", "Emergency and helpline numbers in India. Check locally, since numbers can change.", """
all emergencies | 112
police | 100
fire | 101
ambulance | 102 or 108
child helpline | 1098
women's helpline | 1091 or 181
cyber crime | 1930
mental health (Tele-MANAS) | 14416
railway helpline | 139
road accident | 1073""", "1098", "child")
lookup("paper_sizes", "Paper sizes in millimetres and in pixels at 300 dpi.", """
A0 | 841 x 1189 mm | 9933 x 14043 px
A1 | 594 x 841 mm | 7016 x 9933 px
A2 | 420 x 594 mm | 4961 x 7016 px
A3 | 297 x 420 mm | 3508 x 4961 px
A4 | 210 x 297 mm | 2480 x 3508 px
A5 | 148 x 210 mm | 1748 x 2480 px
A6 | 105 x 148 mm | 1240 x 1748 px
Letter | 216 x 279 mm | 2550 x 3300 px
Legal | 216 x 356 mm | 2550 x 4200 px""", "2480 x 3508", "A4")
lookup("social_image_sizes", "Picture and video sizes for social sites, in pixels. Sites change these from time to time.", """
Instagram post, portrait | 1080 x 1350
Instagram post, square | 1080 x 1080
Instagram story, reel | 1080 x 1920
YouTube thumbnail | 1280 x 720
YouTube channel banner | 2560 x 1440
YouTube short, TikTok | 1080 x 1920
X post picture | 1600 x 900
X header | 1500 x 500
LinkedIn post | 1200 x 627
LinkedIn banner | 1584 x 396
Facebook cover | 851 x 315
link preview (Open Graph) | 1200 x 630
Discord icon | 512 x 512
GitHub social preview | 1280 x 640
Play Store feature graphic | 1024 x 500
app icon, Play Store | 512 x 512
app icon, App Store | 1024 x 1024""", "1280 x 720", "thumbnail")
lookup("regex_recipes", "Ready patterns for common things.", r"""
email, simple | [\w.+-]+@[\w-]+\.[\w.]+
web address | https?://[^\s<>"]+
Indian mobile number | (?:\+91[\s-]?)?[6-9]\d{9}
Indian PIN code | \b[1-9]\d{5}\b
PAN card format | [A-Z]{5}\d{4}[A-Z]
GST number format | \d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]
date 2026-12-31 | \d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])
time, 24 hour | (?:[01]\d|2[0-3]):[0-5]\d
hex colour | #(?:[0-9a-fA-F]{3}){1,2}\b
IPv4 address | (?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)
HTML tag | </?[a-zA-Z][^>]*>
repeated word | \b(\w+)\s+\1\b
number with commas | \d{1,3}(?:,\d{3})*(?:\.\d+)?
hashtag | #\w+
blank lines | ^\s*$\n?""", r"[1-9]\d{5}", "PIN code")
lookup("file_signatures", "First bytes of a file, to tell what it really is.", """
PNG | 89 50 4E 47
JPEG | FF D8 FF
GIF | 47 49 46 38
PDF | 25 50 44 46
ZIP, docx, xlsx, apk, jar | 50 4B 03 04
RAR | 52 61 72 21
7z | 37 7A BC AF 27 1C
gzip | 1F 8B
Windows program (exe, dll) | 4D 5A
ELF (Linux program) | 7F 45 4C 46
MP3 with tags | 49 44 33
MP4 | ftyp at byte 4
WAV, AVI, WebP | 52 49 46 46
SQLite | 53 51 4C 69 74 65
Java class | CA FE BA BE""", "4D 5A", "exe")


@cap("What a gas or salt test result means: describe what was seen and get the likely ions.", "copper", seen="blue precipitate that turns inky blue")
def identify_from_test(seen: str):
    w = {x for x in re.findall(r"[a-z]+", seen.lower()) if x not in
         {"a", "the", "that", "with", "and", "turns", "in", "is", "it", "of", "precipitate", "solution", "gives", "to", "then"}}
    best = []
    for t in ("sodium_hydroxide_test", "ammonia_solution_test", "gas_tests", "anion_tests", "flame_colours"):
        for b in re.split(r"\n\n|\n(?=\S)", CAPS[t].fn("")):
            n = len(w & set(re.findall(r"[a-z]+", b.lower())))
            if n:
                best.append((n, t.replace("_", " "), b))
    if not best:
        raise Bad("nothing in the test tables matches that")
    top = max(best)[0]
    return "\n".join(f"{t}: {b}" for n, t, b in best if n == top)


@cap("Quiz on any fact table: gives a question and its answer. Topic is a table name such as hormones or ores.", "Answer:", topic="hormones")
def quiz_from_facts(topic: str):
    import random
    t = topic.strip().lower().replace(" ", "_")
    c = CAPS.get(t) or next((v for k, v in CAPS.items() if v.group == "facts and reference" and t[:5] in k), None)
    if c is None or c.group != "facts and reference":
        raise Bad("topics: " + ", ".join(k for k, v in CAPS.items() if v.group == "facts and reference"))
    row = random.choice(c.fn("").splitlines()).split(" - ")
    return f"Question: what goes with \"{row[0]}\"? ({c.about.split('.')[0]})\nAnswer: {' - '.join(row[1:])}"


@cap("Which of the fact tables mention a word.", "vitamins", word="scurvy")
def search_facts(word: str):
    out = [f"{k}: {ln}" for k, c in CAPS.items() if c.group == "facts and reference" and k not in
           ("search_facts", "quiz_from_facts", "identify_from_test") for ln in c.fn("").splitlines() if word.lower() in ln.lower()]
    return "\n".join(out[:20]) or f"no table mentions {word}"
