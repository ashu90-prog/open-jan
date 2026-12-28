"""Chemistry, circuits and biology that need a method, not one formula."""
import math
import re
from collections import Counter
from fractions import Fraction

from .core import Bad, cap, group, items, num, nums

group("science")
_E = """H Hydrogen 1.008|He Helium 4.0026|Li Lithium 6.94|Be Beryllium 9.0122|B Boron 10.81|C Carbon 12.011|N Nitrogen 14.007|O Oxygen 15.999|F Fluorine 18.998|Ne Neon 20.180|Na Sodium 22.990|Mg Magnesium 24.305|Al Aluminium 26.982|Si Silicon 28.085|P Phosphorus 30.974|S Sulphur 32.06|Cl Chlorine 35.45|Ar Argon 39.95|K Potassium 39.098|Ca Calcium 40.078|Sc Scandium 44.956|Ti Titanium 47.867|V Vanadium 50.942|Cr Chromium 51.996|Mn Manganese 54.938|Fe Iron 55.845|Co Cobalt 58.933|Ni Nickel 58.693|Cu Copper 63.546|Zn Zinc 65.38|Ga Gallium 69.723|Ge Germanium 72.630|As Arsenic 74.922|Se Selenium 78.971|Br Bromine 79.904|Kr Krypton 83.798|Rb Rubidium 85.468|Sr Strontium 87.62|Y Yttrium 88.906|Zr Zirconium 91.224|Nb Niobium 92.906|Mo Molybdenum 95.95|Tc Technetium 97|Ru Ruthenium 101.07|Rh Rhodium 102.91|Pd Palladium 106.42|Ag Silver 107.87|Cd Cadmium 112.41|In Indium 114.82|Sn Tin 118.71|Sb Antimony 121.76|Te Tellurium 127.60|I Iodine 126.90|Xe Xenon 131.29|Cs Caesium 132.91|Ba Barium 137.33|La Lanthanum 138.91|Ce Cerium 140.12|Pr Praseodymium 140.91|Nd Neodymium 144.24|Pm Promethium 145|Sm Samarium 150.36|Eu Europium 151.96|Gd Gadolinium 157.25|Tb Terbium 158.93|Dy Dysprosium 162.50|Ho Holmium 164.93|Er Erbium 167.26|Tm Thulium 168.93|Yb Ytterbium 173.05|Lu Lutetium 174.97|Hf Hafnium 178.49|Ta Tantalum 180.95|W Tungsten 183.84|Re Rhenium 186.21|Os Osmium 190.23|Ir Iridium 192.22|Pt Platinum 195.08|Au Gold 196.97|Hg Mercury 200.59|Tl Thallium 204.38|Pb Lead 207.2|Bi Bismuth 208.98|Po Polonium 209|At Astatine 210|Rn Radon 222|Fr Francium 223|Ra Radium 226|Ac Actinium 227|Th Thorium 232.04|Pa Protactinium 231.04|U Uranium 238.03|Np Neptunium 237|Pu Plutonium 244|Am Americium 243|Cm Curium 247|Bk Berkelium 247|Cf Californium 251|Es Einsteinium 252|Fm Fermium 257|Md Mendelevium 258|No Nobelium 259|Lr Lawrencium 262|Rf Rutherfordium 267|Db Dubnium 268|Sg Seaborgium 269|Bh Bohrium 270|Hs Hassium 269|Mt Meitnerium 278|Ds Darmstadtium 281|Rg Roentgenium 282|Cn Copernicium 285|Nh Nihonium 286|Fl Flerovium 289|Mc Moscovium 290|Lv Livermorium 293|Ts Tennessine 294|Og Oganesson 294"""
EL = {}
for _i, _r in enumerate(_E.split("|"), 1):
    _s, _n, _m = _r.split()
    EL[_s] = (_i, _n, float(_m))
