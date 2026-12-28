"""Chemistry, biology, geography, health and computing formulas."""
from .solver import table

table("chemistry formulas", r"""
moles_from_mass | Moles from mass | n = m/M | n:moles:mol; m:mass:g; M:molar mass:g/mol | n=2,m=36,M=18
moles_from_particles | Moles from particles | n = N/6.022e23 | n:moles:mol; N:particles | n=2,N=1.2044e24
moles_from_gas_volume | Moles of a gas at STP | n = V/22.4 | n:moles:mol; V:volume at STP:litres | n=0.5,V=11.2
vapour_density | Molecular mass from vapour density | M = 2*D | M:molecular mass; D:vapour density | M=44,D=22
percent_composition | Percentage of an element | p = n*A/M*100 | p:percentage:%; n:atoms of it; A:atomic mass; M:molecular mass | p=88.8889,n=1,A=16,M=18
molarity | Molarity | C = n/V | C:concentration:mol/L; n:moles:mol; V:volume:L | C=2,n=1,V=0.5
mass_for_solution | Mass needed for a solution | m = C*V*M | m:mass:g; C:concentration:mol/L; V:volume:L; M:molar mass:g/mol | m=20,C=1,V=0.5,M=40
dilution | Dilution | C*V = D*W | C:first concentration; V:first volume; D:final concentration; W:final volume | C=12,V=10,D=1,W=120
titration | Titration | A*V/a = B*W/b | A:acid concentration:mol/L; V:acid volume:mL; a:acid coefficient; B:base concentration:mol/L; W:base volume:mL; b:base coefficient | A=0.1,V=25,a=1,B=0.05,W=50,b=1
molality | Molality | b = n/w | b:molality:mol/kg; n:moles of solute:mol; w:solvent:kg | b=2,n=1,w=0.5
mass_percent | Mass percent | p = s/t*100 | p:percentage:%; s:solute:g; t:whole solution:g | p=10,s=10,t=100
parts_per_million | Parts per million | p = s/t*1e6 | p:ppm; s:solute:g; t:solution:g | p=5,s=0.005,t=1000
percent_yield | Percentage yield | y = a/t*100 | y:yield:%; a:actual:g; t:theoretical:g | y=80,a=40,t=50
boyles_law | Boyle's law | P*V = Q*W | P:first pressure; V:first volume; Q:second pressure; W:second volume | P=1,V=10,Q=2,W=5
charles_law | Charles' law | V/T = W/U | V:first volume; T:first temperature:K; W:second volume; U:second temperature:K | V=10,T=300,W=20,U=600
gay_lussac_law | Pressure law | P/T = Q/U | P:first pressure; T:first temperature:K; Q:second pressure; U:second temperature:K | P=1,T=300,Q=2,U=600
combined_gas_law | Combined gas law | P*V/T = Q*W/U | P:first pressure; V:first volume; T:first temperature:K; Q:second pressure; W:second volume; U:second temperature:K | P=1,V=10,T=300,Q=2,W=10,U=600
ideal_gas_law | Ideal gas law | P*V = n*8.314*T | P:pressure:Pa; V:volume:m^3; n:moles:mol; T:temperature:K | P=101325,V=0.022414,n=1,T=273.15
grahams_law | Graham's law of diffusion | r/s = sqrt(B/A) | r:rate of first; s:rate of second; B:molar mass of second; A:molar mass of first | r=4,s=1,B=32,A=2
ph_from_hydrogen | pH | p = -log10(H) | p:pH; H:hydrogen ion concentration:mol/L | p=3,H=0.001
poh_ph | pH and pOH | p + q = 14 | p:pH; q:pOH | p=3,q=11
buffer_ph | Henderson-Hasselbalch | p = k + log10(A/H) | p:pH; k:pKa; A:conjugate base:mol/L; H:acid:mol/L | p=4.76,k=4.76,A=0.1,H=0.1
faraday_electrolysis | Mass deposited in electrolysis | m = M*I*t/(z*96485) | m:mass:g; M:molar mass:g/mol; I:current:A; t:time:s; z:charge on the ion | m=1.18542,M=63.55,I=1,t=3600,z=2
reaction_heat | Heat of reaction in solution | q = m*4.18*T | q:heat:J; m:solution mass:g; T:temperature rise:K | q=2090,m=100,T=5
cell_emf | EMF of a cell | E = C - A | E:cell emf:V; C:cathode potential:V; A:anode potential:V | E=1.1,C=0.34,A=-0.76
gibbs_energy | Gibbs free energy | G = H - T*S | G:free energy:kJ; H:enthalpy:kJ; T:temperature:K; S:entropy:kJ/K | G=-130,H=-100,T=300,S=0.1
rate_of_reaction | Rate of reaction | r = c/t | r:rate; c:change in amount; t:time | r=0.5,c=10,t=20
rf_value | Rf value in chromatography | R = s/f | R:Rf; s:distance of the spot; f:distance of the solvent front | R=0.6,s=6,f=10
""")

