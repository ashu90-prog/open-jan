"""Formulas past Class 10: senior physics and chemistry, engineering,
statistics, business and everyday life. Each solves for any of its letters."""
from .solver import table

table("senior physics formulas", r"""
relative_velocity | Relative velocity on one line | r = a - b | r:relative velocity:m/s; a:first velocity:m/s; b:second velocity:m/s | r=15,a=25,b=10
resultant_vector | Resultant of two vectors | R = sqrt(P**2 + Q**2 + 2*P*Q*cosd(t)) | R:resultant; P:first; Q:second; t:angle between:degrees | R=5,P=3,Q=4,t=90
vector_component | Component of a vector | x = V*cosd(t) | x:component; V:size; t:angle:degrees | x=5,V=10,t=60
projectile_flight_time | Time of flight | T = 2*v*sind(a)/g | T:time:s; v:launch speed:m/s; a:angle:degrees; g:gravity:m/s^2 | T=2,v=19.6,a=30,g=9.8
banking_angle | Banked road, no friction | v = sqrt(r*g*tand(t)) | v:safe speed:m/s; r:radius:m; g:gravity:m/s^2; t:bank angle:degrees | v=9.899495,r=10,g=9.8,t=45
flat_curve_speed | Fastest speed on a flat bend | v = sqrt(u*r*g) | v:speed:m/s; u:friction coefficient; r:radius:m; g:gravity:m/s^2 | v=14,u=0.5,r=40,g=9.8
incline_acceleration | Sliding down a rough slope | a = g*(sind(t) - u*cosd(t)) | a:acceleration:m/s^2; g:gravity:m/s^2; t:slope:degrees; u:friction coefficient | a=4.9,g=9.8,t=30,u=0
angle_of_repose | Angle of repose | u = tand(t) | u:friction coefficient; t:angle:degrees | u=1,t=45
atwood_acceleration | Two masses over a pulley | a = g*(M-m)/(M+m) | a:acceleration:m/s^2; g:gravity:m/s^2; M:heavier mass:kg; m:lighter mass:kg | a=2,g=10,M=6,m=4
atwood_tension | Tension over a pulley | T = 2*M*m*g/(M+m) | T:tension:N; M:one mass:kg; m:other mass:kg; g:gravity:m/s^2 | T=48,M=6,m=4,g=10
lift_apparent_weight | Weight felt in a lift | N = m*(g+a) | N:reading:N; m:mass:kg; g:gravity:m/s^2; a:upward acceleration:m/s^2 | N=600,m=50,g=10,a=2
elastic_collision_first | First body after a head-on elastic collision | v = ((a-b)*x + 2*b*y)/(a+b) | v:final speed of first:m/s; a:first mass:kg; b:second mass:kg; x:first speed:m/s; y:second speed:m/s | v=2,a=3,b=1,x=4,y=0
restitution | Coefficient of restitution | k = s/a | k:coefficient; s:speed of separation:m/s; a:speed of approach:m/s | k=0.8,s=4,a=5
bounce_height | Height after a bounce | H = k**2*h | H:bounce height:m; k:coefficient of restitution; h:drop height:m | H=0.64,k=0.8,h=1
moment_of_inertia_disc | Moment of inertia, disc or cylinder | I = m*r**2/2 | I:moment of inertia:kg m^2; m:mass:kg; r:radius:m | I=4,m=2,r=2
moment_of_inertia_sphere | Moment of inertia, solid sphere | I = 2*m*r**2/5 | I:moment of inertia:kg m^2; m:mass:kg; r:radius:m | I=4,m=10,r=1
moment_of_inertia_rod | Moment of inertia, rod about its centre | I = m*L**2/12 | I:moment of inertia:kg m^2; m:mass:kg; L:length:m | I=1,m=3,L=2
parallel_axis | Parallel axis theorem | I = C + m*d**2 | I:about the new axis:kg m^2; C:about the centre:kg m^2; m:mass:kg; d:distance:m | I=22,C=4,m=2,d=3
torque_angular | Torque and spin-up | T = I*a | T:torque:N m; I:moment of inertia:kg m^2; a:angular acceleration:rad/s^2 | T=10,I=2,a=5
angular_momentum | Angular momentum | L = I*w | L:angular momentum:kg m^2/s; I:moment of inertia:kg m^2; w:angular velocity:rad/s | L=20,I=4,w=5
rotational_energy | Energy of rotation | K = I*w**2/2 | K:energy:J; I:moment of inertia:kg m^2; w:angular velocity:rad/s | K=50,I=4,w=5
rolling_speed | Speed after rolling down a slope | v = sqrt(2*g*h/(1+k)) | v:speed:m/s; g:gravity:m/s^2; h:height:m; k:shape (disc 0.5, sphere 0.4, ring 1) | v=10,g=10,h=7.5,k=0.5
rpm_to_radians | Turns a minute to radians a second | w = 2*pi*n/60 | w:angular velocity:rad/s; n:turns a minute:rpm | w=6.283185,n=60
rim_speed | Speed at the rim | v = w*r | v:speed:m/s; w:angular velocity:rad/s; r:radius:m | v=6,w=3,r=2
gravity_at_height | Gravity above the surface | G = g*(R/(R+h))**2 | G:gravity there:m/s^2; g:surface gravity:m/s^2; R:planet radius:km; h:height:km | G=2.45,g=9.8,R=6400,h=6400
gravity_at_depth | Gravity below the surface | G = g*(1-d/R) | G:gravity there:m/s^2; g:surface gravity:m/s^2; d:depth:km; R:planet radius:km | G=4.9,g=9.8,d=3200,R=6400
kepler_third_law | Kepler's third law | T = sqrt(a**3) | T:orbit time:years; a:orbit size:AU | T=8,a=4
orbit_period | Period of a satellite | T = 2*pi*sqrt(r**3/(6.674e-11*M)) | T:period:s; r:orbit radius:m; M:central mass:kg | T=86165,r=4.2164e7,M=5.972e24
gravitational_potential | Gravitational potential energy in space | U = -6.674e-11*M*m/r | U:energy:J; M:large mass:kg; m:small mass:kg; r:distance:m | U=-6.674e-11,M=1,m=1,r=1
stress | Stress | S = F/A | S:stress:Pa; F:force:N; A:area:m^2 | S=2000,F=100,A=0.05
strain | Strain | x = d/L | x:strain; d:change in length:m; L:length:m | x=0.01,d=0.02,L=2
youngs_modulus | Young's modulus | Y = F*L/(A*d) | Y:Young's modulus:Pa; F:force:N; L:length:m; A:area:m^2; d:extension:m | Y=2e11,F=2000,L=2,A=1e-5,d=0.002
bulk_modulus | Bulk modulus | B = -P*V/d | B:bulk modulus:Pa; P:pressure change:Pa; V:volume:m^3; d:change in volume:m^3 | B=1e9,P=1e6,V=1,d=-0.001
bernoulli_speed | Water leaving a tank (Torricelli) | v = sqrt(2*g*h) | v:speed:m/s; g:gravity:m/s^2; h:depth of the hole:m | v=10,g=10,h=5
bernoulli_pressure | Pressure in level flow | p = P + D*(u**2 - v**2)/2 | p:second pressure:Pa; P:first pressure:Pa; D:density:kg/m^3; u:first speed:m/s; v:second speed:m/s | p=98500,P=100000,D=1000,u=1,v=2
reynolds_number | Reynolds number | R = D*v*d/n | R:Reynolds number (over 4000 is turbulent); D:density:kg/m^3; v:speed:m/s; d:pipe width:m; n:viscosity:Pa s | R=2000,D=1000,v=0.1,d=0.02,n=0.001
stokes_drag | Drag on a small ball | F = 6*pi*n*r*v | F:force:N; n:viscosity:Pa s; r:radius:m; v:speed:m/s | F=18.849556,n=1,r=1,v=1
terminal_velocity | Falling at a steady speed in a liquid | v = 2*r**2*(D-d)*g/(9*n) | v:speed:m/s; r:radius:m; D:ball density:kg/m^3; d:liquid density:kg/m^3; g:gravity:m/s^2; n:viscosity:Pa s | v=0.02,r=0.001,D=10000,d=1000,g=10,n=1
drag_force | Air resistance | F = D*v**2*C*A/2 | F:drag:N; D:air density:kg/m^3; v:speed:m/s; C:drag coefficient; A:frontal area:m^2 | F=120,D=1.2,v=20,C=0.5,A=1
capillary_rise | Liquid climbing a thin tube | h = 2*T*cosd(a)/(r*D*g) | h:rise:m; T:surface tension:N/m; a:contact angle:degrees; r:tube radius:m; D:density:kg/m^3; g:gravity:m/s^2 | h=0.014,T=0.07,a=0,r=0.001,D=1000,g=10
bubble_pressure | Extra pressure in a soap bubble | P = 4*T/r | P:pressure:Pa; T:surface tension:N/m; r:radius:m | P=10,T=0.025,r=0.01
rms_speed | Speed of gas molecules | v = sqrt(3*8.314*T/M) | v:speed:m/s; T:temperature:K; M:molar mass:kg/mol | v=483.6,T=300,M=0.032
molecule_energy | Average energy of a gas molecule | E = 1.5*1.380649e-23*T | E:energy:J; T:temperature:K | E=6.2129e-21,T=300
first_law_thermo | First law of thermodynamics | U = Q - W | U:rise in internal energy:J; Q:heat put in:J; W:work done by the gas:J | U=60,Q=100,W=40
isothermal_work | Work in a slow isothermal expansion | W = n*8.314*T*log(b/a) | W:work:J; n:amount:mol; T:temperature:K; b:final volume; a:first volume | W=1728.85,n=1,T=300,b=2,a=1
carnot_efficiency | Best possible heat engine | f = (1-c/h)*100 | f:efficiency:%; c:cold temperature:K; h:hot temperature:K | f=50,c=300,h=600
fridge_performance | Best possible fridge | k = c/(h-c) | k:coefficient of performance; c:cold temperature:K; h:hot temperature:K | k=9,c=270,h=300
heat_conduction | Heat through a wall | Q = k*A*d/L | Q:heat flow:W; k:conductivity:W/(m K); A:area:m^2; d:temperature difference:K; L:thickness:m | Q=100,k=0.5,A=10,d=4,L=0.2
newton_cooling | Newton's law of cooling | T = s + (a-s)*exp(-k*t) | T:temperature after:C; s:surroundings:C; a:starting temperature:C; k:cooling constant:per min; t:time:min | T=49.4304,s=20,a=100,k=0.1,t=10
entropy_change | Entropy change | S = Q/T | S:entropy change:J/K; Q:heat:J; T:temperature:K | S=2,Q=600,T=300
volume_expansion | Volume expansion | d = V*g*t | d:change in volume:m^3; V:volume:m^3; g:volume coefficient:per K; t:temperature rise:K | d=0.006,V=1,g=0.0002,t=30
shm_velocity | Speed in simple harmonic motion | v = w*sqrt(A**2 - x**2) | v:speed:m/s; w:angular frequency:rad/s; A:amplitude:m; x:displacement:m | v=8,w=2,A=5,x=3
shm_acceleration | Acceleration in simple harmonic motion | a = -w**2*x | a:acceleration:m/s^2; w:angular frequency:rad/s; x:displacement:m | a=-12,w=2,x=3
beat_frequency | Beats between two notes | b = p - q | b:beats a second:Hz; p:higher frequency:Hz; q:lower frequency:Hz | b=4,p=260,q=256
open_pipe_note | Note of an open pipe | f = n*v/(2*L) | f:frequency:Hz; n:harmonic; v:speed of sound:m/s; L:length:m | f=170,n=1,v=340,L=1
closed_pipe_note | Note of a pipe closed at one end | f = n*v/(4*L) | f:frequency:Hz; n:odd harmonic; v:speed of sound:m/s; L:length:m | f=85,n=1,v=340,L=1
electric_field_point | Field of a point charge | E = 8.988e9*q/r**2 | E:field:N/C; q:charge:C; r:distance:m | E=8988,q=1e-6,r=1
electric_potential_point | Potential of a point charge | V = 8.988e9*q/r | V:potential:V; q:charge:C; r:distance:m | V=8988,q=1e-6,r=1
field_between_plates | Field between plates | E = V/d | E:field:V/m; V:voltage:V; d:gap:m | E=5000,V=50,d=0.01
parallel_plate_capacitor | Parallel plate capacitor | C = k*8.854e-12*A/d | C:capacitance:F; k:dielectric constant; A:plate area:m^2; d:gap:m | C=8.854e-11,k=1,A=0.01,d=0.001
drift_velocity | Drift speed of electrons | I = n*1.602e-19*A*v | I:current:A; n:electrons per m^3; A:wire area:m^2; v:drift speed:m/s | I=1.3617,n=8.5e28,A=1e-6,v=1e-4
resistance_temperature | Resistance when hot | R = r*(1 + a*t) | R:hot resistance:ohm; r:cold resistance:ohm; a:temperature coefficient:per C; t:temperature rise:C | R=140,r=100,a=0.004,t=100
wheatstone_bridge | Balanced Wheatstone bridge | P/Q = R/S | P:first arm:ohm; Q:second arm:ohm; R:third arm:ohm; S:unknown arm:ohm | P=10,Q=20,R=15,S=30
potentiometer_emf | Comparing cells on a potentiometer | E/F = a/b | E:first emf:V; F:second emf:V; a:first length:cm; b:second length:cm | E=1.5,F=1.2,a=75,b=60
shunt_resistor | Making an ammeter | S = i*G/(I-i) | S:shunt:ohm; i:full-scale current:A; G:coil resistance:ohm; I:range wanted:A | S=0.1,i=0.001,G=99.9,I=1
multiplier_resistor | Making a voltmeter | R = V/i - G | R:series resistor:ohm; V:range wanted:V; i:full-scale current:A; G:coil resistance:ohm | R=9900,V=10,i=0.001,G=100
field_of_wire | Field round a straight wire | B = 2e-7*I/r | B:field:T; I:current:A; r:distance:m | B=2e-5,I=10,r=0.1
field_of_solenoid | Field in a solenoid | B = 4e-7*pi*n*I | B:field:T; n:turns per metre; I:current:A | B=0.00125664,n=1000,I=1
field_of_loop | Field at the centre of a coil | B = 2e-7*pi*N*I/r | B:field:T; N:turns; I:current:A; r:radius:m | B=6.283185e-5,N=10,I=1,r=0.1
charge_in_field | Force on a moving charge | F = q*v*B*sind(t) | F:force:N; q:charge:C; v:speed:m/s; B:field:T; t:angle:degrees | F=6,q=2,v=3,B=1,t=90
circular_path_radius | Radius of a charge in a field | r = m*v/(q*B) | r:radius:m; m:mass:kg; v:speed:m/s; q:charge:C; B:field:T | r=2,m=4,v=3,q=2,B=3
magnetic_flux | Magnetic flux | f = B*A*cosd(t) | f:flux:Wb; B:field:T; A:area:m^2; t:angle to the normal:degrees | f=1,B=2,A=1,t=60
faraday_law | Induced voltage | V = N*f/t | V:voltage:V; N:turns; f:change of flux:Wb; t:time:s | V=50,N=100,f=0.5,t=1
motional_emf | Voltage across a moving rod | V = B*L*v | V:voltage:V; B:field:T; L:length:m; v:speed:m/s | V=6,B=1,L=2,v=3
inductor_energy | Energy in an inductor | U = L*I**2/2 | U:energy:J; L:inductance:H; I:current:A | U=9,L=2,I=3
inductive_reactance | Reactance of an inductor | X = 2*pi*f*L | X:reactance:ohm; f:frequency:Hz; L:inductance:H | X=31.41593,f=50,L=0.1
capacitive_reactance | Reactance of a capacitor | X = 1/(2*pi*f*C) | X:reactance:ohm; f:frequency:Hz; C:capacitance:F | X=31.83099,f=50,C=1e-4
impedance_series | Impedance of a series circuit | Z = sqrt(R**2 + (L-C)**2) | Z:impedance:ohm; R:resistance:ohm; L:inductive reactance:ohm; C:capacitive reactance:ohm | Z=5,R=3,L=6,C=2
power_factor | Real power in an AC circuit | P = V*I*cosd(t) | P:power:W; V:rms voltage:V; I:rms current:A; t:phase angle:degrees | P=1000,V=200,I=10,t=60
rms_from_peak | Peak and rms voltage | V = P/sqrt(2) | V:rms voltage:V; P:peak voltage:V | V=230,P=325.2691
fringe_width | Young's double slit | w = l*D/d | w:fringe width:m; l:wavelength:m; D:distance to the screen:m; d:slit gap:m | w=0.0006,l=6e-7,D=1,d=0.001
diffraction_grating | Diffraction grating | d*sind(t) = n*l | d:line spacing:m; t:angle:degrees; n:order; l:wavelength:m | d=1.2e-6,t=30,n=1,l=6e-7
brewster_angle | Polarising angle | n = tand(t) | n:refractive index; t:Brewster angle:degrees | n=1.732051,t=60
malus_law | Light through a second polariser | I = P*cosd(t)**2 | I:light through; P:light arriving; t:angle:degrees | I=25,P=100,t=60
telescope_power | Telescope magnification | M = F/f | M:magnification; F:objective focal length:cm; f:eyepiece focal length:cm | M=20,F=100,f=5
microscope_power | Microscope magnification | M = L*D/(F*f) | M:magnification; L:tube length:cm; D:near point:cm; F:objective focal length:cm; f:eyepiece focal length:cm | M=100,L=16,D=25,F=1,f=4
photoelectric_energy | Photoelectric effect | K = h - w | K:fastest electron energy:eV; h:photon energy:eV; w:work function:eV | K=1.5,h=4,w=2.5
stopping_potential | Stopping potential | V = 1240/l - w | V:stopping voltage:V; l:wavelength:nm; w:work function:eV | V=1.1,l=400,w=2
bohr_energy | Energy level of hydrogen | E = -13.6*Z**2/n**2 | E:energy:eV; Z:atomic number; n:level | E=-3.4,Z=1,n=2
bohr_radius_level | Orbit size in hydrogen | r = 0.0529*n**2/Z | r:radius:nm; n:level; Z:atomic number | r=0.2116,n=2,Z=1
electron_wavelength | Wavelength of an electron | l = 1.2264/sqrt(V) | l:wavelength:nm; V:accelerating voltage:V | l=0.12264,V=100
activity_decay | Activity left | A = B*exp(-0.693147*t/h) | A:activity now:Bq; B:activity at first:Bq; t:time; h:half-life, same unit | A=25,B=100,t=10,h=5
decay_constant | Decay constant from half-life | k = 0.693147/h | k:decay constant; h:half-life | k=0.0693147,h=10
nuclear_radius | Size of a nucleus | r = 1.2*A**(1/3) | r:radius:fm; A:mass number | r=3.6,A=27
time_dilation | Time dilation | T = t/sqrt(1 - b**2) | T:time seen from outside; t:time on board; b:speed as a fraction of light | T=5,t=3,b=0.8
length_contraction | Length contraction | L = l*sqrt(1 - b**2) | L:length seen; l:length at rest; b:speed as a fraction of light | L=6,l=10,b=0.8
hubble_distance | Distance of a galaxy | v = 70*d | v:recession speed:km/s; d:distance:Mpc | v=7000,d=100
schwarzschild_radius | Size of a black hole | r = 2*6.674e-11*M/299792458**2 | r:radius:m; M:mass:kg | r=2953.7,M=1.989e30
star_brightness | Star magnitudes compared | R = 10**(0.4*(b-a)) | R:how many times brighter; b:fainter magnitude; a:brighter magnitude | R=100,b=6,a=1
parallax_distance | Distance from parallax | d = 1/p | d:distance:parsecs; p:parallax:arcseconds | d=4,p=0.25
""")