SCHOOL = {"H": 1, "C": 12, "N": 14, "O": 16, "Na": 23, "Mg": 24, "Al": 27, "P": 31, "S": 32, "Cl": 35.5, "K": 39, "Ca": 40, "Fe": 56, "Cu": 64, "Zn": 65, "Ag": 108, "Pb": 207}
SUB = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def atoms(f: str) -> Counter:
    f = re.sub(r"\((?:s|l|g|aq)\)$", "", f.translate(SUB).replace(" ", ""))
    out = Counter()
    for part in re.split(r"[·.*]", f):
        m = re.match(r"(\d+)(?=[A-Z(\[])", part)
        k = int(m[1]) if m else 1
        part = part[m.end():] if m else part
        st = [Counter()]
        pos = 0
        for t in re.finditer(r"([A-Z][a-z]?)(\d*)|([(\[])|[)\]](\d*)", part):
            if t.start() != pos:
                break
            pos = t.end()
            if t[1]:
                if t[1] not in EL:
                    raise Bad(f"{t[1]!r} is not an element (capitals matter: Co is cobalt, CO is carbon monoxide)")
                st[-1][t[1]] += int(t[2] or 1)
            elif t[3]:
                st.append(Counter())
            else:
                if len(st) < 2:
                    raise Bad(f"the brackets in {f!r} do not match")
                g = st.pop()
                for e, n in g.items():
                    st[-1][e] += n * int(t[4] or 1)
        if pos != len(part) or len(st) != 1:
            raise Bad(f"I cannot read {f!r} as a formula")
        for e, n in st[0].items():
            out[e] += n * k
    if not out:
        raise Bad(f"I cannot read {f!r} as a formula")
    return out


def mass(f: str) -> float:
    return sum(EL[e][2] * n for e, n in atoms(f).items())


@cap("Molar mass of any compound, brackets and water of crystallisation included, with rounded school values too.", "249.677", formula="CuSO4.5H2O")
def molar_mass(formula: str):
    a = atoms(formula)
    s = "\n".join(f"  {e} x {n} = {num(round(EL[e][2] * n, 3))}" for e, n in a.items())
    sch = sum(SCHOOL.get(e, round(EL[e][2])) * n for e, n in a.items())
    return f"{formula} = {num(round(mass(formula), 3))} g/mol\n{s}\nwith rounded school values: {num(sch)}"


@cap("Percentage by mass of every element in a compound.", "O: 88.8", formula="H2O")
def percentage_composition(formula: str):
    m = mass(formula)
    return "\n".join(f"{e}: {EL[e][2] * n / m * 100:.2f}%" for e, n in atoms(formula).items())


@cap("Atoms of each element in a formula.", "O: 6", formula="Ca(NO3)2")
def count_atoms(formula: str):
    a = atoms(formula)
    return "\n".join(f"{e}: {n}" for e, n in a.items()) + f"\ntotal {sum(a.values())}"


