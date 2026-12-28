"""Physics formulas, solvable for any variable."""
from .solver import table

table("physics formulas", r"""
newton_second_law | Newton's second law | F = m*a | F:force:N; m:mass:kg; a:acceleration:m/s^2 | F=20,m=4,a=5
weight_force | Weight | W = m*g | W:weight:N; m:mass:kg; g:gravity:m/s^2 | W=98,m=10,g=9.8
moment_of_force | Moment of a force | M = F*d | M:moment:N m; F:force:N; d:perpendicular distance:m | M=15,F=5,d=3
principle_of_moments | Balancing a lever | F*x = G*y | F:first force:N; x:its distance:m; G:second force:N; y:its distance:m | F=10,x=2,G=5,y=4
couple_moment | Moment of a couple | M = F*d | M:moment:N m; F:one force:N; d:arm of the couple:m | M=12,F=6,d=2
velocity_after_time | Speed after accelerating | v = u + a*t | v:final speed:m/s; u:starting speed:m/s; a:acceleration:m/s^2; t:time:s | v=25,u=5,a=4,t=5
distance_accelerating | Distance while accelerating | s = u*t + a*t**2/2 | s:distance:m; u:starting speed:m/s; t:time:s; a:acceleration:m/s^2 | s=75,u=5,t=5,a=4
velocity_from_distance | Speed after a distance | v = sqrt(u**2 + 2*a*s) | v:final speed:m/s; u:starting speed:m/s; a:acceleration:m/s^2; s:distance:m | v=25,u=5,a=4,s=75
average_velocity_distance | Distance from average speed | s = (u+v)/2*t | s:distance:m; u:starting speed:m/s; v:final speed:m/s; t:time:s | s=75,u=5,v=25,t=5
momentum | Momentum | p = m*v | p:momentum:kg m/s; m:mass:kg; v:velocity:m/s | p=30,m=5,v=6
impulse | Impulse | J = F*t | J:impulse:N s; F:force:N; t:time:s | J=20,F=10,t=2
force_from_momentum | Force from change of momentum | F = m*(v-u)/t | F:force:N; m:mass:kg; v:final speed:m/s; u:starting speed:m/s; t:time:s | F=10,m=2,v=15,u=5,t=2
recoil_velocity | Recoil | M*V = m*v | M:gun mass:kg; V:recoil speed:m/s; m:bullet mass:kg; v:bullet speed:m/s | M=5,V=2,m=0.05,v=200
inelastic_collision | Bodies that stick together | v = (a*x + b*y)/(a+b) | v:common speed:m/s; a:first mass:kg; x:its speed:m/s; b:second mass:kg; y:its speed:m/s | v=4,a=2,x=10,b=3,y=0
work_done | Work done | W = F*s*cosd(t) | W:work:J; F:force:N; s:distance:m; t:angle to motion:degrees | W=50,F=10,s=10,t=60
kinetic_energy | Kinetic energy | K = m*v**2/2 | K:kinetic energy:J; m:mass:kg; v:speed:m/s | K=100,m=2,v=10
potential_energy | Gravitational potential energy | U = m*g*h | U:potential energy:J; m:mass:kg; g:gravity:m/s^2; h:height:m | U=196,m=2,g=9.8,h=10
ke_from_momentum | Kinetic energy from momentum | K = p**2/(2*m) | K:kinetic energy:J; p:momentum:kg m/s; m:mass:kg | K=100,p=20,m=2
spring_energy | Energy in a spring | U = k*x**2/2 | U:energy:J; k:spring constant:N/m; x:extension:m | U=1,k=200,x=0.1
hookes_law | Hooke's law | F = k*x | F:force:N; k:spring constant:N/m; x:extension:m | F=20,k=200,x=0.1
power_work | Power | P = W/t | P:power:W; W:work:J; t:time:s | P=50,W=500,t=10
power_force_velocity | Power of a moving force | P = F*v | P:power:W; F:force:N; v:speed:m/s | P=200,F=20,v=10
fall_speed | Speed after falling | v = sqrt(2*g*h) | v:speed:m/s; g:gravity:m/s^2; h:height:m | v=14,g=9.8,h=10
fall_time | Time to fall | t = sqrt(2*h/g) | t:time:s; h:height:m; g:gravity:m/s^2 | t=2,h=19.6,g=9.8
projectile_range | Range of a projectile | R = v**2*sind(2*a)/g | R:range:m; v:launch speed:m/s; a:angle:degrees; g:gravity:m/s^2 | R=40.8163,v=20,a=45,g=9.8
projectile_height | Greatest height of a projectile | H = (v*sind(a))**2/(2*g) | H:height:m; v:launch speed:m/s; a:angle:degrees; g:gravity:m/s^2 | H=5.10204,v=20,a=30,g=9.8
centripetal_force | Centripetal force | F = m*v**2/r | F:force:N; m:mass:kg; v:speed:m/s; r:radius:m | F=40,m=2,v=10,r=5
centripetal_acceleration | Centripetal acceleration | a = v**2/r | a:acceleration:m/s^2; v:speed:m/s; r:radius:m | a=20,v=10,r=5
angular_velocity | Angular velocity | w = 2*pi/T | w:angular velocity:rad/s; T:period:s | w=3.14159,T=2
gravitation_force | Newton's gravitation | F = 6.674e-11*M*m/r**2 | F:force:N; M:first mass:kg; m:second mass:kg; r:distance:m | F=6.674e-11,M=1,m=1,r=1
orbital_speed | Orbital speed | v = sqrt(6.674e-11*M/r) | v:speed:m/s; M:central mass:kg; r:orbit radius:m | v=7671.2,M=5.972e24,r=6.773e6
escape_velocity | Escape velocity | v = sqrt(2*6.674e-11*M/r) | v:speed:m/s; M:mass:kg; r:radius:m | v=11186,M=5.972e24,r=6.371e6
friction_force | Friction | F = u*N | F:friction:N; u:coefficient; N:normal reaction:N | F=20,u=0.4,N=50
mechanical_advantage | Mechanical advantage | A = L/E | A:mechanical advantage; L:load:N; E:effort:N | A=4,L=200,E=50
velocity_ratio | Velocity ratio | R = x/y | R:velocity ratio; x:effort distance:m; y:load distance:m | R=5,x=10,y=2
machine_efficiency | Efficiency of a machine | n = A/R*100 | n:efficiency:%; A:mechanical advantage; R:velocity ratio | n=80,A=4,R=5
efficiency_energy | Efficiency from energy | n = O/I*100 | n:efficiency:%; O:useful output:J; I:input:J | n=75,O=150,I=200
inclined_plane_ma | Advantage of an inclined plane | A = 1/sind(t) | A:ideal advantage; t:slope angle:degrees | A=2,t=30
density | Density | D = m/V | D:density:kg/m^3; m:mass:kg; V:volume:m^3 | D=1000,m=5,V=0.005
relative_density | Relative density | R = a/(a-w) | R:relative density; a:weight in air:N; w:weight in water:N | R=5,a=10,w=8
pressure | Pressure | P = F/A | P:pressure:Pa; F:force:N; A:area:m^2 | P=500,F=100,A=0.2
liquid_pressure | Pressure in a liquid | P = h*D*g | P:pressure:Pa; h:depth:m; D:density:kg/m^3; g:gravity:m/s^2 | P=98000,h=10,D=1000,g=9.8
pascals_law | Hydraulic press | F/A = G/B | F:first force:N; A:first area:m^2; G:second force:N; B:second area:m^2 | F=10,A=2,G=50,B=10
upthrust | Archimedes' principle | U = V*D*g | U:upthrust:N; V:volume displaced:m^3; D:fluid density:kg/m^3; g:gravity:m/s^2 | U=19.6,V=0.002,D=1000,g=9.8
fraction_submerged | How much of a floating body is under | f = d/D | f:fraction under; d:body density:kg/m^3; D:liquid density:kg/m^3 | f=0.9,d=900,D=1000
continuity | Flow through a narrowing pipe | A*v = B*w | A:first area:m^2; v:first speed:m/s; B:second area:m^2; w:second speed:m/s | A=4,v=3,B=2,w=6
wave_speed | Wave speed | v = f*l | v:speed:m/s; f:frequency:Hz; l:wavelength:m | v=340,f=170,l=2
wave_period | Period and frequency | T = 1/f | T:period:s; f:frequency:Hz | T=0.02,f=50
echo_distance | Distance from an echo | d = v*t/2 | d:distance:m; v:speed of sound:m/s; t:time for the echo:s | d=170,v=340,t=1
sound_speed_temp | Speed of sound in air | v = 331.3 + 0.606*T | v:speed:m/s; T:temperature:C | v=343.42,T=20
string_frequency | Note of a stretched string | f = sqrt(T/m)/(2*l) | f:frequency:Hz; T:tension:N; m:mass per metre:kg/m; l:length:m | f=100,T=100,m=0.01,l=0.5
decibel_level | Loudness in decibels | L = 10*log10(I/1e-12) | L:level:dB; I:intensity:W/m^2 | L=60,I=1e-6
doppler_source | Doppler effect, source approaching | f = g*c/(c-v) | f:heard frequency:Hz; g:source frequency:Hz; c:speed of sound:m/s; v:source speed:m/s | f=453.333,g=400,c=340,v=40
pendulum_period | Simple pendulum | T = 2*pi*sqrt(l/g) | T:period:s; l:length:m; g:gravity:m/s^2 | T=2.00709,l=1,g=9.8
mass_spring_period | Mass on a spring | T = 2*pi*sqrt(m/k) | T:period:s; m:mass:kg; k:spring constant:N/m | T=0.628319,m=1,k=100
refractive_index_speed | Refractive index from speed | n = 3e8/v | n:refractive index; v:speed in the medium:m/s | n=1.5,v=2e8
snells_law | Snell's law | a*sind(i) = b*sind(r) | a:first index; i:angle of incidence:degrees; b:second index; r:angle of refraction:degrees | a=1,i=30,b=1.5,r=19.4712
critical_angle | Critical angle | n = 1/sind(C) | n:refractive index; C:critical angle:degrees | n=1.5,C=41.8103
apparent_depth | Real and apparent depth | n = R/A | n:refractive index; R:real depth; A:apparent depth | n=1.33333,R=12,A=9
glass_slab_shift | Shift seen through a slab | s = t*(1 - 1/n) | s:shift; t:thickness; n:refractive index | s=2,t=6,n=1.5
prism_deviation | Refraction through a prism | A + d = i + j | A:prism angle:degrees; d:deviation:degrees; i:incidence:degrees; j:emergence:degrees | A=60,d=40,i=50,j=50
prism_index | Prism at least deviation | n = sind((A+d)/2)/sind(A/2) | n:refractive index; A:prism angle:degrees; d:least deviation:degrees | n=1.5321,A=60,d=40
lens_formula | Lens formula (Cartesian signs) | 1/f = 1/v - 1/u | f:focal length:cm; v:image distance:cm; u:object distance (negative for a real object):cm | f=20,v=60,u=-30
mirror_formula | Mirror formula (Cartesian signs) | 1/f = 1/v + 1/u | f:focal length:cm; v:image distance:cm; u:object distance:cm | f=-20,v=-60,u=-30
lens_magnification | Magnification of a lens | m = v/u | m:magnification; v:image distance:cm; u:object distance:cm | m=-2,v=60,u=-30
mirror_magnification | Magnification of a mirror | m = -v/u | m:magnification; v:image distance:cm; u:object distance:cm | m=-2,v=-60,u=-30
image_height | Image height | m = h/o | m:magnification; h:image height:cm; o:object height:cm | m=-2,h=-6,o=3
lens_power | Power of a lens | P = 100/f | P:power:D; f:focal length:cm | P=5,f=20
lens_combination | Two thin lenses together | P = A + B | P:combined power:D; A:first power:D; B:second power:D | P=3,A=5,B=-2
lensmaker | Lens maker's formula | 1/f = (n-1)*(1/R - 1/S) | f:focal length:cm; n:refractive index; R:first radius:cm; S:second radius:cm | f=20,n=1.5,R=20,S=-20
magnifying_glass | Simple microscope | m = 1 + 25/f | m:magnifying power; f:focal length:cm | m=6,f=5
mirror_focal_length | Mirror focal length | f = R/2 | f:focal length:cm; R:radius of curvature:cm | f=10,R=20
photon_energy | Energy of a photon | E = 6.626e-34*f | E:energy:J; f:frequency:Hz | E=3.313e-19,f=5e14
photon_wavelength_ev | Photon energy in eV | E = 1239.84/l | E:energy:eV; l:wavelength:nm | E=2.47968,l=500
charge_flow | Charge and current | Q = I*t | Q:charge:C; I:current:A; t:time:s | Q=120,I=2,t=60
number_of_electrons | Electrons in a charge | n = Q/1.602e-19 | n:electrons; Q:charge:C | n=6.2422e18,Q=1
ohms_law | Ohm's law | V = I*R | V:voltage:V; I:current:A; R:resistance:ohm | V=10,I=2,R=5
resistivity | Resistance of a wire | R = p*l/A | R:resistance:ohm; p:resistivity:ohm m; l:length:m; A:area:m^2 | R=1.7,p=1.7e-8,l=100,A=1e-6
emf_internal | Cell with internal resistance | E = I*(R+r) | E:emf:V; I:current:A; R:external resistance:ohm; r:internal resistance:ohm | E=12,I=2,R=5,r=1
terminal_voltage | Terminal voltage | V = E - I*r | V:terminal voltage:V; E:emf:V; I:current:A; r:internal resistance:ohm | V=10,E=12,I=2,r=1
two_resistors_parallel | Two resistors in parallel | R = a*b/(a+b) | R:combined:ohm; a:first:ohm; b:second:ohm | R=2.4,a=4,b=6
voltage_divider | Voltage divider | V = S*b/(a+b) | V:output:V; S:supply:V; b:lower resistor:ohm; a:upper resistor:ohm | V=5,S=15,b=10,a=20
electric_power | Electrical power | P = V*I | P:power:W; V:voltage:V; I:current:A | P=100,V=20,I=5
power_from_resistance | Power in a resistor | P = I**2*R | P:power:W; I:current:A; R:resistance:ohm | P=50,I=5,R=2
power_from_voltage | Power from voltage | P = V**2/R | P:power:W; V:voltage:V; R:resistance:ohm | P=100,V=20,R=4
joule_heating | Heat from a current | H = I**2*R*t | H:heat:J; I:current:A; R:resistance:ohm; t:time:s | H=1200,I=2,R=5,t=60
appliance_units | Units an appliance uses | E = P*t/1000 | E:energy:kWh; P:power:W; t:time:h | E=5,P=1000,t=5
electricity_cost | Cost of running an appliance | C = P*t/1000*r | C:cost; P:power:W; t:hours; r:rate per unit | C=40,P=1000,t=5,r=8
led_resistor | Resistor for an LED | R = (S-V)/I | R:resistor:ohm; S:supply:V; V:LED voltage:V; I:LED current:A | R=150,S=5,V=2,I=0.02
coulomb_force | Coulomb's law | F = 8.988e9*q*Q/r**2 | F:force:N; q:first charge:C; Q:second charge:C; r:distance:m | F=89.88,q=1e-4,Q=1e-4,r=1
capacitor_charge | Charge on a capacitor | Q = C*V | Q:charge:C; C:capacitance:F; V:voltage:V | Q=0.0012,C=1e-4,V=12
capacitor_energy | Energy in a capacitor | E = C*V**2/2 | E:energy:J; C:capacitance:F; V:voltage:V | E=0.0072,C=1e-4,V=12
rc_time_constant | RC time constant | T = R*C | T:time constant:s; R:resistance:ohm; C:capacitance:F | T=1,R=10000,C=1e-4
resonant_frequency | LC resonance | f = 1/(2*pi*sqrt(L*C)) | f:frequency:Hz; L:inductance:H; C:capacitance:F | f=159.155,L=0.001,C=0.001
magnetic_force_wire | Force on a wire | F = B*I*l*sind(t) | F:force:N; B:field:T; I:current:A; l:length:m; t:angle:degrees | F=1,B=0.5,I=2,l=1,t=90
transformer_turns | Transformer | S/P = N/M | S:secondary voltage:V; P:primary voltage:V; N:secondary turns; M:primary turns | S=12,P=240,N=50,M=1000
transformer_current | Ideal transformer currents | V*I = W*J | V:primary voltage:V; I:primary current:A; W:secondary voltage:V; J:secondary current:A | V=240,I=0.5,W=12,J=10
heat_energy | Heat to warm something | Q = m*c*T | Q:heat:J; m:mass:kg; c:specific heat:J/kg K; T:temperature change:K | Q=84000,m=2,c=4200,T=10
latent_heat | Latent heat | Q = m*L | Q:heat:J; m:mass:kg; L:specific latent heat:J/kg | Q=336000,m=1,L=336000
heat_capacity | Heat capacity | C = m*c | C:heat capacity:J/K; m:mass:kg; c:specific heat:J/kg K | C=8400,m=2,c=4200
method_of_mixtures | Mixing hot and cold | a*b*(H-T) = c*d*(T-L) | a:hot mass:kg; b:hot specific heat:J/kg K; H:hot temperature:C; T:final temperature:C; c:cold mass:kg; d:cold specific heat:J/kg K; L:cold temperature:C | a=1,b=4200,H=80,T=50,c=1,d=4200,L=20
kettle_time | Time for a heater to warm water | t = m*4186*(b-a)/P | t:time:s; m:water:kg; b:final temperature:C; a:starting temperature:C; P:power:W | t=167.44,m=1,b=100,a=20,P=2000
linear_expansion | Linear expansion | x = l*a*T | x:expansion:m; l:length:m; a:coefficient:per K; T:temperature change:K | x=0.012,l=10,a=1.2e-5,T=100
celsius_fahrenheit | Celsius and Fahrenheit | F = C*9/5 + 32 | F:Fahrenheit; C:Celsius | F=212,C=100
celsius_kelvin | Celsius and kelvin | K = C + 273.15 | K:kelvin; C:Celsius | K=373.15,C=100
blackbody_peak | Wien's law | l = 2.898e-3/T | l:peak wavelength:m; T:temperature:K | l=5e-7,T=5796
radiated_power | Stefan-Boltzmann law | P = 5.67e-8*A*T**4 | P:power:W; A:area:m^2; T:temperature:K | P=459.27,A=1,T=300
half_life_remaining | Radioactive decay | N = M*0.5**(t/h) | N:amount left; M:starting amount; t:time; h:half-life | N=25,M=100,t=10,h=5
mass_energy | Mass and energy | E = m*8.98755e16 | E:energy:J; m:mass:kg | E=8.98755e16,m=1
binding_energy_mev | Energy from a mass defect | E = m*931.5 | E:energy:MeV; m:mass defect:u | E=27.945,m=0.03
de_broglie | de Broglie wavelength | l = 6.626e-34/(m*v) | l:wavelength:m; m:mass:kg; v:speed:m/s | l=7.2736e-10,m=9.1094e-31,v=1e6
inverse_square | Inverse-square law | I/J = (b/a)**2 | I:intensity at a; J:intensity at b; b:second distance; a:first distance | I=4,J=1,b=2,a=1
light_years | Distance in light years | d = y*9.4607e12 | d:distance:km; y:light years | d=9.4607e12,y=1
buoyant_payload | What a balloon can lift | m = V*(D-d) | m:lift:kg; V:volume:m^3; D:air density:kg/m^3; d:gas density:kg/m^3 | m=1.0,V=1,D=1.2,d=0.2
battery_runtime | How long a battery lasts | t = C*V*n/P | t:time:h; C:capacity:Ah; V:voltage:V; n:efficiency (0 to 1); P:load:W | t=3.6,C=20,V=12,n=0.9,P=60
""")