table("senior chemistry formulas", r"""
moles_from_gas | Moles of a gas at STP | n = V/22.4 | n:amount:mol; V:volume at STP:L | n=2,V=44.8
particles_from_moles | Number of particles | N = n*6.022e23 | N:particles; n:amount:mol | N=1.2044e24,n=2
mole_fraction | Mole fraction | x = a/(a+b) | x:mole fraction; a:this substance:mol; b:everything else:mol | x=0.2,a=1,b=4
atom_economy | Atom economy | x = 100*w/t | x:atom economy:%; w:mass of wanted product; t:mass of all products | x=50,w=40,t=80
poh_from_ph | pH and pOH | p + q = 14 | p:pH; q:pOH | p=3,q=11
ka_from_pka | Acid strength | K = 10**(-p) | K:Ka; p:pKa | K=1e-5,p=5
weak_acid_ph | pH of a weak acid | p = (k - log10(C))/2 | p:pH; k:pKa; C:concentration:mol/L | p=3,k=5,C=0.1
nernst_equation | Nernst equation at 25 C | E = s - 0.0592/n*log10(Q) | E:cell voltage:V; s:standard voltage:V; n:electrons; Q:reaction quotient | E=1.0408,s=1.1,n=2,Q=100
electrolysis_mass | Mass deposited in electrolysis | m = I*t*M/(n*96485) | m:mass:g; I:current:A; t:time:s; M:molar mass:g/mol; n:electrons per ion | m=0.6586,I=2,t=1000,M=63.546,n=2
gibbs_equilibrium | Free energy and equilibrium | G = -0.008314*T*log(K) | G:standard free energy:kJ/mol; T:temperature:K; K:equilibrium constant | G=-5.7432,T=300,K=10
gibbs_cell | Free energy of a cell | G = -n*96.485*E | G:free energy:kJ/mol; n:electrons; E:cell voltage:V | G=-212.267,n=2,E=1.1
arrhenius_rate | Arrhenius equation | k = A*exp(-E/(8.314*T)) | k:rate constant; A:frequency factor; E:activation energy:J/mol; T:temperature:K | k=0.0179704,A=1e7,E=50000,T=298.65
first_order_left | First-order reaction | C = D*exp(-k*t) | C:left; D:at the start; k:rate constant; t:time | C=36.788,D=100,k=0.1,t=10
second_order_left | Second-order reaction | 1/C = 1/D + k*t | C:left:mol/L; D:at the start:mol/L; k:rate constant; t:time | C=0.5,D=1,k=0.1,t=10
boiling_point_rise | Boiling point rise | d = i*K*m | d:rise:C; i:van't Hoff factor; K:ebullioscopic constant; m:molality:mol/kg | d=1.024,i=2,K=0.512,m=1
freezing_point_drop | Freezing point drop | d = i*K*m | d:drop:C; i:van't Hoff factor; K:cryoscopic constant; m:molality:mol/kg | d=3.72,i=2,K=1.86,m=1
osmotic_pressure | Osmotic pressure | P = i*M*0.08206*T | P:pressure:atm; i:van't Hoff factor; M:molarity:mol/L; T:temperature:K | P=24.618,i=1,M=1,T=300
raoults_law | Raoult's law | P = x*V | P:vapour pressure:mmHg; x:mole fraction of solvent; V:pure vapour pressure:mmHg | P=18,x=0.9,V=20
daltons_law | Partial pressure | p = x*P | p:partial pressure; x:mole fraction; P:total pressure | p=0.21,x=0.21,P=1
gas_density | Density of a gas | D = P*M/(0.08206*T) | D:density:g/L; P:pressure:atm; M:molar mass:g/mol; T:temperature:K | D=1.2998,P=1,M=32,T=300
beer_lambert | Beer-Lambert law | A = k*c*l | A:absorbance; k:molar absorptivity; c:concentration:mol/L; l:path:cm | A=0.5,k=100,c=0.005,l=1
rydberg_line | Hydrogen spectral lines | 1/l = 0.010973732*(1/a**2 - 1/b**2) | l:wavelength:nm; a:lower level; b:upper level | l=656.112,a=2,b=3
bond_order | Bond order | b = (n-a)/2 | b:bond order; n:bonding electrons; a:antibonding electrons | b=2,n=10,a=6
formal_charge | Formal charge | f = v - l - b/2 | f:formal charge; v:valence electrons; l:lone pair electrons; b:bonding electrons | f=0,v=6,l=4,b=4
degree_of_unsaturation | Rings and double bonds in a molecule | d = (2*c + 2 + n - h - x)/2 | d:degree of unsaturation; c:carbons; n:nitrogens; h:hydrogens; x:halogens | d=4,c=6,n=0,h=6,x=0
reaction_enthalpy | Heat of reaction from bonds | H = b - f | H:enthalpy change:kJ; b:energy to break bonds:kJ; f:energy from new bonds:kJ | H=-184,b=678,f=862
calorimetry_enthalpy | Molar enthalpy from an experiment | H = -m*4.18*t/(1000*n) | H:enthalpy:kJ/mol; m:water:g; t:temperature rise:C; n:reacted:mol | H=-41.8,m=100,t=10,n=0.1
""")