@cap("Balance a chemical equation.", "4 Fe + 3 O2 -> 2 Fe2O3", equation="Fe + O2 -> Fe2O3")
def balance_equation(equation: str):
    p = re.split(r"\s*(?:->|→|=+>?|⟶)\s*", equation.strip())
    if len(p) != 2:
        raise Bad("write it like Fe + O2 -> Fe2O3")
    sides = [[re.sub(r"^\d+\s*(?=[A-Z(\[])", "", x.strip()) for x in s.split(" + " if " + " in s else "+")] for s in p]
    sp = sides[0] + sides[1]
    A = [atoms(x) for x in sp]
    els = sorted({e for a in A for e in a})
    m = [[Fraction(a[e] * (1 if i < len(sides[0]) else -1)) for i, a in enumerate(A)] for e in els]
    n, r, piv = len(sp), 0, []
    for c in range(n):
        k = next((i for i in range(r, len(m)) if m[i][c]), None)
        if k is None:
            continue
        m[r], m[k] = m[k], m[r]
        m[r] = [x / m[r][c] for x in m[r]]
        for i in range(len(m)):
            if i != r:
                m[i] = [x - m[i][c] * y for x, y in zip(m[i], m[r])]
        piv.append(c)
        r += 1
    free = [c for c in range(n) if c not in piv]
    if len(free) != 1:
        raise Bad("it cannot be balanced: an element is missing from one side" if not free else "it has more than one answer; it is really two reactions at once")
    v = [Fraction(0)] * n
    v[free[0]] = Fraction(1)
    for i, c in enumerate(piv):
        v[c] = -m[i][free[0]]
    L = math.lcm(*[x.denominator for x in v])
    v = [int(x * L) for x in v]
    g = math.gcd(*v)
    v = [x // g for x in v]
    if min(v) <= 0:
        raise Bad("it cannot be balanced as written; check which side each substance is on")
    t = [(f"{k} " if k > 1 else "") + s for k, s in zip(v, sp)]
    return " + ".join(t[:len(sides[0])]) + " -> " + " + ".join(t[len(sides[0]):])


@cap("How much product a reaction gives from a mass of one reactant. Balances the equation first.", "36.0", equation="H2 + O2 -> H2O", given="H2", mass_g=4.032, find="H2O")
def reaction_mass(equation: str, given: str, mass_g: float, find: str):
    b = balance_equation(equation)
    c = {}
    for t in re.split(r" \+ | -> ", b):
        m = re.match(r"(?:(\d+) )?(.+)", t)
        c[m[2]] = int(m[1] or 1)
    if given not in c or find not in c:
        raise Bad(f"use formulas from the equation: {', '.join(c)}")
    n = mass_g / mass(given)
    k = n * c[find] / c[given]
    return f"{b}\n{num(mass_g)} g {given} = {num(round(n, 4))} mol\n{given}:{find} = {c[given]}:{c[find]}, so {num(round(k, 4))} mol {find} = {num(round(k * mass(find), 3))} g" + f"\n({num(round(k * 22.4, 3))} litres at STP if it is a gas)"


@cap("Which reactant runs out first, and what is left of the other.", "limiting: H2", equation="H2 + O2 -> H2O", first="H2", first_g=2, second="O2", second_g=32)
def limiting_reagent(equation: str, first: str, first_g: float, second: str, second_g: float):
    b = balance_equation(equation)
    c = {m[2]: int(m[1] or 1) for m in (re.match(r"(?:(\d+) )?(.+)", t) for t in re.split(r" \+ | -> ", b))}
    a, d = first_g / mass(first) / c[first], second_g / mass(second) / c[second]
    lim, oth, ex = (first, second, (d - a) * c[second] * mass(second)) if a <= d else (second, first, (a - d) * c[first] * mass(first))
    return f"{b}\nlimiting: {lim}\n{num(round(ex, 3))} g of {oth} is left over"


@cap("Empirical formula from percentages or masses, and the molecular formula if the molar mass is given.", "C6H12O6", composition="C 40, H 6.7, O 53.3", molar_mass_value=180)
def empirical_formula(composition: str, molar_mass_value: float = 0):
    p = re.findall(r"([A-Z][a-z]?)\D*?([\d.]+)", composition)
    if not p:
        raise Bad("write it like C 40, H 6.7, O 53.3")
    r = {e: float(v) / EL[e][2] for e, v in p}
    m = min(r.values())
    for k in range(1, 9):
        t = {e: v / m * k for e, v in r.items()}
        if all(abs(x - round(x)) < .08 * max(1, k / 2) for x in t.values()):
            break
    n = {e: round(x) for e, x in t.items()}
    f = lambda q: "".join(e + (str(x * q) if x * q > 1 else "") for e, x in n.items())
    out = f"empirical {f(1)} (mole ratio {', '.join(f'{e} {r[e] / m:.2f}' for e in r)})"
    if molar_mass_value:
        out += f"\nmolecular {f(max(1, round(molar_mass_value / mass(f(1)))))}"
    return out


@cap("Electron arrangement of an element: shells, subshells and valency.", "2, 8, 1", element="Na")
def electron_configuration(element: str):
    e = element.strip()
    s = next((k for k, v in EL.items() if k == e or v[1].lower() == e.lower() or str(v[0]) == e), None)
    if not s:
        raise Bad(f"I do not know the element {element!r}")
    z, name, _ = EL[s]
    left, sub, sh = z, [], Counter()
    for x in "1s 2s 2p 3s 3p 4s 3d 4p 5s 4d 5p 6s 4f 5d 6p 7s 5f 6d 7p".split():
        if left <= 0:
            break
        k = min(left, {"s": 2, "p": 6, "d": 10, "f": 14}[x[1]])
        sub.append([x, k])
        left -= k
    d = dict(map(tuple, sub))
    note = ""
    if s in ("Cr", "Mo", "Cu", "Ag", "Au"):
        o, i = {"Cr": ("3d", "4s"), "Mo": ("4d", "5s"), "Cu": ("3d", "4s"), "Ag": ("4d", "5s"), "Au": ("5d", "6s")}[s]
        d[o] += 1
        d[i] -= 1
        note = "\n(an exception: a half-full or full d subshell is steadier)"
    for x, k in d.items():
        sh[int(x[0])] += k
    v = sh[max(sh)]
    val = "0 (noble gas)" if z in (2, 10, 18, 36, 54, 86) else str(v if v <= 4 else 8 - v) if z <= 20 else "varies"
    return f"{name} ({s}), atomic number {z}\nshells {', '.join(str(sh[i]) for i in sorted(sh))}\n{' '.join(f'{x}{k}' for x, k in d.items() if k)}\nvalency {val}{note}"


@cap("Look up any of the 118 elements by symbol, name or number.", "Tungsten", which="W")
def periodic_table(which: str):
    w = which.strip()
    for s, (z, n, m) in EL.items():
        if w in (s, str(z)) or w.lower() == n.lower() or (w.lower() == "sulfur" and s == "S"):
            per = next(i for i, x in enumerate((2, 10, 18, 36, 54, 86, 118), 1) if z <= x)
            return f"{n} ({s}): atomic number {z}, relative atomic mass {num(m)}, period {per}"
    raise Bad(f"no element matches {which!r}")


IONS = {"H": 1, "Li": 1, "Na": 1, "K": 1, "Ag": 1, "NH4": 1, "Mg": 2, "Ca": 2, "Ba": 2, "Zn": 2, "Pb": 2, "Cu": 2, "Fe": 2, "Al": 3, "Cr": 3,
        "F": -1, "Cl": -1, "Br": -1, "I": -1, "OH": -1, "NO3": -1, "NO2": -1, "HCO3": -1, "MnO4": -1, "ClO3": -1, "CH3COO": -1, "HSO4": -1, "CN": -1,
        "O": -2, "S": -2, "SO4": -2, "SO3": -2, "CO3": -2, "CrO4": -2, "Cr2O7": -2, "ZnO2": -2, "PbO2": -2, "N": -3, "P": -3, "PO4": -3, "AlO2": -1}


@cap("Write an ionic formula by crossing valencies. Give metals with more than one valency as Fe3 or Cu1.", "Al2(SO4)3", positive="Al", negative="SO4")
def ionic_formula(positive: str, negative: str):
    m = re.fullmatch(r"([A-Z][a-z]?)([1-4])", positive)
    a = (m[1], int(m[2])) if m and positive not in IONS else (positive, IONS.get(positive))
    b = IONS.get(negative)
    if not a[1] or a[1] < 0 or not b or b > 0:
        raise Bad(f"I know these ions: {', '.join(IONS)}")
    L = math.lcm(a[1], -b)
    x, y = L // a[1], L // -b
    w = lambda s, n: s if n == 1 else f"({s}){n}" if len(re.findall("[A-Z]", s)) > 1 else f"{s}{n}"
    return w(a[0], x) + w(negative, y)


@cap("Oxidation number of one element in a compound or ion.", "+7", formula="KMnO4", element="Mn")
def oxidation_number(formula: str, element: str, charge: int = 0):
    a = atoms(formula)
    if element not in a:
        raise Bad(f"{element} is not in {formula}")
    if len(a) == 1:
        return "0" if not charge else f"{charge / a[element]:+g}"
    fix = {"F": -1, "Li": 1, "Na": 1, "K": 1, "Rb": 1, "Cs": 1, "Ag": 1, "Mg": 2, "Ca": 2, "Ba": 2, "Zn": 2, "Al": 3, "H": 1, "O": -2, "Cl": -1, "Br": -1, "I": -1, "S": -2}
    if set(a) <= {"H", "Li", "Na", "K", "Ca", "Mg", "Al"} and "H" in a:
        fix["H"] = -1
    if set(a) - {"O"} <= {"H", "Na", "K", "Ba"} and "O" in a and a["O"] * 1 >= sum(a[e] * (2 if e == "Ba" else 1) for e in a if e != "O"):
        fix["O"] = -1
    t = charge
    for e, n in a.items():
        if e != element:
            if e not in fix:
                raise Bad(f"I would need to know the oxidation number of {e} as well")
            t -= fix[e] * n
    return f"{element} in {formula}: {num(t / a[element]) if t < 0 else '+' + num(t / a[element])}"


@cap("Test and colour for a gas or a metal ion, as asked in practicals.", "lime water", substance="CO2")
def practical_test(substance: str):
    t = {"co2": "carbon dioxide: turns lime water milky, clear again in excess", "so2": "sulphur dioxide: burning-sulphur smell; turns acidified potassium dichromate paper from orange to green and decolourises pink permanganate", "h2": "hydrogen: burns with a pop", "o2": "oxygen: relights a glowing splint", "cl2": "chlorine: greenish-yellow; turns moist starch-iodide paper blue-black and bleaches moist litmus", "hcl": "hydrogen chloride: dense white fumes with ammonia; white precipitate with silver nitrate", "nh3": "ammonia: turns moist red litmus blue; brown precipitate with Nessler's reagent; white fumes with HCl", "h2s": "hydrogen sulphide: rotten-egg smell; turns lead acetate paper silvery black", "no2": "nitrogen dioxide: reddish-brown; turns acidified ferrous sulphate brown", "h2o": "water: turns anhydrous copper sulphate from white to blue",
         "fe2+": "NaOH: dirty green, insoluble in excess", "fe3+": "NaOH: reddish brown, insoluble in excess", "cu2+": "NaOH: pale blue, insoluble; NH4OH: pale blue, dissolving in excess to deep blue; blue-green flame", "zn2+": "NaOH and NH4OH: gelatinous white, both dissolve in excess", "pb2+": "NaOH: chalky white, dissolves in excess; NH4OH: white, insoluble", "ca2+": "NaOH: milky white, insoluble; NH4OH: no precipitate; brick-red flame", "mg2+": "NaOH: white, insoluble; NH4OH: white, insoluble", "na+": "golden-yellow flame", "k+": "lilac flame", "nh4+": "warming with NaOH gives ammonia"}
    k = substance.lower().replace(" ", "").replace("(ii)", "2+").replace("(iii)", "3+")
    if k in t:
        return t[k]
    raise Bad("I know tests for: " + ", ".join(t))


@cap("Combine resistors. Series 'a + b', parallel 'a | b', and brackets.", 5.4, circuit="3 + (4 | 6)")
def resistor_network(circuit: str):
    import ast
    t = ast.parse(circuit.replace("||", "|").replace("ohm", ""), mode="eval").body

    # In Python + binds tighter than |, and here series must not beat parallel by surprise.
    def ev(n):
        if isinstance(n, ast.Constant):
            return float(n.value)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            return ev(n.left) + ev(n.right)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr):
            a, b = ev(n.left), ev(n.right)
            return a * b / (a + b)
        raise Bad("write it like 3 + (4 | 6), with brackets around each parallel group")
    return round(ev(t), 6)