table("body, earth and computing formulas", r"""
body_mass_index | Body mass index | B = m/h**2 | B:BMI; m:mass:kg; h:height:m | B=20.7612,m=60,h=1.7
max_heart_rate | Estimated maximum heart rate | H = 208 - 0.7*a | H:beats per minute; a:age:years | H=197.5,a=15
target_heart_rate | Training heart rate | T = r + p/100*(M-r) | T:target:bpm; r:resting:bpm; p:intensity:%; M:maximum:bpm | T=156,r=60,p=70,M=197.142857
cardiac_output | Cardiac output | Q = H*S/1000 | Q:output:L/min; H:heart rate:bpm; S:stroke volume:mL | Q=5.04,H=72,S=70
one_rep_max | One-rep max (Epley) | M = w*(1 + r/30) | M:one-rep max:kg; w:weight lifted:kg; r:reps | M=80,w=60,r=10
running_pace | Running pace | p = t/d | p:pace:min/km; t:time:min; d:distance:km | p=5.5,t=27.5,d=5
calories_met | Energy used exercising | C = E*m*t | C:energy:kcal; E:activity MET value; m:mass:kg; t:time:h | C=480,E=8,m=60,t=1
magnification_microscope | Microscope magnification | M = q*o | M:magnification; q:eyepiece; o:objective | M=400,q=10,o=40
actual_size_from_drawing | Size from a micrograph | M = i/a | M:magnification; i:image size; a:actual size | M=1000,i=50,a=0.05
population_growth_rate | Natural growth of a population | r = (b-d)/10 | r:growth:% a year; b:births per 1000; d:deaths per 1000 | r=1.2,b=20,d=8
population_projection | Population later | P = N*(1 + r/100)**t | P:later population; N:population now; r:growth:% a year; t:years | P=1218.99,N=1000,r=2,t=10
doubling_time_growth | Doubling time | t = ln(2)/ln(1 + r/100) | t:doubling time; r:growth:% per period | t=35.0028,r=2
population_density | Population density | D = P/A | D:people per sq km; P:population; A:area:sq km | D=400,P=10000,A=25
literacy_rate | Literacy rate | L = n/P*100 | L:rate:%; n:literate people; P:people aged 7 and over | L=74,n=740,P=1000
sex_ratio | Sex ratio (Indian census) | S = f/m*1000 | S:females per 1000 males; f:females; m:males | S=940,f=470,m=500
local_time_longitude | Time difference from longitude | t = (b-a)*4 | t:difference:min; b:place longitude:degrees E; a:reference longitude:degrees E | t=330,b=82.5,a=0
latitude_distance | Distance along a meridian | d = 111.2*(b-a) | d:distance:km; b:latitude:degrees; a:latitude:degrees | d=1112,b=30,a=20
relief_gradient | Gradient on a map | G = d/h | G:the N in 1 in N; d:horizontal distance:m; h:vertical interval:m | G=25,d=500,h=20
temperature_lapse | Temperature with height | T = S - 6.5*h | T:temperature:C; S:sea-level temperature:C; h:height:km | T=17,S=30,h=2
crop_yield | Crop yield | Y = P/A | Y:yield:t/ha; P:production:tonnes; A:area:ha | Y=3,P=30,A=10
rainwater_harvest | Rainwater from a roof | V = A*R*c | V:water:litres; A:roof area:sq m; R:rainfall:mm; c:runoff share (0 to 1) | V=8000,A=100,R=100,c=0.8
solar_panel_output | Daily solar output | E = P*h*n | E:energy:kWh; P:panel rating:kW; h:sun hours; n:system efficiency (0 to 1) | E=12,P=3,h=5,n=0.8
transfer_time | Time to move a file | t = S*8/R | t:time:s; S:size:MB; R:speed:Mbps | t=80,S=1000,R=100
image_file_size | Uncompressed image size | S = w*h*b/8/1048576 | S:size:MB; w:width:px; h:height:px; b:bits per pixel | S=5.93262,w=1920,h=1080,b=24
audio_file_size | Uncompressed audio size | S = r*b*c*t/8/1048576 | S:size:MB; r:sample rate:Hz; b:bit depth; c:channels; t:time:s | S=10.0937,r=44100,b=16,c=2,t=60
video_bitrate_size | Video file size | S = b*t/8 | S:size:MB; b:bitrate:Mbps; t:time:s | S=600,b=8,t=600
pixels_per_inch | Screen density | D = sqrt(w**2 + h**2)/s | D:pixels per inch; w:width:px; h:height:px; s:diagonal:inches | D=141.21,w=1920,h=1080,s=15.6
print_size | Print size from pixels | i = p/d | i:size:inches; p:pixels; d:dots per inch | i=10,p=3000,d=300
availability_downtime | Downtime allowed by an uptime promise | m = (100-u)/100*43200 | m:minutes a month; u:uptime:% | m=43.2,u=99.9
amdahl_speedup | Amdahl's law | S = 1/((1-p) + p/n) | S:speed-up; p:parallel share (0 to 1); n:processors | S=3.0769,p=0.9,n=4
password_entropy_bits | Password entropy | E = L*log2(N) | E:entropy:bits; L:length; N:alphabet size | E=78.6578,L=12,N=94
model_memory | Memory a language model needs | G = P*b/8*1.2 | G:memory:GB; P:parameters:billions; b:bits per weight | G=4.2,P=7,b=4
token_cost | Cost of model tokens | C = (i*a + o*b)/1e6 | C:cost; i:input tokens; a:input price per million; o:output tokens; b:output price per million | C=0.0105,i=1000,a=3,o=500,b=15
queue_littles_law | Little's law | L = r*W | L:items in the system; r:arrival rate; W:time each spends | L=10,r=5,W=2
""")