table("engineering formulas", r"""
beam_reaction | Support force under a point load | R = W*b/L | R:reaction at the far support:N; W:load:N; b:load's distance from the other support:m; L:span:m | R=40,W=100,b=2,L=5
beam_moment_centre | Bending moment, load at the centre | M = W*L/4 | M:moment:N m; W:load:N; L:span:m | M=100,W=100,L=4
beam_moment_spread | Bending moment, spread load | M = w*L**2/8 | M:moment:N m; w:load per metre:N/m; L:span:m | M=200,w=100,L=4
beam_deflection | Sag of a beam loaded at the centre | d = W*L**3/(48*E*I) | d:sag:m; W:load:N; L:span:m; E:Young's modulus:Pa; I:second moment of area:m^4 | d=0.001,W=1000,L=2,E=2e11,I=8.33333e-7
beam_section_inertia | Second moment of a rectangle | I = b*h**3/12 | I:second moment:m^4; b:width:m; h:height:m | I=0.0008333333,b=0.01,h=1
bending_stress | Bending stress | s = M*y/I | s:stress:Pa; M:moment:N m; y:distance from the middle:m; I:second moment:m^4 | s=1e6,M=100,y=0.01,I=1e-6
factor_of_safety | Factor of safety | f = b/w | f:factor of safety; b:breaking load; w:working load | f=4,b=4000,w=1000
gear_ratio | Gear speeds | n*T = m*t | n:driver speed:rpm; T:driver teeth; m:driven speed:rpm; t:driven teeth | n=100,T=20,m=50,t=40
pulley_belt | Belt drive speeds | n*D = m*d | n:first speed:rpm; D:first diameter:mm; m:second speed:rpm; d:second diameter:mm | n=1000,D=50,m=500,d=100
shaft_power | Power in a turning shaft | P = 2*pi*n*T/60 | P:power:W; n:speed:rpm; T:torque:N m | P=1047.1976,n=1000,T=10
bolt_torque | Torque for a bolt | T = k*F*d | T:torque:N m; k:nut factor (0.2 dry); F:clamping force:N; d:bolt diameter:m | T=20,k=0.2,F=10000,d=0.01
hydraulic_force | Force of a hydraulic cylinder | F = P*pi*d**2/4 | F:force:N; P:pressure:Pa; d:bore:m | F=7853.98,P=1e6,d=0.1
pump_power | Power to pump water | P = D*g*Q*h/n | P:power:W; D:density:kg/m^3; g:gravity:m/s^2; Q:flow:m^3/s; h:height:m; n:efficiency (0 to 1) | P=2000,D=1000,g=10,Q=0.01,h=10,n=0.5
pipe_flow | Flow in a pipe | Q = pi*d**2/4*v | Q:flow:m^3/s; d:diameter:m; v:speed:m/s | Q=0.00785398,d=0.1,v=1
wire_voltage_drop | Voltage lost in a cable | V = 2*I*r*L | V:drop:V; I:current:A; r:resistance per metre:ohm/m; L:one-way length:m | V=2,I=10,r=0.005,L=20
three_phase_power | Three-phase power | P = sqrt(3)*V*I*f | P:power:W; V:line voltage:V; I:line current:A; f:power factor | P=5542.56,V=400,I=10,f=0.8
motor_speed | Synchronous motor speed | n = 120*f/p | n:speed:rpm; f:frequency:Hz; p:poles | n=1500,f=50,p=4
motor_torque_kv | Drone or RC motor speed | n = K*V | n:speed:rpm; K:motor rating:rpm per volt; V:battery:V | n=11100,K=1000,V=11.1
thrust_to_weight | Thrust to weight | r = T/W | r:ratio (2 or more flies well); T:total thrust:g; W:weight:g | r=2,T=2000,W=1000
lipo_max_current | Safe current of a battery | I = q/1000*C | I:current:A; q:capacity:mAh; C:discharge rating | I=33,q=2200,C=15
opamp_non_inverting | Non-inverting amplifier | G = 1 + F/R | G:gain; F:feedback resistor:ohm; R:resistor to ground:ohm | G=11,F=10000,R=1000
opamp_inverting | Inverting amplifier | G = -F/R | G:gain; F:feedback resistor:ohm; R:input resistor:ohm | G=-10,F=10000,R=1000
timer_555 | 555 timer frequency | f = 1.44/((A + 2*B)*C) | f:frequency:Hz; A:first resistor:ohm; B:second resistor:ohm; C:capacitor:F | f=48,A=1000,B=1000,C=1e-5
rc_filter_cutoff | RC filter cut-off | f = 1/(2*pi*R*C) | f:cut-off:Hz; R:resistor:ohm; C:capacitor:F | f=159.1549,R=1000,C=1e-6
adc_reading | Reading of an ADC | n = V/r*(2**b - 1) | n:reading; V:input:V; r:reference:V; b:bits | n=511.5,V=2.5,r=5,b=10
pwm_voltage | Average PWM voltage | V = s*d/100 | V:average:V; s:supply:V; d:duty cycle:% | V=3,s=12,d=25
decibel_power | Decibels from power | d = 10*log10(P/Q) | d:gain:dB; P:power out; Q:power in | d=20,P=100,Q=1
decibel_voltage | Decibels from voltage | d = 20*log10(V/W) | d:gain:dB; V:voltage out; W:voltage in | d=40,V=100,W=1
antenna_length | Quarter-wave antenna | L = 74.948/f | L:length:m; f:frequency:MHz | L=0.031228,f=2400
free_space_loss | Radio loss over distance | L = 20*log10(d) + 20*log10(f) + 32.44 | L:loss:dB; d:distance:km; f:frequency:MHz | L=100.0442,d=1,f=2400
nyquist_rate | Sampling needed | s = 2*f | s:sample rate:Hz; f:highest frequency:Hz | s=40000,f=20000
shannon_capacity | Most data a channel can carry | C = B*log2(1 + r) | C:capacity:bit/s; B:bandwidth:Hz; r:signal to noise ratio | C=3000,B=1000,r=7
cutting_speed | Drill or mill speed | n = 1000*v/(pi*d) | n:spindle speed:rpm; v:cutting speed:m/min; d:tool diameter:mm | n=954.93,v=30,d=10
print_time_3d | 3D print material | w = pi*0.875**2*L*D/1000 | w:weight:g; L:filament used:mm; D:density:g/cm^3 | w=2.98256,L=1000,D=1.24
concrete_volume | Concrete for a slab | V = l*w*t | V:volume:m^3; l:length:m; w:width:m; t:thickness:m | V=1.5,l=5,w=3,t=0.1
brick_count | Bricks for a wall | n = A*b | n:bricks; A:wall area:m^2; b:bricks per m^2 (about 55) | n=550,A=10,b=55
paint_needed | Paint for a wall | L = A*c/s | L:paint:L; A:area:m^2; c:coats; s:cover per litre:m^2 | L=4,A=20,c=2,s=10
tiles_needed | Tiles with spare | n = A/(l*w)*(1+x/100) | n:tiles; A:floor:m^2; l:tile length:m; w:tile width:m; x:spare:% | n=110,A=9,l=0.3,w=0.3,x=10
ramp_length | Length of a ramp | L = h/sind(a) | L:length:m; h:height:m; a:slope:degrees | L=2,h=1,a=30
stair_steps | Steps in a staircase | n = h/r | n:steps; h:total height:cm; r:step height:cm | n=16,h=272,r=17
""")