@cap("Total capacitance, in series or parallel.", 2.0, values="3 6", arrangement="series")
def capacitor_network(values: str, arrangement: str = "parallel"):
    v = nums(values)
    return round(1 / sum(1 / x for x in v), 9) if arrangement.lower().startswith("s") else sum(v)


@cap("Resistor value from its colour bands, or the bands for a value.", "4,700", bands="yellow violet red gold")
def resistor_colours(bands: str = "", ohms: float = 0):
    c = "black brown red orange yellow green blue violet grey white".split()
    if ohms:
        e = max(0, math.floor(math.log10(ohms)) - 1)
        s = round(ohms / 10**e)
        return f"{c[s // 10]} {c[s % 10]} {c[e]}"
    b = bands.lower().replace("purple", "violet").replace("gray", "grey").split()
    if len(b) < 3:
        raise Bad("give at least three colours")
    tol = {"gold": 5, "silver": 10, "brown": 1, "red": 2, "green": .5, "blue": .25, "violet": .1}
    d = 3 if len(b) >= 5 else 2
    m = {"gold": .1, "silver": .01}.get(b[d]) or 10**c.index(b[d])
    return f"{num(int(''.join(str(c.index(x)) for x in b[:d])) * m)} ohm" + (f" +/- {tol.get(b[d + 1], 20)}%" if len(b) > d + 1 else " +/- 20%")


