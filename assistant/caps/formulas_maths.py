"""Maths formulas, solvable for any variable. ICSE Class 10 first, then beyond."""
from .solver import table

table("maths formulas", r"""
circle_area | Area of a circle | A = pi*r**2 | A:area:sq units; r:radius | A=153.938,r=7
circle_circumference | Circumference of a circle | C = 2*pi*r | C:circumference; r:radius | C=43.9823,r=7
arc_length | Length of an arc | l = t/360*2*pi*r | l:arc length; t:angle at centre:degrees; r:radius | l=7.33038,t=60,r=7
sector_area | Area of a sector | A = t/360*pi*r**2 | A:area; t:angle at centre:degrees; r:radius | A=25.6563,t=60,r=7
segment_area | Area of a minor segment | A = r**2/2*(pi*t/180 - sind(t)) | A:area; r:radius; t:angle:degrees | A=28.5398,r=10,t=90
ring_area | Area between two circles | A = pi*(R**2 - r**2) | A:area; R:outer radius; r:inner radius | A=75.3982,R=7,r=5
ellipse_area | Area of an ellipse | A = pi*a*b | A:area; a:semi-major axis; b:semi-minor axis | A=47.1239,a=5,b=3
triangle_area | Area of a triangle | A = b*h/2 | A:area; b:base; h:height | A=24,b=8,h=6
triangle_area_sas | Triangle area from two sides and the angle between | A = a*b*sind(C)/2 | A:area; a:side; b:side; C:included angle:degrees | A=10,a=5,b=8,C=30
heron_area | Heron's formula | A = sqrt((a+b+c)/2*((b+c-a)/2)*((a+c-b)/2)*((a+b-c)/2)) | A:area; a:side; b:side; c:side | A=6,a=3,b=4,c=5
equilateral_area | Area of an equilateral triangle | A = sqrt(3)/4*a**2 | A:area; a:side | A=43.3013,a=10
rectangle_area | Area of a rectangle | A = l*b | A:area; l:length; b:breadth | A=24,l=6,b=4
rectangle_perimeter | Perimeter of a rectangle | P = 2*(l+b) | P:perimeter; l:length; b:breadth | P=20,l=6,b=4
rectangle_diagonal | Diagonal of a rectangle | d = sqrt(l**2 + b**2) | d:diagonal; l:length; b:breadth | d=5,l=4,b=3
parallelogram_area | Area of a parallelogram | A = b*h | A:area; b:base; h:height | A=30,b=6,h=5
rhombus_area | Area of a rhombus | A = p*q/2 | A:area; p:diagonal; q:diagonal | A=24,p=8,q=6
trapezium_area | Area of a trapezium | A = (a+b)/2*h | A:area; a:parallel side; b:parallel side; h:height | A=28,a=6,b=8,h=4
regular_polygon_area | Area of a regular polygon | A = n*s**2/(4*tand(180/n)) | A:area; n:number of sides; s:side | A=64.9519,n=6,s=5
polygon_interior_angle | Interior angle of a regular polygon | a = (n-2)*180/n | a:interior angle:degrees; n:number of sides | a=120,n=6
polygon_exterior_angle | Exterior angle of a regular polygon | a = 360/n | a:exterior angle:degrees; n:number of sides | a=60,n=6
polygon_angle_sum | Sum of interior angles of a polygon | S = (n-2)*180 | S:angle sum:degrees; n:number of sides | S=540,n=5
polygon_diagonals | Diagonals of a polygon | D = n*(n-3)/2 | D:diagonals; n:number of sides | D=9,n=6
pythagoras | Pythagoras' theorem | c = sqrt(a**2 + b**2) | c:hypotenuse; a:side; b:side | c=13,a=5,b=12
cuboid_volume | Volume of a cuboid | V = l*b*h | V:volume; l:length; b:breadth; h:height | V=60,l=5,b=4,h=3
cuboid_surface | Total surface of a cuboid | S = 2*(l*b + b*h + h*l) | S:surface area; l:length; b:breadth; h:height | S=94,l=5,b=4,h=3
cuboid_diagonal | Diagonal of a cuboid | d = sqrt(l**2 + b**2 + h**2) | d:diagonal; l:length; b:breadth; h:height | d=7.07107,l=5,b=4,h=3
cube_volume | Volume of a cube | V = a**3 | V:volume; a:edge | V=125,a=5
cube_surface | Surface of a cube | S = 6*a**2 | S:surface area; a:edge | S=150,a=5
cylinder_volume | Volume of a cylinder | V = pi*r**2*h | V:volume; r:radius; h:height | V=1539.38,r=7,h=10
cylinder_curved_surface | Curved surface of a cylinder | S = 2*pi*r*h | S:curved surface; r:radius; h:height | S=439.823,r=7,h=10
cylinder_total_surface | Total surface of a cylinder | S = 2*pi*r*(r+h) | S:total surface; r:radius; h:height | S=747.699,r=7,h=10
hollow_cylinder_volume | Material in a hollow cylinder | V = pi*h*(R**2 - r**2) | V:volume; h:height; R:outer radius; r:inner radius | V=282.743,h=10,R=5,r=4
cone_volume | Volume of a cone | V = pi*r**2*h/3 | V:volume; r:radius; h:height | V=314.159,r=5,h=12
cone_slant_height | Slant height of a cone | l = sqrt(r**2 + h**2) | l:slant height; r:radius; h:height | l=13,r=5,h=12
cone_curved_surface | Curved surface of a cone | S = pi*r*l | S:curved surface; r:radius; l:slant height | S=204.204,r=5,l=13
cone_total_surface | Total surface of a cone | S = pi*r*(r+l) | S:total surface; r:radius; l:slant height | S=282.743,r=5,l=13
frustum_volume | Volume of a frustum | V = pi*h/3*(R**2 + r**2 + R*r) | V:volume; h:height; R:larger radius; r:smaller radius | V=733.038,h=4,R=10,r=5
sphere_volume | Volume of a sphere | V = 4/3*pi*r**3 | V:volume; r:radius | V=1436.755,r=7
sphere_surface | Surface of a sphere | S = 4*pi*r**2 | S:surface area; r:radius | S=615.752,r=7
hemisphere_volume | Volume of a hemisphere | V = 2/3*pi*r**3 | V:volume; r:radius | V=718.378,r=7
hemisphere_total_surface | Total surface of a hemisphere | S = 3*pi*r**2 | S:total surface; r:radius | S=461.814,r=7
pyramid_volume | Volume of a pyramid | V = B*h/3 | V:volume; B:base area; h:height | V=40,B=20,h=6
prism_volume | Volume of a prism | V = B*l | V:volume; B:cross-section area; l:length | V=120,B=20,l=6
torus_volume | Volume of a ring (torus) | V = 2*pi**2*R*r**2 | V:volume; R:centre radius; r:tube radius | V=394.784,R=5,r=2
recast_spheres | How many small spheres one big one makes | n = (R/r)**3 | n:number; R:big radius; r:small radius | n=27,R=6,r=2
cone_to_sphere | Sphere radius from a melted cone | s = cbrt(r**2*h/4) | s:sphere radius; r:cone radius; h:cone height | s=6,r=6,h=24
sine_rule | Sine rule | a/sind(A) = b/sind(B) | a:side opposite A; A:angle A:degrees; b:side opposite B; B:angle B:degrees | a=5,A=30,b=7.07107,B=45
cosine_rule | Cosine rule | c = sqrt(a**2 + b**2 - 2*a*b*cosd(C)) | c:side opposite C; a:side; b:side; C:angle C:degrees | c=6.2450,a=5,b=7,C=60
height_from_elevation | Height from an angle of elevation | h = d*tand(t) | h:height; d:distance from the foot; t:angle of elevation:degrees | h=17.3205,d=10,t=60
height_two_elevations | Height from two angles of elevation | h = d/(1/tand(a) - 1/tand(b)) | h:height; d:distance walked towards it; a:far angle:degrees; b:near angle:degrees | h=17.3205,d=20,a=30,b=60
distance_from_depression | Distance from an angle of depression | d = h/tand(t) | d:distance; h:height above; t:angle of depression:degrees | d=50,h=50,t=45
linear_y | Straight line | y = m*x + c | y:y value; m:gradient; x:x value; c:intercept | y=11,m=2,x=4,c=3
gradient | Gradient between two points | m = (y2-y1)/(x2-x1) | m:gradient; y2:second y; y1:first y; x2:second x; x1:first x | m=2,y2=9,y1=3,x2=5,x1=2
perpendicular_gradient | Gradient of a perpendicular | n = -1/m | n:perpendicular gradient; m:gradient | n=-0.5,m=2
midpoint_coordinate | Midpoint, one coordinate | m = (a+b)/2 | m:midpoint; a:first; b:second | m=5,a=2,b=8
section_coordinate | Section formula, one coordinate | p = (m*b + n*a)/(m+n) | p:dividing point; m:ratio part next to b; b:second end; n:ratio part next to a; a:first end | p=5,m=1,b=8,n=1,a=2
centroid_coordinate | Centroid, one coordinate | g = (a+b+c)/3 | g:centroid; a:first; b:second; c:third | g=4,a=1,b=4,c=7
distance_2d | Distance between two points | d = sqrt((x2-x1)**2 + (y2-y1)**2) | d:distance; x2:second x; x1:first x; y2:second y; y1:first y | d=5,x2=4,x1=1,y2=6,y1=2
point_line_distance | Distance from the origin to ax+by+c=0 | d = abs(c)/sqrt(a**2+b**2) | d:distance; c:constant; a:x coefficient; b:y coefficient | d=2,c=10,a=3,b=4
ap_nth_term | nth term of an AP | t = a + (n-1)*d | t:nth term; a:first term; n:position; d:common difference | t=29,a=2,n=10,d=3
ap_sum | Sum of an AP | S = n/2*(2*a + (n-1)*d) | S:sum; n:terms; a:first term; d:common difference | S=155,n=10,a=2,d=3
ap_sum_ends | Sum of an AP from its ends | S = n*(a+l)/2 | S:sum; n:terms; a:first term; l:last term | S=155,n=10,a=2,l=29
gp_nth_term | nth term of a GP | t = a*r**(n-1) | t:nth term; a:first term; r:common ratio; n:position | t=48,a=3,r=2,n=5
gp_sum | Sum of a GP | S = a*(r**n - 1)/(r - 1) | S:sum; a:first term; r:common ratio; n:terms | S=93,a=3,r=2,n=5
gp_sum_infinite | Sum to infinity of a GP | S = a/(1-r) | S:sum; a:first term; r:ratio below 1 | S=8,a=4,r=0.5
sum_first_n | Sum of the first n numbers | S = n*(n+1)/2 | S:sum; n:how many | S=5050,n=100
sum_squares_n | Sum of the first n squares | S = n*(n+1)*(2*n+1)/6 | S:sum; n:how many | S=385,n=10
sum_cubes_n | Sum of the first n cubes | S = (n*(n+1)/2)**2 | S:sum; n:how many | S=3025,n=10
discriminant | Discriminant of a quadratic | D = b**2 - 4*a*c | D:discriminant; b:x coefficient; a:x squared coefficient; c:constant | D=1,b=5,a=2,c=3
sum_of_roots | Sum of a quadratic's roots | S = -b/a | S:sum of roots; b:x coefficient; a:x squared coefficient | S=3,b=-6,a=2
product_of_roots | Product of a quadratic's roots | P = c/a | P:product; c:constant; a:x squared coefficient | P=4,c=8,a=2
vertex_x | Turning point of a parabola | x = -b/(2*a) | x:x at the vertex; b:x coefficient; a:x squared coefficient | x=2,b=-4,a=1
fourth_proportional | Fourth proportional | a/b = c/x | a:first; b:second; c:third; x:fourth | a=2,b=3,c=4,x=6
mean_proportional | Mean proportional | m = sqrt(a*b) | m:mean proportional; a:first; b:second | m=6,a=4,b=9
direct_variation | Direct variation | y = k*x | y:y; k:constant; x:x | y=12,k=3,x=4
inverse_variation | Inverse variation | y = k/x | y:y; k:constant; x:x | y=3,k=12,x=4
percent_of | A percentage of a number | r = p/100*n | r:result; p:percent; n:number | r=30,p=15,n=200
percent_change_of | Percentage change | c = (b-a)/a*100 | c:change:%; b:new value; a:old value | c=25,b=125,a=100
successive_change | Two percentage changes in a row | r = a + b + a*b/100 | r:overall change:%; a:first change:%; b:second change:% | r=32,a=20,b=10
simple_probability | Probability | P = f/n | P:probability; f:favourable outcomes; n:total outcomes | P=0.25,f=13,n=52
probability_either | Probability of A or B | U = A + B - I | U:P(A or B); A:P(A); B:P(B); I:P(A and B) | U=0.7,A=0.5,B=0.4,I=0.2
probability_given | Conditional probability | C = I/B | C:P(A given B); I:P(A and B); B:P(B) | C=0.5,I=0.2,B=0.4
bayes | Bayes' theorem | P = L*Q/E | P:P(A given B); L:P(B given A); Q:P(A); E:P(B) | P=0.18,L=0.9,Q=0.01,E=0.05
grouped_mean | Mean of grouped data | m = F/n | m:mean; F:sum of f times x; n:sum of f | m=12,F=600,n=50
assumed_mean | Assumed-mean method | m = A + F/n | m:mean; A:assumed mean; F:sum of f times d; n:sum of f | m=52,A=50,F=80,n=40
step_deviation_mean | Step-deviation method | m = A + F/n*i | m:mean; A:assumed mean; F:sum of f times u; n:sum of f; i:class width | m=54,A=50,F=16,n=40,i=10
grouped_median | Median of grouped data | M = L + (n/2 - c)/f*h | M:median; L:lower limit of median class; n:total frequency; c:cumulative frequency before; f:median class frequency; h:class width | M=35,L=30,n=50,c=20,f=10,h=10
grouped_mode | Mode of grouped data | M = L + (f1-f0)/(2*f1-f0-f2)*h | M:mode; L:lower limit; f1:modal frequency; f0:frequency before; f2:frequency after; h:class width | M=35,L=30,f1=20,f0=10,f2=10,h=10
empirical_mode | Empirical mode | Z = 3*M - 2*m | Z:mode; M:median; m:mean | Z=24,M=22,m=21
combined_mean | Mean of two groups together | m = (a*x + b*y)/(a+b) | m:combined mean; a:size of first; x:mean of first; b:size of second; y:mean of second | m=66,a=20,x=60,b=30,y=70
z_score | Standard score | z = (x-m)/s | z:z score; x:value; m:mean; s:standard deviation | z=1.5,x=65,m=50,s=10
coefficient_of_variation | Coefficient of variation | V = s/m*100 | V:coefficient:%; s:standard deviation; m:mean | V=20,s=10,m=50
standard_error | Standard error of a mean | E = s/sqrt(n) | E:standard error; s:standard deviation; n:sample size | E=2,s=10,n=25
sample_size_proportion | Sample size for a survey | n = z**2*p*(1-p)/m**2 | n:people; z:z value; p:expected share; m:margin of error | n=384.16,z=1.96,p=0.5,m=0.05
log_change_base | Change of base | y = ln(x)/ln(b) | y:logarithm; x:number; b:base | y=3,x=8,b=2
similar_area_ratio | Areas of similar figures | A/B = (a/b)**2 | A:first area; B:second area; a:first side; b:second side | A=36,B=16,a=6,b=4
similar_volume_ratio | Volumes of similar solids | V/W = (a/b)**3 | V:first volume; W:second volume; a:first length; b:second length | V=54,W=16,a=3,b=2
map_scale_distance | Real distance from a map | D = m*s/100000 | D:real distance:km; m:map distance:cm; s:scale denominator | D=2.5,m=5,s=50000
map_scale_area | Real area from a map | A = m*(s/100000)**2 | A:real area:sq km; m:map area:sq cm; s:scale denominator | A=1,m=4,s=50000
intersecting_chords | Intersecting chords | a*b = c*d | a:part of first chord; b:other part; c:part of second chord; d:other part | a=3,b=8,c=4,d=6
tangent_secant | Tangent and secant | t = sqrt(a*b) | t:tangent; a:whole secant; b:outside part | t=6,a=9,b=4
chord_length | Length of a chord | c = 2*sqrt(r**2 - d**2) | c:chord; r:radius; d:distance from centre | c=8,r=5,d=3
angle_at_centre | Angle at the centre | c = 2*a | c:angle at centre:degrees; a:angle at circumference:degrees | c=120,a=60
speed_distance_time | Speed, distance and time | d = s*t | d:distance; s:speed; t:time | d=150,s=50,t=3
average_speed_round_trip | Average speed there and back | v = 2*a*b/(a+b) | v:average speed; a:speed there; b:speed back | v=48,a=40,b=60
work_together | Time for two people together | t = a*b/(a+b) | t:time together; a:first alone; b:second alone | t=2.4,a=4,b=6
upstream_speed | Speed against a stream | u = b - s | u:upstream speed; b:boat in still water; s:stream speed | u=6,b=8,s=2
train_crossing_time | Time for a train to cross a platform | t = (L+P)/(v*5/18) | t:time:s; L:train length:m; P:platform length:m; v:speed:km/h | t=20,L=100,P=200,v=54
mixture_mean | Strength of a mixture | m = (a*x + b*y)/(a+b) | m:final strength:%; a:first amount; x:first strength:%; b:second amount; y:second strength:% | m=26,a=2,x=20,b=3,y=30
""")