table("statistics formulas", r"""
margin_of_error | Margin of error for a percentage | m = 1.96*sqrt(p*(100-p)/n) | m:margin:%; p:percent found:%; n:people asked | m=3.09903,p=50,n=1000
z_test_mean | z score of a sample mean | z = (x-m)/(s/sqrt(n)) | z:z score; x:sample mean; m:expected mean; s:standard deviation; n:sample size | z=2,x=52,m=50,s=5,n=25
geometric_first_success | Chance the first success is on try k | P = p*(1-p)**(k-1) | P:probability; p:chance each time; k:try number | P=0.125,p=0.5,k=3
at_least_once | Chance of at least one success | P = 1 - (1-p)**n | P:probability; p:chance each time; n:tries | P=0.875,p=0.5,n=3
expected_tries | Tries needed on average | n = 1/p | n:tries; p:chance each time | n=6,p=0.16666667
binomial_mean | Expected successes | m = n*p | m:expected; n:tries; p:chance each time | m=30,n=100,p=0.3
binomial_spread | Spread of successes | s = sqrt(n*p*(1-p)) | s:standard deviation; n:tries; p:chance each time | s=5,n=100,p=0.5
precision_score | Precision of a classifier | P = t/(t+f) | P:precision; t:true positives; f:false positives | P=0.8,t=80,f=20
recall_score | Recall of a classifier | R = t/(t+m) | R:recall; t:true positives; m:missed | R=0.5,t=50,m=50
f1_score | F1 score | F = 2*P*R/(P+R) | F:F1; P:precision; R:recall | F=0.6,P=0.75,R=0.5
exponential_smoothing | Next smoothed value | s = a*x + (1-a)*p | s:new value; a:weight on the latest (0 to 1); x:latest reading; p:previous value | s=12,a=0.2,x=20,p=10
elo_expected | Chance of winning from ratings | E = 1/(1 + 10**((b-a)/400)) | E:chance of winning; b:their rating; a:your rating | E=0.5,b=1500,a=1500
elo_change | New rating after a game | R = r + K*(s-x) | R:new rating; r:old rating; K:K factor; s:result (1, 0.5, 0); x:expected result | R=1510,r=1500,K=20,s=1,x=0.5
min_max_scale | Scale a value to 0-1 | y = (x-a)/(b-a) | y:scaled; x:value; a:smallest; b:largest | y=0.5,x=15,a=10,b=20
effect_size | Effect size (Cohen's d) | d = (a-b)/s | d:effect size; a:first mean; b:second mean; s:standard deviation | d=0.5,a=55,b=50,s=10
relative_risk | Relative risk | r = (a/b)/(c/d) | r:relative risk; a:cases, exposed; b:people, exposed; c:cases, not exposed; d:people, not exposed | r=2,a=20,b=100,c=10,d=100
""")