@cap("Monthly electricity bill from a list of appliances: 'name watts hours a day', one per line or ';'.", "total 144 units", appliances="fan 75 8; fridge 175 24", rate=8, days=30)
def electricity_bill(appliances: str, rate: float = 8, days: int = 30):
    o, tot = [], 0
    for l in re.split(r"[;\n]", appliances):
        m = re.match(r"\s*(.+?)\s+([\d.]+)\s*w?\s+([\d.]+)", l, re.I)
        if m:
            u = float(m[2]) * float(m[3]) * days / 1000
            tot += u
            o.append((u, m[1]))
    if not o:
        raise Bad("write lines like: fan 75 8")
    return "\n".join(f"{n}: {num(round(u, 1))} units, {num(round(u * rate))}" for u, n in sorted(o, reverse=True)) + f"\ntotal {num(round(tot, 1))} units, {num(round(tot * rate))}"


@cap("Cross two genotypes and give the ratios, for one or two genes.", "9 : 3 : 3 : 1", parent1="AaBb", parent2="AaBb")
def punnett_square(parent1: str, parent2: str):
    def gam(p):
        pr = [p[i:i + 2] for i in range(0, len(p), 2)]
        g = [""]
        for a in pr:
            g = [x + y for x in g for y in a]
        return g
    if len(parent1) != len(parent2) or len(parent1) % 2 or not 2 <= len(parent1) <= 6 or parent1.lower() != parent2.lower():
        raise Bad("give matching genotypes such as Aa and Aa, or AaBb and AaBb")
    g, ph = Counter(), Counter()
    for a in gam(parent1):
        for b in gam(parent2):
            z = ["".join(sorted(x + y)) for x, y in zip(a, b)]
            g["".join(z)] += 1
            ph["".join(x[0].upper() + "_" if any(c.isupper() for c in x) else x for x in z)] += 1
    k = math.gcd(*g.values())
    q = math.gcd(*ph.values())
    return "genotypes: " + ", ".join(f"{v // k} {x}" for x, v in sorted(g.items())) + "\nappearance: " + " : ".join(str(v // q) for _, v in ph.most_common()) + "  (" + ", ".join(x for x, _ in ph.most_common()) + ")"


@cap("Transcribe and translate DNA to mRNA and amino acids.", "Met-Ala-Stop", dna="ATGGCCTAA")
def dna_translate(dna: str):
    s = re.sub(r"\s", "", dna.upper())
    if set(s) - set("ACGT"):
        raise Bad("DNA has only A, C, G and T")
    aa = "Phe Phe Leu Leu Ser Ser Ser Ser Tyr Tyr Stop Stop Cys Cys Stop Trp Leu Leu Leu Leu Pro Pro Pro Pro His His Gln Gln Arg Arg Arg Arg Ile Ile Ile Met Thr Thr Thr Thr Asn Asn Lys Lys Ser Ser Arg Arg Val Val Val Val Ala Ala Ala Ala Asp Asp Glu Glu Gly Gly Gly Gly".split()
    b = "TCAG"
    r = [aa[b.index(s[i]) * 16 + b.index(s[i + 1]) * 4 + b.index(s[i + 2])] for i in range(0, len(s) - 2, 3)]
    return f"mRNA {s.replace('T', 'U')}\nother strand {s.translate(str.maketrans('ACGT', 'TGCA'))}\nprotein {'-'.join(r)}\nGC content {(s.count('G') + s.count('C')) / len(s):.0%}"


@cap("Which blood groups a child can have.", "A, B, AB, O", parent1="A", parent2="B")
def blood_group_inheritance(parent1: str, parent2: str):
    g = {"A": ["AA", "AO"], "B": ["BB", "BO"], "AB": ["AB"], "O": ["OO"]}
    n = lambda a, b: "AB" if {a, b} == {"A", "B"} else "O" if a == b == "O" else (a if a != "O" else b)
    r = {n(x, y) for p in g[parent1.upper().strip("+-")] for q in g[parent2.upper().strip("+-")] for x in p for y in q}
    return ", ".join(x for x in ("A", "B", "AB", "O") if x in r)


@cap("Who can give blood to whom.", "O-, O+, A-, A+", group_name="A+")
def blood_donors(group_name: str):
    g = group_name.upper().replace(" ", "")
    if not re.fullmatch(r"(A|B|AB|O)[+-]", g):
        raise Bad("give a group such as A+ or O-")
    a, r = set(g[:-1]) - {"O"}, g[-1]
    al = [x + y for x in ("O", "A", "B", "AB") for y in "-+"]
    ok = lambda d, t: (set(d[:-1]) - {"O"}) <= (set(t[:-1]) - {"O"}) and (d[-1] == "-" or t[-1] == "+")
    return f"can receive from {', '.join(d for d in al if ok(d, g))}\ncan give to {', '.join(t for t in al if ok(g, t))}"


@cap("Image from a lens or mirror: where it is, how big, and what kind. Real distances, no signs needed.", "real, inverted, magnified", device="convex lens", focal_length=20, object_distance=30)
def ray_optics(device: str, focal_length: float, object_distance: float, object_height: float = 1):
    d = device.lower()
    lens = "lens" in d
    conv = ("convex" in d) == lens
    f, u = abs(focal_length) * (1 if conv else -1), abs(object_distance)
    if f == u:
        return "the rays leave parallel: the image is at infinity"
    v = f * u / (u - f)
    m = abs(v / u)
    k = "real, inverted" if v > 0 else "virtual, upright"
    s = "magnified" if m > 1.0001 else "diminished" if m < .9999 else "same size"
    where = ("other side" if v > 0 else "same side as the object") if lens else ("in front" if v > 0 else "behind the mirror")
    return f"image {num(round(abs(v), 3))} from the {'lens' if lens else 'mirror'}, {where}\n{k}, {s} (x{num(round(m, 3))}), height {num(round(m * object_height, 3))}"


@cap("Which band of the electromagnetic spectrum a wavelength or frequency is in.", "visible light (green)", wavelength_m=5.3e-7)
def em_spectrum(wavelength_m: float = 0, frequency_hz: float = 0):
    w = wavelength_m or (3e8 / frequency_hz if frequency_hz else 0)
    if not w:
        raise Bad("give a wavelength in metres or a frequency in hertz")
    b = next((n for l, n in ((1e-11, "gamma rays"), (1e-8, "X-rays"), (4e-7, "ultraviolet"), (7e-7, "visible light"), (1e-3, "infrared"), (.1, "microwaves")) if w < l), "radio waves")
    c = next((n for l, n in ((450, "violet"), (495, "blue"), (570, "green"), (590, "yellow"), (620, "orange"), (701, "red")) if w * 1e9 < l), "")
    return b + (f" ({c})" if b.startswith("vis") else "") + f"\nwavelength {num(w)} m, frequency {num(3e8 / w)} Hz"


@cap("Follow a radioactive decay: give alpha and beta emissions and get the daughter nucleus.", "Lead", symbol="U", mass_number=238, alphas=8, betas=6)
def nuclear_decay(symbol: str, mass_number: int, alphas: int = 0, betas: int = 0):
    z = EL[symbol][0] - 2 * alphas + betas
    a = mass_number - 4 * alphas
    s = next((k for k, v in EL.items() if v[0] == z), None)
    if not s or a < z:
        raise Bad("that would leave an impossible nucleus")
    return f"{EL[s][1]} ({s}-{a}): atomic number {z}, {a - z} neutrons"


@cap("Physical constants, with units.", "299792458", name="speed of light")
def physical_constant(name: str):
    c = {"speed of light": "299792458 m/s", "gravitational constant": "6.674e-11 N m^2/kg^2", "planck constant": "6.626e-34 J s", "electron charge": "1.602e-19 C", "electron mass": "9.109e-31 kg", "proton mass": "1.6726e-27 kg", "neutron mass": "1.6749e-27 kg", "avogadro number": "6.022e23 per mol", "gas constant": "8.314 J/mol K", "boltzmann constant": "1.381e-23 J/K", "gravity": "9.80665 m/s^2", "earth mass": "5.972e24 kg", "earth radius": "6.371e6 m", "sun mass": "1.989e30 kg", "moon distance": "3.844e8 m", "sun distance": "1.496e11 m", "atmospheric pressure": "101325 Pa", "specific heat of water": "4186 J/kg K (ICSE uses 4200)", "latent heat of ice": "336000 J/kg", "latent heat of steam": "2260000 J/kg", "speed of sound": "about 343 m/s at 20 C", "stefan boltzmann": "5.670e-8 W/m^2 K^4", "faraday constant": "96485 C/mol", "absolute zero": "-273.15 C"}
    from difflib import get_close_matches
    k = name.lower().strip()
    h = k if k in c else next((x for x in c if k in x or x in k), None) or next(iter(get_close_matches(k, c, 1, .5)), None)
    if not h:
        raise Bad("I have: " + ", ".join(c))
    return f"{h}: {c[h]}"


PL = {"mercury": (3.70, 57.9, 88, "0"), "venus": (8.87, 108.2, 224.7, "0"), "earth": (9.81, 149.6, 365.25, "1"), "moon": (1.62, 149.6, 27.3, "-"), "mars": (3.72, 227.9, 687, "2"), "jupiter": (24.79, 778.5, 4331, "95 or more"), "saturn": (10.44, 1434, 10747, "140 or more"), "uranus": (8.87, 2871, 30589, "27 or more"), "neptune": (11.15, 4495, 59800, "14 or more")}


@cap("Your weight and age on another planet, and the planet's facts.", "22.8 kg", planet="Mars", mass_kg=60)
def on_another_planet(planet: str, mass_kg: float = 60, age_years: float = 0):
    p = PL.get(planet.lower())
    if not p:
        raise Bad("pick one of " + ", ".join(PL))
    return f"gravity {p[0]} m/s^2: {num(mass_kg)} kg would feel like {num(round(mass_kg * p[0] / 9.81, 1))} kg\n{num(p[1])} million km from the Sun, year {num(p[2])} days, moons {p[3]}" + (f"\nyou would be {num(round(age_years * 365.25 / p[2], 1))} of its years old" if age_years else "")


@cap("Phase of the Moon on a date.", "full", when="2025-10-07")
def moon_phase(when: str = ""):
    from datetime import date
    d = date.fromisoformat(when) if when else date.today()
    a = ((d - date(2000, 1, 6)).days - .26) % 29.530588
    n = ["new", "waxing crescent", "first quarter", "waxing gibbous", "full", "waning gibbous", "last quarter", "waning crescent"][int(a / 29.530588 * 8 + .5) % 8]
    return f"{n} moon, {(1 - math.cos(2 * math.pi * a / 29.530588)) / 2:.0%} lit, {a:.1f} days old"


@cap("How strong an earthquake is compared with another.", "31.6 times the energy", first=7, second=6)
def earthquake_compare(first: float, second: float):
    d = abs(first - second)
    return f"{num(max(first, second))} against {num(min(first, second))}: {num(round(10**d, 1))} times the ground movement and {num(round(10**(1.5 * d), 1))} times the energy"


@cap("Feels-like temperature from heat and humidity, with what it means.", "danger", temperature_c=38, humidity=60)
def heat_index(temperature_c: float, humidity: float):
    t, h = temperature_c * 9 / 5 + 32, humidity
    if t < 80:
        r = t
    else:
        r = -42.379 + 2.04901523 * t + 10.14333127 * h - .22475541 * t * h - .00683783 * t * t - .05481717 * h * h + .00122874 * t * t * h + .00085282 * t * h * h - .00000199 * t * t * h * h
    c = (r - 32) * 5 / 9
    w = "comfortable" if c < 27 else "caution: tiring if active" if c < 32 else "extreme caution: heat cramps possible" if c < 41 else "danger: heat exhaustion likely" if c < 54 else "extreme danger: heat stroke likely"
    return f"feels like {num(round(c, 1))} C - {w}"


@cap("Wind speed in km/h as a Beaufort force with a description.", "force 6", kmh=45)
def beaufort_scale(kmh: float):
    b = [(2, "calm"), (6, "light air"), (12, "light breeze"), (20, "gentle breeze"), (29, "moderate breeze"), (39, "fresh breeze"), (50, "strong breeze"), (62, "near gale"), (75, "gale"), (89, "severe gale"), (103, "storm"), (118, "violent storm"), (1e9, "hurricane")]
    i = next(i for i, (l, _) in enumerate(b) if kmh < l)
    return f"force {i}, {b[i][1]}"