table("business and money formulas", r"""
contribution_margin | Profit on each unit | c = p - v | c:contribution; p:price; v:variable cost | c=30,p=100,v=70
break_even_revenue | Sales needed to break even | R = F/(m/100) | R:sales; F:fixed costs; m:margin:% | R=100000,F=40000,m=40
target_profit_units | Units for a target profit | n = (F+T)/(p-v) | n:units; F:fixed costs; T:profit wanted; p:price; v:variable cost | n=200,F=3000,T=3000,p=100,v=70
operating_margin | Operating margin | m = 100*o/r | m:margin:%; o:operating profit; r:revenue | m=20,o=200,r=1000
rule_of_40 | Rule of 40 | s = g + m | s:score (40 or more is strong); g:growth:%; m:profit margin:% | s=45,g=60,m=-15
magic_number | Sales efficiency | m = 4*(a-b)/s | m:magic number; a:revenue this quarter; b:revenue last quarter; s:sales spend last quarter | m=1,a=125,b=100,s=100
quick_ratio_saas | Growth quality of a subscription business | q = (n+x)/(c+d) | q:quick ratio (4 or more is strong); n:new revenue; x:expansion; c:lost; d:downgrades | q=4,n=60,x=20,c=15,d=5
stickiness | How often users come back | s = 100*d/m | s:stickiness:%; d:daily users; m:monthly users | s=20,d=200,m=1000
growth_rate_needed | Monthly growth to reach a goal | g = 100*((b/a)**(1/n) - 1) | g:growth a month:%; b:goal; a:now; n:months | g=10,b=161.051,a=100,n=5
time_to_goal | Months to reach a goal | n = log(b/a)/log(1+g/100) | n:months; b:goal; a:now; g:growth a month:% | n=5,b=161.051,a=100,g=10
option_value | Value of stock options | V = n*(p-s) | V:value; n:options; p:share price; s:strike price | V=9000,n=1000,p=10,s=1
ownership_percent | Share of a company | o = 100*n/t | o:ownership:%; n:shares held; t:all shares | o=5,n=50000,t=1000000
price_per_share | Price of a share in a round | p = v/s | p:price; v:pre-money value; s:shares before | p=5,v=5000000,s=1000000
safe_conversion | Shares from a SAFE with a cap | n = i*s/c | n:new shares; i:invested; s:shares before; c:valuation cap | n=20000,i=100000,s=1000000,c=5000000
working_capital | Working capital | w = a - l | w:working capital; a:current assets; l:current liabilities | w=50,a=150,l=100
current_ratio | Current ratio | r = a/l | r:ratio (above 1 can pay its bills); a:current assets; l:current liabilities | r=1.5,a=150,l=100
debt_to_equity | Debt to equity | r = d/q | r:ratio; d:debt; q:equity | r=0.5,d=50,q=100
return_on_equity | Return on equity | r = 100*p/q | r:return:%; p:profit; q:equity | r=20,p=20,q=100
earnings_per_share | Earnings per share | s = (p-d)/n | s:earnings per share; p:profit; d:preference dividends; n:shares | s=9,p=1000,d=100,n=100
price_to_book | Price to book | r = p/b | r:ratio; p:share price; b:book value per share | r=2,p=100,b=50
bond_yield | Current yield of a bond | y = 100*c/p | y:yield:%; c:yearly interest; p:price | y=8,c=80,p=1000
capm_return | Return expected for the risk (CAPM) | r = f + b*(m-f) | r:expected return:%; f:risk-free rate:%; b:beta; m:market return:% | r=13,f=5,b=1,m=13
sharpe_ratio | Return for the risk taken | s = (r-f)/d | s:Sharpe ratio; r:return:%; f:risk-free rate:%; d:volatility:% | s=0.5,r=15,f=5,d=20
kelly_bet | Kelly fraction | f = p - (1-p)/b | f:share of money to risk; p:chance of winning; b:odds paid | f=0.2,p=0.6,b=1
ppf_maturity | PPF after some years | M = P*((1+r/100)**n - 1)/(r/100)*(1+r/100) | M:maturity; P:deposit a year; r:rate:%; n:years | M=2310,P=1000,r=10,n=2
fixed_deposit_quarterly | Fixed deposit, compounded quarterly | A = P*(1+r/400)**(4*t) | A:maturity; P:deposit; r:rate a year:%; t:years | A=1082.4322,P=1000,r=8,t=1
gratuity_india | Gratuity (15 days for each year) | G = s*15*n/26 | G:gratuity; s:last monthly basic pay; n:years worked | G=150000,s=52000,n=5
hourly_from_salary | Hourly pay from a salary | h = s/(w*d) | h:pay an hour; s:monthly salary; w:hours a day; d:days a month | h=200,s=35200,w=8,d=22
tip_amount | Bill with a tip | t = b*(1+p/100) | t:total; b:bill; p:tip:% | t=1100,b=1000,p=10
commission_earned | Commission | c = s*p/100 | c:commission; s:sales; p:rate:% | c=500,s=10000,p=5
ad_revenue | Money from adverts | r = v*c/1000 | r:revenue; v:views; c:rate per thousand | r=200,v=100000,c=2
email_open_rate | Emails opened | o = 100*n/s | o:open rate:%; n:opened; s:delivered | o=25,n=250,s=1000
stockout_days | Days of stock left | d = s/u | d:days; s:stock; u:used a day | d=20,s=100,u=5
""")

table("everyday formulas", r"""
fuel_economy | Fuel economy | k = d/f | k:economy:km/L; d:distance:km; f:fuel:L | k=20,d=100,f=5
trip_fuel_cost | Fuel cost of a trip | c = d/k*p | c:cost; d:distance:km; k:economy:km/L; p:price per litre | c=500,d=100,k=20,p=100
ev_charge_cost | Cost to charge a vehicle | c = b*(e_to-e_from)/100*p | c:cost; b:battery:kWh; e_to:charge to:%; e_from:charge from:%; p:price per unit | c=240,b=50,e_to=80,e_from=20,p=8
charge_time | Time to charge a battery | t = q/i*1.2 | t:time:h; q:capacity:mAh; i:charger current:mA | t=3,q=5000,i=2000
stopping_distance | Stopping distance of a car | d = v*r + v**2/(2*u*9.8) | d:distance:m; v:speed:m/s; r:reaction time:s; u:tyre grip | d=30,v=14,r=1.428571,u=1
cooking_scale | Scale a recipe | x = a*n/s | x:new amount; a:recipe amount; n:people now; s:recipe serves | x=300,a=200,n=6,s=4
aspect_ratio_height | Height for an aspect ratio | h = w*b/a | h:height; w:width; b:ratio height; a:ratio width | h=1080,w=1920,b=9,a=16
screen_width | Width of a screen | w = d*a/sqrt(a**2+b**2) | w:width:in; d:diagonal:in; a:ratio width; b:ratio height | w=8,d=10,a=4,b=3
viewing_distance | How far to sit from a screen | v = d*2.54*1.6 | v:distance:cm; d:diagonal:in | v=223.52,d=55
photo_depth_hyperfocal | Hyperfocal distance | H = f**2/(N*c)/1000 | H:distance:m; f:focal length:mm; N:f-number; c:circle of confusion:mm | H=10.41667,f=50,N=8,c=0.03
photo_exposure | Exposure value | E = log2(N**2/t) | E:exposure value; N:f-number; t:shutter time:s | E=6,N=8,t=1
crop_factor | Same view on another camera | f = l*c | f:full-frame focal length:mm; l:lens:mm; c:crop factor | f=75,l=50,c=1.5
timelapse_frames | Time-lapse interval | i = t*60/(s*r) | i:seconds between shots; t:event length:min; s:video length:s; r:frames a second | i=6,t=60,s=20,r=30
storage_hours | Recording time that fits | h = s*8000/(b*3600) | h:hours; s:storage:GB; b:bitrate:Mbit/s | h=2.2222222,s=10,b=10
reading_time | Reading time | t = w/s | t:minutes; w:words; s:words a minute | t=5,w=1000,s=200
speech_length | Length of a speech | t = w/130 | t:minutes; w:words | t=5,w=650
typing_speed | Typing speed | s = c/5/t | s:words a minute; c:characters; t:minutes | s=60,c=300,t=1
bmr_male | Energy at rest, male (Mifflin) | B = 10*w + 6.25*h - 5*a + 5 | B:kcal a day; w:weight:kg; h:height:cm; a:age | B=1673.75,w=70,h=175,a=25
bmr_female | Energy at rest, female (Mifflin) | B = 10*w + 6.25*h - 5*a - 161 | B:kcal a day; w:weight:kg; h:height:cm; a:age | B=1345.25,w=60,h=165,a=25
steps_distance | Distance from steps | d = n*l/100000 | d:distance:km; n:steps; l:step length:cm | d=7,n=10000,l=70
vo2_max_cooper | Fitness from a 12 minute run | v = (d-504.9)/44.73 | v:VO2 max; d:distance:m | v=42.3675,d=2400
sleep_debt | Sleep owed | d = n*(g-s) | d:hours owed; n:nights; g:hours needed; s:hours slept | d=14,n=7,g=8,s=6
wind_chill | Wind chill | T = 13.12 + 0.6215*t - 11.37*v**0.16 + 0.3965*t*v**0.16 | T:feels like:C; t:air:C; v:wind:km/h | T=-9.5557126,t=-4,v=16
dew_point | Dew point, roughly | d = t - (100-h)/5 | d:dew point:C; t:air:C; h:humidity:% | d=20,t=25,h=75
thunder_distance | How far away lightning is | d = s*0.343 | d:distance:km; s:seconds to the thunder | d=1.715,s=5
aquarium_volume | Water in a tank | V = l*w*h/1000 | V:water:L; l:length:cm; w:width:cm; h:height:cm | V=60,l=60,w=25,h=40
co2_from_car | Carbon from driving | c = f*2.31 | c:CO2:kg; f:petrol:L | c=23.1,f=10
co2_from_electricity | Carbon from electricity | c = k*g | c:CO2:kg; k:electricity:kWh; g:grid factor:kg per kWh (India about 0.7) | c=70,k=100,g=0.7
data_usage_video | Data used by video | d = h*r | d:data:GB; h:hours; r:GB an hour (HD about 3) | d=6,h=2,r=3
password_crack_time | Time to guess a password | t = 2**b/(2*g) | t:seconds on average; b:entropy:bits; g:guesses a second | t=0.5,b=10,g=1024
""")
